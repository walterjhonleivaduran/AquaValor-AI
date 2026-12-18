"""Audit the paired business evaluation against the active source snapshots."""
from collections import Counter
import csv
from decimal import Decimal
import json
import statistics

from mvp.config import load_settings
from mvp.ids import folded
from mvp.query.retrievers import domain_index
from mvp.schemas import Domain, EvidenceRecord
from .evaluate_business import RESULTS

# Editorial review of the archived baseline answers against the registered requirements.
BEFORE_COVERED = {
    "M1": ["process", "parameters"], "M2": ["options"], "M3": [],
    "D1": [], "D2": ["options"], "D3": ["options", "parameters"], "D4": [], "D5": [], "D6": [],
    "R1": [], "R2": ["process", "options"], "R3": [], "R4": [],
}
REFERENCE_OUTPUTS = {"M2": Decimal("37"), "D1": Decimal("14.8"), "R1": Decimal("88.8")}
TITLES = {
    "process": "proceso", "equipment": "equipos", "parameters": "parámetros",
    "options": "comparación de alternativas", "buyers": "compradores", "recommend": "recomendación",
    "quantity": "escenario cuantitativo", "investment": "CAPEX", "profitability": "rentabilidad",
    "novel": "dato específico del estudio", "trade": "comercio exterior",
}


def load_pairs(prefix):
    rows = []
    for split in ("dev", "reserva"):
        path = RESULTS / f"{prefix}_{split}.json"
        rows.extend(json.loads(path.read_text(encoding="utf-8")))
    return {r["id"]: r for r in rows}


def references(response, indexes):
    cited = {ref for control in ("claims", "options", "aspects", "scenarios")
             for item in response.get(control, []) for ref in item["evidence_ids"]}
    indexed = {item["evidence_id"]: EvidenceRecord.model_validate(item) for item in response["evidence"]}
    for ref in cited:
        item = indexed[ref]
        index = indexes[item.domain]
        assert index.source_exists(item), ref
        if item.kind == "chunk":
            retrieved = index.evidence(item.chunk_id)
            assert (retrieved.locator, retrieved.span, retrieved.doc_id) == (item.locator, item.span, item.doc_id), ref
    return cited, indexed


def profile_use(row):
    response = row["response"]
    observed = row.get("profile", {})
    prose = folded(response["answer"] + " " + " ".join(
        response["limitations"] + [item["text"] for item in response.get("aspects", [])] +
        [item.get("suitability") or "" for item in response["options"]]
    ))
    used = []
    for key in ("budget", "quantity_value", "location", "state", "business_goal", "constraints"):
        value = observed.get(key, {}).get("value")
        if value is None:
            continue
        if key in {"budget", "quantity_value"}:
            sample = format(float(value), "g").replace(".", ",")
            if sample in prose.replace(" ", "") or (key == "quantity_value" and response.get("scenarios")):
                used.append(key)
        elif key in ("location", "state") and folded(value) in prose:
            used.append(key)
        elif key == "business_goal" and "contrasta la muestra con fabricantes" in prose:
            used.append(key)
        elif key == "constraints" and "restriccion declarada" in prose:
            used.append(key)
    for key in ("available_equipment", "unavailable_equipment"):
        if any(folded(entry["value"]) in prose for entry in observed.get(key, [])):
            used.append(key)
    return used


def audit(row, version, indexes):
    cid = row["id"]
    response = row["response"]
    cited, indexed = references(response, indexes)
    aspects = {part["intent"]: part for part in response.get("aspects", [])}
    expected = set(row["expected"])
    if version == "antes":
        covered = set(BEFORE_COVERED[cid])
    else:
        covered = expected & {
            k for k, v in aspects.items() if v["status"] != "insufficient"
            or k in {"buyers", "investment", "profitability", "quantity"}
        }
    scenario = response.get("scenarios", [])
    checked = cid in REFERENCE_OUTPUTS and bool(scenario)
    if checked:
        for item in scenario:
            amount = Decimal(str(item["input_kg"])) * Decimal(str(item["rate_percent"])) / 100
            assert amount == Decimal(str(item["output_kg"])) == REFERENCE_OUTPUTS[cid], cid
    return dict(
        id=cid, conjunto=row["split"], version=version, tiempo_s=round(row["timings"]["overall"], 3),
        esperadas=len(expected), detectadas=len(expected & set(row["plan"].get("aspects", []))) if version != "antes" else None,
        resueltas=len(covered), intenciones_cubiertas=", ".join(k for k in row["expected"] if k in covered),
        parciales=sum(part["status"] == "conditional" for part in aspects.values()),
        insuficiencias=sum(part["status"] == "insufficient" for part in aspects.values()),
        perfil_utilizado=", ".join(profile_use(row)), citas=len(cited),
        fuentes_economicas_candidatas=len({item["doc_id"] for item in row["candidates"] if item["domain"] == "econ"}),
        fuentes_economicas_citadas=len({indexed[i].doc_id for i in cited if indexed[i].domain == "econ"}),
        recomendacion_piloto=any(part["intent"] == "recommend" and "recomiendo" in folded(part["text"]) for part in aspects.values()),
        escenario_verificado=checked,
        salida_kg=scenario[0]["output_kg"] if scenario else None,
        llamadas_llm=len(row["llm_calls"]), esquemas_llm=", ".join(call["schema"] for call in row["llm_calls"]),
        respaldo=row["trace"].get("synthesis_fallback") or "",
        modo=response["mode"], estado=response["status"],
    )


