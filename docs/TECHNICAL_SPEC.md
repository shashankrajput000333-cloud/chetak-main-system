# Chetak Trading Platform — Technical Specification

> **Authoritative module-by-module reference. Updated 2026-03-09.**
> Authoritative module reference for all services and packages.
> Architecture: QCLAW v2.3 "Cavalry Edition" — Quantitative Command-Logic-Adapter-Worker.

---

## 1. Service Map

| Pod | Service | Codename | Port | Entry Point | Framework | Env Prefix |
|-----|---------|----------|------|-------------|-----------|------------|
| 1 | TimescaleDB | **vault** | 5432 | _(stock)_ | PostgreSQL 14 + TimescaleDB 2.17.2 | `POSTGRES_` |
| 2 | Redis | **pulse** | 6379 | _(stock)_ | Redis 7 | `REDIS_` |
| 3 | Kafka | **herald** | 9092 | _(stock)_ | Confluent 7.6 | `KAFKA_` |
| 4 | Feed Processor | **scout** | 8001 (HTTP), 50051 (gRPC) | `services/feed-processor/src/main.py` | asyncio + gRPC | `FEED_` |
| 5 | Backend/OMS | **forge** | 8000 | `services/backend/src/main.py` | FastAPI | `BACKEND_` |
| 6 | Strategy Engine | **brain** | 8002 (HTTP), 50061 (gRPC) | `services/strategy-engine/src/main.py` | asyncio | `ENGINE_` |
| 7a | Worker/Celery | **rider** | 9100 | `services/worker/src/celery_app.py` | Celery | `WORKER_` |
| 7b | Worker ML | **guru** | - | `services/worker/src/celery_app.py` | Celery + XGBoost | `WORKER_` |
| 7c | Projection | **scribe** | 9101 (metrics) | `services/worker/src/projections/projection_worker.py` | asyncio | `WORKER_` |
| 7d | Compliance | **sentinel** | 9102 (metrics) | `services/worker/src/compliance/compliance_worker.py` | asyncio | `WORKER_` |
| 8 | Simulation | **arena** | 8003 | `services/simulation/src/main.py` | FastAPI | `SIM_` |
| 9 | Frontend | **visor** | 3000 (dev), 80 (prod) | `services/frontend/src/main.tsx` | React 19 + Vite 6 | _(runtime)_ |
| 10a | Prometheus | **watchtower** | 9090 | `monitoring/prometheus/` | Prometheus | - |
| 10b | Grafana | **mirror** | 3001 | `monitoring/grafana/` | Grafana | - |
| 10c | _(removed)_ | ~~bugle~~ | - | _(replaced by Grafana unified alerting)_ | - | - |
| 10d | Loki | **chronicle** | 3100 | `monitoring/loki/` | Loki | - |
| 10e | Promtail | **tracker** | - | `monitoring/promtail/` | Promtail | - |
| 10f | Tempo | **tracer** | 4317 | `monitoring/tempo/` | Tempo | - |
| 11 | Telegram Bot | **messenger** | - | `services/telegram-bot/` | python-telegram-bot | `TELEGRAM_` |

**Docker**: Project name `chetak`. Images: `chetak/<codename>:dev`. Shared base: `chetak/deps-base:dev`.
**Networks**: `chetak-infra`, `chetak-app`, `chetak-edge`.

---

## 2. Backend (forge) — ~87 Python Files

### 2.1 Application Root

| Path | Description | QCLAW | Key Exports |
|------|-------------|-------|-------------|
| `src/main.py` | FastAPI app, lifecycle hooks, CORS, WebSocket mount | Command | `app` |

### 2.2 API Endpoints — `src/api/v1/endpoints/`

| File | Routes | QCLAW | Key Operations |
|------|--------|-------|----------------|
| `router.py` | `/api/v1/*` | Command | Aggregates all endpoint routers |
| `deps.py` | - | Command | DI factories (return ABC types, lazy Pg* imports) |
| `auth.py` | `/auth/login`, `/auth/refresh`, `/auth/logout` | Command | JWT login, token refresh, session revocation |
| `trading.py` | `/orders/`, `/orders/{id}/cancel`, `/fills/`, `/positions/` | Command | Order submission, fills, positions |
| `strategies.py` | `/strategies/` CRUD, `/strategies/{id}/activate` | Command | Strategy config management |
| `orchestrator.py` | `/orchestrator/deploy`, `/orchestrator/status` | Command | Multi-strategy orchestration |
| `brokers.py` | `/brokers/` CRUD, `/brokers/{id}/auth` | Command | Broker credential management |
| `market_data.py` | `/market-data/ticks`, `/market-data/history` | Command | Tick snapshots, historical OHLCV |
| `backtest.py` | `/backtest/run`, `/backtest/{id}` | Command | Backtest execution |
| `paper_trading.py` | `/paper-trading/sessions` | Command | Paper trading sessions |
| `monte_carlo.py` | `/monte-carlo/run` | Command | Monte Carlo simulation |
| `risk.py` | `/risk/portfolio`, `/risk/var` | Command | Portfolio risk, VaR |
| `options.py` | `/options/greeks`, `/options/payoff` | Command | Options analytics |
| `analytics.py` | `/analytics/performance`, `/analytics/attribution` | Command | Performance attribution |
| `walk_forward.py` | `/walk-forward/` | Command | Walk-forward analysis |
| `reporting.py` | `/reports/pnl`, `/reports/tax`, `/reports/trades` | Command | Trade export, PnL, tax |
| `advanced_orders.py` | `/advanced-orders/bracket`, `/advanced-orders/cover` | Command | Multi-leg orders |
| `algo_management.py` | `/algo/register`, `/algo/` | Command | SEBI algo ID management |
| `journal.py` | `/journal/` | Command | Audit log queries |
| `queries.py` | `/queries/` | Command | Custom SQL queries (admin) |
| `intelligence.py` | `/intelligence/leaderboard`, `/intelligence/allocations`, `/intelligence/ml-comparison`, `/intelligence/autopilot-log`, `/intelligence/strategy-scores`, `/intelligence/run-autopilot` | Command | Intelligence Center — strategy leaderboard, allocation recommendations, ML model comparison, autopilot execution log |

### 2.3 OMS Core — `src/oms/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `gateway_abc.py` | OMS gateway abstract interface | Logic | `OMSGateway` (ABC) |
| `gateway.py` | Local OMS implementation | Logic | `LocalOMSGateway` |
| `models.py` | Order acknowledgment/fill models | Logic | `OrderAck`, `OrderFill`, `OrderAckFactory` (.accepted/.rejected/.cancelled/.duplicate) |
| `metrics.py` | Re-exports from business_metrics.py | Worker | _(re-export only)_ |
| `deps.py` | OMS DI wiring | Command | DI factory functions |

### 2.4 OMS Lifecycle — `src/oms/lifecycle/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `order_lifecycle.py` | Order state machine (NEW→ACK→FILL/CANCEL) | Logic | `OrderLifecycle` (uses Protocol types: `DBPool`, `EventBus`, `PubSubChannel`) |
| `order_router.py` | Smart routing to broker adapters | Logic | `OrderRouter` |
| `fill_tracker.py` | Fill reconciliation and tracking | Logic | `FillTracker` |

