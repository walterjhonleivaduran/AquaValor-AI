import argparse
import json

import numpy as np

from mvp.config import load_settings
from mvp.ids import atomic_json

EXPECTED = {
    "tilapia": ["tech"], "anchoveta": ["tech"], "atun": ["tech"],
    "comercio": ["econ"], "mixta": ["tech","econ"], "precio": ["econ"], "sin_evidencia": [],
}


def metric(folder):
    demos = json.loads((folder/"demo.json").read_text(encoding="utf-8"))
    if not demos:
        raise ValueError("No hay trazas de demostración")
    citations = [citation for item in demos for citation in item["citations"]]
    rows = []
    for item in demos:
        if item["case"] not in EXPECTED:
            continue
        expected = set(EXPECTED[item["case"]])
        predicted = set(item["plan"]["domains"]) if item["plan"] and item["plan"]["intent"] != "unknown" else set()
        rows.append({"case":item["case"],"router_expected":sorted(expected),"router_actual":sorted(predicted),
                     "tp":len(expected & predicted),"fp":len(predicted-expected),"fn":len(expected-predicted)})
    tp,fp,fn = (sum(row[key] for row in rows) for key in ("tp","fp","fn"))
    times = [item["seconds"]["overall"] for item in demos]
    data = {"cases":len(demos),"p50_seconds":float(np.percentile(times,50)),
            "p95_seconds":float(np.percentile(times,95)),
            "citations":len(citations),"exact_citations":sum(item["exact"] for item in citations),
            "router_f1_micro":2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
            "router_labeled_cases":len(rows),"router_tp":tp,"router_fp":fp,"router_fn":fn,
            "scope":"Etiquetas de dominio por intención de la consulta. Se evaluó el router final con sus controles deterministas."}
    atomic_json(folder/"online_metrics.json",data)
    atomic_json(folder/"online_cases.json",rows)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    print(json.dumps(metric(load_settings(parser.parse_args().config).output_dir),ensure_ascii=False))
