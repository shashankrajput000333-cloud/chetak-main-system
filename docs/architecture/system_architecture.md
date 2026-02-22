# Chetak Trading Platform — Complete System Architecture

How the entire system works, from infrastructure boot to live trading to daily shutdown.

---

## System Overview

```mermaid
graph TB
    subgraph Infrastructure
        PG["vault (PostgreSQL/TimescaleDB)"]
        Redis["pulse (Redis)"]
        Kafka["herald (Kafka KRaft)"]
    end

    subgraph Services
        FP["scout — Feed Processor (Pod 4)"]
        BE["forge — Backend & OMS (Pod 5)"]
        SE["brain — Strategy Engine (Pod 6)"]
        WK["rider/guru/scribe — Workers"]
        FE["arena — Frontend Dashboard"]
        TB["telegram-bot"]
    end

    subgraph Shared Packages
        IC["chetak-infra-common"]
        MD["chetak-models"]
        BC["chetak-broker-common"]
        CC["chetak-config-common"]
        ST["chetak-strategies"]
        AN["chetak-analytics-common"]
    end

    FP -->|gRPC stream| SE
    SE -->|Redis orders| BE
    BE -->|Broker SDK| Broker["Zerodha / Fyers / Upstox"]
    BE -->|fills via Redis| SE
    SE -->|Kafka events| Kafka
    Kafka -->|consume| WK
    WK -->|write| PG
    FE -->|REST + WebSocket| BE
    TB -->|API| BE
```

---

## 1. Infrastructure Boot (`docker compose up`)

All services depend on three foundational stores:

| Store | Container | Purpose |
|---|---|---|
| **vault** | PostgreSQL + TimescaleDB | Strategies, risk policies, trades, PnL, OHLCV history |
| **pulse** | Redis (6 databases) | Session cache, positions, kill switch, Pub/Sub, Celery broker |
| **herald** | Kafka (KRaft mode) | Event sourcing, order audit trail, tick replay |

**Init containers** run Alembic migrations (`alembic upgrade head`) before any app containers start.

---

## 2. Microservice Startup (in dependency order)

### A. Backend & OMS — `forge` (Pod 5)

[main.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/backend/src/main.py)

```mermaid
sequenceDiagram
    participant Main as forge/main.py
    participant DB as PostgreSQL
    participant R as Redis
    participant K as Kafka
    participant Broker as Broker SDK

    Main->>DB: AsyncPG connection pool
    Main->>R: Redis pool (multi-DB)
    Main->>K: KafkaProducerManager.start()
    Main->>Broker: Initialize broker adapters
    Main->>Main: Start ASGI (FastAPI) server
    Note over Main: Ready on :8000
```

- **OMS Gateway**: Receives orders from the strategy engine via Redis, routes to broker, handles fills
- **Intraday Sync (Phase 11)**: Consumes broker Websocket updates (orders:updates) and Webhook posts (/webhooks) for real-time <10ms drop-proof alignment.
- **Portfolio Margin (Phase 12)**: `MarginSimulator` intercepts draft orders, maintaining a shadow book to compute precise Greek impacts and Span margin offsets.
- **Idempotency**: TTL-aware `OrderedDict` prevents duplicate order submission and ensures clean ingestion of 3-tier sync streams.
- **Reconciliation**: Aggregates filled orders by symbol for broker-internal position comparison
- **WebSocket**: Real-time position/PnL streaming to the frontend dashboard

### B. Feed Processor — `scout` (Pod 4)

[main.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/feed-processor/src/main.py)

```mermaid
sequenceDiagram
    participant Broker as Broker WebSocket
    participant Adapter as BrokerAdapter
    participant Proc as FeedProcessor
    participant gRPC as gRPC Server :50061
    participant Redis as Redis PubSub

    Broker->>Adapter: Raw tick (JSON/binary)
    Adapter->>Adapter: normalize() → NormalizedTick
    Adapter->>Proc: tick_queue.put(tick)
    Proc->>Proc: validate + dedup + gap detect
    Proc->>gRPC: StreamTicks (server streaming)
    Proc->>Redis: PUBLISH tick:{symbol}
```

