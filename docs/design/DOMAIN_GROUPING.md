# Chetak Trading Platform -- Domain Identification & Component Grouping

> [!CAUTION]
> **Path Corrections (2026-02-17):** All `app/` paths in this document should read `src/`. The codebase was restructured into subdirectories. See [`docs/TECHNICAL_SPEC.md`](../TECHNICAL_SPEC.md) for accurate module paths.

> **Version 1.0** | Service-Based Architecture | Component-to-Domain Mapping | 2026-02-10

---

## Document Control

| Version | Date       | Author           | Changes |
|---------|------------|------------------|---------|
| 1.0     | 2026-02-10 | System Architect | Initial domain identification and component grouping |

**Companion Documents:**
- `DOMAIN_ANALYSIS.md` -- DDD Strategic Design (subdomains, bounded contexts, integration patterns)
- `SYSTEM_ARCHITECTURE.md` -- 10-pod topology, Pod 5 module boundaries (Section 14.5), glossary (Section 14.7)
- `IMPLEMENTATION_BLUEPRINT.md` -- File-by-file directory tree, shared packages
- `ARCHITECTURE_REVIEW.md` -- AWS deployment, security hardening, common domain detection, coding standards

---

## 1. Domain Map

```
┌────────────────────────────────────────────────────────────────────────────────┐
│                        CHETAK TRADING PLATFORM                                 │
│                                                                                │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │                 MARKET DATA DOMAIN (chetak.marketdata)                   │  │
│  │                                                                          │  │
│  │  Pod 4: feed-processor/                                                  │  │
│  │  ├── Tick Normalizer           ├── Binary Codec (40-byte)               │  │
│  │  ├── Tiered Dispatcher         ├── Sequence Validator                   │  │
│  │  ├── gRPC Tick Server          ├── Subscription Service                 │  │
│  │  ├── Redis Writer              ├── Kafka Producer                       │  │
│  │  ├── Backpressure Manager      └── Broker Data Adapters (4)            │  │
│  │  │                                                                       │  │
│  │  Components: 15    Domain Namespace: chetak.marketdata                   │  │
│  └─────────────────────────────────────────────────────────────────────────┘  │
│       │ gRPC ticks                                                            │
│       ▼                                                                       │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │              STRATEGY EXECUTION DOMAIN (chetak.execution)               │  │
│  │                                                                          │  │
│  │  Pod 6: strategy-engine/                                                 │  │
│  │  ├── Strategy Framework (5)    ├── Indicator Engine                     │  │
│  │  ├── Signal Pipeline           ├── Condition Evaluator                  │  │
│  │  ├── Position Manager          ├── Portfolio State                      │  │
│  │  ├── Trailing Stop Manager     ├── Order Publisher                      │  │
│  │  ├── PreTrade Validator (L1)   ├── Realtime Monitor (L2)               │  │
│  │  ├── Kill Switch               ├── Feature Computer (ML)               │  │
│  │  ├── Model Server (ML)         └── Signal Scorer (ML)                  │  │
│  │  │                                                                       │  │
│  │  Components: 18    Domain Namespace: chetak.execution                    │  │
│  └─────────────────────────────────────────────────────────────────────────┘  │
│       │ Redis orders:new              ▲ Redis orders:fill                     │
│       ▼                               │                                       │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │              ORDER MANAGEMENT DOMAIN (chetak.oms)                        │  │
│  │                                                                          │  │
│  │  Pod 5: backend/app/oms/                                                 │  │
│  │  ├── OMS Gateway (ABC)         ├── OMS Core                             │  │
│  │  ├── Order Book (PyLimitBook)  ├── Order Lifecycle                      │  │
│  │  ├── Order Router              ├── Fill Tracker                         │  │
│  │  ├── Advanced Order Engine     ├── Slippage Monitor                     │  │
│  │  ├── Risk Layer 3              ├── Book Publisher                       │  │
│  │  ├── Redis Subscriber          ├── Order Mapper (ACL)                   │  │
│  │  └── OMS Metrics + Health                                               │  │
│  │                                                                          │  │
│  │  Components: 14    Domain Namespace: chetak.oms                          │  │
│  └─────────────────────────────────────────────────────────────────────────┘  │
│                                                                                │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │           STRATEGY ORCHESTRATION DOMAIN (chetak.orchestration)           │  │
│  │                                                                          │  │
│  │  Pod 5: backend/app/orchestrator/                                        │  │
│  │  ├── Strategy Manager          ├── Subscription Coordinator             │  │
│  │  ├── Broker Selector           ├── Conflict Resolver                    │  │
│  │  ├── State Reconciler          ├── Circuit Breaker                      │  │
│  │  ├── MDF Client                ├── Analytics                            │  │
│  │  └── Orchestrator Metrics                                               │  │
│  │                                                                          │  │
│  │  Components: 9     Domain Namespace: chetak.orchestration                │  │
│  └─────────────────────────────────────────────────────────────────────────┘  │
│                                                                                │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │              ML INTELLIGENCE DOMAIN (chetak.ml)                          │  │
│  │                                                                          │  │
│  │  Pod 7: worker/src/ml/  +  Pod 6: strategy-engine/src/ml/              │  │
│  │  ├── Feature Engineering       ├── Model Trainer                        │  │
│  │  ├── Model Publisher           ├── Validation (Walk-Forward)            │  │
│  │  ├── Feature Computer (online) ├── Model Server (inference)             │  │
│  │  └── Signal Scorer                                                      │  │
│  │                                                                          │  │
│  │  Components: 7     Domain Namespace: chetak.ml                           │  │
│  └─────────────────────────────────────────────────────────────────────────┘  │
│                                                                                │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │              SIMULATION DOMAIN (chetak.simulation)                       │  │
│  │                                                                          │  │
│  │  Pod 8: simulation/                                                      │  │
│  │  ├── Backtest Engine           ├── Data Loader                          │  │
│  │  ├── Simulated Execution       ├── Performance Calculator               │  │
│  │  ├── Walk-Forward Analyzer     ├── Paper Trading Engine                 │  │
│  │  ├── Chartink Scanner          ├── Technical Screener                   │  │
│  │  └── Simulation API                                                     │  │
│  │                                                                          │  │
│  │  Components: 9     Domain Namespace: chetak.simulation                   │  │
│  └─────────────────────────────────────────────────────────────────────────┘  │
│                                                                                │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │              BROKER INTEGRATION DOMAIN (chetak.broker)                   │  │
│  │                                                                          │  │
│  │  Pod 4: feed-processor/broker_adapters/  +  Pod 5: backend/app/brokers/ │  │
│  │  ├── Fyers (data + order)      ├── Zerodha (data + order)              │  │
│  │  ├── Upstox (data + order)     ├── Shoonya (data + order)              │  │
│  │  ├── Mock Broker               ├── Broker Factory                       │  │
│  │  └── Base Broker ABC                                                    │  │
│  │                                                                          │  │
│  │  Components: 11    Domain Namespace: chetak.broker                       │  │
│  └─────────────────────────────────────────────────────────────────────────┘  │
│                                                                                │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │              IDENTITY DOMAIN (chetak.identity)                           │  │
│  │                                                                          │  │
│  │  Pod 5: backend/app/core/ + backend/app/api/v1/auth.py                  │  │
│  │  ├── Auth (JWT + PIN)          ├── Security (hashing, validation)       │  │
│  │  ├── Middleware (CORS, rate)   ├── User Model                           │  │
│  │  └── Auth API Endpoints                                                 │  │
│  │                                                                          │  │
│  │  Components: 5     Domain Namespace: chetak.identity                     │  │
│  └─────────────────────────────────────────────────────────────────────────┘  │
│                                                                                │
│  ┌─────────────────────────────────────────────────────────────────────────┐  │
│  │              WORKER DOMAIN (chetak.worker)                               │  │
│  │                                                                          │  │
│  │  Pod 7: worker/                                                          │  │
│  │  ├── Historical Writer         ├── Celery App + Beat                    │  │
│  │  ├── Order Tasks               ├── Data Tasks                           │  │
│  │  ├── Maintenance Tasks         └── Notification Tasks                   │  │
│  │                                                                          │  │
│  │  Components: 6     Domain Namespace: chetak.worker                       │  │
│  └─────────────────────────────────────────────────────────────────────────┘  │
│                                                                                │
│  ┌──────────────────────────────────────┐  ┌──────────────────────────────┐  │
│  │ SHARED DOMAIN (chetak.shared)        │  │ OBSERVABILITY (chetak.obs)   │  │
│  │                                       │  │                              │  │
│  │ packages/chetak-models                │  │ Pod 10: monitoring/          │  │
│  │ packages/chetak-features              │  │ ├── Prometheus               │  │
│  │ packages/chetak-strategies            │  │ ├── Grafana                  │  │
│  │ packages/chetak-broker-common         │  │ ├── Loki + Promtail         │  │
│  │ packages/chetak-risk-common           │  │ └── AlertManager             │  │
│  │ packages/chetak-config-common         │  │                              │  │
│  │ proto/ (gRPC definitions)             │  │ Components: 4                │  │
│  │ infrastructure/ (DB, Redis, Kafka)    │  │                              │  │
│  │                                       │  │                              │  │
│  │ Components: 9                         │  │                              │  │
│  └──────────────────────────────────────┘  └──────────────────────────────┘  │
│                                                                                │
└────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Component Domain Assignment

### 2.1 Market Data Domain (`chetak.marketdata`)

**Business Capability**: Real-time market data ingestion from 4 Indian brokers, normalization, and tiered dispatch.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | OptimizedFeedProcessor (main) | `services/feed-processor/src/main.py` | `chetak.marketdata.main` | Align |
| 2 | FeedConfig | `services/feed-processor/src/config.py` | `chetak.marketdata.config` | Align |
| 3 | WebSocketReceiver | `services/feed-processor/src/websocket_receiver.py` | `chetak.marketdata.receiver` | Align |
| 4 | Normalizer | `services/feed-processor/src/normalizer.py` | `chetak.marketdata.normalizer` | Align |
| 5 | TieredDispatcher | `services/feed-processor/src/tiered_dispatcher.py` | `chetak.marketdata.dispatcher` | Align |
| 6 | TickServicer (gRPC) | `services/feed-processor/src/grpc_server.py` | `chetak.marketdata.grpc.server` | Align |
| 7 | TickService.Subscribe (gRPC) | `services/feed-processor/src/grpc_server.py` | `chetak.marketdata.grpc.subscription` | Align |
| 8 | RedisWriter | `services/feed-processor/src/redis_writer.py` | `chetak.marketdata.output.redis` | Align |
| 9 | KafkaProducer | `services/feed-processor/src/kafka_producer.py` | `chetak.marketdata.output.kafka` | Align |
| 10 | BinaryTickCodec | `services/feed-processor/src/binary_codec.py` | `chetak.marketdata.codec` | Align |
| 11 | SequenceValidator | `services/feed-processor/src/sequence_validator.py` | `chetak.marketdata.validation` | Align |
| 12 | BackpressureManager | `services/feed-processor/src/backpressure.py` | `chetak.marketdata.backpressure` | Align |
| 13 | Health endpoints | `services/feed-processor/src/health.py` | `chetak.marketdata.health` | Align |
| 14 | Metrics | `services/feed-processor/src/metrics.py` | `chetak.marketdata.metrics` | Align |
| 15 | Shutdown | `services/feed-processor/src/shutdown.py` | `chetak.marketdata.shutdown` | Align |

**Component Count**: 15 | **Cohesion**: High (9/10) | **Pod**: 4

---

### 2.2 Strategy Execution Domain (`chetak.execution`)

**Business Capability**: Execute trading strategies in real-time -- consume ticks, compute indicators, generate signals, manage positions, publish orders.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | StrategyExecutionEngine | `services/strategy-engine/src/main.py` | `chetak.execution.main` | Align |
| 2 | EngineConfig | `services/strategy-engine/src/config.py` | `chetak.execution.config` | Align |
| 3 | BaseStrategy + 5 built-ins | `services/strategy-engine/src/strategies/` | `chetak.execution.strategies.*` | No change |
| 4 | IndicatorEngine | `services/strategy-engine/src/execution/indicator_engine.py` | `chetak.execution.pipeline.indicators` | Align |
| 5 | ConditionEvaluator | `services/strategy-engine/src/execution/condition_evaluator.py` | `chetak.execution.pipeline.conditions` | Align |
| 6 | SignalAggregator | `services/strategy-engine/src/execution/signal_aggregator.py` | `chetak.execution.pipeline.aggregator` | Align |
| 7 | PositionManager | `services/strategy-engine/src/execution/position_manager.py` | `chetak.execution.positions.manager` | Align |
| 8 | TrailingStopManager | `services/strategy-engine/src/execution/trailing_stop_manager.py` | `chetak.execution.positions.trailing` | Align |
| 9 | PortfolioState | `services/strategy-engine/src/execution/portfolio_state.py` | `chetak.execution.positions.portfolio` | Align |
| 10 | OrderPublisher | `services/strategy-engine/src/execution/order_publisher.py` | `chetak.execution.communication.orders` | Align |
| 11 | PreTradeValidator | `services/strategy-engine/src/risk/pre_trade_validator.py` | `chetak.execution.risk.pretrade` | No change |
| 12 | RealtimeMonitor | `services/strategy-engine/src/risk/realtime_monitor.py` | `chetak.execution.risk.monitor` | No change |
| 13 | KillSwitch | `services/strategy-engine/src/risk/kill_switch.py` | `chetak.execution.risk.killswitch` | No change |
| 14 | CircuitBreaker | `services/strategy-engine/src/risk/circuit_breaker.py` | `chetak.execution.risk.circuit` | No change |
| 15 | FeatureComputer | `services/strategy-engine/src/ml/feature_computer.py` | `chetak.execution.ml.features` | No change |
| 16 | ModelServer | `services/strategy-engine/src/ml/model_server.py` | `chetak.execution.ml.server` | No change |
| 17 | SignalScorer | `services/strategy-engine/src/ml/signal_scorer.py` | `chetak.execution.ml.scorer` | No change |
| 18 | GrpcTickConsumer | `services/strategy-engine/src/grpc_consumer.py` | `chetak.execution.communication.ticks` | Align |

**Component Count**: 18 | **Cohesion**: High (8/10) | **Pod**: 6

---

### 2.3 Order Management Domain (`chetak.oms`)

**Business Capability**: Full order lifecycle management -- routing, fills, slippage, advanced orders, book state.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | OMSGateway (ABC) | `services/backend/app/oms/gateway.py` | `chetak.oms.gateway` | No change |
| 2 | OMSCore | `services/backend/app/oms/__init__.py` | `chetak.oms.core` | No change |
| 3 | OMSConfig | `services/backend/app/oms/config.py` | `chetak.oms.config` | No change |
| 4 | ManagedOrder + models | `services/backend/app/oms/models.py` | `chetak.oms.models` | No change |
| 5 | Order Book (PyLimitBook) | `services/backend/app/oms/order_book.py` | `chetak.oms.book` | No change |
| 6 | OrderLifecycleManager | `services/backend/app/oms/order_lifecycle.py` | `chetak.oms.lifecycle` | No change |
| 7 | OrderRouter | `services/backend/app/oms/order_router.py` | `chetak.oms.router` | No change |
| 8 | FillTracker | `services/backend/app/oms/fill_tracker.py` | `chetak.oms.fills` | No change |
| 9 | AdvancedOrderEngine | `services/backend/app/oms/advanced_orders.py` | `chetak.oms.advanced` | No change |
| 10 | RiskLayer3 | `services/backend/app/oms/risk_layer3.py` | `chetak.oms.risk` | No change |
| 11 | SlippageMonitor | `services/backend/app/oms/slippage_monitor.py` | `chetak.oms.slippage` | No change |
| 12 | BookPublisher | `services/backend/app/oms/book_publisher.py` | `chetak.oms.publisher` | No change |
| 13 | RedisOrderSubscriber | `services/backend/app/oms/redis_subscriber.py` | `chetak.oms.subscriber` | No change |
| 14 | OrderMapper (ACL) | `services/backend/app/oms/order_mapper.py` | `chetak.oms.mapper` | **New** |

**Component Count**: 14 | **Cohesion**: High (9/10) | **Pod**: 5 (separable)

---

### 2.4 Strategy Orchestration Domain (`chetak.orchestration`)

**Business Capability**: Strategy deployment lifecycle -- session management, subscription coordination, broker selection.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | StrategyManager | `services/backend/app/orchestrator/strategy_manager.py` | `chetak.orchestration.manager` | No change |
| 2 | SubscriptionCoordinator | `services/backend/app/orchestrator/subscription_coordinator.py` | `chetak.orchestration.subscriptions` | No change |
| 3 | BrokerSelector | `services/backend/app/orchestrator/broker_selector.py` | `chetak.orchestration.broker_selection` | No change |
| 4 | ConflictResolver | `services/backend/app/orchestrator/conflict_resolver.py` | `chetak.orchestration.conflicts` | No change |
| 5 | StateReconciler | `services/backend/app/orchestrator/state_reconciler.py` | `chetak.orchestration.reconciler` | No change |
| 6 | CircuitBreaker | `services/backend/app/orchestrator/circuit_breaker.py` | `chetak.orchestration.resilience` | No change |
| 7 | MDFClient | `services/backend/app/orchestrator/mdf_client.py` | `chetak.orchestration.mdf_client` | No change |
| 8 | Analytics | `services/backend/app/orchestrator/analytics.py` | `chetak.orchestration.analytics` | No change |
| 9 | Metrics | `services/backend/app/orchestrator/metrics.py` | `chetak.orchestration.metrics` | No change |

**Component Count**: 9 | **Cohesion**: High (8/10) | **Pod**: 5

---

### 2.5 ML Intelligence Domain (`chetak.ml`)

**Business Capability**: ML model training, feature engineering, inference, and model lifecycle management.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | FeatureEngineering (offline) | `services/worker/src/ml/feature_engineering.py` | `chetak.ml.training.features` | Align |
| 2 | ModelTrainer | `services/worker/src/ml/model_trainer.py` | `chetak.ml.training.trainer` | Align |
| 3 | ModelPublisher | `services/worker/src/ml/model_publisher.py` | `chetak.ml.training.publisher` | Align |
| 4 | WalkForwardValidation | `services/worker/src/ml/validation.py` | `chetak.ml.training.validation` | Align |
| 5 | FeatureComputer (online) | `services/strategy-engine/src/ml/feature_computer.py` | `chetak.ml.inference.features` | Cross-pod |
| 6 | ModelServer (inference) | `services/strategy-engine/src/ml/model_server.py` | `chetak.ml.inference.server` | Cross-pod |
| 7 | SignalScorer | `services/strategy-engine/src/ml/signal_scorer.py` | `chetak.ml.inference.scorer` | Cross-pod |

**Component Count**: 7 | **Cohesion**: Medium (7/10) | **Pods**: 6 + 7

**Note**: Components 5-7 are co-located in Pod 6 for latency. The `chetak-features` shared package ensures parity.

---

### 2.6 Simulation Domain (`chetak.simulation`)

**Business Capability**: Strategy validation through historical backtesting, paper trading, and market scanning.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | SimulationAPI (main) | `services/simulation/src/main.py` | `chetak.simulation.main` | Align |
| 2 | BacktestEngine | `services/simulation/src/backtesting/engine.py` | `chetak.simulation.backtest.engine` | No change |
| 3 | DataLoader | `services/simulation/src/backtesting/data_loader.py` | `chetak.simulation.backtest.loader` | No change |
| 4 | SimulatedExecution | `services/simulation/src/backtesting/simulated_execution.py` | `chetak.simulation.backtest.execution` | No change |
| 5 | Performance | `services/simulation/src/backtesting/performance.py` | `chetak.simulation.backtest.performance` | No change |
| 6 | WalkForward | `services/simulation/src/backtesting/walk_forward.py` | `chetak.simulation.backtest.walkforward` | No change |
| 7 | PaperTradingEngine | `services/simulation/src/paper_trading/engine.py` | `chetak.simulation.paper.engine` | No change |
| 8 | ChartinkScanner | `services/simulation/src/scanner/chartink.py` | `chetak.simulation.scanner.chartink` | No change |
| 9 | TechnicalScreener | `services/simulation/src/scanner/technical.py` | `chetak.simulation.scanner.technical` | No change |

**Component Count**: 9 | **Cohesion**: Medium (7/10) | **Pod**: 8

---

### 2.7 Broker Integration Domain (`chetak.broker`)

**Business Capability**: Uniform abstraction over 4 Indian broker APIs for data and order operations.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | BrokerAdapterBase (data) | `services/feed-processor/src/broker_adapters/base.py` | `chetak.broker.adapters.base` | Refactor |
| 2 | FyersAdapter (data) | `services/feed-processor/src/broker_adapters/fyers_adapter.py` | `chetak.broker.adapters.fyers.data` | Refactor |
| 3 | ZerodhaAdapter (data) | `services/feed-processor/src/broker_adapters/zerodha_adapter.py` | `chetak.broker.adapters.zerodha.data` | Refactor |
| 4 | UpstoxAdapter (data) | `services/feed-processor/src/broker_adapters/upstox_adapter.py` | `chetak.broker.adapters.upstox.data` | Refactor |
| 5 | ShoonyaAdapter (data) | `services/feed-processor/src/broker_adapters/shoonya_adapter.py` | `chetak.broker.adapters.shoonya.data` | Refactor |
| 6 | BaseBroker (orders) | `services/backend/app/brokers/base.py` | `chetak.broker.adapters.base` | Refactor |
| 7 | FyersBroker (orders) | `services/backend/app/brokers/fyers.py` | `chetak.broker.adapters.fyers.orders` | Refactor |
| 8 | ZerodhaBroker (orders) | `services/backend/app/brokers/zerodha.py` | `chetak.broker.adapters.zerodha.orders` | Refactor |
| 9 | UpstoxBroker (orders) | `services/backend/app/brokers/upstox.py` | `chetak.broker.adapters.upstox.orders` | Refactor |
| 10 | ShoonyaBroker (orders) | `services/backend/app/brokers/shoonya.py` | `chetak.broker.adapters.shoonya.orders` | Refactor |
| 11 | MockBroker | `services/backend/app/brokers/mock_broker.py` | `chetak.broker.adapters.mock` | Refactor |

**Component Count**: 11 | **Cohesion**: Medium (6/10) | **Pods**: 4 + 5

**Note**: Shared code extracted to `chetak-broker-common` package. Broker-specific adapters stay in their respective pods.

---

### 2.8 Worker Domain (`chetak.worker`)

**Business Capability**: Background task execution -- historical persistence, async notifications, data management.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | CeleryApp + Beat | `services/worker/src/celery_app.py` | `chetak.worker.celery` | Align |
| 2 | HistoricalWriter | `services/worker/src/historical_writer.py` | `chetak.worker.writer` | Align |
| 3 | OrderTasks | `services/worker/src/tasks/order_tasks.py` | `chetak.worker.tasks.orders` | No change |
| 4 | DataTasks | `services/worker/src/tasks/data_tasks.py` | `chetak.worker.tasks.data` | No change |
| 5 | MaintenanceTasks | `services/worker/src/tasks/maintenance_tasks.py` | `chetak.worker.tasks.maintenance` | No change |
| 6 | NotificationTasks | `services/worker/src/tasks/notification_tasks.py` | `chetak.worker.tasks.notifications` | No change |

**Component Count**: 6 | **Cohesion**: Medium (7/10) | **Pod**: 7

---

### 2.9 Identity Domain (`chetak.identity`)

**Business Capability**: Authentication, authorization, and user management.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | Auth (JWT + PIN) | `services/backend/app/core/auth.py` | `chetak.identity.auth` | Refactor |
| 2 | Security | `services/backend/app/core/security.py` | `chetak.identity.security` | Refactor |
| 3 | Middleware | `services/backend/app/core/middleware.py` | `chetak.identity.middleware` | Refactor |
| 4 | User Model | `services/backend/app/models/user.py` | `chetak.identity.models` | Refactor |
| 5 | Auth API | `services/backend/app/api/v1/auth.py` | `chetak.identity.api` | Refactor |

**Component Count**: 5 | **Cohesion**: High (8/10) | **Pod**: 5

---

### 2.10 Shared Domain (`chetak.shared`)

**Business Capability**: Cross-cutting infrastructure and shared libraries.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | chetak-models | `packages/chetak-models/` | `chetak.shared.models` | Already aligned |
| 2 | chetak-features | `packages/chetak-features/` | `chetak.shared.features` | Already aligned |
| 3 | chetak-strategies | `packages/chetak-strategies/` | `chetak.shared.strategies` | Already aligned |
| 4 | chetak-broker-common | `packages/chetak-broker-common/` | `chetak.shared.broker` | Already aligned |
| 5 | chetak-risk-common | `packages/chetak-risk-common/` | `chetak.shared.risk` | Already aligned |
| 6 | chetak-config-common | `packages/chetak-config-common/` | `chetak.shared.config` | Already aligned |
| 7 | Proto definitions | `proto/` | `chetak.shared.proto` | Already aligned |
| 8 | Infrastructure configs | `infrastructure/` | N/A (non-code) | N/A |
| 9 | Core utilities | `services/backend/app/core/{config,database,redis,kafka,logging}` | `chetak.shared.infra` | Refactor |

**Component Count**: 9 | **Cohesion**: Medium (5/10) | **Cross-pod**

---

### 2.11 Observability Domain (`chetak.obs`)

**Business Capability**: Monitoring, alerting, logging, and dashboards.

| # | Component | Current Namespace | Target Namespace | Action |
|---|-----------|------------------|-----------------|--------|
| 1 | Prometheus | `monitoring/prometheus/` | N/A (config) | N/A |
| 2 | Grafana | `monitoring/grafana/` | N/A (config) | N/A |
| 3 | Loki + Promtail | `monitoring/loki/` + `monitoring/promtail/` | N/A (config) | N/A |
| 4 | AlertManager | `monitoring/alertmanager/` | N/A (config) | N/A |

**Component Count**: 4 | **Cohesion**: High (8/10) | **Pod**: 10

---

## 3. Domain Inventory

| # | Domain | Namespace | Components | Pod(s) | Type | Cohesion |
|---|--------|-----------|-----------|--------|------|----------|
| 1 | Market Data | `chetak.marketdata` | 15 | 4 | Core | 9/10 |
| 2 | Strategy Execution | `chetak.execution` | 18 | 6 | Core | 8/10 |
| 3 | Order Management | `chetak.oms` | 14 | 5 | Core | 9/10 |
| 4 | Strategy Orchestration | `chetak.orchestration` | 9 | 5 | Supporting | 8/10 |
| 5 | ML Intelligence | `chetak.ml` | 7 | 6+7 | Supporting | 7/10 |
| 6 | Simulation | `chetak.simulation` | 9 | 8 | Supporting | 7/10 |
| 7 | Broker Integration | `chetak.broker` | 11 | 4+5 | Supporting | 6/10 |
| 8 | Worker | `chetak.worker` | 6 | 7 | Supporting | 7/10 |
| 9 | Identity | `chetak.identity` | 5 | 5 | Generic | 8/10 |
| 10 | Shared | `chetak.shared` | 8 | All | Generic | 5/10 |
| 11 | Observability | `chetak.obs` | 4 | 10 | Generic | 8/10 |
| **Total** | | | **106** | **10 pods** | | |

---

## 4. Domain Relationships

```
chetak.marketdata ──────────────────────────────────────┐
    │ gRPC StreamTicks (critical path, <200us)          │
    ▼                                                    │
