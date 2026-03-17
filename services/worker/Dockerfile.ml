# ── Stage 1: Builder ─────────────────────────────────────────────
# Worker ML -- includes PyTorch (CPU) / ONNX for training tasks
# Build context: repo root (set in docker-compose.yml)
ARG DEPS_BASE=chetak/deps-base:dev
FROM ${DEPS_BASE} AS builder
WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends cmake && rm -rf /var/lib/apt/lists/*

# Install service dependencies (base + ML with CPU-only PyTorch)
COPY services/worker/requirements.txt .
COPY services/worker/requirements-ml.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --prefix=/install \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    -r requirements-ml.txt

# ── Stage 2: Runtime ─────────────────────────────────────────────
FROM python:3.12-slim
WORKDIR /app
# libgomp1: OpenMP runtime required by LightGBM, XGBoost, scikit-learn
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY --from=builder /install /usr/local
COPY services/worker/src/ ./src/
COPY scripts/nifty200_symbols.json ./scripts/nifty200_symbols.json
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD celery -A src.celery_app inspect ping -d celery@$HOSTNAME
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser && chown -R appuser:appuser /app
USER appuser
CMD ["celery", "-A", "src.celery_app", "worker", "-Q", "ml_training", "--loglevel=info", "--concurrency=1"]