### 2.5 OMS Guards — `src/oms/guards/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `kill_switch.py` | Emergency halt (global + per-strategy) | Logic | `KillSwitch` (`on_state_change` callback for cross-service sync) |
| `algo_registry_validator.py` | SEBI algo_id FK validation | Logic | `AlgoRegistryValidator` |
| `risk_layer3.py` | Pre-trade risk checks (duplicate, position limit) | Logic | `RiskLayer3` (TTL-based duplicate check) |
| `risk_pipeline_guard.py` | Adapter for chetak-risk-common RiskPipeline | Logic | `RiskPipelineGuard` (excludes checks in RiskLayer3; `position_concentration` active) |
| `slippage_monitor.py` | Execution slippage tracking (Decimal BPS) | Logic | `SlippageMonitor` |
| `broker_rate_limiter.py` | Token-bucket per-broker rate limiting (per-second + per-minute windows) | Logic | `BrokerRateLimiter`, `BrokerRateLimit` (default limits: fyers 8/s, zerodha 3/s, shoonya 5/s, upstox 5/s) |

### 2.6 OMS Monitoring — `src/oms/monitoring/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `business_metrics.py` | Prometheus counters/histograms | Worker | OMS metric definitions (`oms_broker_rate_limited_total`, `oms_fill_quality_score`, `oms_fill_quality_degraded_total`) |
| `fill_quality.py` | Rolling window fill quality analysis per broker+symbol | Worker | `FillQualityScorer`, `FillQualityScore` (composite: 40% fill rate + 30% slippage + 30% latency) |
| `reconciliation.py` | Order/fill reconciliation | Worker | `ReconciliationEngine` |

### 2.7 OMS Adapters — `src/oms/adapters/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `redis_order_subscriber.py` | Redis pub/sub for order ACKs | Adapter | `RedisOrderSubscriber` (deserializes ALL fields including algo_id, stop_loss, trailing_stop_pct) |
| `redis_book_publisher.py` | Publishes order book updates | Adapter | `RedisBookPublisher` |
| `kill_switch_sync.py` | Kill switch cross-service sync | Adapter | `KillSwitchBroadcaster` (sync callback → async publish), `KillSwitchSubscriber` (listens for ENGINE events via `killswitch:state` channel) |

### 2.8 OMS Execution — `src/oms/execution/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `base.py` | Broker execution ABC + `BrokerFunds` dataclass | Adapter | `BrokerExecutionBase`, `BrokerFunds` (`available_cash`, `used_margin`, `total_balance`, `broker_data`) |
| `adapters/fyers_adapter.py` | Fyers broker integration | Adapter | `FyersExecutionAdapter` |
| `adapters/zerodha_adapter.py` | Zerodha/Kite integration | Adapter | `ZerodhaExecutionAdapter` |
| `adapters/shoonya_adapter.py` | Shoonya/Finvasia integration | Adapter | `ShoonyaExecutionAdapter` |
| `adapters/upstox_adapter.py` | Upstox integration | Adapter | `UpstoxExecutionAdapter` |

**Core methods** (abstract, all 4 adapters): `initialize()`, `place_order()`, `cancel_order()`, `get_order_status()`, `get_positions()`, `get_fills()`

**Extended methods** (optional, default `NotImplementedError` or empty):

| Method | Fyers | Zerodha | Upstox | Shoonya | Notes |
|--------|-------|---------|--------|---------|-------|
| `modify_order(broker_order_id, changes)` | PUT /orders | PUT /orders/regular/{id} | PUT /order/modify | POST /ModifyOrder | Modify pending order without cancel+replace |
| `get_holdings()` | GET /holdings | GET /portfolio/holdings | GET /portfolio/long-term-holdings | POST /Holdings | Delivery holdings (CNC equity) |
| `get_funds()` → `BrokerFunds` | GET /funds | GET /user/margins | GET /user/fund-margin | POST /Limits | Account funds/margin |
| `get_order_book()` | GET /orders | GET /orders | GET /order/retrieve-all | POST /OrderBook | All orders for current day |
| `position_convert(symbol, qty, from, to)` | PUT /positions | PUT /portfolio/positions | PUT /portfolio/positions-convert | POST /ProductConversion | MIS/CNC/NRML conversion |
| `get_option_chain(symbol, expiry)` | GET /data/options | Returns `[]` | GET /option/chain | Returns `[]` | Fyers + Upstox only |
| `shutdown()` | Closes httpx | Closes httpx | Closes httpx | Closes httpx | All 4 adapters |

### 2.9 OMS Risk — `src/oms/risk/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `registry.py` | Re-exports from chetak-risk-common | Logic | `RiskPipeline`, `RiskCheck` |
| `checks/builtin_checks.py` | Thin re-exports of 4 builtin checks | Logic | `PositionLimitCheck`, `OrderValueCheck`, `DuplicateOrderCheck`, `SymbolBlacklistCheck` |

### 2.10 OMS Order Types — `src/oms/order_types/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `registry.py` | Order type registry (uses `Registry[T]`) | Logic | `ORDER_TYPE_REGISTRY` |
| `builtin_types.py` | Built-in advanced order types | Logic | Bracket, Cover, Iceberg, TWAP, VWAP |

### 2.11 Repositories — `src/repositories/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `base.py` | 14 repository ABCs | Adapter | `UserRepository`, `OrderRepository`, `PositionRepository`, `StrategyRepository`, `TradeRepository`, etc. |
| `postgres.py` | 14 asyncpg implementations | Adapter | `PgUserRepository`, `PgOrderRepository`, `PgPositionRepository`, etc. |
| `mapper.py` | Row mapping helpers | Adapter | `json_col(row, "field")` — use for all JSON column deserialization |

### 2.12 Orchestrator — `src/orchestrator/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `strategy_manager.py` | Multi-strategy lifecycle | Logic | `StrategyManager` |
| `subscription_coordinator.py` | Symbol subscription coordination | Logic | `SubscriptionCoordinator` |
| `broker_selector.py` | Broker selection logic | Logic | `BrokerSelector` |
| `conflict_resolver.py` | Signal conflict resolution | Logic | `ConflictResolver` |
| `grpc_feed_adapter.py` | gRPC client to scout:50051 | Adapter | `GrpcFeedAdapter` |

### 2.13 Core — `src/core/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `config.py` | Backend configuration | Config | `BackendConfig` (extends `ChetakBaseSettings`) |
| `database.py` | asyncpg connection pool | Adapter | `get_pool()`, `close_pool()` |
| `redis_client.py` | Re-export from chetak-infra-common | Adapter | `RedisManager` (thin re-export) |
| `kafka_client.py` | Re-export from chetak-infra-common | Adapter | `KafkaProducerManager` (thin re-export) |
| `auth.py` | JWT token creation/verification | Logic | `create_access_token()`, `verify_token()` (PyJWT[crypto]) |
| `broker_auth.py` | Broker OAuth flows | Adapter | `BrokerAuthManager` |
| `session_revocation.py` | Token blacklist in Redis DB 2 | Adapter | `SessionRevocationManager` |
| `security.py` | Password hashing (bcrypt) | Logic | `hash_password()`, `verify_password()` |
| `rate_limit.py` | API rate limiting | Command | `RateLimiter` |
| `cache.py` | Redis DB 3 caching | Adapter | `CacheManager` |
| `audit.py` | SEBI audit trail | Worker | `AuditLogger` |
| `tracing.py` | OpenTelemetry setup | Config | `init_tracing()` |
| `middleware.py` | 6 middleware classes | Command | Auth, CORS, logging, timing, error handling, request ID |

