"""Validate citations and balances in the paired evaluation."""
from collections import Counter
import csv
from decimal import Decimal
import json
import statistics

from mvp.config import load_settings
from mvp.query.retrievers import domain_index
from mvp.schemas import Domain, EvidenceRecord
from scripts.evaluate_aquavalor import OUTPUT


def measure(row, label, indexes):
    response = row["response"]
    evidence = {item["evidence_id"]: EvidenceRecord.model_validate(item) for item in response["evidence"]}
    used = {key for group in ("claims", "options", "aspects", "scenarios")
            for item in response[group] for key in item["evidence_ids"]}
    for option in response["options"]:
        used.update(key for note in option.get("applications", []) + option.get("details", [])
                    for key in note["evidence_ids"])
    for key in used:
        item = evidence[key]
        index = indexes[item.domain]
        assert index.source_exists(item), key
        if item.kind == "chunk":
            assert index.evidence(item.chunk_id).span == item.span, key
    for scenario in response["scenarios"]:
        calculated = Decimal(str(scenario["input_kg"])) * Decimal(str(scenario["rate_percent"])) / 100
        assert abs(calculated - Decimal(str(scenario["output_kg"]))) <= Decimal("0.00000001"), row["id"]
    expected = set(row.get("expected", []))
    handled = {part["intent"] for part in response["aspects"]
               if part["status"] != "insufficient"
               or part["intent"] in {"buyers", "investment", "profitability", "quantity"}}
    times = row["timings"]
    return {
        "etapa": label, "caso": row["id"], "estado": response["status"], "modo": response["mode"],
        "segundos": round(times["overall"], 3), "router_s": round(times.get("router", 0), 3),
        "recuperacion_s": round(times.get("retrieval", 0), 3), "generacion_s": round(times.get("generation", 0), 3),
        "llamadas_qwen": len(row["llm_calls"]), "esperados": len(expected), "tratados": len(expected & handled),
        "aspectos": " · ".join(f"{part['intent']}={part['status']}" for part in response["aspects"]),
        "citas_cotejadas": len(used),
        "fuentes_econ_citadas": len({evidence[key].doc_id for key in used if evidence[key].domain == "econ"}),
        "calculos_comprobados": len(response["scenarios"]),
    }


def main():
    settings = load_settings()
    indexes = {domain: domain_index(settings, domain) for domain in Domain}
    groups, records = {}, []
    for label in ("antes", "despues", "ajuste", "reserva"):
        data = json.loads((OUTPUT / f"{label}.json").read_text(encoding="utf-8"))
        results = [measure(row, label, indexes) for row in data]
        warm = [row["segundos"] for row in results[1:]]
        groups[label] = {
            "casos": len(results), "primera_consulta_s": results[0]["segundos"],
            "mediana_posteriores_s": round(statistics.median(warm), 3),
            "min_max_posteriores_s": [min(warm), max(warm)],
            "estados": dict(Counter(row["estado"] for row in results)),
            "modos": dict(Counter(row["modo"] for row in results)),
            **{key: sum(row[key] for row in results) for key in
               ("llamadas_qwen", "esperados", "tratados", "citas_cotejadas", "fuentes_econ_citadas",
                "calculos_comprobados")},
        }
        records.extend(results)
    (OUTPUT / "04_metricas.json").write_text(json.dumps(groups, ensure_ascii=False, indent=2), encoding="utf-8")
    with (OUTPUT / "04_metricas.csv").open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


if __name__ == "__main__":
    main()
