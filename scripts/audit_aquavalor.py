"""Record corpus inventory, index membership and case-specific use of reviewed sources."""
import csv
import json
from collections import Counter
from pathlib import Path

from mvp.config import load_settings
from mvp.ingest.store import connection
from mvp.query.retrievers import domain_index
from mvp.schemas import Domain
from scripts.evaluate_aquavalor import OUTPUT

DIMENSIONS = (
    "Aplicaciones industriales", "Sectores compradores", "Compradores identificables", "Demanda",
    "Precios", "Importaciones y exportaciones", "Requisitos comerciales", "Especificaciones de calidad",
    "Costos", "Inversión", "Regulación", "Viabilidad económica",
)
COLS = {
    "gelatina": {
        0: ("tech:D002", "Usos generales en alimentos, cosmética y farmacia."),
        1: ("tech:D002", "Sectores de uso de la familia. Aceptación del grado por validar."),
        3: ("econ:S004_S04_full@350300", "Comercio agregado. Falta demanda por grado."),
        5: ("econ:S004_S04_full@350300 econ:D013 econ:S001", "Eurostat UE desde Perú y arancel. S001 figura en inventario sin copia activa."),
        6: ("econ:D021", "Presentación del producto en el marco brasileño del corpus."),
        7: ("tech:D002 econ:D021", "Fuerza de gel, viscosidad y requisitos de referencia. Falta especificación de comprador."),
        10: ("econ:D021 econ:D013", "Regulación brasileña y clasificación peruana. Falta cadena de requisitos sanitarios peruanos por grado."),
    },
    "hidrolizado y péptidos": {
        0: ("tech:D008 econ:D009", "Formulaciones alimentarias, piensos y suplementos, a nivel de familia."),
        1: ("tech:D008 econ:D009", "Sectores plausibles sin compras del grado ensayado."),
        3: ("econ:S004_S04_full@350400", "Partida amplia, proxy de comercio."),
        4: ("econ:D037", "Supuestos de simulación de otro mercado. Falta precio peruano del grado."),
        5: ("econ:S004_S04_full@350400 econ:D013 econ:S001", "Importación UE desde Perú y categoría proteínica más amplia."),
        6: ("econ:D009", "Revisión de aplicaciones y regulación. Falta pliego de recepción comercial."),
        7: ("tech:D008 tech:D009", "Composición y parámetros de ensayo. Validar estabilidad y aceptación por grado."),
        8: ("econ:D037 econ:D038", "Simulación extranjera y factores de costo/energía. Faltan costos locales medidos."),
        9: ("econ:D037", "Inversión modelada para el escenario de la publicación. Falta cotización local."),
        10: ("econ:D009 econ:D013", "Contexto regulatorio y aduanero. Falta verificar aplicación al uso y mercado elegidos."),
        11: ("econ:D037", "Viabilidad industrial simulada en Australia, sensible a costos y precio de venta."),
    },
    "biocalcio": {
        0: ("tech:D010", "Fuente potencial de calcio y caracterización del polvo."),
        1: ("tech:D010", "Segmento de suplementos como hipótesis basada en la aplicación."),
        3: ("econ:S004_S04_full@283526", "Fosfatos agregados. Falta demanda específica de biocalcio."),
        5: ("econ:S004_S04_full@283526 econ:D013 econ:S001", "Proxy aduanero, validar clasificación del polvo."),
        7: ("tech:D010", "Caracterización de hueso precocido y polvo, sin pliego de comprador."),
        10: ("econ:D013", "Familia aduanera. Faltan requisitos sanitarios por uso y grado."),
    },
    "aceite crudo": {
        0: ("econ:D030 tech:D026", "Aceite de pescado por familia y demostración de recuperación de aceite crudo."),
        1: ("econ:D030 econ:D055", "Mercado por segmentos. Validar interés en el producto crudo."),
        3: ("econ:D030 econ:D055 econ:S002_S02_month", "Demanda y flujos sectoriales de aceite por familias comerciales."),
        4: ("econ:D055 econ:S002_S02_month", "Precios FOB o grados observados. Falta cotización para el aceite crudo de la planta."),
        5: ("econ:D030 econ:S002_S02_month econ:S004_S04_full@150420", "Flujos UE y exportaciones peruanas de aceite. El catálogo SQL restringido no expone 150420."),
        6: ("econ:D030", "Segmentos por uso y grado. Faltan requisitos de recepción específicos."),
        7: ("tech:D026", "Acidez y oxidación del aceite experimental."),
    },
    "colágeno de fracciones separadas": {
        0: ("econ:D049 tech:D028", "Revisión general de valorización acuática y extracción investigada para fracciones separadas."),
        5: ("econ:D013", "Categorías cercanas de gelatina y proteínas. Clasificación de colágeno sin confirmar."),
        7: ("tech:D028", "Caracterización de la fracción experimental. Faltan fichas del grado a vender."),
        10: ("econ:D021", "Marco brasileño de gelatina y colágeno comestible como referencia comparativa."),
    },
}


