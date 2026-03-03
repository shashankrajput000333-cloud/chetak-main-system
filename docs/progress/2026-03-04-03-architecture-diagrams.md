# Platform Audit — Phases 15-16: Architecture Diagrams & Lifecycle Matrix

> Generated 2026-03-04 as part of the 17-phase comprehensive platform audit.

## Phase 15: Architecture & Flow Diagrams

### 15A: System Architecture Overview

```mermaid
graph LR
    subgraph "Pod 4: Scout"
        BrokerWS["Broker WebSocket"] --> FP["Feed Processor"]
        FP --> Kafka["Herald/Kafka"]
        FP --> gRPC["gRPC Stream"]
    end
    subgraph "Pod 6: Brain"
        gRPC --> TE["Tick Evaluator"]
        TE --> SS["Signal Service"]
        SS --> OP["Order Publisher"]
    end
    subgraph "Pod 5: Forge"
        OP --> |"Redis orders:new"| GP["Guard Pipeline"]
        GP --> EA["Execution Adapter"]
        EA --> |"Broker API"| Broker["Broker"]
    end
    subgraph "Storage"
        Kafka --> HW["Historical Writer"]
        HW --> DB[("Vault/TimescaleDB")]
        GP --> |"Events"| Kafka
    end
```

### 15B: Order Flow Sequence Diagram

```mermaid
sequenceDiagram
    participant S as Strategy (Brain)
    participant SS as SignalService
    participant AS as AdaptiveSizer
    participant PTV as PreTradeValidator
    participant OP as OrderPublisher
    participant Redis as Redis DB 5
    participant OMS as OMS Gateway (Forge)
    participant GP as GuardPipeline (10 guards)
    participant EA as ExecutionAdapter
    participant Broker as Broker API
    participant FT as FillTracker
    participant PM as PositionManager
    participant KP as KafkaProducer

    S->>SS: Signal(direction, confidence)
    SS->>AS: compute_quantity(signal, penalties)
    AS-->>SS: OrderRequest(qty adjusted)
    SS->>PTV: validate(order)
    PTV-->>SS: pass/reject
    SS->>OP: publish_order(order)
    OP->>Redis: PUBLISH orders:new {order_json}
    Redis->>OMS: subscribe orders:new
    OMS->>GP: validate(order) [11 guards]
    GP-->>OMS: accept/reject
    OMS->>EA: place_order(order)
    EA->>Broker: HTTP POST /place-order
    Broker-->>EA: order_id
    EA-->>OMS: OrderResult
    OMS->>Redis: PUBLISH orders:ack {result}
    Redis->>OP: subscribe orders:ack
    Note over Broker,FT: Async fill notification
    Broker->>OMS: webhook/poll fill
    OMS->>FT: on_fill(fill_data)
    FT->>Redis: PUBLISH orders:fill {fill}
    FT->>KP: publish(OrderFilledEvent)
    Redis->>OP: subscribe orders:fill
    OP->>PM: on_fill(fill) -> PnL update
```

### 15C: Daily Lifecycle Timeline (Gantt)

```mermaid
gantt
    title Daily Trading Lifecycle (IST)
    dateFormat HH:mm
    axisFormat %H:%M

    section Market Sessions
    Pre-Open Auction       :milestone, 09:00, 0min
    Normal Trading         :active, 09:15, 375min
    Post-Market            :15:40, 20min

    section Brain Phases
    _pre_market (reload, reset, warmup) :09:00, 15min
    _pre_open (auction sim, MWCB)       :09:00, 15min
    _market_open (gRPC, tick eval)      :active, 09:15, 360min
    _eod (PnL, squareoff, snapshot)     :crit, 15:15, 15min
    _post_market (flush, persist)       :15:30, 15min
    _overnight (archive, cleanup)       :15:45, 15min

    section Celery Beat Tasks
    sync-instruments (08:30)   :milestone, 08:30, 0min
    warmup-cache (08:45)       :milestone, 08:45, 0min
    OTR check (every 15min)    :09:15, 375min
    compliance-report (15:45)  :milestone, 15:45, 0min
    daily-summary (16:15)      :milestone, 16:15, 0min
    download-historical (16:30):milestone, 16:30, 0min
    feature-engineering (21:00):milestone, 21:00, 0min
    retrain-models (22:00)     :milestone, 22:00, 0min
```

