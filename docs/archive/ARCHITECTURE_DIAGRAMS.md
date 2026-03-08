# Chetak Trading Platform — Architecture Diagrams

> Mermaid diagrams for every major platform flow, from market data ingestion to compliance reporting.
>
> **Last Updated:** 2026-03-08

---

## Table of Contents

1. [High-Level System Architecture](#1-high-level-system-architecture)
2. [Tick Ingestion Pipeline](#2-tick-ingestion-pipeline)
3. [Signal Processing Pipeline](#3-signal-processing-pipeline)
4. [Order Lifecycle (Full Path)](#4-order-lifecycle-full-path)
5. [OMS Guard Chain](#5-oms-guard-chain)
6. [Fill Processing & Position Update](#6-fill-processing--position-update)
7. [Kill Switch Architecture](#7-kill-switch-architecture)
8. [Daily Lifecycle (6 Phases)](#8-daily-lifecycle-6-phases)
9. [EOD Squareoff Protocol](#9-eod-squareoff-protocol)
10. [Broker Authentication Flows](#10-broker-authentication-flows)
11. [CQRS Event Sourcing Pipeline](#11-cqrs-event-sourcing-pipeline)
12. [ML Model Training & Inference](#12-ml-model-training--inference)
13. [ML Safety Gate (Drift + Anomaly)](#13-ml-safety-gate-drift--anomaly)
14. [Monitoring & Alerting Pipeline](#14-monitoring--alerting-pipeline)
15. [Docker Boot Sequence](#15-docker-boot-sequence)
16. [Redis Pub/Sub Channel Map](#16-redis-pubsub-channel-map)
17. [Kafka Topic Map](#17-kafka-topic-map)
18. [Strategy Hot-Reload Flow](#18-strategy-hot-reload-flow)
19. [Position Recovery on Engine Restart](#19-position-recovery-on-engine-restart)
20. [SEBI Compliance (OTR Monitoring)](#20-sebi-compliance-otr-monitoring)
21. [Frontend WebSocket Flow](#21-frontend-websocket-flow)

---

## 1. High-Level System Architecture

```mermaid
graph TB
    subgraph Edge["Edge Layer (chetak-edge)"]
        visor["visor<br/>(Frontend :3000)"]
        messenger["messenger<br/>(Telegram Bot)"]
    end

    subgraph App["Application Layer (chetak-app)"]
        scout["scout<br/>(Feed Processor :8001)"]
        brain["brain<br/>(Strategy Engine :8002)"]
        forge["forge<br/>(Backend/OMS :8000)"]
        arena["arena<br/>(Simulation :8003)"]
        rider["rider<br/>(Worker/Celery :9100)"]
        guru["guru<br/>(Worker ML)"]
        scribe["scribe<br/>(Projection :9101)"]
        sentinel["sentinel<br/>(Compliance :9102)"]
    end

    subgraph Infra["Infrastructure Layer (chetak-infra)"]
        vault[("vault<br/>(TimescaleDB :5432)")]
        pulse[("pulse<br/>(Redis :6379)")]
        herald[("herald<br/>(Kafka :9092)")]
    end

    subgraph Monitoring["Monitoring"]
        watchtower["watchtower<br/>(Prometheus :9090)"]
        mirror["mirror<br/>(Grafana :3001)"]
        bugle["bugle<br/>(Alertmanager :9094)"]
    end

    %% External
    broker["Broker APIs<br/>(Fyers/Zerodha/<br/>Upstox/Shoonya)"]

    %% Data flows
    broker -->|WebSocket ticks| scout
    scout -->|gRPC :50051| brain
    scout -->|Redis Streams DB1| pulse
    scout -->|Kafka ticks| herald
    brain -->|Redis pub/sub<br/>orders:new| forge
    forge -->|Redis pub/sub<br/>orders:ack/fill| brain
    forge -->|Kafka events| herald
    forge -->|HTTP API| visor
    forge -->|WebSocket| visor
    forge -->|HTTP API| messenger
    forge -->|HTTP proxy| arena
    forge -->|SQL| vault
    brain -->|SQL reads| vault
    rider -->|Celery tasks| pulse
    rider -->|SQL| vault
    guru -->|ML models<br/>Redis DB4| pulse
    herald -->|Events| scribe
    herald -->|Events| sentinel
    scribe -->|Projections| vault
    sentinel -->|Violations| herald
    watchtower -->|/metrics scrape| forge
    watchtower -->|/metrics scrape| brain
    watchtower -->|/metrics scrape| scout
    watchtower -->|PromQL| mirror
    watchtower -->|Alert rules| bugle
    bugle -->|Notifications| messenger
```

---

## 2. Tick Ingestion Pipeline

```mermaid
sequenceDiagram
    participant Broker as Broker WebSocket<br/>(Fyers/Zerodha/Upstox/Shoonya)
    participant Adapter as Broker Adapter<br/>(thread callback)
    participant Bridge as _bridge_tick()<br/>(call_soon_threadsafe)
    participant Queue as asyncio.Queue
    participant Proc as OptimizedFeedProcessor
    participant Dispatch as TieredDispatcher
    participant gRPC as gRPC TickService<br/>(:50051)
    participant Redis as Redis Streams<br/>(DB1 tick:symbol)
    participant Kafka as Kafka<br/>(market-data.ticks)
    participant Brain as brain<br/>(Strategy Engine)

    Broker->>Adapter: SDK callback (thread)
    Adapter->>Adapter: normalize() to NormalizedTick
    Adapter->>Bridge: call_soon_threadsafe
    Bridge->>Queue: put(tick)
    Queue->>Proc: run() loop
    Proc->>Proc: _validate_tick()<br/>price>0, volume>=0,<br/>timestamp sanity,<br/>bid<=ask, 20% deviation
    alt Validation fails
        Proc-->>Proc: Drop tick + log
    else Validation passes
        Proc->>Dispatch: dispatch(tick)
        par Tier 1: gRPC (under 200us)
            Dispatch->>gRPC: broadcast_tick()
            gRPC->>Brain: StreamTicks response
        and Tier 2: Redis (under 500us)
            Dispatch->>Redis: Batch queue then 5ms window<br/>BinaryTickCodec (40 bytes)<br/>XADD tick:symbol
        and Tier 3: Kafka (under 10ms)
            Dispatch->>Kafka: LZ4 compressed<br/>5ms linger batch
        end
    end
```

---

## 3. Signal Processing Pipeline

```mermaid
flowchart TD
    tick["Tick arrives<br/>(gRPC from scout)"] --> indicators["IndicatorEngine.on_tick()<br/>Compute shared indicators<br/>(ATR, SMA, RSI, MACD, BB, ADX)"]
    indicators --> regime["RegimeDetector.detect()<br/>CRISIS / HIGH_VOL /<br/>TRENDING / LOW_VOL"]
    regime --> drift["DriftMonitor.check()<br/>PSI per feature vs reference"]
    drift --> anomaly["AnomalyDetector.detect()<br/>Mahalanobis distance"]
    anomaly --> mlpenalty["ml_penalty = min(drift, anomaly)<br/>Range: 0.0 to 1.0"]
    mlpenalty --> corr["CorrelationMonitor.update()<br/>Rolling Pearson correlation"]
    corr --> strategy["strategy.on_tick(tick)<br/>produces Signal or None"]
    strategy --> clamp["Signal.confidence<br/>clamped to 0.0 to 1.0"]
    clamp --> mlgate{"ml_penalty < 0.5?"}
    mlgate -->|Yes| reject["REJECT signal<br/>reason: ml_safety"]
    mlgate -->|No| onsignal["strategy.on_signal(signal)<br/>produces OrderRequest with qty=0"]
    onsignal --> sizer["AdaptiveSizer.compute()<br/>min(kelly, volatility, drawdown_brake)"]
    sizer --> combined["combined_penalty =<br/>ml_penalty x regime_penalty x corr_penalty"]
    combined --> finalqty["final_qty = max(1, int(qty x combined_penalty))"]
    finalqty --> pretrade["PreTradeValidator.validate()<br/>6 checks (see Guard Chain)"]
    pretrade --> publish["OrderPublisher.publish_order()<br/>Redis PUBLISH orders:new (DB5)"]

    style reject fill:#ff6b6b,color:#fff
    style publish fill:#51cf66,color:#fff
```

---

## 4. Order Lifecycle (Full Path)

```mermaid
sequenceDiagram
    participant Strategy as Strategy<br/>(brain)
    participant Signal as SignalService
    participant Sizer as AdaptiveSizer
    participant PreTrade as PreTradeValidator<br/>(Layer 1)
    participant Publisher as OrderPublisher<br/>(Redis pub/sub)
    participant OMS as RedisOrderSubscriber<br/>(forge)
    participant Lifecycle as OrderLifecycle
    participant Guards as GuardPipeline<br/>(Layer 3, 11 guards)
    participant Router as OrderRouter
    participant BrokerAdpt as Broker Adapter<br/>(live/paper)
    participant DB as TimescaleDB
    participant KafkaEv as Kafka Events

    Strategy->>Signal: Signal(symbol, direction, confidence)
    Signal->>Sizer: compute(signal, regime, correlation)
    Sizer-->>Signal: risk-adjusted quantity
    Signal->>Signal: combined_penalty = ml x regime x corr
    Signal->>PreTrade: validate(OrderRequest)
    Note over PreTrade: 6 checks: qty>0, position_size,<br/>order_value, price_deviation,<br/>exposure, duplicate
    PreTrade-->>Signal: PASS
    Signal->>Publisher: publish_order(OrderRequest)
    Publisher->>OMS: Redis PUBLISH orders:new (DB5)

    OMS->>Lifecycle: submit_order(OrderRequest)
    Lifecycle->>Guards: run_pipeline(request, context)
    Note over Guards: 11 guards: kill_switch, algo_id,<br/>idempotency, risk_layer3,<br/>risk_pipeline, qty>0, wash_trade,<br/>broker_rate_limit, daily_loss,<br/>margin_sim, routing
    Guards-->>Lifecycle: PASS (all None)
    Lifecycle->>DB: INSERT INTO orders
    Lifecycle->>KafkaEv: OrderPlacedEvent to trading.events.orders
    Lifecycle->>Router: route_order(order)
    Router->>BrokerAdpt: place_order(order)
    BrokerAdpt-->>Router: broker_order_id
    Lifecycle->>Publisher: Redis PUBLISH orders:ack (DB5)
    Publisher-->>Strategy: OrderAck received

    Note over BrokerAdpt: Async fill callback
    BrokerAdpt->>Lifecycle: fill_received(fill_data)
    Lifecycle->>DB: INSERT INTO fills
    Lifecycle->>KafkaEv: OrderFilledEvent to trading.events.orders
    Lifecycle->>Publisher: Redis PUBLISH orders:fill (DB5)
    Publisher-->>Strategy: OrderFill received
    Strategy->>Strategy: PositionManager.on_fill()<br/>Update avg_entry_price (Decimal math)
```

---

## 5. OMS Guard Chain

```mermaid
flowchart TD
    order["OrderRequest received<br/>from Redis orders:new"] --> lock["Acquire _submit_lock<br/>(asyncio.Lock)"]
    lock --> g1{"1. Kill Switch<br/>O(1) property"}
    g1 -->|Active| rej1["REJECT: Kill switch active"]
    g1 -->|Inactive| g2{"2. Algo Registry<br/>60s cache lookup"}
    g2 -->|Invalid algo_id| rej2["REJECT: Unregistered algo"]
    g2 -->|Valid| g3{"3. Idempotency<br/>15min TTL window"}
    g3 -->|Duplicate key| rej3["REJECT: Duplicate order"]
    g3 -->|Unique| g4{"4. RiskLayer3<br/>daily limit, max value,<br/>lot size, circuit limit"}
    g4 -->|Breach| rej4["REJECT: Risk limit"]
    g4 -->|Pass| g5{"5. RiskPipeline<br/>position concentration"}
    g5 -->|Too concentrated| rej5["REJECT: Concentration"]
    g5 -->|Pass| g6{"6. Quantity > 0"}
    g6 -->|Zero| rej6["REJECT: Zero quantity"]
    g6 -->|Positive| g7{"7. Wash Trade<br/>same symbol, opposite<br/>side within 1s"}
    g7 -->|Detected| rej7["REJECT: Wash trade"]
    g7 -->|Clear| g8{"8. Broker Rate Limit<br/>token bucket (5-10/s)"}
    g8 -->|Throttled| rej8["REJECT: Rate limited"]
    g8 -->|Available| g9{"9. Daily Loss Guard<br/>Redis engine:daily_pnl<br/>(FAIL-OPEN on missing)"}
    g9 -->|Loss exceeds limit| rej9["REJECT: Daily loss limit"]
    g9 -->|Pass or missing| g10{"10. Margin Simulator<br/>(FAIL-CLOSED on error)"}
    g10 -->|Insufficient margin| rej10["REJECT: Margin breach"]
    g10 -->|Pass| g11["11. Order Router<br/>to Broker adapter"]
    g11 --> release["Release _submit_lock<br/>Broker call runs in parallel"]

    style rej1 fill:#ff6b6b,color:#fff
    style rej2 fill:#ff6b6b,color:#fff
    style rej3 fill:#ff6b6b,color:#fff
    style rej4 fill:#ff6b6b,color:#fff
    style rej5 fill:#ff6b6b,color:#fff
    style rej6 fill:#ff6b6b,color:#fff
    style rej7 fill:#ff6b6b,color:#fff
    style rej8 fill:#ff6b6b,color:#fff
    style rej9 fill:#ff6b6b,color:#fff
    style rej10 fill:#ff6b6b,color:#fff
    style g11 fill:#51cf66,color:#fff
```

---

## 6. Fill Processing & Position Update

```mermaid
sequenceDiagram
    participant Broker as Broker Adapter
    participant FillTracker as FillTracker<br/>(forge)
    participant DB as TimescaleDB
    participant Kafka as Kafka
    participant RedisPub as Redis pub/sub<br/>(DB5 orders:fill)
    participant Publisher as OrderPublisher<br/>(brain)
    participant FillProc as FillProcessing<br/>(brain)
    participant PosMgr as PositionManager<br/>(Decimal math)
    participant PerfTrack as PerformanceTracker

    Broker->>FillTracker: fill callback(fill_data)
    FillTracker->>FillTracker: Validate fill_qty > 0
    FillTracker->>FillTracker: Deduplicate by broker_fill_id
    FillTracker->>FillTracker: Check for OVERFILL warning
    FillTracker->>DB: INSERT INTO fills
    FillTracker->>DB: UPDATE orders SET status
    FillTracker->>Kafka: OrderFilledEvent<br/>to trading.events.orders
    FillTracker->>Kafka: PositionUpdatedEvent<br/>to trading.events.positions
    FillTracker->>RedisPub: PUBLISH orders:fill

    RedisPub->>Publisher: Fill message received
    Publisher->>Publisher: Enqueue (10K max,<br/>backpressure if full)
    Publisher->>FillProc: process_fill(fill)

    FillProc->>PosMgr: on_fill(fill)
    Note over PosMgr: Decimal-based math:<br/>update_avg_price()<br/>realized_pnl()<br/>unrealized_pnl()
    PosMgr-->>FillProc: Updated position

    FillProc->>PerfTrack: record_fill(strategy, fill)
    FillProc->>FillProc: Check exit conditions<br/>(trailing stop, target, SL)
```

---

## 7. Kill Switch Architecture

```mermaid
flowchart TB
    subgraph triggers["Trigger Sources"]
        api["API: POST /risk/kill-switch/activate"]
        monitor["RealTimeMonitor<br/>portfolio drawdown exceeds max%"]
        strategy_loss["Per-strategy loss<br/>exceeds daily_loss_limit"]
    end

    subgraph global_ks["Global Kill Switch (killswitch:state, DB5)"]
        direction TB
        oms_ks["OMS KillSwitch<br/>(forge)"]
        engine_ks["Engine KillSwitch<br/>(brain)"]
        oms_ks <-->|"Redis pub/sub<br/>filter by source"| engine_ks
    end

    subgraph per_strat["Per-Strategy Kill Switch (killswitch:strategy, DB2)"]
        api_halt["API: POST /risk/strategies/id/halt"]
        api_resume["API: POST /risk/strategies/id/resume"]
        engine_listener["Engine KillSwitchSync<br/>.start_strategy_listener()"]
    end

    subgraph effects["Effects"]
        block_orders["Block all new orders"]
        stop_eval["Stop strategy evaluation"]
        cancel_pending["Cancel pending orders<br/>(with error isolation)"]
        sweep["Second sweep for fills<br/>during cancel phase"]
    end

    api --> oms_ks
    monitor --> engine_ks
    strategy_loss --> engine_ks

    oms_ks --> block_orders
    engine_ks --> stop_eval
    oms_ks --> cancel_pending
    cancel_pending --> sweep

    api_halt -->|Redis PUBLISH| engine_listener
    api_resume -->|Redis PUBLISH| engine_listener
    engine_listener --> stop_eval

    subgraph reset["Reset (Pre-Market 06:00 IST)"]
        auto_clear["Auto-clear:<br/>system:shutdown, eod,<br/>Health monitor"]
        manual_reset["Manual-only:<br/>Daily loss limit breached,<br/>Max drawdown"]
    end

    style block_orders fill:#ff6b6b,color:#fff
    style stop_eval fill:#ff6b6b,color:#fff
    style cancel_pending fill:#ffa94d,color:#fff
```

---

## 8. Daily Lifecycle (6 Phases)

```mermaid
flowchart TD
    start(("Start<br/>06:00 IST")) --> PRE_MARKET

    PRE_MARKET["PRE_MARKET (06:00 - 09:10)<br/>Reload strategies from DB<br/>Reset regime/correlation/journal<br/>Warm up indicators<br/>Load drift reference<br/>Auto-clear system halts<br/>Each step in try/except (isolated)"]

    PRE_MARKET --> PRE_OPEN

    PRE_OPEN["PRE_OPEN (09:10 - 09:15)<br/>Warm up with historical candles<br/>Update tick subscriptions<br/>Position recovery from Redis<br/>Read NIFTY opening price (MWCB)"]

    PRE_OPEN --> MARKET_OPEN

    MARKET_OPEN["MARKET_OPEN (09:15 - 15:15)<br/>Start gRPC tick consumer<br/>Evaluate strategies per tick<br/>Publish signals and orders<br/>Intraday position sync (15 min)<br/>MWCB monitoring (10/15/20%)"]

    MARKET_OPEN --> EOD

    EOD["EOD (15:15 - 15:30)<br/>Record PnL BEFORE squareoff<br/>Cancel pending orders<br/>Close all positions (market orders)<br/>Snapshot positions to Redis"]

    EOD --> POST_MARKET

    POST_MARKET["POST_MARKET (15:30 - 22:00)<br/>Stop tick consumer<br/>Flush performance store<br/>Persist trade journal<br/>Save drift reference<br/>Position reconciliation"]

    POST_MARKET --> OVERNIGHT

    OVERNIGHT["OVERNIGHT (22:00 - 06:00)<br/>Log daily summary<br/>Clear indicator buffers"]

    OVERNIGHT --> finish(("Next day<br/>06:00 IST"))

    style PRE_MARKET fill:#4dabf7,color:#fff
    style PRE_OPEN fill:#748ffc,color:#fff
    style MARKET_OPEN fill:#51cf66,color:#fff
    style EOD fill:#ffa94d,color:#fff
    style POST_MARKET fill:#cc5de8,color:#fff
    style OVERNIGHT fill:#868e96,color:#fff
```

---

## 9. EOD Squareoff Protocol

```mermaid
sequenceDiagram
    participant Orch as DailyOrchestrator<br/>(brain)
    participant EOD as EODHandler
    participant PerfTrack as PerformanceTracker
    participant PosMgr as PositionManager
    participant Publisher as OrderPublisher
    participant Redis as Redis DB5
    participant OMS as forge OMS

    Orch->>EOD: Phase: CLOSING (15:15 IST)

    Note over EOD: Step 1: Record PnL BEFORE squareoff
    EOD->>PerfTrack: record_daily_pnl()<br/>for each strategy

    Note over EOD: Step 2: Cancel pending orders
    EOD->>Redis: PUBLISH orders:cancel
    Redis->>OMS: Cancel all pending
    OMS-->>Redis: PUBLISH orders:cancel_ack
    Redis-->>EOD: cancelled N, failed M

    Note over EOD: Step 3: Close all positions
    EOD->>PosMgr: square_off_all()
    loop Each open position
        PosMgr->>Publisher: publish_order(counter market order)<br/>tagged eod_squareoff<br/>bypasses PreTradeValidator
    end

    Note over EOD: Step 4: Snapshot
    EOD->>PosMgr: snapshot_to_redis()
    PosMgr->>Redis: SET engine:positions:snapshot (v2)

    Note over EOD: Step 5: Save performance
    EOD->>PerfTrack: end_of_day()
    PerfTrack->>Redis: SET perf:sid:daily_returns

    Note right of EOD: Fill confirmation is ASYNC<br/>Counts close_orders_published,<br/>NOT confirmed fills
```

---

## 10. Broker Authentication Flows

### Fyers TOTP Auto-Login

```mermaid
sequenceDiagram
    participant Scout as scout<br/>(connection_manager)
    participant Auth as fyers_auth.py
    participant Fyers as Fyers API
    participant Identity as IdentityService
    participant Redis as Redis DB2
    participant Forge as forge

    Scout->>Auth: generate_fyers_token()

    Auth->>Fyers: POST vagator/v2/send_login_otp(fy_id)
    Fyers-->>Auth: request_key

    Auth->>Auth: pyotp.TOTP(secret).now()<br/>(waits if under 3s remaining)
    Auth->>Fyers: POST vagator/v2/verify_otp(request_key, otp)
    Fyers-->>Auth: request_key_2

    Auth->>Fyers: POST vagator/v2/verify_pin(request_key_2, pin)
    Fyers-->>Auth: temp_access_token

    Auth->>Fyers: POST api/v3/token gets auth_code from redirect
    Fyers-->>Auth: auth_code

    Auth->>Fyers: POST api/v3/validate-authcode(hash, auth_code)
    Fyers-->>Auth: access_token

    Auth-->>Scout: access_token

    Scout->>Identity: store_session(BrokerSession)
    Identity->>Redis: SET identity:session:fyers
    Identity->>Redis: PUBLISH identity:token_refreshed
    Redis->>Forge: Subscriber receives token
    Forge->>Forge: Re-init broker adapter
```

### Token Refresh Loop

```mermaid
flowchart TD
    start["IdentityService.start()"] --> loop["5-min refresh loop"]
    loop --> check{"Token expires in<br/>under 60 min?"}
    check -->|No| wait["Wait 5 min"]
    wait --> loop
    check -->|Yes| refresh["Call registered<br/>async refresher"]
    refresh --> newtoken["New access_token"]
    newtoken --> store["store_session(BrokerSession)"]
    store --> publish["PUBLISH identity:token_refreshed"]
    publish --> wait

    disconnect["WebSocket disconnect"] --> reconnect["base.py:_do_reconnect()"]
    reconnect --> credential["credential_refresher callback"]
    credential --> refresh
```

---

## 11. CQRS Event Sourcing Pipeline

```mermaid
flowchart LR
    subgraph Write["Write Side (Active)"]
        gateway["forge gateway.py"]
        fill_tracker["forge fill_tracker.py"]
        order_lifecycle["forge order_lifecycle.py"]
    end

    subgraph EventPub["EventPublisher (chetak-events)"]
        ep["EventPublisher<br/>durable publish()"]
    end

    subgraph KafkaTopics["Kafka (herald)"]
        orders_topic["trading.events.orders"]
        positions_topic["trading.events.positions"]
        dlq["trading.events.dlq"]
    end

    subgraph Read["Read Side (scribe, Ready)"]
        consumer["EventConsumer<br/>auto_offset_reset=earliest"]
        projector["Projector<br/>(order + position)"]
    end

    subgraph Storage["Projection Storage"]
        tsdb[("TimescaleDB<br/>(vault)")]
        redis_proj[("Redis DB5<br/>positions")]
    end

    gateway -->|OrderPlacedEvent| ep
    fill_tracker -->|OrderFilledEvent<br/>PositionUpdatedEvent| ep
    order_lifecycle -->|OrderCancelledEvent<br/>OrderRejectedEvent| ep

    ep --> orders_topic
    ep --> positions_topic

    orders_topic --> consumer
    positions_topic --> consumer
    consumer -->|Deserialization error| dlq
    consumer --> projector
    projector --> tsdb
    projector --> redis_proj

    style dlq fill:#ff6b6b,color:#fff
```

---

## 12. ML Model Training & Inference

```mermaid
sequenceDiagram
    participant Beat as Celery Beat<br/>(rider)
    participant Guru as guru<br/>(Worker ML)
    participant DB as TimescaleDB<br/>(ml_features.feature_vectors)
    participant Redis4 as Redis DB4
    participant PubSub as Redis pub/sub<br/>(ml:model:updated)
    participant ModelSvr as ModelServer<br/>(brain)
    participant Strategy as Strategy

    Beat->>Guru: Scheduled training trigger
    Guru->>DB: Read feature_vectors<br/>(180-day retention)
    DB-->>Guru: Training data

    Guru->>Guru: Train model<br/>(champion/challenger)
    Guru->>Redis4: SET ml:model:type:champion<br/>(binary serialized)
    Guru->>Redis4: SET ml:model:type:meta<br/>(JSON metadata)
    Guru->>PubSub: PUBLISH ml:model:updated<br/>(model_type:role)

    PubSub->>ModelSvr: Update notification
    ModelSvr->>Redis4: GET ml:model:type:champion
    Redis4-->>ModelSvr: Model binary
    ModelSvr->>ModelSvr: Load model into memory

    Note over Strategy: During tick evaluation
    Strategy->>ModelSvr: predict(features)
    ModelSvr-->>Strategy: prediction + confidence
```

---

## 13. ML Safety Gate (Drift + Anomaly)

```mermaid
flowchart TD
    tick["Tick + Indicators"] --> extract["_extract_features()<br/>8-D relative feature vector"]

    extract --> drift["DriftMonitor.observe(features)<br/>PSI vs training reference"]
    drift --> drift_score["drift_penalty<br/>1.0 = OK, 0.5 = warn, 0.1 = severe"]

    extract --> anomaly["AnomalyDetector.check(features)<br/>Mahalanobis distance"]
    anomaly --> anomaly_score["anomaly_penalty<br/>1.0 = normal, 0.5 = anomalous"]

    drift_score --> combine["ml_penalty = min(drift, anomaly)"]
    anomaly_score --> combine

    combine --> gate{"ml_penalty < 0.5?"}
    gate -->|Yes| hard_reject["HARD REJECT signal<br/>engine_signals_rejected_total<br/>reason=ml_safety"]
    gate -->|No| soft{"ml_penalty < 1.0?"}
    soft -->|Yes| reduce["Reduce position qty<br/>proportionally"]
    soft -->|No| full["Full position size"]

    reduce --> sizer["AdaptiveSizer.compute()<br/>half-Kelly + inverse-ATR<br/>+ drawdown brake"]
    full --> sizer

    style hard_reject fill:#ff6b6b,color:#fff
    style reduce fill:#ffa94d,color:#fff
    style full fill:#51cf66,color:#fff
```

---

## 14. Monitoring & Alerting Pipeline

```mermaid
flowchart LR
    subgraph Services["Services with /metrics endpoints"]
        forge_m["forge :8000<br/>oms_orders_*<br/>oms_open_positions"]
        brain_m["brain :8002<br/>engine_ticks_*<br/>engine_signals_*"]
        scout_m["scout :8001<br/>feed_ticks_*<br/>feed_tick_processing_*"]
        rider_m["rider :9100<br/>worker_tasks_*"]
        scribe_m["scribe :9101<br/>projection_events_*<br/>projection_lag_*"]
        sentinel_m["sentinel :9102<br/>compliance_otr_*<br/>compliance_violations_*"]
    end

    subgraph MonStack["Monitoring Stack"]
        prom["watchtower<br/>(Prometheus :9090)<br/>15s scrape interval"]
        grafana["mirror<br/>(Grafana :3001)<br/>Dashboards"]
        alert["bugle<br/>(Alertmanager :9094)<br/>Alert rules"]
    end

    subgraph Logging["Logging (structlog)"]
        promtail["tracker<br/>(Promtail)"]
        loki["chronicle<br/>(Loki)"]
    end

    subgraph Tracing["Tracing (OTLP)"]
        tempo["tracer<br/>(Tempo :4317)"]
    end

    subgraph Notify["Notifications"]
        telegram["messenger<br/>(Telegram Bot)"]
    end

    forge_m --> prom
    brain_m --> prom
    scout_m --> prom
    rider_m --> prom
    scribe_m --> prom
    sentinel_m --> prom

    prom --> grafana
    prom --> alert
    alert --> telegram

    Services -->|JSON logs| promtail
    promtail --> loki
    loki --> grafana

    Services -->|OTLP spans| tempo
    tempo --> grafana
```

---

## 15. Docker Boot Sequence

```mermaid
flowchart TD
    start["docker compose up -d"] --> infra

    subgraph infra["Phase 1: Infrastructure"]
        vault["vault (TimescaleDB)<br/>healthcheck: pg_isready"]
        pulse["pulse (Redis)<br/>healthcheck: redis-cli ping"]
        herald["herald (Kafka)<br/>+ zookeeper"]
    end

    infra --> init

    subgraph init["Phase 2: Initialization"]
        vault_init["vault-init<br/>init.sql (35 tables)<br/>condition: vault healthy"]
        herald_init["herald-init<br/>Create 11 Kafka topics<br/>condition: herald healthy"]
    end

    init --> services

    subgraph services["Phase 3: Application Services"]
        forge["forge (OMS :8000)<br/>depends: vault, pulse, herald"]
        scout["scout (Feed :8001)<br/>depends: pulse, herald"]
        brain["brain (Engine :8002)<br/>depends: pulse, herald, forge"]
        arena["arena (Sim :8003)<br/>depends: vault, pulse"]
    end

    services --> workers

    subgraph workers["Phase 4: Workers"]
        rider["rider (Celery :9100)<br/>depends: vault, pulse, herald"]
        guru["guru (ML Worker)<br/>depends: pulse"]
        scribe["scribe (Projection :9101)<br/>depends: forge-init<br/>service_completed_successfully"]
        sentinel["sentinel (Compliance :9102)<br/>depends: vault, pulse, herald"]
    end

    workers --> edge

    subgraph edge["Phase 5: Edge"]
        visor["visor (Frontend :3000)<br/>nginx to forge proxy"]
        messenger["messenger (Telegram)<br/>depends: forge"]
    end

    edge --> bootstrap

    subgraph bootstrap["Phase 6: Bootstrap (manual)"]
        bs["bash scripts/bootstrap.sh<br/>--password admin_pw"]
        bs --> seed_admin["Seed admin user"]
        seed_admin --> seed_strat["Seed 19 strategies"]
        seed_strat --> seed_inst["Seed 11 instruments"]
        seed_inst --> seed_data["Seed market data (optional)"]
        seed_data --> seed_redis["Seed Redis mappings"]
    end
```

---

## 16. Redis Pub/Sub Channel Map

```mermaid
flowchart LR
    subgraph DB5["Redis DB5 (OMS)"]
        orders_new["orders:new"]
        orders_ack["orders:ack"]
        orders_fill["orders:fill"]
        orders_cancel["orders:cancel"]
        orders_cancel_ack["orders:cancel_ack"]
        orders_updates["orders:updates"]
        killswitch_state["killswitch:state"]
    end

    subgraph DB2["Redis DB2 (Engine/Sessions)"]
        config_updated["config:strategy_updated"]
        killswitch_strategy["killswitch:strategy"]
        identity_refreshed["identity:token_refreshed"]
        instruments_updated["instruments:updated"]
    end

    subgraph DB4["Redis DB4 (ML)"]
        ml_updated["ml:model:updated"]
    end

    subgraph DB1["Redis DB1 (Ticks)"]
        ticks_pattern["ticks:* (pattern sub)"]
    end

    brain_pub["brain"] -->|Order submit| orders_new
    orders_new -->|Subscribe| forge_sub["forge"]
    forge_pub["forge"] -->|Ack| orders_ack
    orders_ack -->|Subscribe| brain_sub["brain"]
    forge_pub -->|Fill| orders_fill
    orders_fill -->|Subscribe| brain_sub
    brain_pub -->|EOD cancel| orders_cancel
    orders_cancel -->|Subscribe| forge_sub
    forge_pub -->|Cancel result| orders_cancel_ack
    broker_wh["Broker webhooks"] -->|Status| orders_updates

    forge_pub -.->|Bidirectional| killswitch_state
    brain_pub -.->|Bidirectional| killswitch_state

    forge_api["forge API"] -->|Hot-reload| config_updated
    config_updated -->|Subscribe| brain_sub
    forge_api -->|Halt/resume| killswitch_strategy
    killswitch_strategy -->|Subscribe| brain_sub
    scout_pub["scout"] -->|Token refresh| identity_refreshed
    identity_refreshed -->|Subscribe| forge_sub
    syncer["InstrumentSyncer"] -->|Cache update| instruments_updated
    instruments_updated -->|Subscribe| brain_sub

    guru_pub["guru"] -->|Model update| ml_updated
    ml_updated -->|Subscribe| brain_sub

    forge_relay["forge tick-relay"] -->|Tick relay| ticks_pattern
    ticks_pattern -->|Subscribe| visor_ws["visor WebSocket"]
```

---

## 17. Kafka Topic Map

```mermaid
flowchart LR
    subgraph Producers
        scout_k["scout"]
        forge_k["forge"]
        brain_k["brain"]
        sentinel_k["sentinel"]
    end

    subgraph Topics["Kafka Topics (herald)"]
        ticks["market-data.ticks<br/>(7d retention, LZ4)"]
        order_ev["order-events<br/>(90d retention)"]
        trading_orders["trading.events.orders<br/>(90d, orjson)"]
        trading_positions["trading.events.positions<br/>(90d, orjson)"]
        trading_risk["trading.events.risk<br/>(30d)"]
        trading_dlq["trading.events.dlq<br/>(30d)"]
        audit["audit-events<br/>(1yr retention)"]
        signals["strategy.signals<br/>(30d)"]
        risk_ev["risk.events<br/>(30d)"]
    end

    subgraph Consumers
        rider_k["rider<br/>(historical writer)"]
        scribe_k["scribe<br/>(projection)"]
        sentinel_c["sentinel<br/>(compliance)"]
        monitor_k["monitoring"]
    end

    scout_k -->|Tick archival| ticks
    forge_k -->|EventBus| order_ev
    forge_k -->|EventPublisher| trading_orders
    forge_k -->|EventPublisher| trading_positions
    forge_k -->|AuditLogger| audit
    brain_k -->|Signals| signals
    brain_k -->|Risk events| risk_ev
    sentinel_k -->|OTR violations| trading_risk

    ticks --> rider_k
    order_ev --> scribe_k
    trading_orders --> scribe_k
    trading_positions --> scribe_k
    trading_risk --> monitor_k
    signals --> monitor_k

    scribe_k -->|Deserialization errors| trading_dlq
```

---

## 18. Strategy Hot-Reload Flow

```mermaid
sequenceDiagram
    participant User as User / API
    participant ForgeAPI as forge API<br/>PUT /strategies/id
    participant DB as TimescaleDB
    participant Redis as Redis DB2
    participant Brain as brain<br/>(ControlPlane)
    participant Strategy as Active Strategy

    User->>ForgeAPI: Update strategy params
    ForgeAPI->>DB: UPDATE strategies SET parameters
    ForgeAPI->>Redis: PUBLISH config:strategy_updated<br/>(strategy_id)

    Redis->>Brain: Subscriber receives update
    Brain->>Brain: ControlPlane._on_config_update()
    Brain->>DB: Re-read full strategy config
    DB-->>Brain: Updated parameters

    Brain->>Brain: Validate param bounds
    alt Bounds valid
        Brain->>Strategy: strategy.update_params(new_params)
        Strategy->>Strategy: Live params updated<br/>(no restart needed)
    else Bounds violated
        Brain->>Brain: Log warning, keep old params
    end
```

---

## 19. Position Recovery on Engine Restart

```mermaid
sequenceDiagram
    participant Brain as brain (startup)
    participant Redis as Redis DB5
    participant DB as TimescaleDB
    participant PosMgr as PositionManager
    participant PerfStore as PerformanceStore

    Brain->>Brain: Phase: PRE_OPEN (09:10 IST)

    Note over Brain: Step 1: Try Redis snapshot
    Brain->>Redis: GET engine:positions:snapshot
    alt Snapshot exists (v2 format)
        Redis-->>Brain: Position data + entries
        Brain->>PosMgr: Restore from snapshot
        PosMgr->>PosMgr: Rebuild position state<br/>with Decimal avg_entry_price
    else No snapshot
        Note over Brain: Step 2: Fall back to DB
        Brain->>DB: SELECT * FROM positions<br/>WHERE is_open = true
        DB-->>Brain: Open positions
        Brain->>PosMgr: Restore from DB rows
    end

    Note over Brain: Step 3: Restore performance
    Brain->>Redis: GET perf:sid:daily_returns
    Redis-->>Brain: Historical returns
    Brain->>PerfStore: restore(returns)

    Note over Brain: Step 4: Reconcile
    Brain->>Brain: Compare engine positions vs DB<br/>Log discrepancies
```

---

## 20. SEBI Compliance (OTR Monitoring)

```mermaid
flowchart TD
    subgraph Sentinel["sentinel (Compliance Worker)"]
        loop["60-second loop"]
        calc["OTRCalculator"]
    end

    subgraph DB["TimescaleDB"]
        orders_table["orders table<br/>(with algo_id)"]
        order_state["order_state_log<br/>(modifications)"]
    end

    subgraph Kafka_out["Kafka"]
        risk_topic["trading.events.risk"]
    end

    loop --> calc
    calc --> query["For each algo_id:<br/>orders = COUNT(*) WHERE today<br/>mods = COUNT(*) FROM order_state_log<br/>trades = COUNT(*) WHERE filled"]
    query --> orders_table
    query --> order_state
    orders_table --> formula["OTR = (orders + mods + cancels) / max(trades, 1)"]
    order_state --> formula

    formula --> check{"OTR >= 50?"}
    check -->|Yes| violation["ComplianceViolationEvent<br/>to trading.events.risk"]
    violation --> risk_topic
    violation --> halt["PUBLISH killswitch:strategy<br/>halt offending algo"]

    check -->|No| warn{"OTR >= 40?<br/>(80% threshold)"}
    warn -->|Yes| warning["Early warning log<br/>+ Prometheus metric"]
    warn -->|No| ok["OK, continue"]

    style violation fill:#ff6b6b,color:#fff
    style warning fill:#ffa94d,color:#fff
    style ok fill:#51cf66,color:#fff
```

---

## 21. Frontend WebSocket Flow

```mermaid
sequenceDiagram
    participant Browser as visor (Browser)
    participant Nginx as nginx (:3000)
    participant WS as forge WebSocket<br/>(/ws)
    participant Redis as Redis
    participant OMS as OMS Events

    Browser->>Nginx: WS upgrade /ws?token=JWT
    Nginx->>WS: Proxy to forge:8000/ws
    WS->>WS: Validate JWT
    WS->>Redis: Register ws:session:id<br/>(DB5, 3600s TTL)

    Browser->>WS: subscribe(symbols: [NSE:RELIANCE])

    par Tick updates
        Redis-->>WS: ticks:NSE:RELIANCE (pattern sub, DB1)
        WS->>Browser: event: tick, data: NormalizedTick
    and Order updates
        OMS-->>WS: Order state change
        WS->>Browser: event: order_update, data: OrderAck
    and Position updates
        OMS-->>WS: Position change
        WS->>Browser: event: position_update, data: Position
    and Heartbeat
        WS->>Browser: event: heartbeat
        Browser->>WS: event: heartbeat
    end

    Browser->>WS: unsubscribe / close
    WS->>Redis: DEL ws:session:id
```

---

> **Navigation:** Return to [CLAUDE.md](../CLAUDE.md) | [TECHNICAL_SPEC.md](TECHNICAL_SPEC.md) | [DATA_FLOWS.md](DATA_FLOWS.md) | [SYSTEM_PRINCIPLES.md](SYSTEM_PRINCIPLES.md)
