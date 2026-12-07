# syntax=docker/dockerfile:1.7

FROM node:22-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    BIOAGENT_DATA_DIR=/app/data \
    BIOAGENT_RUNS_DIR=/app/runs \
    BIOAGENT_CHECKPOINT_DB=/app/data/checkpoints.sqlite \
    BIOAGENT_WORKBENCH_DB=/app/data/workbench.sqlite \
    BIOAGENT_SKILL_ROOT=/app/skills \
    BIOAGENT_HARNESS_V2=true \
    BIOAGENT_RSCRIPT=Rscript

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        r-base \
        r-base-dev \
        libcurl4-openssl-dev \
        libfontconfig1-dev \
        libssl-dev \
        libxml2-dev \
        zlib1g-dev \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir uv

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev

COPY r ./r
COPY skills ./skills
COPY tool_specs ./tool_specs
COPY scripts ./scripts
COPY evals ./evals
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN useradd --create-home --shell /usr/sbin/nologin bioagent \
    && mkdir -p /app/data /app/runs \
    && chown -R bioagent:bioagent /app

USER bioagent
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

CMD ["uv", "run", "--no-sync", "uvicorn", "bioagent.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