chetak.execution ───────────────────────┐               │
    │ Redis orders:new (<1ms)           │               │
    ▼                                    │               │
chetak.oms ─────────────────────┐       │               │
    │ Broker APIs (50-200ms)    │       │               │
    ▼                            │       │               │
chetak.broker                    │       │               │
    ▲                            │       │               │
    │ Shared credentials         │       │               │
chetak.shared ──────────────────┼───────┼───────────────┤
    ▲                            │       │               │
    │ chetak-features            │       │               │
chetak.ml ──────────────────────┘       │               │
    ▲                                    │               │
    │ Historical data (read-only)        │               │
chetak.simulation ──────────────────────┘               │
                                                         │
chetak.orchestration ───────────────────────────────────┘
    │ gRPC control plane
    ├──→ chetak.marketdata (subscriptions)
    ├──→ chetak.execution (deploy/undeploy)
    └──→ chetak.oms (quiescence check)

chetak.identity ──────→ All API-facing domains (JWT middleware)
chetak.worker ─────────→ chetak.shared (Kafka consumer → TimescaleDB)
chetak.obs ────────────← All domains (Prometheus scrape)
```

---

## 5. Namespace Refactoring Plan

### Priority: High (Broker Domain Consolidation)

The broker domain is the most misaligned -- data adapters and order adapters use different abstractions for the same broker.

**Current state** (split across 2 pods, 2 ABCs):
```
services/feed-processor/src/broker_adapters/base.py      → BrokerAdapterBase (data)
services/backend/app/brokers/base.py                      → BaseBroker (orders)
```

**Target state** (unified via `chetak-broker-common` shared package):
```
packages/chetak-broker-common/src/chetak_broker_common/
    ├── credentials.py      → BrokerCredentials (shared)
    ├── health.py           → BrokerHealth, BrokerHealthScorer (shared)
    ├── circuit_breaker.py  → CircuitBreaker (shared)
    └── enums.py            → BrokerName, ConnectionState (shared)

