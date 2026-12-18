"""Summarize the paired query runs and verify citations against the active corpus."""
import csv
import json
from pathlib import Path
import statistics

from mvp.config import load_settings
from mvp.query.retrievers import domain_index
from mvp.schemas import Domain, EvidenceRecord

FOLDER = Path("evaluation/results/calidad_respuestas")
CRITERIA = ("relevancia", "claridad", "completitud", "fidelidad", "citas", "integracion", "insuficiencia")
REVIEW = {
    "P1": (
        (1, 0, 0, 2, 2, None, 1), (2, 2, 2, 2, 2, None, 2),
        "La versión inicial presentó objetivos de estudios. La corrección describe tres procedimientos, sus condiciones y el límite de escala."
    ),
    "P2": (
        (1, 1, 1, 2, 2, None, 1), (2, 2, 2, 2, 2, None, 2),
        "La cita previa terminaba en un valor parcial de un ensayo. La síntesis identifica el procedimiento piloto, sus equipos y el rendimiento reportado."
    ),
    "P3": (
        (1, 0, 1, 2, 2, 1, 1), (2, 2, 2, 2, 2, 2, 2),
        "Antes aparecían dos productos en pasajes dispersos. Ahora se describen tres familias y una variante proteica con tecnologías, contexto de mercado y comprobaciones pendientes."
    ),
    "P4": (
        (1, 1, 1, 2, 2, None, 1), (2, 2, 2, 2, 2, None, 2),
        "La cita previa sobre tamizado describía el final del proceso. La corrección incorpora el pretratamiento, el desengrasado y la obtención del polvo."
    ),
    "P5": (
        (0, 1, 0, None, None, 0, 1), (2, 2, 2, 2, 2, 2, 2),
        "La abstención inicial omitió aplicaciones disponibles. Ahora se diferencian formulación alimentaria, piensos y suplementos, con contexto aduanero y de costos."
    ),
    "P6": (
        (1, 0, 0, 2, 2, 0, 0), (2, 2, 2, 2, 2, 2, 2),
        "Antes se leyó 20 como presupuesto y se mostraron pasajes. Ahora se recuperan los 100 kg diarios y S/ 20 000, se recomienda qué pilotar y se especifican los insumos que faltan para comprobar costos."
    ),
    "P7": (
        (1, 1, 1, None, None, None, 1), (2, 2, 2, 2, 2, None, 2),
        "Ambas versiones se abstuvieron. La corrección explicita datos para calcular rentabilidad y cita la categoría arancelaria para contextualizar sus límites."
    ),
}


def read_run(name):
    return {r["id"]: r for r in json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))}


def citation_audit(row, indexes):
    response = row["response"]
    evidence = {e["evidence_id"]: EvidenceRecord.model_validate(e) for e in response["evidence"]}
    entities = response["claims"] + response.get("options", [])
    refs = set(ref for entity in entities for ref in entity["evidence_ids"])
    valid = 0
    for ref in refs:
        record = evidence[ref]
        idx = indexes[record.domain]
        current = idx.evidence(record.chunk_id) if record.kind != "sql" else None
        valid += bool(idx.source_exists(record) and (
            record.kind == "sql" or (
                current and current.span == record.span and current.locator == record.locator
                and current.doc_id == record.doc_id
            )
        ))
    if "mode" not in response:
        assert all(claim["text"] in evidence[claim["evidence_ids"][0]].span for claim in response["claims"])
    return {"unique": len(refs), "valid": valid, "domain": sorted({str(evidence[ref].domain) for ref in refs})}


def report_stats(rows):
    values = [row["seconds"] for row in rows]
    return {
        "median_seconds": round(statistics.median(values), 3),
        "average_seconds": round(statistics.mean(values), 3),
        "first_query_seconds": values[0],
        "valid_citations": sum(row["valid"] for row in rows),
        "cited_spans": sum(row["unique"] for row in rows),
        "synthesis": sum(row["mode"] == "synthesis" for row in rows),
        "answered": sum(row["status"] == "answered" for row in rows),
        "multi_domain": sum(row["integracion"] == 2 for row in rows),
        "fallback": sum(row["fallback"] for row in rows),
        "llm_calls": sum(row["llm_calls"] for row in rows),
        "llm_errors": sum(row["llm_errors"] for row in rows),
        "quality_means": {
            key: round(statistics.mean(row[key] for row in rows if row[key] is not None), 2)
            for key in CRITERIA
        },
    }


