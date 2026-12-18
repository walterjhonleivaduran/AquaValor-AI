import argparse
from collections import Counter
import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path
import tempfile
from zipfile import ZipFile

from mvp.config import definitions, load_settings
from mvp.ids import atomic_json, sha256, stable_id
from mvp.index.entities import extract, tools_for_language
from mvp.ingest.chunks import chunks
from mvp.ingest.clean import nlp
from mvp.ingest.loaders import eurostat_rows, sections, table_profile
from mvp.ingest.manifest import DB_NAMES, open_corpus, version_dir
from mvp.ingest.store import SCHEMA, connection
from mvp.schemas import Domain, Observation


def pipeline_version(settings):
    base = Path(__file__).resolve().parent.parent / "src" / "mvp"
    watched = [*sorted((base / "ingest").glob("*.py")), base / "index" / "entities.py", base / "schemas.py", settings.config_dir / "routes.yaml"]
    values = [sha256(path) for path in watched]
    return stable_id(values, settings.chunk_size, settings.chunk_overlap, [bool(nlp(lang)) for lang in ("es","en","pt")])


def write_chunks(db, items, routes, stats):
    route_json = json.dumps(routes, ensure_ascii=False, sort_keys=True)
    by_lang = {}
    for chunk in items:
        db.execute("INSERT INTO chunks VALUES (?,?,?,?,?,?)",
                   (chunk.chunk_id, chunk.doc_id, chunk.lang, chunk.locator, chunk.offset, chunk.model_dump_json()))
        stats["chunks"] += 1
        stats["languages"][chunk.lang] += 1
        stats["flags"].update(chunk.flags)
        stats["protected_spans"] += len(chunk.protected_spans)
        by_lang.setdefault(chunk.lang, []).append(chunk)
    for lang, grouped in by_lang.items():
        tools = tools_for_language(lang, route_json)
        if tools is None:
            continue
        pipeline, ruler, matcher = tools
        parsed = pipeline.pipe((chunk.clean_text for chunk in grouped), batch_size=48)
        for chunk, doc in zip(grouped, parsed, strict=True):
            data = extract(doc, ruler, matcher, chunk)
            for entity in data.entities:
                db.execute("INSERT OR IGNORE INTO entities VALUES (?,?,?)",
                           (entity.entity_id, entity.category, entity.model_dump_json()))
                db.execute("INSERT OR IGNORE INTO entity_mentions VALUES (?,?,?)",
                           (entity.entity_id, chunk.chunk_id, entity.original))
            for relation in data.relations:
                db.execute("INSERT INTO relations VALUES (?,?,?,?,?)",
                           (relation.relation_id, relation.source_entity_id, relation.target_entity_id,
                            chunk.chunk_id, relation.model_dump_json()))
                db.execute("INSERT INTO evidence_links VALUES (?,?)", (relation.relation_id, chunk.chunk_id))
                stats["relations"] += 1


def write_structured(db, document, data, stats):
    profile = table_profile(data, document.format)
    db.execute("INSERT INTO datasets VALUES (?,?)", (document.document_id, json.dumps(profile, ensure_ascii=False)))
    stats["dataset_files"] += 1
    if document.document_id != "econ:S004_S04_full":
        return
    for hs, period, indicator, value, unit, reporter, partner, offset in eurostat_rows(data):
        db.execute("INSERT INTO trade_eurostat VALUES (?,?,?,?,?,?,?,?,?)",
                   (document.document_id, hs, period, indicator, value, unit, reporter, partner, offset))
        evidence_id = f"sql:{stable_id(document.document_id,offset)}"
        observation = Observation(
            observation_id=evidence_id, evidence_id=evidence_id, variable=indicator, raw_value=str(value),
            value=value, unit=unit, basis=f"HS {hs} | importaciones mensuales", date=period,
            currency="EUR" if unit == "EUR" else None, market=f"{reporter} desde {partner}",
        )
        db.execute("INSERT INTO observations VALUES (?,?,?)",
                   (observation.observation_id, document.document_id, observation.model_dump_json()))
        stats["structured_rows"] += 1