- **Broker adapters**: Zerodha (KiteTicker), Fyers, Upstox — each inherits from [BrokerAdapterBase](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/feed-processor/src/broker_adapters/base.py)
- **Normalization**: All brokers emit a uniform `NormalizedTick(symbol, timestamp_ms, price, volume, bid, ask, sequence)`
- **IdentityService**: Centralized token leasing replaces per-adapter credential management
- **Heartbeat Watchdog**: Detects silent feed failures within 5s and auto-reconnects

### C. Strategy Engine — `brain` (Pod 6)

[engine.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/engine.py) — the heart of the platform

```mermaid
sequenceDiagram
    participant gRPC as GrpcTickConsumer
    participant Queue as tick_queue (10K)
    participant Engine as StrategyExecutionEngine
    participant Strat as Strategy.on_tick()
    participant Risk as PreTradeValidator
    participant Pub as OrderPublisher
    participant PM as PositionManager
    participant KS as KillSwitch

    gRPC->>Queue: NormalizedTick
    Engine->>Queue: drain ticks
    Engine->>Engine: mark_to_market (all open positions)
    Engine->>Strat: on_tick(tick, indicators)
    Strat-->>Engine: Signal (BUY/SELL/HOLD)
    Engine->>Risk: pre_trade_check(order)
    Risk-->>Engine: PASS / REJECT
    Engine->>Pub: publish_order(order)
    Note over Pub: Redis → OMS Gateway
    Pub-->>PM: on_fill(fill) [async]
    Engine->>KS: check drawdown/exposure
```

**Key components instantiated in `__init__`:**

| Component | Purpose |
|---|---|
| `StrategyExecutionEngine` | Main tick loop, strategy dispatch, signal handling |
| `PositionManager` (per strategy) | Track entries, exits, PnL (all Decimal math via `precision.py`) |
| `PreTradeValidator` | Max position size, order value, price deviation, exposure checks |
| `MarginSimulator` | Simulated pre-trade verification of Portfolio Greeks (Delta) and Span Margin (Phase 12) |
| `RealTimeMonitor` | Continuous drawdown/exposure checking, triggers kill switch |
| `KillSwitch` | Emergency halt with reason tracking, auto-triggers squareoff |
| `IdentityService` | Broker token leasing + proactive refresh |
| `PositionRectifier` | Auto-detects and fixes broker-internal position discrepancies |
| `IndicatorEngine` | Shared indicator computation (EMA, MACD, RSI, ATR, VWAP, etc.) |
| `AdaptiveSizer` | Kelly/Vol-adjusted position sizing with drawdown scaling |
| `ModelServer` | Redis-backed ML model inference |

### D. Workers — `rider`, `guru`, `scribe`, `sentinel`

| Worker | Role | Key Tasks |
|---|---|---|
| **rider** (Celery Beat) | Scheduler | CRON jobs: EOD reports, maintenance, notifications |
| **guru** (ML worker) | Training | Remote model training, drift detection |
| **scribe** (Projections) | Event → DB | Kafka consumer → materialize fills/PnL into TimescaleDB |
| **sentinel** (Compliance) | Compliance | SEBI audit logs, order trail, regulatory reports |

---

## 3. Daily Trading Lifecycle

The [DailyOrchestrator](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/lifecycle/daily_orchestrator.py) runs as a timer-based state machine with pluggable `MarketCalendar`:

```mermaid
stateDiagram-v2
    [*] --> OVERNIGHT
    OVERNIGHT --> PRE_MARKET : 06:00 IST
    PRE_MARKET --> PRE_OPEN : 09:10 IST
    PRE_OPEN --> MARKET_OPEN : 09:15 IST
    MARKET_OPEN --> EOD : 15:15 IST
    EOD --> POST_MARKET : 15:30 IST
    POST_MARKET --> OVERNIGHT : 22:00 IST
```

### 06:00 — PRE_MARKET
1. Reset daily counters (PnL, performance, health)
2. Conditional kill switch auto-resume (only `system:shutdown`/`eod` — risk halts persist)
3. Reset ML monitors (drift, anomaly)
4. Clear indicator cache + pre-trade duplicate tracker
5. Reload strategies from DB (hot-swap: deploy new, undeploy removed)
6. Reload risk policies
7. **Start IdentityService** (broker token management)
8. **Run InstrumentSyncer** (daily MDaaS pipeline to Redis)
9. Refresh fundamental data cache

### 09:10 — PRE_OPEN
1. **Warmup**: Load last N historical candles → feed into IndicatorEngine
2. **Update tick subscriptions** (gRPC consumer → Feed Processor)
3. **Position recovery** (restore from Redis snapshot if engine restarted)