services/feed-processor/src/broker_adapters/
    ├── base.py             → imports from chetak_broker_common
    └── fyers_adapter.py    → uses shared BrokerCredentials + BrokerHealth

services/backend/app/brokers/
    ├── base.py             → imports from chetak_broker_common
    └── fyers.py            → uses shared BrokerCredentials + BrokerHealth
```

**Steps**:
1. Create `chetak-broker-common` package with shared abstractions
2. Update `feed-processor/src/broker_adapters/base.py` to import from shared
3. Update `backend/app/brokers/base.py` to import from shared
4. Verify: both ABCs use identical `BrokerCredentials`, `BrokerHealth`, `CircuitBreaker`
5. Run tests in both pods

---

### Priority: Medium (Pod 5 Internal Domain Alignment)

Pod 5 houses 3 domains. Enforce boundary with `__init__.py` exports:

```python
# services/backend/app/oms/__init__.py
# ONLY export OMSGateway -- no internal access allowed from outside this domain
from .gateway import OMSGateway, LocalOMSGateway
__all__ = ["OMSGateway", "LocalOMSGateway"]

# services/backend/app/orchestrator/__init__.py
# ONLY export StrategyManager -- the domain's public interface
from .strategy_manager import StrategyManager
__all__ = ["StrategyManager"]
```

---

### Priority: Low (Pyproject.toml Domain Metadata)

Add domain tags to each service's `pyproject.toml` for tooling:

```toml
# services/feed-processor/pyproject.toml
[tool.chetak]
domain = "chetak.marketdata"
pod = 4
type = "core"
```

---

## 6. Fitness Functions

### 6.1 Domain Boundary Enforcement

```python
# tests/architecture/test_domain_boundaries.py
"""Enforce domain import boundaries.

Run: pytest tests/architecture/test_domain_boundaries.py -v
Frequency: Every PR (CI pipeline)
"""
import ast
import pathlib