### 2.14 Domain Modules

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `src/options/greeks.py` | Black-Scholes Greeks (delta, gamma, theta, vega, rho) | Logic | `BSMCalculator` |
| `src/options/payoff.py` | Option payoff diagrams | Logic | `PayoffCalculator` |
| `src/options/multi_leg.py` | Multi-leg strategy P&L | Logic | `MultiLegAnalyzer` |
| `src/risk/portfolio_risk.py` | VaR, concentration analysis | Logic | `PortfolioRiskCalculator` |
| `src/risk/iv_surface.py` | Implied volatility surface | Logic | `IVSurfaceBuilder` |
| `src/analytics/performance_attribution.py` | Factor-based attribution | Logic | `PerformanceAttributor` |
| `src/reporting/trade_export.py` | CSV/Excel trade export | Worker | `TradeExporter` |
| `src/reporting/pnl_statement.py` | P&L statement generation | Worker | `PnLStatement` |
| `src/reporting/tax_computation.py` | Indian tax (STT, GST, LTCG/STCG) | Logic | `TaxComputer` |
| `src/reporting/margin_report.py` | Margin utilization report | Worker | `MarginReporter` |
| `src/notifications/in_app_notifier.py` | WebSocket broadcaster | Adapter | `InAppNotifier` |
| `src/simulation_bridge.py` | HTTP client to arena:8003 | Adapter | `SimulationBridge` |

---

## 3. Feed Processor (scout) — ~15 Python Files

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `src/main.py` | Application entry, gRPC + HTTP startup | Command | `main()` |
| `src/config.py` | Feed configuration | Config | `FeedConfig` |
| `src/health.py` | Health check endpoint | Command | `health_router` |
| `src/metrics.py` | Prometheus metrics | Worker | Feed latency, tick throughput counters |
| `src/models.py` | Internal tick models | Logic | `RawTick`, `ProcessedTick` |
| `src/processing/processor.py` | Core tick processing pipeline | Logic | `OptimizedFeedProcessor` — 5 validation checks: price>0, volume>=0, timestamp freshness, bid<=ask, deviation<20% |
| `src/processing/dispatcher.py` | Tiered multi-channel dispatch | Adapter | `TieredDispatcher` — gRPC (<200us), Redis (<500us), Kafka (<10ms) |
| `src/processing/codec.py` | Binary tick serialization | Logic | `BinaryTickCodec` (40 bytes/tick, struct-based) |
| `src/grpc/grpc_service.py` | gRPC TickService implementation | Command | `TickServicer` (StreamTicks, Subscribe, Unsubscribe, GetHealth). `broadcast_tick()` short-circuits when no subscribers. `broker_mgr` injected by processor for dynamic subscription. |
| `src/broker_adapters/base.py` | Broker WebSocket adapter ABC | Adapter | `BrokerAdapterBase` — connect, subscribe, unsubscribe, disconnect, normalize, `get_quote()`, `get_historical()` + reconnect with credential refresh |
| `src/broker_adapters/connection_manager.py` | Multi-broker connection lifecycle | Adapter | `BrokerConnectionManager` — subscribe/unsubscribe routing, dedup, round-robin, Redis injection for order update forwarding |
| `src/broker_adapters/fyers_adapter.py` | Fyers WebSocket feed + REST (`_fyers_model`) | Adapter | `FyersAdapter` — `get_quote()` (FyersModel.quotes), `get_historical()` (FyersModel.history), litemode support |
| `src/broker_adapters/fyers_auth.py` | Fyers auto-login + token refresh | Adapter | `FyersAuth` (`_credential_refresher` callback re-runs auto-login on reconnect) |
| `src/broker_adapters/zerodha_adapter.py` | Zerodha/Kite WebSocket feed + REST | Adapter | `ZerodhaAdapter` — `get_quote()` (kite.quote), `get_historical()` (kite.historical_data) |
| `src/broker_adapters/upstox_adapter.py` | Upstox WebSocket + REST (`_rest_client`) + instrument sync | Adapter | `UpstoxAdapter` — `get_quote()`, `get_historical()`, `_fetch_instruments()` on connect |
| `src/broker_adapters/shoonya_adapter.py` | Shoonya WebSocket feed + reconnection | Adapter | `ShoonyaAdapter` — daemon thread `_run_ws()` with retry loop + TOTP re-login, `get_historical()` |
| `src/processing/quote_validator.py` | Live broker quote polling + correction tick injection | Logic | `QuoteValidator` — polls `get_quote()` every 30s for position symbols via `run_in_executor`, injects correction ticks via `dispatcher.broadcast_tick()`. Metrics: `feed_quote_corrections_total`, `feed_quote_cycles_total`, `feed_quote_errors_total` |

**Live Pipeline**: Fyers WS --> Feed Processor --> gRPC --> Strategy Engine (verified end-to-end).
**Dynamic Subscription**: gRPC Subscribe/Unsubscribe RPCs -> TickServicer -> BrokerConnectionManager -> Adapter -> Broker SDK (verified live 2026-02-23).
**Order Update Forwarding**: Zerodha/Shoonya adapters publish to Redis `orders:updates` channel for OMS Gateway (Redis injected via `inject_redis()`).

**REST API Methods** (optional, added 2026-02-23):

| Method | Fyers | Zerodha | Upstox | Shoonya |
|--------|-------|---------|--------|---------|
| `get_quote(symbols)` | `FyersModel.quotes()` | `kite.quote()` | `/market-quote/quotes` | NotImplementedError |
| `get_historical(symbol, interval, from, to)` | `FyersModel.history()` | `kite.historical_data()` | `/historical-candle/` | `get_time_price_series()` |

**Instrument Sync**: Zerodha (`_fetch_instruments()` NSE+NFO on connect), Upstox (`_fetch_instruments()` CSV on connect), Fyers (uses symbol strings directly), Shoonya (uses `exchange|token` directly).
**Fyers Litemode**: `FYERS_LITEMODE` env var → `FyersCredentials.litemode` → `FyersDataSocket(litemode=...)`. LTP-only mode (~50% less bandwidth).
**Shoonya Reconnection**: `_run_ws()` in daemon thread with exponential backoff, TOTP re-login via `_login()`, re-subscribes all symbols on reconnect.

---

## 4. Strategy Engine (brain) — ~40 Python Files

### 4.1 Engine Root

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `src/main.py` | Application entry, daily orchestrator integration | Command | `main()` |
| `src/engine.py` | Thin facade (~480 lines), delegates to 5 services | Logic | `StrategyExecutionEngine` — facade for TickEvaluationService, SignalService, FillProcessingService, StrategyLifecycleService, PositionRecoveryService |
| `src/config.py` | Engine configuration | Config | `EngineConfig` (paper_mode, indicator_timeframes=["1m","5m","15m"]) |
| `src/models.py` | Re-exports from chetak-models | Logic | `NormalizedTick`, `Signal`, `OrderRequest` |
| `src/metrics.py` | Prometheus metrics | Worker | Strategy latency, signal counts |
| `src/health.py` | Health endpoint (HTTP:8002) | Command | `health_router` |

### 4.1b Application Services — `src/services/` (DDD decomposition from engine.py)

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `tick_evaluation.py` | Main tick loop + strategy evaluation | Logic | `TickEvaluationService` — load shedding, shared indicators, regime detection, ML safety (drift/anomaly), per-strategy eval with error isolation |
| `signal_service.py` | Signal → order pipeline | Logic | `SignalService` — ml_penalty gating, regime sizing, correlation penalty, algo_id stamping, quantity calculation |
| `fill_processing.py` | Fill loop + PnL recording | Logic | `FillProcessingService` — captures pre-fill state, handles flipped positions, DLQ on errors |
| `strategy_lifecycle.py` | Deploy/undeploy strategies | Logic | `StrategyLifecycleService` — hot-swap via control plane |
| `position_recovery.py` | Redis v2 snapshot recovery | Logic | `PositionRecoveryService` — restores positions, last_price, daily_realized_pnl |

