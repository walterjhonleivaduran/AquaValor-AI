import argparse
from collections import Counter, defaultdict
import csv
from datetime import date
import json
import math
from pathlib import Path
import platform
import statistics
import time
from zipfile import ZipFile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import psutil
from scipy.sparse import save_npz
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.preprocessing import normalize

from mvp.config import definitions, load_settings
from mvp.ids import atomic_json, folded, sha256
from mvp.index.semantic import encode
from mvp.ingest.clean import clean_text, language, prepared_tokens
from mvp.ingest.loaders import sections
from mvp.ingest.manifest import ARCHIVES, selected_version, version_dir
from mvp.query.profile import profile
from mvp.query.retrievers import domain_index
from mvp.query.rrf import reciprocal_rank_fusion
from mvp.schemas import Domain

BASE = Path(__file__).resolve().parent.parent
BENCH = BASE / "evaluation" / "benchmark"


def write_csv(path, data):
    if not data:
        return
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)


def ranking_scores(ranked, expected):
    hits = [int(doc in expected) for doc in ranked[:5]]
    first = next((1 / rank for rank, hit in enumerate(hits, start=1) if hit), 0.0)
    discounted = sum(hit / math.log2(rank + 1) for rank, hit in enumerate(hits, start=1))
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, 1 + min(5, len(expected))))
    return {
        "hit_at_5": float(any(hits)), "precision_at_5": sum(hits) / 5,
        "recall_at_5": sum(hits) / len(expected), "mrr_at_5": first,
        "ndcg_at_5": discounted / ideal,
    }


def validate_benchmark(settings, rows, indexes):
    partition = defaultdict(set)
    audit = []
    cache = {}
    for case in rows:
        for ref in case["qrels"]:
            index = indexes[Domain(case["domain"])]
            document = index.documents[ref["document"]]
            partition[case["split"]].add(document.document_id)
            if document.document_id not in cache:
                archive = settings.data_dir / "raw" / document.domain.value / ARCHIVES[document.domain]
                member = document.original_path.split("!/", 1)[1]
                with ZipFile(archive) as package:
                    cache[document.document_id] = {s.locator: clean_text(s.text) for s in sections(package.read(member), document.format)}
            source = cache[document.document_id].get(ref["locator"], "")
            anchor_found = folded(ref["anchor"]) in folded(source)
            audit.append({
                "case": case["id"], "split": case["split"], "domain": case["domain"],
                "document": document.document_id, "locator": ref["locator"], "verified": anchor_found,
            })
    if partition["test"] & partition["dev"]:
        raise ValueError("Etiquetas de desarrollo y prueba comparten documentos")
    return audit