### 09:15 — MARKET_OPEN
1. Set all strategies to `ACTIVE`
2. Start the main tick evaluation loop
3. Publish `MARKET_OPEN` lifecycle event to Kafka

### During Market Hours (09:15 → 15:15) — The Tick Loop

```
for each tick from gRPC:
    1. Load shedding guard (if queue > 100, drain to 10, MTM last tick per symbol)
    2. mark_to_market(tick) on all open positions for this symbol
    3. RealTimeMonitor.on_tick() → check drawdown/exposure → kill switch
    4. For each strategy subscribed to this symbol:
        a. IndicatorEngine.update(tick) → compute EMA, MACD, RSI, ATR, etc.
        b. strategy.on_tick(tick, indicators) → returns Signal
        c. If Signal is BUY/SELL:
            i.  PreTradeValidator.check(order) → size, value, deviation, exposure
            ii. PositionManager.calculate_quantity() → Kelly/Vol sizing
            iii. AdaptiveSizer.adjust() → scale down if in drawdown
            iv. OrderPublisher.publish(order) → Redis → OMS → Broker
    5. Trailing stops + exit manager evaluate open positions
    6. Fills arrive async: pm.on_fill(fill) → update positions (all Decimal math)
```

### 15:15 — EOD
1. Record daily PnL snapshots
2. Square off all open positions (with 30s timeout + engine halt on failure)
3. **5-second grace period** to drain remaining fills before shutdown

### 15:30 — POST_MARKET
1. Deactivate all strategies → `PAUSED`
2. Stop gRPC tick consumer
3. Publish daily performance report to Redis
4. **Stop Intraday Polling Loop**
5. **Run PositionRectifier** → detect and fix broker-internal discrepancies
6. **Stop IdentityService**

### 22:00 — OVERNIGHT
1. Log daily summary (trades, PnL, Sharpe)
2. Clear indicator buffers (will rewarm at 09:10)

---

## 4. Data Flow: Tick → Order → Fill → PnL

```mermaid
flowchart LR
    A["Broker WebSocket"] -->|raw tick| B["Feed Processor"]
    B -->|NormalizedTick| C["gRPC Stream"]
    C -->|tick_queue| D["Strategy Engine"]
    D -->|Signal| E["PreTradeValidator"]
    E -->|OrderRequest| F["OrderPublisher"]
    F -->|Redis| G["OMS Gateway"]
    G -->|Broker SDK| H["Broker API"]
    H -->|fill| G
    G -->|Redis fill_queue| D
    D -->|on_fill| I["PositionManager"]
    I -->|PnL update| J["PortfolioState"]
    D -->|Kafka event| K["Projections Worker"]
    K -->|write| L["TimescaleDB"]
```

---

## 5. Shared Package Architecture

```
packages/
├── chetak-infra-common/        # Redis, Kafka, IdentityService, InstrumentSyncer, precision.py
├── chetak-models/              # MarketCalendar (ABC + India/US/Crypto), data models
├── chetak-broker-common/       # Broker adapter interfaces
├── chetak-config-common/       # Logging, tracing, config management
├── chetak-strategies/          # Position sizing (Kelly, fractional, vol-adjusted)
├── chetak-analytics-common/    # Fill math (PnL, slippage, avg price)
├── chetak-events/              # Event schemas for Kafka
├── chetak-features/            # Feature engineering for ML models
├── chetak-projections/         # CQRS projection handlers
├── chetak-risk-common/         # Risk policy models
└── chetak-stubs/               # gRPC protobuf stubs
```

**Key new modules (Phase 5):**

