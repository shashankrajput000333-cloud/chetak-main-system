# Chetak Trading Platform -- Implementation Blueprint

> [!CAUTION]
> **DEPRECATED (2026-02-17):** This document was the original build blueprint. The **authoritative module reference** is now [`docs/TECHNICAL_SPEC.md`](../TECHNICAL_SPEC.md). The **data flow reference** is [`docs/DATA_FLOWS.md`](../DATA_FLOWS.md). File paths and directory structures below may be outdated — the codebase has been restructured since this blueprint was written.
>
> **Key differences from current code:**
> - All services use `src/` directory (not `app/`)
> - OMS is restructured into `lifecycle/`, `guards/`, `monitoring/`, `execution/`, `risk/`, `order_types/` subdirectories
> - Feed processor uses `processing/`, `grpc/`, `broker_adapters/` subdirectories
> - Strategy engine uses `communication/`, `signal_pipeline/`, `positions/`, `risk/`, `lifecycle/`, `analytics/`, `ml/`, `optimization/` subdirectories
> - 11 shared packages (not 8): chetak-infra-common, chetak-stubs, chetak-analytics-common added
> - PriceLevelTree/OrderList/SymbolBook/BookManager are **planned but not implemented**
> - chetak-config-common has additional modules: `registry.py`, `retry.py`, `logging.py`, `tracing.py`
> - `.env.example` does not exist

> **Version 1.1 (QCLAW)** | 10-Pod Production System | 2026-02-16

> [!NOTE]
> **QCLAW v2.0**: This blueprint now includes two additional shared packages: `packages/chetak-events/` (Event definitions + `EventPublisher`) and `packages/chetak-projections/` (CQRS read model projections). Pod 7 now includes `worker-projection` and `worker-compliance` containers. See `WORKER_ARCHITECTURE.md` v2.0.

---

## Document Control

| Version | Date       | Author           | Changes |
|---------|------------|------------------|---------|
| 1.0     | 2026-02-10 | System Architect | Complete implementation blueprint for 10-pod topology under main-system/ |

**Companion Documents:**
- `SYSTEM_ARCHITECTURE.md` -- Design rationale, pod topology, data flows, failure modes
- `MARKET_DATA_FEED_ARCHITECTURE.md` -- MDF v1.6 detailed design, P0 fixes
- `STRATEGY_ORCHESTRATOR_ARCHITECTURE.md` -- Orchestrator v2.0 session model
- `DOMAIN_ANALYSIS.md` -- DDD Strategic Design: subdomains, bounded contexts, shared packages
- `DOMAIN_GROUPING.md` -- Component-to-domain mapping, namespace refactoring plan, fitness functions
- `ARCHITECTURE_REVIEW.md` -- AWS deployment, security hardening, common domain detection, coding standards

---

## Table of Contents