def citations_short(claim, evidence):
    return ", ".join(dict.fromkeys(f"{evidence[key]['doc_id']} {evidence[key]['locator']}" for key in claim["evidence_ids"]))


def add_claims(lines, response, old=False):
    evidence = {ev["evidence_id"]: ev for ev in response["evidence"]}
    options = response.get("options", [])
    shown = set()
    for option in options:
        lines.append(f"- **{option['title']}**. {option['description']} ({citations_short(option, evidence)})")
        shown.add(option["description"])
    for claim in response["claims"]:
        if claim["text"] not in shown:
            text = claim["text"]
            if old:
                text = f"«{text[:125].rstrip()}…»" if len(text) > 125 else f"«{text}»"
            lines.append(f"- {text} ({citations_short(claim, evidence)})")
    lines.extend(f"- {note}" for note in response["limitations"] if note)


def main():
    settings = load_settings()
    indexes = {domain: domain_index(settings, domain) for domain in Domain}
    before, first, second, after = (read_run(name) for name in ("antes", "iteracion_1", "iteracion_2", "despues"))
    rows = []
    cycles = []
    comparison = [
        "# Comparación de respuestas",
        "",
        "Las siete consultas se ejecutaron en el mismo equipo, con los mismos índices activos y modelos. Aquí se muestran las respuestas con sus localizadores. Los registros JSON conservan cada salida completa, la evidencia, los pasos y los tiempos.",
        "",
        "| Caso | Antes (s) | Iteración 1 (s) | Iteración 2 (s) | Versión final (s) |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for cid in REVIEW:
        series = tuple(run[cid]["timings"]["overall"] for run in (before, first, second, after))
        comparison.append(f"| {cid} | " + " | ".join(f"{v:.2f}" for v in series) + " |")
        cycles.append(dict(zip(("antes", "iteracion_1", "iteracion_2", "despues"), [round(t, 3) for t in series])) | {"id": cid})

    for cid, (base_scores, next_scores, reason) in REVIEW.items():
        question = after[cid]["question"]
        comparison.extend(["", f"## {cid}. {question}"])
        for version, result, scores in (("Antes", before[cid], base_scores), ("Después", after[cid], next_scores)):
            response = result["response"]
            audit = citation_audit(result, indexes)
            fallback = bool(result["trace"].get("synthesis_fallback") or
                            any(w.startswith(("Router degradado", "Generación local pendiente")) for w in response["warnings"]))
            item = {
                "id": cid, "version": version.lower(), "status": response["status"],
                "mode": response.get("mode", "citas" if response["claims"] else "abstencion"),
                "seconds": round(result["timings"]["overall"], 3),
                **audit, "fallback": fallback, "llm_calls": len(result["llm_calls"]),
                "llm_errors": sum("error" in call for call in result["llm_calls"]),
                **dict(zip(CRITERIA, scores, strict=True)), "nota_revision_pareada": reason,
            }
            if audit["unique"] != audit["valid"]:
                raise ValueError(f"{cid} tiene referencias sin validar en {version}")
            rows.append(item)
            comparison.extend(["", f"### {version} · {item['seconds']:.2f} s", "", response["answer"], ""])
            add_claims(comparison, response, old=version == "Antes")
        comparison.extend(["", reason])

    with (FOLDER / "04_metricas.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    stats = {
        "cases": len(REVIEW),
        "antes": report_stats(rows[::2]),
        "despues": report_stats(rows[1::2]),
        "cycles_seconds": cycles,
        "rows": rows,
    }
    (FOLDER / "04_metricas.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (FOLDER / "03_comparacion.md").write_text("\n".join(comparison) + "\n", encoding="utf-8")
    print(json.dumps({name: stats[name] for name in ("antes", "despues")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
