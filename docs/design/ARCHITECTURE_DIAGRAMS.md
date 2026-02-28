# Chetak Platform - Architecture Diagrams

> **Generated**: 2026-02-20 | **Tool**: Figma MCP (FigJam) via Claude Code
> **Access**: Requires internet + Figma account (shashankrajput000333@gmail.com)

## Quant Finance Diagrams (Latest - Trading-Specific)

Diagrams designed for quantitative finance practitioners. Uses trading terminology, shows latency budgets, risk layers, and Indian market-specific compliance.

| # | Diagram | Description | FigJam Link |
|---|---------|-------------|-------------|
| 1 | **Trading System Overview** | Full pipeline: Market Data → Alpha → Sizing → Risk → Execution → P&L → Compliance → Analytics | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/adcd371e-0667-40a3-a1f1-d21177b77d31?utm_source=claude&utm_content=edit_in_figjam) |
| 2 | **Market Microstructure Pipeline** | 5 tick validation checks, gap detector, tiered distribution (gRPC <200us, Redis <500us, Kafka <10ms) | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/6c271080-4462-40fc-b34d-a07dde0cc81f?utm_source=claude&utm_content=edit_in_figjam) |
| 3 | **Alpha Generation Pipeline** | 14 indicators, regime detection (ADX/ATR), 8 strategies by style, Kelly/vol-adjusted sizing | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/7d658710-fdc8-490b-8ffe-1d057b4d1212?utm_source=claude&utm_content=edit_in_figjam) |
| 4 | **3-Layer Risk Defense** | Pre-trade (<0.1ms) → Real-time (per-tick) → OMS Gate (<1ms), 3-level kill switch | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/05317d72-5b35-4d9e-8701-ee31ee51ddca?utm_source=claude&utm_content=edit_in_figjam) |
| 5 | **Position Lifecycle & P&L** | Fill → avg price (Decimal) → M2M → MFE → trailing stop → EOD squareoff (15:15 IST) | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/a6b8136e-6a71-4719-88ef-f97be517e9d9?utm_source=claude&utm_content=edit_in_figjam) |
| 6 | **SEBI Compliance & Indian Market** | Algo ID registry, OTR <50, full transaction cost model (STT/GST/stamp), NSE circuit limits | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/338908ab-5c63-4db9-b824-59e9115d5f0b?utm_source=claude&utm_content=edit_in_figjam) |
| 7 | **Latency Architecture** | Tick-to-order ~10-60ms, order-to-fill ~100-600ms, per-stage latency budget | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/f25da1d9-299d-466d-895d-cf6041828897?utm_source=claude&utm_content=edit_in_figjam) |
| 8 | **Backtest & Walk-Forward** | Event-driven replay, Indian cost model, grid search, stability scoring (overfitting detection) | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/a26508cf-b7f7-4e93-87e9-07bc86b15ab8?utm_source=claude&utm_content=edit_in_figjam) |
| 9 | **Execution Quality & Slippage** | VWAP benchmark, slippage BPS, partial fills, paper mode model, 3-destination persistence | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/fe83dc14-a836-4ea1-b539-fac2a0e5fb82?utm_source=claude&utm_content=edit_in_figjam) |

---

## v3 Diagrams (Infrastructure-Focused)

These are the definitive set with node-level color coding, clear hierarchy, and improved readability.

