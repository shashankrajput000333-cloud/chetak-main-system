# ── Stage 1: Builder ─────────────────────────────────────────────
# Build context: repo root (set in docker-compose.yml)
ARG DEPS_BASE=chetak/deps-base:dev
FROM ${DEPS_BASE} AS builder
WORKDIR /build

# Install service dependencies (BuildKit cache mount)
COPY services/worker/requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --prefix=/install -r requirements.txt

# ── Stage 2: Runtime ─────────────────────────────────────────────
FROM python:3.12-slim
WORKDIR /app
COPY --from=builder /install /usr/local
COPY services/worker/src/ ./src/
COPY scripts/nifty200_symbols.json ./scripts/nifty200_symbols.json
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD celery -A src.celery_app inspect ping -d celery@$HOSTNAME
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser && chown -R appuser:appuser /app
# Pre-create Prometheus multiprocess dir (writable by appuser)
RUN mkdir -p /tmp/prometheus_multiproc && chown appuser:appuser /tmp/prometheus_multiproc
ENV PROMETHEUS_MULTIPROC_DIR=/tmp/prometheus_multiproc
USER appuser
CMD ["celery", "-A", "src.celery_app", "worker", "--loglevel=info", "--concurrency=4"]
