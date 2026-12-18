import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from zipfile import ZipFile

from mvp.config import definitions, load_settings
from mvp.ids import atomic_json, folded
from mvp.index.entities import extract, tools_for_language
from mvp.ingest.clean import clean_text
from mvp.ingest.loaders import sections
from mvp.schemas import ChunkRecord

BASE = Path(__file__).resolve().parent.parent


def compare(expected, actual):
    gold = Counter(tuple(k) for k in expected)
    predicted = Counter(tuple(k) for k in actual)
    return {"tp": sum((gold & predicted).values()), "gold": sum(gold.values()), "predicted": sum(predicted.values())}


def scores(bag):
    tp = sum(row["tp"] for row in bag)
    p = sum(row["predicted"] for row in bag)
    g = sum(row["gold"] for row in bag)
    return {"tp": tp, "predicted": p, "gold": g, "precision": tp/p if p else None,
            "recall": tp/g if g else None, "f1": 2*tp/(p+g) if p+g else None}


def run(settings):
    cases = json.loads((BASE/"evaluation"/"benchmark"/"nlp_gold.json").read_text(encoding="utf-8"))
    routes = json.dumps(definitions(settings.config_dir), ensure_ascii=False, sort_keys=True)
    out = settings.output_dir
    out.mkdir(parents=True, exist_ok=True)
    entities, relations = [], []
    with ZipFile(settings.data_dir/"raw"/"tech"/"P05_Corpus_documental.zip") as archive:
        for i, item in enumerate(cases, start=1):
            doc = item["doc"]
            source = next(section for section in sections(archive.read(f"Documentos/{doc}.pdf"),"pdf") if section.page == item["page"])
            clean = clean_text(source.text)
            start = folded(clean).find(folded(item["anchor"]))
            if start < 0:
                raise ValueError(f"Falta ancla NLP en {doc}, p. {source.page}")
            passage = clean[start:start+item["extent"]]
            chunk = ChunkRecord(
                chunk_id=f"evaluation:{i}", doc_id=f"tech:{doc}", locator=source.locator,
                page_start=source.page, page_end=source.page, offset=start, lang=item["lang"],
                original_span=passage, clean_text=passage, lexical_tokens=[], corpus_version="benchmark",
            )
            expected_e = [(folded(word), category) for word, category in item["gold"]]
            for word,_ in expected_e:
                if word not in folded(passage):
                    raise ValueError(f"La etiqueta {word} no está enteramente en el tramo {doc}, p. {source.page}")
            pipeline, ruler, matcher = tools_for_language(chunk.lang, routes)
            output = extract(pipeline(passage), ruler, matcher, chunk)
            actual_e = [(folded(e.original), e.category) for e in output.entities]
            ids = {e.entity_id: folded(e.original) for e in output.entities}
            actual_r = [(ids[r.source_entity_id], r.predicate, ids[r.target_entity_id]) for r in output.relations]
            expected_r = [(folded(x),y,folded(z)) for x,y,z in item["relations"]]
            metadata = {"id": i, "doc": doc, "page": source.page, "language": chunk.lang}
            entities.append({**metadata, **compare(expected_e, actual_e), "labels": expected_e, "results": actual_e})
            relations.append({**metadata, **compare(expected_r, actual_r), "labels": expected_r, "results": actual_r})
    for name, rows in (("entities",entities),("relations",relations)):
        with (out/f"nlp_{name}.csv").open("w",encoding="utf-8-sig",newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    data = {"spans": len(cases), "entities": scores(entities), "relations": scores(relations),
            "annotation": "Anotación dirigida por lectura de fuentes, sin segunda etiqueta humana.",
            "entity_metric": "Igualdad de menciones y categoría en cada tramo",
            "relation_metric": "Igualdad de la tupla completa dentro del tramo"}
    atomic_json(out/"nlp_eval.json",data)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    print(json.dumps(run(load_settings(parser.parse_args().config)),ensure_ascii=False))