def evaluate(settings, split):
    folder = settings.output_dir
    folder.mkdir(parents=True, exist_ok=True)
    rows = json.loads((BENCH / "consultas.json").read_text(encoding="utf-8"))
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Se repiten IDs de consulta")
    profiles = json.loads((BENCH / "perfiles.json").read_text(encoding="utf-8"))
    indexes = {domain: domain_index(settings, domain) for domain in Domain}
    versions = {domain.value: index.version for domain, index in indexes.items()}
    audit = validate_benchmark(settings, rows, indexes)
    write_csv(folder / "benchmark_anchors.csv", audit)
    if not all(r["verified"] for r in audit):
        failures = [r for r in audit if not r["verified"]]
        raise ValueError(f"Anclas sin confirmar: {failures}")
    freeze = {
        "corpus": versions, "sha256": sha256(BENCH / "consultas.json"),
        "profile_sha256": sha256(BENCH / "perfiles.json"),
        "queries": len(rows), "anchors": len(audit), "verified_anchors": sum(r["verified"] for r in audit),
    }
    atomic_json(folder / "benchmark_freeze.json", freeze)

    bow = {}
    for domain, index in indexes.items():
        texts = []
        cache = {}
        for cid in index.ids:
            chunk = index.chunks[cid]
            key = (chunk.doc_id, chunk.lang)
            if key not in cache:
                cache[key] = prepared_tokens(index.documents[chunk.doc_id].title, chunk.lang)
            texts.append(" ".join(cache[key] + chunk.lexical_tokens))
        vectorizer = CountVectorizer(tokenizer=str.split, token_pattern=None, lowercase=False, dtype=np.int32)
        counts = vectorizer.fit_transform(texts)
        bow[domain] = (vectorizer, normalize(counts.astype(np.float32)))
        lab = settings.data_dir / "derived" / domain.value / "versions" / index.version / "academic"
        lab.mkdir(parents=True, exist_ok=True)
        save_npz(lab / "bow.npz", counts)
        atomic_json(lab / "bow_vocabulary.json", vectorizer.vocabulary_)
        atomic_json(lab / "bow_ids.json", index.ids)

    samples = []
    observations = {method: [] for method in ("BoW", "TF-IDF", "E5", "RRF")}
    for case in rows:
        if case["split"] != split and split != "all":
            continue
        index = indexes[Domain(case["domain"])]
        query = case["query"]
        referred = {item["document"] for item in case["qrels"]}
        lang, _ = language(query, "es")
        text = " ".join(prepared_tokens(query, lang))
        start = time.perf_counter()
        bow_v, bow_m = bow[index.domain]
        vector = normalize(bow_v.transform([text]).astype(np.float32))
        bow_result, _ = index._rank(np.asarray((bow_m @ vector.T).toarray()).ravel(), 10, ())
        bow_sec = time.perf_counter() - start
        start = time.perf_counter()
        lexical, _ = index.lexical_rank(query, 10)
        lex_sec = time.perf_counter() - start
        start = time.perf_counter()
        dense, rejected = encode(settings, [query], "query")
        dense_result, _ = index.semantic_rank(dense[0], 10) if not rejected else ([], {})
        sem_sec = time.perf_counter() - start
        start = time.perf_counter()
        merged = reciprocal_rank_fusion({"lexical": lexical, "semantic": dense_result}, settings.rrf_k)
        fusion_sec = time.perf_counter() - start
        for method, ranked, seconds in (
            ("BoW", [k for k, _ in bow_result], bow_sec),
            ("TF-IDF", [k for k, _ in lexical], lex_sec),
            ("E5", [k for k, _ in dense_result], sem_sec),
            ("RRF", [row[0] for row in merged], lex_sec + sem_sec + fusion_sec),
        ):
            metrics = ranking_scores(ranked, referred)
            record = {"case": case["id"], "domain": index.domain.value, "method": method,
                      "gold": " ".join(sorted(referred)), "top_5": " ".join(ranked[:5]), **metrics,
                      "seconds": round(seconds, 6)}
            samples.append(record)
            observations[method].append(record)
        print(case["id"], flush=True)

    field_checks = []
    routes = definitions(settings.config_dir)
    for case in profiles:
        predicted = profile(case["query"], routes)
        for field, expected in case["gold"].items():
            got = getattr(predicted, field)
            field_checks.append({"case": case["id"], "field": field, "expected": expected,
                                 "value": got.value, "origin": got.origin,
                                 "correct": got.value == expected and (expected is None or got.origin == "explicit")})
    write_csv(folder / f"ranking_{split}.csv", samples)
    write_csv(folder / "profile.csv", field_checks)
    by_class = {field: {"correct": sum(r["correct"] for r in field_checks if r["field"] == field),
                        "total": sum(r["field"] == field for r in field_checks)}
                for field in sorted({r["field"] for r in field_checks})}

    metrics = {}
    timing = {}
    for method, bag in observations.items():
        metrics[method] = {
            metric: statistics.mean(record[metric] for record in bag)
            for metric in ("hit_at_5", "precision_at_5", "recall_at_5", "mrr_at_5", "ndcg_at_5")
        }
        timing[method] = {
            "p50": float(np.percentile([r["seconds"] for r in bag], 50)),
            "p95": float(np.percentile([r["seconds"] for r in bag], 95)),
        }
    result = {
        "split": split, "cases": len(samples) // len(observations), "corpus": versions,
        "ranking": metrics, "timing_seconds": timing,
        "profile": {"cases": len(profiles), "fields": len(field_checks), "correct": sum(r["correct"] for r in field_checks), "by_field": by_class},
        "system": {"platform": platform.platform(), "python": platform.python_version(),
                   "cpu": platform.processor(), "cores": psutil.cpu_count(logical=False),
                   "ram_bytes": psutil.virtual_memory().total},
    }
    atomic_json(folder / ("metrics.json" if split == "test" else f"metrics_{split}.json"), result)
    pd_plot(metrics, folder / f"ranking_{split}.png")
    return result


def pd_plot(metrics, output):
    methods = list(metrics)
    x = np.arange(len(methods))
    fig, ax = plt.subplots(figsize=(7.4, 3.6), layout="constrained")
    for idx, (key, title, color) in enumerate([
        ("hit_at_5", "Hit@5", "#114B5F"), ("recall_at_5", "Recall@5", "#2B8174"), ("mrr_at_5", "MRR@5", "#D2913C"),
    ]):
        series = [metrics[m][key] for m in methods]
        ax.bar(x + (idx - 1) * .22, series, width=.21, color=color, label=title)
    ax.set_xticks(x, methods)
    ax.set_ylim(0, 1.07)
    ax.set_ylabel("Proporción")
    ax.grid(axis="y", alpha=.18)
    ax.legend(loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(.5, 1.17))
    fig.savefig(output, dpi=165)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("dev", "test", "all"), required=True)
    parser.add_argument("--config")
    args = parser.parse_args()
    settings = load_settings(args.config)
    print(json.dumps(evaluate(settings, args.split), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