### 4.2 Communication — `src/communication/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `grpc_tick_consumer.py` | gRPC client to scout:50051 | Adapter | `GrpcTickConsumer` — `_reconnect_event` for soft reconnect on symbol change |
| `order_publisher.py` | Redis pub/sub to forge OMS | Adapter | `OrderPublisher` — fill queue 10K, put with timeout, FILLS_BACKPRESSURE counter, rate limiter (10/s per strategy, 50/s aggregate), heartbeat monitor, paper mode `_simulate_fill()`, subscribes to `orders:ack` |
| `kafka_producer.py` | Kafka event producer | Adapter | `KafkaEventProducer` (lz4, acks=all) |
| `control_plane.py` | gRPC control service (port 50061) | Command | `ControlPlaneService` |
| `position_reporter.py` | Position snapshot publisher (v2 format with entries) | Adapter | `PositionReporter` |
| `kill_switch_sync.py` | Kill switch cross-service sync | Adapter | `KillSwitchSync` (broadcast ENGINE events + listen for OMS events via `killswitch:state` channel) |
| `db_reader.py` | Database reader for strategy state | Adapter | `DBReader` |

### 4.3 Signal Pipeline — `src/signal_pipeline/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `indicator_engine.py` | Re-export from chetak-strategies | Logic | `IndicatorEngine` (shared across strategies, multi-timeframe) |
| `condition_evaluator.py` | Rule-based condition evaluation | Logic | `ConditionEvaluator` |
| `signal_aggregator.py` | Multi-signal aggregation and filtering | Logic | `SignalAggregator` |

### 4.4 Positions — `src/positions/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `position_manager.py` | Position tracking (Decimal-based) | Logic | `PositionManager` — avg_entry_price, unrealized_pnl, realized_pnl all `Decimal`; `restore_positions()` for v2 snapshot recovery |
| `portfolio_state.py` | Aggregate portfolio state | Logic | `PortfolioState` |
| `eod_handler.py` | End-of-day squareoff (15:15 IST) | Logic | `EODHandler` — cancel pending via Redis `orders:cancel` channel |
| `exit_manager.py` | Exit signal management | Logic | `ExitManager` |
| `trailing_stop.py` | Trailing stop-loss logic | Logic | `TrailingStopManager` |
| `adaptive_sizer.py` | Three-component position sizing (half-Kelly + volatility + drawdown brake) | Logic | `AdaptiveSizer` |

### 4.5 Risk — `src/risk/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `kill_switch.py` | 3-level halt + emergency squareoff | Logic | `KillSwitch` — `halt_engine()` triggers squareoff via callback |
| `pre_trade_validator.py` | Ultra-fast pre-trade checks (<0.1ms) | Logic | `PreTradeValidator` |
| `realtime_monitor.py` | Real-time risk monitoring | Logic | `RealtimeRiskMonitor` |
| `stop_manager.py` | Stop-loss management | Logic | `StopManager` |
| `anomaly_detector.py` | Mahalanobis-distance feature outlier detection | Logic | `AnomalyDetector` — chi-squared threshold, rolling covariance |

### 4.6 Strategies — `src/strategies/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `__init__.py` | Strategy registry (uses `Registry[T]`) | Logic | `STRATEGY_REGISTRY`, `register_strategy` |
| `base.py` | Re-export from chetak-strategies | Logic | `BaseStrategy` |
| `ema_crossover.py` | EMA crossover strategy | Logic | `EMACrossover` |
| `mean_reversion.py` | Mean reversion (Bollinger) | Logic | `MeanReversion` |
| `momentum_intraday.py` | Intraday momentum | Logic | `MomentumIntraday` |
| `chartink_920.py` | ChartInk 9:20 AM scanner | Logic | `ChartInk920` |
| `ml_signal.py` | ML-based signal strategy | Logic | `MLSignalStrategy` (required_deps: model_server) |
| `custom.py` | User-uploaded strategy sandbox | Logic | `CustomStrategy` — `_restricted_builtins()` sets `__import__` AFTER removal loop |

**DI Pattern**: Strategies declare `required_deps` class attribute. Engine injects from `_dep_registry`. Available deps: `model_server`, `fundamental_provider`.

### 4.7 Lifecycle — `src/lifecycle/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `health_monitor.py` | 5-level health: HEALTHY > WARNING > THROTTLED > PAUSED > HALTED | Logic | `HealthMonitor` (auto-restart with cooldown) |
| `daily_orchestrator.py` | 6-phase IST market-hours orchestrator | Logic | `DailyOrchestrator` |
| `strategy_scheduler.py` | Strategy activation scheduling | Logic | `StrategyScheduler` |
| `warmup.py` | Indicator warmup on startup | Logic | `WarmupManager` |
| `ab_tester.py` | A/B testing for strategies | Logic | `ABTester` |

### 4.8 Analytics — `src/analytics/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `performance_tracker.py` | Real-time strategy performance | Logic | `PerformanceTracker` |
| `performance_store.py` | Redis-backed performance persistence (90-day TTL, restore on boot) | Adapter | `PerformanceStore` (keys: `perf:{strategy_id}:daily_returns`, `perf:{strategy_id}:{date}`) |
| `trade_journal.py` | Automatic trade journaling with Redis flush | Logic | `TradeJournal` (`flush_to_redis()`, `reset_daily()`) |

### 4.9 ML — `src/ml/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `model_server.py` | ML model inference (Redis DB 4, hot-reload) | Adapter | `ModelServer` |
| `feature_computer.py` | Real-time feature computation | Logic | `FeatureComputer` |
| `signal_scorer.py` | ML signal scoring | Logic | `SignalScorer` |
| `drift_monitor.py` | Live PSI-based feature drift detection | Logic | `DriftMonitor` |

### 4.10 Other Modules

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `src/data/fundamental_provider.py` | HTTP client to forge:8000 for fundamentals | Adapter | `FundamentalProvider` |
| `src/data/daily_ohlc_provider.py` | Daily OHLCV data provider (asyncpg) | Adapter | `DailyOHLCProvider` — wired into engine.py, tick_evaluation.py, daily_orchestrator.py; loaded in `_pre_market()` + `main.py` startup, reset in `_overnight()` |
| `src/analytics/strategy_allocator.py` | Half-Kelly allocation with correlation penalty | Logic | `StrategyAllocator` — pure Q-Logic, computes risk-adjusted budget allocations for AutoPilot |
| `src/optimization/param_optimizer.py` | Grid/random parameter search | Logic | `ParamOptimizer` (requires `name` in StrategyConfig) |
| `src/external/chartink_scanner.py` | ChartInk HTTP scraper | Adapter | `ChartInkScanner` |

---

## 5. Worker (rider/guru/scribe/sentinel) — ~25 Python Files

### 5.1 Worker Root

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `src/celery_app.py` | Celery app + 15 beat schedules | Worker | `celery_app` |
| `src/config.py` | Worker configuration | Config | `WorkerConfig` |
| `src/db.py` | Database connection for workers | Adapter | `get_db_session()` |
| `src/health.py` | Health check endpoint | Command | `health_router` |
| `src/metrics.py` | Prometheus metrics | Worker | Task latency, queue depth |
| `src/metrics_server.py` | Metrics HTTP server (port 9100) | Command | `start_metrics_server()` |

### 5.2 Tasks — `src/tasks/`