1. [Project Structure Specification](#1-project-structure-specification)
2. [Docker Compose Configurations](#2-docker-compose-configurations)
3. [Kubernetes Manifests](#3-kubernetes-manifests)
4. [Protobuf Definitions](#4-protobuf-definitions)
5. [Service-by-Service Implementation Guide](#5-service-by-service-implementation-guide)
6. [Monitoring Configuration](#6-monitoring-configuration)
7. [CI/CD Pipeline](#7-cicd-pipeline)
8. [Infrastructure Init Scripts](#8-infrastructure-init-scripts)
9. [Migration Guide from Current System](#9-migration-guide-from-current-system)

---

## 1. Project Structure Specification

### 1.1 Complete Directory Tree

Every file that must exist in the `main-system/` project root. Files marked `[EXISTING]` already exist; all others must be created.

```
main-system/
│
├── README.md                                  # Project overview, quickstart, architecture summary
├── Makefile                                   # Unified build/start/test/deploy commands
├── .env.example                               # All environment variables with documentation
├── .gitignore                                 # Python, Node, Docker, IDE ignores
│
├── docs/                                      # [EXISTING] Architecture documentation
│   ├── design/                                # Core design documents
│   │   ├── SYSTEM_ARCHITECTURE.md             # [EXISTING] 10-pod topology v2.0
│   │   ├── MARKET_DATA_FEED_ARCHITECTURE.md   # [EXISTING] MDF v1.6 design
│   │   ├── STRATEGY_ORCHESTRATOR_ARCHITECTURE.md # [EXISTING] Orchestrator v2.0
│   │   ├── IMPLEMENTATION_BLUEPRINT.md        # [THIS DOCUMENT]
│   │   └── MARKET_DATA_FEED_RESEARCH.md       # [EXISTING] MDF research
│   ├── RUNBOOK.md                             # Operations runbook for on-call
│   └── (other existing docs...)               # [EXISTING] 170+ documentation files
│
├── packages/                                  # Shared Python packages (DDD Shared Kernels)
│   ├── chetak-models/                         # Shared DTOs: NormalizedTick, OrderRequest, ManagedOrder
│   │   ├── pyproject.toml                     # Package metadata, version
│   │   ├── src/
│   │   │   └── chetak_models/
│   │   │       ├── __init__.py
│   │   │       ├── tick.py                    # NormalizedTick, TickData
│   │   │       ├── order.py                   # OrderRequest, OrderAck, OrderFill
│   │   │       ├── position.py                # Position, PositionSnapshot, Entry
│   │   │       ├── strategy.py                # StrategyConfig, StrategyState
│   │   │       └── enums.py                   # OrderSide, OrderType, ProductType
│   │   └── tests/
│   │       └── test_serialization.py          # Round-trip serialization parity tests
│   │
│   ├── chetak-features/                       # Shared FeatureRegistry + FeatureComputer
│   │   ├── pyproject.toml                     # CRITICAL: version bump triggers CI parity test
│   │   ├── src/
│   │   │   └── chetak_features/
│   │   │       ├── __init__.py
│   │   │       ├── registry.py                # FeatureDefinition, CORE_FEATURES, FeatureRegistry
│   │   │       ├── compute.py                 # FeatureComputer (shared between Pod 6 + Pod 7)
│   │   │       └── drift.py                   # PSI-based drift detection utilities
│   │   └── tests/
│   │       ├── test_registry.py               # Feature index immutability tests
│   │       └── test_parity.py                 # CRITICAL: online vs offline byte-identical output
│   │
│   ├── chetak-strategies/                     # Shared BaseStrategy + IndicatorEngine (NO communication)
│   │   ├── pyproject.toml
│   │   ├── src/
│   │   │   └── chetak_strategies/
│   │   │       ├── __init__.py
│   │   │       ├── base.py                    # BaseStrategy ABC
│   │   │       ├── indicators.py              # IndicatorEngine, Candle, SymbolState
│   │   │       ├── conditions.py              # ConditionEvaluator, Condition
│   │   │       └── builtin/                   # Built-in strategies
│   │   │           ├── __init__.py
│   │   │           ├── ema_crossover.py
│   │   │           ├── momentum_intraday.py
│   │   │           ├── mean_reversion.py
│   │   │           └── ml_signal.py
│   │   └── tests/
│   │       ├── test_base_strategy.py
│   │       └── test_no_communication_imports.py  # Verify no Redis/gRPC/Kafka imports
│   │
│   ├── chetak-broker-common/                  # Shared broker abstraction (credentials, health, circuit breaker)
│   │   ├── pyproject.toml
│   │   ├── src/
│   │   │   └── chetak_broker_common/
│   │   │       ├── __init__.py
│   │   │       ├── credentials.py             # BrokerCredentials, encrypted storage
│   │   │       ├── health.py                  # BrokerHealth, BrokerHealthScorer
│   │   │       ├── circuit_breaker.py         # CircuitBreaker, CircuitBreakerConfig
│   │   │       └── enums.py                   # BrokerName, ConnectionState
│   │   └── tests/
│   │       └── test_circuit_breaker.py
│   │
│   ├── chetak-risk-common/                    # Shared RiskPolicy configuration
│   │   ├── pyproject.toml
│   │   ├── src/
│   │   │   └── chetak_risk_common/
│   │   │       ├── __init__.py
│   │   │       ├── policy.py                  # RiskPolicy, RiskLevel, RiskThresholds
│   │   │       ├── loader.py                  # PolicyLoader (reads from TimescaleDB, caches 60s)
│   │   │       └── result.py                  # RiskCheckResult, RiskRejection
│   │   └── tests/
│   │       └── test_policy.py
│   │
│   └── chetak-config-common/                  # Shared infrastructure (base config, health, metrics)
│       ├── pyproject.toml
│       ├── src/
│       │   └── chetak_config_common/
│       │       ├── __init__.py
│       │       ├── base.py                    # ChetakBaseSettings (common Pydantic settings)
│       │       ├── health.py                  # create_health_router() (FastAPI /health /ready /metrics)
│       │       └── metrics.py                 # Metric factory helpers (standard buckets, counters)
│       └── tests/
│           ├── test_base_settings.py
│           └── test_health_router.py
│
├── proto/                                     # Shared gRPC protobuf definitions
│   ├── buf.yaml                               # Buf configuration for proto linting
│   ├── buf.gen.yaml                           # Buf code generation config
│   ├── marketdata/
│   │   └── v1/
│   │       └── tick_service.proto             # Tick streaming, subscriptions
│   ├── orchestrator/
│   │   └── v1/
│   │       └── orchestrator_service.proto     # Strategy management, broker metrics
│   └── oms/
│       └── v1/
│           └── oms_service.proto              # OMS gRPC (future pod split, OMS_MODE=remote)
│
├── services/                                  # Application services (Pods 4-9)
│   │
│   ├── feed-processor/                        # Pod 4 -- Market Data Feed (single pod, all brokers)
│   │   ├── Dockerfile                         # Multi-stage: builder + slim runtime
│   │   ├── Dockerfile.dev                     # Development with hot-reload
│   │   ├── requirements.txt                   # Python dependencies
│   │   ├── pyproject.toml                     # Project metadata, ruff/mypy config
│   │   ├── src/
│   │   │   ├── __init__.py
│   │   │   ├── main.py                        # Entry point: start gRPC server, WS receivers
│   │   │   ├── config.py                      # Pydantic Settings model for all env vars
│   │   │   ├── websocket_receiver.py          # Broker WebSocket connection manager
│   │   │   ├── normalizer.py                  # orjson-based tick normalization
│   │   │   ├── tiered_dispatcher.py           # Dispatch to gRPC/Redis/Kafka paths
│   │   │   ├── grpc_server.py                 # TickService gRPC server + StreamTicks
│   │   │   ├── grpc_subscription.py           # TickService.Subscribe handler (control plane)
│   │   │   ├── redis_writer.py                # Binary XADD with pipelining
│   │   │   ├── kafka_producer.py              # Batched LZ4 producer
│   │   │   ├── binary_codec.py                # BinaryTickCodec (xxhash, 40-byte struct)
│   │   │   ├── sequence_validator.py          # Gap detection, duplicate filtering
│   │   │   ├── backpressure.py                # Bounded queue management
│   │   │   ├── health.py                      # /health, /ready, /metrics endpoints
│   │   │   ├── metrics.py                     # All Prometheus metrics definitions
│   │   │   ├── shutdown.py                    # Graceful per-component shutdown
│   │   │   └── broker_adapters/               # Broker-specific WebSocket adapters
│   │   │       ├── __init__.py
│   │   │       ├── base.py                    # Abstract broker adapter
│   │   │       ├── fyers_adapter.py           # Fyers WebSocket adapter
│   │   │       ├── zerodha_adapter.py         # Zerodha WebSocket adapter
│   │   │       ├── upstox_adapter.py          # Upstox WebSocket adapter
│   │   │       └── shoonya_adapter.py         # Shoonya WebSocket adapter
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── conftest.py                    # Fixtures: mock broker, Redis, Kafka
│   │       ├── test_normalizer.py
│   │       ├── test_binary_codec.py
│   │       ├── test_sequence_validator.py
│   │       ├── test_tiered_dispatcher.py
│   │       ├── test_backpressure.py
│   │       └── test_grpc_server.py
│   │
│   ├── backend/                               # Pod 5 -- Backend API + Orchestrator + OMS
│   │   ├── Dockerfile                         # Multi-stage: deps + runtime
│   │   ├── Dockerfile.dev                     # Development with hot-reload
│   │   ├── requirements/
│   │   │   ├── base.txt                       # Core: FastAPI, asyncpg, Redis, Celery, Pydantic
│   │   │   ├── brokers.txt                    # Broker SDKs: fyers-apiv3, kiteconnect, etc.
│   │   │   ├── grpc.txt                       # gRPC: grpcio, grpcio-tools, protobuf
│   │   │   ├── dev.txt                        # Dev: ruff, mypy, pytest, black
│   │   │   └── monitoring.txt                 # Monitoring: prometheus_client, opentelemetry
│   │   ├── pyproject.toml
│   │   ├── alembic.ini                        # Database migration config
│   │   ├── alembic/
│   │   │   ├── env.py
│   │   │   ├── script.py.mako
│   │   │   └── versions/                      # Migration scripts
│   │   │       └── 001_initial_schema.py
│   │   ├── app/
│   │   │   ├── __init__.py
│   │   │   ├── main.py                        # FastAPI app factory, lifespan, CORS
│   │   │   ├── api/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── deps.py                    # Dependency injection: DB session, Redis, auth
│   │   │   │   └── v1/
│   │   │   │       ├── __init__.py
│   │   │   │       ├── router.py              # Aggregates all v1 routers
│   │   │   │       ├── auth.py                # Login, PIN auth, JWT token endpoints
│   │   │   │       ├── strategies.py          # Strategy CRUD endpoints
│   │   │   │       ├── trading.py             # Order placement, position management
│   │   │   │       ├── brokers.py             # Broker connection, status, credentials
│   │   │   │       ├── market_data.py         # Market data query endpoints
│   │   │   │       ├── backtest.py            # Backtesting endpoints
│   │   │   │       ├── reports.py             # P&L, performance reports
│   │   │   │       ├── system.py              # System health, config, admin
│   │   │   │       ├── webhooks.py            # Chartink, external signal webhooks
│   │   │   │       └── orchestrator.py        # Strategy Orchestrator REST API
│   │   │   ├── orchestrator/                  # Strategy Orchestrator Module
│   │   │   │   ├── __init__.py
│   │   │   │   ├── strategy_manager.py        # Strategy lifecycle state machine
│   │   │   │   ├── subscription_coordinator.py # Session-based MDF subscriptions
│   │   │   │   ├── broker_selector.py         # Weighted scoring engine
│   │   │   │   ├── conflict_resolver.py       # Priority-based conflict resolution
│   │   │   │   ├── state_reconciler.py        # Periodic sync with Feed Processors
│   │   │   │   ├── circuit_breaker.py         # Resilient gRPC communication
│   │   │   │   ├── mdf_client.py              # gRPC client for Feed Processor APIs
│   │   │   │   ├── analytics.py               # Cost tracking, performance analytics
│   │   │   │   └── metrics.py                 # Orchestrator Prometheus metrics
│   │   │   ├── core/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── config.py                  # Pydantic Settings (all env vars)
│   │   │   │   ├── database.py                # asyncpg connection pool + session
│   │   │   │   ├── redis_client.py            # Multi-DB Redis connection manager
│   │   │   │   ├── kafka_client.py            # Kafka producer for events
│   │   │   │   ├── auth.py                    # JWT + PIN authentication logic
│   │   │   │   ├── security.py                # Password hashing, token validation
│   │   │   │   ├── middleware.py              # CORS, rate limiting, request logging
│   │   │   │   └── logging_config.py          # Structured JSON logging
│   │   │   ├── models/                        # SQLAlchemy ORM models
│   │   │   │   ├── __init__.py
│   │   │   │   ├── base.py                    # DeclarativeBase, common mixins
│   │   │   │   ├── user.py                    # User, Role models
│   │   │   │   ├── strategy.py                # Strategy, StrategySession models
│   │   │   │   ├── order.py                   # Order, Position models
│   │   │   │   ├── historical_data.py         # HistoricalTick hypertable model
│   │   │   │   └── audit.py                   # AuditLog model
│   │   │   ├── schemas/                       # Pydantic request/response schemas
│   │   │   │   ├── __init__.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── strategy.py
│   │   │   │   ├── order.py
│   │   │   │   ├── market_data.py
│   │   │   │   └── orchestrator.py
│   │   │   ├── brokers/                       # Broker integrations
│   │   │   │   ├── __init__.py
│   │   │   │   ├── base.py                    # Abstract broker interface
│   │   │   │   ├── factory.py                 # Broker factory (Fyers/Zerodha/Upstox/Shoonya)
│   │   │   │   ├── fyers.py
│   │   │   │   ├── zerodha.py
│   │   │   │   ├── upstox.py
│   │   │   │   ├── shoonya.py
│   │   │   │   └── mock_broker.py             # Mock broker for testing/paper trading
│   │   │   ├── strategies/                    # Strategy engines
│   │   │   │   ├── __init__.py
│   │   │   │   ├── base.py                    # Abstract strategy interface
│   │   │   │   ├── momentum.py
│   │   │   │   ├── mean_reversion.py
│   │   │   │   ├── pairs_trading.py
│   │   │   │   └── ema_crossover.py
│   │   │   ├── oms/                           # Order Management System (separable module)
│   │   │   │   ├── __init__.py               # OMSCore class (wires all components)
│   │   │   │   ├── gateway.py                # OMSGateway ABC + LocalOMSGateway + GrpcOMSGateway
│   │   │   │   ├── config.py                 # OMSConfig (OMS_MODE, OMS_GRPC_ADDRESS, etc.)
│   │   │   │   ├── models.py                 # ManagedOrder, FillRecord, enums, paisa utilities
│   │   │   │   ├── order_book.py             # PriceLevelTree, OrderList, SymbolBook, BookManager
│   │   │   │   ├── order_lifecycle.py        # OrderLifecycleManager (state machine, transitions)
│   │   │   │   ├── order_router.py           # OrderRouter (broker selection, routing, price checks)
│   │   │   │   ├── fill_tracker.py           # FillTracker (fill processing, avg price, dedup)
│   │   │   │   ├── advanced_orders.py        # BracketOrderMgr, CoverOrderMgr, GTTMonitor,
│   │   │   │   │                             #   IcebergExecutor, TWAPExecutor
│   │   │   │   ├── risk_layer3.py            # Rate limiter, capital check, broker health, market hours
│   │   │   │   ├── slippage_monitor.py       # Per-fill slippage tracking + alerts
│   │   │   │   ├── book_publisher.py         # Redis SET book snapshots for Pod 6 OrderFlowFeatures
│   │   │   │   ├── redis_subscriber.py       # RedisOrderSubscriber (orders:new from Pod 6)
│   │   │   │   ├── metrics.py                # OMS Prometheus metrics (20+)
│   │   │   │   └── health.py                 # Health endpoints (standalone pod mode)
│   │   │   ├── services/                      # Business logic services
│   │   │   │   ├── __init__.py
│   │   │   │   ├── order_service.py           # Thin wrapper: delegates to OMSGateway
│   │   │   │   ├── position_service.py
│   │   │   │   ├── backtest_service.py
│   │   │   │   └── report_service.py
│   │   │   └── websocket/                     # WebSocket handlers
│   │   │       ├── __init__.py
│   │   │       ├── manager.py                 # WebSocket connection manager
│   │   │       └── tick_bridge.py             # Redis Streams -> WebSocket bridge
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── conftest.py
│   │       ├── unit/
│   │       │   ├── test_strategy_manager.py
│   │       │   ├── test_subscription_coordinator.py
│   │       │   ├── test_broker_selector.py
│   │       │   ├── test_conflict_resolver.py
│   │       │   └── test_circuit_breaker.py
│   │       ├── oms/                              # OMS module tests
│   │       │   ├── __init__.py
│   │       │   ├── conftest.py                   # Fixtures: MockBroker, sample orders/fills
│   │       │   ├── test_order_book.py            # PriceLevelTree, OrderList, SymbolBook
│   │       │   ├── test_order_lifecycle.py       # State machine transition tests
│   │       │   ├── test_order_router.py          # Routing, broker selection, price checks
│   │       │   ├── test_fill_tracker.py          # Fill processing, dedup, slippage
│   │       │   ├── test_advanced_orders.py       # Bracket, cover, GTT, iceberg, TWAP
│   │       │   ├── test_risk_layer3.py           # Rate limit, capital, broker health
│   │       │   └── test_oms_integration.py       # E2E: place → route → fill → publish
│   │       ├── integration/
│   │       │   ├── test_orchestrator_flow.py
│   │       │   └── test_mdf_client.py
│   │       └── e2e/
│   │           └── test_strategy_lifecycle.py
│   │
│   ├── strategy-engine/                       # Pod 6 -- Strategy Engine + Risk Manager + ML Inference
│   │   ├── Dockerfile
│   │   ├── Dockerfile.dev
│   │   ├── requirements.txt
│   │   ├── pyproject.toml
│   │   ├── src/
│   │   │   ├── __init__.py
│   │   │   ├── main.py                        # Entry: gRPC consumer, engine startup
│   │   │   ├── config.py                      # Pydantic Settings
│   │   │   ├── strategies/                    # Strategy framework + built-ins
│   │   │   │   ├── __init__.py
│   │   │   │   ├── base.py                    # BaseStrategy interface
│   │   │   │   ├── ema_crossover.py           # EMA crossover strategy
│   │   │   │   ├── momentum_intraday.py       # Momentum intraday
│   │   │   │   ├── chartink_920.py            # Chartink 9:20 momentum
│   │   │   │   ├── mean_reversion.py          # Bollinger + RSI mean reversion
│   │   │   │   └── ml_signal.py               # Pure ML signal strategy
│   │   │   ├── execution/                     # Signal pipeline + position management
│   │   │   │   ├── __init__.py
│   │   │   │   ├── indicator_engine.py        # RSI, MACD, MA, BB, ATR, volume
│   │   │   │   ├── condition_evaluator.py     # Per-strategy condition evaluation
│   │   │   │   ├── signal_aggregator.py       # Weighted signal combination
│   │   │   │   ├── position_manager.py        # Entry/exit tracking, avg price, P&L
│   │   │   │   ├── trailing_stop_manager.py   # Dynamic trailing stop logic
│   │   │   │   ├── portfolio_state.py         # Multi-strategy portfolio view
│   │   │   │   └── order_publisher.py         # Redis pub/sub -> Pod 5 OMS
│   │   │   ├── risk/                          # Risk management
│   │   │   │   ├── __init__.py
│   │   │   │   ├── pre_trade_validator.py     # Position size, order value, deviation
│   │   │   │   ├── realtime_monitor.py        # Daily P&L, drawdown, exposure
│   │   │   │   ├── kill_switch.py             # Dead man switch, emergency halt
│   │   │   │   └── circuit_breaker.py         # Per-strategy halt
│   │   │   ├── ml/                            # ML inference (co-located)
│   │   │   │   ├── __init__.py
│   │   │   │   ├── feature_computer.py        # Real-time feature computation
│   │   │   │   ├── model_server.py            # Load models from Redis, run inference
│   │   │   │   └── signal_scorer.py           # Combine ML + rule-based scores
│   │   │   ├── grpc_consumer.py               # gRPC client to Pod 4 tick stream
│   │   │   ├── health.py                      # /health, /ready endpoints
│   │   │   └── metrics.py                     # Engine + risk Prometheus metrics
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── conftest.py
│   │       ├── test_strategies.py
│   │       ├── test_risk_manager.py
│   │       ├── test_signal_pipeline.py
│   │       └── test_position_manager.py
│   │
│   ├── worker/                                # Pod 7 -- Workers + Historical Writer + ML Training
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   ├── pyproject.toml
│   │   ├── src/
│   │   │   ├── __init__.py
│   │   │   ├── main.py                        # Entry: start Celery + Historical Writer
│   │   │   ├── config.py                      # Pydantic Settings
│   │   │   ├── celery_app.py                  # Celery application + Beat schedule
│   │   │   ├── historical_writer.py           # Kafka consumer -> TimescaleDB batch COPY
│   │   │   ├── tasks/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── order_tasks.py             # Order execution background tasks
│   │   │   │   ├── data_tasks.py              # Data sync, download tasks
│   │   │   │   ├── maintenance_tasks.py       # Cleanup, archival, daily P&L
│   │   │   │   └── notification_tasks.py      # Async notification delivery
│   │   │   ├── ml/                            # ML training pipeline
│   │   │   │   ├── __init__.py
│   │   │   │   ├── feature_engineering.py     # Compute features from historical data
│   │   │   │   ├── model_trainer.py           # XGBoost, LightGBM, LSTM training
│   │   │   │   ├── model_publisher.py         # Serialize + publish to Redis DB 4
│   │   │   │   └── validation.py              # Walk-forward validation
│   │   │   └── metrics.py                     # Worker Prometheus metrics
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── test_historical_writer.py
│   │       ├── test_tasks.py
│   │       └── test_ml_pipeline.py
│   │
│   ├── simulation/                            # Pod 8 -- Backtester + Paper Trading + Scanner
│   │   ├── Dockerfile
│   │   ├── Dockerfile.dev
│   │   ├── requirements.txt
│   │   ├── pyproject.toml
│   │   ├── src/
│   │   │   ├── __init__.py
│   │   │   ├── main.py                        # FastAPI app (:8003), entry point
│   │   │   ├── config.py                      # Pydantic Settings
│   │   │   ├── backtesting/                   # Backtesting engine
│   │   │   │   ├── __init__.py
│   │   │   │   ├── engine.py                  # BacktestEngine: data load, simulate, metrics
│   │   │   │   ├── data_loader.py             # Historical data from TimescaleDB
│   │   │   │   ├── simulated_execution.py     # Slippage, commission, partial fill models
│   │   │   │   ├── performance.py             # Sharpe, Sortino, drawdown, win rate
│   │   │   │   ├── walk_forward.py            # Walk-forward analysis
│   │   │   │   └── backtrader_adapter.py      # Optional Backtrader integration
│   │   │   ├── paper_trading/                 # Paper trading engine
│   │   │   │   ├── __init__.py
│   │   │   │   ├── engine.py                  # PaperTradingEngine
│   │   │   │   ├── virtual_portfolio.py       # Simulated positions, capital, P&L
│   │   │   │   ├── simulated_oms.py           # Simulated OMS (same API as live)
│   │   │   │   └── live_tick_consumer.py      # Redis stream reader for live sim
│   │   │   ├── scanner/                       # Stock scanner / screener
│   │   │   │   ├── __init__.py
│   │   │   │   ├── chartink_scanner.py        # Chartink API integration
│   │   │   │   ├── technical_screener.py      # Breakouts, crossovers, volume
│   │   │   │   └── stock_selector.py          # Score and rank stocks
│   │   │   ├── api/                           # FastAPI endpoints
│   │   │   │   ├── __init__.py
│   │   │   │   ├── backtest_routes.py         # /backtest/run, /backtest/{id}/results
│   │   │   │   ├── paper_trading_routes.py    # /paper-trading/portfolio, /order
│   │   │   │   └── scanner_routes.py          # /scanner/alerts, /scanner/scan
│   │   │   ├── health.py
│   │   │   └── metrics.py
│   │   └── tests/
│   │       ├── __init__.py
│   │       ├── test_backtesting.py
│   │       ├── test_paper_trading.py
│   │       └── test_scanner.py
│   │
│   └── frontend/                              # Pod 9 -- React Application
│       ├── Dockerfile                         # Multi-stage: node build + nginx
│       ├── Dockerfile.dev                     # Vite dev server
│       ├── nginx.conf                         # Nginx config with WebSocket proxy
│       ├── package.json
│       ├── tsconfig.json
│       ├── vite.config.ts
│       ├── index.html
│       └── src/
│           ├── main.tsx                       # React entry point
│           ├── App.tsx                        # Root component with routing
│           ├── api/
│           │   ├── client.ts                  # Axios instance with interceptors
│           │   ├── endpoints.ts               # API endpoint definitions
│           │   └── websocket.ts               # WebSocket client for real-time data
│           ├── components/
│           │   ├── Dashboard/                 # Main trading dashboard
│           │   ├── Charts/                    # TradingView-style charts
│           │   ├── Strategy/                  # Strategy management UI
│           │   ├── Orders/                    # Order book, placement
│           │   ├── Positions/                 # Active positions display
│           │   └── common/                    # Shared UI components
│           ├── pages/
│           │   ├── LoginPage.tsx
│           │   ├── DashboardPage.tsx
│           │   ├── StrategiesPage.tsx
│           │   ├── BacktestPage.tsx
│           │   ├── ReportsPage.tsx
│           │   └── SettingsPage.tsx
│           ├── stores/
│           │   ├── authStore.ts               # Zustand auth state
│           │   ├── marketStore.ts             # Real-time market data state
│           │   └── strategyStore.ts           # Strategy management state
│           ├── hooks/
│           │   ├── useAuth.ts
│           │   ├── useWebSocket.ts
│           │   └── useMarketData.ts
│           └── utils/
│               ├── formatters.ts
│               └── constants.ts
│
├── infrastructure/                            # Infrastructure-as-Code
│   │
│   ├── docker/                                # Docker Compose configurations
│   │   ├── docker-compose.yml                 # Development: all 10 services
│   │   ├── docker-compose.prod.yml            # Production: resource limits, no hot-reload
│   │   ├── docker-compose.test.yml            # Testing: ephemeral containers
│   │   └── .env.example                       # Documented env var template
│   │
│   ├── kubernetes/                            # Kubernetes manifests (all 10 pods)
│   │   ├── namespace.yaml                     # chetak-trading namespace + quotas
│   │   ├── network-policies.yaml              # Tier-based network isolation
│   │   ├── secrets.yaml                       # Secret templates (broker creds, DB passwords)
│   │   ├── pod-01-timescaledb/
│   │   │   ├── statefulset.yaml
│   │   │   ├── service.yaml
│   │   │   ├── configmap.yaml
│   │   │   └── pvc.yaml
│   │   ├── pod-02-redis/
│   │   │   ├── deployment.yaml
│   │   │   ├── service.yaml
│   │   │   ├── configmap.yaml
│   │   │   └── pvc.yaml
│   │   ├── pod-03-kafka/
│   │   │   ├── statefulset.yaml
│   │   │   ├── service.yaml
│   │   │   ├── configmap.yaml
│   │   │   └── pvc.yaml
│   │   ├── pod-04-feed-processor/
│   │   │   ├── deployment.yaml
│   │   │   ├── service.yaml
│   │   │   └── configmap.yaml
│   │   │   └── configmap.yaml
│   │   ├── pod-06-backend/
│   │   │   ├── deployment.yaml
│   │   │   ├── service.yaml
│   │   │   └── configmap.yaml
│   │   ├── pod-07-workers/
│   │   │   ├── deployment.yaml
│   │   │   └── configmap.yaml
│   │   ├── pod-08-frontend/
│   │   │   ├── deployment.yaml
│   │   │   └── service.yaml
│   │   ├── pod-09-metrics/
│   │   │   ├── deployment.yaml
│   │   │   ├── service.yaml
│   │   │   └── configmap.yaml
│   │   └── pod-10-dashboards/
│   │       ├── deployment.yaml
│   │       ├── service.yaml
│   │       └── configmap.yaml
│   │
│   ├── timescaledb/                           # Pod 1 configuration
│   │   ├── init.sql                           # Schema creation, hypertables, roles
│   │   ├── postgresql.conf                    # Tuned for trading workload
│   │   └── pg_hba.conf                        # Connection authentication
│   │
│   ├── redis/                                 # Pod 2 configuration
│   │   └── redis.conf                         # Multi-DB, maxmemory, persistence
│   │
│   ├── kafka/                                 # Pod 3 configuration
│   │   ├── server.properties                  # KRaft single-broker config
│   │   └── create-topics.sh                   # Topic auto-creation script
│   │
│   └── nginx/                                 # Pod 9 reverse proxy (Frontend)
│       └── nginx.conf                         # Static files + API/WS proxy
│
├── monitoring/                                # Pods 9/10 configuration
│   ├── prometheus/
│   │   ├── prometheus.yml                     # Scrape config for all 10 pods
│   │   └── alerts/
│   │       ├── feed-processor.yml             # MDF alert rules
│   │       ├── orchestrator.yml               # Orchestrator alert rules
│   │       └── infrastructure.yml             # DB, Redis, Kafka alert rules
│   ├── alertmanager/
│   │   └── alertmanager.yml                   # Notification routing
│   ├── grafana/
│   │   ├── grafana.ini                        # Grafana server config
│   │   ├── provisioning/
│   │   │   ├── datasources/
│   │   │   │   └── datasources.yml            # Prometheus + Loki datasources
│   │   │   └── dashboards/
│   │   │       └── dashboards.yml             # Dashboard auto-provisioning
│   │   └── dashboards/
│   │       ├── market-data-feed.json          # MDF dashboard
│   │       ├── strategy-orchestrator.json     # Orchestrator dashboard
│   │       ├── infrastructure.json            # DB/Redis/Kafka dashboard
│   │       └── trading-pnl.json               # Trading P&L dashboard
│   ├── loki/
│   │   └── loki-config.yml                    # Loki storage + retention
│   └── promtail/
│       └── promtail-config.yml                # Log collection from all services
│
├── scripts/                                   # Build, deploy, and test scripts
│   ├── build.ps1                              # PowerShell: build all Docker images
│   ├── build.sh                               # Bash: build all Docker images
│   ├── start.ps1                              # PowerShell: start services (dev/prod)
│   ├── start.sh                               # Bash: start services
│   ├── deploy-k8s.sh                          # Kubernetes deployment script
│   ├── generate-proto.sh                      # Generate Python/TS code from proto files
│   ├── run-tests.sh                           # Run all test suites
│   ├── validate-env.py                        # Validate all env vars are set
│   └── seed-data.py                           # Seed database with initial data
│
├── tests/                                     # Cross-service tests
│   ├── integration/
│   │   ├── test_tick_lifecycle.py             # Full tick path: broker -> DB
│   │   ├── test_strategy_deployment.py        # Deploy -> subscribe -> ticks -> undeploy
│   │   └── test_failover.py                   # Pod failure + recovery
│   └── e2e/
│       ├── conftest.py
│       └── test_full_trading_flow.py          # End-to-end trading scenario
│
└── .github/
    └── workflows/
        ├── ci.yml                             # Test + lint on PR
        ├── build.yml                          # Docker image build on merge
        └── deploy.yml                         # K8s deployment on release
```

### 1.2 File Count Summary

| Category | Directory | File Count | Description |
|----------|-----------|------------|-------------|
| **Shared packages** | `packages/` | 40 | 6 shared packages: 5 DDD Shared Kernels + 1 infra (see ARCHITECTURE_REVIEW.md) |
| Proto definitions | `proto/` | 5 | Buf config + 3 proto files (tick, orchestrator, oms) |
| Feed Processor | `services/feed-processor/` | 27 | Service + tests |
| Backend + Orchestrator + OMS | `services/backend/` | 78 | Largest service (includes oms/ separable module) |
| Worker + ML Training | `services/worker/` | 22 | Celery + Historical Writer + ML Pipeline (see WORKER_ARCHITECTURE.md) |
| Frontend | `services/frontend/` | 25 | React application |
| Docker configs | `infrastructure/docker/` | 4 | Compose files + env |
| Kubernetes manifests | `infrastructure/kubernetes/` | 25 | All 10 pods |
| Infrastructure configs | `infrastructure/{db,redis,kafka,nginx}/` | 6 | Init scripts + configs |
| Monitoring | `monitoring/` | 12 | Prometheus, Grafana, Loki |
| Scripts | `scripts/` | 9 | Build, deploy, test |
| Cross-service tests | `tests/` | 5 | Integration + E2E |
| CI/CD | `.github/workflows/` | 3 | Test, build, deploy |
| **Total** | | **~235** | |

### 1.3 Pod-to-Directory Mapping

| Pod | Service Name | Source Directory | Config Directory |
|-----|-------------|-----------------|-----------------|
| 1 | timescaledb | (official image) | `infrastructure/timescaledb/` |
| 2 | redis | (official image) | `infrastructure/redis/` |
| 3 | kafka | (official image) | `infrastructure/kafka/` |
| 4 | feed-processor | `services/feed-processor/` | `infrastructure/kubernetes/pod-04-feed-processor/` |
| 6 | backend | `services/backend/` | `infrastructure/kubernetes/pod-06-backend/` |
| 7 | worker | `services/worker/` | `infrastructure/kubernetes/pod-07-workers/` |
| 8 | frontend | `services/frontend/` | `infrastructure/kubernetes/pod-08-frontend/` |
| 9 | prometheus + alertmanager | (official images) | `monitoring/prometheus/`, `monitoring/alertmanager/` |
| 10 | grafana + loki + promtail | (official images) | `monitoring/grafana/`, `monitoring/loki/`, `monitoring/promtail/` |

---

## 2. Docker Compose Configurations

### 2.1 Development Docker Compose

File: `infrastructure/docker/docker-compose.yml`

```yaml
# =============================================================================
# CHETAK TRADING PLATFORM -- 10-POD DEVELOPMENT COMPOSE
# =============================================================================
#
# Maps directly to SYSTEM_ARCHITECTURE.md 10-Pod Topology:
#   Pod 1:  timescaledb          (TimescaleDB / PostgreSQL 14)
#   Pod 2:  redis                (Redis 7.2+)
#   Pod 3:  kafka                (Kafka 3.6 KRaft)
#   Pod 4:  feed-processor       (All 4 brokers: Fyers, Upstox, Zerodha, Shoonya)
#   Pod 5:  backend              (FastAPI + Strategy Orchestrator + OMS)
#   Pod 6:  strategy-engine      (Strategy Engine + Risk Manager + ML Inference)
#   Pod 7:  worker               (Celery + Beat + Historical Writer + ML Training)
#   Pod 8:  simulation           (Backtester + Paper Trading + Scanner)
#   Pod 9:  frontend             (React + Nginx)
#   Pod 10: monitoring           (Prometheus + AlertManager + Grafana + Loki + Promtail)
#
# USAGE:
#   docker compose up -d                     # Start all 10 services
#   docker compose --profile minimal up -d   # Start pods 1-2, 6, 8 only
#   docker compose logs -f backend           # Follow backend logs
#   docker compose down -v                   # Stop + remove volumes
#
# =============================================================================

name: chetak-trading

networks:
  chetak-net:
    driver: bridge
    ipam:
      config:
        - subnet: 172.28.0.0/16

volumes:
  timescaledb-data:
  redis-data:
  kafka-data:
  prometheus-data:
  grafana-data:
  loki-data:

services:

  # ═══════════════════════════════════════════════════════════════════════════
  # TIER 1: INFRASTRUCTURE (Pods 1-3)
  # ═══════════════════════════════════════════════════════════════════════════

  # --- Pod 1: TimescaleDB ---
  timescaledb:
    image: timescale/timescaledb:latest-pg14
    container_name: chetak-timescaledb
    restart: unless-stopped
    ports:
      - "5432:5432"
    environment:
      POSTGRES_USER: ${DB_USER:-postgres}
      POSTGRES_PASSWORD: ${DB_PASSWORD:-postgres}
      POSTGRES_DB: ${DB_NAME:-trading_db}
      TIMESCALEDB_TELEMETRY: "off"
    volumes:
      - timescaledb-data:/var/lib/postgresql/data
      - ../../infrastructure/timescaledb/init.sql:/docker-entrypoint-initdb.d/01-init.sql
      - ../../infrastructure/timescaledb/postgresql.conf:/etc/postgresql/postgresql.conf
    command: postgres -c config_file=/etc/postgresql/postgresql.conf
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${DB_USER:-postgres} -d ${DB_NAME:-trading_db}"]
      interval: 5s
      timeout: 5s
      retries: 10
      start_period: 30s
    networks:
      chetak-net:
        ipv4_address: 172.28.1.1

  # --- Pod 2: Redis ---
  redis:
    image: redis:7.2-alpine
    container_name: chetak-redis
    restart: unless-stopped
    ports:
      - "6379:6379"
    volumes:
      - redis-data:/data
      - ../../infrastructure/redis/redis.conf:/usr/local/etc/redis/redis.conf
    command: redis-server /usr/local/etc/redis/redis.conf
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 10
    networks:
      chetak-net:
        ipv4_address: 172.28.1.2

  # --- Pod 3: Kafka (KRaft) ---
  kafka:
    image: apache/kafka:3.7.0
    container_name: chetak-kafka
    restart: unless-stopped
    ports:
      - "9092:9092"
      - "9093:9093"
    environment:
      KAFKA_NODE_ID: 0
      KAFKA_PROCESS_ROLES: broker,controller
      KAFKA_LISTENERS: PLAINTEXT://0.0.0.0:9092,CONTROLLER://0.0.0.0:9093
      KAFKA_ADVERTISED_LISTENERS: PLAINTEXT://kafka:9092
      KAFKA_CONTROLLER_LISTENER_NAMES: CONTROLLER
      KAFKA_CONTROLLER_QUORUM_VOTERS: 0@kafka:9093
      KAFKA_LISTENER_SECURITY_PROTOCOL_MAP: CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT
      KAFKA_NUM_PARTITIONS: 6
      KAFKA_DEFAULT_REPLICATION_FACTOR: 1
      KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR: 1
      KAFKA_LOG_RETENTION_HOURS: 168
      KAFKA_LOG_SEGMENT_BYTES: 536870912
      KAFKA_COMPRESSION_TYPE: lz4
      CLUSTER_ID: "chetak-kafka-cluster-001"
    volumes:
      - kafka-data:/var/lib/kafka/data
    healthcheck:
      test: ["CMD-SHELL", "/opt/kafka/bin/kafka-broker-api-versions.sh --bootstrap-server localhost:9092 > /dev/null 2>&1"]
      interval: 10s
      timeout: 10s
      retries: 10
      start_period: 30s
    networks:
      chetak-net:
        ipv4_address: 172.28.1.3

  # Topic auto-creation (runs once then exits)
  kafka-init:
    image: apache/kafka:3.7.0
    container_name: chetak-kafka-init
    depends_on:
      kafka:
        condition: service_healthy
    entrypoint: ["/bin/bash", "-c"]
    command:
      - |
        echo "Creating Kafka topics..."
        /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --create --if-not-exists \
          --topic market-data.ticks --partitions 6 --replication-factor 1 \
          --config compression.type=lz4 --config retention.ms=604800000
        /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --create --if-not-exists \
          --topic market-data.dlq --partitions 1 --replication-factor 1 \
          --config retention.ms=2592000000
        /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --create --if-not-exists \
          --topic strategy.events --partitions 3 --replication-factor 1 \
          --config compression.type=lz4 --config retention.ms=2592000000
        /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --create --if-not-exists \
          --topic order.events --partitions 3 --replication-factor 1 \
          --config compression.type=lz4 --config retention.ms=7776000000
        /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --create --if-not-exists \
          --topic strategy.signals --partitions 3 --replication-factor 1 \
          --config compression.type=lz4 --config retention.ms=2592000000
        /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --create --if-not-exists \
          --topic risk.events --partitions 1 --replication-factor 1 \
          --config compression.type=lz4 --config retention.ms=7776000000
        echo "Topics created."
        /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 --list
    networks:
      - chetak-net

  # ═══════════════════════════════════════════════════════════════════════════
  # TIER 2: MARKET DATA FEED (Pods 4-5)
  # ═══════════════════════════════════════════════════════════════════════════

  # --- Pod 4: Feed Processor A (Shard A) ---
  feed-processor:
    build:
      context: ../../services/feed-processor
      dockerfile: Dockerfile.dev
    container_name: chetak-feed-processor
    restart: unless-stopped
    ports:
      - "50051:50051"    # gRPC TickService
      - "8001:8001"      # Health + Metrics
    environment:
      GRPC_PORT: 50051
      HEALTH_PORT: 8001
      REDIS_HOST: redis
      REDIS_PORT: 6379
      REDIS_DB: 1
      KAFKA_BOOTSTRAP_SERVERS: kafka:9092
      KAFKA_TOPIC: market-data.ticks
      KAFKA_COMPRESSION: lz4
      KAFKA_LINGER_MS: 5
      REDIS_BINARY_PROTOCOL: "true"
      # All 4 broker credentials (single pod, v2.0)
      FYERS_CLIENT_ID: ${FYERS_CLIENT_ID:-}
      FYERS_SECRET_KEY: ${FYERS_SECRET_KEY:-}
      FYERS_ACCESS_TOKEN: ${FYERS_ACCESS_TOKEN:-}
      UPSTOX_API_KEY: ${UPSTOX_API_KEY:-}
      UPSTOX_API_SECRET: ${UPSTOX_API_SECRET:-}
      UPSTOX_ACCESS_TOKEN: ${UPSTOX_ACCESS_TOKEN:-}
      ZERODHA_API_KEY: ${ZERODHA_API_KEY:-}
      ZERODHA_API_SECRET: ${ZERODHA_API_SECRET:-}
      ZERODHA_ACCESS_TOKEN: ${ZERODHA_ACCESS_TOKEN:-}
      SHOONYA_USER_ID: ${SHOONYA_USER_ID:-}
      SHOONYA_PASSWORD: ${SHOONYA_PASSWORD:-}
      SHOONYA_VENDOR_CODE: ${SHOONYA_VENDOR_CODE:-}
      SHOONYA_API_SECRET: ${SHOONYA_API_SECRET:-}
      LOG_LEVEL: ${LOG_LEVEL:-DEBUG}
    depends_on:
      redis:
        condition: service_healthy
      kafka:
        condition: service_healthy
    healthcheck:
      test: ["CMD-SHELL", "curl -f http://localhost:8001/health || exit 1"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 15s
    networks:
      chetak-net:
        ipv4_address: 172.28.2.1

  # ═══════════════════════════════════════════════════════════════════════════
  # TIER 3: APPLICATION (Pods 6-8)
  # ═══════════════════════════════════════════════════════════════════════════

  # --- Pod 6: Backend API + Strategy Orchestrator ---
  backend:
    build:
      context: ../../services/backend
      dockerfile: Dockerfile.dev
    container_name: chetak-backend
    restart: unless-stopped
    ports:
      - "8000:8000"
    environment:
      # Database
      DATABASE_URL: postgresql+asyncpg://${DB_USER:-postgres}:${DB_PASSWORD:-postgres}@timescaledb:5432/${DB_NAME:-trading_db}
      DATABASE_POOL_SIZE: 20
      DATABASE_MAX_OVERFLOW: 40
      # Redis (multi-DB)
      REDIS_HOST: redis
      REDIS_PORT: 6379
      REDIS_CELERY_DB: 0
      REDIS_MARKET_DATA_DB: 1
      REDIS_SESSION_DB: 2
      REDIS_CACHE_DB: 3
      # Kafka
      KAFKA_BOOTSTRAP_SERVERS: kafka:9092
      # Feed Processor gRPC endpoint (single pod, v2.0)
      FEED_PROCESSOR_HOST: feed-processor
      FEED_PROCESSOR_GRPC_PORT: 50051
      # Orchestrator settings
      ORCHESTRATOR_ENABLED: "true"
      ORCHESTRATOR_MAX_STRATEGIES: 20
      ORCHESTRATOR_RECONCILE_INTERVAL_S: 30
      # Auth
      SECRET_KEY: ${SECRET_KEY:-dev-secret-key-change-in-production}
      ALGORITHM: HS256
      ACCESS_TOKEN_EXPIRE_MINUTES: 30
      ADMIN_PIN: ${ADMIN_PIN:-1234}
      PIN_AUTH_ENABLED: "true"
      # General
      ENVIRONMENT: development
      LOG_LEVEL: ${LOG_LEVEL:-DEBUG}
      CORS_ORIGINS: "http://localhost:3000,http://localhost:5173,http://localhost:8000"
    volumes:
      - ../../services/backend/app:/app/app:ro   # Hot-reload mount (read-only)
    depends_on:
      timescaledb:
        condition: service_healthy
      redis:
        condition: service_healthy
      kafka:
        condition: service_healthy
    healthcheck:
      test: ["CMD-SHELL", "curl -f http://localhost:8000/health || exit 1"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 20s
    networks:
      chetak-net:
        ipv4_address: 172.28.3.1

  # --- Pod 7: Workers (Celery + Beat + Historical Writer) ---
  worker:
    build:
      context: ../../services/worker
      dockerfile: Dockerfile
    container_name: chetak-worker
    restart: unless-stopped
    environment:
      DATABASE_URL: postgresql+asyncpg://${DB_USER:-postgres}:${DB_PASSWORD:-postgres}@timescaledb:5432/${DB_NAME:-trading_db}
      REDIS_HOST: redis
      REDIS_PORT: 6379
      CELERY_BROKER_URL: redis://redis:6379/0
      CELERY_RESULT_BACKEND: redis://redis:6379/0
      CELERY_WORKER_CONCURRENCY: 4
      KAFKA_BOOTSTRAP_SERVERS: kafka:9092
      KAFKA_CONSUMER_GROUP: historical-writer
      KAFKA_TOPIC: market-data.ticks
      HISTORICAL_WRITER_ENABLED: "true"
      HISTORICAL_WRITER_BATCH_SIZE: 500
      HISTORICAL_WRITER_FLUSH_INTERVAL_S: 1
      LOG_LEVEL: ${LOG_LEVEL:-DEBUG}
    depends_on:
      timescaledb:
        condition: service_healthy
      redis:
        condition: service_healthy
      kafka:
        condition: service_healthy
      backend:
        condition: service_healthy
    healthcheck:
      test: ["CMD-SHELL", "celery -A src.celery_app inspect ping --timeout 5 || exit 1"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 30s
    networks:
      chetak-net:
        ipv4_address: 172.28.3.2

  # --- Pod 8: Frontend ---
  frontend:
    build:
      context: ../../services/frontend
      dockerfile: Dockerfile.dev
    container_name: chetak-frontend
    restart: unless-stopped
    ports:
      - "3000:5173"     # Vite dev server
    environment:
      VITE_API_URL: http://localhost:8000
      VITE_WS_URL: ws://localhost:8000/ws
    volumes:
      - ../../services/frontend/src:/app/src:ro  # Hot-reload mount
    depends_on:
      backend:
        condition: service_healthy
    networks:
      chetak-net:
        ipv4_address: 172.28.3.3

  # ═══════════════════════════════════════════════════════════════════════════
  # TIER 4: OBSERVABILITY (Pods 9-10)
  # ═══════════════════════════════════════════════════════════════════════════

  # --- Pod 9: Prometheus + AlertManager ---
  prometheus:
    image: prom/prometheus:v2.51.0
    container_name: chetak-prometheus
    restart: unless-stopped
    ports:
      - "9090:9090"
    volumes:
      - ../../monitoring/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml
      - ../../monitoring/prometheus/alerts:/etc/prometheus/alerts
      - prometheus-data:/prometheus
    command:
      - "--config.file=/etc/prometheus/prometheus.yml"
      - "--storage.tsdb.path=/prometheus"
      - "--storage.tsdb.retention.time=15d"
      - "--web.enable-lifecycle"
    healthcheck:
      test: ["CMD-SHELL", "wget -qO- http://localhost:9090/-/healthy || exit 1"]
      interval: 15s
      timeout: 5s
      retries: 3
    networks:
      chetak-net:
        ipv4_address: 172.28.4.1

  alertmanager:
    image: prom/alertmanager:v0.27.0
    container_name: chetak-alertmanager
    restart: unless-stopped
    ports:
      - "9094:9094"    # Note: 9093 reserved for Kafka KRaft controller
    volumes:
      - ../../monitoring/alertmanager/alertmanager.yml:/etc/alertmanager/alertmanager.yml
    networks:
      chetak-net:
        ipv4_address: 172.28.4.2

  # --- Pod 10: Grafana + Loki + Promtail ---
  grafana:
    image: grafana/grafana:10.4.0
    container_name: chetak-grafana
    restart: unless-stopped
    ports:
      - "3001:3000"
    environment:
      GF_SECURITY_ADMIN_USER: ${GRAFANA_USER:-admin}
      GF_SECURITY_ADMIN_PASSWORD: ${GRAFANA_PASSWORD:-admin}
      GF_USERS_ALLOW_SIGN_UP: "false"
    volumes:
      - grafana-data:/var/lib/grafana
      - ../../monitoring/grafana/provisioning:/etc/grafana/provisioning
      - ../../monitoring/grafana/dashboards:/var/lib/grafana/dashboards
    depends_on:
      - prometheus
      - loki
    networks:
      chetak-net:
        ipv4_address: 172.28.4.3

  loki:
    image: grafana/loki:2.9.0
    container_name: chetak-loki
    restart: unless-stopped
    ports:
      - "3100:3100"
    volumes:
      - ../../monitoring/loki/loki-config.yml:/etc/loki/local-config.yaml
      - loki-data:/loki
    command: -config.file=/etc/loki/local-config.yaml
    networks:
      chetak-net:
        ipv4_address: 172.28.4.4

  promtail:
    image: grafana/promtail:2.9.0
    container_name: chetak-promtail
    restart: unless-stopped
    volumes:
      - ../../monitoring/promtail/promtail-config.yml:/etc/promtail/config.yml
      - /var/run/docker.sock:/var/run/docker.sock:ro
    command: -config.file=/etc/promtail/config.yml
    depends_on:
      - loki
    networks:
      chetak-net:
        ipv4_address: 172.28.4.5
```

### 2.2 Production Docker Compose

File: `infrastructure/docker/docker-compose.prod.yml`

```yaml
# =============================================================================
# CHETAK TRADING PLATFORM -- PRODUCTION COMPOSE
# =============================================================================
# Usage: docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
# Overrides dev settings with production resource limits, no hot-reload, 
# production images, and stricter health checks.
# =============================================================================

services:

  timescaledb:
    deploy:
      resources:
        limits:
          cpus: "2.0"
          memory: 4G
        reservations:
          cpus: "1.0"
          memory: 2G
    environment:
      POSTGRES_PASSWORD: ${DB_PASSWORD}  # No default -- must be set

  redis:
    deploy:
      resources:
        limits:
          cpus: "1.0"
          memory: 1G
        reservations:
          cpus: "0.5"
          memory: 512M

  kafka:
    deploy:
      resources:
        limits:
          cpus: "2.0"
          memory: 4G
        reservations:
          cpus: "1.0"
          memory: 2G

  feed-processor:
    build:
      context: ../../services/feed-processor
      dockerfile: Dockerfile
    deploy:
      resources:
        limits:
          cpus: "3.0"
          memory: 3G
        reservations:
          cpus: "1.5"
          memory: 1.5G
      restart_policy:
        condition: on-failure
        delay: 5s
        max_attempts: 5
    volumes: []     # No hot-reload in production
    environment:
      LOG_LEVEL: INFO

  backend:
    build:
      context: ../../services/backend
      dockerfile: Dockerfile
    deploy:
      resources:
        limits:
          cpus: "2.0"
          memory: 2G
        reservations:
          cpus: "1.0"
          memory: 1G
    volumes: []     # No hot-reload in production
    environment:
      ENVIRONMENT: production
      DEBUG: "false"
      LOG_LEVEL: INFO

  worker:
    deploy:
      resources:
        limits:
          cpus: "2.0"
          memory: 2G
        reservations:
          cpus: "1.0"
          memory: 1G

  frontend:
    build:
      context: ../../services/frontend
      dockerfile: Dockerfile    # Production Nginx build
    ports:
      - "80:80"
      - "443:443"
    deploy:
      resources:
        limits:
          cpus: "0.5"
          memory: 512M
        reservations:
          cpus: "0.25"
          memory: 256M
    volumes: []

  prometheus:
    deploy:
      resources:
        limits:
          cpus: "1.0"
          memory: 2G
        reservations:
          cpus: "0.5"
          memory: 1G

  grafana:
    deploy:
      resources:
        limits:
          cpus: "1.0"
          memory: 2G
        reservations:
          cpus: "0.5"
          memory: 1G
```

### 2.3 Environment Variable Template

File: `infrastructure/docker/.env.example`

```bash
# =============================================================================
# CHETAK TRADING PLATFORM -- ENVIRONMENT VARIABLES
# =============================================================================
# Copy to .env and fill in values. NEVER commit .env to version control.
# =============================================================================

# ---- Database (Pod 1: TimescaleDB) ----
DB_USER=postgres
DB_PASSWORD=change-me-in-production
DB_NAME=trading_db

# ---- Auth & Security (Pod 6: Backend) ----
SECRET_KEY=generate-with-openssl-rand-hex-32
ADMIN_PIN=change-me
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

# ---- Feed Processor Shard Symbols ----
# Pod 4 (Shard A): Indices + F&O + Fyers-primary equities
SHARD_A_SYMBOLS=NSE:NIFTY50-INDEX,NSE:BANKNIFTY-INDEX,NSE:FINNIFTY-INDEX,NSE:MIDCPNIFTY-INDEX
# Pod 5 (Shard B): Large-cap + Mid-cap + Zerodha-primary
SHARD_B_SYMBOLS=NSE:RELIANCE-EQ,NSE:TCS-EQ,NSE:INFY-EQ,NSE:HDFCBANK-EQ,NSE:ICICIBANK-EQ

# ---- Broker Credentials ----
# Fyers (Pod 4 primary)
FYERS_CLIENT_ID=
FYERS_SECRET_KEY=
FYERS_ACCESS_TOKEN=
FYERS_REDIRECT_URI=

# Zerodha (Pod 5 primary)
ZERODHA_API_KEY=
ZERODHA_API_SECRET=
ZERODHA_ACCESS_TOKEN=

# Upstox (Pod 4 failover)
UPSTOX_API_KEY=
UPSTOX_API_SECRET=
UPSTOX_ACCESS_TOKEN=

# Shoonya (Pod 5 failover)
SHOONYA_USER_ID=
SHOONYA_PASSWORD=
SHOONYA_VENDOR_CODE=
SHOONYA_API_SECRET=

# ---- Monitoring (Pods 9-10) ----
GRAFANA_USER=admin
GRAFANA_PASSWORD=change-me

# ---- Logging ----
LOG_LEVEL=DEBUG   # DEBUG for dev, INFO for production
```

---

## 3. Kubernetes Manifests

### 3.1 Namespace and Resource Quotas

File: `infrastructure/kubernetes/namespace.yaml`

```yaml
# Namespace for the Chetak trading platform
apiVersion: v1
kind: Namespace
metadata:
  name: chetak-trading
  labels:
    app.kubernetes.io/part-of: chetak-trading
    environment: production
---
# Resource quota enforcing 10-pod budget
apiVersion: v1
kind: ResourceQuota
metadata:
  name: chetak-pod-quota
  namespace: chetak-trading
spec:
  hard:
    pods: "15"                  # 10 pods + buffer for rolling updates
    requests.cpu: "8"
    requests.memory: "22Gi"
    limits.cpu: "16"
    limits.memory: "24Gi"
    persistentvolumeclaims: "5"
---
# Default resource limits for any pod without explicit limits
apiVersion: v1
kind: LimitRange
metadata:
  name: chetak-default-limits
  namespace: chetak-trading
spec:
  limits:
    - default:
        cpu: "500m"
        memory: "512Mi"
      defaultRequest:
        cpu: "250m"
        memory: "256Mi"
      type: Container
```

### 3.2 Network Policies

File: `infrastructure/kubernetes/network-policies.yaml`

```yaml
# Tier 1: Infrastructure pods accept connections from application pods only
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: infrastructure-tier
  namespace: chetak-trading
spec:
  podSelector:
    matchLabels:
      tier: infrastructure
  policyTypes:
    - Ingress
  ingress:
    - from:
        - podSelector:
            matchLabels:
              tier: data-plane
        - podSelector:
            matchLabels:
              tier: application
        - podSelector:
            matchLabels:
              tier: observability
---
# Tier 2: Data-plane pods (Feed Processors) accept gRPC from application tier
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: data-plane-tier
  namespace: chetak-trading
spec:
  podSelector:
    matchLabels:
      tier: data-plane
  policyTypes:
    - Ingress
  ingress:
    - from:
        - podSelector:
            matchLabels:
              tier: application
      ports:
        - protocol: TCP
          port: 50051
        - protocol: TCP
          port: 8001
    - from:
        - podSelector:
            matchLabels:
              tier: observability
      ports:
        - protocol: TCP
          port: 8001
---
# Tier 3: Application pods accept external traffic on specific ports
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: application-tier
  namespace: chetak-trading
spec:
  podSelector:
    matchLabels:
      tier: application
  policyTypes:
    - Ingress
  ingress:
    - from: []    # Allow external traffic
      ports:
        - protocol: TCP
          port: 8000
        - protocol: TCP
          port: 80
```

### 3.3 Secrets Template

File: `infrastructure/kubernetes/secrets.yaml`

```yaml
# Broker credentials -- fill via kubectl or sealed-secrets
apiVersion: v1
kind: Secret
metadata:
  name: broker-credentials
  namespace: chetak-trading
type: Opaque
stringData:
  FYERS_CLIENT_ID: ""
  FYERS_SECRET_KEY: ""
  FYERS_ACCESS_TOKEN: ""
  ZERODHA_API_KEY: ""
  ZERODHA_API_SECRET: ""
  ZERODHA_ACCESS_TOKEN: ""
  UPSTOX_API_KEY: ""
  UPSTOX_API_SECRET: ""
  UPSTOX_ACCESS_TOKEN: ""
  SHOONYA_USER_ID: ""
  SHOONYA_PASSWORD: ""
  SHOONYA_VENDOR_CODE: ""
  SHOONYA_API_SECRET: ""
---
# Database and application secrets
apiVersion: v1
kind: Secret
metadata:
  name: app-secrets
  namespace: chetak-trading
type: Opaque
stringData:
  DB_PASSWORD: "change-me"
  SECRET_KEY: "change-me"
  ADMIN_PIN: "change-me"
  GRAFANA_PASSWORD: "change-me"
```

### 3.4 Pod 1: TimescaleDB StatefulSet

File: `infrastructure/kubernetes/pod-01-timescaledb/statefulset.yaml`

```yaml
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: timescaledb
  namespace: chetak-trading
  labels:
    app: timescaledb
    tier: infrastructure
    pod-id: "1"
spec:
  serviceName: timescaledb
  replicas: 1
  selector:
    matchLabels:
      app: timescaledb
  template:
    metadata:
      labels:
        app: timescaledb
        tier: infrastructure
        pod-id: "1"
    spec:
      containers:
        - name: timescaledb
          image: timescale/timescaledb:latest-pg14
          ports:
            - containerPort: 5432
              name: postgres
          env:
            - name: POSTGRES_USER
              value: "postgres"
            - name: POSTGRES_DB
              value: "trading_db"
            - name: POSTGRES_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: app-secrets
                  key: DB_PASSWORD
            - name: TIMESCALEDB_TELEMETRY
              value: "off"
          resources:
            requests:
              cpu: "1.0"
              memory: "2Gi"
            limits:
              cpu: "2.0"
              memory: "4Gi"
          volumeMounts:
            - name: data
              mountPath: /var/lib/postgresql/data
            - name: init-sql
              mountPath: /docker-entrypoint-initdb.d
            - name: config
              mountPath: /etc/postgresql/postgresql.conf
              subPath: postgresql.conf
          readinessProbe:
            exec:
              command: ["pg_isready", "-U", "postgres"]
            initialDelaySeconds: 10
            periodSeconds: 5
          livenessProbe:
            exec:
              command: ["pg_isready", "-U", "postgres"]
            initialDelaySeconds: 30
            periodSeconds: 10
          startupProbe:
            exec:
              command: ["pg_isready", "-U", "postgres"]
            failureThreshold: 30
            periodSeconds: 5
  volumeClaimTemplates:
    - metadata:
        name: data
      spec:
        accessModes: ["ReadWriteOnce"]
        resources:
          requests:
            storage: 50Gi
```

File: `infrastructure/kubernetes/pod-01-timescaledb/service.yaml`

```yaml
apiVersion: v1
kind: Service
metadata:
  name: timescaledb
  namespace: chetak-trading
spec:
  selector:
    app: timescaledb
  ports:
    - port: 5432
      targetPort: 5432
      name: postgres
  clusterIP: None    # Headless for StatefulSet
```

File: `infrastructure/kubernetes/pod-01-timescaledb/configmap.yaml`

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: timescaledb-config
  namespace: chetak-trading
data:
  postgresql.conf: |
    shared_buffers = 1GB
    effective_cache_size = 3GB
    work_mem = 64MB
    max_connections = 100
    wal_level = replica
    max_wal_size = 2GB
    checkpoint_completion_target = 0.9
    random_page_cost = 1.1
    effective_io_concurrency = 200
```

### 3.5 Pod 2: Redis Deployment

File: `infrastructure/kubernetes/pod-02-redis/deployment.yaml`

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: redis
  namespace: chetak-trading
  labels:
    app: redis
    tier: infrastructure
    pod-id: "2"
spec:
  replicas: 1
  selector:
    matchLabels:
      app: redis
  template:
    metadata:
      labels:
        app: redis
        tier: infrastructure
        pod-id: "2"
    spec:
      containers:
        - name: redis
          image: redis:7.2-alpine
          ports:
            - containerPort: 6379
              name: redis
          command: ["redis-server", "/etc/redis/redis.conf"]
          resources:
            requests:
              cpu: "0.5"
              memory: "512Mi"
            limits:
              cpu: "1.0"
              memory: "1Gi"
          volumeMounts:
            - name: config
              mountPath: /etc/redis
            - name: data
              mountPath: /data
          readinessProbe:
            exec:
              command: ["redis-cli", "ping"]
            initialDelaySeconds: 5
            periodSeconds: 5
          livenessProbe:
            exec:
              command: ["redis-cli", "ping"]
            initialDelaySeconds: 15
            periodSeconds: 10
      volumes:
        - name: config
          configMap:
            name: redis-config
```

File: `infrastructure/kubernetes/pod-02-redis/service.yaml`

```yaml
apiVersion: v1
kind: Service
metadata:
  name: redis
  namespace: chetak-trading
spec:
  selector:
    app: redis
  ports:
    - port: 6379
      targetPort: 6379
      name: redis
```

### 3.6 Pod 3: Kafka StatefulSet

File: `infrastructure/kubernetes/pod-03-kafka/statefulset.yaml`

```yaml
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: kafka
  namespace: chetak-trading
  labels:
    app: kafka
    tier: infrastructure
    pod-id: "3"
spec:
  serviceName: kafka
  replicas: 1
  selector:
    matchLabels:
      app: kafka
  template:
    metadata:
      labels:
        app: kafka
        tier: infrastructure
        pod-id: "3"
    spec:
      containers:
        - name: kafka
          image: apache/kafka:3.7.0
          ports:
            - containerPort: 9092
              name: broker
            - containerPort: 9093
              name: controller
          env:
            - name: KAFKA_NODE_ID
              value: "0"
            - name: KAFKA_PROCESS_ROLES
              value: "broker,controller"
            - name: KAFKA_LISTENERS
              value: "PLAINTEXT://0.0.0.0:9092,CONTROLLER://0.0.0.0:9093"
            - name: KAFKA_ADVERTISED_LISTENERS
              value: "PLAINTEXT://kafka:9092"
            - name: KAFKA_CONTROLLER_LISTENER_NAMES
              value: "CONTROLLER"
            - name: KAFKA_CONTROLLER_QUORUM_VOTERS
              value: "0@kafka:9093"
            - name: KAFKA_LISTENER_SECURITY_PROTOCOL_MAP
              value: "CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT"
            - name: KAFKA_NUM_PARTITIONS
              value: "6"
            - name: KAFKA_DEFAULT_REPLICATION_FACTOR
              value: "1"
            - name: KAFKA_LOG_RETENTION_HOURS
              value: "168"
            - name: KAFKA_COMPRESSION_TYPE
              value: "lz4"
            - name: CLUSTER_ID
              value: "chetak-kafka-cluster-001"
          resources:
            requests:
              cpu: "1.0"
              memory: "2Gi"
            limits:
              cpu: "2.0"
              memory: "4Gi"
          volumeMounts:
            - name: data
              mountPath: /var/lib/kafka/data
          readinessProbe:
            tcpSocket:
              port: 9092
            initialDelaySeconds: 30
            periodSeconds: 10
          livenessProbe:
            tcpSocket:
              port: 9092
            initialDelaySeconds: 60
            periodSeconds: 15
  volumeClaimTemplates:
    - metadata:
        name: data
      spec:
        accessModes: ["ReadWriteOnce"]
        resources:
          requests:
            storage: 20Gi
```

File: `infrastructure/kubernetes/pod-03-kafka/service.yaml`

```yaml
apiVersion: v1
kind: Service
metadata:
  name: kafka
  namespace: chetak-trading
spec:
  selector:
    app: kafka
  ports:
    - port: 9092
      targetPort: 9092
      name: broker
  clusterIP: None
```

### 3.7 Pod 4: Feed Processor

File: `infrastructure/kubernetes/pod-04-feed-processor/deployment.yaml`

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: feed-processor
  namespace: chetak-trading
  labels:
    app: feed-processor
    tier: data-plane
    pod-id: "4"
spec:
  replicas: 1
  selector:
    matchLabels:
      app: feed-processor
  template:
    metadata:
      labels:
        app: feed-processor
        tier: data-plane
        pod-id: "4"
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "8001"
        prometheus.io/path: "/metrics"
    spec:
      # Anti-affinity: don't co-locate with strategy-engine (latency isolation)
      affinity:
        podAntiAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            - labelSelector:
                matchExpressions:
                  - key: app
                    operator: In
                    values: ["feed-processor"]
              topologyKey: kubernetes.io/hostname
      containers:
        - name: feed-processor
          image: chetak/feed-processor:latest
          ports:
            - containerPort: 50051
              name: grpc
            - containerPort: 8001
              name: http
          env:
            - name: GRPC_PORT
              value: "50051"
            - name: HEALTH_PORT
              value: "8001"
            - name: REDIS_HOST
              value: "redis"
            - name: REDIS_PORT
              value: "6379"
            - name: REDIS_DB
              value: "1"
            - name: KAFKA_BOOTSTRAP_SERVERS
              value: "kafka:9092"
            - name: KAFKA_TOPIC
              value: "market-data.ticks"
            - name: KAFKA_COMPRESSION
              value: "lz4"
            - name: KAFKA_LINGER_MS
              value: "5"
            - name: REDIS_BINARY_PROTOCOL
              value: "true"
            - name: LOG_LEVEL
              value: "INFO"
          envFrom:
            - secretRef:
                name: broker-credentials
            - configMapRef:
                name: feed-processor-config
          resources:
            requests:
              cpu: "1.0"
              memory: "1Gi"
            limits:
              cpu: "2.0"
              memory: "2Gi"
          readinessProbe:
            httpGet:
              path: /ready
              port: 8001
            initialDelaySeconds: 5
            periodSeconds: 5
            failureThreshold: 3
          livenessProbe:
            httpGet:
              path: /health
              port: 8001
            initialDelaySeconds: 15
            periodSeconds: 10
            failureThreshold: 3
          startupProbe:
            httpGet:
              path: /health
              port: 8001
            failureThreshold: 30
            periodSeconds: 5
```

File: `infrastructure/kubernetes/pod-04-feed-processor/service.yaml`

```yaml
apiVersion: v1
kind: Service
metadata:
  name: feed-processor
  namespace: chetak-trading
spec:
  selector:
    app: feed-processor
  ports:
    - port: 50051
      targetPort: 50051
      name: grpc
    - port: 8001
      targetPort: 8001
      name: http
```

File: `infrastructure/kubernetes/pod-04-feed-processor/configmap.yaml`

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: feed-processor-config
  namespace: chetak-trading
data:
  # Single pod handles all 4 brokers and up to 5000 symbols (v2.0)
  SYMBOLS: "NSE:NIFTY50-INDEX,NSE:BANKNIFTY-INDEX,NSE:FINNIFTY-INDEX,NSE:MIDCPNIFTY-INDEX"
```

### 3.8 Pod 5: Backend + Orchestrator

File: `infrastructure/kubernetes/pod-06-backend/deployment.yaml`

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: backend
  namespace: chetak-trading
  labels:
    app: backend
    tier: application
    pod-id: "6"
spec:
  replicas: 1
  selector:
    matchLabels:
      app: backend
  template:
    metadata:
      labels:
        app: backend
        tier: application
        pod-id: "6"
      annotations:
        prometheus.io/scrape: "true"
        prometheus.io/port: "8000"
        prometheus.io/path: "/metrics"
    spec:
      containers:
        - name: backend
          image: chetak/backend:latest
          ports:
            - containerPort: 8000
              name: http
          env:
            - name: DATABASE_URL
              value: "postgresql+asyncpg://postgres:$(DB_PASSWORD)@timescaledb:5432/trading_db"
            - name: DB_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: app-secrets
                  key: DB_PASSWORD
            - name: DATABASE_POOL_SIZE
              value: "20"
            - name: REDIS_HOST
              value: "redis"
            - name: REDIS_PORT
              value: "6379"
            - name: KAFKA_BOOTSTRAP_SERVERS
              value: "kafka:9092"
            - name: FEED_PROCESSOR_HOST
              value: "feed-processor"
            - name: FEED_PROCESSOR_GRPC_PORT
              value: "50051"
            - name: ORCHESTRATOR_ENABLED
              value: "true"
            - name: ORCHESTRATOR_MAX_STRATEGIES
              value: "20"
            - name: SECRET_KEY
              valueFrom:
                secretKeyRef:
                  name: app-secrets
                  key: SECRET_KEY
            - name: ADMIN_PIN
              valueFrom:
                secretKeyRef:
                  name: app-secrets
                  key: ADMIN_PIN
            - name: ENVIRONMENT
              value: "production"
            - name: LOG_LEVEL
              value: "INFO"
          envFrom:
            - secretRef:
                name: broker-credentials
          resources:
            requests:
              cpu: "1.0"
              memory: "1Gi"
            limits:
              cpu: "2.0"
              memory: "2Gi"
          readinessProbe:
            httpGet:
              path: /health
              port: 8000
            initialDelaySeconds: 10
            periodSeconds: 5
          livenessProbe:
            httpGet:
              path: /health
              port: 8000
            initialDelaySeconds: 30
            periodSeconds: 10
          startupProbe:
            httpGet:
              path: /health
              port: 8000
            failureThreshold: 30
            periodSeconds: 5
```

File: `infrastructure/kubernetes/pod-06-backend/service.yaml`

```yaml
apiVersion: v1
kind: Service
metadata:
  name: backend
  namespace: chetak-trading
spec:
  selector:
    app: backend
  ports:
    - port: 8000
      targetPort: 8000
      name: http
```

### 3.9 Pod 7: Workers

File: `infrastructure/kubernetes/pod-07-workers/deployment.yaml`

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: worker
  namespace: chetak-trading
  labels:
    app: worker
    tier: application
    pod-id: "7"
spec:
  replicas: 1
  selector:
    matchLabels:
      app: worker
  template:
    metadata:
      labels:
        app: worker
        tier: application
        pod-id: "7"
    spec:
      containers:
        - name: celery-worker
          image: chetak/worker:latest
          command: ["celery", "-A", "src.celery_app", "worker", "-l", "info", "-c", "4"]
          env:
            - name: DATABASE_URL
              value: "postgresql+asyncpg://postgres:$(DB_PASSWORD)@timescaledb:5432/trading_db"
            - name: DB_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: app-secrets
                  key: DB_PASSWORD
            - name: CELERY_BROKER_URL
              value: "redis://redis:6379/0"
            - name: CELERY_RESULT_BACKEND
              value: "redis://redis:6379/0"
            - name: KAFKA_BOOTSTRAP_SERVERS
              value: "kafka:9092"
            - name: HISTORICAL_WRITER_ENABLED
              value: "true"
          resources:
            requests:
              cpu: "1.0"
              memory: "1Gi"
            limits:
              cpu: "2.0"
              memory: "2Gi"
        - name: celery-beat
          image: chetak/worker:latest
          command: ["celery", "-A", "src.celery_app", "beat", "-l", "info"]
          env:
            - name: CELERY_BROKER_URL
              value: "redis://redis:6379/0"
          resources:
            requests:
              cpu: "100m"
              memory: "128Mi"
            limits:
              cpu: "250m"
              memory: "256Mi"
        - name: historical-writer
          image: chetak/worker:latest
          command: ["python", "-m", "src.historical_writer"]
          env:
            - name: DATABASE_URL
              value: "postgresql+asyncpg://postgres:$(DB_PASSWORD)@timescaledb:5432/trading_db"
            - name: DB_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: app-secrets
                  key: DB_PASSWORD
            - name: KAFKA_BOOTSTRAP_SERVERS
              value: "kafka:9092"
            - name: KAFKA_CONSUMER_GROUP
              value: "historical-writer"
            - name: KAFKA_TOPIC
              value: "market-data.ticks"
          resources:
            requests:
              cpu: "250m"
              memory: "256Mi"
            limits:
              cpu: "500m"
              memory: "512Mi"
```

### 3.10 Pod 8: Frontend

File: `infrastructure/kubernetes/pod-08-frontend/deployment.yaml`

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: frontend
  namespace: chetak-trading
  labels:
    app: frontend
    tier: application
    pod-id: "8"
spec:
  replicas: 1
  selector:
    matchLabels:
      app: frontend
  template:
    metadata:
      labels:
        app: frontend
        tier: application
        pod-id: "8"
    spec:
      containers:
        - name: frontend
          image: chetak/frontend:latest
          ports:
            - containerPort: 80
              name: http
          resources:
            requests:
              cpu: "0.25"
              memory: "256Mi"
            limits:
              cpu: "0.5"
              memory: "512Mi"
          readinessProbe:
            httpGet:
              path: /
              port: 80
            initialDelaySeconds: 5
            periodSeconds: 5
          livenessProbe:
            httpGet:
              path: /
              port: 80
            initialDelaySeconds: 10
            periodSeconds: 10
```

File: `infrastructure/kubernetes/pod-08-frontend/service.yaml`

```yaml
apiVersion: v1
kind: Service
metadata:
  name: frontend
  namespace: chetak-trading
spec:
  type: LoadBalancer
  selector:
    app: frontend
  ports:
    - port: 80
      targetPort: 80
      name: http
```

### 3.11 Pod 9: Metrics (Prometheus + AlertManager)

File: `infrastructure/kubernetes/pod-09-metrics/deployment.yaml`

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: prometheus
  namespace: chetak-trading
  labels:
    app: prometheus
    tier: observability
    pod-id: "9"
spec:
  replicas: 1
  selector:
    matchLabels:
      app: prometheus
  template:
    metadata:
      labels:
        app: prometheus
        tier: observability
        pod-id: "9"
    spec:
      containers:
        - name: prometheus
          image: prom/prometheus:v2.51.0
          ports:
            - containerPort: 9090
              name: http
          args:
            - "--config.file=/etc/prometheus/prometheus.yml"
            - "--storage.tsdb.path=/prometheus"
            - "--storage.tsdb.retention.time=15d"
            - "--web.enable-lifecycle"
          resources:
            requests:
              cpu: "0.25"
              memory: "512Mi"
            limits:
              cpu: "1.0"
              memory: "2Gi"
          volumeMounts:
            - name: config
              mountPath: /etc/prometheus
            - name: data
              mountPath: /prometheus
        - name: alertmanager
          image: prom/alertmanager:v0.27.0
          ports:
            - containerPort: 9094
              name: alertmanager
          resources:
            requests:
              cpu: "100m"
              memory: "128Mi"
            limits:
              cpu: "250m"
              memory: "256Mi"
          volumeMounts:
            - name: alertmanager-config
              mountPath: /etc/alertmanager
      volumes:
        - name: config
          configMap:
            name: prometheus-config
        - name: alertmanager-config
          configMap:
            name: alertmanager-config
        - name: data
          emptyDir: {}
```

### 3.12 Pod 10: Dashboards (Grafana + Loki + Promtail)

File: `infrastructure/kubernetes/pod-10-dashboards/deployment.yaml`

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: dashboards
  namespace: chetak-trading
  labels:
    app: dashboards
    tier: observability
    pod-id: "10"
spec:
  replicas: 1
  selector:
    matchLabels:
      app: dashboards
  template:
    metadata:
      labels:
        app: dashboards
        tier: observability
        pod-id: "10"
    spec:
      containers:
        - name: grafana
          image: grafana/grafana:10.4.0
          ports:
            - containerPort: 3000
              name: http
          env:
            - name: GF_SECURITY_ADMIN_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: app-secrets
                  key: GRAFANA_PASSWORD
            - name: GF_USERS_ALLOW_SIGN_UP
              value: "false"
          resources:
            requests:
              cpu: "0.25"
              memory: "512Mi"
            limits:
              cpu: "0.5"
              memory: "1Gi"
          volumeMounts:
            - name: grafana-data
              mountPath: /var/lib/grafana
            - name: grafana-provisioning
              mountPath: /etc/grafana/provisioning
        - name: loki
          image: grafana/loki:2.9.0
          ports:
            - containerPort: 3100
              name: loki
          args: ["-config.file=/etc/loki/local-config.yaml"]
          resources:
            requests:
              cpu: "0.25"
              memory: "256Mi"
            limits:
              cpu: "0.5"
              memory: "512Mi"
          volumeMounts:
            - name: loki-config
              mountPath: /etc/loki
            - name: loki-data
              mountPath: /loki
        - name: promtail
          image: grafana/promtail:2.9.0
          args: ["-config.file=/etc/promtail/config.yml"]
          resources:
            requests:
              cpu: "50m"
              memory: "64Mi"
            limits:
              cpu: "100m"
              memory: "128Mi"
          volumeMounts:
            - name: promtail-config
              mountPath: /etc/promtail
      volumes:
        - name: grafana-data
          emptyDir: {}
        - name: grafana-provisioning
          configMap:
            name: grafana-provisioning
        - name: loki-config
          configMap:
            name: loki-config
        - name: loki-data
          emptyDir: {}
        - name: promtail-config
          configMap:
            name: promtail-config
```

---

## 4. Protobuf Definitions

### 4.1 Market Data Tick Service

File: `proto/marketdata/v1/tick_service.proto`

```protobuf
// Market Data Feed gRPC Service Definition
// Used by: Feed Processor (server, Pod 4), Strategy Engine (client, Pod 6)
// Source: proto/marketdata/v1/tick_service.proto (AUTHORITATIVE)

syntax = "proto3";

package marketdata.v1;

option python_generic_services = true;

import "google/protobuf/timestamp.proto";
import "google/protobuf/empty.proto";

// Real-time tick data from market feeds
// NOTE: OHLC fields are NOT on the wire. They are derived in-engine by CandleBuilder (Pod 6).
message Tick {
  fixed64 symbol_hash = 1;                      // xxhash of symbol for fast lookup
  string symbol = 2;                            // e.g. "NSE:RELIANCE-EQ"
  double ltp = 3;                               // last traded price
  double bid = 4;                               // best bid
  double ask = 5;                               // best ask
  int64 volume = 6;                             // traded volume
  google.protobuf.Timestamp exchange_ts = 7;    // exchange timestamp
  uint64 sequence = 8;                          // monotonic sequence for gap detection
}

message SubscribeRequest {
  repeated string symbols = 1;
  string session_id = 2;
}

message SubscribeResponse {
  bool success = 1;
  string message = 2;
}

message StreamTicksRequest {
  repeated string symbols = 1;
}

message HealthResponse {
  string status = 1;
  int32 active_symbols = 2;
  int64 ticks_per_second = 3;
}

// Market data feed service (single Feed Processor, Pod 4)
service TickService {
  rpc StreamTicks(StreamTicksRequest) returns (stream Tick);
  rpc Subscribe(SubscribeRequest) returns (SubscribeResponse);
  rpc GetHealth(google.protobuf.Empty) returns (HealthResponse);
}

// NOTE: SubscribeRequest, SubscribeResponse, StreamTicksRequest, HealthResponse
// are defined above inside the service block. No additional messages needed.
// The old MarketDepthLevel, SubscriptionStatus, TickSubscription, PingResponse
// messages have been removed in favour of the minimal proto (see tick_service.proto).
```

### 4.2 Orchestrator Service

File: `proto/orchestrator/v1/orchestrator_service.proto`

```protobuf
// Strategy Orchestrator gRPC Service Definition
// Used by: Backend API (both server and internal calls)
// Source: STRATEGY_ORCHESTRATOR_ARCHITECTURE.md Section 13.6

syntax = "proto3";

package orchestrator.v1;

import "google/protobuf/timestamp.proto";
import "google/protobuf/empty.proto";

option go_package = "github.com/chetak-trading/proto/orchestrator/v1";

// OrchestratorService manages strategy lifecycle, subscriptions, and broker optimization.
// Co-located with Backend API in Pod 6 (accessed as in-process module, not network gRPC).
// Proto defined for future extraction to separate pod (Stage 2: 12 pods).
service OrchestratorService {

  // ---- Strategy Management ----

  rpc DeployStrategy(StrategyDeployment) returns (StrategyStatus);
  rpc GetStrategyStatus(StrategyRequest) returns (StrategyStatus);
  rpc UndeployStrategy(StrategyRequest) returns (StrategyStatus);
  rpc PauseStrategy(StrategyRequest) returns (StrategyStatus);
  rpc ResumeStrategy(StrategyRequest) returns (StrategyStatus);
  rpc ListStrategies(google.protobuf.Empty) returns (StrategyList);
  rpc Heartbeat(StrategyRequest) returns (google.protobuf.Empty);

  // ---- Subscription Management ----

  rpc GetSubscriptionStatus(google.protobuf.Empty) returns (SubscriptionOverview);
  rpc OptimizeSubscriptions(OptimizationRequest) returns (OptimizationResponse);

  // ---- Broker Management ----

  rpc GetBrokerMetrics(google.protobuf.Empty) returns (BrokerMetricsList);
  rpc UpdateBrokerPreferences(BrokerPreferences) returns (google.protobuf.Empty);

  // ---- Analytics ----

  rpc GetCostAnalytics(CostAnalyticsRequest) returns (CostAnalyticsResponse);
}

// Strategy deployment request
message StrategyDeployment {
  string strategy_id = 1;
  string strategy_type = 2;          // momentum, pairs, arbitrage, mean_reversion
  repeated string symbols = 3;
  map<string, string> parameters = 4;
  StrategyConstraints constraints = 5;
}

// Constraints for strategy deployment
message StrategyConstraints {
  double max_cost_per_month = 1;
  LatencyPriority latency_priority = 2;
  repeated string allowed_brokers = 3;
  int32 max_symbols = 4;
}

// Latency priority levels
enum LatencyPriority {
  CRITICAL = 0;    // gRPC direct, lowest latency
  HIGH = 1;        // gRPC with small buffer
  NORMAL = 2;      // Standard path
  LOW = 3;         // Can tolerate delays
}

// Strategy identifier request
message StrategyRequest {
  string strategy_id = 1;
}

// Strategy lifecycle states
enum StrategyState {
  PENDING = 0;
  DEPLOYING = 1;
  ACTIVE = 2;
  PAUSED = 3;
  STOPPING = 4;
  STOPPED = 5;
  ERROR = 6;
}

// Strategy status response
message StrategyStatus {
  string strategy_id = 1;
  string session_id = 2;
  StrategyState state = 3;
  string strategy_type = 4;
  repeated string active_symbols = 5;
  map<string, string> broker_mapping = 6;
  google.protobuf.Timestamp deployed_at = 7;
  google.protobuf.Timestamp last_heartbeat = 8;
  PerformanceMetrics performance = 9;
  string error_message = 10;
}

// Strategy performance metrics
message PerformanceMetrics {
  double pnl = 1;
  int32 trades_executed = 2;
  double win_rate = 3;
  double sharpe_ratio = 4;
  double max_drawdown = 5;
  google.protobuf.Timestamp last_updated = 6;
}

// List of strategies
message StrategyList {
  repeated StrategyStatus strategies = 1;
  int32 total_count = 2;
  int32 active_count = 3;
}

// Subscription overview across all strategies
message SubscriptionOverview {
  int32 total_subscribed_symbols = 1;
  int32 active_strategies = 2;
  map<string, int32> symbols_per_broker = 3;
  map<string, int32> strategies_per_broker = 4;
  repeated SessionSubscription sessions = 5;
}

// Subscription details per session
message SessionSubscription {
  string session_id = 1;
  string strategy_id = 2;
  repeated string symbols = 3;
  string broker = 4;
  string priority = 5;
}

// Optimization request
message OptimizationRequest {
  bool optimize_cost = 1;
  bool optimize_latency = 2;
  double max_cost_increase_percent = 3;
}

// Optimization response
message OptimizationResponse {
  bool optimization_applied = 1;
  string message = 2;
  repeated OptimizationChange changes = 3;
}

// Single optimization change
message OptimizationChange {
  string symbol = 1;
  string old_broker = 2;
  string new_broker = 3;
  string reason = 4;
  double estimated_savings = 5;
}

// Broker metrics
message BrokerMetricsList {
  repeated BrokerMetrics brokers = 1;
}

message BrokerMetrics {
  string broker_id = 1;
  double latency_p50_ms = 2;
  double latency_p95_ms = 3;
  double latency_p99_ms = 4;
  double cost_per_symbol_per_month = 5;
  double reliability_score = 6;       // 0.0 to 1.0
  int32 active_symbols = 7;
  int32 active_sessions = 8;
  bool is_connected = 9;
  google.protobuf.Timestamp last_updated = 10;
}

// Broker preference update
message BrokerPreferences {
  string broker_id = 1;
  bool enabled = 2;
  double cost_weight = 3;
  double latency_weight = 4;
  double reliability_weight = 5;
}

// Cost analytics request
message CostAnalyticsRequest {
  google.protobuf.Timestamp start_time = 1;
  google.protobuf.Timestamp end_time = 2;
  string group_by = 3;   // "strategy", "broker", "symbol"
}

// Cost analytics response
message CostAnalyticsResponse {
  double total_cost = 1;
  repeated CostBreakdown breakdown = 2;
}

message CostBreakdown {
  string key = 1;
  double cost = 2;
  int32 api_calls = 3;
  int32 symbols = 4;
}
```

### 4.3 Buf Configuration

File: `proto/buf.yaml`

```yaml
version: v1
name: buf.build/chetak-trading/proto
breaking:
  use:
    - FILE
lint:
  use:
    - DEFAULT
```

File: `proto/buf.gen.yaml`

```yaml
version: v1
plugins:
  - plugin: buf.build/protocolbuffers/python
    out: ../services/feed-processor/src/generated
  - plugin: buf.build/grpc/python
    out: ../services/feed-processor/src/generated
  - plugin: buf.build/protocolbuffers/python
    out: ../services/backend/app/generated
  - plugin: buf.build/grpc/python
    out: ../services/backend/app/generated
```

---

## 5. Service-by-Service Implementation Guide

### 5.1 Feed Processor Service (Pods 4 and 5)

**Pod mapping**: Same Docker image, different environment variables per shard.

#### 5.1.1 Dockerfile

File: `services/feed-processor/Dockerfile`

```dockerfile
# syntax=docker/dockerfile:1.4
# =============================================================================
# Feed Processor -- Multi-stage Production Build
# =============================================================================

# Stage 1: Dependencies
FROM python:3.11-slim AS deps
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --no-cache-dir -r requirements.txt

# Stage 2: Production runtime
FROM python:3.11-slim AS runtime
WORKDIR /app

RUN useradd -r -s /bin/false appuser
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl && rm -rf /var/lib/apt/lists/*

COPY --from=deps /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=deps /usr/local/bin /usr/local/bin
COPY src/ ./src/

USER appuser
EXPOSE 50051 8001

HEALTHCHECK --interval=10s --timeout=5s --retries=3 \
    CMD curl -f http://localhost:8001/health || exit 1

CMD ["python", "-m", "src.main"]
```

File: `services/feed-processor/Dockerfile.dev`

```dockerfile
FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src/ ./src/
EXPOSE 50051 8001
CMD ["python", "-m", "src.main"]
```

#### 5.1.2 Dependencies

File: `services/feed-processor/requirements.txt`

```txt
# Core async
aiohttp>=3.9.0
asyncio-mqtt>=0.16.0

# Data parsing
orjson>=3.9.0
pydantic>=2.5.0
pydantic-settings>=2.6.0

# gRPC
grpcio>=1.60.0
grpcio-tools>=1.60.0
grpcio-health-checking>=1.60.0
protobuf>=4.25.0

# Redis (binary protocol)
redis[hiredis]>=5.0.0

# Kafka
aiokafka>=0.10.0

# Symbol hashing (P0 critical fix)
xxhash>=3.4.0

# Monitoring
prometheus_client>=0.19.0

# Utilities
structlog>=24.1.0
uvloop>=0.19.0     # High-performance event loop (Linux only)
```

#### 5.1.3 Configuration Model

File: `services/feed-processor/src/config.py`

```python
"""
Feed Processor configuration via environment variables.
Maps to: SYSTEM_ARCHITECTURE.md Pod 4/5 spec.
"""
from pydantic_settings import BaseSettings
from typing import List


class FeedProcessorConfig(BaseSettings):
    """All configuration for a Feed Processor instance."""

    # Symbol list (single pod handles all brokers, v2.0)
    symbols: str = ""  # Comma-separated: "NSE:NIFTY50-INDEX,NSE:BANKNIFTY-INDEX"

    # gRPC server
    grpc_port: int = 50051
    grpc_max_workers: int = 4

    # Health/Metrics HTTP server
    health_port: int = 8001

    # Redis (Fast Path)
    redis_host: str = "redis"
    redis_port: int = 6379
    redis_db: int = 1
    redis_binary_protocol: bool = True
    redis_max_stream_len: int = 1000
    redis_pipeline_batch: int = 50
    redis_queue_max_size: int = 10000

    # Kafka (Slow Path)
    kafka_bootstrap_servers: str = "kafka:9092"
    kafka_topic: str = "market-data.ticks"
    kafka_dlq_topic: str = "market-data.dlq"
    kafka_compression: str = "lz4"
    kafka_linger_ms: int = 5
    kafka_batch_size: int = 65536
    kafka_queue_max_size: int = 50000

    # Broker configuration
    primary_broker: str = "fyers"
    failover_broker: str = "upstox"

    # Broker credentials (populated from env/secrets)
    fyers_client_id: str = ""
    fyers_secret_key: str = ""
    fyers_access_token: str = ""
    zerodha_api_key: str = ""
    zerodha_api_secret: str = ""
    zerodha_access_token: str = ""
    upstox_api_key: str = ""
    upstox_api_secret: str = ""
    upstox_access_token: str = ""
    shoonya_user_id: str = ""
    shoonya_password: str = ""
    shoonya_vendor_code: str = ""
    shoonya_api_secret: str = ""

    # Shutdown timeouts (per-component, from MDF v1.6 P0-2)
    shutdown_websocket_timeout_s: float = 5.0
    shutdown_grpc_timeout_s: float = 10.0
    shutdown_redis_timeout_s: float = 15.0
    shutdown_kafka_timeout_s: float = 60.0

    # Logging
    log_level: str = "INFO"

    @property
    def symbols_list(self) -> List[str]:
        """Parse comma-separated symbols into list."""
        return [s.strip() for s in self.shard_symbols.split(",") if s.strip()]

    class Config:
        env_prefix = ""
        case_sensitive = False
```

#### 5.1.4 Key Implementation Signatures

File: `services/feed-processor/src/main.py` -- Entry point

```python
"""
Feed Processor entry point.
Starts gRPC server, WebSocket receivers, Redis writer, and Kafka producer.

Startup sequence:
1. Load config
2. Register symbols with BinaryTickCodec (xxhash)
3. Start gRPC TickService server
4. Start Redis binary writer loop
5. Start Kafka batched producer
6. Connect broker WebSockets (primary + failover)
7. Begin tick processing

Shutdown sequence (per-component timeouts from MDF v1.6 P0-2):
1. Disconnect WebSockets (5s timeout)
2. Stop gRPC server (10s timeout)
3. Flush Redis pipeline (15s timeout)
4. Flush Kafka producer (60s timeout)
"""
import asyncio
import signal
from src.config import FeedProcessorConfig
from src.binary_codec import BinaryTickCodec
from src.grpc_server import start_grpc_server
from src.websocket_receiver import WebSocketReceiver
from src.tiered_dispatcher import TieredDispatcher
from src.redis_writer import RedisWriter
from src.kafka_producer import BatchedKafkaProducer
from src.health import start_health_server
from src.shutdown import GracefulShutdown


async def main():
    config = FeedProcessorConfig()

    # Register symbols with stable hashing
    for symbol in config.symbols_list:
        BinaryTickCodec.register_symbol(symbol)

    # Initialize components
    redis_writer = RedisWriter(config)
    kafka_producer = BatchedKafkaProducer(config)
    dispatcher = TieredDispatcher(config, redis_writer, kafka_producer)
    grpc_server = await start_grpc_server(config, dispatcher)
    ws_receiver = WebSocketReceiver(config, dispatcher)
    health_server = await start_health_server(config)

    # Graceful shutdown handler
    shutdown = GracefulShutdown(config, ws_receiver, grpc_server, redis_writer, kafka_producer)
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, lambda: asyncio.ensure_future(shutdown.execute()))

    # Start processing
    await asyncio.gather(
        ws_receiver.connect_and_stream(),
        redis_writer.writer_loop(),
        kafka_producer.producer_loop(),
    )


if __name__ == "__main__":
    asyncio.run(main())
```

File: `services/feed-processor/src/binary_codec.py` -- BinaryTickCodec

```python
"""
Binary tick encoding for Redis Streams.
40-byte struct, 3.5x smaller than JSON.

Source: MARKET_DATA_FEED_ARCHITECTURE.md Section 13.3 (P0 fix applied)

CRITICAL: Uses xxhash for stable, collision-resistant symbol hashing.
Python's hash() is NOT safe -- it varies between processes.
"""
import struct
import logging
from typing import Dict, NamedTuple

import xxhash

logger = logging.getLogger(__name__)

class TickData(NamedTuple):
    timestamp: int
    price: float
    volume: float
    sequence: int
    symbol_hash: int


class BinaryTickCodec:
    FORMAT = struct.Struct('<Q d d Q Q')   # 40 bytes, little-endian

    _symbol_to_id: Dict[str, int] = {}
    _id_to_symbol: Dict[int, str] = {}

    @classmethod
    def register_symbol(cls, symbol: str, symbol_id: int = None) -> None:
        if symbol_id is None:
            symbol_id = xxhash.xxh64(symbol.encode()).intdigest()
        if symbol_id in cls._id_to_symbol and cls._id_to_symbol[symbol_id] != symbol:
            raise ValueError(
                f"Symbol ID collision: '{symbol}' and '{cls._id_to_symbol[symbol_id]}' "
                f"both map to {symbol_id}"
            )
        cls._symbol_to_id[symbol] = symbol_id
        cls._id_to_symbol[symbol_id] = symbol

    @classmethod
    def encode(cls, symbol: str, timestamp: int, price: float,
               volume: float, sequence: int) -> bytes:
        symbol_id = cls._symbol_to_id.get(symbol)
        if symbol_id is None:
            raise ValueError(f"Symbol '{symbol}' not registered")
        return cls.FORMAT.pack(timestamp, price, volume, sequence, symbol_id)

    @classmethod
    def decode(cls, data: bytes) -> TickData:
        if len(data) != 40:
            raise ValueError(f"Expected 40 bytes, got {len(data)}")
        return TickData(*cls.FORMAT.unpack(data))

    @classmethod
    def decode_with_symbol(cls, data: bytes) -> tuple:
        tick = cls.decode(data)
        symbol = cls._id_to_symbol.get(tick.symbol_hash)
        if symbol is None:
            raise ValueError(f"Unknown symbol ID: {tick.symbol_hash}")
        return tick, symbol
```

File: `services/feed-processor/src/tiered_dispatcher.py` -- Core dispatch logic

```python
"""
Tiered tick dispatcher: gRPC (critical) -> Redis (fast) -> Kafka (slow).

Source: MARKET_DATA_FEED_ARCHITECTURE.md Section 3.1 + Section 13.5

Dispatch order:
  1. CRITICAL PATH: gRPC broadcast to Strategy Engine (~100-200us)
  2. FAST PATH: Redis XADD binary (~300-500us)
  3. SLOW PATH: Kafka queue (async, ~5ms batched)
"""
import asyncio
import orjson
import logging
from src.config import FeedProcessorConfig
from src.sequence_validator import SequenceValidator
from src.metrics import (
    TICKS_RECEIVED, TICKS_PROCESSED, TICK_PROCESSING_SECONDS,
    BACKPRESSURE_EVENTS, DLQ_MESSAGES
)

logger = logging.getLogger(__name__)


class TieredDispatcher:
    def __init__(self, config: FeedProcessorConfig,
                 redis_writer, kafka_producer):
        self.config = config
        self.redis_writer = redis_writer
        self.kafka_producer = kafka_producer
        self.grpc_servicer = None          # Set after gRPC server starts
        self.sequence_validator = SequenceValidator()

    def set_grpc_servicer(self, servicer) -> None:
        self.grpc_servicer = servicer

    async def on_tick(self, raw_msg: bytes) -> None:
        """
        Process a single tick through all three paths.
        Total internal latency target: < 1ms
        """
        TICKS_RECEIVED.inc()
        with TICK_PROCESSING_SECONDS.time():
            try:
                # 1. Parse with orjson
                data = orjson.loads(raw_msg)
                symbol = data['symbol']

                # 2. Sequence validation (P0 fix)
                is_valid = self.sequence_validator.validate(
                    symbol, data.get('seq_no', 0)
                )
                if not is_valid:
                    return

                # 3. CRITICAL PATH: gRPC broadcast
                if self.grpc_servicer:
                    await self.grpc_servicer.broadcast_tick(data)

                # 4. FAST PATH: Redis binary XADD
                await self.redis_writer.enqueue(data)

                # 5. SLOW PATH: Kafka queue (non-blocking)
                try:
                    self.kafka_producer.enqueue_nowait(data)
                except asyncio.QueueFull:
                    BACKPRESSURE_EVENTS.labels(path="kafka").inc()

                TICKS_PROCESSED.inc()

            except Exception as e:
                logger.error(f"Tick processing error: {e}")
                DLQ_MESSAGES.inc()
                await self._send_to_dlq(raw_msg, e)

    async def _send_to_dlq(self, raw_msg: bytes, error: Exception) -> None:
        """Send failed tick to Dead Letter Queue via Kafka."""
        try:
            self.kafka_producer.enqueue_dlq(raw_msg, str(error))
        except Exception:
            logger.exception("Failed to send to DLQ")
```

File: `services/feed-processor/src/metrics.py` -- Prometheus metrics

```python
"""
All Feed Processor Prometheus metrics.
Source: SYSTEM_ARCHITECTURE.md Section 10 + MARKET_DATA_FEED_ARCHITECTURE.md Section 8.
"""
from prometheus_client import Counter, Gauge, Histogram

# Tick processing
TICKS_RECEIVED = Counter(
    'feed_ticks_received_total', 'Total ticks received', ['broker', 'symbol'])
TICKS_PROCESSED = Counter(
    'feed_ticks_processed_total', 'Total ticks processed', ['broker'])
TICK_PROCESSING_SECONDS = Histogram(
    'feed_tick_processing_seconds', 'Tick processing latency',
    buckets=[0.0001, 0.0002, 0.0005, 0.001, 0.005, 0.01, 0.05])

# gRPC path
GRPC_BROADCAST_SECONDS = Histogram(
    'feed_grpc_broadcast_seconds', 'gRPC broadcast latency',
    buckets=[0.00005, 0.0001, 0.0002, 0.0005, 0.001])
GRPC_SUBSCRIBERS = Gauge(
    'feed_grpc_subscribers', 'Active gRPC tick consumers')
GRPC_BACKPRESSURE = Counter(
    'feed_grpc_backpressure_total', 'gRPC consumer backpressure events', ['symbol'])

# Redis path
REDIS_WRITE_SECONDS = Histogram(
    'feed_redis_write_seconds', 'Redis XADD latency',
    buckets=[0.0001, 0.0003, 0.0005, 0.001, 0.005])
REDIS_QUEUE_SIZE = Gauge('feed_redis_queue_size', 'Redis write queue size')

# Kafka path
KAFKA_QUEUE_SIZE = Gauge('feed_kafka_queue_size', 'Kafka produce queue size')
KAFKA_MESSAGES_SENT = Counter(
    'feed_kafka_messages_sent_total', 'Kafka messages sent', ['partition'])

# Sequence validation (P0 fixes)
GAPS_DETECTED = Counter(
    'feed_gaps_detected_total', 'Sequence gaps detected', ['symbol'])
OUT_OF_ORDER_TICKS = Counter(
    'feed_out_of_order_ticks_total', 'Out of order ticks', ['symbol'])
DUPLICATE_TICKS = Counter(
    'feed_duplicate_ticks_total', 'Duplicate ticks detected', ['symbol'])
LARGE_GAPS = Counter(
    'feed_large_gaps_total', 'Large sequence gaps (>10 ticks)')

# Backpressure and errors
BACKPRESSURE_EVENTS = Counter(
    'feed_backpressure_total', 'Backpressure events', ['path'])
DLQ_MESSAGES = Counter('feed_dlq_messages_total', 'Messages sent to DLQ')
UNKNOWN_SYMBOL_ERRORS = Counter(
    'feed_unknown_symbol_errors_total', 'Unknown symbol errors')

# WebSocket connectivity
WEBSOCKET_CONNECTED = Gauge(
    'feed_websocket_connected', 'WebSocket connection status', ['broker'])
RECONNECT_ATTEMPTS = Counter(
    'feed_reconnect_attempts_total', 'WebSocket reconnect attempts', ['broker'])

# Shutdown safety (P0 fix)
SHUTDOWN_ERRORS = Counter(
    'feed_shutdown_errors_total', 'Shutdown errors', ['component'])
SHUTDOWN_DATA_LOSS = Counter(
    'feed_shutdown_data_loss_total', 'Data loss during shutdown', ['component'])
```

### 5.2 Backend + Orchestrator Service (Pod 6)

#### 5.2.1 Dockerfile

File: `services/backend/Dockerfile`

```dockerfile
# syntax=docker/dockerfile:1.4
# =============================================================================
# Backend API + Strategy Orchestrator -- Multi-stage Production Build
# =============================================================================
# Layer 1 (base):     Core framework (FastAPI, asyncpg, Redis, Pydantic)
# Layer 2 (brokers):  Broker SDKs (Fyers, Zerodha, Upstox, Shoonya)
# Layer 3 (full):     gRPC + monitoring
# Layer 4 (runtime):  Application code
# =============================================================================

FROM python:3.11-slim AS base
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ libpq-dev curl && rm -rf /var/lib/apt/lists/*
COPY requirements/base.txt /tmp/base.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --no-cache-dir -r /tmp/base.txt

FROM base AS brokers
COPY requirements/brokers.txt /tmp/brokers.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --no-cache-dir -r /tmp/brokers.txt

FROM brokers AS full
COPY requirements/grpc.txt /tmp/grpc.txt
COPY requirements/monitoring.txt /tmp/monitoring.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --no-cache-dir -r /tmp/grpc.txt -r /tmp/monitoring.txt

FROM python:3.11-slim AS runtime
WORKDIR /app
RUN useradd -r -s /bin/false appuser
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 curl && rm -rf /var/lib/apt/lists/*
COPY --from=full /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=full /usr/local/bin /usr/local/bin
COPY app/ ./app/
COPY alembic.ini .
COPY alembic/ ./alembic/
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
```

#### 5.2.2 Dependencies

File: `services/backend/requirements/base.txt`

```txt
# Core Framework
fastapi>=0.115.0
uvicorn[standard]>=0.32.0
python-multipart>=0.0.20
websockets>=14.0

# Database
sqlalchemy>=2.0.36
alembic>=1.14.0
asyncpg>=0.30.0

# Redis
redis[hiredis]>=5.2.0

# Authentication
python-jose[cryptography]>=3.3.0
passlib[bcrypt]>=1.7.4
bcrypt>=4.2.0

# Task Queue
celery>=5.4.0

# Validation & Serialization
pydantic>=2.10.0
pydantic-settings>=2.6.0
orjson>=3.9.0
python-dateutil>=2.9.0

# HTTP client
aiohttp>=3.9.0

# Utilities
python-dotenv>=1.0.0
pyyaml>=6.0.0
cachetools>=5.3.0
structlog>=24.1.0
```

File: `services/backend/requirements/grpc.txt`

```txt
grpcio>=1.60.0
grpcio-tools>=1.60.0
protobuf>=4.25.0
```

File: `services/backend/requirements/monitoring.txt`

```txt
prometheus_client>=0.19.0
opentelemetry-api>=1.22.0
opentelemetry-sdk>=1.22.0
```

#### 5.2.3 Key Implementation Signatures

File: `services/backend/app/main.py` -- FastAPI application factory

```python
"""
Backend API + Strategy Orchestrator entry point.
Pod 6 in the 10-pod topology.

Source: SYSTEM_ARCHITECTURE.md Section 4 (Pod 6 spec)
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import init_db, close_db
from app.core.redis_client import init_redis, close_redis
from app.api.v1.router import api_v1_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown."""
    # Startup
    await init_db()
    await init_redis()

    if settings.orchestrator_enabled:
        from app.orchestrator import init_orchestrator
        await init_orchestrator()

    yield

    # Shutdown
    if settings.orchestrator_enabled:
        from app.orchestrator import shutdown_orchestrator
        await shutdown_orchestrator()

    await close_redis()
    await close_db()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Chetak Trading Platform",
        version="2.0.0",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # API routes
    app.include_router(api_v1_router, prefix="/api/v1")

    # Health endpoints
    @app.get("/health")
    async def health():
        return {"status": "healthy", "service": "backend", "pod": "6"}

    @app.get("/metrics")
    async def metrics():
        from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
        from starlette.responses import Response
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
```

File: `services/backend/app/api/v1/orchestrator.py` -- Orchestrator REST API

```python
"""
Strategy Orchestrator REST API endpoints.
These endpoints wrap the in-process Orchestrator module.

Source: SYSTEM_ARCHITECTURE.md Section 4 (Pod 6 module layout)
"""
from fastapi import APIRouter, Depends, HTTPException
from typing import List

from app.schemas.orchestrator import (
    StrategyDeployRequest, StrategyDeployResponse,
    StrategyListResponse, SubscriptionStatusResponse,
    BrokerMetricsResponse, CostAnalyticsResponse
)
from app.api.deps import get_current_user, get_orchestrator

router = APIRouter(prefix="/orchestrator", tags=["orchestrator"])


@router.post("/strategies", response_model=StrategyDeployResponse, status_code=201)
async def deploy_strategy(request: StrategyDeployRequest,
                          user=Depends(get_current_user),
                          orchestrator=Depends(get_orchestrator)):
    """Deploy a new strategy with session-based subscriptions."""
    ...

@router.delete("/strategies/{strategy_id}", response_model=StrategyDeployResponse)
async def undeploy_strategy(strategy_id: str,
                            graceful: bool = True,
                            user=Depends(get_current_user),
                            orchestrator=Depends(get_orchestrator)):
    """Undeploy strategy with graceful shutdown."""
    ...

@router.patch("/strategies/{strategy_id}")
async def update_strategy_state(strategy_id: str,
                                action: str,  # "pause" or "resume"
                                user=Depends(get_current_user),
                                orchestrator=Depends(get_orchestrator)):
    """Pause or resume a strategy."""
    ...

@router.get("/strategies", response_model=StrategyListResponse)
async def list_strategies(user=Depends(get_current_user),
                          orchestrator=Depends(get_orchestrator)):
    """List all active strategies with their status."""
    ...

@router.post("/strategies/{strategy_id}/heartbeat")
async def strategy_heartbeat(strategy_id: str,
                             orchestrator=Depends(get_orchestrator)):
    """Update strategy heartbeat timestamp."""
    ...

@router.get("/sessions/{session_id}/subscriptions",
            response_model=SubscriptionStatusResponse)
async def get_session_subscriptions(session_id: str,
                                    orchestrator=Depends(get_orchestrator)):
    """Get subscription status for a session."""
    ...

@router.get("/brokers", response_model=List[BrokerMetricsResponse])
async def get_broker_metrics(orchestrator=Depends(get_orchestrator)):
    """Get broker performance metrics and scores."""
    ...

@router.get("/analytics/costs", response_model=CostAnalyticsResponse)
async def get_cost_analytics(group_by: str = "strategy",
                             orchestrator=Depends(get_orchestrator)):
    """Get cost attribution analytics."""
    ...
```

### 5.3 Worker Service (Pod 7)

#### 5.3.1 Key Implementation: Historical Writer

File: `services/worker/src/historical_writer.py`

```python
"""
Historical Writer: Kafka consumer -> TimescaleDB batch COPY inserts.

Source: MARKET_DATA_FEED_ARCHITECTURE.md Section 3.3
        SYSTEM_ARCHITECTURE.md Pod 7 spec

Key design:
- Consumer group: "historical-writer" (exactly-once semantics)
- Batch size: 500 records
- Flush interval: 1 second
- Insert method: asyncpg COPY (10x faster than individual INSERTs)
- Manual commit after successful DB write
"""
import asyncio
import logging
import time
from typing import List, Dict

import asyncpg
import orjson
from aiokafka import AIOKafkaConsumer
from prometheus_client import Counter, Histogram, Gauge

from src.config import WorkerConfig

logger = logging.getLogger(__name__)

TICKS_PERSISTED = Counter('worker_ticks_persisted_total', 'Ticks written to DB')
BATCH_WRITE_SECONDS = Histogram(
    'worker_batch_write_seconds', 'Batch write latency',
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0])
KAFKA_LAG = Gauge('worker_kafka_consumer_lag', 'Kafka consumer lag')
BUFFER_SIZE = Gauge('worker_buffer_size', 'Current buffer size')


class HistoricalWriter:
    def __init__(self, config: WorkerConfig):
        self.config = config
        self.buffer: List[Dict] = []
        self.pool: asyncpg.Pool = None
        self.consumer: AIOKafkaConsumer = None
        self._running = True

    async def start(self):
        """Initialize connections and start consuming."""
        self.pool = await asyncpg.create_pool(
            dsn=self.config.database_url.replace("+asyncpg", ""),
            min_size=2, max_size=5
        )
        self.consumer = AIOKafkaConsumer(
            self.config.kafka_topic,
            bootstrap_servers=self.config.kafka_bootstrap_servers,
            group_id=self.config.kafka_consumer_group,
            enable_auto_commit=False,
            auto_offset_reset='earliest',
            value_deserializer=lambda v: orjson.loads(v)
        )
        await self.consumer.start()
        logger.info("Historical Writer started")

        # Run consume loop with periodic flush
        await asyncio.gather(
            self._consume_loop(),
            self._periodic_flush_loop()
        )

    async def _consume_loop(self):
        try:
            async for msg in self.consumer:
                self.buffer.append(msg.value)
                BUFFER_SIZE.set(len(self.buffer))

                if len(self.buffer) >= self.config.historical_writer_batch_size:
                    await self._flush_and_commit()
        finally:
            # Final flush on shutdown
            if self.buffer:
                await self._flush_and_commit()
            await self.consumer.stop()

    async def _periodic_flush_loop(self):
        while self._running:
            await asyncio.sleep(self.config.historical_writer_flush_interval_s)
            if self.buffer:
                await self._flush_and_commit()

    async def _flush_and_commit(self):
        if not self.buffer:
            return
        batch = self.buffer[:]
        self.buffer = []
        BUFFER_SIZE.set(0)

        with BATCH_WRITE_SECONDS.time():
            async with self.pool.acquire() as conn:
                await conn.copy_records_to_table(
                    'historical_ticks',
                    records=[
                        (t['s'], t['t'], t['p'], t['v'], t.get('q', 0))
                        for t in batch
                    ],
                    columns=['symbol', 'timestamp', 'price', 'volume', 'sequence']
                )
            # Commit AFTER successful DB write (exactly-once)
            await self.consumer.commit()
            TICKS_PERSISTED.inc(len(batch))
            logger.debug(f"Flushed {len(batch)} ticks to TimescaleDB")

    async def stop(self):
        self._running = False
```

### 5.4 Frontend Service (Pod 8)

#### 5.4.1 Dockerfile

File: `services/frontend/Dockerfile`

```dockerfile
# syntax=docker/dockerfile:1.4
# Multi-stage: Node build + Nginx production

FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN --mount=type=cache,target=/root/.npm \
    npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
RUN adduser -D -H appuser
COPY --from=builder /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf
RUN chown -R appuser:appuser /usr/share/nginx/html /var/cache/nginx /var/log/nginx
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD wget -qO- http://localhost/health || exit 1
CMD ["nginx", "-g", "daemon off;"]
```

#### 5.4.2 Dependencies

File: `services/frontend/package.json` (key sections)

```json
{
  "name": "chetak-frontend",
  "version": "2.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc && vite build",
    "preview": "vite preview",
    "lint": "eslint . --ext ts,tsx",
    "test": "vitest"
  },
  "dependencies": {
    "react": "^18.3.1",
    "react-dom": "^18.3.1",
    "react-router-dom": "^6.28.0",
    "@tanstack/react-query": "^5.62.0",
    "zustand": "^5.0.2",
    "axios": "^1.7.9",
    "lightweight-charts": "^4.1.3",
    "@mui/material": "^6.1.15",
    "@mui/icons-material": "^6.1.15",
    "@emotion/react": "^11.14.0",
    "@emotion/styled": "^11.14.0",
    "recharts": "^2.15.0",
    "react-hook-form": "^7.54.2",
    "zod": "^3.24.1",
    "@hookform/resolvers": "^3.9.1",
    "react-hot-toast": "^2.4.1",
    "date-fns": "^4.1.0"
  },
  "devDependencies": {
    "@types/react": "^18.3.0",
    "@types/react-dom": "^18.3.0",
    "@vitejs/plugin-react": "^4.3.0",
    "typescript": "^5.5.0",
    "vite": "^5.4.0",
    "vitest": "^2.0.0",
    "eslint": "^9.0.0"
  }
}
```

---

## 6. Monitoring Configuration

### 6.1 Prometheus Scrape Config

File: `monitoring/prometheus/prometheus.yml`

```yaml
# Prometheus configuration for Chetak 10-pod topology
global:
  scrape_interval: 15s
  evaluation_interval: 15s
  external_labels:
    cluster: "chetak-trading"
    environment: "production"

alerting:
  alertmanagers:
    - static_configs:
        - targets: ["alertmanager:9094"]

rule_files:
  - "alerts/feed-processor.yml"
  - "alerts/orchestrator.yml"
  - "alerts/infrastructure.yml"

scrape_configs:
  # Pod 4: Feed Processor (single pod, v2.0)
  - job_name: "feed-processor"
    scrape_interval: 5s
    static_configs:
      - targets: ["feed-processor:8001"]
        labels:
          pod: "4"

  # Pod 6: Backend + Orchestrator
  - job_name: "backend"
    scrape_interval: 5s
    static_configs:
      - targets: ["backend:8000"]
        labels:
          pod: "6"

  # Pod 9: Prometheus self-monitoring
  - job_name: "prometheus"
    static_configs:
      - targets: ["localhost:9090"]
```

### 6.2 Alert Rules: Feed Processor

File: `monitoring/prometheus/alerts/feed-processor.yml`

```yaml
groups:
  - name: feed-processor-alerts
    rules:
      - alert: FeedProcessorDown
        expr: feed_websocket_connected == 0
        for: 60s
        labels:
          severity: critical
        annotations:
          summary: "Feed Processor {{ $labels.broker }} WebSocket disconnected"
          runbook: "Check broker API status and WebSocket credentials"

      - alert: SequenceGapDetected
        expr: increase(feed_large_gaps_total[5m]) > 0
        for: 1m
        labels:
          severity: warning
        annotations:
          summary: "Large sequence gap detected in {{ $labels.symbol }}"

      - alert: ShutdownDataLoss
        expr: increase(feed_shutdown_data_loss_total[5m]) > 0
        labels:
          severity: critical
        annotations:
          summary: "Data loss during shutdown of {{ $labels.component }}"

      - alert: HighTickLatency
        expr: histogram_quantile(0.99, rate(feed_tick_processing_seconds_bucket[5m])) > 0.01
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "p99 tick processing latency > 10ms"

      - alert: KafkaQueueGrowing
        expr: feed_kafka_queue_size > 10000
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "Kafka queue size is {{ $value }}, backpressure risk"

      - alert: PartitionImbalance
        expr: |
          (max by (job) (sum by (partition, job) (rate(feed_kafka_messages_sent_total[5m])))
          / min by (job) (sum by (partition, job) (rate(feed_kafka_messages_sent_total[5m])))) > 2
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "Kafka partition imbalance detected (>2x variance)"
```

### 6.3 Alert Rules: Orchestrator

File: `monitoring/prometheus/alerts/orchestrator.yml`

```yaml
groups:
  - name: orchestrator-alerts
    rules:
      - alert: MdfCircuitBreakerOpen
        expr: orchestrator_mdf_circuit_breaker_state == 2
        for: 30s
        labels:
          severity: critical
        annotations:
          summary: "MDF circuit breaker is OPEN -- Feed Processor communication failed"

      - alert: StrategyDeploymentFailures
        expr: rate(orchestrator_strategy_deployments_total{status="failed"}[5m]) > 0.1
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "Strategy deployment failure rate above threshold"

      - alert: StaleStrategyHeartbeat
        expr: orchestrator_strategy_heartbeat_age_seconds > 120
        for: 1m
        labels:
          severity: warning
        annotations:
          summary: "Strategy {{ $labels.strategy_id }} heartbeat stale for {{ $value }}s"

      - alert: StateDriftDetected
        expr: rate(orchestrator_state_drift_total[10m]) > 0
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "State drift detected between Orchestrator and Feed Processors"

      - alert: HighBrokerCost
        expr: rate(orchestrator_broker_cost_usd_total[1h]) > 100
        for: 30m
        labels:
          severity: info
        annotations:
          summary: "Broker {{ $labels.broker }} costs exceeding $100/hour"
```

### 6.4 Alert Rules: Infrastructure

File: `monitoring/prometheus/alerts/infrastructure.yml`

```yaml
groups:
  - name: infrastructure-alerts
    rules:
      - alert: DatabaseConnectionPoolExhausted
        expr: pg_stat_activity_count > 90
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: "PostgreSQL connections at {{ $value }}/100"

      - alert: RedisMemoryHigh
        expr: redis_memory_used_bytes / redis_memory_max_bytes > 0.85
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "Redis memory at {{ $value | humanizePercentage }}"

      - alert: KafkaConsumerLag
        expr: kafka_consumer_group_lag > 5000
        for: 10m
        labels:
          severity: warning
        annotations:
          summary: "Kafka consumer lag at {{ $value }} messages"
```

### 6.5 AlertManager Configuration

File: `monitoring/alertmanager/alertmanager.yml`

```yaml
global:
  resolve_timeout: 5m

route:
  receiver: "default"
  group_by: ["alertname", "severity"]
  group_wait: 30s
  group_interval: 5m
  repeat_interval: 4h
  routes:
    - match:
        severity: critical
      receiver: "critical-alerts"
      repeat_interval: 1h
    - match:
        severity: warning
      receiver: "warning-alerts"

receivers:
  - name: "default"
    webhook_configs: []

  - name: "critical-alerts"
    webhook_configs: []
    # Configure: Slack, PagerDuty, or Telegram
    # slack_configs:
    #   - api_url: ${SLACK_WEBHOOK_URL}
    #     channel: "#trading-critical"

  - name: "warning-alerts"
    webhook_configs: []
```

### 6.6 Grafana Datasources

File: `monitoring/grafana/provisioning/datasources/datasources.yml`

```yaml
apiVersion: 1
datasources:
  - name: Prometheus
    type: prometheus
    access: proxy
    url: http://prometheus:9090
    isDefault: true
    editable: false

  - name: Loki
    type: loki
    access: proxy
    url: http://loki:3100
    editable: false
```

### 6.7 Loki Configuration

File: `monitoring/loki/loki-config.yml`

```yaml
auth_enabled: false

server:
  http_listen_port: 3100

common:
  path_prefix: /loki
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
  replication_factor: 1
  ring:
    kvstore:
      store: inmemory

schema_config:
  configs:
    - from: 2024-01-01
      store: tsdb
      object_store: filesystem
      schema: v13
      index:
        prefix: index_
        period: 24h

limits_config:
  retention_period: 168h    # 7 days
```

### 6.8 Promtail Configuration

File: `monitoring/promtail/promtail-config.yml`

```yaml
server:
  http_listen_port: 9080

positions:
  filename: /tmp/positions.yaml

clients:
  - url: http://loki:3100/loki/api/v1/push

scrape_configs:
  - job_name: docker
    docker_sd_configs:
      - host: unix:///var/run/docker.sock
        refresh_interval: 5s
    relabel_configs:
      - source_labels: ["__meta_docker_container_name"]
        target_label: "container"
      - source_labels: ["__meta_docker_container_label_com_docker_compose_service"]
        target_label: "service"
```

---

## 7. CI/CD Pipeline

### 7.1 CI: Test and Lint on PR

File: `.github/workflows/ci.yml`

```yaml
name: CI

on:
  pull_request:
    branches: [main, develop]

jobs:
  test-feed-processor:
    name: Test Feed Processor
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: ./main-system/services/feed-processor
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: "pip"
      - run: pip install -r requirements.txt && pip install pytest pytest-asyncio
      - run: pytest tests/ -v --tb=short

  test-backend:
    name: Test Backend
    runs-on: ubuntu-latest
    services:
      postgres:
        image: timescale/timescaledb:latest-pg14
        env:
          POSTGRES_USER: test
          POSTGRES_PASSWORD: test
          POSTGRES_DB: test_db
        options: >-
          --health-cmd pg_isready --health-interval 10s
          --health-timeout 5s --health-retries 5
        ports: ["5432:5432"]
      redis:
        image: redis:7.2-alpine
        options: >-
          --health-cmd "redis-cli ping" --health-interval 10s
          --health-timeout 5s --health-retries 5
        ports: ["6379:6379"]
    defaults:
      run:
        working-directory: ./main-system/services/backend
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
          cache: "pip"
      - run: |
          pip install -r requirements/base.txt -r requirements/grpc.txt
          pip install pytest pytest-asyncio pytest-cov httpx
      - run: pytest tests/ -v --cov=app --cov-report=xml
        env:
          DATABASE_URL: postgresql+asyncpg://test:test@localhost:5432/test_db
          REDIS_HOST: localhost

  test-frontend:
    name: Test Frontend
    runs-on: ubuntu-latest
    defaults:
      run:
        working-directory: ./main-system/services/frontend
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
          cache: "npm"
          cache-dependency-path: main-system/services/frontend/package-lock.json
      - run: npm ci
      - run: npm run lint
      - run: npm run test -- --run

  lint:
    name: Lint
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.11"
      - run: pip install ruff black mypy
      - run: ruff check main-system/services/ --config main-system/pyproject.toml
      - run: black --check main-system/services/

  security:
    name: Security Scan
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: aquasecurity/trivy-action@master
        with:
          scan-type: "fs"
          scan-ref: "main-system/"
          format: "sarif"
          output: "trivy-results.sarif"
```

### 7.2 Build: Docker Images on Merge

File: `.github/workflows/build.yml`

```yaml
name: Build Docker Images

on:
  push:
    branches: [main]
    paths:
      - "main-system/services/**"
      - "main-system/infrastructure/**"

env:
  AWS_REGION: ap-south-1

jobs:
  build:
    name: Build and Push
    runs-on: ubuntu-latest
    strategy:
      matrix:
        service:
          - { name: feed-processor, path: main-system/services/feed-processor, image: chetak/feed-processor }
          - { name: backend, path: main-system/services/backend, image: chetak/backend }
          - { name: worker, path: main-system/services/worker, image: chetak/worker }
          - { name: frontend, path: main-system/services/frontend, image: chetak/frontend }
    steps:
      - uses: actions/checkout@v4

      - uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: ${{ env.AWS_REGION }}

      - id: login-ecr
        uses: aws-actions/amazon-ecr-login@v2

      - name: Build and push
        env:
          ECR_REGISTRY: ${{ steps.login-ecr.outputs.registry }}
          IMAGE_TAG: ${{ github.sha }}
        run: |
          docker build \
            -t $ECR_REGISTRY/${{ matrix.service.image }}:$IMAGE_TAG \
            -t $ECR_REGISTRY/${{ matrix.service.image }}:latest \
            ${{ matrix.service.path }}
          docker push $ECR_REGISTRY/${{ matrix.service.image }}:$IMAGE_TAG
          docker push $ECR_REGISTRY/${{ matrix.service.image }}:latest
```

### 7.3 Deploy: Kubernetes on Release

File: `.github/workflows/deploy.yml`

```yaml
name: Deploy to Kubernetes

on:
  release:
    types: [published]

env:
  AWS_REGION: ap-south-1
  EKS_CLUSTER: chetak-trading-cluster

jobs:
  deploy:
    name: Deploy to EKS
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: aws-actions/configure-aws-credentials@v4
        with:
          aws-access-key-id: ${{ secrets.AWS_ACCESS_KEY_ID }}
          aws-secret-access-key: ${{ secrets.AWS_SECRET_ACCESS_KEY }}
          aws-region: ${{ env.AWS_REGION }}

      - name: Update kubeconfig
        run: aws eks update-kubeconfig --name ${{ env.EKS_CLUSTER }}

      - name: Apply namespace and policies
        run: |
          kubectl apply -f main-system/infrastructure/kubernetes/namespace.yaml
          kubectl apply -f main-system/infrastructure/kubernetes/network-policies.yaml
          kubectl apply -f main-system/infrastructure/kubernetes/secrets.yaml

      - name: Deploy infrastructure (Pods 1-3)
        run: |
          kubectl apply -f main-system/infrastructure/kubernetes/pod-01-timescaledb/
          kubectl apply -f main-system/infrastructure/kubernetes/pod-02-redis/
          kubectl apply -f main-system/infrastructure/kubernetes/pod-03-kafka/
          kubectl rollout status statefulset/timescaledb -n chetak-trading --timeout=120s
          kubectl rollout status deployment/redis -n chetak-trading --timeout=60s
          kubectl rollout status statefulset/kafka -n chetak-trading --timeout=120s

      - name: Deploy data plane (Pod 4)
        run: |
          kubectl apply -f main-system/infrastructure/kubernetes/pod-04-feed-processor/
          kubectl rollout status deployment/feed-processor -n chetak-trading --timeout=60s

      - name: Deploy application (Pods 6-8)
        run: |
          kubectl apply -f main-system/infrastructure/kubernetes/pod-06-backend/
          kubectl apply -f main-system/infrastructure/kubernetes/pod-07-workers/
          kubectl apply -f main-system/infrastructure/kubernetes/pod-08-frontend/
          kubectl rollout status deployment/backend -n chetak-trading --timeout=60s

      - name: Deploy observability (Pods 9-10)
        run: |
          kubectl apply -f main-system/infrastructure/kubernetes/pod-09-metrics/
          kubectl apply -f main-system/infrastructure/kubernetes/pod-10-dashboards/
```

---

## 8. Infrastructure Init Scripts

### 8.1 TimescaleDB Init SQL

File: `infrastructure/timescaledb/init.sql`

```sql
-- =============================================================================
-- Chetak Trading Platform -- Database Initialization
-- =============================================================================
-- Pod 1: TimescaleDB (PostgreSQL 14 + TimescaleDB extension)
-- Source: SYSTEM_ARCHITECTURE.md Section 4 (Pod 1 spec)
-- =============================================================================

-- Enable extensions
CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

-- =============================================================================
-- Schema: public (strategy configs, users, audit)
-- =============================================================================

-- Users and authentication
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(100) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE,
    hashed_password VARCHAR(255),
    pin_hash VARCHAR(255),
    is_active BOOLEAN DEFAULT TRUE,
    is_admin BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Strategy configurations
CREATE TABLE IF NOT EXISTS strategies (
    id SERIAL PRIMARY KEY,
    strategy_id VARCHAR(100) UNIQUE NOT NULL,
    strategy_type VARCHAR(50) NOT NULL,
    name VARCHAR(255),
    description TEXT,
    parameters JSONB DEFAULT '{}',
    constraints JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT FALSE,
    created_by INTEGER REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Strategy sessions (orchestrator tracking)
CREATE TABLE IF NOT EXISTS strategy_sessions (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(255) UNIQUE NOT NULL,
    strategy_id VARCHAR(100) REFERENCES strategies(strategy_id),
    state VARCHAR(20) NOT NULL DEFAULT 'pending',
    subscribed_symbols TEXT[] DEFAULT '{}',
    broker_mapping JSONB DEFAULT '{}',
    deployed_at TIMESTAMPTZ,
    stopped_at TIMESTAMPTZ,
    error_message TEXT,
    metrics JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Orders (OMS-managed, prices stored as paisa integers -- see OMS_ARCHITECTURE.md Section 5)
CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    order_id VARCHAR(100) UNIQUE NOT NULL,
    strategy_id VARCHAR(100),
    symbol VARCHAR(50) NOT NULL,
    side VARCHAR(10) NOT NULL,            -- 'buy' or 'sell'
    order_type VARCHAR(20) NOT NULL,      -- 'MARKET','LIMIT','SL','SL_M'
    product_type VARCHAR(10) DEFAULT 'MIS', -- 'MIS','CNC','NRML'
    quantity INTEGER NOT NULL,
    price_paisa BIGINT,                   -- integer paisa (₹2456.75 = 245675)
    trigger_price_paisa BIGINT DEFAULT 0,
    stop_loss_paisa BIGINT DEFAULT 0,
    target_paisa BIGINT DEFAULT 0,
    status VARCHAR(20) DEFAULT 'new',     -- new,submitted,accepted,partial,filled,cancelled,rejected,expired,error
    broker VARCHAR(50),
    broker_order_id VARCHAR(100),
    idempotency_key VARCHAR(100),
    parent_order_id VARCHAR(100),         -- for bracket/cover child orders
    tag VARCHAR(100),                     -- user-defined tracking tag
    filled_quantity INTEGER DEFAULT 0,
    avg_fill_price_paisa BIGINT DEFAULT 0,
    fees_paisa BIGINT DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_orders_strategy ON orders (strategy_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_symbol ON orders (symbol, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders (status) WHERE status NOT IN ('filled', 'cancelled', 'rejected');

-- Fills (immutable fill records from broker -- see OMS_ARCHITECTURE.md Section 10)
CREATE TABLE IF NOT EXISTS fills (
    id SERIAL PRIMARY KEY,
    fill_id VARCHAR(100) UNIQUE NOT NULL,
    order_id VARCHAR(100) NOT NULL REFERENCES orders(order_id),
    strategy_id VARCHAR(100),
    symbol VARCHAR(50) NOT NULL,
    side VARCHAR(10) NOT NULL,
    quantity INTEGER NOT NULL,
    fill_price_paisa BIGINT NOT NULL,
    fees_paisa BIGINT DEFAULT 0,
    slippage_paisa BIGINT DEFAULT 0,
    broker VARCHAR(50),
    timestamp TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fills_order ON fills (order_id);
CREATE INDEX IF NOT EXISTS idx_fills_strategy ON fills (strategy_id, timestamp DESC);

-- Positions (Engine position snapshots for recovery -- see STRATEGY_ENGINE_ARCHITECTURE.md Section 8)
CREATE TABLE IF NOT EXISTS positions (
    id SERIAL PRIMARY KEY,
    strategy_id VARCHAR(100) NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    side VARCHAR(10) NOT NULL,
    current_qty INTEGER DEFAULT 0,
    avg_entry_price DOUBLE PRECISION DEFAULT 0,
    realized_pnl DOUBLE PRECISION DEFAULT 0,
    unrealized_pnl DOUBLE PRECISION DEFAULT 0,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (strategy_id, symbol)
);

-- Corporate actions (Pod 7 fetches from broker APIs -- see STRATEGY_ENGINE_ARCHITECTURE.md Section 8.4)
CREATE TABLE IF NOT EXISTS corporate_actions (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(50) NOT NULL,
    action_type VARCHAR(20) NOT NULL,     -- 'split','dividend','merger','rights'
    ex_date DATE NOT NULL,
    ratio DOUBLE PRECISION NOT NULL,
    source VARCHAR(50),                   -- 'fyers_api','zerodha_api','manual','nse_feed'
    verified BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_corp_actions_date ON corporate_actions (ex_date, symbol);

-- Broker credentials (encrypted -- see Security Architecture)
CREATE TABLE IF NOT EXISTS broker_credentials (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    broker_name VARCHAR(50) NOT NULL,
    credentials_encrypted BYTEA NOT NULL, -- AES-256-GCM encrypted JSON
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (user_id, broker_name)
);

-- Risk policies (unified risk config for Pod 5 OMS Layer 3 + Pod 6 Engine Layer 1-2)
-- Both pods load from this table every 60s. See DOMAIN_ANALYSIS.md Recommendation R3.
CREATE TABLE IF NOT EXISTS risk_policies (
    id SERIAL PRIMARY KEY,
    scope VARCHAR(20) NOT NULL DEFAULT 'global',    -- 'global', 'strategy', 'symbol'
    scope_id VARCHAR(100),                          -- strategy_id or symbol (NULL for global)
    -- Layer 1-2 (Pod 6 Engine)
    max_position_size INTEGER DEFAULT 1000,         -- max qty per symbol
    max_drawdown_pct DOUBLE PRECISION DEFAULT 5.0,  -- max drawdown % before kill switch
    max_loss_per_trade DOUBLE PRECISION DEFAULT 5000, -- max loss per trade (INR)
    daily_loss_limit DOUBLE PRECISION DEFAULT 25000, -- daily loss limit (INR) -- conservative
    max_price_deviation_pct DOUBLE PRECISION DEFAULT 5.0,  -- max price deviation from LTP (%)
    max_exposure_inr DOUBLE PRECISION DEFAULT 2000000,     -- max total exposure (INR)
    duplicate_order_window_ms INTEGER DEFAULT 1000,        -- duplicate detection window (ms)
    -- Layer 3 (Pod 5 OMS)
    rate_limit_per_sec INTEGER DEFAULT 10,          -- orders/sec per strategy
    global_rate_limit_per_sec INTEGER DEFAULT 20,   -- orders/sec global
    per_broker_rate_limit_per_sec INTEGER DEFAULT 5, -- orders/sec per broker
    max_order_value_inr DOUBLE PRECISION DEFAULT 500000, -- max single order value (INR)
    max_concurrent_orders INTEGER DEFAULT 100,      -- max pending orders per strategy
    -- Market hours
    enforce_market_hours BOOLEAN DEFAULT TRUE,
    market_open_time TIME DEFAULT '09:15:00',
    market_close_time TIME DEFAULT '15:30:00',
    market_hours_buffer_min INTEGER DEFAULT 5,      -- buffer minutes before/after
    -- Kill switch levels
    kill_switch_enabled BOOLEAN DEFAULT TRUE,
    -- Metadata
    is_active BOOLEAN DEFAULT TRUE,
    updated_by INTEGER REFERENCES users(id),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_risk_policies_scope
    ON risk_policies (scope, scope_id) WHERE is_active = TRUE;

-- Seed default global risk policy
INSERT INTO risk_policies (scope, scope_id) VALUES ('global', NULL)
ON CONFLICT DO NOTHING;

-- Audit log
CREATE TABLE IF NOT EXISTS audit_log (
    id SERIAL PRIMARY KEY,
    event_type VARCHAR(50) NOT NULL,
    entity_type VARCHAR(50),
    entity_id VARCHAR(100),
    user_id INTEGER REFERENCES users(id),
    details JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- =============================================================================
-- Schema: market_data (TimescaleDB hypertables)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS market_data;

-- Historical ticks hypertable
CREATE TABLE IF NOT EXISTS market_data.historical_ticks (
    timestamp TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    price DOUBLE PRECISION NOT NULL,
    volume DOUBLE PRECISION DEFAULT 0,
    sequence BIGINT DEFAULT 0
);

-- Convert to hypertable (chunk by 1 hour)
SELECT create_hypertable(
    'market_data.historical_ticks',
    'timestamp',
    chunk_time_interval => INTERVAL '1 hour',
    if_not_exists => TRUE
);

-- Compression policy: compress chunks older than 1 hour
ALTER TABLE market_data.historical_ticks
    SET (timescaledb.compress,
         timescaledb.compress_segmentby = 'symbol',
         timescaledb.compress_orderby = 'timestamp DESC');

SELECT add_compression_policy(
    'market_data.historical_ticks',
    compress_after => INTERVAL '1 hour',
    if_not_exists => TRUE
);

-- Retention policy: drop chunks older than 90 days
SELECT add_retention_policy(
    'market_data.historical_ticks',
    drop_after => INTERVAL '90 days',
    if_not_exists => TRUE
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_ticks_symbol_time
    ON market_data.historical_ticks (symbol, timestamp DESC);

-- OHLCV 1-minute candles (Pod 7 aggregates from ticks -- used by Pod 6 for indicator warm-up)
CREATE TABLE IF NOT EXISTS market_data.ohlcv_1m (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    o DOUBLE PRECISION NOT NULL,       -- open
    h DOUBLE PRECISION NOT NULL,       -- high
    l DOUBLE PRECISION NOT NULL,       -- low
    c DOUBLE PRECISION NOT NULL,       -- close
    v BIGINT DEFAULT 0                 -- volume
);

SELECT create_hypertable(
    'market_data.ohlcv_1m',
    'ts',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

ALTER TABLE market_data.ohlcv_1m
    SET (timescaledb.compress,
         timescaledb.compress_segmentby = 'symbol',
         timescaledb.compress_orderby = 'ts DESC');

SELECT add_compression_policy(
    'market_data.ohlcv_1m',
    compress_after => INTERVAL '7 days',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_ohlcv_symbol_time
    ON market_data.ohlcv_1m (symbol, ts DESC);

-- =============================================================================
-- Schema: ml_features (ML training data -- Pod 7 writes, Pod 6 reads)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS ml_features;

-- Feature vectors for ML training (Pod 7 computes nightly)
CREATE TABLE IF NOT EXISTS ml_features.feature_vectors (
    ts TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(50) NOT NULL,
    features DOUBLE PRECISION[] NOT NULL, -- 18-element feature vector
    label DOUBLE PRECISION,               -- forward return (training target)
    model_version VARCHAR(50)
);

SELECT create_hypertable(
    'ml_features.feature_vectors',
    'ts',
    chunk_time_interval => INTERVAL '7 days',
    if_not_exists => TRUE
);

SELECT add_retention_policy(
    'ml_features.feature_vectors',
    drop_after => INTERVAL '180 days',
    if_not_exists => TRUE
);

-- =============================================================================
-- Schema: analytics (strategy performance)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS analytics.strategy_performance (
    timestamp TIMESTAMPTZ NOT NULL,
    strategy_id VARCHAR(100) NOT NULL,
    pnl DOUBLE PRECISION DEFAULT 0,
    trades_count INTEGER DEFAULT 0,
    win_rate DOUBLE PRECISION DEFAULT 0,
    sharpe_ratio DOUBLE PRECISION,
    max_drawdown DOUBLE PRECISION
);

SELECT create_hypertable(
    'analytics.strategy_performance',
    'timestamp',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

-- =============================================================================
-- Default admin user (PIN: set via env var)
-- =============================================================================

INSERT INTO users (username, email, is_admin)
VALUES ('admin', 'admin@chetak.local', TRUE)
ON CONFLICT (username) DO NOTHING;
```

### 8.2 PostgreSQL Configuration

File: `infrastructure/timescaledb/postgresql.conf`

```ini
# Chetak Trading Platform -- PostgreSQL tuning
# Source: SYSTEM_ARCHITECTURE.md Pod 1 spec

# Memory
shared_buffers = 1GB
effective_cache_size = 3GB
work_mem = 64MB
maintenance_work_mem = 256MB

# Connections
max_connections = 100
superuser_reserved_connections = 3

# WAL
wal_level = replica
max_wal_size = 2GB
min_wal_size = 512MB
checkpoint_completion_target = 0.9

# Query planner
random_page_cost = 1.1
effective_io_concurrency = 200

# Logging
log_min_duration_statement = 1000
log_line_prefix = '%t [%p] %u@%d '

# TimescaleDB
timescaledb.max_background_workers = 4
```

### 8.3 Redis Configuration

File: `infrastructure/redis/redis.conf`

```ini
# Chetak Trading Platform -- Redis 7.2 Configuration
# Source: SYSTEM_ARCHITECTURE.md Pod 2 spec
#
# DB layout:
#   DB 0 -- Celery broker + result backend
#   DB 1 -- Market data streams (binary 40-byte ticks)
#   DB 2 -- Session state (orchestrator subscriptions)
#   DB 3 -- Cache (API responses, symbol metadata)
#   DB 4 -- ML model artifacts (serialized models)
#   DB 5 -- OMS order state, pub/sub channels, book snapshots

# Memory
maxmemory 1gb
maxmemory-policy allkeys-lru

# Persistence (AOF for durability)
appendonly yes
appendfsync everysec
auto-aof-rewrite-percentage 100
auto-aof-rewrite-min-size 64mb

# Streams
stream-node-max-entries 100
stream-node-max-bytes 4096

# Network
tcp-backlog 511
tcp-keepalive 300
timeout 0

# Databases (16 available, we use 0-5: Celery, ticks, sessions, cache, ML, OMS)
databases 16

# Security
# requirepass set-via-env-var

# Limits
maxclients 10000
```

### 8.4 Kafka Topic Creation Script

File: `infrastructure/kafka/create-topics.sh`

```bash
#!/bin/bash
# =============================================================================
# Kafka Topic Auto-Creation
# Source: SYSTEM_ARCHITECTURE.md Pod 3 spec
# =============================================================================

BOOTSTRAP="kafka:9092"
MAX_RETRIES=30
RETRY_INTERVAL=2

echo "Waiting for Kafka to be ready..."
for i in $(seq 1 $MAX_RETRIES); do
    /opt/kafka/bin/kafka-broker-api-versions.sh --bootstrap-server $BOOTSTRAP > /dev/null 2>&1 && break
    echo "  Attempt $i/$MAX_RETRIES..."
    sleep $RETRY_INTERVAL
done

echo "Creating topics..."

# market-data.ticks: 6 partitions, LZ4, 7-day retention
/opt/kafka/bin/kafka-topics.sh --bootstrap-server $BOOTSTRAP \
    --create --if-not-exists \
    --topic market-data.ticks \
    --partitions 6 \
    --replication-factor 1 \
    --config compression.type=lz4 \
    --config retention.ms=604800000

# market-data.dlq: 1 partition, 30-day retention
/opt/kafka/bin/kafka-topics.sh --bootstrap-server $BOOTSTRAP \
    --create --if-not-exists \
    --topic market-data.dlq \
    --partitions 1 \
    --replication-factor 1 \
    --config retention.ms=2592000000

# strategy.events: 3 partitions, LZ4, 30-day retention
/opt/kafka/bin/kafka-topics.sh --bootstrap-server $BOOTSTRAP \
    --create --if-not-exists \
    --topic strategy.events \
    --partitions 3 \
    --replication-factor 1 \
    --config compression.type=lz4 \
    --config retention.ms=2592000000

# order.events: 3 partitions, LZ4, 90-day retention
/opt/kafka/bin/kafka-topics.sh --bootstrap-server $BOOTSTRAP \
    --create --if-not-exists \
    --topic order.events \
    --partitions 3 \
    --replication-factor 1 \
    --config compression.type=lz4 \
    --config retention.ms=7776000000

# strategy.signals: 3 partitions, LZ4, 30-day retention
/opt/kafka/bin/kafka-topics.sh --bootstrap-server $BOOTSTRAP \
    --create --if-not-exists \
    --topic strategy.signals \
    --partitions 3 \
    --replication-factor 1 \
    --config compression.type=lz4 \
    --config retention.ms=2592000000

# risk.events: 1 partition, LZ4, 90-day retention
/opt/kafka/bin/kafka-topics.sh --bootstrap-server $BOOTSTRAP \
    --create --if-not-exists \
    --topic risk.events \
    --partitions 1 \
    --replication-factor 1 \
    --config compression.type=lz4 \
    --config retention.ms=7776000000

echo ""
echo "Topics created:"
/opt/kafka/bin/kafka-topics.sh --bootstrap-server $BOOTSTRAP --list
```

### 8.5 Nginx Configuration

File: `infrastructure/nginx/nginx.conf`

```nginx
# Chetak Trading Platform -- Nginx config for Frontend (Pod 8)

worker_processes auto;
error_log /var/log/nginx/error.log warn;
pid /tmp/nginx.pid;

events {
    worker_connections 1024;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;

    sendfile on;
    tcp_nopush on;
    keepalive_timeout 65;
    gzip on;
    gzip_types text/plain application/json application/javascript text/css;

    server {
        listen 80;
        server_name _;
        root /usr/share/nginx/html;
        index index.html;

        # Health check endpoint
        location /health {
            access_log off;
            return 200 '{"status":"healthy","pod":"8"}';
            add_header Content-Type application/json;
        }

        # API proxy to Backend (Pod 6)
        location /api/ {
            proxy_pass http://backend:8000;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        }

        # WebSocket proxy to Backend (Pod 6)
        location /ws/ {
            proxy_pass http://backend:8000;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection "upgrade";
            proxy_set_header Host $host;
            proxy_read_timeout 86400;
        }

        # SPA: serve index.html for all non-file routes
        location / {
            try_files $uri $uri/ /index.html;
        }

        # Cache static assets
        location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff2)$ {
            expires 1y;
            add_header Cache-Control "public, immutable";
        }
    }
}
```

---

## 9. Migration Guide from Current System

### 9.1 File Mapping: Existing to New

This table maps every relevant file from the current workspace-root codebase to its new location under `main-system/`.

#### Backend Modules

| Current Location | New Location | Action |
|-----------------|-------------|--------|
| `backend/app/main.py` | `services/backend/app/main.py` | Rewrite (add orchestrator lifespan) |
| `backend/app/api/v1/router.py` | `services/backend/app/api/v1/router.py` | Extend (add orchestrator router) |
| `backend/app/api/v1/endpoints/auth.py` | `services/backend/app/api/v1/auth.py` | Port directly |
| `backend/app/api/v1/endpoints/strategies.py` | `services/backend/app/api/v1/strategies.py` | Port directly |
| `backend/app/api/v1/endpoints/trading.py` | `services/backend/app/api/v1/trading.py` | Port directly |
| `backend/app/api/v1/endpoints/brokers.py` | `services/backend/app/api/v1/brokers.py` | Port directly |
| `backend/app/api/v1/endpoints/backtest.py` | `services/backend/app/api/v1/backtest.py` | Port directly |
| `backend/app/api/v1/endpoints/market_data.py` | `services/backend/app/api/v1/market_data.py` | Port directly |
| `backend/app/api/v1/endpoints/reports.py` | `services/backend/app/api/v1/reports.py` | Port directly |
| `backend/app/api/v1/endpoints/system.py` | `services/backend/app/api/v1/system.py` | Port directly |
| (none) | `services/backend/app/api/v1/orchestrator.py` | **New** |
| `backend/app/core/config.py` | `services/backend/app/core/config.py` | Extend (add orchestrator vars) |
| `backend/app/core/database.py` | `services/backend/app/core/database.py` | Port directly |
| `backend/app/core/auth.py` | `services/backend/app/core/auth.py` | Port directly |
| `backend/app/core/redis_client.py` | `services/backend/app/core/redis_client.py` | Extend (multi-DB support) |
| (none) | `services/backend/app/core/kafka_client.py` | **New** |
| `backend/app/models/` | `services/backend/app/models/` | Port all models |
| `backend/app/brokers/base.py` | `services/backend/app/brokers/base.py` | Port directly |
| `backend/app/brokers/factory.py` | `services/backend/app/brokers/factory.py` | Port directly |
| `backend/app/brokers/fyers.py` | `services/backend/app/brokers/fyers.py` | Port directly |
| `backend/app/brokers/zerodha.py` | `services/backend/app/brokers/zerodha.py` | Port directly |
| `backend/app/brokers/upstox.py` | `services/backend/app/brokers/upstox.py` | Port directly |
| `backend/app/brokers/shoonya.py` | `services/backend/app/brokers/shoonya.py` | Port directly |
| `backend/app/strategies/` | `services/backend/app/strategies/` | Port all strategies |
| (none) | `services/backend/app/orchestrator/` | **New** (entire module) |
| `backend/alembic/` | `services/backend/alembic/` | Port + new migrations |

#### Worker Modules

| Current Location | New Location | Action |
|-----------------|-------------|--------|
| `backend/app/core/celery_app.py` | `services/worker/src/celery_app.py` | Refactor to standalone |
| `backend/app/tasks/` | `services/worker/src/tasks/` | Port all tasks |
| (none) | `services/worker/src/historical_writer.py` | **New** |

#### Frontend

| Current Location | New Location | Action |
|-----------------|-------------|--------|
| `frontend/src/` | `services/frontend/src/` | Port all components |
| `frontend/package.json` | `services/frontend/package.json` | Port + add WebSocket deps |
| `frontend/vite.config.ts` | `services/frontend/vite.config.ts` | Port directly |

#### Infrastructure

| Current Location | New Location | Action |
|-----------------|-------------|--------|
| `docker-compose.yml` | `infrastructure/docker/docker-compose.yml` | Rewrite (10-pod topology) |
| `docker-compose.prod.yml` | `infrastructure/docker/docker-compose.prod.yml` | Rewrite |
| `monitoring/prometheus/prometheus.yml` | `monitoring/prometheus/prometheus.yml` | Extend (add new pods) |
| `monitoring/grafana/` | `monitoring/grafana/` | Port + add new dashboards |
| `monitoring/loki/` | `monitoring/loki/` | Port directly |
| `monitoring/alertmanager/` | `monitoring/alertmanager/` | Port directly |
| `monitoring/promtail/` | `monitoring/promtail/` | Port directly |
| (none) | `infrastructure/kafka/` | **New** |
| (none) | `infrastructure/timescaledb/init.sql` | **New** |
| `.github/workflows/ci-cd.yml` | `.github/workflows/{ci,build,deploy}.yml` | Split into 3 workflows |

#### Entirely New Components

| New Location | Description | Source Document |
|-------------|-------------|----------------|
| `services/feed-processor/` | Entire Feed Processor service | MDF v1.6 |
| `services/backend/app/orchestrator/` | Strategy Orchestrator module | Orchestrator v2.0 |
| `services/backend/app/oms/` | OMS separable module (PyLimitBook-inspired) | OMS_ARCHITECTURE.md |
| `services/worker/` | Full Worker service (Historical Writer + ML Pipeline + Tasks) | WORKER_ARCHITECTURE.md |
| `proto/` | gRPC protobuf definitions | MDF v1.6 + Orch v2.0 + OMS v1.0 |
| `infrastructure/kubernetes/` | All K8s manifests | SYSTEM_ARCHITECTURE.md |
| `infrastructure/kafka/` | Kafka KRaft configs | SYSTEM_ARCHITECTURE.md |

### 9.2 Migration Order

Execute in this order to minimize disruption:

1. **Phase 0: Scaffold** -- Create `main-system/` directory structure, shared packages -- **DONE**
2. **Phase 1: Infrastructure** -- TimescaleDB DDL, shared packages (chetak-models, chetak-config-common, chetak-features, chetak-strategies, chetak-broker-common, chetak-risk-common) -- **DONE** (32/32 tests)
3. **Phase 2: Feed Processor (Pod 4)** -- Migrate to shared packages, Kafka keying, health router -- **DONE** (42/42 tests)
4. **Phase 3A: gRPC Proto** -- Generate Python stubs for all services -- **DONE** (12 files)
5. **Phase 3B: Strategy Engine Migration** -- Replace local types with chetak-* re-exports -- **DONE** (42/42 tests)
6. **Phase 3C: Strategy Engine Gaps** -- kafka_producer, db_reader, control_plane, eod_manager, custom loader, execution wiring -- **DONE**
7. **Phase 4: Backend + OMS (Pod 5)** -- Core infra, OMS build-out, API endpoints, Orchestrator -- **DONE** (29/29 tests)
8. **Phase 5: Worker (Pod 7)** -- Historical writer, Celery tasks, ML pipeline, health -- **DONE**
9. **Phase 6: Simulation (Pod 8)** -- Backtesting, paper trading, scanner, API routes -- **DONE** (9/9 tests)
10. **Phase 7: Frontend (Pod 9)** -- React SPA, Nginx reverse proxy -- PENDING
11. **Phase 8: Docker Integration** -- Docker Compose for all 10 pods -- PENDING
12. **Phase 9: Kubernetes** -- Deploy manifests -- PENDING
13. **Phase 10: CI/CD** -- Split workflow into 3 pipelines -- PENDING

> **Status as of 2026-02-10:** Phases 0-6 complete. 122 tests passing across 4 services (feed-processor: 42, strategy-engine: 42, backend: 29, simulation: 9).

### 9.3 Estimated Effort

| Phase | Hours | Dependencies | Status |
|-------|-------|-------------|--------|
| 0-1. Scaffold + Shared Packages | 12 | None | **DONE** |
| 2. Feed Processor | 60 | Phase 0-1 | **DONE** |
| 3. Strategy Engine (Proto + Migration + Gaps) | 40 | Phase 2 | **DONE** |
| 4. Backend + Orchestrator + OMS | 50 | Phase 3 | **DONE** |
| 5. Worker | 20 | Phase 4 | **DONE** |
| 6. Simulation | 25 | Phase 4 | **DONE** |
| 7. Frontend | 20 | Phase 4 | PENDING |
| 8. Docker Integration | 8 | All above | PENDING |
| 9. Kubernetes | 12 | Phase 8 | PENDING |
| 10. CI/CD | 4 | Phase 8 | PENDING |
| **Total** | **~250 hours** | **~14 weeks** | **60% complete** |

---

## Appendix A: Quick Reference Commands

```bash
# === Local Development ===
cd main-system/infrastructure/docker
docker compose up -d                          # Start all 10 services
docker compose logs -f feed-processor          # Follow feed processor logs
docker compose exec timescaledb psql -U postgres trading_db  # DB shell
docker compose down -v                        # Stop + cleanup

# === Production (Docker Compose) ===
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d

# === Kubernetes ===
kubectl apply -f infrastructure/kubernetes/namespace.yaml
kubectl apply -R -f infrastructure/kubernetes/             # Apply all manifests
kubectl get pods -n chetak-trading                         # Check pod status
kubectl logs -f deployment/feed-processor -n chetak-trading

# === Proto Generation ===
cd main-system
buf generate proto/                           # Generate Python stubs

# === Testing ===
cd services/feed-processor && pytest tests/ -v
cd services/backend && pytest tests/ -v --cov=app

# === Monitoring ===
# Prometheus: http://localhost:9090
# Grafana:    http://localhost:3001 (admin/admin)
# Loki:       http://localhost:3100
```
