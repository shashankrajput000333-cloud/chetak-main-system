# ── Stage 1: Builder ─────────────────────────────────────────────
# Build context: repo root (set in docker-compose.yml)
FROM python:3.12-slim AS builder
WORKDIR /build

# Install shared packages from monorepo
COPY packages/chetak-models /tmp/packages/chetak-models
COPY packages/chetak-config-common /tmp/packages/chetak-config-common
COPY packages/chetak-risk-common /tmp/packages/chetak-risk-common
COPY packages/chetak-broker-common /tmp/packages/chetak-broker-common
COPY packages/chetak-events /tmp/packages/chetak-events
COPY packages/chetak-projections /tmp/packages/chetak-projections
RUN pip install --no-cache-dir --prefix=/install \
    /tmp/packages/chetak-models \
    /tmp/packages/chetak-config-common \
    /tmp/packages/chetak-risk-common \
    /tmp/packages/chetak-broker-common \
    /tmp/packages/chetak-events \
    /tmp/packages/chetak-projections

# Install service dependencies
COPY services/backend/requirements/ ./requirements/
RUN pip install --no-cache-dir --prefix=/install -r requirements/base.txt

# ── Stage 2: Runtime ─────────────────────────────────────────────
FROM python:3.12-slim
WORKDIR /app
COPY --from=builder /install /usr/local
COPY services/backend/src/ ./src/
COPY services/backend/alembic/ ./alembic/
COPY services/backend/alembic.ini .
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health')"
RUN groupadd -r appuser && useradd -r -g appuser -d /app -s /sbin/nologin appuser && chown -R appuser:appuser /app
USER appuser
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