| Module | Package | Purpose |
|---|---|---|
| [identity_service.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/identity_service.py) | `chetak-infra-common` | Token leasing, proactive refresh, rate-limit protection |
| [instrument_sync.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/instrument_sync.py) | `chetak-infra-common` | Daily MDaaS: broker API → normalize → Redis |
| [kafka_config.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/kafka_config.py) | `chetak-infra-common` | Topic-class-aware Kafka producer/consumer configs |
| [precision.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-infra-common/src/chetak_infra_common/precision.py) | `chetak-infra-common` | Decimal math: `to_money`, `pnl_diff`, `bps` |
| [market_calendar.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/packages/chetak-models/src/chetak_models/market_calendar.py) | `chetak-models` | ABC + India/US/Crypto calendars |
| [auto_rectifier.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/strategy-engine/src/positions/auto_rectifier.py) | `strategy-engine` | Position discrepancy detection + synthetic fill injection |
| [margin_simulator.py](file:///C:/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system/services/backend/src/oms/risk/margin_simulator.py) | `backend/oms` | Pre-Trade portfolio Delta/Span validation |

---

## 6. Risk Architecture

```mermaid
graph TD
    A["Every Tick"] --> B["RealTimeMonitor"]
    B --> C{"Drawdown > limit?"}
    C -->|Yes| D["KillSwitch.halt_engine()"]
    B --> E{"Exposure > max?"}
    E -->|Yes| D
    D --> F["Emergency Squareoff"]
    F --> G{"Completed?"}
    G -->|Timeout| H["ENGINE LOCKED"]
    G -->|Success| I["Positions flat"]

    J["New Order"] --> K["PreTradeValidator"]
    K --> L{"Position size OK?"}
    K --> M{"Order value OK?"}
    K --> N{"Price deviation OK?"}
    K --> O{"Total exposure OK?"}
    L & M & N & O -->|All pass| P["Publish Order"]
    L & M & N & O -->|Any fail| Q["REJECT"]
```

**Kill switch halt reasons** (persist across restarts):
- `system:shutdown`, `eod`, `system:post_market` → auto-cleared next morning
- `daily_loss_limit`, `max_drawdown`, `manual_halt` → **requires manual override**

---

## 7. Redis Database Layout

| DB | Purpose | Key Patterns |
|---|---|---|
| 0 | Celery broker + general | `celery-task-meta-*` |
| 1 | Sessions + positions | `engine:positions:*`, `engine:daily_report:*`, `engine:fill_dlq` |
| 2 | Identity service | `identity:session:*`, `identity:lock:*` |
| 3 | Instruments | `instruments:{exchange}:{symbol}` |
| 4 | ML models | `ml:model:*`, `ml:features:*` |

---

## 8. Configuration Hot Reload

```mermaid
sequenceDiagram
    participant UI as Dashboard
    participant API as Backend API
    participant Redis as Redis PubSub
    participant Engine as Strategy Engine

    UI->>API: PUT /strategies/{id}/params
    API->>Redis: PUBLISH engine:config_update
    Redis->>Engine: on_message(new_params)
    Engine->>Engine: Validate bounds (max_position_size, etc.)
    alt Valid
        Engine->>Engine: strategy.on_config_update(params)
    else Invalid
        Engine->>Engine: REJECT + log warning
    end
```

**Validated parameters**: `max_position_size`, `base_capital`, `stop_loss_pct`, `take_profit_pct`, `max_open_positions`

---

## 9. Market Calendar System

```python
# Default: Indian markets
orch = DailyOrchestrator(engine)  # uses IndianMarketCalendar()

# US markets (NYSE/NASDAQ hours + US holidays)
from chetak_models.market_calendar import USMarketCalendar
orch = DailyOrchestrator(engine, calendar=USMarketCalendar())

# Crypto (24/7/365)
from chetak_models.market_calendar import CryptoCalendar
orch = DailyOrchestrator(engine, calendar=CryptoCalendar())
```

---

## 10. Summary: What Happens When You Run `docker compose up`

```
T+0s    vault, pulse, herald boot (Postgres, Redis, Kafka)
T+5s    forge-init runs Alembic migrations
T+10s   forge (Backend/OMS) → connects DB, Redis, Kafka, broker SDKs
T+12s   scout (Feed Processor) → connects broker websockets, opens gRPC :50061
T+15s   brain (Strategy Engine) → loads configs from DB, starts DailyOrchestrator
T+15s   Workers (rider, guru, scribe, sentinel) → connect to Redis, start Celery

06:00   PRE_MARKET → reset state, reload strategies, start IdentityService, sync instruments
09:10   PRE_OPEN → warmup indicators, update tick subscriptions, recover positions
09:15   MARKET_OPEN → strategies ACTIVE, tick loop begins
        ... Tick → Strategy → Signal → Risk Check → Order → Broker → Fill → PnL ...
15:15   EOD → snapshot PnL, squareoff all, drain fills
15:30   POST_MARKET → deactivate, stop ticks, rectify positions, publish report
22:00   OVERNIGHT → log summary, clear buffers
```
