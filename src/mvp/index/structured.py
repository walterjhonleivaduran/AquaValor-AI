import time

from mvp.ids import stable_id
from mvp.ingest.store import connection
from mvp.schemas import DocumentRecord, EvidenceRecord, TradeParams

_TRADE_QUERY = """
SELECT s.*, d.payload
FROM trade_eurostat s JOIN documents d ON s.doc_id=d.id
WHERE d.active=1 AND s.hs=? AND s.period BETWEEN ? AND ?
ORDER BY s.period DESC, s.indicator
LIMIT ?
"""


def trade_series(database, params):
    params = TradeParams.model_validate(params)
    deadline = time.monotonic() + 1.0
    with connection(database) as db:
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        rows = db.execute(_TRADE_QUERY, (params.hs, params.start, params.end, params.limit)).fetchall()
    output = []
    for row in rows:
        doc = DocumentRecord.model_validate_json(row["payload"])
        measure = "valor de importación" if row["indicator"] == "VALUE_IN_EUROS" else "cantidad importada"
        amount = f"{row['value']:g} {row['unit']}"
        description = f"Eurostat, {row['reporter']} desde {row['partner']}, HS {row['hs']}, {row['period']}, {measure}: {amount}."
        output.append(EvidenceRecord(
            evidence_id=f"sql:{stable_id(doc.document_id,row['source_position'])}", domain=doc.domain,
            kind="sql", doc_id=doc.document_id, locator=f"JSON-stat value[{row['source_position']}]",
            span=description, title=doc.title, url=doc.source_url, corpus_version=doc.corpus_version,
            authors=doc.authors, year=doc.year, doi=doc.doi, source_format=doc.format, publication="Eurostat", document_type="Serie aduanera",
            flags=["serie_aduanera_agregada", "no_equivale_a_precio_especifico"],
        ))
    return output