# Domain → allowed imports (besides stdlib and chetak.shared)
DOMAIN_RULES = {
    "chetak.oms": ["chetak.broker", "chetak.shared"],
    "chetak.orchestration": ["chetak.shared"],  # NOT chetak.oms internals
    "chetak.execution": ["chetak.shared"],
    "chetak.marketdata": ["chetak.shared"],
    "chetak.simulation": ["chetak.shared"],
    "chetak.ml": ["chetak.shared"],
    "chetak.worker": ["chetak.shared"],
    "chetak.identity": ["chetak.shared"],
}

# File path → domain mapping
PATH_TO_DOMAIN = {
    "services/backend/app/oms/": "chetak.oms",
    "services/backend/app/orchestrator/": "chetak.orchestration",
    "services/backend/app/brokers/": "chetak.broker",
    "services/backend/app/core/auth.py": "chetak.identity",
    "services/backend/app/core/security.py": "chetak.identity",
    "services/backend/app/api/v1/auth.py": "chetak.identity",
    "services/strategy-engine/": "chetak.execution",
    "services/feed-processor/": "chetak.marketdata",
    "services/simulation/": "chetak.simulation",
    "services/worker/": "chetak.worker",
}


def get_domain_for_path(path: str) -> str | None:
    for prefix, domain in PATH_TO_DOMAIN.items():
        if prefix in path:
            return domain
    return None


