from .academic_layout import h, p, table, figure


def business(doc, results):
    h(doc, "1. Antecedentes y análisis del sector")
    p(doc, "La industria pesquera peruana transforma recursos hidrobiológicos en productos destinados al consumo humano directo e indirecto. PRODUCE reportó 5,8 millones de toneladas de desembarques en 2024 y un crecimiento de 24,9 % del PBI pesquero frente a 2023, impulsado por la anchoveta para consumo indirecto [1]. La disponibilidad de subproductos depende del balance por lote y línea.",
      "La cadena incluye captura o cultivo, desembarque, transporte, acondicionamiento, procesamiento y comercialización. Las pieles, cabezas y espinas varían con especie, recorte y control de temperatura. El proyecto estudia cómo convertir fuentes dispersas en fichas trazables para escoger ensayos de valorización.")
    h(doc, "Análisis PESTEL", 2)
    table(doc, ("Dimensión", "Implicación para la valorización"), [
        ("Política", "Cuotas y temporadas condicionan el flujo de insumos. La planificación exige fecha, zona y especie [1]."),
        ("Económica", "Estacionalidad y costos de frío, agua y energía condicionan el aprovechamiento. El volumen total del sector proporciona escala de referencia [1]."),
        ("Social", "La segregación de fracciones requiere capacitación en recepción, planta y preparación del lote. La aceptación depende del grado y mercado."),
        ("Tecnológica", "El equipo y la conservación definen qué resultados de laboratorio pueden llevarse a un ensayo piloto."),
        ("Ambiental", "La gestión debe considerar energía, efluentes, almacenamiento y destino. La valorización forma parte del marco peruano de gestión de residuos [2]."),
        ("Legal", "El destino del producto exige contrastar clasificación, requisitos sanitarios y permisos del operador. Los resultados del MVP orientan esa revisión [2]."),
    ])

    h(doc, "2. Descripción de la empresa")
    h(doc, "2.1. Alcance y estrategia competitiva", 2)
    p(doc, "Austral Group S.A.A. es la referencia del caso académico. Sus estados auditados de 2025 identifican cuatro plantas propias de harina y aceite en Ilo, Pisco, Chancay y Coishco, una planta de conservas en Pisco cuya licencia está suspendida y una de congelados en Coishco. Al cierre del año contaba con 19 embarcaciones. La integración de flota y plantas ayuda a gestionar la estacionalidad del abastecimiento [3].",
      "En abril de 2025, PRODUCE autorizó el incremento de capacidad de procesamiento de harina de 160 a 180 t/h en Coishco. La autorización define capacidad de instalación y carece de información sobre disponibilidad real de las fracciones del proyecto [4].")
    h(doc, "2.2. Productos, proveedores y mercado", 2)
    p(doc, "En 2025 la compañía registró ingresos ordinarios por S/ 927,366 millones, incluidos S/ 689,159 millones por harina y S/ 170,295 millones por aceite. El 78 % de sus ventas correspondió al exterior. Son cifras de la empresa en su conjunto, publicadas en la nota 21 de los estados financieros. El congelado constituye otra familia comercial [3]. Austral informó que el 95 % de sus proveedores eran nacionales y que 136 empresas proveedoras y 26 armadores participaron en su programa de desarrollo en 2025. Reportó más de 1 430 toneladas de residuos valorizados en el conjunto de sus operaciones. Ese agregado incluye materiales de distinta naturaleza. Los compradores, precios y competidores de cada ruta quedan por identificar [3], [5].")
    h(doc, "2.3. Proceso relevante", 2)
    p(doc, "El flujo siguiente representa un caso sectorial para documentar qué dato habilita cada decisión. La operación interna de Austral requeriría un levantamiento en planta.")
    table(doc, ("Flujo conceptual", "Dato para el siguiente paso"), [
        ("1. Recepción → acondicionamiento", "Lote, especie, origen, temperatura y línea."),
        ("2. Transformación → segregación", "Fracción, cantidad, conservación y destino."),
        ("3. Caracterización → consulta", "Compatibilidad preliminar, escala y evidencia."),
        ("4. Selección → ensayo y cotización", "Balance, costos, control sanitario y comprador."),
    ])

    figure(doc, results, "proceso_referencia.png", "Fig. 1. Flujo conceptual para documentar la aptitud de una fracción.")

    h(doc, "3. Comprensión del negocio")
    h(doc, "3.1. Objetivo de negocio", 2)
    p(doc, "¿Qué alternativa merece un ensayo de valorización dadas la especie, fracción, conservación y capacidad de proceso? El objetivo es mejorar el cribado preliminar de rutas y reducir la revisión repetida de fuentes. En el piloto se deberá verificar la duración de búsquedas equivalentes, la cobertura de los datos críticos y la proporción de expedientes con citas resolubles.")
    h(doc, "3.2. Recursos, restricciones y riesgos", 2)
    table(doc, ("Aspecto", "Control"), [
        ("Recursos", "Corpus, inventarios, auditoría, CPU y aplicación local."),
        ("Restricciones", "Copias autorizadas y datos públicos. Un piloto requiere datos operativos y consulta a profesionales."),
        ("Conservación", "Fresco al origen y congelado antes del ensayo son estados distintos. Mantener el localizador de cada condición."),
        ("Mercado", "Precio, volumen y grado deben corresponder al mismo producto y periodo. Una partida HS referencia una categoría."),
        ("Resultados y privacidad", "Citar la fuente, limitar la publicación de originales y mantener campo desconocido como nulo."),
    ])
    p(doc, "El costo del prototipo incluye preparación, inferencia CPU y revisión. En planta, mediría tiempo de operario, frío, agua, reactivos, energía, tratamiento de efluentes y ensayos. El beneficio esperado es una búsqueda más rápida y rastreable. Para cuantificarlo, comparar tiempos y decisiones de especialistas con y sin el sistema sobre casos equivalentes.")
    h(doc, "3.3. Objetivos de NLP y criterio de rendimiento", 2)
    p(doc, "La solución extrae un perfil, clasifica intención, recupera documentos y genera fichas citadas por medio de RAG. El criterio operacional es verificar la procedencia de cada cita mostrada y abstenerse ante evidencia insuficiente. Hit@5 y MRR@5 miden recuperación. La exactitud de campos y la latencia observada completan la evaluación.")
    h(doc, "3.4. Plan y términos", 2)
    table(doc, ("Fase", "Producto verificable"), [
        ("Comprensión", "Problema, caso, dos inventarios y controles de datos."),
        ("Preparación y desarrollo", "Extracción, representaciones, SQLite y demostración de consulta."),
        ("Evaluación", "Banco con juicios congelados, comparación y ensayos de abstención."),
        ("Entrega", "Dos informes Word, manual, código y demo."),
    ])
    p(doc, "Subproducto es una fracción segregada del material procesado. Grado de hidrólisis expresa escisión de enlaces peptídicos y se distingue del rendimiento másico. Biocalcio designa materiales minerales cuya calidad depende del proceso y uso. HS identifica partidas aduaneras. MCDA permite registrar criterios cubiertos y condiciones que requieren medición.")


