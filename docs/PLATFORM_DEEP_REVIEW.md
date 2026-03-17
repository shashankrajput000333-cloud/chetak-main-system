# Chetak Trading Platform — Comprehensive Deep Review Document

> **Purpose**: Self-contained reference for deep platform review. Covers every workflow, data flow, pipeline, architecture layer, feature wiring, and system philosophy.
> **Generated**: 2026-03-16 | **Platform version**: v2.4.0 | **Test baseline**: ~3,200 across 18 suites
> **Scope**: Complete end-to-end trace of an automated Indian equity + options trading platform

---

## Table of Contents

1. [System Philosophy & Design Principles](#1-system-philosophy--design-principles)
2. [High-Level Architecture (HLD)](#2-high-level-architecture-hld)
3. [Low-Level Design (LLD) — Per-Service Deep Dive](#3-low-level-design-lld--per-service-deep-dive)
4. [Tick-by-Tick Flow — Complete Trace](#4-tick-by-tick-flow--complete-trace)
5. [Signal-to-Order Flow — Complete Trace](#5-signal-to-order-flow--complete-trace)
6. [Order-to-Fill Flow — Complete Trace](#6-order-to-fill-flow--complete-trace)
7. [Daily Lifecycle — 6-Phase State Machine](#7-daily-lifecycle--6-phase-state-machine)
8. [All Data Pipelines](#8-all-data-pipelines)
9. [API & Frontend Data Flows](#9-api--frontend-data-flows)
10. [Risk Management & Kill Switch Architecture](#10-risk-management--kill-switch-architecture)
11. [Operational Feasibility](#11-operational-feasibility)
12. [Functional Feasibility & Known Gaps](#12-functional-feasibility--known-gaps)
13. [Deep Audit Findings (2026-03-17)](#13-deep-audit-findings-2026-03-17)
14. [External Audits Cross-Reference (2026-03-17)](#14-external-audits-cross-reference-2026-03-17)
- [Appendix A: Redis DB Allocation](#appendix-a-redis-db-allocation)
- [Appendix B: Kafka Topics](#appendix-b-kafka-topics)
- [Appendix C: TimescaleDB Schema](#appendix-c-timescaledb-schema)
- [Appendix D: Celery Beat Schedule](#appendix-d-celery-beat-schedule)
- [Appendix E: Redis Pub/Sub Channels](#appendix-e-redis-pubsub-channels)
- [Appendix F: Serialization Formats](#appendix-f-serialization-formats)
- [Appendix G: Prometheus Metrics & Grafana Alerts](#appendix-g-prometheus-metrics--grafana-alerts)
- [Appendix H: Strategy Registry](#appendix-h-strategy-registry)

---

## 1. System Philosophy & Design Principles

### 1.1 QCLAW Architecture (Quantitative Command-Logic-Adapter-Worker)

Every service in the platform follows the **QCLAW** layered architecture — a trading-specific variant of Clean Architecture:

```
┌───────────────────────────────────────────────────────┐
│  Q-Command   │ Market Interface                       │
│              │ API endpoints, gRPC handlers, FIX gate │
├──────────────┼───────────────────────────────────────-─┤
│  Q-Logic     │ Alpha Generation & Risk                │
│              │ Pure functions, algo_id validation      │
│              │ ZERO infra imports (no asyncpg, redis,  │
│              │ aiokafka, grpc, httpx, broker SDKs)     │
├──────────────┼────────────────────────────────────────-┤
│  Q-Adapter   │ Connectivity                           │
│              │ EventPublisher, Redis, TimescaleDB      │
├──────────────┼────────────────────────────────────────-┤
│  Q-Worker    │ Projections & Compliance               │
│              │ EventConsumer, OTRCalculator            │
└───────────────────────────────────────────────────────┘
```

**Critical Rule**: The Q-Logic layer must have ZERO imports from infrastructure libraries. This is enforced by a pre-commit hook that blocks `asyncpg`, `redis`, `aiokafka`, `grpc`, `httpx`, or broker SDK imports in Logic-layer files (`oms/`, `strategies/`).

**Why QCLAW matters for review**: Every module can be classified into one of these layers. Logic-layer code can be unit-tested without mocks. Adapter-layer code is the integration surface. Command-layer code is thin (max 15 lines of business logic per API handler).

### 1.2 Conservative-by-Default Principle

The platform uses a **multiplicative penalty model** where multiple independent safety checks each reduce position size. This is deliberately conservative:

- **Min-of-3 sizing**: Position quantity is the minimum of Kelly, volatility-scaled, and drawdown-braked values
- **Multiplicative penalties**: ML penalty × regime penalty × correlation penalty — each < 1.0 shrinks the final quantity. Combined penalty cannot exceed 1.0 (no single signal can amplify)
- **Floor-of-1**: After all penalties, `max(1, int(qty * combined_penalty))` ensures at least 1 share can be traded (prevents total paralysis for small accounts where half-Kelly rounds to 0)
- **Fail-closed guards**: Kill switch, margin check, and algo_id validation all block orders on error. Only DailyLossGuard fails open (because missing data shouldn't prevent trading)

### 1.3 Fail-Open vs Fail-Closed Decision Matrix

| Scenario | Behavior | Rationale |
|----------|----------|-----------|
| Kill switch state unknown | **Fail-CLOSED** (block all orders) | Safety: unknown state = assume danger |
| Algo_id validation DB error | **Fail-CLOSED** (reject order) | SEBI compliance: can't verify = can't trade |
| Margin check error | **Fail-CLOSED** (reject order) | Capital protection: unknown margin = block |
| Daily loss data missing from Redis | **Fail-OPEN** (allow order) | Missing Redis data shouldn't halt trading |
| ML drift/anomaly detector not warmed up | **Fail-OPEN** (ml_penalty = 1.0) | Missing ML = no penalty, not a block |
| Broker rate limit check error | **Fail-CLOSED** (reject order) | Unknown rate = assume at limit |

### 1.4 Event Sourcing + CQRS

The platform implements event sourcing and CQRS:

- **Write path**: All state changes → Kafka topics (`order-events`, `trading.events.orders`, `trading.events.positions`)
- **Read path**: Redis projections (real-time dashboards) + TimescaleDB projections (historical queries)
- **Source of truth**: Kafka (`chetak-events`). The database is a projection, not the source of truth
- **Outbox pattern**: Fills are written to DB + outbox rows atomically. A periodic sweep (10s) re-publishes any outbox rows whose live publish failed. Guarantees at-least-once delivery

**CQRS activation**: The Scribe container (`worker-projection`) replays Kafka events into read-optimized projections. Activate via `docker compose up -d scribe`. First start replays all historical events (`auto_offset_reset="earliest"`).

### 1.5 Defense-in-Depth (3 Independent Safety Layers)

Orders pass through 3 independent risk layers before reaching the broker:

```
Layer 1: Engine PreTradeValidator  (6 checks, <0.1ms, in-process)
Layer 2: Engine RealtimeMonitor    (per-tick portfolio monitoring)
Layer 3: OMS GuardPipeline         (10 guards, 1-10ms, cross-process)
```

Each layer can independently reject an order. Layers are in different processes (engine vs OMS), so a crash in one doesn't disable the other. The OMS kill switch provides a final hardware-level emergency stop.

### 1.6 SEBI Compliance Framework

Indian market regulations mandate:

- **`algo_id` on every order**: Registered with SEBI. Stamped via `_stamp_algo_id()` in engine's `signal_service.py` and validated by `AlgoIdAdapter` in OMS. Stored in `metadata` JSONB column (no `algo_id` column on `orders` table)
- **OTR < 50**: Order-to-Trade Ratio must stay below 50. Monitored by Sentinel container in rolling 1-second windows. Alert at 40 (80% threshold)
- **Audit trail**: Every order state transition persisted to `order_state_log` table + `order-events` Kafka topic + `audit-events` Kafka topic
- **MIS squareoff by 15:20 IST**: All intraday (MIS) positions must be closed before market close. Engine's `_eod()` phase at 15:15 triggers cancel-all + squareoff

### 1.7 Registry Pattern for Extensibility

The platform uses a `Registry[T]` generic pattern from `chetak-config-common` for all extension points:

```python
@register_strategy("name")           # New trading strategy
@register_indicator("name")          # New technical indicator
@register_execution_adapter("name")  # New broker adapter
@register_risk_check                 # New risk check
@register_order_type("name")         # New order type
@register_channel("name")            # New notification channel
```

New strategies are auto-discovered when imported in `builtin/__init__.py`. The registry is a simple `dict[str, type]` — no magic, no reflection.

### 1.8 Indian Market Constraints

| Constraint | Value | Impact on System |
|-----------|-------|------------------|
| Timezone | IST (UTC+5:30), no DST | All Celery Beat schedules use fixed IST |
| Trading hours | 09:15–15:30 IST (continuous) | DailyOrchestrator phases timed to these |
| Pre-open auction | 09:00–09:08 IST | Pre-open phase in orchestrator |
| MIS squareoff | 15:15–15:20 IST | EOD phase triggers at 15:15 |
| Settlement | T+1 (since Jan 2023) | EOD settlement task at 15:35 |
| Circuit limits | ±2%, ±5%, ±10%, ±20% | CircuitLimitCheck in `chetak-risk-common` |
| Tick size | ₹0.05 for equities | Prices stored as BIGINT paisa in DB |
| Lot sizes | NIFTY=25, BANKNIFTY=15, stocks vary | LotSizeCheck validates before order |
| NSE holidays | ~14/year (includes lunar calendar) | `exchange_calendars` XNSE library, lazy singleton |

---

## 2. High-Level Architecture (HLD)

### 2.1 Service Topology (12 Pods)

```
┌─────────────────────────────────────────────────────────────────────┐
│                          CHETAK PLATFORM                            │
│                                                                     │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐         Infrastructure     │
│  │  vault  │  │  pulse  │  │  herald │         (chetak-infra net)  │
│  │ TSDB    │  │ Redis   │  │ Kafka   │                             │
│  │ :5432   │  │ :6379   │  │ :9092   │                             │
│  └────┬────┘  └────┬────┘  └────┬────┘                             │
│       │            │            │                                   │
│  ─────┼────────────┼────────────┼───────────── chetak-app net ──── │
│       │            │            │                                   │
│  ┌────┴────┐  ┌────┴────┐  ┌───┴─────┐  ┌──────────┐              │
│  │  scout  │─►│  brain  │─►│  forge  │  │  arena   │  Services    │
│  │ Feed    │  │ Engine  │  │ OMS+API │  │ Backtest │              │
│  │ :8001   │  │ :8002   │  │ :8000   │  │ :8003    │              │
│  │ :50051  │  │         │  │         │  │          │              │
│  └─────────┘  └─────────┘  └─────────┘  └──────────┘              │
│                                                                     │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌──────────┐              │
│  │  rider  │  │  guru   │  │  scribe │  │ sentinel │  Workers     │
│  │ Celery  │  │ ML      │  │ Project.│  │ OTR      │              │
│  │ :9100   │  │         │  │ :9101   │  │ :9102    │              │
│  └─────────┘  └─────────┘  └─────────┘  └──────────┘              │
│                                                                     │
│  ─────────────────────────────────────────── chetak-edge net ────  │
│                                                                     │
│  ┌─────────┐  ┌──────────┐  ┌─────────┐                           │
│  │  visor  │  │watchtower│  │  mirror │  Frontend + Monitoring     │
│  │ React   │  │Prometheus│  │ Grafana │                            │
│  │ :3000   │  │ :9090    │  │ :3001   │                            │
│  └─────────┘  └──────────┘  └─────────┘                            │
└─────────────────────────────────────────────────────────────────────┘

Data Flow (primary path):
  Broker WS → scout (gRPC) → brain → Redis orders:new → forge → Broker REST
  Broker fill → forge → Redis orders:fill → brain → Redis trade_log:persist → rider → DB
```

### 2.2 Pod Reference Table

| Pod | Service | Codename | Port | Framework | CPU/Mem |
|-----|---------|----------|------|-----------|---------|
| 1 | TimescaleDB 2.17.2 | **vault** | 5432 | PostgreSQL 16 | 2.0/4G |
| 2 | Redis 7.2 | **pulse** | 6379 | Redis AOF | 1.0/1G |
| 3 | Kafka 3.6 (KRaft) | **herald** | 9092 | Confluent | 2.0/4G |
| 4 | Feed Processor | **scout** | 8001, 50051 | FastAPI + gRPC | 3.0/4G |
| 5 | Backend/OMS | **forge** | 8000 | FastAPI | 2.0/2G |
| 6 | Strategy Engine | **brain** | 8002 | Standalone | 2.0/2G |
| 7a | Worker/Celery+Beat | **rider** | 9100 | Celery 5.4 | 2.0/2G |
| 7b | Worker ML | **guru** | — | Celery (ml_training) | 2.0/4G |
| 7c | Projection | **scribe** | 9101 | Kafka consumer | 1.0/1G |
| 7d | Compliance | **sentinel** | 9102 | asyncio loop | 0.5/512M |
| 8 | Simulation | **arena** | 8003 | FastAPI | 2.0/2G |
| 9 | Frontend | **visor** | 3000 | React 19 + nginx | 0.5/512M |
| 10a | Prometheus | **watchtower** | 9090 | Prometheus | 0.5/1G |
| 10b | Grafana | **mirror** | 3001 | Grafana 10.3 | 0.5/512M |
| 11 | Telegram Bot | **messenger** | — | python-telegram-bot | 0.5/256M |
| 12 | Monitor | **hawkeye** | — | Standalone | 0.5/256M |

**Monitoring-full profile** adds: Loki (chronicle), Promtail (tracker), Tempo (tracer), Flower, Celery Exporter.

### 2.3 Docker Networks

| Network | Purpose | Members |
|---------|---------|---------|
| `chetak-infra` | DB, cache, message bus | vault, pulse, herald + all services |
| `chetak-app` | Inter-service communication | scout, forge, brain, rider, guru, arena |
| `chetak-edge` | Frontend + monitoring | visor, watchtower, mirror, forge (API) |

### 2.4 Shared Packages (11 packages)

All packages are pre-installed in `chetak/deps-base:dev` Docker image at `/install` prefix:

| Package | Purpose | Layer |
|---------|---------|-------|
| `chetak-models` | Shared DTOs: NormalizedTick, OrderRequest, Signal, KillSwitchState | Q-Logic |
| `chetak-config-common` | @async_retry, Registry[T], EngineConfig, tracing | Q-Adapter |
| `chetak-infra-common` | RedisManager (multi-DB), KafkaProducerManager, InstrumentSync | Q-Adapter |
| `chetak-strategies` | BaseStrategy, IndicatorEngine, 23 strategies, regime detection | Q-Logic |
| `chetak-events` | EventPublisher (durable Kafka publish), event schemas | Q-Adapter |
| `chetak-analytics-common` | fill_math (realized_pnl, unrealized_pnl, slippage_bps) | Q-Logic |
| `chetak-risk-common` | DuplicateOrderCheck, LotSizeCheck, CircuitLimitCheck, RiskContext | Q-Logic |
| `chetak-projections` | CQRS projection consumer, event replay | Q-Worker |
| `chetak-features` | Feature engineering (tsfresh integration) | Q-Logic |
| `chetak-broker-common` | Broker connection base classes | Q-Adapter |
| `chetak-ml-common` | ML model serving, drift/anomaly protocols | Q-Logic |

### 2.5 Inter-Service Communication Patterns

| Pattern | Used For | Latency |
|---------|----------|---------|
| **gRPC streaming** | Scout → Brain tick delivery | <200μs |
| **Redis pub/sub** | Orders:new/ack/fill, kill switch, config reload | <1ms |
| **Redis Streams** | Fill persistence (at-least-once), order transport (opt-in) | <1ms |
| **Kafka** | Event sourcing, tick persistence, audit trail | <10ms |
| **HTTP REST** | Frontend → Forge API, inter-service proxies | <50ms |
| **WebSocket** | Forge → Visor real-time updates | <5ms |

---

## 3. Low-Level Design (LLD) — Per-Service Deep Dive

### 3.1 Feed Processor (scout) — Pod 4

**Role**: Connects to broker WebSocket SDKs, normalizes ticks, validates data quality, and dispatches to 3 tiers (gRPC, Redis, Kafka).

**Module Structure**:
```
services/feed-processor/src/
├── broker_adapters/           # 4 broker connections
│   ├── base.py                # BaseBrokerAdapter (thread→async bridge, staleness watchdog)
│   ├── fyers_adapter.py       # Fyers SDK WebSocket + REST
│   ├── fyers_auth.py          # 6-step TOTP auto-login
│   ├── zerodha_adapter.py     # KiteTicker WebSocket
│   ├── upstox_adapter.py      # Upstox protobuf feed
│   ├── upstox_auth.py         # 5-step Cloudflare bypass login
│   └── shoonya_adapter.py     # NorenApi WebSocket
├── processing/
│   ├── processor.py           # OptimizedFeedProcessor (5 validation checks)
│   ├── dispatcher.py          # TieredDispatcher (gRPC + Redis + Kafka fan-out)
│   ├── deviation_thresholds.py # 22-row asset class threshold matrix
│   └── instrument_metadata_cache.py  # O(1) Redis DB 3 lookup
├── grpc/
│   └── grpc_service.py        # TickServicer.broadcast_tick() → brain
├── connection_manager.py      # Multi-broker lifecycle
├── quote_validator.py         # 30s broker REST polling for correction ticks
└── main.py                    # FastAPI + gRPC startup
```

**Tick Validation Pipeline (processor.py)**:
1. **Positive price**: `tick.price > 0`
2. **Non-negative volume**: `tick.volume >= 0`
3. **Timestamp freshness**: `|tick.timestamp - now| < 5 seconds`
4. **Bid ≤ Ask**: `tick.bid <= tick.ask` (when available)
5. **Price deviation**: `|price - last_price| / last_price < threshold%` (threshold varies by asset class, scaled by regime multiplier)

**Dual-Anchor Validation**: Price checked against both last_tick (standard deviation threshold) and prev_close (2× threshold for overnight gaps).

**Dispatch Tiers (dispatcher.py)**:
```
Validated tick → TieredDispatcher.dispatch(tick)
  ├── Tier 1 (gRPC):   NormalizedTick → TickServicer.broadcast_tick()     [<200μs, critical]
  ├── Tier 2 (Redis):   Batched every 5ms/50 items → XADD tick:{symbol}   [40-byte BinaryTickCodec]
  └── Tier 3 (Kafka):   Queued → market-data.ticks topic                  [LZ4 compression]
```

Each tier has an independent circuit breaker (Redis: 5 failures/30s recovery; Kafka: 10 failures/60s recovery). Tier 1 (gRPC) has no circuit breaker — it's the critical path.

**Broker Adapters**:
| Broker | Auto-Login | Symbol Format | Max Symbols | Tick Fields |
|--------|-----------|---------------|-------------|-------------|
| Fyers | 6-step TOTP | `NSE:RELIANCE-EQ` | 5,000 | ltp, vol, bid, ask, oi |
| Zerodha | Manual OAuth only | `256265` (instrument_token) | 3,000 | ltp, vol, bid, ask, oi |
| Upstox | 5-step TOTP (curl_cffi) | `NSE_EQ|RELIANCE` | 5,000 | ltp, vol, bid, ask |
| Shoonya | Built-in TOTP | `NSE|RELIANCE-EQ` | 200 | ltp, vol, oi |

### 3.2 Strategy Engine (brain) — Pod 6

**Role**: Consumes ticks via gRPC, runs indicator computation + regime detection + ML safety + strategy evaluation, produces order signals.

**Module Structure** (5 services decomposition):
```
services/strategy-engine/src/
├── engine.py                  # Facade (~480 lines): startup, tick loop, shutdown
├── main.py                    # Entry point: config, tracing, 15-step startup
├── services/
│   ├── tick_evaluation.py     # Tick loop: regime → ML → correlation → strategy
│   ├── signal_service.py      # Signal → order: sizing, algo_id, penalties
│   ├── fill_processing.py     # Fill loop, DLQ, PnL recording
│   ├── strategy_lifecycle.py  # Deploy/undeploy strategies
│   └── position_recovery.py   # Redis snapshot restore on boot
├── lifecycle/
│   ├── daily_orchestrator.py  # 6-phase daily lifecycle (733 lines)
│   ├── warmup.py              # Historical candle replay for indicators
│   ├── health_monitor.py      # OMS heartbeat + connectivity checks
│   ├── strategy_scheduler.py  # Scheduled strategy enable/disable
│   └── ab_tester.py           # Strategy A/B testing framework
├── communication/             # Q-Adapter layer
│   ├── order_publisher.py     # Redis pub/sub orders:new + paper fills
│   ├── order_transport.py     # Pub/sub vs Streams abstraction
│   ├── kill_switch_sync.py    # Bidirectional kill switch (Redis)
│   ├── grpc_tick_consumer.py  # gRPC TickService client
│   ├── kafka_producer.py      # Kafka signals + risk events
│   └── ml_state_publisher.py  # ML state → Redis publisher
├── ml/
│   ├── model_server.py        # Champion/challenger inference
│   ├── drift_monitor.py       # PSI-based feature drift
│   └── accuracy_tracker.py    # ML prediction accuracy
├── positions/
│   ├── adaptive_sizer.py      # Half-Kelly + vol + drawdown brake
│   ├── position_manager.py    # Position state + Decimal PnL
│   ├── trailing_stop.py       # Trailing stop-loss management
│   └── exit_manager.py        # Exit signal coordination
├── risk/
│   ├── pre_trade_validator.py # Layer 1: 6 inline checks (<0.1ms)
│   ├── realtime_monitor.py    # Layer 2: per-tick portfolio monitoring
│   └── anomaly_detector.py    # Per-symbol self-tuning Mahalanobis
└── analytics/
    ├── performance_store.py   # Redis-backed daily PnL persistence
    ├── performance_tracker.py # In-memory PnL/win-rate tracking
    ├── trade_journal.py       # Trade logging for analysis
    └── strategy_allocator.py  # Half-Kelly allocation (pure Q-Logic)
```

**Engine Startup Sequence** (`main.py:_run()`, 15 steps):
1. Load config (`EngineConfig` from env)
2. Start health HTTP server (:8002)
3. Create engine + configure health endpoints
4. Kill switch sync listener (bidirectional OMS ↔ Engine)
5. Restore performance from Redis DB 2
6. Start Kafka event producer
7. Start control plane gRPC server (:50061)
8. Load strategies from DB (`_load_strategies_from_db`)
9. Load risk policies from DB
10. Catch-up backfill from broker (today's missed candles)
11. Warmup strategies with historical data (200 candles from `ohlcv_1m`)
12. Load previous-day OHLC for daily-data strategies
13. Start gRPC tick consumer from scout (:50051)
14. Start config hot-reload listener (`config:strategy_updated` Redis)
15. Start DailyOrchestrator → enter `engine.run()` (main tick loop)

### 3.3 Backend/OMS (forge) — Pod 5

**Role**: REST API server + Order Management System. Receives orders from brain via Redis, validates through 10-guard pipeline, routes to broker, processes fills.

**Module Structure**:
```
services/backend/src/
├── main.py                     # FastAPI lifespan: OMS wiring, Redis listeners, WS relay
├── api/v1/
│   ├── router.py               # Mounts 24 endpoint modules
│   └── endpoints/              # 24 .py files, ~119 total endpoints
├── oms/
│   ├── gateway.py              # LocalOMSGateway (thin facade → 3 SRP services)
│   ├── services/
│   │   ├── order_submission.py # Guards + routing (OrderSubmissionService)
│   │   ├── order_fill.py       # Fill processing (OrderFillService)
│   │   └── order_reconciliation.py # Cancel + kill switch (OrderReconciliationService)
│   ├── guards/
│   │   ├── protocol.py         # OrderGuard Protocol + GuardPipeline
│   │   ├── adapters.py         # 10 guard adapter implementations
│   │   ├── kill_switch.py      # KillSwitch state machine
│   │   ├── risk_layer3.py      # Daily limits, duplicates, lot size
│   │   ├── broker_rate_limiter.py # Token-bucket per broker
│   │   ├── daily_loss_guard.py # Reads engine:daily_pnl from Redis
│   │   └── margin_simulator.py # Segment×product-type margin check
│   ├── lifecycle/
│   │   ├── order_lifecycle.py  # State machine + DB/Kafka/Redis publish
│   │   ├── fill_tracker.py     # Fill recording, dedup, quality, outbox
│   │   ├── order_router.py     # Broker adapter dispatcher
│   │   └── outbox_publisher.py # At-least-once sweep (10s)
│   ├── execution/adapters/     # 4 broker adapters (Fyers, Zerodha, Upstox, Shoonya)
│   └── adapters/
│       ├── redis_order_subscriber.py  # Pub/sub consumer
│       └── stream_order_subscriber.py # Redis Streams consumer
├── repositories/               # 14 ABC → PostgreSQL implementations
└── core/
    ├── audit.py                # Kafka audit-events publisher
    └── security.py             # JWT, RBAC, PIN challenge
```

**Guard Pipeline (10 guards, priority-ordered)**:

| # | Guard | Priority | Behavior | Latency |
|---|-------|----------|----------|---------|
| 1 | KillSwitchAdapter | 1 | Fail-CLOSED (block ALL if triggered) | O(1) |
| 2 | AlgoIdAdapter | 5 | SEBI algo_id validation (60s cache) | <1ms |
| 3 | IdempotencyAdapter | 10 | 15min TTL dedup by key | O(1) |
| 4 | RiskLayer3Adapter | 20 | Daily limits, duplicates, lot size, circuit (chetak-risk-common) | <1ms |
| 5 | RiskPipelineAdapter | 25 | Position concentration (chetak-risk-common) | <1ms |
| 6 | QuantityAdapter | 30 | quantity > 0 | O(1) |
| 7 | WashTradeAdapter | 35 | Same symbol opposite side within TTL | O(1) |
| 8 | BrokerRateLimitAdapter | 40 | Token-bucket (fyers 8/s, zerodha 3/s) | O(1) |
| 9 | DailyLossAdapter | 45 | Reads `engine:daily_pnl` — Fail-OPEN on missing | <1ms |
| 10 | MarginAdapter | 50 | Segment×product-type — Fail-CLOSED | <1ms |

All guards implement the `OrderGuard` Protocol: `name`, `priority`, `async check(request, ctx) → OrderAck | None`. Returns `None` to pass, `OrderAck` rejection to block. Short-circuits on first rejection. Exception in any guard → fail-closed rejection.

**Order State Machine (valid transitions)**:
```
NEW → {SUBMITTED, REJECTED, PARTIAL, FILLED}
SUBMITTED → {PARTIAL, FILLED, CANCELLED, REJECTED}
PARTIAL → {FILLED, CANCELLED, REJECTED}
```

### 3.4 Worker (rider/guru/scribe/sentinel) — Pod 7

**Role**: Background processing. 4 containers with different roles:

| Container | What It Runs | Queue(s) | Notes |
|-----------|-------------|----------|-------|
| `chetak-rider` | Celery worker + Beat + HistoricalWriter daemon | default, data, orders, notifications, simulation, compliance | Beat requires `-B` flag |
| `chetak-guru` | Celery worker (ML only) | ml_training | GPU-heavy tasks isolated |
| `chetak-scribe` | Kafka projection consumer (NOT Celery) | n/a | Standalone asyncio, `projection_main.py` |
| `chetak-sentinel` | OTR compliance loop (NOT Celery) | n/a | Standalone asyncio, `compliance_main.py` |

**HistoricalWriter** (daemon thread in rider):
- Separate asyncio event loop consuming Kafka `market-data.ticks`
- Bulk insert via `asyncpg.copy_records_to_table()` (5K batch)
- Consumer group `historical-writer-group` (independent from scribe)
- Enabled by `HISTORICAL_WRITER_ENABLED=true` env var

**Task routing across 7 queues**:
```
celery      → maintenance tasks (health check, compression, cleanup)
data        → OHLCV aggregation, reconciliation, persistence, bhavcopy, sentiment
orders      → order/fill reconciliation, position sync, EOD settlement
ml_training → ML training, autonomous pipeline, daily learning, HMM
simulation  → backtesting, autopilot strategy rotation
compliance  → VaR monitor, OTR checks, compliance reports
notifications → Telegram, email, EOD summary, daily narrative
```

### 3.5 Simulation (arena) — Pod 8

**Role**: Backtesting and walk-forward validation. 4 backtest engines:

| Engine | Purpose | Key Feature |
|--------|---------|-------------|
| Vectorized | Fast single-strategy backtest | numpy vectorized, no tick-by-tick |
| Portfolio | Multi-strategy portfolio backtest | Rebalancing, correlation, Sharpe optimization |
| Stress | Historical stress scenarios | 2008 crisis, COVID, flash crash replay |
| ML | ML model backtesting | Feature pipeline + model inference |

**Walk-Forward Validation**: Expanding window with anchored start. Tests model stability across time. Results stored in `walk_forward_results` table.

### 3.6 Frontend (visor) — Pod 9

**Role**: React 19 SPA served via nginx reverse proxy.

**Tech stack**: React 19 + TypeScript 5 + Vite 6 + Tailwind CSS v4 + shadcn/ui (25+ components) + Zustand 5 + TanStack Query 5 + recharts + lightweight-charts v5 + react-grid-layout v2 + motion

**18 pages**: Dashboard, Market Pulse, Strategies, Orders, Positions, Trade Journal, Risk, Intelligence Center, ML Dashboard, Options, Backtest, Reports, Settings, Admin, Alerts, Login, Command Palette (Ctrl+K), Debug

**9 Zustand stores**: auth, trading, strategy, market, connection, risk, analytics, options, reporting

**Widget system**: Registry pattern (`widget-registry.ts`) + layout persistence (`useLayoutPersist.ts`). Wiring is two steps: (1) register with lazy import, (2) add widget ID to at least one layout.

**Real-time data flow**: Redis ticks (DB 1) → forge tick-relay → WebSocket → visor components. Tick relay subscribes to `ticks:*` pattern on Redis and broadcasts to connected WebSocket clients.

### 3.7 Supporting Services

**Telegram Bot (messenger)**: python-telegram-bot library. Receives EOD summaries, risk alerts, fill notifications. Commands: `/status`, `/kill`, `/resume`, `/pnl`.

**Monitor (hawkeye)**: Standalone monitoring service. Checks container health, endpoint availability, data freshness.

**Monitoring Stack**: Prometheus (watchtower) scrapes all services → Grafana (mirror) dashboards + 16 alert rules → Telegram contact point. Optional: Loki (chronicle) for log aggregation, Tempo (tracer) for distributed traces.

---

## 4. Tick-by-Tick Flow — Complete Trace

This is the **primary real-time pipeline**, traced function-by-function:

```
Step 1: BROKER SDK CALLBACK (thread)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/feed-processor/src/broker_adapters/base.py
  Method: BaseBrokerAdapter._bridge_tick()

  Broker WebSocket SDK delivers tick on a background thread.
  _bridge_tick() uses asyncio.call_soon_threadsafe() to move from
  thread → async event loop. Creates NormalizedTick with 8 metadata
  fields (instrument_type, lot_size, tick_size, upper_circuit,
  lower_circuit, prev_close, delivery_pct, sector).

  Tick staleness watchdog runs every 15s, checks 60s threshold.
  If no ticks received, calls _force_reconnect() which tears down
  SDK singleton and re-initializes.

Step 2: CONNECTION MANAGER → PROCESSOR
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/feed-processor/src/connection_manager.py

  BrokerConnectionManager maintains a tick queue. Ticks flow
  from broker adapter → queue → OptimizedFeedProcessor.

Step 3: FEED PROCESSOR VALIDATION (5 checks)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/feed-processor/src/processing/processor.py
  Method: OptimizedFeedProcessor.run()

  For each tick:
    ├── Check 1: price > 0
    ├── Check 2: volume >= 0
    ├── Check 3: |timestamp - now| < 5s
    ├── Check 4: bid <= ask (if available)
    └── Check 5: price_deviation < threshold%
        • Threshold from deviation_thresholds.py (22-row matrix)
        • Scaled by regime_multiplier (1.0–2.0× in high-vol/crisis)
        • Dual-anchor: vs last_tick AND vs prev_close (2× threshold)

  Sequence gap detection (per-symbol, LRU eviction).
  Enrichment from InstrumentMetadataCache (Redis DB 3).

Step 4: TIERED DISPATCH (3 concurrent paths)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/feed-processor/src/processing/dispatcher.py
  Method: TieredDispatcher.dispatch(tick)

  Path A (gRPC, <200μs):
    → TickServicer.broadcast_tick(tick)
    → brain GrpcTickConsumer receives on :50051
    → No circuit breaker (critical path)

  Path B (Redis, <500μs):
    → BinaryTickCodec encodes (40 bytes per tick)
    → XADD tick:{symbol} with maxlen=10K
    → Batched every 5ms or 50 items
    → Circuit breaker: 5 failures / 30s recovery

  Path C (Kafka, <10ms):
    → orjson serialize → market-data.ticks topic
    → LZ4 compression, key=symbol (deterministic partitioning)
    → Circuit breaker: 10 failures / 60s recovery

Step 5: BRAIN TICK QUEUE + LOAD SHEDDING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/strategy-engine/src/services/tick_evaluation.py
  Method: TickEvaluationService.run()

  Main tick loop:
    while not shutdown:
      tick = await tick_queue.get(timeout=1.0)

      # Load shedding: if queue > 100, drain to 10 (keep newest)
      if tick_queue.qsize() > 100:
          while tick_queue.qsize() > 10:
              tick_queue.get_nowait()  # discard oldest

      # Portfolio-level checks (every tick)
      kill_switch.heartbeat()
      realtime_monitor.check_portfolio()
      _publish_daily_pnl()  # throttled to every 5s → Redis engine:daily_pnl

      # Per-tick evaluation
      await _evaluate_tick(tick)

Step 6: TICK EVALUATION (per-tick, all strategies)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/strategy-engine/src/services/tick_evaluation.py
  Method: TickEvaluationService._evaluate_tick(tick)

  Each step wrapped in independent try/except (error isolation):

  1. MWCB check:
     → mwcb_monitor.on_tick(tick)
     → If NIFTY drops 10%/15%/20%, halt ALL strategies

  2. Shared indicators (isolated try/except):
     → shared_indicators = engine._shared_indicators.on_tick(tick)
     → IndicatorEngine produces: ema_9, ema_21, rsi_14, macd,
       bb_upper/middle/lower, atr_14, adx_14, stoch_k/d, cci_20,
       vwap, obv, volume_ma_20, volume_ratio
     → Multi-timeframe: 1m (no suffix), 5m, 15m, 1h, 1d
     → Candle building from ticks → indicators on candle close

  3. Regime detection (isolated try/except):
     → regime = _regime_detector.on_tick(symbol, price, volume)
     → Returns: MarketRegime enum (TRENDING/HIGH_VOL/LOW_VOL_RANGE/CRISIS/NORMAL)
     → Based on: ADX>25=trending, ADX<20=ranging, 20-25+high_ATR%=volatile

  4. Sector rotation (isolated try/except):
     → _sector_rotation.on_tick(symbol, price)
     → Publishes phase changes via regime_publisher
     → Injected as strategy._current_sector_phase

  5. Correlation update (isolated try/except):
     → correlation_monitor.update(symbol, price)
     → Updates rolling correlation matrix

  6. ML safety checks (isolated try/except):
     → features = _extract_features(tick, shared_indicators)
       Returns 8-element numpy array:
       [rsi_14, macd, bb_position, atr_pct, volume_ratio,
        ema_ratio, momentum, obv_change]
     → drift_penalty = _drift_monitor.observe(symbol, features)
       PSI per feature vs reference distribution (needs 200+ samples)
     → anomaly_penalty = _anomaly_detector.check(symbol, features)
       Per-symbol Mahalanobis distance with self-tuning FPR threshold
       (needs 500+ warmup ticks per symbol)
     → ml_penalty = min(drift_penalty, anomaly_penalty)
       Range [0.0, 1.0]: < 0.5 = signal rejected, < 1.0 = qty reduced

  7. Per-strategy evaluation (for each strategy subscribed to symbol):
     a. Skip if not ACTIVE or kill_switch.is_strategy_halted(sid)
     b. position_manager.mark_to_market(tick)
        → Updates unrealized PnL for all positions
     c. realtime_monitor.check_strategy(sid, position_manager)
        → Layer 2: daily P&L limit + exposure limit per strategy
        → If breached: halt_strategy + CIRCUIT_BREAKER metric
     d. trailing_stop_manager.update(tick)
        → Ratchets stop up for profitable positions
        → Generates exit Signal if stop hit
     e. exit_manager.check_exits(tick)
        → Target profit, stop loss, time-based exit checks
        → Generates exit Signal if criteria met
     f. Inject shared state:
        strategy._indicator_state = shared_indicators
        strategy._current_regime = regime
        strategy._daily_ohlc = daily_ohlc_provider.get(symbol)
     g. strategy.adjust_for_regime(regime, hurst)
        → Strategy adapts internal parameters per regime
        → CRISIS regime: strategy._disabled = True
     h. signal = await strategy.on_tick(tick)
        → Returns Signal(direction, price, confidence) or None
        → Confidence clamped to [0.0, 1.0] by constructor
     i. MetaLabeler gate (if active):
        → Secondary ML filter on signal quality
     j. await signal_service.handle_signal(signal, sid, ml_penalty=ml_penalty)
        → (continues in Section 5)
```

---

## 5. Signal-to-Order Flow — Complete Trace

From signal generation through order placement:

```
Step 1: ML GATE
━━━━━━━━━━━━━━
  File: services/strategy-engine/src/services/signal_service.py
  Method: SignalService.handle_signal(signal, strategy_id, ml_penalty=1.0)

  if ml_penalty < 0.5:
      return  # Hard floor — ML safety rejection. No order generated.

Step 2: ORDER REQUEST CREATION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  order = strategy.on_signal(signal)
  → Default BaseStrategy.on_signal() returns OrderRequest(quantity=0)
  → The quantity=0 tells the adaptive sizer to compute the quantity
  → No builtin strategy overrides on_signal() — all use default

Step 3: SEBI ALGO_ID STAMPING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  order = _stamp_algo_id(order, config)
  → Reads algo_id from strategy config (DB-sourced)
  → Reconstructs frozen OrderRequest with algo_id in metadata
  → MUST propagate ALL fields (product_type, metadata) — missing
    fields revert to defaults (CNC→MIS = forced squareoff)

Step 4: ADAPTIVE POSITION SIZING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/strategy-engine/src/positions/adaptive_sizer.py
  Method: AdaptiveSizer.compute()

  Three independent sizing signals (take minimum):

  a. Half-Kelly fraction:
     kelly = (win_rate × avg_win - loss_rate × avg_loss) / avg_win / 2
     Floor of 0.25 for cold-start (< 20 trades)

  b. Volatility scale:
     vol_scale = min(1.0, target_risk_pct / atr_pct)
     Targets constant risk regardless of instrument volatility

  c. Drawdown brake:
     Linear ramp: 1.0 at 2% DD → 0.1 at 10% DD
     Proportional reduction as drawdown deepens

  base_qty = int(risk_capital × min(kelly, vol, dd_brake) / price)
  → Floor of 1 for accounts where capital >= price (prevents paralysis)
  → Capped at max_position_size (from strategy config)

Step 5: COMBINED PENALTY (multiplicative)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/strategy-engine/src/services/signal_service.py

  Three penalties, each < 1.0, multiplied together:

  a. ML penalty (from tick evaluation):
     ml_penalty ∈ [0.5, 1.0]  (< 0.5 already rejected above)

  b. Regime penalty:
     static_affinity = strategy.regime_affinity[current_regime]
       → Per-strategy dict, e.g. EMA crossover: {TRENDING: 1.0, RANGING: 0.3}
     adaptive_factor = computed from regime_win_rate (rolling 50 trades)
       → win_rate < 0.3 → tighten (0.1 floor)
       → win_rate > 0.7 → loosen (1.3 cap)
     regime_penalty = static_affinity × adaptive_factor

  c. Correlation penalty:
     corr_penalty = correlation_monitor.get_penalty(symbol, positions)
       → Penalizes adding correlated exposure [0.3, 1.0]

  final_qty = max(1, int(base_qty × ml_penalty × regime_penalty × corr_penalty))
  → Single int() truncation at the end (never per-penalty — cascades to zero)

Step 6: PRE-TRADE VALIDATION (Layer 1)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/strategy-engine/src/risk/pre_trade_validator.py
  Method: PreTradeValidator.validate(order, current_position, current_exposure, ltp)

  6 checks in cheapest→most expensive order:

  Check 1: _check_quantity → quantity > 0
  Check 2: _check_position_size → |current + new| <= max_position_size
  Check 3: _check_order_value → qty × price <= ₹5,00,000
  Check 4: _check_price_deviation → |price - ltp| / ltp <= 5%
           (200% for options CE/PE to allow large swings)
  Check 5: _check_exposure → total exposure <= ₹20,00,000
  Check 6: _check_duplicate → DuplicateOrderCheck (1s window, strategy_id in key)

  Each check: <0.1ms, in-process (zero network latency)
  First failure → REJECT (short-circuit, remaining checks skipped)

Step 7: JOURNALING + ML RECORDING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  trade_journal.record_signal(signal, strategy_id, regime, penalties)
  ml_publisher.record_inference(symbol, features, prediction, ml_penalty)
    → Published to Redis for ML dashboard

Step 8: ORDER PUBLICATION
━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/strategy-engine/src/communication/order_publisher.py
  Method: order_publisher.publish_order(order)

  Transport selection (ENGINE_ORDER_TRANSPORT env var):
  ├── "pubsub" (default): Redis PUBLISH orders:new (DB 5)
  └── "stream" (opt-in):  Redis XADD orders:stream with consumer groups

  Returns bool — ALL callers must check return value.

  Paper mode: Simulates fill locally in _simulate_fill():
    → Generates OrderFill with current price
    → Puts fill on fill_queue for FillProcessingService
    → Persists to Redis Stream fills:persist (DB 5)
    → Tracks equity/margin locally (rejects if insufficient)
```

---

## 6. Order-to-Fill Flow — Complete Trace

From Redis pub/sub through OMS to broker and back:

```
Step 1: REDIS → OMS GATEWAY
━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/backend/src/oms/adapters/redis_order_subscriber.py

  RedisOrderSubscriber.start() → subscribes to orders:new (DB 5)
  On message → deserialize → _order_callback(request)
  → gateway.submit_order(request)

Step 2: GUARD PIPELINE (10 guards, sequential)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/backend/src/oms/services/order_submission.py
  Method: OrderSubmissionService.submit_order()

  Acquires _submit_lock (thread safety)

  → Build GuardContext (orders dict, idempotency map, redis, margin simulator)
  → GuardPipeline.run(request, ctx):
    Guard 1  (pri 1):  KillSwitchAdapter → fail-closed (block ALL if triggered)
    Guard 2  (pri 5):  AlgoIdAdapter → SEBI algo_id validation against DB registry
    Guard 3  (pri 10): IdempotencyAdapter → 15min TTL dedup by idempotency_key
    Guard 4  (pri 20): RiskLayer3Adapter → daily limits, duplicates, lot size, circuit
    Guard 5  (pri 25): RiskPipelineAdapter → position concentration (chetak-risk-common)
    Guard 6  (pri 30): QuantityAdapter → quantity > 0
    Guard 7  (pri 35): WashTradeAdapter → opposite side same symbol within TTL
    Guard 8  (pri 40): BrokerRateLimitAdapter → token-bucket per broker
    Guard 9  (pri 45): DailyLossAdapter → engine:daily_pnl < -₹50K → FAIL-OPEN on missing
    Guard 10 (pri 50): MarginAdapter → segment×product-type margin check → FAIL-CLOSED

    ANY guard returns OrderAck rejection → short-circuit, return immediately
    Exception in any guard → fail-closed rejection ("Guard 'X' internal error")

Step 3: ORDER CREATION + ROUTING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  All guards pass:
  → Create ManagedOrder (uuid, register in _orders, _symbol_orders, _idempotency_map)
  → Increment RiskLayer3._daily_count (AFTER guards, not inflated by rejections)
  → Release _submit_lock (parallel broker calls enabled)

  → OrderRouter.route_order(order):
    Retry up to 3× with exponential backoff (50ms → 100ms → 200ms)
    On TimeoutError/ConnectionError/OSError: retry
    On other exceptions: propagate immediately
    Selects broker from request.broker_id or first connected

Step 4: BROKER EXECUTION
━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/backend/src/oms/execution/adapters/<broker>_adapter.py

  broker_adapter.place_order(order) → calls broker REST API
  Returns OrderAck (accepted/rejected + broker_order_id)

Step 5: ORDER STATE TRANSITION
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/backend/src/oms/lifecycle/order_lifecycle.py

  If accepted:
    → managed.status = SUBMITTED
    → lifecycle.transition(NEW → SUBMITTED, reason="broker_routed")
    → DB INSERT order_state_log + UPDATE orders
    → Kafka order-events + EventPublisher OrderPlacedEvent
    → Outbox rows for at-least-once delivery

  If rejected:
    → managed.status = REJECTED
    → Clear idempotency_key (unblock engine retries)
    → lifecycle.transition(NEW → REJECTED, reason=...)

Step 6: ACK BACK TO ENGINE
━━━━━━━━━━━━━━━━━━━━━━━━━━
  → Redis PUBLISH orders:ack (DB 5) → engine OrderPublisher
  → Engine receives ack, updates internal state

Step 7: BROKER FILL CALLBACK
━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Broker sends fill event via webhook/websocket
  → RedisOrderSubscriber on orders:updates channel (DB 5)
  → _apply_broker_update() → record_fill()

Step 8: FILL RECORDING + SAFEGUARDS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/backend/src/oms/lifecycle/fill_tracker.py
  Method: FillTracker.record_fill()

  Acquires _fill_lock

  H-05 Kill Switch Fence:
    → If _kill_switch_cancelling == True → reject fill (prevents fills during cancel sweep)
    → If _kill_switch.state == TRIGGERED → reject fill

  Fill validation:
    → Reject if fill_qty <= 0
    → Reject if broker_fill_id already seen (dedup)
    → Reject if total fills > requested quantity (overfill guard M-05)

  Compute: weighted_avg_price, slippage_bps, fees

  Update ManagedOrder:
    → managed.filled_qty += fill_qty
    → managed.avg_fill_price = weighted_avg_price(all fills)

  State transition:
    → If filled_qty >= requested: SUBMITTED/PARTIAL → FILLED
    → If partial: SUBMITTED → PARTIAL

  Persistence (atomic DB transaction):
    → INSERT fills table (ON CONFLICT DO NOTHING for idempotency)
    → UPDATE orders table (filled_qty, avg_fill_price, status)
    → INSERT 3 outbox rows (redis, kafka, event_publisher channels)
    → Commit transaction (all-or-nothing)

  Live publish (best-effort, outbox catches failures):
    → Redis PUBLISH orders:fill (DB 5)
    → Kafka order-events topic
    → EventPublisher OrderFilledEvent

Step 9: ENGINE FILL PROCESSING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/strategy-engine/src/services/fill_processing.py
  Method: FillProcessingService._fill_loop()

  fill = await order_publisher.fill_queue.get(timeout=1.0)

  Capture pre-fill state (BEFORE position update):
    before_qty = pm.get_quantity(symbol)
    before_side = pm.get_side(symbol)
    entry_price = pm.get_avg_entry_price(symbol)

  Position update:
    → pm.on_fill(fill) → Decimal-based avg_entry + realized PnL

  PnL recording (on close, partial close, or side flip):
    → pnl = fill_math.realized_pnl(entry, exit, qty, is_long, fees)
    → performance_tracker.record_trade(TradeRecord(...))
    → Regime outcome: performance_tracker.record_regime_outcome(sid, regime, win=(pnl > 0))

  Trade log persistence (fire-and-forget):
    → Redis Stream trade_log:persist (DB 2)
    → Worker task drains to trade_log DB table (every 5s)

Step 10: OUTBOX SWEEP (catch-up)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  File: services/backend/src/main.py

  Every 10s, forge sweeps fills_outbox table:
    → SELECT * FROM fills_outbox WHERE published_at IS NULL
    → Re-publishes to Redis/Kafka/EventPublisher
    → DELETE outbox row after successful publish

  Guarantees: at-least-once delivery of all fills even if live publish fails.
  All handlers are idempotent (Redis PUBLISH, Kafka PRODUCE, EventPublisher).
```

---

## 7. Daily Lifecycle — 6-Phase State Machine

```
File: services/strategy-engine/src/lifecycle/daily_orchestrator.py
Class: DailyOrchestrator (733 lines)

Phase detection runs every 30s:
  current_time → IST → map to phase → if phase != current → transition
```

### Phase 1: PRE_MARKET (06:00 IST, ~3h 10m)

13 steps, each wrapped in independent try/except (one failure cannot cascade):

| # | Step | What It Does |
|---|------|-------------|
| 1 | Reload strategies from DB | Fresh configs, new strategies, disabled ones removed |
| 2 | Reset RegimeDetector | Clear all regime state for new day |
| 3 | Reset CorrelationMonitor | Clear correlation matrix |
| 4 | Reset PerformanceTracker daily counters | Zero daily realized PnL |
| 5 | Reset TradeJournal | Clear in-memory journal buffer |
| 6 | Reset FillQualityScorer | Clear slippage/timing stats |
| 7 | Reset DriftMonitor | Load drift reference from Redis, reset buffers |
| 8a | Reset AnomalyDetector | Clear per-symbol buffers (NOT thresholds — carry forward) |
| 8b | Load DailyOHLC | Previous-day candles into in-memory cache |
| 9 | Refresh broker token | IdentityService.refresh() for expiring tokens |
| 10 | Sync instruments | Trigger InstrumentSyncer if stale |
| 11 | Load risk policies from DB | Refresh risk limits |
| 12 | Reset StrategyScheduler | Apply time-based strategy enable/disable |
| 13 | Log pre-market summary | Strategies loaded, instruments synced, risk params |

### Phase 2: PRE_OPEN (09:10 IST, ~5 min)

| Step | What It Does |
|------|-------------|
| Warmup indicators | Replay 200 candles from `ohlcv_1m` through IndicatorEngine |
| Update subscriptions | Subscribe to symbols for all active strategies via gRPC |
| Position recovery | Restore position snapshots from Redis (if restart mid-day) |
| MWCB opening price | Read NIFTY LTP from Redis DB 1 (`ticks:NSE:NIFTY50-INDEX`) |

### Phase 3: MARKET_OPEN (09:15 IST, ~6h)

| Step | What It Does |
|------|-------------|
| Activate strategies | Set all loaded strategies to ACTIVE state |
| Clear health monitor halts | Reset health-monitor-caused halts (preserve risk halts) |
| Refresh heartbeats | Reset OMS heartbeat check |
| Start intraday sync | 15-minute loop refreshing strategy params from DB |
| MWCB fallback | First NIFTY tick sets opening price if Redis read failed |

### Phase 4: EOD (15:15 IST, ~15 min)

**Critical**: PnL is recorded BEFORE squareoff (position state changes after close).

| # | Step | What It Does |
|---|------|-------------|
| 1 | Record PnL snapshot | Capture daily_realized_pnl + unrealized_pnl for each strategy |
| 2 | Save position snapshots | Redis DB 5 `engine:positions:snapshot` |
| 3 | Save performance store | Redis DB 2 `perf:{strategy_id}:{date}` |
| 4 | Execute squareoff | For each strategy with open positions: |
| | | a. PUBLISH orders:cancel (DB 5) → cancel all pending orders |
| | | b. Wait for orders:cancel_ack |
| | | c. Submit market-price counter-orders for remaining positions |
| | | d. Track published (not filled — fills arrive asynchronously) |
| 5 | Champion/challenger check | If challenger accuracy > champion by 2%+ (100+ predictions), auto-promote |

### Phase 5: POST_MARKET (15:30 IST, ~6.5h)

| Step | What It Does |
|------|-------------|
| Deactivate strategies | Set all strategies to INACTIVE |
| Stop tick consumer | Disconnect gRPC from scout |
| Flush trade journal | Push all buffered trades to Redis |
| Save performance store | Final persistence to Redis DB 2 |
| Save drift reference | DriftMonitor saves current distribution to Redis |
| Save ML accuracy | AccuracyTracker persistence |
| Position reconciliation | Cross-check positions with broker |
| Publish daily report | Summary to Telegram + Redis |

### Phase 6: OVERNIGHT (22:00 IST, ~8h)

| Step | What It Does |
|------|-------------|
| Log daily summary | P&L, trades, strategies, regime distribution |
| Reset indicators | IndicatorEngine.reset() — clear all candle buffers |
| Reset OHLC cache | DailyOHLCProvider clear |
| Clear tick buffers | Empty any residual tick queues |

---

## 8. All Data Pipelines

### 8.1 OHLCV Pipeline

```
Tick Flow:
  Scout → Kafka market-data.ticks → HistoricalWriter → market_data.historical_ticks

Aggregation Chain (Celery Beat):
  historical_ticks → ohlcv_1m    (every 60s)
                   → ohlcv_5m    (every 300s, re-aggregate from 1m)
                   → ohlcv_15m   (every 900s, re-aggregate from 1m)
                   → ohlcv_30m   (every 1800s, re-aggregate from 1m)
                   → ohlcv_1h    (every 3600s, re-aggregate from 1m)
                   → ohlcv_daily (at 15:35 IST, re-aggregate from 1m)

Higher timeframes depend on 1m data, NOT raw ticks.
All tables are TimescaleDB hypertables with compression policies.
```

### 8.2 Historical Data Pipeline

```
Daily sequence (post-market):
  16:30 → download_historical_data (Yahoo/Fyers → DB)
  17:00 → detect_data_gaps (7-day lookback)
  17:30 → reconcile_candles (overwrite from broker source)
  Sunday 04:00 → apply_corporate_actions (splits, dividends)

Gap-aware downloads:
  → _DownloadCircuitBreaker: 3-state (closed/open/half-open)
  → 3-failure threshold, 60s cooldown
  → Prevents cascade when broker API is down
  → Downloads logged to ml_features.download_log table

Yahoo fetcher validation:
  → H >= L (no inverted candles)
  → H >= max(O, C) (high is highest)
  → Retry with exponential backoff + jitter
  → Batch size: 5 symbols per request
```

### 8.3 ML Training Pipeline

```
Daily at 16:00 IST (guru container, ml_training queue):

1. Load candles: market_data.ohlcv_1m (180-day lookback)
2. Feature engineering: EnhancedFeatureEngineer.compute()
   → 42 features via pandas-ta + custom:
     RSI, MACD, Bollinger %B, ATR%, volume ratio, EMA ratios,
     momentum, OBV change, ADX, Stochastic, CCI, VWAP deviation,
     multi-timeframe variants, rolling statistics
3. Label creation: TripleBarrierLabeler.label()
   → Wilder's ATR-based barriers (1.5× ATR take-profit, 1.0× ATR stop-loss)
   → Labels: {-1 (short), 0 (no-trade), +1 (long)}
4. Cross-validation: PurgedTimeSeriesCV (5 folds)
   → Purge + embargo zones prevent information leakage
5. Multi-model training: For each of (LightGBM, XGBoost, CatBoost):
   → BayesianHyperOptimizer (Optuna TPE, 50 trials)
   → Train on each CV fold
   → Score: log_loss, brier, accuracy, calibration (ECE)
6. Model selection: Lowest log_loss wins
7. Publish: Redis ml:model:{type}:{role} (champion/challenger)
8. Persist: ml_features.models table (version, metrics, hyperparams)
9. Seed drift reference: means/stds → ml:drift_reference:{symbol}
```

### 8.4 ML Inference Pipeline (per-tick, in brain)

```
Tick → _extract_features() → 8-element numpy array
  → DriftMonitor.observe(symbol, features):
    PSI per feature vs reference distribution
    Needs 200+ samples to activate (returns 1.0 until then)
    Needs 2000+ reference samples for stable PSI
    drift_penalty ∈ [0.0, 1.0]

  → AnomalyDetector.check(symbol, features):
    Per-symbol Mahalanobis distance (8D)
    Auto-threshold from chi-squared p99 (8D → base 4.48)
    Self-tuning FPR feedback loop:
      → Starts at 1.5× base threshold (lenient)
      → Every 200 post-warmup observations:
        Actual FPR > 2% → widen 10% (safety first)
        Actual FPR < 0.5% → tighten 5% (capture more)
      → Multiplier clamped [0.8×, 2.0×]
    Needs 500+ warmup ticks per symbol
    anomaly_penalty ∈ [0.0, 1.0]

  → ml_penalty = min(drift_penalty, anomaly_penalty)
  → If < 0.5: signal rejected (hard floor)
  → If < 1.0: quantity reduced proportionally

ModelServer (champion/challenger):
  → Champion model: inference for signal decisions
  → Challenger model: shadow scoring (no real impact)
  → 20-day evaluation window, 100+ predictions required
  → Auto-promote if challenger beats champion by 2%+
```

### 8.5 Autonomous Self-Running Lifecycle — Complete Closed-Loop Trace

The platform runs a **fully autonomous closed-loop** where live trading outcomes feed back into model retraining and strategy allocation. No human intervention is required after bootstrap. The loop spans 5 services (brain, forge, rider, guru, scout) and 3 storage layers (Redis, TimescaleDB, Kafka).

#### 8.5.1 The Closed Loop — Timeline View (IST)

```
MARKET HOURS (09:15 - 15:30)
==============================
  Tick -> IndicatorEngine -> MLSignalStrategy.on_tick():
    model_server.predict(features) -> (prediction, confidence)
    prediction > 0 -> BUY signal, < 0 -> SELL signal
    Signal -> SignalService -> penalties -> AdaptiveSizer -> OrderRequest

  Simultaneously (shadow, no trading impact):
    challenger_model.predict(same features) -> shadow score
    AccuracyTracker records BOTH champion + challenger outcomes

  On fill (FillProcessingService._fill_loop):
    1. PositionManager.on_fill() -> realized PnL
    2. PerformanceTracker.record_regime_outcome(sid, regime, pnl > 0)
       -> rolling deque[maxlen=50] per {strategy_id}:{regime}
    3. Redis Stream trade_log:persist (DB 2) -> fire-and-forget
    4. ModelServer.record_outcome(model_type, predicted, actual)
       -> in-memory AccuracyTracker (champion + challenger)

  Every 5 seconds (rider):
    persist_fills -> drains fills:persist stream -> DB orders/fills tables
    persist_trade_log -> drains trade_log:persist -> DB trade_log table

  Real-time feedback (within same trading day):
    regime_win_rate feeds into signal_service.handle_signal():
      adaptive_factor = f(win_rate over last 50 trades in this regime)
      win_rate < 0.3 -> tighten penalty (0.1 floor)
      win_rate > 0.7 -> loosen penalty (1.3 cap)
      combined_penalty *= regime_affinity x adaptive_factor


POST-MARKET (15:30 - 16:45)
=============================
  15:30 _post_market():
    AccuracyTracker.save() -> Redis DB 4 ml:accuracy:{role}:{model_type}
    PerformanceStore.save_all() -> Redis DB 2 perf:{sid}:{date}
    TradeJournal.flush() -> Redis trade_journal:buffer
    DriftMonitor.save_reference() -> Redis DB 4 ml:drift_reference:{sym}

  16:00 train_models_batch (guru, ml_training queue):
    TrainingPipeline.run() per symbol:
      Load ohlcv_1m (180 days) -> EnhancedFeatureEngineer (42 features)
      -> TripleBarrierLabeler -> PurgedTimeSeriesCV (5 folds)
      -> Train XGBoost/LightGBM/CatBoost -> Scoring (log_loss, brier)
      -> Select best by lowest log_loss
      -> If champion exists: publish as CHALLENGER
        If no champion: publish as CHAMPION
      -> Redis DB 4: ml:model:{model_type}:{role}
      -> DB: ml_features.models table (version, metrics, hyperparams)
      -> Seed drift reference: ml:drift_reference:{symbol}

  16:45 daily_learning (rider, ml_training queue):   <-- KEY FEEDBACK STEP
    Phase 1 - Outcome analysis:
      Query trade_log table for today's filled orders
      Build TradeOutcome list (symbol, side, regime, strategy_type)
      DailyLearner.analyze() -> accuracy, total_trades, model_degraded
      Persist to ml_features.learning_log table

    Phase 2 - Degradation detection:
      If accuracy < threshold -> model_degraded = True
      If degraded -> queue train_models_batch.delay() for retraining

    Phase 3 - Challenger promotion (20-day shadow protocol):
      For each ml:challenger:{type}:start_date in Redis:
        days_elapsed >= 20?
        challenger_predictions >= 100?
        challenger_accuracy >= champion_accuracy?
        ALL TRUE -> PROMOTE:
          Copy challenger -> champion in Redis
          Delete challenger keys (model, start_date, shadow_log)
          Publish ml:model:updated "{type}:promoted"
          Brain ModelServer hot-reloads on pub/sub notification


EVENING (17:00 - 23:30)
========================
  17:00 auto_backtest (rider, simulation queue):
    90-day lookback backtest per strategy -> backtest_results table

  17:30 autopilot_daily (rider, simulation queue):
    StrategyAllocator (pure Q-Logic, half-Kelly + correlation penalty):
      Load backtest results + live performance
      Tiered filters:
        Emergency: 3-consecutive-loss -> disable strategy
        Min Sharpe: < 0.3 -> disable
        pair_trading -> manual-only, ml_signal -> requires model
      Half-Kelly sizing per strategy x symbol with caps:
        30% max single strategy x symbol, 50% max single strategy type
      UPDATE strategies table (is_active, risk_budget)
      PUBLISH config:strategy_updated -> brain hot-reloads

  22:00 bulk_historical_download (rider, data queue):
    Gap-aware Yahoo download for Nifty 200 symbols
    Circuit breaker: 3 failures -> pause, 60s cooldown -> resume
    Per-symbol: query DB for max(ts), skip if up-to-date
    Audit: ml_features.download_log table

  22:30 train_autonomous_pipeline (guru, ml_training queue):
    Full TrainingPipeline.run() per symbol (180-day lookback):
      42 features -> triple-barrier labels -> 5-fold PurgedTimeSeriesCV
      -> Multi-model (XGBoost/LightGBM/CatBoost)
      -> BayesianHyperOptimizer (Optuna TPE, 50 trials)
      -> Select best by lowest log_loss
      -> Publish champion/challenger to Redis DB 4
      -> Persist to ml_features.models, seed drift reference

  23:00 walk_forward_validate (guru, ml_training queue):
    Expanding-window CV for first 20 symbols:
      Multiple train/test windows -> proxy Sharpe per window
      Aggregate Sharpe -> viability flag (min Sharpe 1.0)
      -> Redis: autonomous:walkforward:results:{symbol}
    Walk-forward results inform AutoPilot next day

  23:30 train_hmm_regime (guru, ml_training queue):
    Load Nifty daily returns + 20-day rolling volatility
    4-state Gaussian HMM training (hmmlearn)
    Predict current market state (state_id, label, probability)
    -> Redis DB 4: ml:hmm:regime:model (serialized, 7d TTL)
    -> Redis DB 4: ml:hmm:regime:state (JSON with transition_probs)


NEXT MORNING (06:00 - 09:15)
==============================
  06:00 _pre_market():
    AccuracyTracker.restore() -> load yesterday's accuracy from Redis
    ModelServer.load_models() -> load champions from Redis DB 4
    ModelServer.load_challengers() -> load challengers for shadow eval
    DriftReferenceLoader.load() -> fetch training distributions
    DriftMonitor.reset() -> clear buffers, apply new reference
    AnomalyDetector reset -> clear per-symbol buffers (keep thresholds)
    PerformanceTracker reset -> clear daily counters + regime_outcomes

  09:15 _market_open():
    Strategies activate -> LOOP REPEATS FROM TOP
```

#### 8.5.2 Champion/Challenger Shadow Protocol

The system runs **simultaneous paper trading** for challenger models without any impact on live orders:

```
TRAINING (22:30 IST):
  TrainingPipeline.run(symbol, 180 days):
    If no champion exists -> publish as ml:model:{type}:champion
    If champion exists    -> publish as ml:model:{type}:challenger
                            + set ml:challenger:{type}:start_date = today

INFERENCE (live tick loop, 09:15-15:30):
  ModelServer.predict(features):
    Champion model -> score -> used for REAL signal generation
  ModelServer.predict_with_challenger(features):
    Challenger model -> shadow score -> NOT used for signals

OUTCOME RECORDING (on each fill):
  ModelServer.record_outcome(model_type, predicted, actual):
    AccuracyTracker records for BOTH champion AND challenger
    -> Both evaluated on SAME market moves (apples-to-apples)

  Outcome is binary: correct = (predicted direction == actual direction)
    predicted > 0 AND actual > 0 -> correct (both predicted + actual up)
    predicted < 0 AND actual < 0 -> correct (both predicted + actual down)

PERSISTENCE (15:30 post-market):
  AccuracyTracker.save():
    Redis DB 4: ml:accuracy:champion:{model_type} -> {predictions, correct, accuracy}
    Redis DB 4: ml:accuracy:challenger:{model_type} -> same structure
    TTL: 30 days

PROMOTION CHECK (16:45 daily_learning):
  For each challenger with start_date in Redis:
    days_elapsed >= 20?              <- Minimum shadow period
    challenger_predictions >= 100?    <- Statistical significance
    challenger_accuracy >= champion?  <- Must be at least equal
    ALL TRUE -> PROMOTE:
      Copy ml:model:{type}:challenger -> ml:model:{type}:champion
      Delete challenger keys (model, start_date, shadow_log)
      Publish ml:model:updated -> brain hot-reloads immediately
      Reset accuracy counters for new champion
```

#### 8.5.3 Accuracy Tracking — What Gets Measured

| Metric | Where Computed | Where Persisted | Feedback Target |
|--------|---------------|-----------------|-----------------|
| Champion accuracy (directional) | AccuracyTracker (brain, in-memory) | Redis DB 4 `ml:accuracy:champion:{type}` (30d TTL) | daily_learning promotion check |
| Challenger accuracy (shadow) | AccuracyTracker (brain, in-memory) | Redis DB 4 `ml:accuracy:challenger:{type}` (30d TTL) | daily_learning promotion check |
| Regime win-rate (per strategy x regime) | PerformanceTracker (brain, in-memory) | NOT persisted (volatile, rolling 50-trade deque) | signal_service adaptive_factor (real-time) |
| Daily accuracy (all trades) | DailyLearner (worker) | DB `ml_features.learning_log` | Degradation detection -> retrain trigger |
| CV log_loss (training) | TrainingPipeline (worker) | DB `ml_features.models` | Best model selection |
| Walk-forward Sharpe | walk_forward_validate (worker) | Redis `autonomous:walkforward:results:{sym}` | AutoPilot viability filter |
| Drift (PSI) | DriftMonitor (brain, per-tick) | Reference: Redis DB 4 `ml:drift_reference:{sym}` | ml_penalty on signals |
| Anomaly (Mahalanobis) | AnomalyDetector (brain, per-tick) | Threshold multiplier in MlStatePublisher | ml_penalty on signals |

#### 8.5.4 Degradation -> Retraining -> Improvement Cycle

```
Day N:   accuracy = 0.62 (normal)         -> learning_log: model_degraded = false
Day N+1: accuracy = 0.58                  -> learning_log: model_degraded = false
Day N+2: accuracy = 0.38 (below thresh)   -> learning_log: model_degraded = true
                                             -> train_models_batch.delay() QUEUED
                                             -> guru runs full training pipeline
                                             -> New model published as CHALLENGER
                                             -> ml:challenger:{type}:start_date = N+2
Day N+3 to N+22: Challenger runs in shadow alongside champion
  -> Both predict on every tick, both outcomes recorded
  -> champion_accuracy may continue degrading
  -> challenger_accuracy builds up over 20 days
Day N+22: daily_learning promotion check:
  -> days_elapsed = 20 (pass)
  -> challenger_predictions = 147 (pass, >= 100)
  -> challenger_accuracy = 0.59, champion_accuracy = 0.41
  -> 0.59 >= 0.41 (pass) -> PROMOTE
  -> Champion swapped in Redis, brain hot-reloads immediately
  -> New champion starts trading, old champion discarded
Day N+23: accuracy tracking restarts from zero for new champion
```

#### 8.5.5 AutoPilot Strategy Rotation — Self-Allocation

```
Daily 17:30 IST (after auto_backtest at 17:00):

StrategyAllocator (pure Q-Logic, zero I/O):
  Input: backtest results + live performance + walk-forward viability

  Step 1 - Emergency filter:
    For each strategy: if last 3 trades ALL losses -> DISABLE

  Step 2 - Quality filter:
    If strategy Sharpe < 0.3 -> DISABLE
    If pair_trading -> skip (manual-only)
    If ml_signal AND no champion model -> skip

  Step 3 - Half-Kelly allocation:
    For each surviving strategy x symbol:
      kelly_fraction = (win_rate x avg_win - loss_rate x avg_loss) / avg_win / 2
      correlation_penalty = penalize correlated exposures
      allocation = kelly_fraction x (1 - correlation_penalty)

  Step 4 - Caps:
    30% max per single strategy x symbol
    50% max per single strategy type

  Step 5 - Apply:
    UPDATE strategies SET is_active = True/False,
      parameters = jsonb_set(parameters, '{risk_budget}', allocation)
    PUBLISH config:strategy_updated for each changed strategy
    Brain hot-reloads -> next tick uses new allocations

  Output: AllocationDecision per strategy x symbol
    -> Redis DB 3: autopilot:snapshot:{date} (30d TTL)
    -> Redis DB 3: autopilot:log:{date} (30d TTL)
```

#### 8.5.6 What Persists Where (Autonomous Pipeline)

| Data | Storage | TTL | Written By | Read By |
|------|---------|-----|-----------|---------|
| Trained model (bytes) | Redis DB 4 `ml:model:{type}:{role}` | 7 days | TrainingPipeline via ModelPublisher | ModelServer (brain startup + hot-reload) |
| Model metadata | DB `ml_features.models` | Permanent | TrainingPipeline | API `/ml/models`, daily_learning |
| Drift reference | Redis DB 4 `ml:drift_reference:{sym}` | Overwritten daily | TrainingPipeline (22:30) + DriftMonitor.save (15:30) | DriftMonitor (pre-market load) |
| Accuracy counters | Redis DB 4 `ml:accuracy:{role}:{type}` | 30 days | AccuracyTracker.save (post-market) | AccuracyTracker.restore (pre-market) + daily_learning |
| Challenger start date | Redis DB 4 `ml:challenger:{type}:start_date` | 30 days | TrainingPipeline (on challenger publish) | daily_learning (promotion check) |
| Daily learning results | DB `ml_features.learning_log` | Permanent | daily_learning task | API `/ml/learning`, degradation detection |
| Download audit | DB `ml_features.download_log` | Permanent | bulk_historical_download | API `/ml/data-status` |
| Walk-forward results | Redis `autonomous:walkforward:results:{sym}` | None | walk_forward_validate | AutoPilot viability filter |
| HMM regime model | Redis DB 4 `ml:hmm:regime:model` | 7 days | train_hmm_regime | RegimeDetector (HMM mode) |
| AutoPilot snapshot | Redis DB 3 `autopilot:snapshot:{date}` | 30 days | autopilot_daily | Intelligence Center API |
| Trade outcomes | DB `trade_log` | Permanent | persist_trade_log (rider, 5s) | daily_learning, API `/journal` |
| Feature vectors | DB `ml_features.feature_vectors` | Permanent | TrainingPipeline | Re-training |
| Labels | DB `ml_features.labels` | Permanent | TripleBarrierLabeler | Re-training |

### 8.6 Fill Persistence Pipeline

```
Paper/live fills → Redis Stream fills:persist (DB 5)
  → Celery task persist_fills (every 5s)
  → Consumer group + XREADGROUP two-phase read
    Phase 1: Pending messages (id="0") — retry unacked
    Phase 2: New messages (id=">") — fresh from stream
  → DB INSERT: orders, fills tables (ON CONFLICT DO NOTHING)
  → XACK after successful write

Trade completions → Redis Stream trade_log:persist (DB 2)
  → Celery task persist_trade_log (every 5s)
  → DB INSERT: trade_log table
  → trade_log.net_value = realized PnL (pre-computed by brain)

Guarantees:
  → At-least-once via consumer groups + XACK
  → Idempotent writes via ON CONFLICT DO NOTHING
  → fill_source column: PAPER | LIVE | BACKTEST
```

### 8.7 Sentiment Pipeline

```
Every 30 min (09:00-16:00 IST):
  → score_news_sentiment task (data queue)
  → RSS feed scraping (Indian financial news)
  → newspaper4k article extraction
  → FinBERT scoring (transformer model)
  → Redis DB 3 sentiment:{symbol} (2h TTL)
  → DB: analytics.sentiment_scores
```

### 8.8 Bhavcopy Pipeline

```
Daily 19:00 IST:
  → download_bhavcopy task (data queue)
  → jugaad-data library → NSE bhavcopy
  → Delivery percentage per symbol
  → Redis DB 3 bhavcopy:{date}
  → DB: market_data.bhavcopy
```

### 8.9 Pre-Market Scanner Pipeline

```
Daily 08:30 IST:
  → run_premarket_scan task (data queue)
  → ChartinkScanner → momentum scan
  → Redis DB 3 scanner:premarket:{date}
  → Injected into strategies as external signal
```

### 8.10 Factor Attribution Pipeline

```
Daily 16:15 IST:
  → compute_attribution task (data queue)
  → Brinson-Fachler decomposition:
    allocation effect + selection effect + interaction effect
  → Redis DB 3 attribution:{date}
  → DB: analytics.factor_attribution
```

### 8.11 Portfolio Optimization Pipeline (AutoPilot)

```
Daily 17:30 IST (after auto-backtest at 17:00):
  → autopilot_daily task (simulation queue)
  → StrategyAllocator (pure Q-Logic):
    a. Load backtest results + live performance
    b. Tiered filters:
       Emergency: 3-consecutive-loss disable
       Min Sharpe: 0.3 threshold
       Special: pair_trading manual-only, ml_signal requires model
    c. Half-Kelly sizing with correlation penalty
    d. Caps: 30% single strategy×symbol, 50% single strategy type
  → UPDATE strategies table (is_active + risk_budget)
  → PUBLISH config:strategy_updated for changed strategies
  → Redis DB 3: autopilot:snapshot:{date}, autopilot:log:{date}
```

### 8.12 Intra-Day Reconciliation

```
Every 5 min during market hours (09:15-15:30):

Scout side:
  → QuoteValidator (30s polling interval)
  → Calls broker REST get_quote() for open-position symbols
  → Compares live quote with last tick
  → If deviation > threshold: inject correction NormalizedTick

Rider side:
  → reconcile_intraday task (data queue)
  → Tiered approach:
    Tier 1: Open position symbols — every cycle
    Tier 2: Strategy symbols — every 3rd cycle
  → Fetches candles from broker get_historical()
  → Full overwrite of ohlcv_1m rows (NOT merge)
  → Corrections logged to data_quality table
  → Summary on recon:corrections Redis pub/sub
```

### 8.13 Data Quality Pipeline

```
Worker startup health check:
  → run_health_check(): OHLCV row counts, gap detection, staleness
  → Logs warnings for stale data (>2 trading days old)

Nightly:
  → data_quality table records per-symbol metrics
  → Gap detection (missing 1m candles during market hours)
  → Volume validation (zero-volume candle detection)
  → Broker mismatch tracking (DB vs broker REST)
```

---

## 9. API & Frontend Data Flows

### 9.1 API Endpoint Modules (27 mounted)

| Module | Path Prefix | Key Endpoints |
|--------|-------------|---------------|
| `auth.py` | `/auth` | POST login, POST refresh, POST revoke |
| `users.py` | `/users` | CRUD, role management |
| `strategies.py` | `/strategies` | CRUD, enable/disable, hot-reload trigger |
| `orders.py` | `/orders` | GET list, GET detail |
| `trading.py` | `/trading` | POST submit, DELETE cancel, POST close |
| `positions.py` | `/positions` | GET current, GET history |
| `risk.py` | `/risk` | Kill switch, strategy halt/resume |
| `market_data.py` | `/market-data` | Ticks, candles, instruments |
| `analytics.py` | `/analytics` | Performance, attribution, leaderboard |
| `reports.py` | `/reports` | PnL, tax summary, margin [DORMANT] |
| `backtest.py` | `/backtest` | Arena proxy (vectorized, portfolio, stress, ML) |
| `orchestrator.py` | `/orchestrator` | Engine lifecycle, daily-loss-limit tuning |
| `journal.py` | `/journal` | Trade journal entries |
| `intelligence.py` | `/intelligence` | Autopilot, allocation, ML comparison |
| `ml.py` | `/ml` | Models, drift, anomaly, training status |
| `notifications.py` | `/notifications` | Alert preferences, Telegram config |
| `settings.py` | `/settings` | User preferences |
| `admin.py` | `/admin` | System administration |
| `health.py` | `/health` | Service health + DB + Redis + Kafka |
| `ws.py` | `/ws` | WebSocket connection endpoint |
| `fundamentals.py` | `/market-data/fundamentals` | Company data [DORMANT] |
| `options.py` | `/options` | Options chain, Greeks, IV surface |
| `scanner.py` | `/scanner` | Pre-market scan results |
| `sentiment.py` | `/sentiment` | News sentiment scores |

**Dormant endpoints**: `/reports/margin` (no writer), `/market-data/fundamentals/{symbol}` (ingestion script never scheduled).

**Previously unmounted (now fixed)**: `algo_management.py` (mounted at `/algos`) and `queries.py` (mounted at `/queries`, wrapped in try/except for optional `chetak-projections`) — both now imported in `router.py` (verified 2026-03-17 audit).

### 9.2 WebSocket Events

| Event | Direction | Content |
|-------|-----------|---------|
| `order_update` | Server → Client | Order state changes (new, fill, cancel) |
| `position_update` | Server → Client | Position MTM updates |
| `tick` | Server → Client | Real-time price ticks per subscribed symbol |
| `heartbeat` | Bidirectional | Connection keepalive (30s) |
| `decision` | Server → Client | Signal decisions, regime changes |

**Tick relay path**: Redis DB 1 `ticks:*` (pattern subscribe) → forge relay task → WebSocket broadcast to subscribed clients.

### 9.3 Authentication Flow

```
1. POST /auth/login → JWT access token + refresh token
2. Token stored in localStorage
3. Axios interceptor adds Authorization header
4. 401 response → automatic logout + redirect to /login
5. Destructive actions (close positions, kill switch) → PIN challenge
6. Role validation: client-side only (API validates independently)
```

---

## 10. Risk Management & Kill Switch Architecture

### 10.1 Three-Layer Defense-in-Depth

```
┌─────────────────────────────────────────────────────────────────────┐
│                     LAYER 1: Engine Pre-Trade                       │
│                     PreTradeValidator (6 checks, <0.1ms)            │
│                                                                     │
│  quantity > 0 │ position_size │ order_value ₹5L │ price_deviation  │
│  5% │ exposure ₹20L │ duplicate (1s window, strategy_id)           │
├─────────────────────────────────────────────────────────────────────┤
│                     LAYER 2: Engine Realtime Monitor                │
│                     RealTimeMonitor (per-tick)                      │
│                                                                     │
│  Per-strategy: daily P&L limit (-₹50K) │ exposure limit (₹20L)    │
│  Portfolio: max drawdown (10%, min ₹10K peak) │ dead man switch    │
│  Warning zone at 80% of limits (CIRCUIT_BREAKER metric = 1)       │
├─────────────────────────────────────────────────────────────────────┤
│                     LAYER 3: OMS Guard Pipeline                     │
│                     GuardPipeline (10 guards, 1-10ms)               │
│                                                                     │
│  kill_switch │ algo_id │ idempotency │ risk_layer3 │ risk_pipeline│
│  quantity │ wash_trade │ broker_rate_limit │ daily_loss │ margin  │
└─────────────────────────────────────────────────────────────────────┘
```

**Cross-layer redundancy**: Duplicate check exists in both Layer 1 (engine PreTradeValidator, strategy_id scope) and Layer 3 (OMS RiskLayer3, global scope). Quantity check exists in both Layer 1 and Layer 3.

### 10.2 Kill Switch Architecture

**Two kill switch levels**:

| Level | Redis Channel | DB | Scope |
|-------|--------------|-----|-------|
| Global (engine) | `killswitch:state` | 5 | Halts ALL strategies, blocks ALL orders |
| Per-strategy | `killswitch:strategy` | 2 | Halts specific strategy only |

**Global Kill Switch Activation** (`order_reconciliation.py`):
```
1. Trigger switch FIRST (blocks new orders immediately)
2. Set _kill_switch_cancelling = True on both OrderFill + OrderRecon services
3. First pass: cancel all open orders (NEW, SUBMITTED, PARTIAL)
   → Individual try/except per order (errors don't skip remaining)
4. Second pass: sweep for fills received during cancel window
5. Clear _kill_switch_cancelling = False
```

**H-05 Fill Fence**: During cancel sweep (`_kill_switch_cancelling = True`), OrderFillService rejects all incoming fills. This prevents fills from slipping through during the cancel window.

**Bidirectional sync**: Engine `KillSwitchSync._listen()` handles both trigger and reset from OMS. Filters by `source` field to prevent feedback loops.

**Auto-reset rules**: During `_market_open()`, health-monitor-caused halts are cleared (clear SYSTEM halts, preserve RISK halts).

### 10.3 Market-Wide Circuit Breaker (MWCB)

Monitors NIFTY price against opening price:

| Level | Trigger | Action |
|-------|---------|--------|
| Level 1 | NIFTY -10% | Halt all strategies, 45-minute cooling |
| Level 2 | NIFTY -15% | Halt all strategies, 1h45m cooling |
| Level 3 | NIFTY -20% | Halt all strategies, remainder of day |

Opening price set from Redis DB 1 (`ticks:NSE:NIFTY50-INDEX`) during `_market_open()` with first-tick fallback.

### 10.4 OTR Compliance (Sentinel)

```
Sentinel container (standalone asyncio loop):
  → Counts orders submitted in rolling 1-second windows
  → SEBI threshold: OTR < 50 orders/second
  → Alert fires at 40 (80% threshold)
  → Publishes to trading.events.risk Kafka topic
  → Grafana alert for persistence
```

### 10.5 VaR Monitor

```
Every 5 min (compliance queue):
  → compute_portfolio_var task
  → Historical VaR (99% confidence, 250-day lookback)
  → Breach alerts to Redis DB 5
  → Grafana alert for persistence
```

---

## 11. Operational Feasibility

### 11.1 Docker Deployment

**Default stack**: 14 containers (15 with scribe activated)

**Build pipeline**:
```bash
./scripts/build.sh                  # Build deps-base + all services
./scripts/build.sh --deps-only      # Only rebuild shared deps-base
./scripts/build.sh --no-deps        # Only rebuild service images

docker compose -f infrastructure/docker/docker-compose.yml up -d
```

**Boot order** (Docker depends_on + healthchecks):
```
Tier 0: vault, pulse, herald                    (infrastructure)
Tier 1: herald-init (Kafka topics), forge-init (migrations + seed)
Tier 2: scout, forge, brain, arena              (services)
Tier 3: rider, guru, scribe, sentinel           (workers)
Tier 4: visor                                    (frontend)
Tier 5: watchtower, mirror                       (monitoring)
```

### 11.2 Bootstrap Sequence

```bash
bash scripts/bootstrap.sh --password <admin_pw>
```

Bootstrap seeds:
- Admin user with hashed password
- 19 strategies (17 active + 2 inactive: ml_signal, pair_trading)
- Nifty 200 instruments (202 symbols from JSON)
- Redis symbol mappings
- Synthetic OHLCV market data (unless `--skip-market-data`)

### 11.3 Monitoring Stack

```
Prometheus (watchtower) scrapes all services every 10s
  → Grafana (mirror) dashboards
  → 16 alert rules across 7 groups:
    Group 1: Service Availability (ChetakServiceDown)
    Group 2: Error Rates (FeedDropRate, OMSRejectionRate)
    Group 3: Risk Thresholds (Drawdown, DailyLoss, KillSwitch)
    Group 4: Worker Failures
    Group 5: HTTP 5xx Errors
    Group 6: Paper Trading (TickQueue, FillProcessing, StrategyPaused,
             BrokerDisconnected, NoTicks, OrderPublishFailures,
             TickDropRate, GrpcBackpressure)
    Group 7: Infrastructure (HighMemory)
  → Telegram contact point for critical alerts
```

**Monitoring-full profile** adds: Loki (log aggregation), Promtail (log shipping), Tempo (distributed traces), Flower (Celery monitoring), Celery Exporter (task metrics).

### 11.4 CI Pipeline

```bash
bash scripts/ci-local.sh              # Full: lint + QCLAW + ~3200 tests
bash scripts/ci-local.sh --lint-only  # Lint + QCLAW only
bash scripts/ci-local.sh --skip-frontend  # Python-only

# Pre-push hook (git config core.hooksPath .githooks):
#   Runs lint + all tests before every push
```

**Test baseline (18 suites, ~3,200 total)**:
| Suite | Count | Command |
|-------|-------|---------|
| Backend (forge) | 498 | `cd services/backend && pytest tests/ -v` |
| Strategy Engine (brain) | 544 | `cd services/strategy-engine && pytest tests/ -v` |
| Feed Processor (scout) | 168 | `cd services/feed-processor && pytest tests/ -v` |
| Simulation (arena) | 106 | `cd services/simulation && pytest tests/ -v` |
| Worker (rider) | 319 | `cd services/worker && pytest tests/ -v` |
| Frontend (visor) | 673 | `cd services/frontend && npm test` |
| Contract Tests | 95 | `pytest tests/contract/ -v` |
| Strategies | 381 | `cd packages/chetak-strategies && pytest tests/ -v` |
| + 10 more packages | ~416 | Various package test suites |

### 11.5 Operational Scripts

| Script | Purpose |
|--------|---------|
| `scripts/pre-live-check.sh` | 7-section readiness check (containers, endpoints, engine, Redis, DB, paper mode, alerts) |
| `scripts/deploy-strategy.sh` | List/create/enable/disable strategies via forge API |
| `scripts/smoke-test-api.sh` | curl GET endpoints, assert HTTP 200 |
| `scripts/docker-verify.sh` | Build + boot + verify + report |
| `scripts/bootstrap.sh` | First-run setup (admin, strategies, instruments, data) |
| `scripts/ci-local.sh` | Local CI pipeline |
| `scripts/sync-doc-values.sh` | Auto-generate CLAUDE.md tables from code |
| `scripts/deferred-backlog.sh` | Print aged TODO/FIXME items |

---

## 12. Functional Feasibility & Known Gaps

### 12.1 What Works End-to-End (Verified 2026-03-06)

- **Full tick ingestion**: Fyers WebSocket → 103K+ ticks in one session
- **Signal generation**: 8 signals generated from 3 strategies during live market
- **Paper fills**: 7 paper fills succeeded with correct PnL tracking
- **Fill persistence**: Paper fills persisted to DB via Redis Streams
- **Daily lifecycle**: market_open → eod → post_market verified on live market day
- **Docker stack**: 15/15 containers healthy simultaneously
- **4 broker adapters**: Fyers (full auto-login), Zerodha (full), Upstox (full auto-login), Shoonya (full auto-login)

### 12.2 Strategy Coverage (23 total)

**19 builtin equity strategies**:
ema_crossover, macd_momentum, mean_reversion, bollinger_breakout, rsi_adx_trend, supertrend_follow, stochastic_scalper, vwap_momentum, vwap_reversion, momentum_intraday, opening_range_breakout, volume_breakout, gap_and_go, pivot_bounce, mtf_confluence, obv_divergence, chartink_momentum, pair_trading, ml_signal

**4 options strategies**:
covered_call, bull_call_spread, iron_condor, straddle

All strategies declare `regime_affinity` dicts and implement `adjust_for_regime()`. CRISIS regime: affinity=0.0 + `_disabled=True` (dual defense).

### 12.3 Known Gaps

| Gap | Impact | Mitigation |
|-----|--------|-----------|
| Dormant `/reports/margin` endpoint | No margin_snapshot writer exists | Tagged `[DORMANT]` in API_CONTRACT.md |
| Dormant `/market-data/fundamentals/{symbol}` | Ingest script never scheduled | Tagged `[DORMANT]` in API_CONTRACT.md |
| ~~Unmounted `algo_management.py`, `queries.py`~~ | **FIXED** — now mounted at `/algos` and `/queries` in router.py | Verified 2026-03-17 audit |
| GrpcOMSGateway stubs | All NotImplementedError (crashes if OMS_MODE=remote) | Only local mode is used |
| FundsCache default ₹20L | Used until first broker funds fetch (~15 min after boot) | Conservative default, auto-corrects |
| EOD handler runs twice | Pre-scheduled timer fires ~1s before orchestrator phase | Harmless (cancel acks are idempotent) |
| IV Surface, Vectorized Greeks | Registered but pending full activation | Framework in place |
| MarginSimulator approximations | Conservative, not real SPAN margins | FundsCache-injected, covers all orders |

### 12.4 Accepted Architectural Tradeoffs

| Tradeoff | Rationale |
|----------|-----------|
| Redis pub/sub at-most-once for orders | Speed over durability. Outbox pattern catches missed fills. Order loss = missed opportunity, not capital loss |
| Eventual consistency (no 2-phase commit) | DB, Kafka, Redis writes are independent. Outbox sweep reconciles. Simplicity over distributed transactions |
| Paper mode fill simulation is approximate | Fills at current price without order book simulation. Acceptable for signal validation |
| ML models retrained daily, not real-time | GPU-intensive training in nightly batch. Inference is real-time. Drift/anomaly detection catches model staleness |
| Position state in-memory (Redis snapshot backup) | Performance over durability. Redis snapshot + DB fills = full recovery possible |

---

## Appendix A: Redis DB Allocation

| DB | Purpose | Key Patterns |
|----|---------|-------------|
| 0 | Celery/Worker | Celery task results, broker URLs |
| 1 | Feed/Ticks | `tick:{symbol}` (Streams, maxlen=10K), `ticks:*` (pub/sub pattern) |
| 2 | Sessions/Engine | `engine:daily_pnl` (30s TTL), `perf:{sid}:{date}`, `perf:{sid}:daily_returns`, `trade_log:persist` (Stream), `identity:session:{broker}` (HASH), `killswitch:state`, `killswitch:strategy`, `config:strategy_updated`, `decisions:feed` |
| 3 | Cache/Instruments/AutoPilot/Sentiment | `instruments:*`, `autopilot:snapshot:{date}`, `autopilot:log:{date}`, `sentiment:{symbol}` (2h TTL), `attribution:{date}`, `scanner:premarket:{date}`, `bhavcopy:{date}` |
| 4 | ML | `ml:model:{type}:{role}`, `ml:drift_reference:{symbol}`, `ml:accuracy:{model}`, `ml:state:{symbol}` |
| 5 | OMS | `orders:new` (pub/sub), `orders:ack`, `orders:fill`, `orders:cancel`, `orders:cancel_ack`, `orders:updates`, `orders:state`, `orders:stream` (Streams, opt-in), `oms:heartbeat` (3s/8s TTL), `engine:positions:snapshot`, `fills:persist` (Stream) |

**IdentityService (DB 2)**: Scout stores `BrokerSession` via `HSET` (HASH, not STRING). Must read with `HGETALL`, never `GET`. Fields: `broker`, `access_token`, `refresh_token`, `expires_at`, `metadata` (JSON string).

---

## Appendix B: Kafka Topics

| Topic | Partitions | Retention | Compression | Producer | Consumer | Status |
|-------|-----------|-----------|-------------|----------|----------|--------|
| `market-data.ticks` | 6 | 7 days | LZ4 | Scout dispatcher | HistoricalWriter, Scribe | Active |
| `market-data.dlq` | 1 | 30 days | gzip | Scout (dead letters) | Manual review | Active |
| `order-events` | 3 | 30 days | gzip | OMS (EventBus) | Scribe | Active |
| `audit-events` | 1 | 90 days | gzip | AuditLogger (core/audit.py) | Compliance | Active |
| `strategy.signals` | 3 | 7 days | LZ4 | Brain (kafka_producer.py) | Analytics | Active |
| `risk.events` | 1 | 30 days | gzip | Brain (kafka_producer.py) | Sentinel | Active |
| `trading.events.orders` | 3 | 30 days | gzip | EventPublisher (gateway, fill_tracker) | Scribe | Active |
| `trading.events.positions` | 3 | 30 days | gzip | EventPublisher (fill_tracker) | Scribe | Active |
| `trading.events.risk` | 1 | 30 days | gzip | Sentinel | Compliance | Active |
| `trading.events.signals` | 3 | 7 days | LZ4 | EventPublisher | — | Provisioned |
| `trading.events.dlq` | 1 | 90 days | gzip | Scribe (projection errors) | Manual review | Active |

**Topic naming convention**: Hyphens (`order-events`) for EventBus topics, dots (`trading.events.orders`) for EventPublisher topics.

---

## Appendix C: TimescaleDB Schema

**4 schemas, 45 tables** (verified against `infrastructure/timescaledb/init.sql`):

### Schema: `public` (Core Trading — 27 tables)

| Table | Key Columns | Notes |
|-------|-------------|-------|
| `users` | id, username, hashed_password, pin_hash, role, is_admin | PIN-based 2FA |
| `strategies` | id, name, strategy_type, parameters (JSONB), is_active | ALL config in JSONB |
| `strategy_sessions` | id, strategy_id, start, end | Session tracking |
| `orders` | id, strategy_id, symbol, side, quantity, price_paisa, status, product_type, metadata (JSONB) | Prices in paisa (BIGINT×100). algo_id in metadata, NOT own column |
| `fills` | id, order_id, fill_price, fill_qty, broker_fill_id, fill_source | Immutable. fill_source: PAPER/LIVE/BACKTEST |
| `fills_outbox` | id, channel, payload, published_at | At-least-once. NULL published_at = pending |
| `positions` | id, strategy_id, symbol, quantity, avg_entry_price, unrealized_pnl | Recovery snapshots |
| `corporate_actions` | id, symbol, action_type, ex_date, ratio | Splits, dividends, bonuses |
| `broker_credentials` | id, broker, encrypted creds | Broker auth storage |
| `risk_policies` | id, strategy_id, 25 risk config columns | Unified Layer 1-3 limits |
| `strategy_versions` | id, strategy_id, version, params | Strategy parameter versioning |
| `trade_journal` | id, strategy_id, signal, regime, penalties | Signal-level audit log |
| `instruments` | id, symbol, exchange, instrument_type, lot_size | Instrument master data |
| `fundamental_data` | id, symbol, metric, value | Company fundamentals |
| `audit_log` | id, user_id, action, resource, timestamp | User action audit |
| `algo_registry` | id, algo_id, name, status, exchange | SEBI compliance registry |
| `trade_log` | id, strategy_id, symbol, side, entry_price, exit_price, quantity, net_value, fees | net_value = realized PnL |
| `margin_snapshot` | id, strategy_id, segment, used, available | Broker funds snapshots |
| `backtest_results` | id, strategy_id, params, sharpe, max_drawdown | Backtest outputs |
| `walk_forward_results` | id, strategy_id, fold, train_start/end, test_start/end | Walk-forward validation |
| `paper_trading_sessions` | id, strategy_id, start/end, trades, pnl | Paper trading records |
| `monte_carlo_results` | id, strategy_id, percentile, final_equity | Monte Carlo simulation |
| `risk_snapshots` | id, strategy_id, timestamp, snapshot_data | Point-in-time risk state |
| `performance_reports` | id, strategy_id, period, metrics | Periodic performance summaries |
| `options_chain_cache` | id, symbol, expiry, chain_data | Options chain snapshots |
| `order_state_log` | id, order_id, from_state, to_state, reason, timestamp | Event sourcing audit |
| `historical_pnl` | id, strategy_id, date, pnl | Historical PnL records |

### Schema: `market_data` (9 tables — 7 hypertables + 2 regular)

| Table | Chunk Interval | Compression | Retention |
|-------|---------------|-------------|-----------|
| `historical_ticks` | 1 hour | After 4 hours | 90 days |
| `ohlcv_1m` | 1 day | After 7 days | — |
| `ohlcv_5m` | 1 day | After 7 days | — |
| `ohlcv_15m` | 1 week | After 30 days | — |
| `ohlcv_30m` | 1 week | After 30 days | — |
| `ohlcv_1h` | 1 month | After 30 days | — |
| `ohlcv_daily` | 1 month | After 30 days | — |
| `data_quality` | — | — | — |
| `bhavcopy` | — | — | — |

### Schema: `ml_features` (5 tables)

| Table | Purpose |
|-------|---------|
| `feature_vectors` | Per-tick feature matrix (42 dims) + label |
| `download_log` | Data audit trail (symbol, source, dates, gaps, errors) |
| `labels` | Triple barrier labels (symbol, timestamp, label, barrier_hit, return_pct) |
| `models` | Model metadata (version, CV metrics, feature importance, hyperparams) |
| `learning_log` | Daily learning feedback (accuracy, profit_factor, sharpe, degraded flag) |

### Schema: `analytics` (4 tables)

| Table | Purpose |
|-------|---------|
| `strategy_performance` | Daily PnL, trades, win_rate, sharpe, max_drawdown per strategy |
| `parity_fills` | Live vs backtest fill price parity comparison |
| `factor_attribution` | Brinson-Fachler decomposition (allocation, selection, interaction) |
| `sentiment_scores` | FinBERT sentiment per symbol/date with article counts |

**Data conventions**: TIMESTAMPTZ everywhere, NUMERIC(15,2) for prices, TEXT for IDs, JSONB for strategy configs. All hypertables use `compress_segmentby = symbol`.

---

## Appendix D: Celery Beat Schedule

All times IST (UTC+5:30, no DST). 39 scheduled tasks:

| Task | Schedule | Queue | Purpose |
|------|----------|-------|---------|
| `aggregate_ohlcv` (1m) | Every 60s | data | 1-minute candle aggregation |
| `aggregate_ohlcv` (5m) | Every 300s | data | 5-minute candle aggregation |
| `aggregate_ohlcv` (15m) | Every 900s | data | 15-minute candle aggregation |
| `aggregate_ohlcv` (1h) | Every 3600s | data | Hourly candle aggregation |
| `aggregate_ohlcv` (1d) | 15:35 daily | data | Daily candle aggregation |
| `reconcile_orders` | Every 300s | orders | Order/fill cross-verification |
| `sync_instruments` | 08:30 daily | data | NSE symbol refresh |
| `sync_positions` | Every 300s | orders | Position sync with broker |
| `health_check` | Every 120s | maintenance | Worker health monitoring |
| `trigger_compression` | 16:00 daily | maintenance | TimescaleDB chunk compression |
| `retention_cleanup` | Sun 02:00 | maintenance | Old data cleanup |
| `cleanup_old_data` | 03:00 daily | data | 90-day data retention |
| `eod_settlement` | 15:35 daily | orders | End-of-day settlement |
| `download_historical_data` | 16:30 daily | data | Broker OHLCV backfill |
| `detect_data_gaps` | 17:00 daily | data | 7-day gap detection |
| `auto_gap_backfill` | 16:00 daily | data | Gap auto-fill |
| `reconcile_candles` | 17:30 daily | data | Broker reconciliation |
| `apply_corporate_actions` | Sun 04:00 | data | Splits/dividends |
| `auto_backtest` | 17:00 daily | simulation | Auto-backtesting |
| `autopilot_daily` | 17:30 daily | simulation | Strategy allocation |
| `train_models_batch` | 16:00 daily | ml_training | ML model training |
| `daily_learning` | 16:45 daily | ml_training | Self-learning feedback |
| `bulk_historical_download` | 22:00 daily | data | 1-year Yahoo download |
| `train_autonomous_pipeline` | 22:30 daily | ml_training | Autonomous ML training |
| `walk_forward_validate` | 23:00 daily | ml_training | Walk-forward validation |
| `train_hmm_regime` | 23:30 daily | ml_training | HMM regime model |
| `reconcile_intraday` | Every 300s | data | Tiered OHLCV reconciliation |
| `send_eod_summary` | 15:45 daily | notifications | EOD Telegram summary |
| `send_daily_narrative` | 15:50 daily | notifications | Rich performance report |
| `generate_compliance_report` | Fri 16:00 | notifications | SEBI compliance report |
| `download_bhavcopy` | 19:00 daily | data | NSE bhavcopy |
| `compute_attribution` | 16:15 daily | data | Brinson-Fachler decomposition |
| `compute_portfolio_var` | Every 300s | compliance | Portfolio VaR monitoring |
| `run_premarket_scan` | 08:30 daily | data | Chartink momentum scan |
| `score_news_sentiment` | Every 30m (09-16) | data | FinBERT sentiment scoring |
| `persist_fills` | Every 5s | data | Redis Stream → DB fills |
| `persist_trade_log` | Every 5s | data | Redis Stream → DB trade log |
| `snapshot_margin` | Every 5m (09-16) | maintenance | Broker funds snapshot |
| `ingest_fundamentals` | Sun 18:00 | data | Yahoo fundamentals |

---

## Appendix E: Redis Pub/Sub Channels

| Channel | DB | Direction | Message Format | Purpose |
|---------|----|-----------|---------------|---------|
| `orders:new` | 5 | Brain → Forge | JSON OrderRequest | New order submission |
| `orders:ack` | 5 | Forge → Brain | JSON OrderAck | Submission accept/reject |
| `orders:fill` | 5 | Forge → Brain/WS | JSON OrderFill | Fill notification |
| `orders:cancel` | 5 | Brain → Forge | JSON {strategy_id} | EOD cancel all |
| `orders:cancel_ack` | 5 | Forge → Brain | JSON {cancelled, failed} | Cancel result counts |
| `orders:state` | 5 | Forge → Brain/WS | JSON {order_id, from, to} | State transitions |
| `orders:updates` | 5 | Broker → Forge | JSON broker update | Real-time order updates |
| `killswitch:state` | 5 | Bidirectional | JSON {triggered, source, reason} | Global kill switch sync |
| `killswitch:strategy` | 2 | Forge → Brain | JSON {strategy_id, action} | Per-strategy halt/resume |
| `config:strategy_updated` | 2 | Forge → Brain | JSON {strategy_id, params} | Live param hot-reload |
| `identity:token_refreshed` | 2 | Scout → Forge | JSON {broker, token} | Broker token refresh |
| `instruments:updated` | 3 | Syncer → Mapper | JSON {count} | Instrument cache refresh |
| `decisions:feed` | 2 | Brain → WS | JSON {signal, regime} | Dashboard feed |
| `recon:corrections` | — | Rider → subscribers | JSON {symbol, corrections} | OHLCV correction summary |
| `ticks:*` | 1 | Scout → Forge → WS | Pattern subscribe | Real-time tick relay |

**Important**: Redis pub/sub is cross-DB (global channel namespace). Key operations (GET/SET/XADD) are DB-scoped.

---

## Appendix F: Serialization Formats

| Path | Format | Library | Notes |
|------|--------|---------|-------|
| Redis pub/sub (orders) | JSON | `orjson` | Fast serialization, preserves Decimal as string |
| Redis Streams (ticks) | Binary | `BinaryTickCodec` | 40 bytes per tick, custom struct packing |
| Redis Streams (fills) | JSON | `orjson` | Includes all fill metadata |
| Kafka (ticks) | JSON + LZ4 | `orjson` + Kafka LZ4 | Topic-level compression |
| Kafka (events) | JSON + gzip | `orjson` + Kafka gzip | Higher compression for audit |
| gRPC (ticks) | Protobuf | `grpcio` | Strict schema, <200μs |
| WebSocket (ticks) | JSON | `orjson` | Browser-consumable |
| DB (prices) | BIGINT paisa | `asyncpg` | 1 paisa = ₹0.01, avoids float precision issues |
| ML features | numpy array | `numpy` | 8-element float64 for inference, 42 for training |

---

## Appendix G: Prometheus Metrics & Grafana Alerts

### Key Metrics (per service)

**Feed Processor (scout)**:
- `feed_ticks_received_total` — total ticks from broker
- `feed_ticks_dropped_total` — ticks failed validation
- `feed_broker_connected` — gauge (1=connected, 0=disconnected)
- `feed_grpc_backpressure_total` — gRPC stream backpressure events
- `feed_dispatch_latency_seconds` — per-tier dispatch histogram

**Strategy Engine (brain)**:
- `engine_ticks_received_total` — ticks consumed from gRPC
- `engine_ticks_dropped_total` — ticks shed under load
- `engine_tick_queue_size` — current queue depth
- `engine_signals_generated_total` — signals from strategies
- `engine_orders_published_total` — orders sent to OMS
- `engine_order_publish_failures_total` — failed order publishes
- `engine_fills_received_total` — fills from OMS
- `engine_daily_pnl` — aggregate P&L gauge
- `engine_drawdown_current` — current drawdown gauge
- `engine_kill_switch_activations_total` — kill switch triggers
- `engine_strategy_state` — per-strategy gauge (1=active, 0=paused)

**Backend/OMS (forge)**:
- `oms_orders_received_total` — orders entering guard pipeline
- `oms_orders_rejected_total` — orders rejected by guards
- `oms_orders_accepted_total` — orders routed to broker
- `oms_fills_processed_total` — fills recorded
- `http_requests_total` — HTTP request counter (with status label)

**Worker (rider)**:
- `worker_tasks_total` — tasks executed (with task_name label)
- `worker_tasks_failed_total` — task failures

### Grafana Alert Rules (16 rules, 7 groups)

| Alert | Condition | Severity | For |
|-------|-----------|----------|-----|
| ChetakServiceDown | `up{job=~"scout|forge|brain|..."} < 1` | critical | 1m |
| FeedDropRateHigh | Tick drop rate > 5% (5m window) | warning | 5m |
| OMSOrderRejectionRateHigh | Rejection rate > 10% (5m window) | warning | 5m |
| EngineDrawdownHigh | `engine_drawdown_current > 50000` | critical | 2m |
| EngineDailyLossLimitBreached | `engine_daily_pnl < -50000` | critical | 2m |
| KillSwitchActivated | Any activation in 5m | critical | 0m |
| WorkerTaskFailuresDetected | Any failures in 10m | warning | 2m |
| HighErrorRate | HTTP 5xx rate > 1% (5m window) | critical | 5m |
| EngineTickQueueBacklog | Queue > 100 | warning | 1m |
| FillProcessingStopped | No fills in 10m despite orders published | critical | 10m |
| StrategyPaused | Strategy state=0 during market hours | warning | 5m |
| BrokerDisconnected | `feed_broker_connected < 1` | critical | 2m |
| NoTicksReceived | Zero tick rate for 5m | critical | 5m |
| HighOrderPublishFailures | > 3 publish failures in 5m | critical | 0m |
| TickDropRateHigh | Engine dropping > 10% of ticks | warning | 5m |
| GrpcBackpressureHigh | gRPC backpressure events detected | warning | 5m |
| HighMemoryUsage | Process RSS > 1GB | warning | 5m |

All alerts route to Telegram contact point for critical notifications.

---

## Appendix H: Strategy Registry

### 19 Builtin Equity Strategies

| # | Strategy | Type | Key Indicators | Regime Affinity (best) |
|---|----------|------|----------------|----------------------|
| 1 | `ema_crossover` | Trend | EMA 9/21 crossover | TRENDING: 1.0 |
| 2 | `macd_momentum` | Trend | MACD histogram + signal | TRENDING: 1.0 |
| 3 | `mean_reversion` | Mean Rev | Bollinger Bands + RSI | LOW_VOL_RANGE: 1.0 |
| 4 | `bollinger_breakout` | Breakout | BB squeeze + expansion | HIGH_VOL: 0.8 |
| 5 | `rsi_adx_trend` | Trend | RSI 14 + ADX 14 | TRENDING: 1.0 |
| 6 | `supertrend_follow` | Trend | ATR-based supertrend | TRENDING: 1.0 |
| 7 | `stochastic_scalper` | Scalp | Stoch K/D + volume | NORMAL: 0.9 |
| 8 | `vwap_momentum` | Momentum | VWAP + volume ratio | NORMAL: 0.8 |
| 9 | `vwap_reversion` | Mean Rev | VWAP deviation | LOW_VOL_RANGE: 0.9 |
| 10 | `momentum_intraday` | Momentum | EMA + volume + ATR | TRENDING: 0.9 |
| 11 | `opening_range_breakout` | Breakout | First 15-min range | HIGH_VOL: 0.8 |
| 12 | `volume_breakout` | Breakout | Volume spike + EMA | HIGH_VOL: 0.8 |
| 13 | `gap_and_go` | Gap | Daily OHLC + volume | NORMAL: 0.8 |
| 14 | `pivot_bounce` | Support/Res | Daily pivots + RSI | NORMAL: 0.8 |
| 15 | `mtf_confluence` | Multi-TF | EMA across 1m/5m/15m/1h | TRENDING: 1.0 |
| 16 | `obv_divergence` | Volume | OBV + price divergence | NORMAL: 0.8 |
| 17 | `chartink_momentum` | Scanner | Chartink + technical | NORMAL: 0.8 |
| 18 | `pair_trading` | Stat Arb | Z-score of price ratio | LOW_VOL_RANGE: 1.0 |
| 19 | `ml_signal` | ML | Model prediction + confidence | NORMAL: 0.8 |

### 4 Options Strategies

| # | Strategy | Legs | Key Feature |
|---|----------|------|-------------|
| 20 | `covered_call` | 2 (equity + OTM call) | Income on existing position |
| 21 | `bull_call_spread` | 2 (buy ATM + sell OTM) | Defined-risk bullish |
| 22 | `iron_condor` | 4 (put spread + call spread) | Range-bound, premium collection |
| 23 | `straddle` | 2 (ATM call + ATM put) | Volatility play, direction-neutral |

### Regime Affinity Matrix (5 regimes × strategy class)

| Regime | Trend Strategies | Mean Rev | Breakout | Scalp/Momentum | CRISIS (all) |
|--------|-----------------|----------|----------|----------------|-------------|
| TRENDING | 1.0 | 0.3 | 0.6 | 0.7 | 0.0 |
| HIGH_VOL | 0.6 | 0.5 | 0.8 | 0.5 | 0.0 |
| LOW_VOL_RANGE | 0.3 | 1.0 | 0.4 | 0.6 | 0.0 |
| CRISIS | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| NORMAL | 0.8 | 0.7 | 0.7 | 0.8 | 0.0 |

**CRISIS defense is dual**: Static affinity = 0.0 (multiplicative penalty → qty=1 floor) AND `adjust_for_regime()` sets `_disabled=True` (on_tick returns None). Both must be present to fully suppress.

**Adaptive factor** auto-adjusts after 50 trades per (strategy, regime) pair: win_rate < 0.3 → tighten (0.1 floor), win_rate > 0.7 → loosen (1.3 cap).

---

---

## 13. Deep Audit Findings (2026-03-17)

6-agent parallel audit across wiring, trading correctness, tests, logging/self-healing, industry practices, and security/SEBI compliance.

### 13.1 CRITICAL Findings (6)

| # | Category | Finding | File | Fix |
|---|----------|---------|------|-----|
| C-1 | Trading | **4/8 ML features dead zeros** — `_extract_features()` uses phantom keys (`ema_fast`, `ema_slow`, `bb_bandwidth`, `price_change_pct`, `volatility`) that IndicatorEngine never produces. All return 0.0 from `.get()` defaults. AnomalyDetector/DriftMonitor at 50% capacity. | `tick_evaluation.py:370-386` | Map to actual keys: `ema_9`/`ema_21`, compute `bb_bandwidth = (bb_upper - bb_lower) / bb_middle`, derive others from available indicators |
| C-2 | Trading | **OrderRequest drops `product_type`** on sizing reconstruction. CNC silently becomes MIS (forced squareoff). `metadata` replaced instead of merged. | `signal_service.py:207-222` | Add `product_type=order.product_type`, merge: `metadata={**(order.metadata or {}), **decision_context}` |
| C-3 | Trading | **Incorrect `from_state` audit trail** for fast-fill orders. Records SUBMITTED when actual state is NEW. SEBI requires accurate order state tracking. | `order_fill.py:176-180` | Use `from_state = prev_status` (already captured at line 146) |
| C-4 | Security | **Broker webhook NO authentication**. `POST /webhooks/{broker}/orders` accepts arbitrary payloads — can inject fake fills into OMS. | `trading.py:474-505` | Add HMAC signature verification or service auth + rate limiting |
| C-5 | Security | **AlgoId guard fails OPEN** when DB unavailable. `_validator is None` -> returns None (pass). SEBI requires algo_id on EVERY order. | `adapters.py:75-77` | Fail-closed: reject order when `_validator is None` |
| C-6 | Resilience | **RedisManager no runtime reconnect**. Connection drop cascades to all services. No `retry_on_error`, no `health_check_interval`. | `redis_manager.py` | Add redis-py retry config + health check interval |

### 13.2 HIGH Findings (16)

| # | Category | Finding | File |
|---|----------|---------|------|
| H-1 | Wiring | `FillQualityScorer` instantiated (`engine.py:215`) but never called — orphaned | `engine.py` |
| H-2 | Trading | `pm` used outside guard block (`signal_service.py:224`) — `AttributeError` if strategy returns explicit qty | `signal_service.py` |
| H-3 | Trading | `pair_trading.py` doesn't use shared indicator pattern — backtesting inconsistency | `pair_trading.py` |
| H-4 | Trading | `RealTimeMonitor` missing per-strategy drawdown check (only portfolio-level) | `realtime_monitor.py` |
| H-5 | Trading | OTR `GROUP BY mod_count` splits single algo into multiple groups | `otr_calculator.py:86` |
| H-6 | Wiring | Sentiment computed every 30m but signal_service never reads it (TODO at line 179) | `signal_service.py` |
| H-7 | Wiring | 3 widgets registered but invisible: `signals`, `margin-gauge`, `pnl-calendar` | `widget-registry.ts` |
| H-8 | Security | Hardcoded `"admin123"` in App.tsx, monitor/config.py, bot.py | Multiple |
| H-9 | Security | Manual API orders (`POST /trading/orders`) bypass entire OMS guard pipeline — no algo_id, kill switch, risk checks | `trading.py:87-125` |
| H-10 | Security | Redis deployed without password authentication | `docker-compose.yml` |
| H-11 | Security | JWT error leaks internal token validation details: `Invalid token: {e}` | `auth.py:213` |
| H-12 | Security | Debug `/api/v1/debug/pool-stats` endpoint has no authentication | `main.py:1053` |
| H-13 | Security | Default PIN `1234` + Docker JWT secret not in auth blocklist | `config.py`, `docker-compose.yml` |
| H-14 | Logging | 12 bare `except:` in telegram-bot catching SystemExit/KeyboardInterrupt | `bot.py` |
| H-15 | Tests | No Redis Stream contract test for `fills:persist`/`trade_log:persist` stream names | Missing |
| H-16 | Tests | No champion/challenger promotion decision test (20-day/100-pred criteria) | Missing |

### 13.3 Exception Handling & Self-Healing Assessment

**Excellent (gold standard)**:
- Fill processing supervisor (MAX_RESTARTS=5, DLQ, per-fill isolation)
- Guard pipeline fail-closed (exception -> automatic rejection with audit trail)
- Daily orchestrator per-step isolation (13 independent try/except blocks)
- Feed processor 5-phase shutdown with data-loss metrics
- Celery BaseTaskWithRetry (exponential backoff + jitter)
- Staleness watchdog (15s/60s, market-hours only, full teardown + reconnect)

**Gaps**:
- `handle_signal()` await for entry signals NOT wrapped — one strategy failure kills remaining strategies in tick
- MetaLabeler `evaluate()` and `mark_to_market()` not wrapped
- No supervisor for backend background tasks (heartbeat, funds fetch, outbox sweep)
- KafkaProducerManager has no runtime reconnect; `fire_and_forget()` silently loses messages
- HistoricalWriter daemon thread has no graceful flush on worker shutdown

### 13.4 Test Coverage Assessment

**~3,200 tests across 18 suites. Contract tests: 9 files, ~95 tests. Integration tests: 10 files.**

**Strong coverage**:
- All 6 orchestrator phases have test coverage (24 tests)
- Order pipeline integrity tests reproduce exact serialization code
- Redis channel consistency tests use real source-code grep
- Decimal/float boundary tests encode lessons from live crashes
- StrategyAllocator emergency/Sharpe/Kelly filters fully tested

**Missing test coverage**:
| Gap | Risk |
|-----|------|
| No Redis Stream key contract test (`fills:persist`/`trade_log:persist`) | Stream name mismatch silently loses all fill persistence |
| No champion/challenger promotion decision test | Accuracy comparison logic (20-day, 100 preds) untested |
| No IdentityService HASH data type contract test | GET vs HGETALL was a real production bug |
| No kill switch end-to-end flow test | Activate -> cancel -> fence -> ack -> resume tested only in isolation |
| No Celery task name contract test | Beat schedule names must match decorators |
| No config hot-reload end-to-end test | `config:strategy_updated` pub/sub untested |
| No MWCB -> engine halt cascade test | MWCB triggers tested, cascade to strategy halt not |

### 13.5 Industry Practices Scorecard

| Area | Rating |
|------|--------|
| QCLAW Architecture | **INDUSTRY STANDARD** — clean layering with hook enforcement |
| Event Sourcing + CQRS | **ABOVE AVERAGE** — Kafka+outbox, scribe projection ready |
| Risk Management (3-layer) | **ABOVE AVERAGE** — dual kill switch, fill fence, fail-closed guards |
| ML Pipeline (PurgedCV, scoring) | **ABOVE AVERAGE** — de Prado methods, proper scoring rules |
| Data Pipeline (TimescaleDB) | **INDUSTRY STANDARD** — correct aggregation chain, hypertable partitioning |
| Observability (Prom+Grafana) | **ABOVE AVERAGE** — 16 alert rules, optional OTel, structured logging |
| Testing (~3,200 tests) | **ABOVE AVERAGE** — comprehensive unit + contract + integration |
| Chaos Engineering | **GAP** — no fault injection framework |
| Model Explainability | **GAP** — feature_importance only, no SHAP/LIME |
| Canary Deployment | **GAP** — Docker all-or-nothing |
| Incident Response Runbook | **GAP** — operational checklists exist, no formal failure runbook |
| Historical Regression Testing | **GAP** — backtesting exists, no golden-dataset regression suite |

### 13.6 SEBI Compliance Assessment

| Requirement | Status | Notes |
|------------|--------|-------|
| algo_id on all orders | **PARTIAL** | Engine orders stamped. Manual API orders bypass OMS pipeline. AlgoId guard fails open when DB down. |
| OTR monitoring (< 50) | **PASS** | Sentinel container, 60s windows, auto-halt on breach |
| Kill switch functional | **PASS** | Admin + PIN protected. Cancel sweep + fill fence. Bidirectional sync. |
| Audit trail | **PASS** | `order_state_log` table + `audit-events` + `order-events` Kafka topics |
| Order timestamps | **PASS** | TIMESTAMPTZ on all tables, Kafka events carry timestamps |

---

## 14. External Audits Cross-Reference (2026-03-17)

Three independent audits were conducted and cross-verified against source code via 8 deep-dive agents.

### 14.1 Audit Sources

| Source | Scope | Key Output |
|--------|-------|------------|
| Internal 6-agent deep audit | Wiring, trading, tests, logging, industry, security | 6 CRITICAL + 16 HIGH (Section 13) |
| External text audit | Architecture, code quality, 31 enhancement proposals | 5 already fixed, 5 wrong claims, 2 not recommended |
| Perplexity PDF audit (7 pages) | Scorecard 7.5/10, risk heatmap, feasibility verdict | Production readiness 5/10, ~490 except blocks flagged |

### 14.2 Architecture Scorecard (from PDF)

| Dimension | Score | Assessment |
|-----------|-------|------------|
| Architecture Design | 9/10 | QCLAW layering, event sourcing, CQRS — industry-leading for a single-developer platform |
| Code Quality | 7/10 | ~460 broad `except Exception` blocks (most log properly, none swallow silently) |
| Test Coverage | 8/10 | ~3,200 tests across 330 test files, 18 suites |
| Trading Logic | 8/10 | 23 strategies, 10-guard OMS pipeline, 3-layer risk |
| ML Pipeline | 7/10 | Full pipeline built (PurgedCV, Bayesian hyperopt, scoring rules) but not live-validated |
| Frontend | 6/10 | *Excluded from this analysis per user instruction* |
| Infra/DevOps | 7/10 | Docker working, CI present, CD pipeline scaffolded but incomplete |
| Security | 7/10 | Webhook auth missing, Redis no password, but Semgrep SAST + pip-audit + Trivy present |
| Documentation | 8/10 | 18 CLAUDE.md files, comprehensive specs, ADRs, data flow docs |
| Production Readiness | 5/10 | Paper trading verified (103K ticks, 7 fills), real money not tested |

### 14.3 Already Fixed / Implemented (5 items)

| Text Audit Proposal | Evidence |
|---------------------|----------|
| E1.1 Decimal precision | `chetak-analytics-common/fill_math.py` uses `Decimal` throughout |
| E2.4 API rate limiting | `oms/guards/broker_rate_limiter.py` — in guard chain since Phase E1 |
| E3.5 Celery Beat scheduling | `celery_app.py` has 39 scheduled tasks |
| E4.4 Redis pipeline batching | `KafkaProducerManager.fire_and_forget()` uses batched producers |
| E5.1 Hot-reload config | `config:strategy_updated` pub/sub with bounds validation |

### 14.4 Claims Verified WRONG (5 items)

| PDF/Text Claim | Reality | Proof |
|----------------|---------|-------|
| "No staging/production Docker Compose" | `docker-compose.prod.yml` EXISTS (67 lines) | `infrastructure/docker/docker-compose.prod.yml` |
| "Individual service Dockerfiles not found" | 16 Dockerfiles found across services | `services/*/Dockerfile`, `infrastructure/docker/Dockerfile.*` |
| "No runbook" | Forward-test runbook EXISTS | `docs/plans/forward-test-runbook.md` |
| "27 strategies (23+4)" | Actually 23 (19 builtin + 4 options) | `grep -r "@register_strategy" packages/ | wc -l` = 23 |
| "282 test files" | Actually 330 test files | `find . -name 'test_*.py' -o -name '*_test.py' | wc -l` = 330 |

### 14.5 Not Recommended After Code Analysis (2 items)

| Proposal | Rationale for Rejection |
|----------|------------------------|
| E2.3 RS256 JWT | Single-service auth (forge only). RS256 adds key management overhead with no benefit. HS256 appropriate. |
| E3.1 Kafka RF=3 | Requires 3+ Kafka brokers. Adds significant infra cost for single-VPS deployment. Defer to cloud. |

### 14.6 New Enhancement Proposals (validated)

| # | Severity | Finding | Source |
|---|----------|---------|--------|
| H-17 | HIGH | Split `main.py` (1,195 lines) into lifespan + listeners + slim main | Text audit |
| H-18 | HIGH | ~460 `except Exception` blocks need severity classification | PDF audit |
| H-19 | HIGH | CD pipeline deployment steps commented out — not production-usable | PDF audit |
| H-20 | HIGH | ML pipeline "BUILT, NOT LIVE" — no real model performance on market data | PDF audit |
| H-21 | HIGH | Kafka consumer group lag alerting (zero monitoring) | Text audit |
| M-5 | MEDIUM | `postgres.py` 1,002 lines — god file, needs decomposition | PDF audit |
| M-6 | MEDIUM | MyPy not enforced in CI | PDF audit |
| M-7 | MEDIUM | Kafka PLAINTEXT (no TLS/SASL) — accepted for Docker internal network | PDF audit |
| M-8 | MEDIUM | No mutation testing framework (deferred) | PDF audit |
| M-9 | MEDIUM | k6 load tests missing; Locust present (deferred) | PDF audit |

### 14.7 Pre-Live Feasibility Roadmap (from PDF Section 6)

| Step | Requirement | Code-Verified Status |
|------|-------------|---------------------|
| 1 | Fix all CRITICAL findings | 6 findings identified, fixes designed (Section 13) |
| 2 | Redis AUTH + TLS internal | Redis no password (H-10), Kafka PLAINTEXT (M-7) |
| 3 | Webhook authentication | Broker webhook has no HMAC/auth (C-4) |
| 4 | CD pipeline operational | Structure exists but deployment steps commented out (H-19) |
| 5 | ML model live validation | Pipeline built, never run on real market data (H-20) |
| 6 | Staging environment | `docker-compose.prod.yml` exists, needs staging profile |
| 7 | Load test with realistic tick volume | Locust exists, benchmark shows 31K tps capacity |
| 8 | Incident response runbook | Forward-test runbook exists, formal failure runbook is a gap |

### 14.8 Architecture Gaps — Missing ADRs (4)

| ADR | Topic | Status |
|-----|-------|--------|
| ADR-010 | Consolidate Alembic migration directories | Created (2026-03-17) |
| ADR-011 | AlertManager → Grafana unified alerting | Created (2026-03-17) |
| ADR-012 | asyncpg over SQLAlchemy for DB access | Created (2026-03-17) |
| ADR-013 | CPU-only ML pipeline (no GPU requirement) | Created (2026-03-17) |

See `docs/AUDIT_REPORT_2026_03_17.md` for the full consolidated report with fix prioritization roadmap.

---

## End of Document

**Total scope covered**:
- 12 services/pods traced end-to-end
- 4 primary real-time flows (tick, signal, order, fill) with function-level detail
- 6-phase daily lifecycle with 13 pre-market steps
- 13 data pipelines with timing and dependencies
- Full autonomous ML lifecycle: training -> inference -> outcome recording -> degradation detection -> retraining -> champion/challenger shadow -> promotion (Section 8.5)
- Deep audit findings: 6 CRITICAL + 21 HIGH + industry practices scorecard (Section 13)
- External audits cross-reference: architecture scorecard, wrong claims, pre-live roadmap (Section 14)
- 45 DB tables across 4 schemas
- 11 Kafka topics with producers/consumers
- 15 Redis pub/sub channels
- 39 Celery Beat tasks
- 16 Grafana alert rules
- 23 strategies with regime affinity matrix
- 10-guard OMS pipeline
- 3-layer defense-in-depth risk architecture
- Known gaps and accepted tradeoffs documented
