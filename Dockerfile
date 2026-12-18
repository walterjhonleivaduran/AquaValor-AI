FROM python:3.12.14-slim-bookworm@sha256:392307d22300de8b5986851a12d9176dfc0fc073e65bf6523ebd7dcbeb23564e
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 mvp \
    && mkdir -p /app/data /app/models /app/evaluation/results \
    && chown -R mvp:mvp /app
COPY requirements.lock.txt ./
RUN python -m pip install --no-cache-dir --only-binary=llama-cpp-python \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu -r requirements.lock.txt \
    && python -m pip check
COPY pyproject.toml ./
COPY src src
COPY scripts scripts
COPY config config
COPY resources/dictionaries resources/dictionaries
COPY .streamlit/config.toml .streamlit/config.toml
COPY evaluation/benchmark evaluation/benchmark
COPY tests tests
RUN python -m pip install --no-cache-dir --no-deps --no-build-isolation .
USER mvp
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3).close()"
CMD ["python", "-m", "streamlit", "run", "src/mvp/ui/app.py", "--server.address=0.0.0.0", "--server.headless=true", "--browser.gatherUsageStats=false"]