### 15D: Data Flow Diagram

```mermaid
graph TB
    subgraph "Redis DB Allocation"
        DB0["DB 0: Celery/Worker"]
        DB1["DB 1: Feed/Ticks<br/>ticks:NSE:*"]
        DB2["DB 2: Sessions/Engine<br/>engine:daily_pnl (30s TTL)<br/>regime:state:* <br/>identity:session:*<br/>perf:*"]
        DB3["DB 3: Cache/Sim<br/>instruments:*"]
        DB4["DB 4: ML<br/>ml:drift_ref:*<br/>ml:accuracy:*"]
        DB5["DB 5: OMS<br/>oms:heartbeat (8s TTL)<br/>engine:positions:snapshot<br/>orders:state:*"]
    end

    subgraph "Kafka Topics"
        KT1["market-data.ticks (6 part, LZ4)"]
        KT2["order-events"]
        KT3["audit-events"]
        KT4["trading.events.orders"]
        KT5["trading.events.positions"]
        KT6["strategy.signals"]
        KT7["risk.events"]
        KT8["trading.events.dlq"]
    end

    subgraph "Pub/Sub Channels"
        PS1["orders:new / orders:ack / orders:fill"]
        PS2["killswitch:state (bidirectional)"]
        PS3["killswitch:strategy"]
        PS4["config:strategy_updated"]
        PS5["instruments:updated"]
        PS6["identity:token_refreshed"]
        PS7["orders:cancel / orders:cancel_ack"]
    end

    subgraph "gRPC"
        GRPC1["StreamTicks (Scout -> Brain)"]
    end

    subgraph "TimescaleDB Schemas"
        S1["public: orders, fills, positions, strategies, users"]
        S2["market_data: historical_ticks, ohlcv_1m/5m/15m/1h/daily"]
        S3["ml_features: feature snapshots"]
        S4["analytics: performance, trade_journal"]
    end
```

### 15E: Kill Switch Flow

```mermaid
sequenceDiagram
    participant API as Admin API (Forge)
    participant Redis as Redis killswitch:state
    participant OMS as OMS Gateway
    participant Engine as Brain Engine
    participant Broker as Broker API

    Note over API,Broker: Trigger Path (API-initiated)
    API->>Redis: PUBLISH killswitch:state {triggered:true, source:api}
    par OMS receives
        Redis->>OMS: subscribe killswitch:state
        OMS->>OMS: Reject all new orders
        OMS->>OMS: KillSwitchGuard.is_active = True
    and Engine receives
        Redis->>Engine: subscribe killswitch:state
        Engine->>Engine: halt_engine()
        Engine->>Redis: PUBLISH orders:cancel {all_strategies}
        Redis->>OMS: Cancel all pending orders
        Engine->>Engine: execute_squareoff()
        loop Each open position
            Engine->>Redis: PUBLISH orders:new {close_order, tag:eod_squareoff}
            Redis->>OMS: Process close order (bypasses risk)
            OMS->>Broker: place_order(close)
        end
        Engine->>Engine: Stop tick evaluation
    end

    Note over API,Broker: Resume Path
    API->>Redis: PUBLISH killswitch:state {triggered:false, source:api}
    par
        Redis->>OMS: KillSwitchGuard.is_active = False
    and
        Redis->>Engine: resume_engine()
    end

    Note over API,Broker: Fill Fence (critical safety)
    Note right of Engine: Fills received AFTER kill switch<br/>are still processed (no money loss)
```

### 15F: ML Pipeline Flow

