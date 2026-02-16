# ── Stage 1: Builder ─────────────────────────────────────────────
# Worker ML -- includes PyTorch / ONNX for training tasks
# Build context: repo root (set in docker-compose.yml)
FROM python:3.12-slim AS builder
WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ cmake && rm -rf /var/lib/apt/lists/*

# Install shared packages from monorepo
COPY packages/chetak-models /tmp/packages/chetak-models
COPY packages/chetak-config-common /tmp/packages/chetak-config-common
COPY packages/chetak-features /tmp/packages/chetak-features
COPY packages/chetak-risk-common /tmp/packages/chetak-risk-common
COPY packages/chetak-events /tmp/packages/chetak-events
COPY packages/chetak-projections /tmp/packages/chetak-projections
RUN pip install --no-cache-dir --prefix=/install \
    /tmp/packages/chetak-models \
    /tmp/packages/chetak-config-common \
    /tmp/packages/chetak-features \
    /tmp/packages/chetak-risk-common \
    /tmp/packages/chetak-events \
    /tmp/packages/chetak-projections

# Install service dependencies (base + ML)
COPY services/worker/requirements.txt .
COPY services/worker/requirements-ml.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements-ml.txt

# ── Stage 2: Runtime ─────────────────────────────────────────────
FROM python:3.12-slim
WORKDIR /app
COPY --from=builder /install /usr/local
COPY services/worker/src/ ./src/
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD celery -A src.celery_app inspect ping -d celery@$HOSTNAME
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser && chown -R appuser:appuser /app
USER appuser
CMD ["celery", "-A", "src.celery_app", "worker", "-Q", "ml_training", "--loglevel=info", "--concurrency=1"]