def data_understanding(doc, results, eda):
    h(doc, "4. Comprensión de datos")
    h(doc, "4.1. Recopilación inicial", 2)
    p(doc, "La búsqueda técnica combinó especie, fracción y proceso en español, inglés y portugués. Se consultaron Embrapa, ITP, SciELO, repositorios institucionales y editoriales científicas. Se examinaron 91 candidatos y se preservaron las razones para mantener 21 fuera del corpus principal [6].",
      "La base comercial contiene normativa, estudios de proceso y costo, fuentes de oferta y series aduaneras. El inventario registra 73 candidatos y 61 fuentes verificadas. De estas, 26 tienen copia en el ZIP: 19 documentos y 7 datasets distribuidos en 10 archivos. S012 se excluye de explotación por condiciones específicas de reutilización pendientes [7].")
    h(doc, "4.2. Variables, legalidad y ética", 2)
    p(doc, "El capítulo técnico anterior documentó, entre otras brechas, conservación sin reportar e indicadores pendientes de extracción. Algunos documentos provienen del mismo grupo y deben compararse sin confundir publicaciones y experimentos. Las modalidades de licencia y las fuentes de cada atribución se conservan en los inventarios [6]–[8].",
      "La aplicación preserva los originales de uso local y registra la cita para que el usuario verifique alcance y unidad. No se usan datos internos de Austral, perfiles personales ni resultados clínicos presentados como evidencia de grado comercial.")
    table(doc, ("Variable", "Definición", "Control"), [
        ("document_id", "Identificador por dominio", "Evita colisiones de numeración."),
        ("language, route, grade", "Idioma, ruta y tipo de evidencia", "Contrastar alcance y estado en el original."),
        ("species, fraction, state", "Especie, fracción y conservación", "Conservar valor ausente y origen."),
        ("locator, sha256", "Localización y huella del original", "Página física solo en PDF."),
        ("hs, period, value, unit", "Partida, mes, medida y unidad", "EUR y 100 kg corresponden a indicadores distintos."),
    ])
    h(doc, "4.3. Exploración", 2)
    for key,label in (("tech","Técnico-científico"),("econ","Económico-comercial")):
        item = eda[key]
        formats = ", ".join(f"{fmt.upper()} {n}" for fmt,n in sorted(item["formats"].items()))
        langs = ", ".join(f"{lang} {n}" for lang,n in sorted(item["doc_languages"].items()))
        p(doc, f"{label}. Versión {item['version']}. {item['archived_files']} archivos inventariados, "
          f"{item['active_documents']} documentos activos y {item['indexed_chunks']} pasajes. "
          f"Formatos documentales: {formats}. Idiomas declarados: {langs}. "
          f"Años informados: {item['year_min']}–{item['year_max']}. Bloques PDF marcados para revisar OCR: {item['ocr_pending']}.")
    p(doc, "La figura 2 cuenta documentos por ruta de demostración y no estima la frecuencia real de valorización. En anchoveta se conservó la distinción entre materia fresca al origen y congelación antes del ensayo [6], [8].")
    figure(doc, results, "eda_coverage.png", "Fig. 2. Cobertura técnico-científica por etiqueta prioritaria. Fuente: ejecución de la ingesta.")
    csv_profile = eda["econ"].get("dataset_profiles", {}).get("econ:S006_S06_piura_csv", {})
    if csv_profile:
        p(doc, f"En el CSV de desembarque de Piura, {csv_profile['irregular_rows']} de {csv_profile['rows_seen']} "
          "filas presentaron una cantidad de campos distinta del encabezado. El perfil estadístico dejó esas filas "
          "fuera del conteo válido y conservó el archivo original para revisión.")
    h(doc, "4.4. Verificación en diez dimensiones", 2)
    p(doc, "Los denominadores varían por control. El anexo incluye métodos y unidades de análisis. El cotejo de anclas se limita a pasajes seleccionados del banco. El CSV de calidad conserva las acciones de seguimiento conforme a las dimensiones de la rúbrica [9].")
    controls = []
    for tech,econ in zip(eda["tech"]["checks"], eda["econ"]["checks"], strict=True):
        rates = [f"{row['numerator']}/{row['denominator']}" if row["denominator"] else "Sin base medible" for row in (tech,econ)]
        controls.append((tech["dimension"], *rates, tech["action"]))
    table(doc, ("Dimensión", "Técnico", "Comercial", "Acción"), controls)
