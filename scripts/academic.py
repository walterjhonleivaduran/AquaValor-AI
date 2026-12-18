import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from mvp.config import load_settings
from .academic_business import business, data_understanding
from .academic_layout import REFERENCES, document, figure, h, p, table
from .academic_solution import annex, solution
from .academic_diagrams import save as save_diagrams

ROOT = Path(__file__).resolve().parent.parent


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def paper(results, eda, metrics, demos, destination):
    doc = document("Recuperación híbrida de evidencia para valorizar subproductos pesqueros",
                   "Manuscrito de investigación aplicada. Grupo 3, Maestría en IA, UNMSM", cover=False)
    h(doc, "Resumen")
    abstract = (f"El framework del MVP organiza dos dominios y recupera evidencia científica y comercial. "
                f"Se activaron {eda['tech']['active_documents']} documentos técnicos y {eda['econ']['active_documents']} comerciales. "
                "El sistema fusiona rankings documentales y conserva la procedencia de las relaciones y filas SQL.")
    if metrics:
        rrf = metrics["ranking"]["RRF"]
        abstract += (f" En {metrics['cases']} consultas de prueba, RRF obtuvo Hit@5 de {rrf['hit_at_5']:.3f} "
                     f"y MRR@5 de {rrf['mrr_at_5']:.3f}. Estos resultados se refieren al banco documental.")
    p(doc, abstract, "Palabras clave: RAG, recuperación híbrida, subproductos pesqueros, trazabilidad.")
    h(doc, "I. Introducción")
    p(doc, "La transferencia de resultados sobre subproductos exige cotejar especie, fracción, estado, escala y mercado. RAG busca evidencia al responder una consulta [1]. Este trabajo evalúa una arquitectura local para recuperar evidencia verificable y comunicar insuficiencia documental.")
    h(doc, "II. Método y arquitectura")
    p(doc, "Se verificaron originales por SHA-256, se extrajeron pasajes y se ajustaron índices TF-IDF y E5 multilingüe [2]. RRF combina rankings por documento [3]. Las salidas de grafo y SQL conservan procedencia. El contexto recuperado se emplea para que un LLM local seleccione citas exactas. Los corpus originales se describen en los inventarios [4], [5].")
    h(doc, "III. Resultados")
    if metrics:
        table(doc, ("Método", "Hit@5", "R@5", "MRR@5"), [
            (key, f"{row['hit_at_5']:.3f}", f"{row['recall_at_5']:.3f}", f"{row['mrr_at_5']:.3f}")
            for key,row in metrics["ranking"].items()
        ])
        figure(doc, results, "ranking_test.png", "Fig. 1. Comparación reproducible sobre el conjunto de prueba.")
    else:
        p(doc, "Medición de ranking pendiente.")
    if demos:
        citations = [entry for item in demos for entry in item["citations"]]
        p(doc, f"Se ejecutaron {len(demos)} consultas de demostración y se verificaron "
          f"{sum(c['exact'] for c in citations)} de {len(citations)} citas emitidas por coincidencia literal.")
    h(doc, "IV. Discusión y conclusiones")
    p(doc, "El prototipo recupera evidencia con localizadores auditables. El tamaño del banco, la ausencia de doble anotación humana y el carácter dirigido de las consultas limitan la comparación. La evidencia aduanera es agregada. Una validación de campo requiere lotes, estimaciones de costo y revisión sanitaria y comercial. La guarda por reglas reduce el alcance de la evaluación de seguridad frente al modelo oficial.")
    h(doc, "Referencias")
    for i,key in enumerate((12,10,11,6,7),start=1):
        p(doc, f"[{i}] {REFERENCES[key-1]}")
    doc.save(destination)


def bundle(result_dir, destination, final):
    files = [ROOT / name for name in (
        "README.md","THIRD_PARTY_NOTICES.md","pyproject.toml","requirements.lock.txt",
        "Dockerfile","compose.yaml",".env.example",".gitignore",".dockerignore","run_local.ps1",
    )]
    for dirname in ("src","scripts","tests","config","docs","evaluation/benchmark","resources","notebooks"):
        files += [path for path in (ROOT / dirname).rglob("*") if path.is_file()
                  and path.suffix in {".py",".md",".json",".yaml",".csv",".ipynb"}
                  and "__pycache__" not in path.parts and ".egg-info" not in str(path)]
    results = ["eda.json","quality.csv","eda_coverage.png","proceso_referencia.png"]
    if final:
        results += [
            "ranking_test.csv","metrics.json","benchmark_freeze.json","benchmark_anchors.csv",
            "profile.csv","demo.json","ranking_test.png","svd.png","test_run.txt","streamlit_ui.png","streamlit_indicadores.png","flujo_framework.png","citation_url_check.json",
            "nlp_eval.json","nlp_entities.csv","nlp_relations.csv","online_metrics.json","online_cases.json",
        ]
    with ZipFile(destination,"w",compression=ZIP_DEFLATED) as archive:
        for path in sorted(set(files)):
            if path.is_file():
                archive.write(path,path.relative_to(ROOT).as_posix())
        for name in results:
            path = result_dir / name
            if path.is_file():
                archive.write(path,f"evidencias/{name}")
    with ZipFile(destination) as archive:
        assert archive.testzip() is None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    args = parser.parse_args()
    results = load_settings(args.config).output_dir
    eda = read(results / "eda.json")
    if not eda:
        raise FileNotFoundError("Ejecutar scripts.audit antes de generar informes")
    save_diagrams(results)
    metrics = read(results / "metrics.json")
    demos = read(results / "demo.json", [])
    online = read(results / "online_metrics.json")
    output = ROOT / "entregables"
    for folder in ("parcial","final","paper"):
        (output/folder).mkdir(parents=True,exist_ok=True)
    for name in ("parcial","final"):
        folder = output / name
        doc = document("Valorización inteligente de subproductos pesqueros", f"Informe {name} del framework del MVP")
        h(doc, "Alcance del informe")
        p(doc, "Trabajo académico con fuentes públicas y corpus de uso local. Austral Group S.A.A., complejo Coishco, sirve como referencia para formular el caso sectorial. La estructura sigue la rúbrica oficial de Procesamiento de Lenguaje Natural.")
        business(doc,results)
        data_understanding(doc,results,eda)
        if name == "final":
            solution(doc,results,eda,metrics,demos,online)
        h(doc,"Referencias")
        for i,value in enumerate(REFERENCES if name=="final" else REFERENCES[:9],start=1):
            p(doc,f"[{i}] {value}")
        annex(doc,name=="final")
        doc.save(folder/f"P05_Informe_{name.title()}.docx")
        bundle(results,folder/f"P05_Anexos_{name.title()}.zip",name=="final")
    paper(results,eda,metrics,demos,output/"paper"/"P05_Manuscrito.docx")
    print("Informes, manuscrito y anexos escritos.")


if __name__=="__main__":
    main()
