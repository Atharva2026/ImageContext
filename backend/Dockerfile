# API and worker image. Same image, different command:
#   API:     uvicorn app.main:app --host 0.0.0.0 --port 8000   (WORKER_ENABLED=false when a worker runs separately)
#   worker:  python -m app.worker
#   migrate: alembic upgrade head
FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app
COPY alembic ./alembic
COPY alembic.ini ./
# Recorded model outputs, so the image still runs (offline demo) without a Gemini key.
COPY tests/fixtures/recorded ./tests/fixtures/recorded
RUN uv sync --frozen --no-dev

FROM python:3.13-slim
RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --from=build --chown=app:app /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 LOCAL_STORAGE_DIR=/data/storage
RUN mkdir -p /data/storage && chown app:app /data/storage
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