```mermaid
graph TB
    subgraph "Real-Time (per tick)"
        T["Tick"] --> FC["FeatureComputer<br/>(18 features)"]
        FC --> DM["DriftMonitor<br/>(PSI vs reference)"]
        FC --> AD["AnomalyDetector<br/>(Mahalanobis d > 4.5)"]
        DM --> |"drift_penalty"| MP["ML Penalty<br/>Aggregator"]
        AD --> |"anomaly_penalty"| MP
        FC --> MS["ModelServer<br/>(champion inference)"]
        MS --> |"ml_confidence"| MP
        MP --> |"combined_penalty"| SS["SignalService<br/>(quantity adjustment)"]
    end

    subgraph "Daily Training (Celery)"
        HD["Historical Data"] --> FE["FeatureExpander<br/>(multi-timeframe)"]
        FE --> CV["PurgedTimeSeriesCV<br/>(no leakage)"]
        CV --> MR["ModelTrainerRegistry<br/>(XGB/LGBM/CatBoost/Linear)"]
        MR --> HO["BayesianHyperOptimizer<br/>(Optuna TPE)"]
        HO --> SC["Scoring<br/>(Brier, LogLoss, ECE)"]
        SC --> |"best model"| Deploy["Deploy as Champion"]
        Deploy --> MS
    end

    subgraph "Monitoring"
        MS --> AT["AccuracyTracker<br/>(Redis-persisted)"]
        AT --> |"challenger > champion?"| Promote["Promote Challenger"]
        DM --> |"PSI > threshold"| Alert["Retrain Alert"]
    end
```

---

## Phase 16: Market Lifecycle Feature Matrix

### 16A: Feature x Phase Matrix

| Feature | Pre-Market | Pre-Open | Market Open | EOD | Post-Market | Overnight |
|---------|:----------:|:--------:|:-----------:|:---:|:-----------:|:---------:|
| **Data Pipeline** | | | | | | |
| Tick ingestion (broker WS) | - | - | Active | Until 15:15 | - | - |
| OHLCV aggregation (1m) | - | - | Every 60s | Last candle | - | - |
| OHLCV higher TF (5m/15m/1h) | - | - | Re-aggregate from 1m | Final | - | - |
| OHLCV daily | - | - | - | - | 15:35 task | - |
| Historical data backfill | - | - | - | - | 16:30 task | - |
| Instrument sync | 08:30 task | - | - | - | - | - |
| Data quality monitoring | - | - | Continuous | - | - | - |
| **Trading** | | | | | | |
| Strategy evaluation | - | - | Per tick | - | - | - |
| Signal generation | - | - | Per tick | - | - | - |
| Position sizing (Kelly/ML) | - | - | Per signal | - | - | - |
| Order submission | - | - | Active | Blocked | - | - |
| Fill processing | - | - | Active | Active (drain) | - | - |
| PnL tracking | - | - | Real-time | Record pre-squareoff | Flush | - |
| EOD squareoff | - | - | - | 15:15 execute | - | - |
| **Risk** | | | | | | |
| Pre-trade validation (11 guards) | - | - | Per order | Bypass for squareoff | - | - |
| Kill switch (global) | Always on | Always on | Always on | Always on | Always on | Always on |
| Kill switch (per-strategy) | Always on | Always on | Always on | Always on | Always on | Always on |
| OTR monitoring | - | - | Every 15min | - | - | - |
| Margin checking | - | - | Per order | - | - | - |
| Circuit limit checking | - | - | Per order | - | - | - |
| Daily loss limit | - | - | Per tick (5s throttle) | - | - | - |
| **ML Pipeline** | | | | | | |
| Feature computation | - | - | Per tick | - | - | - |
| Drift monitoring (PSI) | - | - | Per tick (200+ samples) | - | - | - |
| Anomaly detection | - | - | Per tick (200+ warmup) | - | - | - |
| Model inference | - | - | Per signal | - | - | - |
| Accuracy tracking | - | - | Per fill | - | - | - |
| Feature engineering | - | - | - | - | 21:00 task | - |
| Model retraining | - | - | - | - | 22:00 task | - |
| **Infrastructure** | | | | | | |
| OMS heartbeat | Always (3s/8s TTL) | Always | Always | Always | Always | Always |
| Broker token refresh | Proactive | - | On expire | - | - | - |
| Redis connection monitoring | Always | Always | Always | Always | Always | Always |
| Position snapshot | - | - | - | At EOD | - | - |
| Position recovery | On boot | - | - | - | - | - |
| **Observability** | | | | | | |
| Prometheus metrics | Always | Always | Always | Always | Always | Always |
| Kafka audit events | - | - | Per order action | - | - | - |
| Trade journal | Reset | - | Record per trade | - | Persist | - |
| Performance tracking | Restore | - | In-memory update | Save daily | Save all | - |
| Daily P&L publisher | - | - | Every 5s to Redis | - | - | - |
| **Regime Intelligence** | | | | | | |
| RegimeDetector | Reset | - | Per tick | - | - | - |
| Regime state publishing | - | - | Per regime change | - | - | - |
| Deviation threshold scaling | - | - | Via regime multiplier | - | - | - |
| CorrelationRiskMonitor | Reset | - | Per tick | - | - | - |

