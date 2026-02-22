# Tech Stack

**Analyzed:** 2026-02-23

## Core

- Language: Python 3.12+ (all backend services)
- Language: TypeScript 5.3+ (frontend)
- Runtime: CPython 3.12-slim (Docker)
- Runtime: Node.js 20 (frontend build)
- Package Manager: pip (Python), npm (frontend)
- Build System: Hatchling (shared packages), Vite 6 (frontend)

## Backend

- API Framework: FastAPI >=0.115.0 + Uvicorn >=0.32.0
- Validation: Pydantic v2 (>=2.10.0)
- Database: asyncpg 0.30.0 + SQLAlchemy 2.0.36 (async) + Alembic 1.14.0
- Cache/PubSub: redis[hiredis] 5.2.0
- Message Queue: aiokafka 0.10.0 (lz4 compression)
- gRPC: grpcio >=1.68.0,<1.69 + protobuf >=5.29.0,<6
- Task Queue: Celery[redis] 5.4.0
- Serialization: orjson 3.10.0 (JSON), lz4 4.3.x (Kafka), xxhash 3.4.0 (partitioning)
- Auth: PyJWT[crypto] 2.10.0 + passlib[bcrypt] 1.7.4
- HTTP: httpx 0.28.0 (async), requests >=2.31.0 (sync broker auth)

## Frontend

- UI Framework: React 19.0.0
- Styling: Tailwind CSS 4.0.0
- State: Zustand 5.0.0 (client), @tanstack/react-query 5.17.0 (server)
- Routing: react-router-dom 6.22.0
- Charts: lightweight-charts 4.1.0
- Validation: Zod 3.23.8
- Icons: lucide-react 0.312.0
- Tables: @tanstack/react-table 8.11.0

## Numeric / ML

- numpy >=2.0.0, pandas 2.2.0, numba >=0.60.0
- xgboost 2.0-2.1.3, lightgbm 4.0-4.5, scikit-learn 1.5.2
- torch 2.4.1 (CPU, worker-ml only, non-Windows)
- onnx 1.17.0 + onnxruntime 1.20.1 (model serving)
- py-vollib-vectorized >=0.1.1 (options Greeks, lazy import)

## Broker SDKs

- fyers-apiv3 >=3.1.10 (active)
- kiteconnect 5.0.1 (deferred)
- upstox-python-sdk >=2.11.0 (deferred)
- smartapi-python / NorenApi (Shoonya, deferred)

## Monitoring & Observability

- prometheus-client 0.21.0, structlog 24.4.0
- OpenTelemetry 1.29.0 (api + sdk + exporter-otlp)
- OTel instrumentations: FastAPI, asyncpg, redis, httpx, celery

## Testing

- Unit/Integration: pytest >=8.0.0 + pytest-asyncio >=0.23.0
- Frontend: vitest 3.0.0 + @testing-library/react 16.0.0 + msw 2.12.10
- Linting: ruff >=0.2.0, mypy >=1.8.0, eslint 8.56.0

## Infrastructure (Docker)

- TimescaleDB: timescale/timescaledb:2.17.2-pg14
- Redis: redis:7.2-alpine
- Kafka: confluentinc/cp-kafka:7.6.0 (KRaft, no Zookeeper)
- Prometheus: prom/prometheus:v2.49.0
- Grafana: grafana/grafana:10.3.0
- Tempo: grafana/tempo:2.3.1
- AlertManager: prom/alertmanager:v0.27.0
- Nginx: nginx:1.27-alpine (frontend runtime)

## Critical Version Pins

| Dependency | Pin | Reason |
|-----------|-----|--------|
| grpcio | >=1.68.0,<1.69 | Protobuf 5.x compat |
| protobuf | >=5.29.0,<6 | fyers-apiv3 + otel compat |
| fyers-apiv3 | >=3.1.10 | Dropped protobuf pin |
| asyncpg | 0.30.0 | PostgreSQL async adapter |
| pydantic | >=2.10.0,<3.0 | Major version lock |