| Path | Description | QCLAW | Key Operations |
|------|-------------|-------|----------------|
| `order_tasks.py` | Order-related async tasks | Worker | Order state sync, fill reconciliation |
| `data_tasks.py` | Market data tasks | Worker | EOD data fetch, index computation |
| `historical_data.py` | Historical data download | Worker | Bulk OHLCV download |
| `historical_writer.py` | TimescaleDB historical writes | Worker | Batch insert to hypertables |
| `maintenance_tasks.py` | DB maintenance, cleanup | Worker | Vacuum, partition management |
| `notification_tasks.py` | Alert/notification dispatch | Worker | Multi-channel notification send |
| `ml_tasks.py` | ML training orchestration | Worker | Trigger model training pipeline |
| `simulation_tasks.py` | Background simulation jobs | Worker | Async backtest execution |
| `daily_narrative.py` | Daily trading summary | Worker | AI-generated market narrative |
| `compliance_report.py` | SEBI compliance reports | Worker | OTR reports, audit summaries |
| `reconciliation_tasks.py` | Intra-day OHLCV candle reconciliation | Worker | `worker.reconcile_intraday` — tiered (Tier 1: open positions every 5 min, Tier 2: strategy symbols every 3rd cycle), full broker overwrite, logs to `market_data.data_quality`, publishes to `recon:corrections` |
| `autopilot_tasks.py` | Daily strategy allocation optimizer | Worker | `autopilot_daily` — 17:30 IST via Celery Beat, half-Kelly allocations via StrategyAllocator, updates strategies table, Redis DB 3 snapshots (30-day TTL) |

### 5.3 ML — `src/ml/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `model_trainer.py` | XGBoost training pipeline | Logic | `ModelTrainer` |
| `model_publisher.py` | Publishes models to Redis DB 4 | Adapter | `ModelPublisher` (intentionally NOT migrated to RedisManager — separate concern) |
| `feature_engineering.py` | Feature engineering pipeline | Logic | `FeatureEngineer` |
| `validation.py` | Model validation and scoring | Logic | `ModelValidator` |

### 5.4 Compliance — `src/compliance/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `otr_calculator.py` | SEBI Order-to-Trade Ratio (limit 50) | Logic | `OTRCalculator` |
| `compliance_worker.py` | Autonomous compliance monitoring | Worker | `ComplianceWorker` (Redis DB 5, Kafka bootstrap) |

### 5.5 Projections — `src/projections/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `projection_worker.py` | Event consumer for read projections | Worker | `ProjectionWorker` (metrics on :9101; Kafka consumer **READY** — activate via `docker compose up -d scribe`; consumes `trading.events.orders` + `trading.events.positions`; `auto_offset_reset="earliest"` replays history on first start) |

### 5.6 Notifications — `src/notifications/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `registry.py` | Notification channel ABC + registry | Logic | `NotificationChannel` (ABC), `NOTIFICATION_REGISTRY` |
| `channels/builtin_channels.py` | 3 built-in channels | Adapter | `TelegramChannel`, `EmailChannel`, `LogChannel` |

---

## 6. Simulation (arena) — ~20 Python Files

### 6.1 Simulation Root

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `src/main.py` | FastAPI app entry | Command | `app` |
| `src/config.py` | Simulation configuration | Config | `SimulationConfig` |
| `src/health.py` | Health check | Command | `health_router` |
| `src/metrics.py` | Prometheus metrics | Worker | Backtest throughput, paper trade counts |

### 6.2 API — `src/api/`

| Path | Description | QCLAW | Key Operations |
|------|-------------|-------|----------------|
| `backtest_routes.py` | `/backtest/run`, `/backtest/results` | Command | Trigger and retrieve backtests |
| `paper_trading_routes.py` | `/paper/start`, `/paper/stop`, `/paper/status` | Command | Paper trading lifecycle |
| `scanner_routes.py` | `/scanner/screen`, `/scanner/select` | Command | Stock screening |

### 6.3 Backtesting — `src/backtesting/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `engine.py` | Event-driven backtest engine | Logic | `BacktestEngine` |
| `data_loader.py` | Historical data loading | Adapter | `DataLoader` |
| `simulated_execution.py` | Simulated order fills | Logic | `SimulatedExecution` |
| `transaction_costs.py` | Indian market costs (STT, GST, stamp duty, SEBI turnover) | Logic | `TransactionCostModel` |
| `performance.py` | Performance analytics | Logic | `PerformanceAnalyzer` |
| `report_generator.py` | HTML/PDF report generation | Worker | `ReportGenerator` |
| `walk_forward.py` | Walk-forward optimization | Logic | `WalkForwardAnalyzer` |
| `monte_carlo.py` | Monte Carlo simulation | Logic | `MonteCarloSimulator` |

### 6.4 Paper Trading — `src/paper_trading/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `engine.py` | Paper trading engine | Logic | `PaperTradingEngine` |
| `simulated_oms.py` | Virtual order management | Logic | `SimulatedOMS` |
| `virtual_portfolio.py` | Virtual portfolio tracking | Logic | `VirtualPortfolio` |
| `live_tick_consumer.py` | Real tick feed via Redis pub/sub | Adapter | `LiveTickConsumer` (subscribes to `ticks:{symbol}` channels on Redis DB 1) |
| `session_registry.py` | Multi-session lifecycle manager | Logic | `SessionRegistry` — create, start, stop, list paper sessions |

### 6.5 Scanner — `src/scanner/`

| Path | Description | QCLAW | Key Classes |
|------|-------------|-------|-------------|
| `technical_screener.py` | Technical indicator screening | Logic | `TechnicalScreener` |
| `stock_selector.py` | Multi-factor stock selection | Logic | `StockSelector` |
| `chartink_scanner.py` | ChartInk integration | Adapter | `ChartInkScanner` |

---

## 7. Frontend (visor)

> **UI Rewrite v2** (2026-02-26): Surgical UI rewrite — kept data layer (stores, API, WebSocket), replaced all pages with shadcn/ui + professional trading components. See [ADR-009](adr/ADR-009-frontend-ui-rewrite.md).

### 7.1 Pages (17)

| Page | Route | Roles | Description |
|------|-------|-------|-------------|
| `DashboardPage` | `/` | admin, trader | Draggable widget grid (P&L, strategies, chart, watchlist, positions, orders) |
| `TradingPage` | `/trading` | admin, trader | 3-panel terminal: candlestick + order entry + blotter |
| `StrategiesPage` | `/strategies` | admin, trader | Card/table toggle with sparklines, enable/disable |
| `StrategyDetailPage` | `/strategies/:id` | admin, trader | Config editor + equity curve + drawdown + positions |
| `MlDashboardPage` | `/ml` | admin, trader | ML pipeline status, drift PSI chart, penalty gauge, inference table |
| `ChatPage` | `/chat` | admin, trader | AI assistant with T0-T3 safety tiers, order preview cards |
| `RiskPage` | `/risk` | admin, trader | Kill switch, VaR, stress tests, concentration, correlation |
| `AnalyticsPage` | `/analytics` | admin, trader | P&L attribution, monthly heatmap, stats |
| `SimulationPage` | `/simulation` | admin, trader | 3 tabs: Backtest, Paper Trading, Scanner |
| `OptionsPage` | `/options` | admin, trader | Chain grid, Greeks calculator, payoff diagram |
| `BrokersPage` | `/brokers` | admin | Broker cards, credential dialogs, connection test |
| `OrchestratorPage` | `/orchestrator` | admin | Session grid with Pause/Resume/Undeploy (PIN) |
| `ReportsPage` | `/reports` | admin | PnL reports, trade history, CSV export |
| `AuditPage` | `/audit` | admin | SEBI audit trail with search + filter |
| `MonteCarloPage` | `/monte-carlo` | admin, trader | Monte Carlo simulation config + results |
| `WalkForwardPage` | `/walk-forward` | admin, trader | Walk-forward analysis config + results |
| `LoginPage` / `RegisterPage` | `/login`, `/register` | public | Auth forms (no sidebar) |

### 7.2 Layout Architecture

```
AppShell (layout wrapper for all protected routes)
├── Sidebar (collapsible, 60px↔240px, localStorage persist)
├── Header (kill switch button, search, clock, connection dot, user menu)
├── KillSwitchBanner (animated red banner when active, motion)
├── main (with AnimatePresence page transitions)
│   └── <Outlet /> (current page)
├── CommandPalette (Ctrl+K — navigation, symbol search, kill switch toggle)
└── Toaster (sonner — bottom-right toast notifications)
```

