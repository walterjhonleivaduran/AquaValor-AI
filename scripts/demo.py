import argparse
import time

from mvp.config import load_settings
from mvp.ids import atomic_json
from mvp.query.workflow import DEMO_CASES, execute


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    parser.add_argument("--case", choices=list(DEMO_CASES), action="append")
    parser.add_argument("--query")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args()
    settings = load_settings(args.config)
    pairs = [(None, args.query)] if args.query else [(key, DEMO_CASES[key]) for key in args.case or DEMO_CASES]
    evidence = []
    for key, query in pairs:
        state = execute(settings, query)
        result = state["response"]
        print(query, result.status, f"{state['timings']['overall']:.2f}s", flush=True)
        for claim in result.claims:
            print("   ", claim.text, claim.evidence_ids, flush=True)
        for note in result.warnings:
            print("   ", note, flush=True)
        sources = {row.evidence_id: row for row in result.evidence}
        evidence.append({
            "case": key or "consulta", "status": result.status, "attempts": state.get("attempts", 0),
            "seconds": state["timings"], "trace_id": result.trace_id, "claims": len(result.claims),
            "citations": [
                {"id": identifier, "doc": sources[identifier].doc_id, "url": str(sources[identifier].url),
                 "locator": sources[identifier].locator, "exact": claim.text in sources[identifier].span}
                for claim in result.claims for identifier in claim.evidence_ids if identifier in sources
            ],
            "warnings": result.warnings, "clinical_or_commercial_validation": False,
            "plan": state["plan"].model_dump(mode="json", exclude={"query"}) if "plan" in state else None,
        })
    if args.save:
        if args.query:
            raise SystemExit("El registro reproducible acepta solo casos de demostración predefinidos")
        atomic_json(settings.output_dir / "demo.json", evidence)


if __name__ == "__main__":
    main()