def get_imports(filepath: pathlib.Path) -> list[str]:
    """Extract all import statements from a Python file."""
    tree = ast.parse(filepath.read_text())
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append(node.module)
    return imports


def test_no_cross_domain_imports():
    """Verify no domain imports from disallowed domains."""
    violations = []
    for py_file in pathlib.Path("services").rglob("*.py"):
        domain = get_domain_for_path(str(py_file))
        if not domain:
            continue
        allowed = DOMAIN_RULES.get(domain, [])
        for imp in get_imports(py_file):
            for other_domain, _ in DOMAIN_RULES.items():
                if other_domain == domain:
                    continue
                if other_domain in allowed:
                    continue
                # Check if import crosses into a forbidden domain
                for prefix, d in PATH_TO_DOMAIN.items():
                    if d == other_domain and prefix.replace("/", ".") in imp:
                        violations.append(
                            f"{py_file}: {domain} imports from {other_domain} ({imp})"
                        )
    assert not violations, f"Cross-domain violations:\n" + "\n".join(violations)
```

### 6.2 OMS Isolation Check

```python
def test_oms_only_accessed_via_gateway():
    """Ensure OMS internals are only accessed through OMSGateway."""
    oms_internal_modules = [
        "order_book", "order_lifecycle", "order_router", "fill_tracker",
        "advanced_orders", "risk_layer3", "slippage_monitor", "book_publisher",
    ]
    violations = []
    for py_file in pathlib.Path("services/backend/app").rglob("*.py"):
        if "app/oms/" in str(py_file):
            continue  # Skip OMS internal files
        for imp in get_imports(py_file):
            for module in oms_internal_modules:
                if f"oms.{module}" in imp:
                    violations.append(f"{py_file} imports OMS internal: {imp}")
    assert not violations, f"OMS isolation violations:\n" + "\n".join(violations)
