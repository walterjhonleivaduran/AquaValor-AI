import argparse
import json
from pathlib import Path
import time
from unittest.mock import patch

from mvp.config import load_settings
from mvp.query.generation import LocalGenerator
from mvp.query.workflow import execute

CASES = [
    ("P1", "¿Cómo puedo obtener gelatina a partir de piel de tilapia?"),
    ("P2", "¿Qué proceso se estudió para obtener hidrolizado proteico de residuos frescos de anchoveta?"),
    ("P3", "Tengo una empresa pesquera que genera residuos de anchoveta. ¿Qué productos de valor comercial podría obtener y qué tecnología necesitaría?"),
    ("P4", "¿Cómo puedo obtener biocalcio a partir de huesos de atún?"),
    ("P5", "¿Qué oportunidades comerciales existen para los hidrolizados proteicos de pescado?"),
    ("P6", "Tengo 100 kg diarios de residuos de anchoveta y un presupuesto de S/ 20 000. ¿Qué alternativa podría evaluar?"),
    ("P7", "¿Cuál es la rentabilidad exacta de producir gelatina de tilapia en Perú?"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--config", default="config/settings.yaml")
    parser.add_argument("--cases", nargs="*")
    parser.add_argument("--output", default="evaluation/results/calidad_respuestas")
    args = parser.parse_args()
    path = Path(args.output)
    path.mkdir(parents=True, exist_ok=True)
    settings = load_settings(args.config)
    original = LocalGenerator.receive
    calls = []

    def observe(self, system, data, schema, max_tokens, deadline, *other, **kwargs):
        ts = time.perf_counter()
        rec = {"schema": schema.__name__, "max_tokens": max_tokens, "context": self.context}
        try:
            answer = original(self, system, data, schema, max_tokens, deadline, *other, **kwargs)
            rec["result"] = answer.model_dump(mode="json")
            return answer
        except Exception as exc:
            rec["error"] = type(exc).__name__
            rec["detail"] = str(exc)[:300]
            raise
        finally:
            rec["seconds"] = round(time.perf_counter()-ts, 4)
            calls.append(rec)
    rows = []
    with patch.object(LocalGenerator, "receive", observe):
        for cid, question in CASES:
            if args.cases and cid not in args.cases:
                continue
            calls.clear()
            state = execute(settings, question)
            payload = state["response"].model_dump(mode="json")
            plan = state.get("plan")
            item = {
                "id": cid, "question": question, "response": payload,
                "plan": plan.model_dump(mode="json") if plan else None,
                "profile": state["profile"].model_dump(mode="json") if "profile" in state else None,
                "candidates": [e.model_dump(mode="json") for e in state.get("candidates", [])],
                "selected_evidence": [e.model_dump(mode="json") for e in state.get("evidence", [])],
                "attempts": state.get("attempts"), "quality": state.get("quality"),
                "timings": state.get("timings"), "llm_calls": calls.copy(),
                "trace": state.get("trace", {}),
            }
            rows.append(item)
            (path / f"{args.label}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2)+"\n",encoding="utf-8")
            print(cid,payload["status"],round(state["timings"]["overall"],2),
                  [(c["schema"],round(c["seconds"],2),c.get("error")) for c in calls],flush=True)


if __name__=="__main__":
    main()
