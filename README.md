# Chetak Trading Platform

**11-Pod Algorithmic Trading System** for Indian Markets (NSE/BSE) -- **QCLAW v2.2** "Cavalry Edition" (Event Sourcing + CQRS + SEBI Compliance)

## Architecture

| Pod | Service | Codename | Port | Purpose |
|-----|---------|----------|------|---------|
| 1 | TimescaleDB | **vault** | 5432 | Persistent storage, time-series data |
| 2 | Redis 7.2 | **pulse** | 6379 | Tick cache, sessions, pub/sub, CQRS projections |
| 3 | Kafka (KRaft) | **herald** | 9092 | Event sourcing, streaming |
| 4 | Feed Processor | **scout** | 8001 | Market data normalization, gRPC dispatch |
| 5 | Backend API (OMS) | **forge** | 8000 | REST/WebSocket API, Order Management |
| 6 | Strategy Engine | **brain** | 8002 | Signal generation, risk management |
| 7a | Worker (Celery) | **rider** | 9100 | Async tasks, backtests |
| 7b | Worker ML | **guru** | - | Model training (CPU-only PyTorch) |
| 7c | Projection Worker | **scribe** | 9101 | CQRS event consumer |
| 7d | Compliance Worker | **sentinel** | 9102 | SEBI OTR monitoring |
| 8 | Simulation | **arena** | 8003 | Backtesting engine |
| 9 | Frontend | **visor** | 3000 | React dashboard |
| 10 | Monitoring | **watchtower/mirror/bugle** | 9090/3001/9094 | Prometheus + Grafana + AlertManager |
| 11 | Telegram Bot | **messenger** | - | Alert notifications |

## Data Paths

- **Critical Path** (<200us): gRPC binary stream for live strategy execution
- **Event Path** (<5ms): Kafka Event Sourcing topics for order/position state changes
- **Fast Path** (<500ms): Redis Streams with binary protocol for UI/caching
- **Slow Path** (<10ms): Kafka with LZ4 batching for historical storage

## Quick Start

```bash
# 1. Build all Docker images (deps-base first, then services in parallel)
./scripts/build.sh

# 2. Start the full stack
docker compose -f infrastructure/docker/docker-compose.yml up -d

# 3. Run tests (1,100 total across 15 suites)
bash scripts/ci-local.sh                                             # All 1,100 tests
# Or individually:
cd services/backend && pytest tests/ -v                              # 202
cd services/strategy-engine && pytest tests/ -v                      # 300
cd services/feed-processor && pytest tests/ -v                       # 42
cd services/simulation && pytest tests/ -v                           # 25
cd services/frontend && npm test                                     # 249
```

## Project Structure

```
chetak-main-system/
├── docs/                   Architecture & reference documentation
│   ├── TECHNICAL_SPEC.md     Authoritative module reference
│   ├── DATA_FLOWS.md         Redis keys, Kafka topics, gRPC, DB schema
│   ├── ROADMAP.md            3-phase development priorities
│   ├── adr/                  Architecture Decision Records (8)
│   ├── design/               Design documents + implementation status
│   └── enhancements/         Enhancement proposals
├── proto/                  Shared gRPC protobuf definitions
│   └── marketdata/v1/        TickService (StreamTicks, Subscribe, GetHealth)
├── packages/               Shared QCLAW packages (11)
│   ├── chetak-models/          Pydantic domain models
│   ├── chetak-config-common/   Logging, retry, registry utilities
│   ├── chetak-infra-common/    RedisManager, KafkaProducerManager
│   ├── chetak-strategies/      Strategy library + indicator engine
│   ├── chetak-events/          Event Sourcing (EventPublisher)
│   ├── chetak-projections/     CQRS read-model projections
│   ├── chetak-risk-common/     RiskCheck ABC + builtin checks
│   ├── chetak-stubs/           Generated gRPC/protobuf stubs
│   ├── chetak-features/        Feature engineering
│   ├── chetak-broker-common/   Broker adapter interfaces
│   └── chetak-analytics-common/ Sharpe, drawdown, profit factor
├── services/
│   ├── backend/              API + OMS (forge)
│   ├── strategy-engine/      Signal generation + risk (brain)
│   ├── feed-processor/       Market data feed (scout)
│   ├── worker/               Celery tasks + ML + projections + compliance
│   ├── simulation/           Backtesting engine (arena)
│   ├── frontend/             React dashboard (visor)
│   └── telegram-bot/         Alert notifications (messenger)
├── infrastructure/
│   ├── docker/               Docker Compose configs + Dockerfile.deps-base
│   └── timescaledb/          DB init scripts + migrations
├── monitoring/             Prometheus, Grafana, Loki, Tempo, AlertManager
├── scripts/                Build, test, codegen, benchmarking utilities
└── .claude/                Agent skills, hooks, and configurations
```

## Key Documents

- [Technical Spec](docs/TECHNICAL_SPEC.md) -- Authoritative module-by-module reference
- [Data Flows](docs/DATA_FLOWS.md) -- Redis keys, Kafka topics, gRPC, order/tick flow traces
- [Roadmap](docs/ROADMAP.md) -- Near-term, medium-term, and future priorities
- [Implementation Status](docs/design/IMPLEMENTATION_STATUS.md) -- Current build status and test counts
- [ADRs](docs/adr/) -- 8 Architecture Decision Records

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.12+, FastAPI, asyncpg, Pydantic v2 |
| Frontend | React 19, TypeScript 5.x, Zustand 5, shadcn/ui, TanStack Query |
| Database | PostgreSQL 14 + TimescaleDB 2.17 |
| Cache | Redis 7.2 (6-DB allocation) |
| Streaming | Apache Kafka 3.6 (KRaft mode) |
| IPC | gRPC + Protocol Buffers |
| Monitoring | Prometheus, Grafana, Loki, Tempo, AlertManager |
| Container | Docker (BuildKit), shared deps-base image |

## Development

```bash
# Backend (hot-reload)
cd services/backend && uvicorn src.main:app --reload --port 8000

# Frontend (dev server)
cd services/frontend && npm run dev

# Tests by service
cd services/backend && pytest tests/ -v
cd services/strategy-engine && pytest tests/ -v
cd services/simulation && pytest tests/ -v
cd services/frontend && npm test

# Lint
ruff check services/ packages/

# Build Docker images
./scripts/build.sh                  # Full build (deps-base + all services)
./scripts/build.sh --deps-only      # Only shared deps-base image
./scripts/build.sh --no-deps        # Only service images

# Generate gRPC stubs
python scripts/generate_protos.py
```

## QCLAW Architecture

Every service follows **QCLAW** (Quantitative Command-Logic-Adapter-Worker):

```
Q-Command  -> Market Interface (API endpoints, gRPC handlers)
Q-Logic    -> Alpha Generation & Risk (Pure functions, zero infra imports)
Q-Adapter  -> Connectivity (EventPublisher, Redis, TimescaleDB)
Q-Worker   -> Projections & Compliance (EventConsumer, OTR calculator)
```

See [CLAUDE.md](CLAUDE.md) for full agent context, code patterns, and development guidelines.