def ingest(settings, domain, slice_only=False):
    start = time.perf_counter()
    corpus = open_corpus(settings.data_dir, domain, slice_only, pipeline_version(settings))
    target = version_dir(settings.data_dir, domain, corpus.version)
    target.mkdir(parents=True, exist_ok=True)
    database = target / DB_NAMES[domain]
    manifest_path = target / "manifest.json"
    pointer = settings.data_dir / "manifests" / f"{domain.value}-ingested.json"
    if database.exists() and manifest_path.exists():
        with connection(database) as db:
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError(f"Integridad SQLite: {database.name}")
        atomic_json(pointer, {"version": corpus.version})
        print(f"{domain}: {corpus.version} ya validado", flush=True)
        return corpus.version

    fd, name = tempfile.mkstemp(suffix=".db.tmp", dir=target)
    os.close(fd)
    temp = Path(name)
    stats = {
        "documents": 0, "dataset_files": 0, "chunks": 0, "relations": 0, "structured_rows": 0,
        "protected_spans": 0, "languages": Counter(), "flags": Counter(), "skipped": {}, "section_quality": {},
    }
    routes = definitions(settings.config_dir)
    try:
        with connection(temp, read_only=False) as db, ZipFile(corpus.archive) as archive:
            db.executescript(SCHEMA)
            for record in corpus.records:
                if record.active:
                    started = time.perf_counter()
                    data = archive.read(corpus.members[record.document_id])
                    try:
                        if record.document_id.startswith("econ:S"):
                            write_data = True
                            found = []
                        else:
                            write_data = False
                            loaded = list(sections(data, record.format))
                            found = list(chunks(record, loaded, settings))
                            stats["section_quality"][record.document_id] = {
                                "sections": len(loaded), "with_text": sum(sum(c.isalpha() for c in s.text) >= 50 for s in loaded),
                                "chars": sum(len(s.text) for s in loaded), "ocr_pending": sum("ocr_pendiente" in s.flags for s in loaded),
                                "replacement_chars": sum(s.text.count("\ufffd") for s in loaded),
                            }
                            if not found:
                                record.active = False
                                record.exclusion_reason = "Sin texto extraíble en la ejecución"
                    except (ValueError, RuntimeError, OSError, sqlite3.Error) as err:
                        record.active = False
                        record.exclusion_reason = f"Extracción no completada ({type(err).__name__}): {str(err)[:150]}"
                    print(f"{record.document_id} {len(found) if record.active else 0} pasajes {time.perf_counter()-started:.2f}s", flush=True)
                db.execute("INSERT INTO documents VALUES (?,?,?,?,?)",
                           (record.document_id, int(record.active), record.format, record.sha256, record.model_dump_json()))
                if record.active:
                    if write_data:
                        write_structured(db, record, data, stats)
                    else:
                        stats["documents"] += 1
                        write_chunks(db, found, routes, stats)
                else:
                    stats["skipped"][record.document_id] = record.exclusion_reason
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("La base de datos temporal no pasó las comprobaciones")
        os.replace(temp, database)
        atomic_json(manifest_path, {
            "domain": domain.value, "version": corpus.version, "slice": slice_only,
            "archive_sha256": sha256(corpus.archive), "db_sha256": sha256(database),
            "seconds": round(time.perf_counter() - start, 3),
            "stats": stats, "records": [r.model_dump(mode="json") for r in corpus.records],
        })
        atomic_json(pointer, {"version": corpus.version})
        print(f"{domain}: {stats['documents']} documentos, {stats['chunks']} pasajes, {stats['relations']} relaciones", flush=True)
    finally:
        temp.unlink(missing_ok=True)
    return corpus.version


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--domain", choices=("tech", "econ", "all"), required=True)
    parser.add_argument("--config")
    parser.add_argument("--slice", action="store_true")
    args = parser.parse_args()
    settings = load_settings(args.config)
    domains = list(Domain) if args.domain == "all" else [Domain(args.domain)]
    for domain in domains:
        ingest(settings, domain, args.slice)


if __name__ == "__main__":
    main()