**Sidebar groups**: Overview (Dashboard, Trading, AI Chat) | Strategies (Strategies, Orchestrator) | Risk & Analytics (Risk, Analytics, Options, ML Dashboard) | Simulation (Simulation, Monte Carlo, Walk-Forward) | System (Brokers, Reports, Audit)

### 7.3 State Management (Zustand Stores)

| Store | Scope | Key State |
|-------|-------|-----------|
| `authStore` | Authentication | user, token, role, isAuthenticated, login(), logout() |
| `strategyStore` | Strategy management | strategies, activeStrategy, deploy(), deactivate() |
| `tradingStore` | Order management | orders, positions, submitOrder(), cancelOrder() |
| `marketStore` | Market data | ticks, watchlist, subscribe() |
| `connectionStore` | WebSocket state | connected, reconnecting, lastPing |
| `riskStore` | Risk metrics | var, concentration, riskAlerts |
| `optionsStore` | Options data | chain, greeks, selectedExpiry |
| `analyticsStore` | Analytics data | performance, attribution, metrics |
| `reportingStore` | Report generation | reports, exportFormat, generateReport() |

### 7.4 API Client Modules — `src/api/`

| Module | Backend Endpoints | Key Functions |
|--------|-------------------|---------------|
| `auth.ts` | `/auth/*` | login, refresh, logout |
| `strategies.ts` | `/strategies/*` | CRUD, activate, deactivate, metrics |
| `trading.ts` | `/trading/*`, `/orders/*` | submitOrder, getPositions, cancelOrder, closePosition |
| `brokers.ts` | `/brokers/*` | list, updateCredentials, testConnection |
| `orchestrator.ts` | `/orchestrator/*` | deploy, undeploy, pause, resume, status |
| `risk.ts` | `/risk/*` | getPortfolioRisk, getVaR, killSwitch activate/deactivate |
| `analytics.ts` | `/analytics/*` | getPerformance, getAttribution |
| `options.ts` | `/options/*` | getChain, computeGreeks, getPayoff |
| `monteCarlo.ts` | `/simulation/monte-carlo/*` | runSimulation, getResults |
| `reporting.ts` | `/reports/*` | generatePnL, exportTrades, getTax |
| `walkForward.ts` | `/walk-forward/*` | runAnalysis, getResults |
| `advancedOrders.ts` | `/orders/advanced/*` | bracket, cover, iceberg |
| `ml.ts` | `/ml/*` | getStatus, getDrift, getInferences |
| `chat.ts` | `/chat/*` | sendMessage, getHistory, confirmTool, rejectTool |

### 7.5 ML Dashboard API

| Endpoint | Method | Response | Status |
|----------|--------|----------|--------|
| `/api/v1/ml/status` | GET | `MlPipelineStatus` (anomaly detector, drift monitor, model server, adaptive sizer) | **BUILT** |
| `/api/v1/ml/drift/{strategy_id}` | GET | `DriftStatus` (per-feature PSI scores, severity, overall penalty) | **BUILT** |
| `/api/v1/ml/inference/{strategy_id}?last_n=50` | GET | `InferenceHistory` (recent inferences with all penalty factors) | **BUILT** |

### 7.6 AI Chat API

| Endpoint | Method | Response | Status |
|----------|--------|----------|--------|
| `/api/v1/chat/message` | POST (SSE) | Streamed `ChatMessage` with text + tool call parts | **BUILT** |
| `/api/v1/chat/history/{conversation_id}` | GET | `{ messages: ChatMessage[] }` | **BUILT** |
| `/api/v1/chat/confirm/{conversation_id}` | POST | Tool action confirmation (with PIN for T2-T3) | **BUILT** |
| `/api/v1/chat/reject/{conversation_id}` | POST | Tool action rejection | **BUILT** |

**Tool safety tiers**: T0 Read (no confirm) | T1 Config (inline confirm) | T2 Financial (PIN required) | T3 Emergency (PIN + typed phrase)

### 7.7 Components

| Category | Count | Components |
|----------|-------|------------|
| **shadcn/ui** | 25+ | Button, Card, Input, Label, Badge, Dialog, Select, Table, Tabs, Command, DropdownMenu, Tooltip, Sheet, Popover, ScrollArea, Skeleton, Switch, Separator, Progress, Slider, Toggle, ToggleGroup, Accordion, Alert, Checkbox, Sonner |
| **Layout** | 4 | AppShell, Sidebar, Header, CommandPalette |
| **Trading** | 3 | KillSwitchBanner, KillSwitchButton, PnlDisplay |
| **Feedback** | 4 | ErrorBoundary, LoadingSpinner, EmptyState, ConnectionStatus |
| **Forms** | 2 | SymbolPicker, PinChallenge |
| **Guards** | 1 | RequireRole (route protection) |
| **Charts** | 3 | CandlestickChart (lightweight-charts v5), EquityCurve, VolumeChart |

### 7.8 Hooks

| Hook | Purpose |
|------|---------|
| `useWebSocket` | Auto-reconnecting WebSocket to forge:8000 |
| `useMarketData` | Real-time tick subscription and caching |
| `useDebounce` | Input debouncing for search/filter |
| `useKeyboardShortcut` | Global keyboard shortcuts |

### 7.9 Stack

| Technology | Version | Purpose |
|------------|---------|---------|
| React | 19 | UI framework |
| TypeScript | 5.x | Type safety |
| Vite | 6 | Build tool / dev server |
| Tailwind CSS | v4 | Utility-first styling (`@tailwindcss/vite` plugin) |
| shadcn/ui | -- | 25+ Radix UI component primitives |
| TanStack Query | 5 | Server state management |
| Zustand | 5 | Client state management |
| lightweight-charts | 5 | Candlestick + volume charting |
| recharts | 3 | Analytics charts (bar, area, radial) |
| react-grid-layout | 2.2 | Draggable dashboard grid |
| motion | 12 | Page transitions, banner animations |
| cmdk | 1 | Command palette (Ctrl+K) |
| sonner | 2 | Toast notifications |

### 7.10 Code Splitting

Manual chunks in `vite.config.ts` for optimal caching:

| Chunk | Contents | gzip |
|-------|----------|------|
| `vendor-react` | react, react-dom, react-router-dom | ~12 KB |
| `vendor-state` | zustand, @tanstack/react-query | ~13 KB |
| `vendor-ui` | Radix UI primitives | ~36 KB |
| `vendor-charts-lw` | lightweight-charts | ~54 KB |
| `vendor-charts-recharts` | recharts | (lazy-loaded) |
| `vendor-network` | axios | ~15 KB |
| `vendor-icons` | lucide-react | (tree-shaken) |
| `app-shell` | layout, sidebar, header, command palette | ~61 KB |
| `index` | main entry, routing, providers | ~69 KB |

**Total gzipped**: ~280 KB (excluding lazy-loaded page chunks)

---

## 8. Shared Packages (11)

All packages installed once in `chetak/deps-base:dev` image. **Never list in service `requirements.txt`** — only in `requirements-dev.txt` as `-e ../../packages/<name>` for local development.