### 16B: Feature x Service Matrix

| Feature | Scout | Forge | Brain | Rider | Guru | Arena | Sentinel | Scribe | Visor |
|---------|:-----:|:-----:|:-----:|:-----:|:----:|:-----:|:--------:|:------:|:-----:|
| Tick ingestion | Primary | Relay | Consumer | Writer | - | - | - | - | Display |
| OHLCV aggregation | - | - | - | Aggregate | - | - | - | - | Display |
| Order flow | - | OMS | Publisher | - | - | - | - | Events | Display |
| Fill processing | - | Track | Update PnL | - | - | - | - | Project | Display |
| Strategy eval | - | - | Execute | - | - | Backtest | - | - | Config |
| Risk checks | - | 11 guards | Pre-trade | - | - | Simulate | - | - | Display |
| Kill switch | - | Guard | Sync | - | - | - | - | - | Trigger |
| ML inference | - | - | Score | - | Train | - | - | - | Display |
| Regime detection | - | - | Detect | - | - | - | - | - | Display |
| Compliance/OTR | - | - | - | Report | - | - | Monitor | - | Display |
| Notifications | - | - | - | Telegram | - | - | - | - | - |
| Position mgmt | - | State | Track | - | - | Simulate | - | Project | Display |
| Backtest | - | Proxy | - | - | - | Execute | - | - | Trigger |
| Instrument sync | - | Mapper | - | Sync | - | - | - | - | - |
| Token mgmt | Store | Read | - | - | - | - | - | - | - |

### 16C: Dormant Features (Coded but Not Active)

| Feature | Location | Status | Activation |
|---------|----------|--------|------------|
| CQRS Read Side (Scribe) | `services/worker/src/projections/` | Built, not live | `docker compose up -d worker-projection` |
| GrpcOMSGateway | `services/backend/src/oms/gateway.py` | NotImplementedError stubs | Requires gRPC OMS implementation |
| IV Surface Calculator | `packages/chetak-strategies/options.py` | Stub only | Needs `py_vollib_vectorized` |
| Vectorized Greeks | `packages/chetak-strategies/options.py` | Stub only | Needs options data feed |
| Gap Recovery (all brokers) | `services/feed-processor/src/broker_adapters/` | Code exists, unreachable | Brokers set `sequence=0` |
| Redis Streams Transport | `services/strategy-engine/src/communication/order_transport.py` | Opt-in via env var | `ENGINE_ORDER_TRANSPORT=stream` |
| Upstox Protobuf Raw Decoder | `services/feed-processor/src/broker_adapters/upstox_adapter.py` | Fallback only | Activates when SDK stubs unavailable |
| Options Strategy Base | `packages/chetak-strategies/options.py` | ABC only | No concrete implementations |
