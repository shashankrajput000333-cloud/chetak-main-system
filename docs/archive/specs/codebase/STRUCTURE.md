# Project Structure

**Root:** `chetak-main-system/`

## Directory Tree

```
chetak-main-system/
├── services/                    # 7 deployable services
│   ├── backend/                 # Pod 5: forge (FastAPI OMS/API, :8000)
│   │   ├── src/
│   │   │   ├── api/v1/endpoints/    # Q-Command: REST endpoints
│   │   │   ├── oms/                 # Q-Logic + Q-Command: order management
│   │   │   │   ├── guards/          # Guard chain (kill_switch, risk, rate_limit)
│   │   │   │   ├── execution/       # Broker adapters (OrderRouter)
│   │   │   │   ├── lifecycle/       # Order state machine, fill tracking
│   │   │   │   ├── monitoring/      # Business metrics, fill quality
│   │   │   │   ├── risk/            # Margin simulator
│   │   │   │   └── symbols/         # Canonical symbol mapper
│   │   │   └── repositories/        # Q-Adapter: PostgreSQL repos
│   │   ├── requirements/            # base.txt, grpc.txt, dev.txt
│   │   └── tests/
│   ├── strategy-engine/         # Pod 6: brain (:8002)
│   │   ├── src/
│   │   │   ├── services/            # DDD: 5 application services
│   │   │   ├── communication/       # Q-Adapter: Redis, gRPC, Kafka
│   │   │   ├── positions/           # Position mgmt, exit, trailing stop
│   │   │   ├── risk/                # Kill switch, pre-trade validation
│   │   │   ├── strategies/          # Registry, base class
│   │   │   ├── lifecycle/           # Daily orchestrator, health monitor
│   │   │   ├── analytics/           # Trade journal, performance store
│   │   │   ├── ml/                  # Model server (inference)
│   │   │   └── signal_pipeline/     # Indicator engine (re-export)
│   │   └── tests/
│   ├── feed-processor/          # Pod 4: scout (:50051, :8001)
│   │   ├── src/
│   │   │   ├── broker_adapters/     # Fyers, Zerodha, Upstox, Shoonya
│   │   │   ├── grpc/                # TickService gRPC server
│   │   │   └── processing/          # Tick processor, tiered dispatcher
│   │   └── tests/
│   ├── worker/                  # Pods 7a-7d: rider, guru, scribe, sentinel
│   │   ├── src/
│   │   │   ├── compliance/          # OTR calculator, compliance worker
│   │   │   ├── projections/         # CQRS read-side consumer
│   │   │   └── tasks/               # Celery task definitions
│   │   └── tests/
│   ├── simulation/              # Pod 8: arena (:8003)
│   ├── frontend/                # Pod 9: visor (:3000)
│   │   └── src/components/          # React components (ui/, forms/)
│   └── telegram-bot/            # Pod 11: messenger
├── packages/                    # 11 shared Python packages
│   ├── chetak-models/               # Frozen dataclasses, enums
│   ├── chetak-config-common/        # Logging, tracing, retry, registry
│   ├── chetak-infra-common/         # RedisManager, KafkaManager, IdentityService
│   ├── chetak-risk-common/          # RiskCheck ABC, DuplicateOrder, LotSize, Circuit
│   ├── chetak-strategies/           # Strategy base, indicators, regime, correlation
│   ├── chetak-analytics-common/     # Sharpe, drawdown, PF, Greeks, IV surface
│   ├── chetak-events/               # Event sourcing models + EventPublisher
│   ├── chetak-projections/          # CQRS read-side projections
│   ├── chetak-broker-common/        # Broker adapter base, connection state
│   ├── chetak-features/             # Feature engineering
│   └── chetak-stubs/                # gRPC generated protobuf stubs
├── infrastructure/
│   └── docker/
│       └── docker-compose.yml       # 15 core + 6 optional containers
├── monitoring/                  # Prometheus rules, Grafana dashboards, Tempo config
├── proto/                       # Protobuf definitions
│   └── marketdata/v1/tick_service.proto
├── scripts/                     # build.sh, bootstrap.sh, generate_protos.py
├── docs/                        # 30+ documentation files (see docs/README.md)
├── CLAUDE.md                    # Agent context (auto-loaded)
└── CHANGELOG.md
```

## Where Things Live

**Order submission:**
- UI: `frontend/src/` → API call
- Endpoint: `backend/src/api/v1/endpoints/`
- Logic: `backend/src/oms/gateway.py` (guard chain)
- Routing: `backend/src/oms/execution/` (broker adapters)
- State: `backend/src/oms/lifecycle/` (order lifecycle)

**Strategy execution:**
- Strategies: `packages/chetak-strategies/src/chetak_strategies/builtin/`
- Tick eval: `strategy-engine/src/services/tick_evaluation.py`
- Signals: `strategy-engine/src/services/signal_service.py`
- Positions: `strategy-engine/src/positions/`

**Market data:**
- Broker WS: `feed-processor/src/broker_adapters/`
- Processing: `feed-processor/src/processing/processor.py`
- gRPC: `feed-processor/src/grpc/grpc_service.py`

**Configuration:**
- Docker: `infrastructure/docker/docker-compose.yml`
- Env: `.env` (from `.env.example`)
- Per-service: `services/*/src/config.py` (Pydantic Settings)
