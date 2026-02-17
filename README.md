# Chetak Trading Platform

**10-Pod Algorithmic Trading System** for Indian Markets (NSE/BSE) · **QCLAW v2.0** (Event Sourcing + CQRS + SEBI Compliance)

## Architecture

| Pod | Service | Purpose |
|-----|---------|---------|
| 1 | PostgreSQL + TimescaleDB | Persistent storage, time-series data |
| 2 | Redis 7.2 | Tick cache, session store, pub/sub, **CQRS projections (DB 5)** |
| 3 | Kafka (KRaft) | Event streaming, historical ingest, **Event Sourcing topics** |
| 4-5 | Feed Processor | Market data normalization, tiered dispatch |
| 6 | Backend API (OMS) | REST/WebSocket API, **EventPublisher**, Strategy Orchestrator |
| 7 | Workers | Celery tasks, backtest engine, **projection-worker, compliance-worker** |
| 8 | Frontend | React dashboard, real-time charts |
| 9 | Monitoring | Prometheus + Grafana + Loki + AlertManager |
| 10 | Nginx | Reverse proxy, TLS termination |

## Data Paths

- **Critical Path** (<200us): gRPC binary stream for live strategy execution
- **Event Path** (<5ms): Kafka Event Sourcing topics for order/position state changes
- **Fast Path** (<500ms): Redis Streams with binary protocol for UI/caching
- **Slow Path** (<10ms): Kafka with LZ4 batching for historical storage

## Quick Start

```bash
# 1. Clone and configure
# Edit docker-compose.yml environment variables for your broker credentials

# 2. Start infrastructure
make infra-up

# 3. Start all services
make up

# 4. Run tests
make test
```

## Project Structure

```
main-system/
├── docs/              Architecture & reference documentation
├── proto/             Shared gRPC protobuf definitions
├── packages/          Shared QCLAW packages
│   ├── chetak-events/     Event Sourcing (EventPublisher, Protobuf schemas)
│   └── chetak-projections/ CQRS read-model projections
├── services/
│   ├── feed-processor/   Market data feed (Pods 4-5)
│   ├── backend/          API + OMS + EventPublisher (Pod 6)
│   ├── worker/           Celery tasks (Pod 7)
│   ├── worker-projection/ CQRS projection consumer (Pod 7)
│   ├── worker-compliance/ SEBI OTR monitor (Pod 7)
│   └── frontend/         React dashboard (Pod 8)
├── infrastructure/
│   ├── docker/           Docker Compose configs
│   ├── kubernetes/       K8s manifests (base + overlays)
│   ├── timescaledb/      DB init scripts
│   ├── redis/            Redis config
│   ├── kafka/            Topic creation scripts
│   └── nginx/            Reverse proxy config
├── monitoring/           Prometheus, Grafana, Loki, Promtail
├── scripts/              Utility scripts
└── tests/                Integration & E2E tests
```

## Key Documents

- [System Architecture](docs/design/SYSTEM_ARCHITECTURE.md) -- 10-pod topology, data flows, failure modes
- [Market Data Feed](docs/design/MARKET_DATA_FEED_ARCHITECTURE.md) -- MDF v1.6 with P0 fixes
- [Strategy Orchestrator](docs/design/STRATEGY_ORCHESTRATOR_ARCHITECTURE.md) -- Orchestrator v2.0
- [Implementation Blueprint](docs/design/IMPLEMENTATION_BLUEPRINT.md) -- File-by-file build guide

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.12+, FastAPI, asyncpg, Pydantic v2 |
| Frontend | React 18, TypeScript, Zustand, React Query |
| Database | PostgreSQL 14 + TimescaleDB |
| Cache | Redis 7.2 (multi-DB) |
| Streaming | Apache Kafka 3.6 (KRaft) |
| IPC | gRPC + Protocol Buffers |
| Monitoring | Prometheus, Grafana, Loki, AlertManager |
| Container | Docker, Kubernetes |

## Development

```bash
make dev          # Start with hot-reload
make test         # Run all tests
make lint         # Run linters (ruff, mypy, eslint)
make proto        # Generate protobuf code
make migrate      # Run database migrations
```
