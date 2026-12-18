# Ejecución con Docker Compose

AquaValor AI usa contenedores Linux amd64. En Windows, habilita WSL2 e instala [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/) con los permisos de tu equipo. En una máquina administrada, solicita la instalación al responsable. Verifica `docker info` y `docker compose version` antes de construir. La imagen requiere espacio para PyTorch CPU y las capas de instalación. Qwen y E5 ocupan cerca de 3 GB fuera de la imagen. Para esta aplicación conviene disponer de más memoria que el tamaño de los pesos y reservar espacio para los índices y los archivos originales.

## Preparar los recursos autorizados

1. Obtén el código de la versión etiquetada. Usa acceso al repositorio privado cuando la publicación esté operativa o la copia local entregada.
2. En Windows, sigue la instalación local para descargar y comprobar Qwen y E5. Conserva las revisiones de `config/model_manifest.json`. Prompt Guard 2 requiere acceso aprobado de Meta.
3. Solicita al custodio las copias de los ZIP e inventarios registrados en [el diccionario](diccionario.md). Colócalos en `data/raw/tech` y `data/raw/econ`. Si recibes instantáneas preparadas, copia juntos los punteros de `data/manifests`, los SQLite y los índices correspondientes de `data/derived`. Los archivos de una instantánea deben coincidir con sus huellas.
4. Crea las carpetas de montaje si faltan. Los datos, modelos e indicadores montados por la aplicación son de solo lectura. Para la ingesta administrativa, las carpetas `derived`, `manifests` y `staging` deben admitir escritura de UID 10001. En Linux puedes preparar sus permisos mediante el administrador; no cambies permisos de los originales.
5. Define `MVP_GUARD_MODE=rules` únicamente para un entorno previamente autorizado. El valor predeterminado sigue siendo `strict`. No compartas tokens en `.env` ni en la imagen.

## Construir, verificar y operar

Comandos previstos para un equipo con motor disponible. En el equipo de consolidación se comprobó el entorno local y la configuración estática. La construcción y las pruebas en contenedor requieren un motor.

~~~powershell
docker compose config --quiet
docker compose build app
docker compose --profile administracion run --rm ingesta
docker compose --profile administracion run --rm ingesta python -m scripts.build_indexes --domain all
$env:AQUAVALOR_PORT = '8502'
docker compose up -d app
docker compose ps
docker compose exec -T app python -m scripts.bootstrap_models --check --model qwen --model e5
docker compose exec -T app python -m pytest -q
docker compose logs --tail 100 app
docker compose down
~~~

La ingesta y la reconstrucción se omiten cuando ya existe una instantánea autorizada compatible. Entra a `http://127.0.0.1:8502` si configuraste el puerto alternativo. Mantén 8501 para la aplicación local cuando compares ambas. El healthcheck solo comprueba que Streamlit responde. Ejecuta la suite, comprueba que no se omitan las pruebas que requieren datos y prueba una pregunta técnica novedosa con cita, un caso con dos materias primas y un seguimiento. Repite las mismas preguntas en local, con el mismo modo de guarda y corpus. Registra consulta inicial, consultas posteriores, `docker stats --no-stream`, controles de acceso, tablero y capturas.

Si el motor devuelve error de conexión, inicia Docker Desktop y confirma la integración WSL2. Si el puerto está ocupado, cambia `AQUAVALOR_PORT` antes de iniciar. Si las consultas fallan mientras la página abre, comprueba modelos, punteros activos y permisos de montaje. Si faltan indicadores, monta la carpeta de resultados correspondiente. Al actualizar, selecciona una nueva revisión, reconstruye la imagen y verifica la compatibilidad de los recursos antes de volver a iniciar. `docker compose down` conserva los datos de los montajes del equipo.

La etiqueta local prevista es `aquavalor-ai:1.0.0`. La distribución de la imagen requiere verificar licencias, la construcción y el funcionamiento real. Los corpus, los índices y los pesos se obtienen por separado.
