import json

from .academic_layout import h, p, table, figure


def solution(doc, results, eda, metrics, demos, online):
    h(doc, "5. Preparación de los datos")
    h(doc, "5.1. Selección y exclusión", 2)
    p(doc, "La ingesta contrasta inventarios y manifiestos y valida las rutas, tamaños y SHA-256. Las referencias sin archivos quedan en el inventario. La copia S012 queda excluida de explotación mientras se verifican condiciones específicas de reutilización [6], [7]. Las variables de trazabilidad y licencia se conservan fuera del cálculo del ranking.")
    h(doc, "5.2. Limpieza, fragmentación y rasgos", 2)
    p(doc, "PyMuPDF recupera texto por página. BeautifulSoup procesa HTML y un parser de XML bloquea entidades externas en JATS. La normalización conserva originales y los pasajes usan Unicode NFC. Se retienen negaciones, magnitudes y los patrones de unidades, taxones y fórmulas. Lingua identifica el idioma y spaCy procesa español, inglés y portugués. Los fragmentos procuran 800 caracteres con 100 de solapamiento. Se marcan bloques con texto escaso para revisión por OCR.",
      "TF-IDF usa unigramas y bigramas y se ajusta por dominio. E5 multilingual-small usa 384 dimensiones, prefijos query y passage, coseno sobre vectores normalizados y límite de 512 tokens [10]. El banco compara estos mecanismos con BoW, que permanece fuera de la aplicación. TruncatedSVD ofrece una vista exploratoria en dos dimensiones.")
    figure(doc, results, "svd.png", "Fig. 3. Proyecciones SVD. Cada dominio tiene sus propios ejes y el gráfico no establece distancias entre dominios.")
    for key in ("tech","econ"):
        domain = eda[key]
        parts = ", ".join(f"{x:.3f}" for x in domain["svd_explained"])
        p(doc, f"{key}. Varianza explicada por componente: {parts}. Pasajes fuera del límite de E5: {domain['e5_exclusions']}.")
    h(doc, "5.3. Organización e integración de datos", 2)
    table(doc, ("Estrato", "Persistencia", "Control"), [
        ("Entrada", "ZIP, inventarios y anexos", "Fidelidad al corte y licencias originales."),
        ("Ingesta", "SQLite y manifiesto por dominio", "ID estable, estado y procedencia."),
        ("Representación", "Matrices, vocabulario, vectores y relaciones", "Huellas, versión y alineación de IDs."),
        ("Resultados", "Bancos, CSV, JSON y gráficos", "Reproducción de los juicios y métricas."),
    ])

    h(doc, "6. Desarrollo de la solución NLP")
    h(doc, "6.1. Arquitectura y flujo", 2)
    table(doc, ("Paso", "Componente", "Salida"), [
        ("1", "Streamlit → guardas → perfil", "Consulta y campos autorizados."),
        ("2", "LangGraph y Qwen local → router", "Plan validado de recuperación."),
        ("3", "TF-IDF, E5, grafo y SQL", "Rankings, aristas y filas trazables."),
        ("4", "RRF y fusión con LlamaIndex", "Contexto con procedencia."),
        ("5", "Validación correctiva y MCDA", "Cobertura, elegibilidad, reintento o abstención."),
        ("6", "Selección con Qwen y control de salida", "Fichas, pasajes exactos y citas."),
    ])
    p(doc, "La ruta documental fusiona por documento mediante RRF. NetworkX recupera aristas sustentadas en pasajes, y SQL ejecuta operaciones cerradas con parámetros [11]. LlamaIndex conserva el origen de cada nodo. LangGraph coordina la oportunidad de reintentar. MCDA conserva los criterios desconocidos como nulos y evita calcular una puntuación cuando la cobertura es insuficiente.")
    figure(doc, results, "flujo_framework.png", "Fig. 4. Flujo de los insumos y de la consulta en el framework del MVP.")
    h(doc, "6.2. Implementación y automatización", 2)
    p(doc, "Qwen3-4B Q4_K_M selecciona las referencias dentro de un conjunto de fragmentos recuperados. El backend comprueba coincidencia literal, localizador y URL antes de emitir los pasajes [12], [13]. Se autorizó el uso de reglas locales porque la descarga de Prompt Guard 2 requiere acceso oficial. Este modo se identifica en la aplicación [14]. Las filas de Eurostat mantienen unidad y periodo y representan una categoría HS agregada [15].",
      "Los módulos bootstrap_models, ingest, build_indexes, evaluate, audit y demo se ejecutan desde scripts. Las pruebas usan pytest. Los informes incluyen un paquete con código, configuraciones, dependencias y procedimientos. Dockerfile y Compose quedan listos para una verificación en un host con daemon.")

    h(doc, "7. Visualización e interpretación")
    h(doc, "7.1. Indicadores de recuperación", 2)
    if metrics:
        p(doc, f"El conjunto de prueba mide {metrics['cases']} consultas anotadas tras cotejar originales. "
          "El conjunto de desarrollo y el de prueba no comparten documentos juzgados. Hit@5 mide hallazgo y MRR@5 pondera qué tan pronto aparece una referencia relevante. Los juicios incompletos limitan la interpretación de precisión y cobertura.")
        table(doc, ("Método", "Hit@5", "P@5", "R@5", "MRR@5", "nDCG@5"), [
            (name, *(f"{values[key]:.3f}" for key in ("hit_at_5","precision_at_5","recall_at_5","mrr_at_5","ndcg_at_5")))
            for name,values in metrics["ranking"].items()
        ])
        best = max(metrics["ranking"], key=lambda x: metrics["ranking"][x]["mrr_at_5"])
        profile = metrics["profile"]
        p(doc, f"{best} obtuvo el mayor MRR@5 en esta muestra. El perfil acertó {profile['correct']} de {profile['fields']} "
          f"campos anotados en {profile['cases']} casos. La aplicación mantiene la decisión de diseño de fusión RRF. "
          "Se requieren más consultas, juicios y una revisión independiente para generalizar el orden de los métodos.")
        figure(doc, results, "ranking_test.png", "Fig. 5. Comparación de recuperación sobre los mismos juicios del conjunto de prueba.")
    else:
        p(doc, "Comparación de ranking pendiente.")
    nlp_file = results / "nlp_eval.json"
    if nlp_file.is_file():
        extra = json.loads(nlp_file.read_text(encoding="utf-8"))
        ent = extra["entities"]
        relation = extra["relations"]
        p(doc, f"En {extra['spans']} tramos cotejados, las entidades obtuvieron {ent['tp']} aciertos de "
          f"{ent['gold']} menciones anotadas. La muestra de relaciones contiene {relation['gold']} tupla anotada. "
          "El resultado de tuplas se informa como verificación exploratoria.")
    h(doc, "7.2. Consultas en línea y visualizaciones", 2)
    if demos:
        table(doc, ("Caso", "Estado observado", "Citas", "Tiempo, s"), [
            (d["case"], d["status"], len(d["citations"]), f"{d['seconds']['overall']:.1f}") for d in demos
        ])
        citations = [c for d in demos for c in d["citations"]]
        p(doc, f"Coincidencia literal comprobada en {sum(c['exact'] for c in citations)} de {len(citations)} citas emitidas. "
          "El indicador describe correspondencia textual, no fidelidad semántica evaluada por especialistas.")
    else:
        p(doc, "Trazas en línea pendientes.")
    if online:
        p(doc, f"Latencia en la muestra demostrativa medida. Mediana {online['p50_seconds']:.1f} s y p95 {online['p95_seconds']:.1f} s. Incluye consultas con abstención.")
    p(doc, "La aplicación expone fichas, comparación por cobertura, citas y un tablero de métricas. El anexo conserva el archivo de evidencia visual cuando se comprobó la consulta desde el navegador.")
    h(doc, "7.3. Interpretación, acciones y trabajo futuro", 2)
    p(doc, "Antes de un ensayo en Coishco conviene medir lotes, tiempo fuera de frío, composición, capacidad, costos y demanda por grado. Los rendimientos de laboratorio no sustituyen balances de planta. Un indicador de comercio del HS no fija un precio para un producto particular.",
      "La siguiente evaluación requiere anotación humana independiente, ampliar la verificación de entidades y relaciones y revisar tablas no extraídas. También debe comparar tiempos de búsqueda manual y asistida, calibrar Prompt Guard y comprobar el flujo en Docker. El beneficio operativo y el retorno comercial quedan por medir.")


def annex(doc, final):
    h(doc, "Anexos")
    entries = [
        ("A. Datos y auditoría", "eda.json, quality.csv, eda_coverage.png y diccionario de datos."),
        ("B. Código y dependencias", "src/mvp, scripts, tests, config y requirements.lock.txt."),
        ("C. Diagramas y manual", "docs/arquitectura.md, docs/manual.md, README.md y guion de demostración."),
    ]
    if final:
        entries.append(("D. Evidencia experimental", "Banco, rankings, trazas, pruebas y captura de la aplicación disponibles."))
    table(doc, ("Anexo", "Contenido del paquete complementario"), entries)
