# ── Stage 1: Builder ─────────────────────────────────────────────
# Build context: repo root (set in docker-compose.yml)
ARG DEPS_BASE=chetak/deps-base:dev
FROM ${DEPS_BASE} AS builder
WORKDIR /build

# Install service dependencies (BuildKit cache mount)
COPY services/telegram-bot/requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --prefix=/install -r requirements.txt

# ── Stage 2: Runtime ─────────────────────────────────────────────
FROM python:3.12-slim
WORKDIR /app
COPY --from=builder /install /usr/local
COPY services/telegram-bot/src/ ./src/

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD pgrep -f "src.bot" > /dev/null || exit 1

RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser && chown -R appuser:appuser /app
USER appuser

CMD ["python", "-m", "src.bot"]
