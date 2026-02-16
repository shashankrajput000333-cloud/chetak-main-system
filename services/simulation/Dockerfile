# ── Stage 1: Builder ─────────────────────────────────────────────
# Build context: repo root (set in docker-compose.yml)
FROM python:3.12-slim AS builder
WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ && rm -rf /var/lib/apt/lists/*

# Install shared packages from monorepo
COPY packages/chetak-models /tmp/packages/chetak-models
COPY packages/chetak-config-common /tmp/packages/chetak-config-common
COPY packages/chetak-strategies /tmp/packages/chetak-strategies
COPY packages/chetak-features /tmp/packages/chetak-features
RUN pip install --no-cache-dir --prefix=/install \
    /tmp/packages/chetak-models \
    /tmp/packages/chetak-config-common \
    /tmp/packages/chetak-strategies \
    /tmp/packages/chetak-features

# Install service dependencies
COPY services/simulation/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Stage 2: Runtime ─────────────────────────────────────────────
FROM python:3.12-slim
WORKDIR /app
COPY --from=builder /install /usr/local
COPY services/simulation/src/ ./src/
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
EXPOSE 8003
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8003/health')"
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser && chown -R appuser:appuser /app
USER appuser
CMD ["python", "-m", "src.main"]