| Package | Path | QCLAW | Key Exports | Consumers | Deps |
|---------|------|-------|-------------|-----------|------|
| **chetak-models** | `packages/chetak-models/` | Logic | `NormalizedTick` (use `.price` not `.ltp`), `OrderRequest` (Decimal prices), `OrderAck`, `OrderFill` (Decimal fill_price), `Position`, `StrategyConfig`, `IndianMarketCalendar`, `KillSwitchSyncMessage`, `KillSwitchSource`, enums | All services | None |
| **chetak-config-common** | `packages/chetak-config-common/` | Config | `ChetakBaseSettings`, `create_health_router`, `@async_retry()`, `Registry[T]`, `configure_logging()`, `get_logger()`, `trace_span()` | All services | pydantic-settings, structlog |
| **chetak-infra-common** | `packages/chetak-infra-common/` | Adapter | `RedisManager` (multi-DB lazy connections), `KafkaProducerManager` (`.publish()` durable, `.fire_and_forget()` low-latency) | All services | redis, aiokafka |
| **chetak-strategies** | `packages/chetak-strategies/` | Logic | `BaseStrategy`, `Signal` (requires `strategy_id` as first arg), `IndicatorEngine`, position sizing (Kelly, fixed, ATR-based), `STRATEGY_REGISTRY`, 19 builtin strategies: 11 original (VwapReversion, MacdMomentum, SupertrendFollow, StochasticScalper, EMACrossover, MeanReversion, MomentumIntraday, BollingerBreakout, RsiAdxTrend, VwapMomentum, MLSignal) + 8 cash equity (OpeningRangeBreakout, VolumeBreakout, GapAndGo, PivotBounce, MtfConfluence, ObvDivergence, ChartinkMomentum, PairTrading), `SupertrendIndicator`, `RegimeDetector`/`MarketRegime` (regime/), `CorrelationRiskMonitor`/`ConcentrationWarning` (risk/) | brain, arena | chetak-models, numpy |
| **chetak-features** | `packages/chetak-features/` | Logic | `CORE_FEATURES` (18 features), `FeatureComputer`, `FeatureRegistry` | brain (ML), guru | numpy |
| **chetak-risk-common** | `packages/chetak-risk-common/` | Logic | `RiskCheck` (ABC), `RiskContext`, `RiskPipeline`, 4 builtin checks, `RiskPolicy`, `RiskThresholds` | forge, brain | chetak-models |
| **chetak-broker-common** | `packages/chetak-broker-common/` | Logic | `BrokerName`, `BrokerCredentials`, `BrokerHealth`, `CircuitBreaker` | scout | None |
| **chetak-events** | `packages/chetak-events/` | Adapter | `BaseEvent`, `OrderPlacedEvent`, `OrderFilledEvent`, `OrderCancelledEvent`, `OrderRejectedEvent`, `EventPublisher` | forge (gateway.py, fill_tracker.py, order_lifecycle.py) | aiokafka, orjson |
| **chetak-projections** | `packages/chetak-projections/` | Adapter | `BaseProjection`, `EventConsumer`, `PositionView`, `OrderBookView`, `PnLView` | **READY** (activate scribe container to start consuming) | chetak-events, redis, asyncpg |
| **chetak-stubs** | `packages/chetak-stubs/` | Adapter | `tick_service_pb2`, `orchestrator_service_pb2`, gRPC stubs | forge, brain, scout | grpcio, protobuf |
| **chetak-analytics-common** | `packages/chetak-analytics-common/` | Logic | `sharpe_ratio()`, `max_drawdown()`, `profit_factor()`, `win_rate()`, **fill_math**: `realized_pnl()`, `unrealized_pnl()`, `update_avg_price()`, `slippage_bps()`, `weighted_avg_price()` | forge (fill_tracker), brain (position_manager), arena | None |

**Extension Registries** (all using `Registry[T]` from chetak-config-common):

```python
@register_strategy("name")          # New trading strategy
@register_indicator("name")         # New technical indicator
@register_execution_adapter("name") # New broker adapter
@register_risk_check                # New risk check
@register_order_type("name")        # New order type
@register_channel("name")           # New notification channel
```

---

## 9. Configuration Classes

| Class | Service | Env Prefix | Key Fields |
|-------|---------|------------|------------|
| `ChetakBaseSettings` | _(base)_ | - | `postgres_host`, `postgres_port`, `postgres_db`, `postgres_password` (default: `change-me-local`) |
| `BackendConfig` | forge | `BACKEND_` | `database_url`, `redis_url`, `jwt_secret`, `api_port`, `feed_grpc_host`, `otlp_endpoint` |
| `FeedConfig` | scout | `FEED_` | `fyers_app_id`, `kafka_bootstrap`, `redis_url`, `grpc_port`; `FyersCredentials.litemode` (env: `FYERS_LITEMODE`) |
| `EngineConfig` | brain | `ENGINE_` | `redis_url`, `redis_oms_db=5`, `redis_ml_db=4`, `kafka_bootstrap`, `paper_mode`, `indicator_timeframes=["1m","5m","15m"]` |
| `WorkerConfig` | rider | `WORKER_` | `redis_url`, `database_url`, `kafka_bootstrap` |
| `SimulationConfig` | arena | `SIM_` | `database_url`, `redis_url` |

**Redis DB Allocation**:

| DB | Purpose | Used By |
|----|---------|---------|
| 0 | Celery broker/result | rider, guru |
| 1 | Feed ticks | scout |
| 2 | Sessions, engine state | forge (auth), brain |
| 3 | Cache, simulation | forge (cache), arena |
| 4 | ML models | guru (publish), brain (read) |
| 5 | OMS | forge (OMS), sentinel (compliance) |

---

## 10. Cross-Cutting Concerns

### 10.1 Authentication Flow

```
Login (username + password)
  --> bcrypt verify via UserRepository.get_by_username()
  --> Issue JWT access token (short-lived) + refresh token (long-lived)
  --> Store session in Redis DB 2
  --> On each request: verify JWT + check Redis session not revoked
  --> On 401: client calls /auth/refresh with refresh token
  --> On logout: revoke session in Redis DB 2
```

Library: `PyJWT[crypto]` (replaced python-jose). Passwords: bcrypt.

### 10.2 Error Handling

- FastAPI exception handlers return structured JSON: `{"error": str, "detail": str, "code": int}`
- Domain exceptions mapped to HTTP status codes in middleware
- Unhandled exceptions return 500 with correlation ID (no stack trace in prod)

### 10.3 Logging

- **Library**: structlog via `chetak-config-common`
- **Format**: JSON in production, colored console in development
- **Setup**: `configure_logging()` + `get_logger()` from chetak-config-common
- **stdlib compat**: `ProcessorFormatter` bridges stdlib loggers to structlog pipeline
- **Correlation**: Request ID injected via middleware, propagated through async context

### 10.4 Metrics

- **Library**: Prometheus client via chetak-config-common factories
- **Collection**: Each service exposes `/metrics` endpoint
- **Scraping**: watchtower (Prometheus) scrapes all services — rider (9100), guru (9100), scribe (9101), sentinel (9102)
- **Dashboards**: mirror (Grafana) with 5 pre-built dashboards: Overview (10 panels), Order Flow (12), Strategy & Risk (13), Feed Pipeline (11), Workers & Simulation (12)
- **Alerting**: Grafana unified alerting (16 rules provisioned via YAML) routes to Telegram contact point
- **Gotcha**: `oms/metrics.py` re-exports from `business_metrics.py` — never create duplicate metric names

### 10.5 Tracing

- **Library**: OpenTelemetry SDK
- **Export**: OTLP to tracer (Tempo) on port 4317
- **Hot path spans**: `evaluate_tick`, `handle_signal`, `process_fill` in engine.py via `trace_span()`
- **Attribute**: Use `tick.price` not `tick.ltp` in trace attributes (field was renamed)

### 10.6 SEBI Compliance

- **algo_id**: Mandatory on all orders (FK to `algo_registry` table). Validated by `AlgoRegistryValidator` guard
- **OTR monitoring**: Order-to-Trade Ratio must be < 50. Calculated by `OTRCalculator` in sentinel worker
- **Audit trail**: `AuditLogger` in forge records all order events to TimescaleDB
- **Kill switch**: Global and per-strategy emergency halt. `halt_engine()` triggers squareoff callback
- **Compliance reports**: Generated by sentinel worker, dispatched via notification channels

