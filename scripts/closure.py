import argparse
import json
from pathlib import Path
import shutil

from mvp.config import load_settings

BASE = Path(__file__).resolve().parent.parent


def read(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config")
    args = parser.parse_args()
    settings = load_settings(args.config)
    folder = settings.output_dir
    eda = read(folder/"eda.json",{})
    ranking = read(folder/"metrics.json",{})
    nlp = read(folder/"nlp_eval.json",{})
    online = read(folder/"online_metrics.json",{})
    demo = read(folder/"demo.json",[])
    freeze = read(folder/"benchmark_freeze.json",{})
    test = folder/"test_run.txt"
    browser = read(BASE/"logs"/"browser_check.json",{})
    lines = [
        "# Informe de cierre del framework del MVP", "",
        "## Ejecución y configuración", "",
        "Windows 11 x64, Ryzen 5 2600, 6 núcleos y Python 3.12.14. PyTorch CPU 2.8.0 y llama-cpp-python 0.3.18. "
        "Se mantuvo Qwen3-4B Q4_K_M con la revisión y el SHA-256 del manifiesto. "
        "La rueda 0.3.38 produjo 0xC000001D al inicializar el backend. La 0.3.18 se verificó con una generación real.", "",
        "Guardas por reglas habilitadas por autorización expresa del usuario. "
        "Prompt Guard 2 devolvió HTTP 401 sin acceso oficial. La configuración distribuida conserva el modo estricto y "
        "el perfil local usa el modo autorizado. Para acelerar CPU se acotó la salida del LLM a identificadores de citas "
        "y el backend comprueba las subcadenas y la procedencia.", "",
        "Docker detectado en PATH: "+("sí" if shutil.which("docker") else "no")+". Dockerfile y Compose quedan disponibles. "
        "La construcción, arranque y persistencia en contenedor quedan pendientes de verificación.", "",
        "## Corpus y preparación", "",
        "| Dominio | Archivos cotejados | Documentos activos | Pasajes | Relaciones | Versión |", "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for key, record in eda.items():
        lines.append(f"| {key} | {record['archived_files']} | {record['active_documents']} | {record['indexed_chunks']} | "
                     f"{record['manifest_stats']['relations']} | {record['version']} |")
    if eda:
        lines.extend(["", "La huella del archivo, el localizador original y los flags de extracción quedan en registros privados. "
                      f"Se publicaron en la base local {eda['econ']['manifest_stats']['structured_rows']} observaciones Eurostat. "
                      "Los otros archivos de datos se perfilaron como insumos, con separación de filas CSV irregulares. "
                      "S012 conserva la referencia y queda fuera de explotación por condiciones de reutilización pendientes.", ""])
        for key,value in eda.items():
            lines.append(f"- {key}. Ingesta {value['ingest_seconds']:.2f} s, indexación {value['index_seconds']:.2f} s "
                         f"y {value['bytes']:,} bytes de SQLite e índices activos. Pasajes fuera del límite E5: {value['e5_exclusions']}.")
    lines.extend(["", "## Evidencia de evaluación", ""])
    if ranking:
        lines.extend([
            f"Se congelaron {freeze['queries']} consultas y se verificaron {freeze['verified_anchors']} anclas. "
            f"El conjunto de prueba tiene {ranking['cases']} consultas. "
            "Se compararon representaciones sobre el mismo corpus y los mismos juicios.", "",
            "| Método | Hit@5 | Recall@5 | MRR@5 | p95 recuperación, s |",
            "| --- | ---: | ---: | ---: | ---: |",
        ])
        for method,result in ranking["ranking"].items():
            lines.append(f"| {method} | {result['hit_at_5']:.3f} | {result['recall_at_5']:.3f} | {result['mrr_at_5']:.3f} | {ranking['timing_seconds'][method]['p95']:.3f} |")
        prof=ranking["profile"]
        lines.extend(["", f"Perfil: {prof['correct']}/{prof['fields']} campos evaluados en {prof['cases']} casos.", ""])
    if nlp:
        e=nlp["entities"]
        rel=nlp["relations"]
        lines.extend([f"Entidades: {e['tp']}/{e['gold']} menciones anotadas y {e['predicted']} predicciones en {nlp['spans']} tramos. "
                      f"Relaciones: {rel['tp']}/{rel['gold']} tuplas anotadas y {rel['predicted']} predicciones. "
                      "El pequeño número de tuplas impide generalizar la métrica.", ""])
    if online:
        lines.extend([f"Demostración: {online['cases']} casos, {online['exact_citations']}/{online['citations']} citas con coincidencia literal. "
                      f"Latencia p50 {online['p50_seconds']:.2f} s y p95 {online['p95_seconds']:.2f} s. "
                      f"F1 micro del router final en intención por dominio: {online['router_f1_micro']:.3f}.", ""])
    if demo:
        lines.extend(["| Caso | Estado | Citas | Tiempo, s |", "| --- | --- | ---: | ---: |"])
        for item in demo:
            lines.append(f"| {item['case']} | {item['status']} | {len(item['citations'])} | {item['seconds']['overall']:.2f} |")
        lines.append("")
    if test.exists():
        lines.append("Pruebas automatizadas: "+test.read_text(encoding="utf-8").strip()+".")
    urls = read(folder/"citation_url_check.json", [])
    if urls:
        lines.append(f"Se comprobó el acceso HTTP a {sum(item['resolved'] or item.get('resolved_with_alternate',False) for item in urls)} de {len(urls)} fuentes distintas, incluido el enlace alternativo oficial del ITP. "
                     "El manifiesto permite localizar la copia privada aun cuando la web del custodio no responda.")
    if browser.get("result")=="passed":
        lines.append("La interfaz se probó en Chromium con una consulta escrita y enlace de fuente de respuesta. La captura está en evaluation/results/streamlit_ui.png.")
    if (folder/"streamlit_indicadores.png").is_file():
        lines.append("El tablero de indicadores se verificó en Chromium. La captura está en evaluation/results/streamlit_indicadores.png.")
    lines.extend([
        "", "## Estado de las decisiones", "",
        "| Decisión | Estado y evidencia |", "| --- | --- |",
        "| 01 | Git local y manifiestos, SHA-256 y activación de instantáneas. |",
        "| 02 | Ingesta de ambos dominios e instantáneas. OECE queda condicionado a pertinencia y permiso. |",
        "| 03 | Extracción PDF, HTML y XML JATS. OCR y tablas complejas requieren contraste adicional. |",
        "| 04 | Dos SQLite y catálogo SQL Eurostat. Los demás datasets tienen perfil de datos. |",
        "| 05 | Lingua, spaCy y protección de patrones. Subconjuntos AGROVOC, ASFIS, WoRMS y ChEBI versionados. |",
        "| 06 | Fragmentación por página, bloque y oración. Validación de límites de E5. |",
        "| 07 | TF-IDF productivo, SVD exploratorio y comparación BoW separada. |",
        "| 08 | E5 local con vectores L2 de 384 dimensiones. |",
        "| 09 | EntityRuler y DependencyMatcher. Evaluación dirigida de entidades y relaciones. |",
        "| 10 | NetworkX multiarista, reconstruido desde SQLite. |",
        "| 11 | Reglas locales autorizadas. Modelo Prompt Guard 2 pendiente de acceso. |",
        "| 12 | Perfil híbrido con captura explícita y origen. Se evaluaron casos de campos. |",
        "| 13 | LangGraph, clasificador Qwen y validación del plan con catálogo cerrado. |",
        "| 14 | RRF a nivel de documento y dominio, con scores por método. |",
        "| 15 | Adaptadores LlamaIndex y contexto con procedencia. |",
        "| 16 | Reintentos limitados y abstención cuando la evidencia sigue insuficiente. |",
        "| 17 | MCDA y semáforo de cobertura. Aplicabilidad y costos de planta pendientes. |",
        "| 18 | Qwen3-4B ejecutado en CPU con el motor fijado. |",
        "| 19 | Validación literal de citas e IDs, con advertencias de límites. |",
        "| 20 | Streamlit local, tarjetas, fuentes, comparación y tablero. |",
        "| 21 | Evaluación documental, EDA, diez dimensiones y pruebas. Segunda anotación humana pendiente. |",
        "| 22 | Dependencias fijadas, Git local y archivos de contenedor. Docker pendiente de daemon y prueba. |",
        "", "## Reproducción y entregables", "",
        "1. Ejecutar scripts.bootstrap_models con las revisiones fijadas y acceso legítimo.",
        "2. Ejecutar scripts.ingest para tech y econ y luego scripts.build_indexes --domain all.",
        "3. Ejecutar pytest, scripts.evaluate --split test, scripts.audit, scripts.evaluate_nlp y scripts.demo --save.",
        "4. Ejecutar scripts.online_metrics y scripts.academic para regenerar la entrega. La guía detallada está en README.md y docs/manual.md.",
        "",
        "Los informes parcial y final, sus anexos y el manuscrito están en entregables. Las carátulas incluyen controles de Word editables para completar los nombres por instrucción del usuario. La empresa se emplea como caso público académico. Se preservan los archivos originales y el repositorio permanece local.",
        "",
        "Quedan pendientes la validación independiente de evidencia por especialistas, las pruebas en Docker y la autorización de acceso al modelo de guarda oficial. Se registraron los límites de permisos y cobertura para cualquier uso ulterior.",
    ])
    destination = BASE/"entregables"/"INFORME_CIERRE.md"
    destination.write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(destination)


if __name__=="__main__":
    main()
