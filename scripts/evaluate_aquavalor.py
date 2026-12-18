"""Run comparable local evaluations without overwriting earlier results."""
import argparse
import json
from pathlib import Path
import statistics
import time
from unittest.mock import patch

from mvp.config import load_settings
from mvp.query.generation import LocalGenerator
from mvp.query.workflow import execute
from scripts.evaluate_answer_quality import CASES

OUTPUT = Path("evaluation/results/tercera_optimizacion")


def load_bank(name):
    return json.loads(Path(f"evaluation/benchmark/{name}.json").read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("label")
    parser.add_argument("--reserve", action="store_true")
    parser.add_argument("--manual", action="store_true")
    parser.add_argument("--adjustment", action="store_true")
    args = parser.parse_args()
    new = load_bank("tercera_optimizacion")
    if args.reserve:
        cases = [case for case in new if case["split"] == "reserva"]
    elif args.manual:
        cases = [case for case in new if case["split"] == "manual"]
    elif args.adjustment:
        cases = [case for case in new if case["split"] == "ajuste"]
    else:
        cases = [
            *[case for case in new if case["split"] == "manual"],
            *[dict(id=key, query=query) for key, query in CASES],
            *load_bank("segunda_optimizacion"),
        ]
    settings = load_settings()
    rows, calls = [], []
    original = LocalGenerator.receive

    def measure(self, system, payload, schema, max_tokens, deadline, *extra, **options):
        start = time.monotonic()
        try:
            return original(self, system, payload, schema, max_tokens, deadline, *extra, **options)
        finally:
            calls.append({"schema": schema.__name__, "seconds": round(time.monotonic() - start, 3)})

    OUTPUT.mkdir(parents=True, exist_ok=True)
    with patch.object(LocalGenerator, "receive", measure):
        for case in cases:
            calls.clear()
            state = execute(settings, case["query"])
            response = state["response"]
            keys = {e.evidence_id for e in response.evidence}
            used = {key for group in (response.claims, response.options, response.aspects, response.scenarios)
                    for entry in group for key in entry.evidence_ids}
            plan = state.get("plan")
            rows.append({**case, "response": response.model_dump(mode="json"),
                         "timings": state["timings"], "trace": state.get("trace", {}),
                         "plan": plan.model_dump(mode="json") if plan else None,
                         "candidates": [e.model_dump(mode="json") for e in state.get("best_evidence", [])],
                         "llm_calls": calls.copy(), "linked": used <= keys,
                         "resolved": sum(a.status != "insufficient" for a in response.aspects)})
            (OUTPUT / f"{args.label}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                                                      encoding="utf-8")
            print(case["id"], response.status, response.mode, round(state["timings"]["overall"], 3), flush=True)
    durations = [r["timings"]["overall"] for r in rows]
    print(f"n={len(rows)}, primera={durations[0]:.3f}s, mediana posteriores={statistics.median(durations[1:]):.3f}s")


if __name__ == "__main__":
    main()
