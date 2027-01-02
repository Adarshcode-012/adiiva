FROM ghcr.io/astral-sh/uv:0.9.30 AS uv
FROM python:3.13-slim AS build
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache
FROM build AS embed
RUN uv sync --frozen --no-dev --extra embeddings --no-install-project --no-cache

FROM python:3.13-slim AS api
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=build /app/.venv .venv
COPY alembic.ini .
COPY migrations migrations
COPY adiiva adiiva
COPY scripts scripts
RUN mkdir -p /app/.local && chown 10001:10001 /app/.local
USER 10001:10001
CMD ["sh", "-c", "exec uvicorn adiiva.api:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]

FROM api AS worker
COPY --from=embed /app/.venv .venv
ENV ADIIVA_MODELS=/app/.local/models OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
CMD ["sh","-c","python -m scripts.warm && exec python -m adiiva.jobs"]
