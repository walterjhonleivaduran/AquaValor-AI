# AquaValor AI

Asistente local para explorar la valorización de subproductos pesqueros con evidencia técnico-científica y económico-comercial. Proyecto del curso de Procesamiento de Lenguaje Natural de la Maestría en Inteligencia Artificial de la Universidad Nacional Mayor de San Marcos.

![Pantalla inicial de AquaValor AI](docs/img/aquavalor_inicio.png)

## Problema y alcance

Un procesador necesita contrastar qué puede obtener de un residuo, qué equipos hacen falta y qué evidencia existe para ensayar o comercializar el producto. La aplicación recupera documentos y registros, muestra alternativas comparables y explicita las condiciones de los cálculos. El caso empresarial se apoya en información pública sobre Austral Group en Coishco. La aplicación no utiliza datos internos de esa empresa.

Las rutas iniciales estudian gelatina de piel de tilapia, hidrolizado proteico de residuos de anchoveta y biocalcio de espinas de atún. La consulta conserva temporalmente los datos del caso y permite abrir la ficha de cada proceso, revisar citas numeradas, comparar tecnologías y consultar indicadores. Hay diez ejemplos distribuidos en cinco categorías. Las estrellas reflejan una recomendación preliminar del MCDA cuando hay evidencia suficiente.

## Arquitectura

La preparación convierte documentos autorizados en pasajes e índices versionados. En ejecución, LangGraph coordina el perfil, los controles de entrada, la recuperación TF-IDF y E5, la fusión RRF, NetworkX y las consultas SQLite parametrizadas. La respuesta combina fichas verificadas, reglas, cálculos de Python y generación condicionada con Qwen3-4B GGUF mediante llama-cpp-python. [Diagrama y funcionamiento real](docs/arquitectura.md)

## Ejecución local en Windows

Requiere Python 3.12 de 64 bits, RAM y almacenamiento para los modelos e índices, y archivos autorizados de ambos dominios. Los pesos se fijan por revisión y huella. La primera descarga requiere red. La inferencia y las consultas posteriores pueden ejecutarse localmente.

~~~powershell
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install --extra-index-url https://download.pytorch.org/whl/cpu --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu -r requirements.lock.txt
.venv/Scripts/python.exe -m pip install --no-deps -e .
.venv/Scripts/python.exe -m pip check
.venv/Scripts/python.exe -m scripts.bootstrap_models --model qwen --model e5
.venv/Scripts/python.exe -m scripts.bootstrap_models --check --model qwen --model e5
~~~

Obtén de su custodio los ZIP e inventarios del [diccionario](docs/diccionario.md). Si ya tienes la instantánea preparada, conserva `data/manifests` y `data/derived` juntos. Si dispones de los originales autorizados, genera los recursos locales:

~~~powershell
.venv/Scripts/python.exe -m scripts.ingest --domain all
.venv/Scripts/python.exe -m scripts.build_indexes --domain all
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m streamlit run src/mvp/ui/app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
~~~

Abre [AquaValor AI](http://127.0.0.1:8501). La configuración predeterminada exige el modelo de protección en modo estricto. Si el administrador autoriza las reglas de respaldo, establece `MVP_GUARD_MODE=rules` en el entorno local. El modo por reglas es el verificado para la demostración del proyecto.

## Ejecución mediante Docker

Con Docker Engine y Compose disponibles y los recursos preparados, ejecuta `docker compose config --quiet`, `docker compose build app` y `docker compose up -d app`. Usa los montajes de datos, modelos e indicadores descritos en el [manual de Docker](docs/docker.md). La configuración fue revisada y su ejecución con un motor queda pendiente. La [guía local](docs/manual.md) documenta la ejecución alternativa.

## Consultas de ejemplo

- ¿Cómo obtengo gelatina de piel de tilapia si no tengo ultrasonido?
- Tengo 800 kg de residuos frescos de anchoveta y 300 kg de espinas de atún. ¿Qué alternativa conviene ensayar primero?
- Después de explorar el hidrolizado, ¿cuánta agua necesitaría para la hidrólisis con el volumen indicado?

## Resultados y límites

En la tercera optimización, la evaluación emparejó 22 consultas. Se trataron 29 de 29 aspectos esperados del banco anterior y se cotejaron 251 citas por caso acumulado contra los índices. La mediana de las consultas posteriores a la primera fue 0,797 s, con latencia mayor en preguntas que requieren generación y comprobación. La reevaluación de consolidación y los protocolos están en [Resultados seleccionados](docs/resultados.md).

El corpus permite identificar usos industriales y referencias técnicas. La calidad comercial, la aceptación de compradores, el precio del grado, los costos locales y la rentabilidad requieren evidencia específica. Los balances de producción dependen de reproducir las condiciones de los ensayos. Prompt Guard 2 requiere autorización y no se ha validado en este equipo.

## Estructura

| Ruta | Función |
| --- | --- |
| `src/mvp` | Ingesta, índices, recuperación, decisión, generación e interfaz |
| `config` | Catálogos, pesos, ajustes y revisiones de modelos |
| `resources/dictionaries` | Recursos léxicos con procedencia |
| `evaluation/benchmark` y `notebooks` | Protocolos y comparación académica |
| `tests` y `scripts` | Pruebas, preparación y evaluación reproducible |
| `docs`, `Dockerfile`, `compose.yaml` | Arquitectura, guías y entorno candidato |

## Condiciones de uso y recursos excluidos

Los corpus, pesos, índices, copias de informes, anexos, variables privadas y trazas completas se conservan fuera de la distribución. Sus derechos y condiciones se documentan en [Avisos de terceros](THIRD_PARTY_NOTICES.md). El código no recibe una licencia de redistribución adicional por la publicación privada. Consulta al titular para cualquier redistribución ulterior.
