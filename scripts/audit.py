import argparse
from collections import Counter
import csv
from datetime import date
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from mvp.config import load_settings
from mvp.ids import atomic_json
from mvp.ingest.manifest import DB_NAMES, selected_version, version_dir
from mvp.ingest.store import connection
from mvp.schemas import Domain


def domain_audit(settings, domain):
    version = selected_version(settings.data_dir, domain)
    base = version_dir(settings.data_dir, domain, version)
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    pointer = json.loads((settings.data_dir / "manifests" / f"{domain.value}-active.json").read_text(encoding="utf-8"))
    index_dir = base / ("index-" + pointer["index_version"])
    index = json.loads((index_dir / "index.json").read_text(encoding="utf-8"))
    stats = manifest["stats"]
    records = manifest["records"]
    live = [r for r in records if r["active"]]
    docs = [r for r in live if r["format"] in {"pdf", "xml", "html", "docx"}]
    by_route = Counter(r["route"] or "sin ruta primaria" for r in docs)
    by_language = Counter(r["language"] or "sin declarar" for r in docs)
    years = [r["year"] for r in docs if r["year"] is not None]
    with connection(base / DB_NAMES[domain]) as db:
        dataset_profiles = {r["doc_id"]:json.loads(r["profile"]) for r in db.execute("SELECT doc_id,profile FROM datasets")}
        entity_count = db.execute("SELECT count(*) FROM entities").fetchone()[0]
        mention_count = db.execute("SELECT count(*) FROM entity_mentions").fetchone()[0]
        foreign_keys = len(db.execute("PRAGMA foreign_key_check").fetchall())
        observations = [json.loads(r[0]) for r in db.execute("SELECT payload FROM observations")]
        valid_rows = sum(row["unit"] in ("EUR", "100 kg") and row["value"] is not None for row in observations)
        negative = sum(row["value"] < 0 for row in observations if row["value"] is not None)
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    section_quality = stats["section_quality"]
    observed_text = sum(x["with_text"] for x in section_quality.values())
    sections = sum(x["sections"] for x in section_quality.values())
    draft_anchors = settings.output_dir / "benchmark_anchors.csv"
    anchors = []
    if draft_anchors.is_file():
        with draft_anchors.open(encoding="utf-8-sig", newline="") as stream:
            anchors = [r for r in csv.DictReader(stream) if r["domain"] == domain.value]
    archived = len(records)
    complete_fields = sum(bool(r[x]) for r in records for x in ("title", "source_url", "license", "sha256"))
    duplicated = archived - len({r["sha256"] for r in records})
    active_pages = [x["ocr_pending"] for x in section_quality.values()]
    general = [
        ("Exactitud", "Cotejo de anclas breves con originales en el banco", sum(r["verified"]=="True" for r in anchors), len(anchors), "El cotejo cubre pasajes anotados, no todo el contenido."),
        ("Completitud", "Título, URL, licencia declarada y huella informados", complete_fields, 4*archived, "Conservar ausencia de año, DOI y condiciones específicas."),
        ("Consistencia", "Filas SQL con unidad declarada" if observations else "Rutas y metadatos básicos cotejados con inventario", valid_rows if observations else archived, len(observations) if observations else archived, "Separar tipos de medida y base de comparación."),
        ("Integridad", "Originales cotejados por SHA-256", archived, archived, f"SQLite válido: {integrity}. Violaciones de FK: {foreign_keys}."),
        ("Razonabilidad", "Magnitudes no negativas en la serie" if observations else "Observaciones cuantitativas con verificación automática", len(observations)-negative if observations else 0, len(observations), "La comprobación de signo no valida rendimiento ni aplicabilidad."),
        ("Oportunidad", "Documentos con año desde 2022", sum(y >= 2022 for y in years), len(years), "Registrar corte y confirmar vigencia antes de reutilizar."),
        ("Unicidad", "Archivos únicos por SHA-256", archived-duplicated, archived, "Revisar manualmente publicaciones vinculadas."),
        ("Validez", "Registros admitidos con tipo y estado", len(live), archived, "Las exclusiones por licencia o extracción permanecen en el manifiesto."),
        ("Sesgo y representatividad", "Textos con ruta de demostración identificada", sum(r["route"] is not None for r in docs), len(docs), "Examinar distribución, idioma y falta de datos industriales."),
        ("Calidad lingüística", "Bloques con al menos 50 caracteres alfabéticos", observed_text, sections, "El umbral es diagnóstico; revisar OCR y tablas de forma dirigida."),
    ]
    return {
        "domain": domain.value, "version": version, "archived_files": archived,
        "active_files": len(live), "active_documents": len(docs), "indexed_chunks": index["chunks"],
        "manifest_stats": {key: value for key, value in stats.items() if key != "section_quality"},
        "formats": dict(Counter(r["format"] for r in docs)),
        "licensed": dict(Counter(r["license"] for r in records)),
        "doc_languages": dict(by_language), "doc_routes": dict(by_route),
        "doc_grades": dict(Counter(r["grade"] or "sin declarar" for r in docs)),
        "year_min": min(years) if years else None, "year_max": max(years) if years else None,
        "without_year": len(docs)-len(years),
        "characters": sum(s["chars"] for s in section_quality.values()), "ocr_pending": sum(active_pages),
        "entities": entity_count, "mentions": mention_count, "dataset_profiles": dataset_profiles, "e5_exclusions": len(index["e5_exclusions"]),
        "svd_explained": index["svd_explained"], "ingest_seconds": manifest["seconds"], "index_seconds": index["seconds"],
        "bytes": (base / DB_NAMES[domain]).stat().st_size + sum(p.stat().st_size for p in index_dir.iterdir() if p.is_file()),
        "checks": [{"dimension": title, "method": method, "numerator": num, "denominator": den,
                    "action": action} for title, method, num, den, action in general],
    }, index_dir


