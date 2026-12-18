"""Apply the measured quality update to copies of the current academic documents."""
import json
from pathlib import Path

from docx import Document

from .academic_layout import h, p, table

ROOT = Path(__file__).resolve().parent.parent
EXPERIMENT = ROOT / "evaluation/results/calidad_respuestas"
FINAL_METHOD = (
    "La línea base usaba Qwen3-4B Q4_K_M para seleccionar citas literales. La versión revisada "
    "compone respuestas a partir de fichas con pasajes y localizadores del índice activo. Qwen puede "
    "priorizar la ficha inicial cuando hay varias opciones respaldadas. Un control comprueba cada "
    "anclaje textual, cada referencia y la integridad del esquema [12], [13]."
)
PAPER_METHOD = (
    "La línea base seleccionaba citas exactas con un modelo local. En la versión revisada el modelo "
    "ordena fichas con pasajes verificados cuando existen varias opciones pertinentes. El sistema "
    "compone la respuesta con esas fichas y conserva los fragmentos originales en los detalles."
)


def seconds(value):
    return f"{value:.2f}".replace(".", ",")


def abstract_sentence(stats):
    base, revised = stats["antes"], stats["despues"]
    return (
        f" En una comparación pareada de {stats['cases']} consultas, la versión revisada sintetizó "
        f"{revised['synthesis']} respuestas y se abstuvo ante una solicitud de rentabilidad exacta. "
        f"La latencia mediana pasó de {seconds(base['median_seconds'])} a "
        f"{seconds(revised['median_seconds'])} s."
    )


def add_results(doc, stats, compact=False):
    base, revised = stats["antes"], stats["despues"]
    if not compact:
        h(doc, "7.3. Calidad de las respuestas y latencia", 2)
    p(doc, (
        f"Se compararon {stats['cases']} consultas empresariales con los mismos índices activos "
        "y el mismo Qwen3-4B cuantizado. La línea base emitía citas literales. La versión revisada "
        "sintetiza fichas verificadas y mantiene los fragmentos accesibles desde la respuesta."
    ))
    values = (
        ("Respuestas sintetizadas", str(base["synthesis"]), str(revised["synthesis"])),
        ("Referencias verificadas", f"{base['valid_citations']}/{base['cited_spans']}",
         f"{revised['valid_citations']}/{revised['cited_spans']}"),
        ("Integración en casos pertinentes", f"{base['multi_domain']}/3", f"{revised['multi_domain']}/3"),
        ("Mediana de latencia, s", seconds(base["median_seconds"]), seconds(revised["median_seconds"])),
    )
    table(doc, ("Medición", "Antes", "Después"), values)
    p(doc, (
        "Para anchoveta se describieron el hidrolizado, su variante con Alcalasa, el aceite crudo "
        "y el colágeno de fracciones separadas. La consulta con presupuesto quedó en una recomendación "
        "de ensayo y cotización. La consulta de rentabilidad exacta mantuvo la abstención porque "
        "faltaban costos, inversión, rendimiento y condiciones de venta."
    ))
    if not compact:
        case_notes = (
            "Tres tratamientos para gelatina de piel de tilapia",
            "Hidrólisis piloto, separación y secado de anchoveta",
            "Tres familias de producto y una variante proteica",
            "Pretratamiento y biocalcio de huesos precocidos",
            "Aplicaciones, mercado y costos de hidrolizados",
            "Piloto sujeto a cotizar, con S/ 20 000 declarados",
            "Abstención por datos insuficientes de rentabilidad",
        )
        table(doc, ("Caso", "Resultado posterior", "Antes, s", "Después, s"), [
            (row["id"], note, seconds(row["antes"]), seconds(row["despues"]))
            for row, note in zip(stats["cycles_seconds"], case_notes, strict=True)
        ])
    p(doc, (
        "Las referencias se cotejaron contra el índice activo. La revisión de calidad se hizo "
        "una vez sobre un conjunto dirigido y requiere una réplica con revisión independiente. "
        "La primera consulta incluye el inicio de la recuperación y la carga del generador ocurrió "
        "en distintas consultas. Los tiempos corresponden al equipo local."
    ))
    if not compact:
        p(doc, "Las respuestas, las rúbricas de revisión, las trazas y las pruebas están en evaluation/results/calidad_respuestas.")


def update_final(stats):
    path = ROOT / "entregables/final/P05_Informe_Final.docx"
    doc = Document(path)
    implementation = next(para for para in doc.paragraphs if para.text.startswith("Qwen3-4B Q4_K_M selecciona"))
    implementation.runs[0].text = FINAL_METHOD + " " + implementation.text[implementation.text.index("Se autorizó"):]
    first = next(para for para in doc.paragraphs if para.text.startswith("Coincidencia literal comprobada"))
    first.runs[0].text = "En la demostración inicial se observó " + first.text[0].lower() + first.text[1:]
    latency = next(para for para in doc.paragraphs if para.text.startswith("Latencia en la muestra demostrativa medida"))
    latency.runs[0].text = latency.text.replace("muestra demostrativa medida", "muestra demostrativa inicial")
    location = next(para for para in doc.paragraphs if para.text.startswith("7.3. Interpretación"))
    location.runs[0].text = location.text.replace("7.3.", "7.4.", 1)
    move_results(doc, location, stats)
    return save(doc, path)


def move_results(doc, location, stats, compact=False):
    body = doc._body._element
    original_nodes = list(body)
    add_results(doc, stats, compact)
    for element in list(body):
        if element not in original_nodes:
            location._p.addprevious(element)


def update_paper(stats):
    path = ROOT / "entregables/paper/P05_Manuscrito.docx"
    doc = Document(path)
    abstract = next(para for para in doc.paragraphs if para.text.startswith("El framework del MVP organiza"))
    abstract.add_run(abstract_sentence(stats))
    method = next(para for para in doc.paragraphs if para.text.startswith("Se verificaron originales por SHA-256"))
    method.runs[0].text = method.text.replace(
        "El contexto recuperado se emplea para que un LLM local seleccione citas exactas.", PAPER_METHOD
    )
    demo = next(para for para in doc.paragraphs if para.text.startswith("Se ejecutaron") and "demostración" in para.text)
    demo.runs[0].text = demo.text.replace("consultas de demostración", "consultas de la demostración inicial")
    ranking = next(tab for tab in doc.tables if tab.cell(0, 0).text == "Método")
    for row in ranking.rows[:-1]:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.keep_with_next = True
    location = next(para for para in doc.paragraphs if para.text.startswith("IV. Discusión"))
    move_results(doc, location, stats, compact=True)
    return save(doc, path)


def save(doc, source):
    target = source.with_stem(source.stem + "_Calidad_Respuestas")
    doc.save(target)
    return target


if __name__ == "__main__":
    stats = json.loads((EXPERIMENT / "04_metricas.json").read_text(encoding="utf-8"))
    for output in (update_final(stats), update_paper(stats)):
        print(output)
