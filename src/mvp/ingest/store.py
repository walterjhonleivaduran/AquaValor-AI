from contextlib import contextmanager
from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE documents (
    id TEXT PRIMARY KEY,
    active INTEGER NOT NULL CHECK(active IN (0,1)),
    format TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE chunks (
    id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES documents(id),
    lang TEXT NOT NULL,
    locator TEXT NOT NULL,
    offset INTEGER NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE(doc_id, locator, offset)
);
CREATE INDEX chunks_doc ON chunks(doc_id);
CREATE TABLE entities (
    id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE TABLE entity_mentions (
    entity_id TEXT NOT NULL REFERENCES entities(id),
    chunk_id TEXT NOT NULL REFERENCES chunks(id),
    original TEXT NOT NULL,
    PRIMARY KEY(entity_id,chunk_id,original)
);
CREATE TABLE relations (
    id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES entities(id),
    target_id TEXT NOT NULL REFERENCES entities(id),
    chunk_id TEXT NOT NULL REFERENCES chunks(id),
    payload TEXT NOT NULL
);
CREATE TABLE observations (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id),
    payload TEXT NOT NULL
);
CREATE TABLE evidence_links (
    relation_id TEXT NOT NULL REFERENCES relations(id),
    chunk_id TEXT NOT NULL REFERENCES chunks(id),
    PRIMARY KEY(relation_id, chunk_id)
);
CREATE TABLE datasets (
    doc_id TEXT PRIMARY KEY REFERENCES documents(id),
    profile TEXT NOT NULL
);
CREATE TABLE trade_eurostat (
    doc_id TEXT NOT NULL REFERENCES documents(id),
    hs TEXT NOT NULL,
    period TEXT NOT NULL,
    indicator TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    reporter TEXT NOT NULL,
    partner TEXT NOT NULL,
    source_position TEXT NOT NULL,
    PRIMARY KEY(doc_id, source_position)
);
CREATE INDEX trade_eurostat_query ON trade_eurostat(hs,period);
PRAGMA user_version=1;
"""


@contextmanager
def connection(path: Path, read_only: bool = True):
    if read_only:
        db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)
        db.execute("PRAGMA query_only=ON")
    else:
        db = sqlite3.connect(path, timeout=30)
        db.execute("PRAGMA foreign_keys=ON")
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()