def summary(rows):
    return dict(
        casos=len(rows), suma_intenciones_esperadas=sum(r["esperadas"] for r in rows),
        suma_intenciones_resueltas=sum(r["resueltas"] for r in rows),
        mediana_s=round(statistics.median(r["tiempo_s"] for r in rows), 3),
        citas_verificadas=sum(r["citas"] for r in rows),
        calculos_verificados=sum(r["escenario_verificado"] for r in rows),
        recomendaciones=sum(r["recomendacion_piloto"] for r in rows),
        casos_con_llm=sum(r["llamadas_llm"] > 0 for r in rows),
        llamadas_llm=sum(r["llamadas_llm"] for r in rows),
        casos_con_respaldo=sum(bool(r["respaldo"]) for r in rows),
        modos=dict(Counter(r["modo"] for r in rows)),
    )


def markdown(pairs):
    lines = [
        "# Comparación de la segunda optimización", "",
        "Las cuatro consultas de reserva se conservaron aparte durante los ajustes. Cada registro JSON incluye la respuesta completa, el perfil, la recuperación y las llamadas al modelo.", "",
        "| Caso | Grupo | Aspectos resueltos antes | Aspectos resueltos después | Línea base (s) | Versión final (s) |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for base, before, final, after in pairs:
        lines.append(f"| {base['id']} | {base['split']} | {before['resueltas']}/{before['esperadas']} | "
                     f"{after['resueltas']}/{after['esperadas']} | {before['tiempo_s']:.2f} | {after['tiempo_s']:.2f} |")
    for base, before, final, after in pairs:
        response = final["response"]
        lines += ["", f"## {base['id']}. {base['query']}", "", "Aspectos esperados. " +
                  ", ".join(TITLES[k] for k in base["expected"]) + ".", "", f"**Antes.** {base['response']['answer']}",
                  "", f"**Después.** {response['answer']}", ""]
        for part in response["aspects"]:
            if part["text"] != response["answer"]:
                lines.append(f"- **{TITLES[part['intent']].capitalize()}.** {part['text']}")
        for scenario in response["scenarios"]:
            lines.append(f"- Masa declarada {scenario['input_kg']:g} kg × {scenario['rate_percent']:g} % = "
                         f"{scenario['output_kg']:g} kg. {scenario['reported_basis']} {scenario['assumption']}")
        if response["options"]:
            lines.append("- Variantes. " + ", ".join(item["title"] for item in response["options"]) + ".")
        if after["respaldo"]:
            lines.append("- Respaldo observado. " + after["respaldo"] + ".")
    return "\n".join(lines) + "\n"


def main():
    settings = load_settings()
    indexes = {domain: domain_index(settings, domain) for domain in Domain}
    before, after = map(load_pairs, ("antes", "despues"))
    assert set(before) == set(after)
    pairs = [(old, audit(old, "antes", indexes), after[cid], audit(after[cid], "despues", indexes))
             for cid, old in before.items()]
    results = [row for _, base, _, final in pairs for row in (base, final)]
    with (RESULTS / "04_metricas.csv").open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    report = {
        "todos": {v: summary([r for r in results if r["version"] == v]) for v in ("antes", "despues")},
        "reserva": {v: summary([r for r in results if r["version"] == v and r["conjunto"] == "reserva"])
                    for v in ("antes", "despues")},
    }
    (RESULTS / "04_metricas.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (RESULTS / "03_comparacion.md").write_text(markdown(pairs), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