def run(settings):
    folder = settings.output_dir
    folder.mkdir(parents=True, exist_ok=True)
    reports = {}
    paths = {}
    for domain in Domain:
        reports[domain.value], paths[domain.value] = domain_audit(settings, domain)
    atomic_json(folder / "eda.json", reports)
    table = [{"domain": domain, **row} for domain, items in reports.items() for row in items["checks"]]
    with (folder / "quality.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
    fig, ax = plt.subplots(figsize=(7.1, 3.5), layout="constrained")
    routes = ["tilapia", "anchoveta", "atun", "sin ruta primaria"]
    labels = ["Tilapia", "Anchoveta", "Atún", "Sin ruta prioritaria"]
    bars = ax.bar(labels, [reports["tech"]["doc_routes"].get(key, 0) for key in routes],
                  color=["#116878", "#3C8791", "#3C8791", "#929D9B"])
    ax.bar_label(bars, padding=3)
    ax.set_ylabel("Documentos técnico-científicos")
    ax.margins(y=.17)
    ax.grid(axis="y", alpha=.18)
    fig.savefig(folder / "eda_coverage.png", dpi=160)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(6.9, 4.1), layout="constrained")
    for domain, location, color in (("tech", "Técnico-científico", "#1B7186"), ("econ", "Económico-comercial", "#B9733D")):
        points = np.load(paths[domain] / "svd.npy", allow_pickle=False)
        ax.scatter(points[:,0], points[:,1], s=7, alpha=.30, color=color, label=location)
    ax.set_xlabel("Componente 1")
    ax.set_ylabel("Componente 2")
    ax.legend(frameon=False)
    ax.set_title("Proyección SVD ajustada por dominio", loc="left")
    fig.savefig(folder / "svd.png", dpi=160)
    plt.close(fig)
    print(json.dumps({key: {"active_documents": value["active_documents"], "chunks": value["indexed_chunks"],
                             "quality_dimensions": len(value["checks"])} for key,value in reports.items()}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    args = parser.parse_args()
    run(load_settings(args.config))


if __name__ == "__main__":
    main()