```

### 6.3 Simulation Isolation Check

```python
def test_simulation_cannot_import_live_trading():
    """Prevent simulation from importing live trading communication modules."""
    forbidden_imports = [
        "order_publisher", "redis_subscriber", "grpc_consumer",
        "kafka_producer", "redis_writer",
    ]
    violations = []
    for py_file in pathlib.Path("services/simulation").rglob("*.py"):
        for imp in get_imports(py_file):
            for forbidden in forbidden_imports:
                if forbidden in imp:
                    violations.append(f"{py_file} imports live module: {imp}")
    assert not violations, f"Simulation isolation violations:\n" + "\n".join(violations)
```

---

## 7. Validation Checklist

- [x] All 106 components assigned to a domain
- [x] 11 domains identified (3 Core, 5 Supporting, 3 Generic)
- [x] Domains have clear boundaries aligned with pods
- [x] Components fit domain vocabulary (validated against DOMAIN_ANALYSIS.md glossary)
- [x] Cross-domain dependencies documented
- [x] Namespace refactoring plan created (High: Broker, Medium: Pod 5 boundaries, Low: metadata)
- [x] Fitness functions defined (boundary enforcement, OMS isolation, simulation isolation)
- [x] Domain map visualization complete
- [x] Domain relationships documented
- [x] Domain size within guidelines (5-18 components per domain)
