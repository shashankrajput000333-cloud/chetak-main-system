# ── Stage 1: Builder ─────────────────────────────────────────────
# Build context: repo root (set in docker-compose.yml)
ARG DEPS_BASE=chetak/deps-base:dev
FROM ${DEPS_BASE} AS builder
WORKDIR /build

# Install service dependencies (BuildKit cache mount)
COPY services/simulation/requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip pip install --prefix=/install -r requirements.txt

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
