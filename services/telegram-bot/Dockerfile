# ── Stage 1: Builder ─────────────────────────────────────────────
# Build context: repo root (set in docker-compose.yml)
FROM python:3.12-slim AS builder
WORKDIR /build

# Install shared packages from monorepo
COPY packages/chetak-models /tmp/packages/chetak-models
COPY packages/chetak-config-common /tmp/packages/chetak-config-common
RUN pip install --no-cache-dir --prefix=/install \
    /tmp/packages/chetak-models \
    /tmp/packages/chetak-config-common

# Install service dependencies
COPY services/telegram-bot/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Stage 2: Runtime ─────────────────────────────────────────────
FROM python:3.12-slim
WORKDIR /app
COPY --from=builder /install /usr/local
COPY services/telegram-bot/src/ ./src/

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health')" || exit 1

RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser && chown -R appuser:appuser /app
USER appuser

CMD ["python", "-m", "src.bot"]
