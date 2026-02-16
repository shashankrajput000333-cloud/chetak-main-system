# ── Stage 1: Builder ─────────────────────────────────────────────
# Build context: repo root (set in docker-compose.yml)
FROM python:3.12-slim AS builder
WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ && rm -rf /var/lib/apt/lists/*

# Install shared packages from monorepo
COPY packages/chetak-models /tmp/packages/chetak-models
COPY packages/chetak-config-common /tmp/packages/chetak-config-common
COPY packages/chetak-features /tmp/packages/chetak-features
COPY packages/chetak-strategies /tmp/packages/chetak-strategies
COPY packages/chetak-risk-common /tmp/packages/chetak-risk-common
COPY packages/chetak-events /tmp/packages/chetak-events
COPY packages/chetak-projections /tmp/packages/chetak-projections
RUN pip install --no-cache-dir --prefix=/install \
    /tmp/packages/chetak-models \
    /tmp/packages/chetak-config-common \
    /tmp/packages/chetak-features \
    /tmp/packages/chetak-strategies \
    /tmp/packages/chetak-risk-common \
    /tmp/packages/chetak-events \
    /tmp/packages/chetak-projections

# Install service dependencies
COPY services/strategy-engine/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Stage 2: Runtime ─────────────────────────────────────────────
FROM python:3.12-slim
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

COPY --from=builder /install /usr/local
COPY services/strategy-engine/src/ ./src/

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

# Health/Metrics (8002)
EXPOSE 8002

HEALTHCHECK --interval=10s --timeout=5s --retries=3 \
    CMD curl -f http://localhost:8002/health || exit 1

RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser && chown -R appuser:appuser /app
USER appuser
CMD ["python", "-m", "src.main"]