| # | Diagram | Description | FigJam Link |
|---|---------|-------------|-------------|
| 1 | **System Architecture** | All 19 containers, TB hierarchy, color-coded by role (green=core, purple=workers, blue=infra, orange=edge) | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/403738e1-caff-45ca-9bc4-2076dff68614?utm_source=claude&utm_content=edit_in_figjam) |
| 2 | **Order Lifecycle Flow** | 5-phase sequence (Signal → Guards → Routing → Fill → Projection) with colored phase blocks | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/6b5896bc-42d2-49db-af4f-1521722d0008?utm_source=claude&utm_content=edit_in_figjam) |
| 3 | **Tick Data Pipeline** | 10 numbered stages from Fyers WS to order publish, color gradient per phase, DLQ branch in red | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/f46086f0-a79b-434b-82e3-87d19a841a51?utm_source=claude&utm_content=edit_in_figjam) |
| 4 | **QCLAW Architecture** | 4-layer top-down (Command → Logic → Adapter → Worker), "ZERO INFRA IMPORTS" prominent in Logic layer | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/eec8df4b-b20c-40d2-9d93-2fc11d7dae9f?utm_source=claude&utm_content=edit_in_figjam) |
| 5 | **Kafka Event Flow** | All 11 topics color-coded by domain (blue=OMS, green=market, orange=strategy, red=compliance), "NOT YET LIVE" marked | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/1212e210-ece2-47a4-b1ac-bd5729dce6b1?utm_source=claude&utm_content=edit_in_figjam) |
| 6 | **Risk Guard Chain** | 6-step decision tree (Kill Switch → AlgoID → Idempotency → RiskLayer3 → RiskPipeline → Router), red rejections, green approval | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/58462780-306e-43e4-9a4a-9de4d35fd8e0?utm_source=claude&utm_content=edit_in_figjam) |
| 7 | **Redis Architecture** | 6 DB slots color-coded by service, 5 Pub/Sub channels with PUBLISH/SUBSCRIBE directions | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/4f3a96d0-8960-49c4-922a-11ea31404c95?utm_source=claude&utm_content=edit_in_figjam) |
| 8 | **Health + Daily Lifecycle** | 3 state machines: Engine Health (5 levels), Kill Switch (4 states), Daily Trading Cycle (6 IST phases) | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/0b23242b-a367-41a4-b834-15f9a5d4f6b4?utm_source=claude&utm_content=edit_in_figjam) |
| 9 | **Docker Networks + Deps** | deps-base inheritance, 3 network subgraphs (infra/app/edge), profile-gated containers in gray | [Open in FigJam](https://www.figma.com/online-whiteboard/create-diagram/cab333c1-f520-42f7-a4be-03ff9902074f?utm_source=claude&utm_content=edit_in_figjam) |

> **ARCHIVED**: v1 and v2 diagrams below use pre-Cavalry naming (backend, frontend, worker).
> Current naming: see [docs/README.md Service Naming table](../README.md).
> Use **Quant Finance** or **v3** diagrams above for current architecture.

## v2 Diagrams (Improved)

Intermediate iteration with better layout and reduced node count.

| # | Diagram | FigJam Link |
|---|---------|-------------|
| 1 | System Architecture (TB layout) | [Open](https://www.figma.com/online-whiteboard/create-diagram/3820dd26-3448-4dcd-814a-d5565468b412?utm_source=claude&utm_content=edit_in_figjam) |
| 2 | Order Flow (6 participants) | [Open](https://www.figma.com/online-whiteboard/create-diagram/bfc8fae5-ca97-4e38-8714-1be81de953c1?utm_source=claude&utm_content=edit_in_figjam) |
| 3 | Tick Pipeline (5 stages) | [Open](https://www.figma.com/online-whiteboard/create-diagram/64e08f1a-861b-4fe6-bf21-4139035b8e81?utm_source=claude&utm_content=edit_in_figjam) |
| 4 | QCLAW Layers (TB) | [Open](https://www.figma.com/online-whiteboard/create-diagram/98660762-8e56-4126-8522-6284c4665d12?utm_source=claude&utm_content=edit_in_figjam) |
| 5 | Kafka Topics (domain grouped) | [Open](https://www.figma.com/online-whiteboard/create-diagram/211f1747-cc3d-4659-afce-f0aee048277d?utm_source=claude&utm_content=edit_in_figjam) |
| 6 | Docker Topology (TB) | [Open](https://www.figma.com/online-whiteboard/create-diagram/80f44701-6b6e-46bd-9c9e-50b9cf016856?utm_source=claude&utm_content=edit_in_figjam) |
| 7 | Risk Guard Chain | [Open](https://www.figma.com/online-whiteboard/create-diagram/9dd3e9ff-39fe-46bd-be44-557370521f1b?utm_source=claude&utm_content=edit_in_figjam) |

## v1 Diagrams (Original)

First pass with dense labels and LR layouts.

| # | Diagram | FigJam Link |
|---|---------|-------------|
| 1 | Full System Architecture | [Open](https://www.figma.com/online-whiteboard/create-diagram/b392c56c-f703-4e42-88dc-dbf9147abe73?utm_source=claude&utm_content=edit_in_figjam) |
| 2 | Order Lifecycle (12 participants) | [Open](https://www.figma.com/online-whiteboard/create-diagram/83d1c547-4493-43b4-9501-4214078b26c5?utm_source=claude&utm_content=edit_in_figjam) |
| 3 | Tick Data Pipeline | [Open](https://www.figma.com/online-whiteboard/create-diagram/6ccd2198-8c36-4059-9575-e528dcdfd6c7?utm_source=claude&utm_content=edit_in_figjam) |
| 4 | Health + Kill Switch States | [Open](https://www.figma.com/online-whiteboard/create-diagram/c45e0fa8-a13e-4b74-87b2-317608d95a78?utm_source=claude&utm_content=edit_in_figjam) |
| 5 | Project Roadmap (Gantt) | [Open](https://www.figma.com/online-whiteboard/create-diagram/53382b83-2058-4d10-8ff9-56676f4a809c?utm_source=claude&utm_content=edit_in_figjam) |
| 6 | QCLAW Architecture (LR) | [Open](https://www.figma.com/online-whiteboard/create-diagram/71236f49-a066-4f04-b059-cfb30c197a37?utm_source=claude&utm_content=edit_in_figjam) |
| 7 | Kafka Event Sourcing + CQRS | [Open](https://www.figma.com/online-whiteboard/create-diagram/1989485c-c0fa-4fce-a7b5-5cc100973678?utm_source=claude&utm_content=edit_in_figjam) |
| 8 | Docker Container Topology | [Open](https://www.figma.com/online-whiteboard/create-diagram/955f5f6b-590c-427d-bef0-4ad7700331bd?utm_source=claude&utm_content=edit_in_figjam) |

## Mermaid Source (Offline Rendering)

The diagrams were generated using Mermaid.js syntax. To render offline, paste the source into any Mermaid-compatible tool:
- [Mermaid Live Editor](https://mermaid.live)
- VS Code with Mermaid extension
- GitHub Markdown (native support)

### 1. System Architecture
```mermaid
flowchart TB
    User["User (Browser)"] --> visor
    Fyers["Fyers Broker"] -->|"WebSocket"| scout
    visor["visor :3000 (React)"] -->|"REST API"| forge
    scout["scout :8001 (Feed)"] -->|"gRPC Ticks"| brain
    scout -->|"Archive"| herald
    brain["brain :8002 (Engine)"] -->|"orders:new via Redis"| forge
    forge -->|"ack + fill via Redis"| brain
    forge -->|"Broker REST"| Fyers
    forge["forge :8000 (OMS)"] --> vault
    forge --> pulse
    forge -->|"Events"| herald
    brain --> pulse
    arena["arena :8003 (Sim)"] --> vault
    rider["rider (Worker)"] --> vault
    rider --> pulse
    guru["guru (ML 2.2GB)"] --> pulse
    scribe["scribe (Projections)"] -->|"Consume"| herald
    scribe --> vault
    sentinel["sentinel (Compliance)"] -->|"Consume"| herald
    vault[("vault - TimescaleDB")]
    pulse[("pulse - Redis 6 DBs")]
    herald[("herald - Kafka 11 Topics")]
    watchtower["Prometheus"] -->|"Scrape"| forge
    watchtower -->|"Scrape"| brain
    watchtower -->|"Scrape"| scribe
    mirror["Grafana"] --> watchtower
    watchtower --> bugle["AlertManager"]
```

### 2. Order Lifecycle Flow
```mermaid
sequenceDiagram
    participant brain as brain (Engine)
    participant pulse as pulse (Redis)
    participant forge as forge (OMS)
    participant broker as Fyers
    participant herald as herald (Kafka)
    rect rgb(230, 245, 230)
    brain->>brain: Tick -> EMA/RSI/MACD -> Signal
    brain->>pulse: PUBLISH orders:new + algo_id
    pulse->>forge: Deliver OrderRequest
    end
    rect rgb(255, 240, 230)
    forge->>forge: KillSwitch -> AlgoID -> Idempotency
    forge->>forge: RiskLayer3 (5 checks) -> RiskPipeline
    end
    rect rgb(230, 240, 255)
    forge->>broker: Route via adapter
    forge->>pulse: PUBLISH orders:ack
    pulse->>brain: OrderAck (accepted)
    end
    rect rgb(245, 230, 255)
    broker->>forge: Fill (price, qty, fees as Decimal)
    forge->>forge: FillTracker partial/complete check
    forge->>pulse: PUBLISH orders:fill
    pulse->>brain: FillData -> update Position
    end
    rect rgb(240, 240, 240)
    forge->>herald: OrderFilledEvent (fire-and-forget)
    forge->>herald: OrderPlacedEvent (fire-and-forget)
    herald->>herald: Project to OrderBookView (NOT YET LIVE)
    end
```

### 3. Tick Data Pipeline
```mermaid
flowchart LR
    A["1 INGEST: Fyers WebSocket"] -->|"Raw Ticks"| B["2 VALIDATE: 5 Checks"]
    B -->|"Invalid"| DLQ["DLQ (market-data.dlq)"]
    B -->|"Valid"| C["3 NORMALIZE: NormalizedTick"]
    C --> D["4 DISTRIBUTE: gRPC + Kafka"]
    D -->|"gRPC StreamTicks"| E["5 INDICATORS: EMA RSI MACD ATR VWAP SuperTrend"]
    D -->|"Archive"| K["Kafka (market-data.ticks)"]
    E --> F["6 EVALUATE: Conditions"]
    F --> G["7 AGGREGATE: Signals"]
    G --> H["11 STRATEGIES: 11 registered"]
    H --> I{"9 PRE-TRADE: Risk + Kill Switch"}
    I -->|"Approved"| J["10 PUBLISH: orders:new"]
    I -->|"Blocked"| R["Rejected"]
```

### 4. QCLAW Architecture
```mermaid
flowchart TB
    subgraph CMD["LAYER 1: Q-COMMAND"]
        direction LR
        C1["REST API (FastAPI)"]
        C2["gRPC Handler"]
        C3["WebSocket"]
    end
    subgraph LOGIC["LAYER 2: Q-LOGIC -- ZERO INFRA IMPORTS"]
        direction LR
        L1["Order Mgmt"]
        L2["Guard Chain x6"]
        L3["Risk Pipeline"]
        L4["Strategy Logic"]
        L5["Indicator Calc"]
        L6["Fill Math (Decimal)"]
    end
    subgraph ADAPT["LAYER 3: Q-ADAPTER"]
        direction LR
        A1["Kafka Publisher"]
        A2["Redis Pub/Sub"]
        A3["PostgreSQL Repos"]
        A4["Broker Adapters"]
    end
    subgraph WORK["LAYER 4: Q-WORKER"]
        direction LR
        W1["Projections (scribe)"]
        W2["OTR Monitor (sentinel)"]
        W3["Celery Tasks (rider)"]
        W4["ML Training (guru)"]
    end
    C1 -->|"Request"| L1
    C2 -->|"Tick"| L5
    L5 --> L4
    L4 -->|"Signal"| L1
    L1 --> L2
    L2 --> L3
    L3 --> L6
    L1 -->|"Route"| A4
    L1 -->|"Publish"| A1
    L1 -->|"Notify"| A2
    L1 -->|"Persist"| A3
    A1 -->|"Events"| W1
    A2 -->|"OTR data"| W2
    A3 -->|"Schedule"| W3
    W3 -->|"Train"| W4
```

### 5. Kafka Event Flow
```mermaid
flowchart LR
    GW["gateway.py"] --> T7
    FT["fill_tracker.py"] --> T1
    FT --> T7
    FT --> T8
    OL["order_lifecycle.py"] --> T1
    OL --> T7
    AU["audit.py"] --> T2
    FP["feed processor"] --> T3
    FP -->|"Invalid"| T4
    SE["strategy engine"] --> T5
    SE --> T6
    SN["sentinel"] --> T10
    T1["order-events (OMS)"]
    T2["audit-events (Compliance)"]
    T3["market-data.ticks (Market)"]
    T4["market-data.dlq (Market)"]
    T5["strategy.signals (Strategy)"]
    T6["risk.events (Strategy)"]
    T7["trading.events.orders (CQRS)"]
    T8["trading.events.positions (CQRS)"]
    T9["trading.events.signals (Provisioned)"]
    T10["trading.events.risk (Compliance)"]
    T11["trading.events.dlq (Error)"]
    T7 -->|"NOT YET LIVE"| SCRIBE["scribe (Projections)"]
    T8 -->|"NOT YET LIVE"| SCRIBE
    T10 --> SENT["sentinel (OTR)"]
    T11 --> DLQH["DLQ Handler"]
    SCRIBE --> OBV["OrderBookView Redis DB5"]
    SCRIBE --> PV["PositionView Redis DB5"]
    SCRIBE --> PNL["PnLView TimescaleDB"]
    SENT --> OTR["OTR Metrics Prometheus"]
```

### 6. Risk Guard Chain
```mermaid
flowchart TB
    A["ORDER RECEIVED"] --> B{"STEP 1: Kill Switch"}
    B -->|"TRIPPED"| R1["REJECT: Trading halted"]
    B -->|"ACTIVE"| C{"STEP 2: Algo ID Valid?"}
    C -->|"Missing/Invalid"| R2["REJECT: Bad algo_id"]
    C -->|"Valid"| D{"STEP 3: Idempotency"}
    D -->|"Seen before"| R3["REJECT: Duplicate key"]
    D -->|"Unique"| E{"STEP 4: RiskLayer3 (5 checks)"}
    E -->|"Daily limit / Max value / Duplicate 1s TTL / Lot size / Circuit"| R4["REJECT: Risk breach"]
    E -->|"All pass"| F{"STEP 5: RiskPipeline"}
    F -->|"Position concentration"| R5["REJECT: Concentration"]
    F -->|"Pass"| G{"STEP 6: Route Order"}
    G --> H["APPROVED: Send to broker"]
    H --> I["OrderAck (accepted)"]
```

### 7. Redis Architecture
```mermaid
flowchart TB
    subgraph DBS["Redis Database Slots"]
        direction LR
        DB0["DB0: Celery (rider)"]
        DB1["DB1: Ticks (scout)"]
        DB2["DB2: Sessions (brain)"]
        DB3["DB3: Cache (arena)"]
        DB4["DB4: ML Models (guru)"]
        DB5["DB5: OMS + Projections (forge, scribe, sentinel)"]
    end
    subgraph CHANNELS["Redis Pub/Sub Channels"]
        direction LR
        CH1["orders:new"]
        CH2["orders:ack"]
        CH3["orders:fill"]
        CH4["orders:cancel"]
        CH5["killswitch:state"]
    end
    brain["brain (Engine)"] -->|"PUBLISH"| CH1
    forge["forge (OMS)"] -->|"SUBSCRIBE"| CH1
    forge -->|"PUBLISH"| CH2
    brain -->|"SUBSCRIBE"| CH2
    forge -->|"PUBLISH"| CH3
    brain -->|"SUBSCRIBE"| CH3
    brain -->|"PUBLISH (EOD)"| CH4
    forge -->|"SUBSCRIBE"| CH4
    forge -->|"PUB (source=oms)"| CH5
    brain -->|"PUB (source=engine)"| CH5
```

### 8. Health + Daily Lifecycle
```mermaid
stateDiagram-v2
    [*] --> HEALTHY
    state "Engine Health Monitor" as Health {
        HEALTHY --> WARNING : High memory or latency
        WARNING --> THROTTLED : Sustained load
        THROTTLED --> PAUSED : Critical threshold
        PAUSED --> HALTED : Kill switch or crash
        WARNING --> HEALTHY : Metrics normalized
        THROTTLED --> WARNING : Load drops
        HALTED --> HEALTHY : Manual restart
    }
    state "Kill Switch" as KS {
        ARMED --> TRIPPED : Risk breach detected
        TRIPPED --> ARMED : Manual reset only
        TRIPPED --> SQUAREOFF : EOD emergency
        SQUAREOFF --> TRIPPED : All positions flat
    }
    state "Daily Trading Cycle" as Daily {
        PREMARKET --> MARKET_OPEN : Opening bell
        MARKET_OPEN --> ACTIVE_TRADING : Strategies loaded
        ACTIVE_TRADING --> PRE_CLOSE : Close warning
        PRE_CLOSE --> EOD_SQUAREOFF : Squareoff time
        EOD_SQUAREOFF --> POST_MARKET : All flat
        POST_MARKET --> PREMARKET : Next trading day
    }
```

### 9. Docker Networks + Deps
```mermaid
flowchart TB
    DEPS["deps-base:dev (11 shared packages)"] -->|"FROM"| scout
    DEPS -->|"FROM"| forge
    DEPS -->|"FROM"| brain
    DEPS -->|"FROM"| arena
    DEPS -->|"FROM"| rider
    DEPS -->|"FROM"| guru
    DEPS -->|"FROM"| scribe
    DEPS -->|"FROM"| sentinel
    subgraph INFRA["chetak-infra"]
        vault[("vault PG14")]
        pulse[("pulse Redis7")]
        herald[("herald Kafka")]
        heraldInit["herald-init (11 topics)"]
    end
    subgraph APP["chetak-app"]
        scout["scout :8001"]
        forge["forge :8000"]
        brain["brain :8002"]
        arena["arena :8003"]
        rider["rider :9100"]
        guru["guru ML"]
        scribe["scribe :9101"]
        sentinel["sentinel :9102"]
    end
    subgraph EDGE["chetak-edge"]
        visor["visor :3000"]
    end
    visor -->|"Proxy"| forge
    forge --> vault
    forge --> pulse
    forge --> herald
    brain --> pulse
    scout --> herald
    scribe --> herald
    scribe --> vault
    sentinel --> herald
    subgraph MON["Monitoring (always-on)"]
        prom["Prometheus :9090"]
        graf["Grafana :3001"]
        alerts["AlertManager :9094"]
    end
    LOKI["Loki (profile: monitoring-full)"]
    PROMTAIL["Promtail (profile: monitoring-full)"]
    TEMPO["Tempo (profile: monitoring-full)"]
    TGBOT["Telegram (profile: telegram)"]
    prom --> graf
    prom --> alerts
    heraldInit -->|"Create"| herald
```

## Notes

- **Claim URLs**: Each FigJam link is a one-time claim URL. Once claimed, the diagram appears in your Figma Drafts.
- **Offline rendering**: Copy any Mermaid code block above into [mermaid.live](https://mermaid.live), VS Code Mermaid extension, or GitHub Markdown preview.
- **GitHub renders Mermaid natively**: These code blocks will render as diagrams when viewed on GitHub.
- **Color styling**: Node-level `style` directives render in Mermaid Live/GitHub but may be stripped by FigJam.
- **Re-generation**: To regenerate any diagram, use Claude Code with Figma MCP: `generate_diagram` tool.