---

## 11. Docker & Build

### 11.1 Build Pipeline

```bash
scripts/build.sh                  # Full build: deps-base + all services
scripts/build.sh --deps-only      # Only rebuild shared deps-base image
scripts/build.sh --no-deps        # Only rebuild service images
```

### 11.2 Image Hierarchy

```
chetak/deps-base:dev              # 11 shared packages pre-installed at /install
  ├── chetak/forge:dev            # Backend/OMS
  ├── chetak/brain:dev            # Strategy Engine
  ├── chetak/scout:dev            # Feed Processor
  ├── chetak/rider:dev            # Worker/Celery
  ├── chetak/guru:dev             # Worker ML (CPU-only PyTorch, 2.2GB)
  ├── chetak/scribe:dev           # Projection Worker
  ├── chetak/sentinel:dev         # Compliance Worker
  ├── chetak/arena:dev            # Simulation
  ├── chetak/visor:dev            # Frontend (nginx)
  └── chetak/messenger:dev        # Telegram Bot (profile: telegram)
```

All Dockerfiles: multi-stage builds, non-root users, Python 3.12-slim, BuildKit cache mounts.

### 11.3 Docker Compose

- **File**: `infrastructure/docker/docker-compose.yml`
- **Project name**: `chetak`
- **Networks**: `chetak-infra`, `chetak-app`, `chetak-edge`
- **15 containers** all verified healthy (2026-02-17)

---

## 12. Testing

| Service | Framework | Count | Command |
|---------|-----------|-------|---------|
| Backend (forge) | pytest | 202 | `cd services/backend && pytest tests/ -v --ignore=tests/integration` |
| Strategy Engine (brain) | pytest | 300 | `cd services/strategy-engine && pytest tests/ -v` |
| Feed Processor (scout) | pytest | 42 | `cd services/feed-processor && pytest tests/ -v` |
| Simulation (arena) | pytest | 25 | `cd services/simulation && pytest tests/ -v` |
| Strategies (shared) | pytest | 92 | `cd packages/chetak-strategies && pytest tests/ -v` |
| Events | pytest | 7 | `cd packages/chetak-events && pytest tests/ -v` |
| Risk Common | pytest | 6 | `cd packages/chetak-risk-common && pytest tests/ -v` |
| Models | pytest | 5 | `cd packages/chetak-models && pytest tests/ -v` |
| Infra Common | pytest | 17 | `cd packages/chetak-infra-common && pytest tests/ -v` |
| Config Common | pytest | 51 | `cd packages/chetak-config-common && pytest tests/ -v` |
| Analytics Common | pytest | 53 | `cd packages/chetak-analytics-common && pytest tests/ -v` |
| Projections | pytest | 15 | `cd packages/chetak-projections && pytest tests/ -v` |
| Frontend (visor) | vitest | 163 | `cd services/frontend && npm test` |
| **Total** | | **1038** | |

**Lint**: `ruff check services/ packages/` | `mypy services/backend/src/`

---

## 13. gRPC & Protobuf

| Proto File | Service | RPCs |
|------------|---------|------|
| `proto/marketdata/v1/tick_service.proto` | TickService | `StreamTicks`, `Subscribe`, `Unsubscribe`, `GetHealth` |
| `proto/orchestrator/v1/orchestrator_service.proto` | OrchestratorService | Control plane RPCs |

- **Stubs**: Generated into `packages/chetak-stubs/src/chetak_stubs/`
- **Codegen**: `python scripts/generate_protos.py` (post-processes `_pb2_grpc.py` for relative imports, excludes `google.*`)
- **Codegen deps**: `scripts/requirements-codegen.txt` (`grpcio-tools>=1.68.0,<1.69`) — NOT in runtime requirements
- **Runtime deps**: `grpcio>=1.68.0,<1.69` + `protobuf>=5.29.0,<6`
- **Import**: `from chetak_stubs.marketdata.v1 import tick_service_pb2`

---

## 14. Event Sourcing Status

> `chetak-events` is **INTEGRATED** into the live order path. `chetak-projections` (CQRS read side) is **READY** — activate via `docker compose -f infrastructure/docker/docker-compose.yml up -d scribe`. First start replays all historical Kafka events (`auto_offset_reset="earliest"`).

| Component | Status | Notes |
|-----------|--------|-------|
| `chetak-events` package | **INTEGRATED** | Imported by gateway.py, fill_tracker.py, order_lifecycle.py. Events: OrderPlacedEvent, OrderFilledEvent, OrderCancelledEvent, OrderRejectedEvent |
| `chetak-projections` package | **READY** | `BaseProjection`, `EventConsumer`, `OrderBookView`, `PositionView`, `PnLView` — activate scribe to start consuming |
| `projection_worker.py` | READY (metrics :9101), activate via `docker compose up -d scribe` | Kafka consumer configured for `trading.events.orders` + `trading.events.positions`; depends on forge-init for DB migrations; `auto_offset_reset="earliest"` |
| Current write path | **Active** | Redis pub/sub (brain --> forge) + direct DB (forge --> vault) + fire-and-forget EventPublisher (forge --> Kafka) |
| Current read path | **Active** | Redis (cache) + TimescaleDB (persistent) |
| Kafka `order-events` topic | Active | Used by OMS code (OrderLifecycle EventBus) |
| Kafka `market-data.ticks` topic | Active | Used by feed processor |
| Kafka `trading.events.orders` | **Active (write)** | Written by EventPublisher; projection consumer not yet reading |
| Kafka `trading.events.positions` | **Active (write)** | Written by EventPublisher (fill events); projection consumer not yet reading |

---

## 15. Key Gotchas

| Area | Gotcha | Mitigation |
|------|--------|------------|
| NormalizedTick | Field is `price`, not `ltp` | Use `tick.price` everywhere |
| Shared packages | Must NOT be in service `requirements.txt` | Pre-installed in deps-base; use `requirements-dev.txt` for local dev |
| Metric names | `oms/metrics.py` re-exports from `business_metrics.py` | Never create duplicate Prometheus metric names |
| conftest.py | `tests/conftest.py` imports `src.main`, triggering all OMS imports | New test files inherit all fixtures |
| Python 3.12 | `get_type_hints()` with `X \| None` returns `types.UnionType` | Handle both `typing.Union` and `types.UnionType` |
| nginx.conf | `services/frontend/nginx.conf` has baked-in `proxy_pass` hostnames | Rebuild visor image after hostname changes |
| Monitoring | 5 files in `monitoring/` contain Docker hostnames | Check all when renaming services |
| Tempo | `monitoring/tempo/tempo-config.yml` has Prometheus remote_write URL | Easy to miss in hostname sweeps |
| Signal class | Requires `strategy_id` as first positional arg | Always pass strategy_id |
| Sandbox | `_restricted_builtins()` must set `__import__` AFTER removal loop | Order matters |
| gRPC reconnect | `GrpcTickConsumer` uses `_reconnect_event` | Soft reconnect on symbol change |
| eod_manager.py | DELETED — do not recreate | Use `positions/eod_handler.py` instead |
| Per-service generated/ | DELETED — do not recreate | Use `packages/chetak-stubs/` |
| hookify plugin | DISABLED (caused Read hook errors) | Use custom hooks in settings.json |
| CI requirements | Path is `services/backend/requirements/base.txt` | Not root-level `requirements.txt` |
| gRPC codegen | `generate_protos.py` post-processes for relative imports | Use `grpcio-tools>=1.68.0,<1.69` |
