from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


def document(title, subtitle, cover=True):
    doc = Document()
    doc.core_properties.title = title
    doc.core_properties.author = "Grupo 3, Maestría en Inteligencia Artificial, UNMSM"
    for name, points in (("Normal",12), ("Title",19), ("Heading 1",15), ("Heading 2",13), ("Caption",10)):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.size = Pt(points)
        style.font.color.rgb = RGBColor(0,0,0)
        style.paragraph_format.space_after = Pt(6)
        if name == "Normal":
            style.paragraph_format.line_spacing = 1.1
    for border in doc.styles["Title"].element.xpath("./w:pPr/w:pBdr/w:bottom"):
        border.set(qn("w:val"), "nil")
    section = doc.sections[0]
    section.header.paragraphs[0].add_run("UNMSM. Procesamiento de Lenguaje Natural").font.size = Pt(9)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    if cover:
        for line in ("Universidad Nacional Mayor de San Marcos", "Facultad de Ingeniería de Sistemas e Informática",
                     "Unidad de Posgrado", "Maestría en Inteligencia Artificial"):
            center(doc.add_paragraph(line))
        doc.add_paragraph()
        center(doc.add_paragraph(title, "Title"))
        for line in (subtitle, "Curso de Procesamiento de Lenguaje Natural", "Docente: Saúl Sebastian Ascue Silva",
                     "Grupo 3", "Lima, Perú", "Diciembre de 2026"):
            center(doc.add_paragraph(line))
        para = doc.add_paragraph("Integrantes del Grupo 3")
        center(para)
        para.paragraph_format.keep_with_next = True
        for index in range(1, 7):
            para = doc.add_paragraph()
            center(para)
            control = OxmlElement("w:sdt")
            properties = OxmlElement("w:sdtPr")
            alias = OxmlElement("w:alias")
            alias.set(qn("w:val"), f"Nombre completo del integrante {index}")
            tag = OxmlElement("w:tag")
            tag.set(qn("w:val"), f"grupo3_nombre_{index}")
            properties.extend((alias, tag, OxmlElement("w:text")))
            content = OxmlElement("w:sdtContent")
            run = OxmlElement("w:r")
            text = OxmlElement("w:t")
            text.text = f"[Nombre completo del integrante {index}]"
            run.append(text)
            content.append(run)
            control.extend((properties, content))
            para._p.append(control)
        doc.add_page_break()
    else:
        doc.add_paragraph(title, "Title")
        doc.add_paragraph(subtitle)
    return doc


def center(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER


def p(doc, *items):
    for item in items:
        doc.add_paragraph(item)


def h(doc, title, level=1):
    doc.add_heading(title, level)


def table(doc, cols, rows):
    tab = doc.add_table(rows=1, cols=len(cols))
    tab.style = "Light Shading Accent 1"
    for cell, value in zip(tab.rows[0].cells, cols, strict=True):
        cell.text = str(value)
    tab.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    for record in rows:
        row = tab.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for cell, value in zip(row.cells, record, strict=True):
            cell.text = str(value)
    for row in tab.rows:
        for cell in row.cells:
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_after = Pt(3)
                paragraph.paragraph_format.space_before = Pt(1)
                for run in paragraph.runs:
                    run.font.name = "Times New Roman"
                    run.font.size = Pt(10)
    return tab


def figure(doc, folder, name, caption):
    path = folder / name
    if path.exists():
        para = doc.add_paragraph()
        para.paragraph_format.keep_with_next = True
        center(para)
        para.add_run().add_picture(str(path), width=Inches(5.8))
        doc.add_paragraph(caption, "Caption")


REFERENCES = [
    "Ministerio de la Producción, «PRODUCE: PBI del sector Pesca creció 24,9 % durante el 2024 por el impulso de la anchoveta», 2025. https://www.gob.pe/institucion/produce/noticias/1100218-produce-pbi-del-sector-pesca-crecio-24-9-durante-el-2024-por-el-impulso-de-la-anchoveta",
    "Ministerio del Ambiente, Decreto Legislativo N.º 1278. Ley de Gestión Integral de Residuos Sólidos, 2016. https://www.gob.pe/es/institucion/minam/normas-legales/3610-1278",
    "Austral Group S.A.A., Estados financieros auditados al 31 de diciembre de 2025 y de 2024, nota 1. https://www.austral.com.pe/wp-content/uploads/2026/03/EEFF-AUDITADOS-2025.pdf",
    "Ministerio de la Producción, Resolución Directoral N.º 326-2025-PRODUCE/DGPCHDI, 15 abr. 2025. https://www.gob.pe/institucion/produce/normas-legales/6708695-326-2025-produce-dgpchdi",
    "Austral Group S.A.A., «Austral Group consolida avances en sostenibilidad con foco en descarbonización y economía circular», jun. 2026. https://www.austral.com.pe/austral-group-consolida-avances-en-sostenibilidad-con-foco-en-descarbonizacion-y-economia-circular/",
    "Grupo 3, P05. Inventario del corpus técnico-científico, corpus documental y manifiesto, corte del 15 dic. 2026. Material de trabajo de la UNMSM.",
    "Grupo 3, Inventario de la base económico-comercial P05, resumen ejecutivo, corpus y manifiesto, corte del 15 dic. 2026. Material de trabajo de la UNMSM.",
    "Grupo 3, P05. Capítulo 4. Comprensión de datos y Anexo de auditoría del corpus, dic. 2026. Material de trabajo de la UNMSM.",
    "UNMSM, Procesamiento de Lenguaje Natural. Evaluación de conocimientos parcial y final, Facultad de Ingeniería de Sistemas e Informática, rúbricas oficiales.",
    "L. Wang et al., «Multilingual E5 Text Embeddings: A Technical Report», arXiv:2402.05672, 2024. https://arxiv.org/abs/2402.05672",
    "G. V. Cormack, C. L. A. Clarke y S. Buettcher, «Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods», SIGIR, 2009, pp. 758–759. https://doi.org/10.1145/1571941.1572114",
    "P. Lewis et al., «Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks», NeurIPS, 2020. https://arxiv.org/abs/2005.11401",
    "Qwen Team y ggml-org, «Qwen3-4B-GGUF», ficha y revisión del modelo. https://huggingface.co/ggml-org/Qwen3-4B-GGUF",
    "Meta, «Llama Prompt Guard 2 86M», ficha y condiciones de acceso. https://huggingface.co/meta-llama/Llama-Prompt-Guard-2-86M",
    "Eurostat, «EU trade since 1988 by HS2-4-6 and CN8», DS-045409. Instantánea econ:S004. https://ec.europa.eu/eurostat/cache/metadata/en/ext_go_detail_sims.htm",
]
