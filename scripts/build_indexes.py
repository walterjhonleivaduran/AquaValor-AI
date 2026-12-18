import argparse
from collections import Counter
import json
import os
import shutil
from pathlib import Path
import tempfile
import time

import numpy as np

from mvp.config import load_settings
from mvp.ids import atomic_json, sha256, stable_id
from mvp.index.lexical import build_lexical
from mvp.index.semantic import encode
from mvp.ingest.clean import prepared_tokens
from mvp.ingest.manifest import DB_NAMES, selected_version, version_dir
from mvp.ingest.store import connection
from mvp.model_registry import registry
from mvp.schemas import ChunkRecord, DocumentRecord, Domain



def reuse_vectors(directory, database_name, revision, chunks, documents):
    indices = {chunk.chunk_id: i for i, chunk in enumerate(chunks)}
    dense = np.zeros((len(chunks), 384), dtype=np.float32)
    for sibling in sorted(directory.parent.iterdir()):
        existing_database = sibling / database_name
        if sibling == directory or not existing_database.is_file():
            continue
        with connection(existing_database) as db:
            titles = {r["id"]: DocumentRecord.model_validate_json(r["payload"]).title
                      for r in db.execute("SELECT id,payload FROM documents WHERE active=1")}
        for snapshot in sorted(sibling.glob("index-*")):
            metadata_path = snapshot / "index.json"
            if not metadata_path.is_file():
                continue
            data = json.loads(metadata_path.read_text(encoding="utf-8"))
            if data["model_revision"] != revision or data["dimensions"] != 384:
                continue
            if any(sha256(snapshot / file) != data["checksums"][file] for file in ("dense.npy", "ids.json")):
                continue
            ids = json.loads((snapshot / "ids.json").read_text(encoding="utf-8"))
            vectors = np.load(snapshot / "dense.npy", mmap_mode="r", allow_pickle=False)
            if vectors.shape != (len(ids), 384):
                continue
            excluded = set(data["e5_exclusions"])
            for row, key in enumerate(ids):
                i = indices.get(key)
                if i is None or key in excluded:
                    continue
                chunk = chunks[i]
                if titles.get(chunk.doc_id) == documents[chunk.doc_id].title:
                    dense[i] = vectors[row]
    return dense


def build(settings, domain):
    version = selected_version(settings.data_dir, domain, "ingested")
    directory = version_dir(settings.data_dir, domain, version)
    model_revision = registry(settings.config_dir)["e5"]["revision"]
    signatures = [sha256(path) for path in (
        Path(__file__), Path(__file__).resolve().parent.parent / "src/mvp/index/lexical.py",
        Path(__file__).resolve().parent.parent / "src/mvp/index/semantic.py",
    )]
    digest = stable_id(version, model_revision, signatures)
    target = directory / f"index-{digest}"
    pointer = settings.data_dir / "manifests" / f"{domain.value}-active.json"
    if not target.exists():
        start = time.perf_counter()
        with connection(directory / DB_NAMES[domain]) as db:
            documents = {r["id"]: DocumentRecord.model_validate_json(r["payload"]) for r in db.execute("SELECT id,payload FROM documents WHERE active=1")}
            chunks = [ChunkRecord.model_validate_json(r[0]) for r in db.execute("SELECT payload FROM chunks ORDER BY id")]
        if not chunks:
            raise ValueError(f"{domain.value}: sin pasajes")
        lexical = []
        semantic = []
        title_vocab = {}
        for chunk in chunks:
            title = documents[chunk.doc_id].title
            key = (chunk.doc_id, chunk.lang)
            if key not in title_vocab:
                title_vocab[key] = prepared_tokens(title, chunk.lang)
            lexical.append(" ".join(title_vocab[key] + chunk.lexical_tokens))
            semantic.append(f"{title}\n{chunk.clean_text}")
        print(f"{domain}: {len(chunks)} pasajes para indexar", flush=True)
        with tempfile.TemporaryDirectory(dir=directory) as temp:
            # Promote only a validated complete snapshot.
            staging = Path(temp) / "content"
            staging.mkdir()
            variance = build_lexical(lexical, staging)
            dense = reuse_vectors(directory, DB_NAMES[domain], model_revision, chunks, documents)
            pending = np.flatnonzero(~np.any(dense, axis=1)).tolist()
            reused = len(chunks) - len(pending)
            count = reused
            print(f"{domain}: {reused} vectores reutilizados por identificador y t?tulo", flush=True)

            def progress(batch_size):
                nonlocal count
                count += batch_size
                print(f"{domain}: E5 {count}/{len(chunks)}", flush=True)

            rejected = []
            if pending:
                subset, excluded = encode(settings, [semantic[i] for i in pending], "passage", progress)
                dense[pending] = subset
                rejected = [pending[i] for i in excluded]
            good = np.linalg.norm(dense, axis=1)
            if len(rejected) == len(chunks) or not np.all(np.isfinite(dense)):
                raise ValueError("El índice denso no contiene vectores válidos")
            if not np.allclose(good[good > 0], 1.0, atol=1e-4):
                raise ValueError("Vectores E5 sin normalizar")
            np.save(staging / "dense.npy", dense, allow_pickle=False)
            atomic_json(staging / "ids.json", [c.chunk_id for c in chunks])
            atomic_json(staging / "index.json", {
                "version": version, "index_version": digest, "domain": domain.value,
                "model_revision": model_revision, "documents": len({c.doc_id for c in chunks}),
                "chunks": len(chunks), "dimensions": 384, "svd_explained": variance,
                "e5_exclusions": [chunks[i].chunk_id for i in rejected], "e5_reused": reused,
                "seconds": round(time.perf_counter() - start, 3),
                "checksums": {file.name: sha256(file) for file in sorted(staging.iterdir())},
            })
            os.replace(staging, target)
    summary = json.loads((target / "index.json").read_text(encoding="utf-8"))
    if summary["version"] != version or any(sha256(target / name) != value for name, value in summary["checksums"].items()):
        raise ValueError("Índice desalineado o alterado")
    atomic_json(pointer, {"version": version, "index_version": digest})
    print(f"{domain}: activado {version} índice {digest}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--domain", choices=("all", "tech", "econ"), required=True)
    parser.add_argument("--config")
    args = parser.parse_args()
    settings = load_settings(args.config)
    for domain in list(Domain) if args.domain == "all" else [Domain(args.domain)]:
        build(settings, domain)


if __name__ == "__main__":
    main()
