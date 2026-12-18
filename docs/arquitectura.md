# Arquitectura implementada de AquaValor AI

~~~mermaid
flowchart LR
  A[ZIP e inventarios autorizados] --> B[Manifiestos y versiones]
  B --> C[Extracción y análisis lingüístico]
  C --> D[(SQLite por dominio)]
  C --> E[TF-IDF y E5]
  C --> F[Entidades y relaciones]
  F --> G[NetworkX]
  D --> H[Catálogo SQL Eurostat]
  I[Streamlit y contexto de sesión] --> J[Guarda y perfil]
  J --> K[Router LangGraph]
  K --> E
  K --> G
  K --> H
  E --> L[RRF léxico y semántico]
  L --> M[Fusión LlamaIndex y Pydantic]
  G --> M
  H --> M
  M --> N[Verificación correctiva]
  N -->|Hasta dos reintentos| K
  N --> O[MCDA, fichas y cálculos]
  N --> P[Qwen condicionado]
  O --> Q[Control de afirmaciones y citas]
  P --> Q
  Q --> I
~~~

El procesamiento offline construye instantáneas independientes y valida identificadores, correspondencias de filas y huellas. SQLite guarda texto, procedencia, relaciones y datos estructurados. El índice léxico usa n-gramas TF-IDF y el índice semántico usa E5 con normalización L2. BoW y SVD se ejecutan en la evaluación y la exploración de datos. La búsqueda semántica productiva usa coseno exhaustivo sobre 384 dimensiones.

En consultas, el router construye planes Pydantic. Ante ruta e intención claras, decide por reglas. Qwen se usa en ramas condicionadas. RRF fusiona rankings de documentos, mientras grafo y SQL aportan registros con su procedencia. La evaluación correctiva puede ampliar la búsqueda y abstenerse. Las consultas SQL pertenecen a un catálogo parametrizado de solo lectura.

El MCDA compara variantes con pesos 40/30/20/10 para evidencia, recursos, mercado y economía. La puntuación y las estrellas requieren cobertura y compatibilidad. Python calcula balances condicionados con cantidades declaradas y rendimientos respaldados. Qwen selecciona o formula resultados según la rama. Las fichas estructuradas se contrastan con los anclajes del índice activo. El sistema verifica citas y aplica controles de salida antes de mostrar la respuesta.

Streamlit mantiene por sesión datos de cada materia prima y el proceso seleccionado. La opción de nueva conversación borra ese contexto. Los fragmentos se agrupan por publicación y se muestran con sus localizadores. La configuración integra reglas locales autorizadas como respaldo. El modo estricto requiere Prompt Guard 2 y falla cerrado cuando el modelo no está disponible.
