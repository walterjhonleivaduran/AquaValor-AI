import argparse
import json
from pathlib import Path
import time
from unittest.mock import patch

from mvp.config import load_settings
from mvp.query.generation import LocalGenerator
from mvp.query.workflow import execute

BANK = Path("evaluation/benchmark/segunda_optimizacion.json")
RESULTS = Path("evaluation/results/segunda_optimizacion")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--split", choices=["desarrollo", "reserva", "todos"], default="desarrollo")
    parser.add_argument("--cases", nargs="+")
    args = parser.parse_args()
    settings = load_settings()
    bank = json.loads(BANK.read_text(encoding="utf-8"))
    previous = LocalGenerator.receive
    calls = []

    def measured(self, system, payload, schema, max_tokens, deadline, *extra, **options):
        start = time.perf_counter()
        call = {"schema": schema.__name__, "max_tokens": max_tokens}
        try:
            result = previous(self, system, payload, schema, max_tokens, deadline, *extra, **options)
            call["result"] = result.model_dump(mode="json")
            return result
        except Exception as error:
            call["error"] = type(error).__name__
            call["detail"] = str(error)[:300]
            raise
        finally:
            call["seconds"] = round(time.perf_counter() - start, 3)
            calls.append(call)

    rows = []
    RESULTS.mkdir(parents=True, exist_ok=True)
    with patch.object(LocalGenerator, "receive", measured):
        for case in bank:
            if args.split != "todos" and case["split"] != args.split:
                continue
            if args.cases and case["id"] not in args.cases:
                continue
            calls.clear()
            state = execute(settings, case["query"])
            response = state["response"].model_dump(mode="json")
            entry = dict(case, response=response, timings=state["timings"], trace=state.get("trace", {}),
                         llm_calls=calls.copy(), attempts=state.get("attempts"), quality=state.get("quality"),
                         candidates=[item.model_dump(mode="json") for item in state.get("candidates", [])])
            for field in ("plan", "profile"):
                if field in state:
                    entry[field] = state[field].model_dump(mode="json")
            rows.append(entry)
            (RESULTS / f"{args.label}.json").write_text(
                json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
            )
            print(case["id"], response["status"], response["mode"],
                  round(state["timings"]["overall"], 2), [c["schema"] for c in calls], flush=True)


if __name__ == "__main__":
    main()