def cases(path):
    return json.loads((OUTPUT / path).read_text(encoding="utf-8"))


def source_key(item):
    key = item["doc_id"]
    if item["kind"] == "sql" and ", HS " in item["span"]:
        key += "@" + item["span"].split(", HS ", 1)[1].split(",", 1)[0]
    return key


def observed(rows, cited=False):
    sources = set()
    for row in rows:
        if not cited:
            sources.update(map(source_key, row["candidates"]))
            continue
        response = row["response"]
        keys = {key for group in ("claims", "options", "aspects", "scenarios")
                for record in response.get(group, []) for key in record["evidence_ids"]}
        for record in response.get("options", []):
            keys.update(key for note in record.get("applications", []) + record.get("details", [])
                        for key in note["evidence_ids"])
        sources.update(source_key(item) for item in response["evidence"] if item["evidence_id"] in keys)
    return sources


def main():
    settings = load_settings()
    indexed, structured, inventory = set(), set(), {}
    for domain in Domain:
        index = domain_index(settings, domain)
        with connection(index.database) as db:
            trade = [dict(row) for row in db.execute(
                "select doc_id,hs,min(period) as inicio,max(period) as fin,count(*) as registros "
                "from trade_eurostat group by doc_id,hs")]
            records = [dict(row) for row in db.execute(
                "select id,active,format,sha256,payload from documents order by id")]
        indexed.update(index.document_ids)
        structured.update(row["doc_id"] + "@" + row["hs"] for row in trade)
        inventory[domain.value] = {
            "version": index.version,
            "pasajes": len(index.ids),
            "formatos_activos": dict(Counter(item.format for item in index.documents.values())),
            "tabulares": trade,
            "documentos": [
                {"id": row["id"], "activo": row["active"], "formato": row["format"], "sha256": row["sha256"],
                 "pasajes": len(index.by_document[row["id"]]),
                 **{k: v for k, v in json.loads(row["payload"]).items()
                    if k in {"title", "authors", "year", "doi", "source_url", "license", "exclusion_reason"}}}
                for row in records
            ],
        }
    (OUTPUT / "02_inventario_activo.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2),
                                                     encoding="utf-8")
    before = cases("antes.json")
    after = cases("despues.json") + cases("reserva.json")
    groups = {"gelatina": "tilapia", "hidrolizado y péptidos": "anchoveta", "biocalcio": "atun",
              "aceite crudo": "anchoveta", "colágeno de fracciones separadas": "anchoveta"}
    with (OUTPUT / "03_matriz_cobertura.csv").open("w", encoding="utf-8-sig", newline="") as file:
        rows = csv.writer(file)
        rows.writerow(["producto", "dimensión", "existencia y alcance", "fuentes revisadas", "índice textual",
                       "base estructurada", "recuperación antes", "citas antes", "recuperación después", "citas después"])
        for product, mapping in COLS.items():
            def related(rows):
                return [row for row in rows if groups[product] in (row.get("plan") or {}).get("filters", [])]

            before_route, after_route = related(before), related(after)
            b_retrieved, b_used = observed(before_route), observed(before_route, True)
            a_retrieved, a_used = observed(after_route), observed(after_route, True)
            for idx, dimension in enumerate(DIMENSIONS):
                ids, scope = mapping.get(idx, ("", "Sin respaldo específico identificado en las fuentes revisadas."))
                sources = set(ids.split())

                def hits(collection):
                    return " · ".join(sorted(sources & collection)) or "—"

                rows.writerow([product, dimension, scope, ids, hits(indexed), hits(structured),
                               hits(b_retrieved), hits(b_used), hits(a_retrieved), hits(a_used)])


if __name__ == "__main__":
    main()
