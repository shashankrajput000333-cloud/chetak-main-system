# ── Stage 1: Builder ─────────────────────────────────────────────
# Build context: repo root (set in docker-compose.yml)
FROM python:3.12-slim AS builder
WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ && rm -rf /var/lib/apt/lists/*

# Install shared packages from monorepo
COPY packages/chetak-models /tmp/packages/chetak-models
COPY packages/chetak-config-common /tmp/packages/chetak-config-common
COPY packages/chetak-broker-common /tmp/packages/chetak-broker-common
RUN pip install --no-cache-dir --prefix=/install \
    /tmp/packages/chetak-models \
    /tmp/packages/chetak-config-common \
    /tmp/packages/chetak-broker-common

# Install service dependencies
COPY services/feed-processor/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Stage 2: Runtime ─────────────────────────────────────────────
FROM python:3.12-slim
WORKDIR /app

# Install curl for health checks
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

COPY --from=builder /install /usr/local
COPY services/feed-processor/src/ ./src/

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

# gRPC (50051) + Health/Metrics (8001)
EXPOSE 50051 8001

HEALTHCHECK --interval=10s --timeout=5s --retries=3 \
    CMD curl -f http://localhost:8001/health || exit 1

RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser && chown -R appuser:appuser /app
USER appuser
CMD ["python", "-m", "src.main"]
