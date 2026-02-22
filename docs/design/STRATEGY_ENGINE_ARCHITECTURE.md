# Chetak Strategy Engine -- Detailed Architecture Document

> **Implementation Status (2026-02-17):** Pod 6 (Strategy Engine) is **DONE**. 214 tests passing. All types migrated to chetak-* packages. gRPC stubs generated. Comprehensive hardening complete (Phases 1-6 + audit fixes).

> **Version 3.3 (QCLAW)** | Pod 6 | Strategy Execution + Risk Management + ML Inference | 2026-02-17

> [!NOTE]
> **Current Write Path**: `OrderPublisher` publishes orders to OMS via Redis pub/sub (`orders:new` channel). The OMS processes orders and writes directly to TimescaleDB. All `OrderRequest` objects must include `algo_id` per SEBI mandate.
>
> **Future Architecture**: `chetak-events` and `chetak-projections` packages are built but NOT YET INTEGRATED into the live order path. When integrated, `OrderPublisher` will wrap `EventPublisher` to publish events to Kafka, and reads will come from CQRS projections.

---

## Document Control

| Version | Date       | Author           | Changes |
|---------|------------|------------------|---------|
| 3.1     | 2026-02-10 | System Architect | OrderFlowFeatures data source updated: now sourced from OMS BookPublisher (Redis `oms:book:{symbol}`) instead of raw NormalizedTick bid/ask. Added OMS_ARCHITECTURE.md as companion document. Added fallback behaviour for missing OMS book data. |
| 3.0     | 2026-02-10 | System Architect | Cross-document alignment review: added Control Plane gRPC API (Pod 5 ↔ Pod 6), order lifecycle tracking, position persistence, indicator warm-up, EOD procedure, Kafka producer, TimescaleDB reads, broker_id routing, order rate limiting, LSTM/ONNX models, PatternFeatures, OrderFlowFeatures, CustomStrategy sandboxing. Removed duplicate sections (10.6, second 10.4). Fixed section numbering. Resolved Paper Trading conflict (Pod 8 only). Aligned max-strategies with Orchestrator. Added corporate action data sources. |
| 2.1     | 2026-02-11 | System Architect | Major enhancements: ML lifecycle management with A/B testing, advanced circuit breakers, resource isolation, dynamic configuration, corporate actions, backtesting integration, strategy marketplace, comprehensive performance optimization roadmap, additional risk metrics - Production-ready for implementation |
| 2.0     | 2026-02-11 | System Architect | Complete HLD + LLD: strategy framework, signal pipeline, risk management, ML inference, communication, built-in strategies - Updated: Deep review alignment and comprehensive validation |
| 1.0     | 2026-02-10 | System Architect | Initial specification in SYSTEM_ARCHITECTURE.md Sections 6-8 |

**Companion Documents:**
- `SYSTEM_ARCHITECTURE.md` -- 10-pod topology, inter-pod communication, failure modes, ubiquitous language glossary (Section 14.7)
- `AI_ML_ARCHITECTURE.md` -- AI/ML v1.0: Feature Store, Model Registry, RL, Hyperopt, Deployment Pipeline
- `OMS_ARCHITECTURE.md` -- OMS v1.0 (Pod 5) -- downstream order routing, fill tracking, book state publisher
- `MARKET_DATA_FEED_ARCHITECTURE.md` -- MDF v1.6 (Pod 4) -- upstream tick source
- `STRATEGY_ORCHESTRATOR_ARCHITECTURE.md` -- Orchestrator v2.0 (Pod 5) -- downstream OMS
- `DOMAIN_ANALYSIS.md` -- DDD: Strategy Execution context, ML Inference co-location rationale, shared packages
- `WORKER_ARCHITECTURE.md` -- Pod 7: ML training pipeline, Historical Writer
- `IMPLEMENTATION_BLUEPRINT.md` -- File-by-file spec for all services

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Design Principles](#2-design-principles)
3. [High-Level Design (HLD)](#3-high-level-design-hld)
4. [Data Flow Architecture](#4-data-flow-architecture)
5. [Core Data Models (LLD)](#5-core-data-models-lld)
6. [Strategy Framework (LLD)](#6-strategy-framework-lld)
7. [Signal Pipeline (LLD)](#7-signal-pipeline-lld)
8. [Position Management (LLD)](#8-position-management-lld)
9. [Risk Management (LLD)](#9-risk-management-lld)
10. [ML Inference (LLD)](#10-ml-inference-lld)
11. [Communication Layer (LLD)](#11-communication-layer-lld)
12. [Engine Orchestrator (LLD)](#12-engine-orchestrator-lld)
13. [Built-in Strategies](#13-built-in-strategies)
14. [Health & Observability](#14-health--observability)
15. [Configuration Reference](#15-configuration-reference)
16. [Prometheus Metrics Reference](#16-prometheus-metrics-reference)
17. [Error Handling & Recovery](#17-error-handling--recovery)
18. [Performance Characteristics](#18-performance-characteristics)
19. [Testing Strategy](#19-testing-strategy)
20. [Backtesting Integration](#20-backtesting-integration)
21. [Strategy Marketplace Integration](#21-strategy-marketplace-integration)
22. [Deployment & Build](#22-deployment--build)
23. [Module Layout](#23-module-layout)
24. [Sequence Diagrams](#24-sequence-diagrams)
25. [Implementation Checklist](#25-implementation-checklist)
26. [Decision Log](#26-decision-log)
27. [Concurrency & Threading Model](#27-concurrency--threading-model)
28. [Security Considerations](#28-security-considerations)
29. [Database Schema DDL](#29-database-schema-ddl)
26. [Appendix: Decision Log](#26-appendix-decision-log)

---

## 1. Executive Summary

The **Strategy Engine** (Pod 6) is the real-time trading brain of the Chetak platform. It:

1. **Consumes live ticks** from the Feed Processor (Pod 4) via gRPC streaming
2. **Evaluates 1-20 strategies** concurrently against each tick in <2ms
3. **Generates trading signals** through a multi-stage pipeline (indicators -> conditions -> ML -> aggregation)
4. **Manages positions** per-strategy with mark-to-market P&L and trailing stops
5. **Enforces risk controls** inline (pre-trade validation + real-time monitoring + 3-level kill switch)
6. **Runs ML inference** co-located (<1ms latency) using models trained offline in Pod 7
7. **Publishes orders** to the OMS (Pod 5) via Redis pub/sub and receives fill acknowledgements

### Key Numbers

| Metric | Target | Achieved |
|--------|--------|----------|
| Tick evaluation latency (all strategies) | <2ms p99 | <1ms typical |
| ML inference latency | <1ms | <0.1ms (XGBoost/LightGBM) |
| Pre-trade risk check | <0.1ms | ~0.05ms |
| Max concurrent strategies | 20 (engine default, Orchestrator supports up to 100 via multi-engine scaling) | Configurable |
| Max symbols across all strategies | 5,000 | Configurable |
| gRPC reconnection | 1-60s (bounded backoff) | Exponential backoff 1-60s |
| Position snapshot interval | 5s | Configurable |
| Kill switch response | Immediate (same process) | Zero network latency |

### Design Goals

1. **Zero-latency risk controls** -- Pre-trade checks run in the same process as signal generation. No network hop.
2. **Strategy isolation** -- A bug in one strategy cannot crash another. Each strategy has its own position manager, risk budget, and circuit breaker.
3. **ML co-location** -- Inference happens in-process. Models load from Redis; no gRPC call for each prediction.
4. **Clean extensibility** -- New strategies implement 5 lifecycle hooks. No framework coupling.
5. **Observable by default** -- 19+ Prometheus metrics covering ticks, signals, orders, risk, ML, positions.

---

## 2. Design Principles

### P1: Co-locate Execution and Risk

Risk checks MUST NOT cross a network boundary. Every order goes through `PreTradeValidator.validate()` in the same function call stack as `strategy.on_tick()`. The kill switch sets an in-memory flag -- zero latency to halt.

### P2: Strategy Knows Nothing About Infrastructure

A strategy implementation (`BaseStrategy` subclass) receives `NormalizedTick`, returns `Signal | None`. It has no knowledge of gRPC, Redis, Kafka, Prometheus, or even which pod it runs in. All infrastructure wiring is in the `StrategyExecutionEngine`.

### P3: Immutable Messages, Mutable State

- `NormalizedTick`, `Signal`, `OrderRequest`, `OrderFill`, `RiskCheckResult` are **frozen dataclasses** (slots=True, frozen=True). They are created once and never modified.
- `Position`, `SymbolState`, `PortfolioSnapshot` are **mutable** -- they represent evolving state updated on every tick/fill.

### P4: Fail-Safe Defaults

When any component fails:
- ML model unavailable -> inference disabled, rule-based signals only
- gRPC stubs missing -> consumer retries every 30s with warning log
- Redis disconnected -> order publishing fails, signals are dropped/skipped (not queued)
- Risk check exception -> order is **rejected** (fail-closed, not fail-open)

### P5: Separate Live from Simulation

Pod 6 only handles **live trading**. Backtesting and paper trading run in Pod 8. This prevents CPU-heavy backtests from starving live strategy evaluation.

### P6: Observable Everything

Every decision point emits a Prometheus metric:
- Tick received? `engine_ticks_received_total`
- Signal generated? `engine_signals_generated_total{strategy_id, signal_type}`
- Risk rejected? `engine_risk_rejections_total{strategy_id, reason}`
- Order published? `engine_orders_published_total{strategy_id, side}`
- Fill received? `engine_fills_received_total{strategy_id}`
- Kill switch activated? `engine_kill_switch_activations_total{level}`

---

## 3. High-Level Design (HLD)

### 3.1 System Context

```
                    ┌──────────────────────────────────────────────────────────────┐
                    │                    Pod 6: Strategy Engine                     │
                    │              (1.5-2 CPU, 2 GB RAM)                           │
                    │                                                              │
  Pod 4             │  ┌─────────────┐   ┌──────────────┐   ┌─────────────────┐  │   Pod 5
  Feed Processor    │  │ gRPC Tick   │   │  Strategy    │   │  Order         │  │   Backend/OMS
  ─────────────────>│  │ Consumer    │──>│  Execution   │──>│  Publisher     │──│──────────────>
  gRPC StreamTicks  │  │             │   │  Engine      │   │  (Redis pub)   │  │   Redis orders:new
  (server stream)   │  └─────────────┘   │              │   └─────────────────┘  │
                    │                     │  ┌────────┐  │                         │
                    │                     │  │Strategy│  │   ┌─────────────────┐  │   Pod 5
                    │                     │  │Instance│  │   │  Position       │  │   Backend API
                    │                     │  │(1..N)  │  │   │  Reporter       │──│──────────────>
                    │                     │  └────────┘  │   │  (Redis SET)    │  │   Redis snapshot
                    │                     │              │   └─────────────────┘  │
                    │                     │  ┌────────┐  │                         │
  Pod 5             │  ┌─────────────┐   │  │ Risk   │  │                         │
  OMS fills         │  │ Fill        │   │  │Manager │  │                         │
  ─────────────────>│  │ Listener    │──>│  │(inline)│  │                         │
  Redis orders:fill │  │ (Redis sub) │   │  └────────┘  │                         │
                    │  └─────────────┘   │              │                         │
                    │                     │  ┌────────┐  │                         │
  Pod 7 (startup)   │                     │  │ ML     │  │                         │
  Redis DB 4        │                     │  │Infer.  │  │                         │
  ─ ─ ─ ─ ─ ─ ─ ─ >│                     │  │(<1ms)  │  │                         │
  ml:model:*:champion│                     │  └────────┘  │                         │
                    │                     └──────────────┘                         │
                    │                                                              │
                    │  ┌──────────────────────────────────────┐                   │
                    │  │  Health Server (:8002)                │                   │
                    │  │  GET /health  /ready  /metrics /status│                   │
                    │  └──────────────────────────────────────┘                   │
                    └──────────────────────────────────────────────────────────────┘
```

### 3.2 Component Overview

| Component | Class | Responsibility |
|-----------|-------|----------------|
| **Strategy Framework** | `BaseStrategy`, `STRATEGY_REGISTRY` | Abstract interface + strategy discovery |
| **Signal Pipeline** | `IndicatorEngine`, `ConditionEvaluator`, `SignalAggregator` | Tick -> indicators -> conditions -> combined signal |
| **Position Management** | `PositionManager`, `TrailingStopManager`, `PortfolioState` | Per-strategy positions, P&L, trailing stops, portfolio view |
| **Risk Management** | `PreTradeValidator`, `RealTimeMonitor`, `KillSwitch` | Pre-trade checks, continuous monitoring, emergency halt |
| **ML Inference** | `FeatureComputer`, `ModelServer`, `SignalScorer` | Feature engineering, model serving, score-to-signal |
| **Communication** | `GrpcTickConsumer`, `OrderPublisher`, `PositionReporter` | gRPC input, Redis order output, Redis position snapshots |
| **Engine** | `StrategyExecutionEngine` | Top-level orchestrator: tick loop, strategy deployment, shutdown |
| **Health** | FastAPI app on `:8002` | Liveness, readiness, Prometheus metrics, status JSON |

### 3.3 Technology Stack

| Area | Technology | Version | Purpose |
|------|-----------|---------|---------|
| Language | Python 3.12+ | 3.12+ | Async-first with type hints |
| Validation | Pydantic v2 | 2.5+ | Settings, config validation |
| IPC (input) | gRPC | grpcio 1.60+ | Tick stream from Pod 4, Control Plane from Pod 5 |
| IPC (output) | Redis pub/sub | redis-py 5.0+ | Orders to Pod 5, fills from Pod 5 |
| IPC (audit) | Kafka | confluent-kafka 2.3+ | Produce to `strategy.signals`, `risk.events` |
| DB (read-only) | asyncpg | 0.29+ | Position recovery, strategy config reads from Pod 1 |
| JSON | orjson | 3.9+ | Fast order/fill serialisation |
| Numerics | numpy | 1.26+ | Indicator computation |
| ML Inference | XGBoost, LightGBM | Latest | Tree model `.predict()` |
| ML Inference | ONNX Runtime | 1.17+ | LSTM/Transformer inference (optional) |
| Metrics | prometheus_client | Latest | Counters, gauges, histograms |
| HTTP | FastAPI + uvicorn | Latest | Health/metrics server |

---

## 4. Data Flow Architecture

### 4.1 End-to-End Data Flow

```
 Broker WebSocket    Pod 4 (Feed)       Pod 6 (Engine)              Pod 5 (OMS)          Broker API
 ┌────────────┐     ┌──────────┐       ┌────────────────────┐      ┌──────────────┐     ┌─────────┐
 │ Fyers WS   │     │ orjson   │       │                    │      │              │     │         │
 │ Zerodha WS │────>│ normalize│──gRPC>│ GrpcTickConsumer   │      │              │     │         │
 │ Upstox WS  │     │ dispatch │       │   │                │      │              │     │         │
 │ Shoonya WS │     └──────────┘       │   ▼                │      │              │     │         │
 └────────────┘                         │ tick_queue (10K)   │      │              │     │         │
                                        │   │                │      │              │     │         │
                                        │   ▼                │      │              │     │         │
                                        │ ┌──────────────┐   │      │              │     │         │
                                        │ │  Tick Loop    │   │      │              │     │         │
                                        │ │              │   │      │              │     │         │
                                        │ │  for each    │   │      │              │     │         │
                                        │ │  strategy:   │   │      │              │     │         │
                                        │ │              │   │      │              │     │         │
                                        │ │ 1. symbol    │   │      │              │     │         │
                                        │ │    filter    │   │      │              │     │         │
                                        │ │              │   │      │              │     │         │
                                        │ │ 2. mark-to-  │   │      │              │     │         │
                                        │ │    market    │   │      │              │     │         │
                                        │ │              │   │      │              │     │         │
                                        │ │ 3. realtime  │   │      │              │     │         │
                                        │ │    risk chk  │   │      │              │     │         │
                                        │ │              │   │      │              │     │         │
                                        │ │ 4. trailing  │   │      │              │     │         │
                                        │ │    stop chk  │   │      │              │     │         │
                                        │ │              │   │      │              │     │         │
                                        │ │ 5. on_tick() │   │      │              │     │         │
                                        │ │    -> Signal? │   │      │              │     │         │
                                        │ │              │   │      │              │     │         │
                                        │ │ 6. on_signal │   │      │              │     │         │
                                        │ │    -> Order?  │   │      │              │     │         │
                                        │ │              │   │      │              │     │         │
                                        │ │ 7. position  │   │      │              │     │         │
                                        │ │    sizing    │   │      │              │     │         │
                                        │ │              │   │      │              │     │         │
                                        │ │ 8. pre-trade │   │      │              │     │         │
                                        │ │    risk val. │   │      │              │     │         │
                                        │ │              │   │      │              │     │         │
                                        │ │ 9. publish   │──Redis──>│ OrderRouter  │────>│ Place   │
                                        │ │    order     │ pub/sub  │ OrderLifecycle│     │ Order   │
                                        │ └──────────────┘   │      │ FillTracker  │     │         │
                                        │                    │      │      │       │     │         │
                                        │                    │      │      │ fill  │<────│ Fill    │
                                        │ ┌──────────────┐   │      │      ▼       │     │ Ack     │
                                        │ │ Fill Handler  │<─Redis──│ publish_fill │     │         │
                                        │ │ PM.on_fill()  │  sub    │              │     │         │
                                        │ │ Strategy      │   │      └──────────────┘     └─────────┘
                                        │ │  .on_fill()   │   │
                                        │ └──────────────┘   │
                                        │                    │
                                        │ ┌──────────────┐   │
                                        │ │ Position     │   │
                                        │ │ Reporter     │──Redis──> engine:positions:snapshot
                                        │ │ (every 5s)   │  SET     (30s TTL, JSON)
                                        │ └──────────────┘   │
                                        └────────────────────┘
```

### 4.2 Tick Evaluation Pipeline (per tick, per strategy)

```
tick (NormalizedTick)
  │
  ├─ symbol_filter: tick.symbol in strategy.symbols ?
  │     └─ NO → skip
  │
  ├─ mark_to_market: PositionManager.mark_to_market(tick)
  │     └─ updates unrealized_pnl, max_favorable_excursion
  │
  ├─ realtime_risk: RealTimeMonitor.check_strategy(sid, pm)
  │     ├─ daily_loss_limit breached → KillSwitch.halt_strategy → skip
  │     ├─ exposure_limit breached → KillSwitch.halt_strategy → skip
  │     └─ OK → continue
  │
  ├─ trailing_stop: TrailingStopManager.update(position, tick)
  │     ├─ stop_hit → generate exit Signal → _handle_signal()
  │     └─ stop_not_hit → continue
  │
  ├─ strategy_eval: strategy.on_tick(tick) → Signal | None
  │     │
  │     │  (inside strategy.on_tick):
  │     ├─ IndicatorEngine.on_tick(tick) → dict[str, float]
  │     │     ├─ build/update candle (1-min boundary)
  │     │     ├─ if candle_closed: compute all indicators
  │     │     └─ return indicators (or empty dict)
  │     │
  │     ├─ [optional] ConditionEvaluator.evaluate(indicators, tick)
  │     │     ├─ evaluate buy_conditions → confidence
  │     │     ├─ evaluate sell_conditions → confidence
  │     │     └─ return ConditionResult(signal_type, confidence)
  │     │
  │     ├─ [optional ML] FeatureComputer.compute(indicators, price)
  │     │     └─ return np.array (11 features) or None
  │     │
  │     ├─ [optional ML] ModelServer.predict(features)
  │     │     └─ return {model_name: score} (-1 to +1)
  │     │
  │     ├─ [optional ML] SignalScorer.score(model_scores)
  │     │     └─ return (SignalType, confidence)
  │     │
  │     ├─ [optional] SignalAggregator.combine(rule, ml)
  │     │     └─ weighted combination with disagreement penalty
  │     │
  │     └─ return Signal(strategy_id, symbol, signal_type, price, confidence)
  │
  └─ Signal != None:
        │
        ├─ on_signal: strategy.on_signal(signal) → OrderRequest | None
        │     └─ default: BUY/SELL → MARKET order (qty=0 placeholder)
        │
        ├─ position_sizing: PositionManager.calculate_quantity(symbol, price)
        │     └─ qty = min(max_position_size - current_qty, risk_budget / price)
        │
        ├─ pre_trade_risk: PreTradeValidator.validate(order, ...)
        │     ├─ position_size check
        │     ├─ order_value check
        │     ├─ price_deviation check
        │     ├─ exposure check
        │     └─ duplicate check
        │     └─ ANY FAIL → reject, log, increment metrics → done
        │
        └─ publish: OrderPublisher.publish_order(order) → Redis "orders:new"
              └─ orjson.dumps → redis.publish
```

### 4.3 Fill Processing Pipeline (async background task)

```
Redis "orders:fill"
  │
  ├─ OrderPublisher._fill_listener()
  │     └─ orjson.loads → OrderFill → fill_queue.put_nowait()
  │
  └─ StrategyExecutionEngine._process_fills()
        │
        ├─ PositionManager.on_fill(fill)
        │     ├─ same-side fill → add to position, update avg_entry_price
        │     ├─ opposite-side fill → close/reduce position, compute realized_pnl
        │     └─ flip position if fill.quantity > current_qty
        │
        └─ strategy.on_fill(fill)
              └─ strategy-specific post-fill logic (optional)
```

### 4.4 Latency Budget

| Path | Step | Latency | Cumulative | Budget |
|------|------|---------|------------|--------|
| **Tick ingestion** | gRPC protobuf decode | 0.05ms | 0.05ms | Internal |
| | Queue put_nowait | 0.01ms | 0.06ms | Internal |
| **Evaluation** | Symbol filter (hashmap) | 0.01ms | 0.07ms | Internal |
| | Mark-to-market (per symbol) | 0.02ms | 0.09ms | Internal |
| | Realtime risk check | 0.02ms | 0.11ms | Internal |
| | Trailing stop update | 0.02ms | 0.13ms | Internal |
| | strategy.on_tick() | 0.2-0.5ms | 0.63ms | **<1ms** |
| | ML inference (if enabled) | 0.05-0.1ms | 0.73ms | **<1ms** |
| **Risk** | Pre-trade validation (5 checks) | 0.05ms | 0.78ms | **<0.1ms** |
| **Order** | orjson.dumps + Redis publish | 0.3ms | **1.08ms** | **<2ms** |
| **Total tick-to-order** | | | **~1ms** | **<2ms target** |

---

## 5. Core Data Models (LLD)

### 5.1 Enums

```python
class SignalType(str, Enum):
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"

class OrderSide(str, Enum):
    BUY = "buy"
    SELL = "sell"

class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    SL = "SL"
    SL_MARKET = "SL_MARKET"

class StrategyState(str, Enum):
    PENDING = "pending"
    DEPLOYING = "deploying"
    ACTIVE = "active"
    PAUSED = "paused"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"
```

### 5.2 Market Data

```python
@dataclass(slots=True, frozen=True)
class NormalizedTick:
    """Tick received from Feed Processor (Pod 4) via gRPC.
    Immutable -- created once from protobuf, never modified."""

    symbol: str           # e.g. "NSE:RELIANCE-EQ"
    timestamp: int        # exchange epoch-milliseconds
    price: float          # last traded price (LTP)
    volume: int           # traded volume
    bid: float = 0.0      # best bid
    ask: float = 0.0      # best ask
    broker: str = ""      # source broker
    sequence: int = 0     # monotonic sequence from Feed Processor
```

**Design notes:**
- `slots=True` reduces memory by ~40% vs dict-backed dataclass
- `frozen=True` ensures ticks are never accidentally mutated after creation
- `timestamp` is exchange-epoch-ms, NOT local time, for accurate latency measurement
- `sequence` enables gap detection by the consumer
- **OHLC is NOT on the gRPC wire.** The proto `Tick` message carries only LTP, bid, ask, volume, exchange_ts, and sequence. OHLC values are derived in-engine by `CandleBuilder` from streaming ticks and are available on `Candle` / `SymbolState` objects, not on `NormalizedTick`.

### 5.3 Strategy Configuration

```python
@dataclass(slots=True)
class StrategyConfig:
    """Deployment configuration injected into a strategy instance."""

    strategy_id: str                        # unique ID: "ema_1", "ml_nifty"
    name: str                               # human-readable: "EMA Crossover - Nifty"
    strategy_type: str                      # registry key: "ema_crossover"
    symbols: list[str]                      # symbols this strategy evaluates
    params: dict[str, Any] = field(...)     # strategy-specific parameters
    risk_budget: float = 50_000.0           # max capital for position sizing
    max_position_size: int = 100            # max quantity per symbol
    enabled: bool = True                    # deployable flag
```

### 5.4 Signals

```python
@dataclass(slots=True, frozen=True)
class Signal:
    """Output of strategy.on_tick(). Immutable."""

    strategy_id: str
    symbol: str
    signal_type: SignalType        # BUY, SELL, HOLD
    price: float                   # LTP at signal generation
    confidence: float = 1.0        # [0.0, 1.0] -- combined confidence
    timestamp: int = <epoch_ms>    # auto-generated
    metadata: dict[str, Any] = {}  # strategy-specific context
```

### 5.5 Orders

```python
@dataclass(slots=True, frozen=True)
class OrderRequest:
    """Sent to OMS (Pod 5) via Redis pub/sub 'orders:new'. Immutable."""

    strategy_id: str
    symbol: str
    side: OrderSide
    quantity: int
    price: float
    order_type: OrderType = MARKET
    stop_loss: float | None = None
    target: float | None = None
    trailing_stop_pct: float | None = None
    broker_id: str = ""             # broker routing hint (from Orchestrator via deploy config)
    idempotency_key: str = ""       # unique key for OMS deduplication (uuid4)
    tag: str = ""                   # user-defined tracking tag

@dataclass(slots=True, frozen=True)
class OrderAck:
    """Received from OMS (Pod 5) via Redis pub/sub 'orders:ack'. Immutable.
    Provides order lifecycle updates: accepted, rejected, partial_fill, cancelled."""

    order_id: str
    strategy_id: str
    symbol: str
    idempotency_key: str
    status: str                     # "accepted", "rejected", "partial_fill", "cancelled"
    reason: str | None = None       # rejection/cancellation reason
    timestamp: int = 0

@dataclass(slots=True, frozen=True)
class OrderFill:
    """Received from OMS (Pod 5) via Redis pub/sub 'orders:fill'. Immutable."""

    order_id: str
    strategy_id: str
    symbol: str
    side: OrderSide
    quantity: int
    fill_price: float
    timestamp: int
    fees: float = 0.0
```

### 5.6 Positions

```python
@dataclass(slots=True)
class Entry:
    """A single fill entry in a position. Mutable (tracked in list)."""
    fill_price: float
    quantity: int
    timestamp: int
    order_id: str = ""

@dataclass(slots=True)
class Position:
    """Live position state for one symbol in one strategy. Mutable."""
    strategy_id: str
    symbol: str
    side: OrderSide = BUY
    entries: list[Entry] = []
    current_qty: int = 0
    avg_entry_price: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    trailing_stop: float = 0.0
    max_favorable_excursion: float = 0.0    # peak unrealized profit
    last_price: float = 0.0
```

### 5.7 Risk

```python
@dataclass(slots=True, frozen=True)
class RiskCheckResult:
    """Outcome of a pre-trade risk check. Immutable."""
    approved: bool
    check_name: str = ""           # "position_size", "order_value", etc.
    reason: str | None = None      # rejection reason (None if approved)
```

### 5.8 Data Model Relationships

```
StrategyConfig ─────────> BaseStrategy (injected via on_start)
                              │
NormalizedTick ──on_tick()──> │ ──> Signal
                              │       │
Signal ────────on_signal()──> │ ──> OrderRequest
                              │       │
OrderFill ─────on_fill()────> │       │
                              │       ▼
                              │   PreTradeValidator ──> RiskCheckResult
                              │       │
                              │       ▼ (if approved)
                              │   OrderPublisher ──> Redis "orders:new"
                              │
OrderFill ──────────────────> PositionManager ──> Position (updated)
                                                      │
                              PortfolioState <─────────┘ (snapshot)
```

---

## 6. Strategy Framework (LLD)

### 6.1 BaseStrategy Interface

```python
class BaseStrategy(ABC):
    """Abstract base class. All strategies extend this."""

    name: str = "base"           # override in subclass
    version: str = "0.1.0"       # semantic version

    config: StrategyConfig | None = None
    _indicator_state: dict[str, Any] = {}

    # ── Lifecycle hooks (called by Engine) ──────────────────

    @abstractmethod
    def on_start(self, config: StrategyConfig) -> None:
        """Called once when strategy is deployed.
        Initialize indicators, warm-up buffers, load params."""

    @abstractmethod
    def on_tick(self, tick: NormalizedTick) -> Signal | None:
        """Called for every market tick matching strategy symbols.
        Return Signal to generate trade, None to skip."""

    def on_signal(self, signal: Signal) -> OrderRequest | None:
        """Convert signal to order request.
        Default: BUY/SELL → MARKET order with qty=0 (sized by PositionManager).
        Override for custom sizing, limit orders, bracket orders."""

    def on_fill(self, fill: OrderFill) -> None:
        """Called when an order fills. Update internal state if needed."""

    @abstractmethod
    def on_stop(self) -> None:
        """Called when strategy is undeployed. Cleanup."""

    # ── Helpers ─────────────────────────────────────────────

    def get_param(self, key: str, default: Any = None) -> Any:
        """Read strategy parameter from config.params dict."""
```

### 6.2 Lifecycle State Machine

```
                    deploy_strategy(config)
    ┌─────────┐ ──────────────────────────> ┌───────────┐
    │ PENDING │                              │ DEPLOYING │
    └─────────┘                              └─────┬─────┘
                                                    │
                                           on_start(config)
                                                    │
                                                    ▼
                                              ┌──────────┐
                              resume()        │  ACTIVE  │ <────────────┐
                          ┌──────────────────>│          │              │
                          │                   └──┬───┬───┘              │
                          │                      │   │                  │
                          │        pause()       │   │ undeploy()       │
                          │                      │   │                  │
                          ▼                      ▼   ▼                  │
                    ┌──────────┐          ┌───────────┐                │
                    │  PAUSED  │          │ STOPPING  │                │
                    └──────────┘          └─────┬─────┘                │
                                                │                      │
                                           on_stop()                   │
                                                │                      │
                                                ▼                      │
                                          ┌──────────┐                │
                                          │ STOPPED  │                │
                                          └──────────┘                │
                                                                       │
                                          ┌──────────┐                │
                                          │  ERROR   │── recovery ────┘
                                          └──────────┘
```

### 6.3 Strategy Registration (Plugin Pattern)

```python
# strategies/__init__.py

STRATEGY_REGISTRY: dict[str, type[BaseStrategy]] = {
    "ema_crossover":      EMACrossoverStrategy,
    "momentum_intraday":  MomentumIntradayStrategy,
    "chartink_920":       ChartInk920Strategy,
    "mean_reversion":     MeanReversionStrategy,
    "ml_signal":          MLSignalStrategy,
    "custom":             CustomStrategy,          # user-defined (sandboxed)
}
```

**Adding a new strategy:**
1. Create `strategies/my_strategy.py` extending `BaseStrategy`
2. Implement `on_start`, `on_tick`, `on_stop`
3. Add to `STRATEGY_REGISTRY` dict
4. Deploy via `engine.deploy_strategy(StrategyConfig(strategy_type="my_strategy", ...))`

No other code changes required. The engine discovers strategies through the registry.

### 6.4a CustomStrategy Sandboxing (User-Defined Strategies)

**File:** `strategies/custom.py`

**Purpose:** Allow user-defined Python strategies deployed via the Strategy Marketplace (Section 21) or Admin API. Custom strategies are sandboxed to prevent accidental or malicious interference.

**Sandbox restrictions:**
- **No I/O:** Custom strategies cannot perform network calls, file reads, or database queries. All I/O is blocked via restricted `__builtins__`.
- **CPU timeout:** `on_tick()` is wrapped in a 5ms hard timeout. Exceeding the timeout triggers a `StrategyTimeoutError` and the strategy circuit breaker.
- **Memory limit:** 50MB per custom strategy (half of built-in limit). Enforced via `tracemalloc` monitoring.
- **Import whitelist:** Only `math`, `statistics`, `collections`, `dataclasses`, `typing`, and `numpy` are importable. All other imports raise `ImportError`.
- **No global state:** Each custom strategy instance runs with isolated `__dict__`. No access to `STRATEGY_REGISTRY`, engine internals, or other strategies.

**Deployment flow:**
1. User uploads Python strategy code via Backend API (Pod 5)
2. Backend validates syntax, runs static analysis (AST inspection for forbidden constructs)
3. Backend persists to TimescaleDB `strategy_configs` table with `strategy_type="custom"`
4. Orchestrator deploys via Control Plane gRPC to Engine
5. Engine loads code via `exec()` in sandboxed namespace, registers as `CustomStrategy` subclass

### 6.4 Strategy Contract Rules

1. **`on_tick` must be non-blocking** -- no I/O, no sleeps, no locks. Target: <0.5ms per call.
2. **`on_tick` must be exception-safe** -- Engine catches all exceptions and continues to next strategy.
3. **Strategies do NOT manage positions** -- They return `Signal`, the engine handles sizing, risk, and execution.
4. **Strategies do NOT access shared state** -- Each strategy has its own `IndicatorEngine` instance.
5. **`on_signal` default is sufficient** -- Only override if you need custom order types (limit, bracket, etc.).

### 6.5 Strategy Isolation and Resource Management

**Resource Limits per Strategy:**
- **Memory:** 100MB per strategy (configurable via `ENGINE_STRATEGY_MEMORY_LIMIT_MB`)
- **CPU:** 10% of single core per tick evaluation (enforced via asyncio task priority)
- **Execution Time:** 5ms per tick evaluation (configurable timeout)
- **Exception Isolation:** Strategy exceptions caught and logged, other strategies continue

**Resource Monitoring:**
```python
@dataclass
class ResourceUsage:
    strategy_id: str
    memory_mb: float
    cpu_percent: float
    avg_tick_processing_time_ms: float
    max_tick_processing_time_ms: float
    error_count: int
    last_reset: int
    circuit_breaker_state: str  # "closed", "half_open", "open"
```

**Isolation Mechanisms:**
- **Memory Isolation:** Each strategy runs in dedicated process memory space
- **Thread Isolation:** Strategies execute in separate asyncio task groups
- **Exception Containment:** Strategy exceptions don't propagate to engine or other strategies
- **Resource Quotas:** CPU and memory usage tracked and enforced per strategy

**Circuit Breaker Integration:**
- Resource exhaustion triggers strategy-specific circuit breaker
- Automatic recovery with exponential backoff
- Manual override capability via admin API

**Prometheus Resource Metrics:**
```
engine_strategy_memory_usage_mb{strategy_id}
engine_strategy_cpu_usage_percent{strategy_id}
engine_strategy_processing_time_ms{strategy_id, percentile="p95"}
engine_strategy_error_rate{strategy_id}
engine_strategy_circuit_breaker_state{strategy_id}
```

---

## 7. Signal Pipeline (LLD)

### 7.1 IndicatorEngine

**File:** `signal_pipeline/indicator_engine.py`

**Purpose:** Build 1-minute OHLCV candles from ticks, compute technical indicators on candle close.

**Architecture:**

```
tick
  ├─ _update_candle(state, tick)
  │     ├─ same candle interval → update H/L/C/V
  │     └─ new candle interval → close current candle, start new one
  │
  └─ candle_closed?
        ├─ YES + len >= 5 → _compute_indicators(state)
        └─ NO → return {}
```

**Per-Symbol State:**

```python
@dataclass
class SymbolState:
    candles: deque[Candle]        # maxlen=300 (rolling window)
    current_candle: Candle | None  # candle being built
    candle_interval_ms: int = 60_000  # 1-minute default
    tick_count: int = 0
    last_price: float = 0.0
```

**Supported Indicators:**

| Indicator | Key(s) | Period | Algorithm |
|-----------|--------|--------|-----------|
| SMA | `sma_20`, `sma_50` | 20, 50 | `np.mean(closes[-period:])` |
| EMA | `ema_9`, `ema_21` | 9, 21 | Recursive: `α*x + (1-α)*prev` |
| RSI | `rsi_14` | 14 | Wilder's smoothing: `100 - 100/(1+RS)` |
| MACD | `macd`, `macd_signal`, `macd_histogram` | 12/26/9 | EMA(12) - EMA(26), Signal=EMA(9 of MACD) |
| Bollinger Bands | `bb_upper`, `bb_middle`, `bb_lower` | 20, 2σ | `mean ± 2*std` |
| ATR | `atr_14` | 14 | `mean(max(H-L, |H-C_prev|, |L-C_prev|))` |
| Volume MA | `volume_ma_20`, `volume_ratio` | 20 | `current_vol / mean(volumes[-20:])` |

**Implementation Notes:**
- Pure numpy -- no TA-Lib dependency (optional fallback)
- Rolling window of 300 candles = 5 hours of 1-min data (full trading session)
- Indicators only update on candle close (not on every tick) to avoid noise
- `get_indicators(symbol)` computes on-demand for strategies that need mid-candle values

### 7.2 ConditionEvaluator

**File:** `signal_pipeline/condition_evaluator.py`

**Purpose:** Evaluate composable entry/exit conditions against indicator values.

**Architecture:**

```python
class Condition:
    name: str                                    # "ema_crossover"
    evaluate: Callable[[dict[str, float]], bool]  # lambda predicate
    weight: float = 1.0                          # importance weight

class ConditionEvaluator:
    _buy_conditions: list[Condition]
    _sell_conditions: list[Condition]
    _min_confidence: float

    def evaluate(indicators, tick) -> ConditionResult:
        buy_conf = _evaluate_side(buy_conditions, indicators)
        sell_conf = _evaluate_side(sell_conditions, indicators)
        # Higher confidence wins, must exceed min_confidence
```

**Confidence formula:**

```
confidence = sum(triggered_weights) / sum(all_weights)
```

Example with 3 conditions (weights: 1.0, 0.5, 0.5, total=2.0):
- 2 of 3 trigger (weights 1.0 + 0.5 = 1.5) → confidence = 1.5/2.0 = 0.75

**Error handling:** Missing indicator keys → condition evaluates to False (KeyError caught). A strategy with partially-warmed indicators won't generate spurious signals.

### 7.3 SignalAggregator

**File:** `signal_pipeline/signal_aggregator.py`

**Purpose:** Combine rule-based and ML signals into a single weighted decision.

**Weighting scheme:**

```python
# Both sources agree:
final_confidence = (w_rules * rule_conf + w_ml * ml_conf) / (w_rules + w_ml)
# Default: w_rules=0.7, w_ml=0.3

# Sources disagree:
final_confidence = max(rule_conf, ml_conf) * 0.7  # 30% penalty
final_type = stronger signal's direction

# ML unavailable:
final_confidence = rule_confidence  # rule-only mode
```

**Filtering:**
- `final_type == HOLD` → return None
- `final_confidence < min_confidence (0.5)` → return None
- Otherwise → return `Signal` with combined metadata

---

## 8. Position Management (LLD)

### 8.1 PositionManager

**File:** `positions/position_manager.py`

**Purpose:** Track per-strategy, per-symbol positions with fill handling, mark-to-market, and position sizing.

**Class: `PositionManager`**

```python
class PositionManager:
    strategy_id: str
    max_position_size: int      # max qty per symbol
    risk_budget: float          # max capital for sizing
    _positions: dict[str, Position]  # symbol -> Position
    _daily_realized_pnl: float
    _redis: Redis | None        # for position persistence
```

**Position Persistence (restart safety):**

Positions are persisted to Redis on every fill and at periodic intervals to survive Pod 6 restarts.

| Event | Action | Redis Key |
|-------|--------|-----------|
| On fill | `SET` position JSON | `engine:position:{strategy_id}:{symbol}` |
| Every 30s | `SET` all positions | `engine:positions:{strategy_id}` |
| On shutdown | `SET` all positions | `engine:positions:{strategy_id}` |
| On startup | `GET` all positions | `engine:positions:{strategy_id}` |

Redis keys have a 24-hour TTL (refreshed on each write). If the engine is down for >24 hours, positions are recovered from TimescaleDB via `DatabaseReader`.

Fill deduplication is also persisted to Redis: `SADD engine:fills:processed {fill_id}` with a 24-hour TTL. This prevents position corruption from replayed fills after restart.

**Key Operations:**

| Method | Trigger | Behaviour |
|--------|---------|-----------|
| `on_fill(fill)` | Order filled by OMS | Add to position (same side) or close/reduce (opposite side). Compute realized P&L. Handle position flips. |
| `mark_to_market(tick)` | Every tick | Update `unrealized_pnl = (price - avg_entry) * qty`. Track `max_favorable_excursion`. Update Prometheus `engine_daily_pnl`. |
| `calculate_quantity(symbol, price)` | Before order publish | `qty = min(max_position - current, budget / price)`. Cap at max_position_size. |
| `get_position(symbol)` | Risk checks, reporting | Returns Position or None if flat. |
| `reset_daily()` | Start of trading day | Reset `_daily_realized_pnl`, per-position `realized_pnl`. |

**Fill Handling Detail:**
- **Deduplication:** Uses an in-memory LRU cache (max 1,000 items) to track processed `fill_id`s. Duplicate fills are logged and ignored to prevent position corruption.

```
fill.side == position.side (or flat):
  → Add entry: total_cost = avg * qty + fill * fill_qty
  → New avg = total_cost / new_qty

fill.side != position.side:
  → close_qty = min(fill.quantity, position.current_qty)
  → realized_pnl += (fill_price - avg_entry) * close_qty  [for longs]
  → position.current_qty -= close_qty
  → if fill.quantity > close_qty:
      → FLIP: new position in opposite direction with remaining qty
```

### 8.2 TrailingStopManager

**File:** `positions/trailing_stop.py`

**Purpose:** Dynamic trailing stop adjustment. Stop only moves in the profitable direction.

**Configuration:**

```python
@dataclass
class StopConfig:
    trail_pct: float = 1.5        # percentage trail
    atr_multiplier: float = 0.0   # if > 0, use ATR-based
    initial_stop_pct: float = 2.0 # initial stop loss %
```

**Algorithm:**

```
LONG position:
  trail_distance = price * trail_pct/100  (or atr_multiplier * ATR)
  new_stop = price - trail_distance
  trailing_stop = max(trailing_stop, new_stop)  # ONLY moves UP
  if price <= trailing_stop → EXIT SIGNAL (SELL)

SHORT position:
  new_stop = price + trail_distance
  trailing_stop = min(trailing_stop, new_stop)  # ONLY moves DOWN
  if price >= trailing_stop → EXIT SIGNAL (BUY)
```

Exit signals have `confidence=1.0` and `metadata={"reason": "trailing_stop", "stop_level": ...}`.

### 8.3 PortfolioState

**File:** `positions/portfolio_state.py`

**Purpose:** Aggregated view across all strategy PositionManagers.

**Snapshot structure:**

```python
@dataclass
class PortfolioSnapshot:
    strategies: list[StrategySnapshot]  # per-strategy breakdown
    total_exposure: float               # sum of |qty * price| across all
    total_realized_pnl: float
    total_unrealized_pnl: float
    total_pnl: float                    # realized + unrealized
    peak_pnl: float                     # high water mark
    drawdown: float                     # peak_pnl - total_pnl

@dataclass
class StrategySnapshot:
    strategy_id: str
    open_position_count: int
    total_exposure: float
    realized_pnl: float
    unrealized_pnl: float
    total_pnl: float
```

**Prometheus updates on every snapshot:**
- `engine_exposure_total{strategy_id}` per strategy
- `engine_drawdown_current{strategy_id}` portfolio drawdown

### 8.4 Corporate Actions & Position Reconciliation

#### **Corporate Actions Data Source**

Corporate action data is sourced via a multi-step pipeline:

1. **Primary source:** Pod 7 (Workers) runs a daily Celery Beat task at 16:00 IST that fetches corporate actions from broker APIs (Fyers/Zerodha provide corporate action feeds) and writes them to TimescaleDB table `corporate_actions`.
2. **Engine consumption:** Pod 6 reads corporate actions from TimescaleDB via `DatabaseReader` (Section 11.5) at 09:00 IST daily (pre-market), filtering for `ex_date = today`.
3. **Fallback:** If broker API data is unavailable, corporate actions can be manually inserted via the Backend API (Pod 5) admin endpoint `POST /api/v1/admin/corporate-actions`.
4. **Real-time alerts:** NSE/BSE exchange announcements pushed via Kafka `strategy.events` topic by Pod 7 workers when detected.

```python
@dataclass(slots=True, frozen=True)
class CorporateAction:
    symbol: str
    action_type: str          # "split", "dividend", "merger", "rights"
    ex_date: str              # YYYY-MM-DD
    ratio: float              # split ratio (2.0 = 2:1), dividend amount, exchange ratio
    source: str               # "fyers_api", "zerodha_api", "manual", "nse_feed"
    verified: bool = False    # manually verified by admin
```

#### **Corporate Actions Handling**

**Stock Splits:**
```python
# Automatic position adjustment on split announcement
if corporate_action.type == "split" and corporate_action.ratio == 2.0:
    # 2:1 split - double quantity, halve price
    position.current_qty *= 2
    position.avg_entry_price /= 2
    # Adjust trailing stops proportionally
    position.trailing_stop /= 2
```

**Dividend Payments:**
- Cash dividends: Automatic cash position updates
- Stock dividends: Position quantity adjustments
- Special dividends: One-time cash credits

**Mergers & Acquisitions:**
- Symbol mapping: Automatic position transfer to new symbol
- Ratio adjustments: Handle exchange ratios (e.g., 1:0.5 merger)
- Cash consideration: Convert partial cash mergers

**Rights Issues:**
- Subscription price handling
- Dilution calculations
- Automatic position size adjustments

#### **Position Reconciliation System**

**End-of-Day Reconciliation:**
```python
@dataclass
class ReconciliationResult:
    symbol: str
    broker_quantity: int
    engine_quantity: int
    discrepancy: int
    discrepancy_pct: float
    action_taken: str  # "none", "adjusted", "alerted"
    timestamp: int
```

**Reconciliation Rules:**
- Discrepancy < 0.01% of position: Auto-correct silently
- Discrepancy < 1% of position: Log warning, manual review
- Discrepancy > 1% of position: Alert, halt strategy, manual intervention

**Reconciliation Frequency:**
- Intraday: Every 30 minutes during market hours
- End-of-day: Comprehensive reconciliation against broker statements
- On-demand: Manual trigger via API

**Cross-Component Reconciliation (Engine ↔ OMS):**

The Engine PositionManager and OMS FillTracker both track positions from fills but at different granularities. A periodic cross-check ensures they agree:

```python
# Runs every 30 minutes (same schedule as intraday reconciliation)
async def reconcile_with_oms(self, oms_gateway: OMSGateway) -> list[ReconciliationResult]:
    """Compare Engine net position per symbol with OMS cumulative fills."""
    results = []
    for strategy_id, pm in self._position_managers.items():
        for symbol, position in pm.all_positions().items():
            oms_orders = await oms_gateway.get_orders(
                OrderFilters(strategy_id=strategy_id, symbol=symbol, status=["filled", "partial"])
            )
            oms_net_qty = sum(
                o.filled_quantity * (1 if o.side == "buy" else -1) for o in oms_orders
            )
            if position.current_qty != oms_net_qty:
                results.append(ReconciliationResult(
                    symbol=symbol,
                    broker_quantity=oms_net_qty,     # OMS is closer to broker truth
                    engine_quantity=position.current_qty,
                    discrepancy=abs(position.current_qty - oms_net_qty),
                    action="pending",
                    timestamp=int(time.time() * 1000),
                ))
                ENGINE_RECONCILIATION_DISCREPANCIES.labels(severity="oms_drift").inc()
    return results
```

**Resolution:** OMS position is authoritative (it receives fills directly from brokers). Engine corrects its position to match OMS when discrepancy detected. Alert sent for manual review.

**Discrepancy Resolution:**
1. **Automatic Corrections:** Small discrepancies fixed immediately
2. **Manual Review Queue:** Medium discrepancies flagged for review
3. **Emergency Procedures:** Large discrepancies trigger position freeze

#### **Position Audit Trail**

**Complete Position History:**
```python
@dataclass
class PositionAuditEntry:
    timestamp: int
    action: str  # "fill", "split", "dividend", "reconciliation"
    symbol: str
    quantity_before: int
    quantity_after: int
    price_before: float
    price_after: float
    reason: str
    source: str  # "broker", "corporate_action", "reconciliation"
```

**Audit Metrics:**
```
engine_position_audits_total{action_type, outcome}
engine_reconciliation_discrepancies_total{severity}
engine_corporate_actions_processed_total{action_type}
```

---

## 9. Risk Management (LLD)

### 9.1 Three-Layer Architecture

```
┌────────────────────────────────────────────────────────────────┐
│ Layer 1: Pre-Trade Validation (inline, <0.1ms)                │
│ ┌──────────────┐ ┌──────────────┐ ┌────────────────────────┐  │
│ │ Position Size│ │ Order Value  │ │ Price Deviation        │  │
│ │ Check        │ │ Check        │ │ Check (LTP ±5%)        │  │
│ └──────────────┘ └──────────────┘ └────────────────────────┘  │
│ ┌──────────────┐ ┌──────────────┐                             │
│ │ Exposure     │ │ Duplicate    │  Run order: cheapest first  │
│ │ Check        │ │ Check (1s)   │  First failure = REJECT     │
│ └──────────────┘ └──────────────┘                             │
├────────────────────────────────────────────────────────────────┤
│ Layer 2: Real-Time Monitoring (continuous, every tick)         │
│ ┌──────────────┐ ┌──────────────┐ ┌────────────────────────┐  │
│ │ Daily P&L    │ │ Drawdown     │ │ Exposure Limit         │  │
│ │ Limit        │ │ Monitor      │ │ Monitor                │  │
│ │ (-50K halt)  │ │ (10% halt)   │ │ (2M halt)              │  │
│ └──────────────┘ └──────────────┘ └────────────────────────┘  │
│ ┌──────────────┐                                              │
│ │ Dead Man     │  Triggers: strategy halt or engine halt      │
│ │ Switch (120s)│  Warning zone at 80% of limits               │
│ └──────────────┘                                              │
├────────────────────────────────────────────────────────────────┤
│ Layer 3: Kill Switch (immediate, in-memory)                   │
│ ┌──────────────┐ ┌──────────────┐ ┌────────────────────────┐  │
│ │ Strategy     │ │ Engine       │ │ System                 │  │
│ │ Halt         │ │ Halt         │ │ Halt                   │  │
│ │ (1 strategy) │ │ (all strats) │ │ (emergency square-off) │  │
│ └──────────────┘ └──────────────┘ └────────────────────────┘  │
└────────────────────────────────────────────────────────────────┘
```

### 9.2 PreTradeValidator

**File:** `risk/pre_trade_validator.py`

**Purpose:** Layer 1. Six inline checks run on every order before publishing. All checks are pure computation (no I/O).

| # | Check | Default Limit | Logic |
|---|-------|---------------|-------|
| 1 | Position Size | 1,000 qty | `abs(current + order.qty) > max_position_size` |
| 2 | Order Value | ₹500,000 (from `risk_policies`) | `order.qty * order.price > max_order_value` |
| 3 | Price Deviation | 5% | `abs(order.price - LTP) / LTP * 100 > max_deviation` |
| 4 | Exposure | ₹2,000,000 | `current_exposure + order_value > max_exposure` |
| 5 | Duplicate | 1,000ms window | Same `strategy:symbol:side` within window |
| 6 | Rate Limit | 10 orders/sec | Sliding window counter per strategy_id |

> **Note:** All risk defaults are overridden at runtime by `chetak-risk-common.PolicyLoader` reading from the `risk_policies` TimescaleDB table every 60s. See IMPLEMENTATION_BLUEPRINT.md for DDL.

**Execution order:** Cheapest checks first. First failure stops all subsequent checks (fail-fast).

**Duplicate detection:** Key format `{strategy_id}:{symbol}:{side}`. Stores last order timestamp. Cleanup when map exceeds 1000 entries.

**Rate limiting:** Prevents runaway strategies from flooding the OMS. Uses a sliding window counter per `strategy_id`. Configurable via `ENGINE_MAX_ORDERS_PER_SEC` (default: 10/sec, loaded from `risk_policies.rate_limit_per_sec`). A strategy exceeding the rate limit has ALL subsequent orders rejected until the window slides. The `engine_risk_rejections_total{reason="rate_limit"}` counter tracks rate-limited orders.

**Prometheus metrics on every check:**
- `engine_risk_checks_total{check_name, result=pass|fail}`
- `engine_risk_rejections_total{strategy_id, reason}`

### 9.3 RealTimeMonitor

**File:** `risk/realtime_monitor.py`

**Purpose:** Layer 2. Continuous monitoring on every tick. Triggers kill switch when limits breached.

**Two check scopes:**

| Scope | Method | Checks | Action on Breach |
|-------|--------|--------|------------------|
| **Per-strategy** | `check_strategy(sid, pm)` | Daily P&L limit, Exposure limit | `KillSwitch.halt_strategy(sid)` |
| **Portfolio** | `check_portfolio()` | Dead man switch, Portfolio drawdown | `KillSwitch.halt_engine()` |

**Warning zone:** At 80% of daily loss limit, `engine_circuit_breaker_state` is set to 1 (warning). At 100%, it's set to 2 (halted).

**Drawdown calculation:**
```
drawdown_pct = (peak_pnl - current_pnl) / peak_pnl * 100
if drawdown_pct > max_drawdown_pct → halt engine
```

### 9.4 KillSwitch

**File:** `risk/kill_switch.py`

**Purpose:** Layer 3. Advanced circuit breaker system with adaptive thresholds and multi-level emergency halt.

#### **Circuit Breaker States**

```
CLOSED ── error rate > threshold ──> HALF_OPEN ── success ──> CLOSED
    │                                      │
    │                                      └─ failure ──> OPEN
    │
    └─ critical failure ──> OPEN ── timeout ──> HALF_OPEN
```

**State Definitions:**
- **CLOSED:** Normal operation, all requests pass through
- **HALF_OPEN:** Testing recovery, limited traffic (10% of normal)
- **OPEN:** Fully isolated, all requests fail fast

#### **Adaptive Thresholds**

**Dynamic Error Rate Calculation:**
```python
# Exponential moving average with adaptive window
error_rate = ema(error_count, alpha=0.1)
success_rate = ema(success_count, alpha=0.1)

# Adjust thresholds based on market volatility
volatility_multiplier = 1.0 + (vix_index / 100.0)  # VIX-based adjustment
threshold = base_threshold * volatility_multiplier
```

**Time-of-Day Sensitivity:**
- Pre-market (9:00-9:15): 2x more sensitive (stricter thresholds)
- Regular hours (9:15-15:30): Standard thresholds
- Extended hours: 1.5x less sensitive (looser thresholds)

#### **Three-Level Emergency Halt**

| Level | Scope | Trigger | Action | Recovery |
|-------|-------|---------|--------|----------|
| **Strategy** | 1 strategy | Daily loss (₹25K) or exposure breach (₹2M) | Pause strategy, skip tick evaluation | `resume_strategy(sid)` (manual/AI) |
| **Engine** | All strategies | Dead man switch (120s) or max drawdown (5%) | Stop all evaluations, maintain positions | `resume_engine()` (manual only) |
| **System** | Entire system | Critical infrastructure failure | Cancel all orders, attempt square-off, alert | Manual intervention |

#### **Advanced Circuit Breaker Features**

**Strategy-Specific Circuit Breakers:**
```python
@dataclass
class StrategyCircuitBreaker:
    strategy_id: str
    state: CircuitState
    error_count: int
    success_count: int
    last_error_time: float
    consecutive_failures: int
    adaptive_threshold: float
```

**Resource-Based Triggers:**
- Memory usage >90% → strategy circuit breaker activation
- CPU usage >95% → engine-wide throttling
- Queue depth >80% → backpressure circuit breaker

**Market Condition Integration:**
- High volatility periods: Lower error thresholds
- Low liquidity periods: Higher position size limits
- Holiday trading: Stricter risk controls

#### **Dead Man Switch**

**Multi-Level Heartbeat Monitoring:**
```python
# Primary heartbeat: every tick
tick_heartbeat = time.monotonic()

# Secondary heartbeat: every 1 second (background task)
secondary_heartbeat = time.monotonic()

# Tertiary heartbeat: external health check
external_heartbeat = redis.get("engine:heartbeat")
```

**Failure Detection Logic:**
```python
dead_man_triggered = (
    (now - tick_heartbeat > 120) or
    (now - secondary_heartbeat > 30) or
    (now - external_heartbeat > 300)
)
```

**Protection Coverage:**
- Frozen event loop
- Stuck gRPC stream
- Process hang/crash
- Network partition
- External monitoring failure

#### **Status Query API**

```python
kill_switch.get_status() → {
    "engine_halted": bool,
    "halted_strategies": ["ema_1", "ml_nifty"],
    "dead_man_triggered": bool,
    "seconds_since_heartbeat": float,
    "circuit_breakers": {
        "ema_1": {"state": "half_open", "error_rate": 0.15},
        "ml_nifty": {"state": "closed", "error_rate": 0.02}
    },
    "adaptive_thresholds": {
        "error_rate_limit": 0.10,
        "volatility_multiplier": 1.2
    }
}
```

#### **Recovery Automation**

**Automatic Recovery Logic:**
- Circuit breaker OPEN → HALF_OPEN after 60 seconds
- Strategy halt → automatic resume after 5 minutes if conditions improve
- Dead man trigger → automatic recovery if heartbeat resumes within 30 seconds

**Manual Override Capabilities:**
- Force resume specific strategy: `kill_switch.force_resume("strategy_id")`
- Emergency system halt: `kill_switch.emergency_halt()`
- Reset all circuit breakers: `kill_switch.reset_all()`

---

## 10. ML Inference (LLD)

### 10.1 Architecture Overview

```
Pod 7 (Workers)                    Pod 6 (Strategy Engine)
┌──────────────────────┐          ┌──────────────────────────────┐
│ ML Training Pipeline │          │  ML Inference Module          │
│                      │          │                              │
│ TimescaleDB          │          │  ┌────────────────────────┐  │
│   → FeatureEng       │          │  │ FeatureComputer        │  │
│   → XGBoost.fit()    │          │  │ .compute(indicators,   │  │
│   → LightGBM.fit()   │          │  │          price)        │  │
│   → Validation       │          │  │ → 11-feature vector    │  │
│   → pickle.dumps()   │          │  └─────────┬──────────────┘  │
│   → Redis SET        │─ Redis ─>│            │                 │
│     model:xgboost_   │  DB 4    │  ┌─────────▼──────────────┐  │
│     signal:latest    │          │  │ ModelServer             │  │
│     model:xgboost_   │          │  │ .predict(features)     │  │
│     signal:version   │          │  │ → {model: score}       │  │
│                      │          │  │ score in [-1, +1]      │  │
│ Schedule: nightly    │          │  └─────────┬──────────────┘  │
│ 16:00 IST            │          │            │                 │
└──────────────────────┘          │  ┌─────────▼──────────────┐  │
                                   │  │ SignalScorer            │  │
                                   │  │ .score(model_scores)   │  │
                                   │  │ → (SignalType, conf)   │  │
                                   │  └────────────────────────┘  │
                                   └──────────────────────────────┘
```

### 10.2 FeatureComputer

**File:** `ml/feature_computer.py`

**Purpose:** Transform indicator dict into a fixed-length numpy feature vector.

**Feature Categories:**

The FeatureComputer produces features across three categories, aligned with `SYSTEM_ARCHITECTURE.md` Pod 6 specification:

**Category 1: Technical Features (11 features -- core, always computed):**

| Index | Feature Name | Formula | Range |
|-------|-------------|---------|-------|
| 0 | `rsi_14` | RSI(14) | 0-100 |
| 1 | `macd` | MACD line value | Unbounded |
| 2 | `macd_signal` | Signal line value | Unbounded |
| 3 | `macd_histogram` | MACD - Signal | Unbounded |
| 4 | `ema_9_ratio` | EMA(9) / price | ~0.95-1.05 |
| 5 | `ema_21_ratio` | EMA(21) / price | ~0.95-1.05 |
| 6 | `sma_20_ratio` | SMA(20) / price | ~0.95-1.05 |
| 7 | `sma_50_ratio` | SMA(50) / price | ~0.90-1.10 |
| 8 | `bb_position` | (price - BB_lower) / (BB_upper - BB_lower) | 0-1 |
| 9 | `atr_14_pct` | ATR(14) / price * 100 | 0-10 |
| 10 | `volume_ratio` | current_volume / MA(20) | 0-∞ |

**Category 2: Pattern Features (4 features -- optional, enabled via `ENGINE_PATTERN_FEATURES_ENABLED`):**

| Index | Feature Name | Formula | Range |
|-------|-------------|---------|-------|
| 11 | `doji_score` | Body/range ratio < 0.1 → 1.0 | 0 or 1 |
| 12 | `engulfing_score` | Current body engulfs prior body | -1 (bearish), 0, +1 (bullish) |
| 13 | `support_distance` | (price - nearest support) / ATR | Unbounded |
| 14 | `resistance_distance` | (nearest resistance - price) / ATR | Unbounded |

Support/resistance levels computed from rolling 50-candle pivot highs/lows.

**Category 3: Order Flow Features (3 features -- optional, enabled via `ENGINE_ORDERFLOW_FEATURES_ENABLED`):**

| Index | Feature Name | Formula | Source | Range |
|-------|-------------|---------|--------|-------|
| 15 | `bid_ask_imbalance` | (bid_vol - ask_vol) / (bid_vol + ask_vol) | OMS BookPublisher via Redis `oms:book:{symbol}` | -1 to +1 |
| 16 | `trade_flow_ratio` | buy_initiated_volume / total_volume | OMS BookPublisher via Redis `oms:book:{symbol}` | 0-1 |
| 17 | `spread_pct` | (ask - bid) / mid_price * 100 | OMS BookPublisher via Redis `oms:book:{symbol}` | 0-∞ |

**Data source:** Order flow features are sourced from the OMS `BookPublisher` (see [OMS_ARCHITECTURE.md](OMS_ARCHITECTURE.md) Section 12), which publishes OMS book state (bid/ask volume, spread, midpoint, imbalance) to Redis keys `oms:book:{symbol}` every 1 second. The `FeatureComputer` reads these Redis keys when computing order flow features, rather than deriving them directly from raw `NormalizedTick` bid/ask fields. This provides richer data since OMS tracks all pending order volume, not just top-of-book quotes.

**Fallback:** If `oms:book:{symbol}` key is missing (TTL expired or OMS not publishing), falls back to `NormalizedTick.bid`/`NormalizedTick.ask` for spread_pct and returns NaN for volume-based features (bid_ask_imbalance, trade_flow_ratio).

**Total feature vector:** 11 (always) + 4 (optional) + 3 (optional) = up to 18 features. Models trained in Pod 7 must be feature-aligned.

**Design notes:**
- Ratio features (index 4-7) normalise by price for scale invariance
- BB position maps to [0,1] for consistent model input range
- Returns `None` if `indicators` is empty or `price <= 0`
- Output dtype: `np.float32` (sufficient precision for ML models)
- Optional features disabled by default; enable per strategy via config

**Critical:** Implementation must match offline feature engineering in Pod 7 exactly. Any deviation will degrade model performance. Strict parity tests are required.

### 10.3 ModelServer

**File:** `ml/model_server.py`

**Purpose:** Load serialised ML models from Redis DB 4, serve predictions.

**Supported model formats:**

| Model | Deserialization | Inference | Typical Latency |
|-------|----------------|-----------|-----------------|
| XGBoost | `xgb.Booster.load_model(bytearray)` | `model.predict(DMatrix)` | <0.1ms |
| LightGBM | `lgb.Booster(model_str=data.decode())` | `model.predict(features)` | <0.1ms |
| ONNX (LSTM/Transformer) | `ort.InferenceSession(model_bytes)` | `session.run(None, inputs)` | <1ms |
| Fallback | `pickle.loads(data)` | `model.predict(features)` | varies |

**ONNX Runtime integration:** LSTM and Transformer models trained in Pod 7 (PyTorch) are exported to ONNX format via `torch.onnx.export()`. The `onnxruntime` library provides deterministic, GIL-free inference. ONNX models are optional -- enabled via `ENGINE_ONNX_INFERENCE_ENABLED=true`.

**Redis key schema (DB 4, aligned with AI_ML_ARCHITECTURE.md and WORKER_ARCHITECTURE.md):**
- `ml:model:{type}:champion` → serialised bytes of current production model
- `ml:model:{type}:challenger` → serialised bytes of A/B test candidate (optional)
- `ml:model:{type}:shadow` → serialised bytes of shadow model (optional)
- `ml:model:{model_id}:meta` → JSON `RegisteredModel` metadata
- Model types loaded: `xgboost_signal`, `lightgbm_signal`, `lstm_pattern` (optional ONNX)
- ModelServer loads the `champion` alias by default; optionally runs `shadow` for comparison logging.
- On `ml:model:updated` pub/sub notification from Pod 7, ModelServer hot-reloads the updated model.

**Score normalisation:**
- XGBoost/LightGBM output [0, 1] probability
- Mapped to [-1, +1]: `score = raw * 2 - 1`
- Negative = sell signal, Positive = buy signal, ~0 = hold

**Failure handling:**
- Model not in Redis → logged, inference disabled for that model
- Deserialise fails → logged, model not loaded
- Inference fails → logged, model skipped (other models still contribute)

### 10.4 SignalScorer

**Purpose:** Ensemble multiple model scores into a single (SignalType, confidence).

**Algorithm:**

```
avg_score = mean(model_scores.values())

if avg_score > +0.3:
    signal = BUY
    confidence = (avg_score - 0.3) / (1.0 - 0.3)  # normalise to [0,1]
elif avg_score < -0.3:
    signal = SELL
    confidence = (-0.3 - avg_score) / (1.0 + (-0.3))
else:
    signal = HOLD

if confidence < confidence_threshold (0.6):
    signal = HOLD  # not confident enough
```

**Configurable thresholds:**
- `buy_threshold`: +0.3 (score above which = BUY)
- `sell_threshold`: -0.3 (score below which = SELL)
- `confidence_threshold`: 0.6 (minimum confidence to act)

### 10.5 Model Lifecycle Management

**Version Control Schema (aligned with `ml:model:` key prefix):**
```
ml:model:{type}:champion → serialised bytes of active production model
ml:model:{type}:challenger → A/B test candidate version
ml:model:{type}:shadow → shadow model for comparison logging
ml:model:{model_id}:meta → JSON RegisteredModel metadata
```

**A/B Testing Framework:**
- Route configurable % of traffic to candidate model (default 10%)
- Compare performance metrics (accuracy, P&L attribution, false positive rate)
- Statistical significance testing using t-test on daily returns
- Automatic promotion on >95% confidence level improvement
- Rollback capability within 5 minutes via Redis key swap

**Gradual Rollout Strategy:**
- Phase 1: 1% traffic (1 hour monitoring)
- Phase 2: 5% traffic (4 hours monitoring)
- Phase 3: 25% traffic (1 day monitoring)
- Phase 4: 100% traffic (continuous monitoring)
- Automatic rollback on >2σ performance degradation in any phase

**Model Health Monitoring:**
```python
@dataclass
class ModelHealthMetrics:
    predictions_per_second: float
    average_inference_latency: float
    error_rate: float
    feature_drift_score: float
    performance_vs_baseline: float
    last_updated: int
```

**Model Retirement:**
- Models unused for >30 days marked as stale
- Automatic cleanup after 90 days
- Performance regression alerts for active models
- Version compatibility matrix maintained

---

## 11. Communication Layer (LLD)

### 11.1 GrpcTickConsumer

**File:** `communication/grpc_tick_consumer.py`

**Purpose:** Connect to Feed Processor (Pod 4), consume `StreamTicks` server-streaming RPC.

**Architecture:**

```
GrpcTickConsumer
  │
  ├─ start(tick_queue)
  │     └─ create background task: _consume_loop()
  │
  ├─ _consume_loop()
  │     ├─ create grpc.aio.insecure_channel(address, keepalive)
  │     ├─ import generated stubs (tick_service_pb2_grpc)
  │     ├─ stub.StreamTicks(request) → async generator
  │     ├─ for each tick_proto:
  │     │     ├─ convert to NormalizedTick
  │     │     └─ tick_queue.put_nowait() (drop on QueueFull)
  │     └─ on error: log, backoff (1s → 2s → 4s → ... → 60s max)
  │
  └─ stop()
        ├─ shutdown event
        ├─ cancel task
        └─ close channel
```

**gRPC channel options:**
```python
("grpc.keepalive_time_ms", 10_000)     # ping every 10s
("grpc.keepalive_timeout_ms", 5_000)   # timeout after 5s
```

**Backpressure:** When `tick_queue` is full (10,000 items), ticks are dropped and the `engine_ticks_dropped_total` counter is incremented. This ensures the strategy engine never blocks on a slow consumer while maintaining visibility into data loss.

**Reconnection:** Exponential backoff from 1s to 60s max. Backoff resets to 1s on successful tick receipt.

### 11.2 OrderPublisher

**File:** `communication/order_publisher.py`

**Purpose:** Bidirectional Redis pub/sub for orders (publish) and fills (subscribe).

**Channels:**

| Channel | Direction | Payload |
|---------|-----------|---------|
| `orders:new` | Engine → OMS | `OrderRequest` as JSON (orjson) |
| `orders:ack` | OMS → Engine | `OrderAck` as JSON (orjson) |
| `orders:fill` | OMS → Engine | `OrderFill` as JSON (orjson) |

**Order payload schema:**
```json
{
    "strategy_id": "ema_1",
    "symbol": "NSE:RELIANCE-EQ",
    "side": "buy",
    "quantity": 50,
    "price": 2456.75,
    "order_type": "MARKET",
    "stop_loss": 2430.0,
    "target": 2500.0,
    "broker_id": "fyers",
    "idempotency_key": "ema_1-RELIANCE-buy-1707556200000",
    "tag": "ema_cross_bullish"
}
```

**Order ack payload schema:**
```json
{
    "order_id": "ORD-12345",
    "strategy_id": "ema_1",
    "symbol": "NSE:RELIANCE-EQ",
    "idempotency_key": "ema_1-RELIANCE-buy-1707556200000",
    "status": "accepted",
    "reason": null,
    "timestamp": 1707556200050
}
```

**Ack processing:** The Engine tracks pending orders in an in-memory dict keyed by `idempotency_key`. On ack:
- `accepted` → order tracked as pending, awaiting fill
- `rejected` → order removed from pending, `engine_orders_rejected_total` incremented, logged
- `cancelled` → order removed from pending, strategy notified via `strategy.on_order_cancelled()`
- `partial_fill` → tracked for position reconciliation

**Fill payload schema:**
```json
{
    "order_id": "ORD-12345",
    "strategy_id": "ema_1",
    "symbol": "NSE:RELIANCE-EQ",
    "side": "buy",
    "quantity": 50,
    "fill_price": 2456.80,
    "timestamp": 1707556200000,
    "fees": 12.50
}
```

**Fill listener:** Background asyncio task subscribing to `orders:fill`. Fills are parsed and pushed to `fill_queue` (maxsize 1,000). Queue full -> fill dropped with warning log.

### 11.3 PositionReporter

**File:** `communication/position_reporter.py`

**Purpose:** Periodic position snapshots to Redis for Backend API consumption.

**Mechanism:**
- Every 5 seconds (configurable), compute `PortfolioState.snapshot()`
- Serialise to JSON with orjson
- `Redis.SET("engine:positions:snapshot", payload, ex=30)` (30s TTL)

**Backend API (Pod 5)** reads `engine:positions:snapshot` to serve position data to the frontend without direct Pod 6 communication.

**Payload schema:**
```json
{
    "total_exposure": 1500000.0,
    "total_pnl": 12500.0,
    "drawdown": 500.0,
    "strategies": [
        {
            "strategy_id": "ema_1",
            "positions": 3,
            "exposure": 750000.0,
            "pnl": 8500.0
        }
    ]
}
```

### 11.4 KafkaEventProducer

**File:** `communication/kafka_producer.py`

**Purpose:** Publish strategy signals and risk events to Kafka for audit trail and downstream consumption (aligned with `SYSTEM_ARCHITECTURE.md` Pod 3 topic definitions).

**Topics:**

| Topic | Trigger | Payload |
|-------|---------|---------|
| `strategy.signals` | Every signal generated (before risk check) | `Signal` JSON + strategy_id, timestamp |
| `risk.events` | Risk rejection, kill switch activation, circuit breaker state change | Event type, strategy_id, details, timestamp |

**Configuration:**
```python
ENGINE_KAFKA_BOOTSTRAP_SERVERS: str = "kafka:9092"
ENGINE_KAFKA_COMPRESSION: str = "lz4"
ENGINE_KAFKA_LINGER_MS: int = 5           # batch for 5ms
ENGINE_KAFKA_BATCH_SIZE: int = 16384      # 16KB batches
ENGINE_KAFKA_ENABLED: bool = True         # disable for local dev
```

**Failure handling:**
- Kafka unavailable → events buffered in memory (max 10,000), retried with backoff
- Buffer full → oldest events dropped with `engine_kafka_events_dropped_total` counter
- Kafka failures do NOT block the critical tick-to-order path (fire-and-forget with callbacks)

### 11.5 DatabaseReader

**File:** `communication/db_reader.py`

**Purpose:** Read-only asyncpg connection to TimescaleDB (Pod 1) for position recovery and strategy configuration reads (aligned with `SYSTEM_ARCHITECTURE.md` Pod 1 connections).

**Use cases:**

| Operation | Trigger | Query |
|-----------|---------|-------|
| Position recovery | Engine startup | `SELECT * FROM positions WHERE strategy_id IN (...)` |
| Strategy config load | Engine startup / deploy | `SELECT * FROM strategy_configs WHERE enabled = true` |
| Historical candles (warm-up) | Strategy deployment | `SELECT * FROM ohlcv_1m WHERE symbol = $1 ORDER BY ts DESC LIMIT 300` |
| Corporate actions | Daily schedule (09:00 IST) | `SELECT * FROM corporate_actions WHERE ex_date = $1` |

**Configuration:**
```python
ENGINE_DATABASE_URL: str = "postgresql://user:pass@timescaledb:5432/trading_db"
ENGINE_DB_POOL_MIN: int = 2
ENGINE_DB_POOL_MAX: int = 5
ENGINE_DB_READ_ONLY: bool = True  # enforced at connection level
```

**Design notes:**
- Connection pool is read-only (no writes from Pod 6)
- Used only at startup, deployment, and scheduled intervals -- NOT on the tick path
- If DB is unavailable at startup, engine starts with empty config and waits for Orchestrator commands

### 11.6 Control Plane gRPC Server

**File:** `communication/control_plane.py`

**Purpose:** gRPC service enabling the Strategy Orchestrator (Pod 5) to deploy, undeploy, pause, and resume strategies on the Engine (Pod 6). This closes the critical communication gap between the Orchestrator and the Engine identified during cross-document alignment.

**Proto definition** (`proto/engine/v1/engine_control.proto`):

```protobuf
syntax = "proto3";
package engine.v1;

service EngineControl {
  // Strategy lifecycle management (called by Pod 5 Orchestrator)
  rpc DeployStrategy(DeployStrategyRequest) returns (DeployStrategyResponse);
  rpc UndeployStrategy(UndeployStrategyRequest) returns (StatusResponse);
  rpc PauseStrategy(PauseStrategyRequest) returns (StatusResponse);
  rpc ResumeStrategy(ResumeStrategyRequest) returns (StatusResponse);

  // Engine status (called by Pod 5 for health aggregation)
  rpc GetStatus(Empty) returns (EngineStatusResponse);

  // Dynamic configuration update (hot-reload)
  rpc UpdateConfig(ConfigUpdateRequest) returns (StatusResponse);
}

message DeployStrategyRequest {
  string strategy_id = 1;
  string strategy_type = 2;              // registry key: "ema_crossover", "custom"
  repeated string symbols = 3;
  map<string, string> params = 4;        // strategy-specific parameters
  string broker_id = 5;                  // broker routing hint from Orchestrator
  double risk_budget = 6;
  int32 max_position_size = 7;
}

message DeployStrategyResponse {
  bool success = 1;
  string error_message = 2;
  string strategy_state = 3;             // "active", "error"
}

message UndeployStrategyRequest {
  string strategy_id = 1;
  bool graceful = 2;                     // true = wait for quiescence
  int32 timeout_seconds = 3;             // max wait for graceful shutdown
}

message PauseStrategyRequest {
  string strategy_id = 1;
}

message ResumeStrategyRequest {
  string strategy_id = 1;
}

message StatusResponse {
  bool success = 1;
  string error_message = 2;
}

message ConfigUpdateRequest {
  map<string, string> config_values = 1; // key=ENGINE_* env name, value=new value
}

message EngineStatusResponse {
  bool engine_halted = 1;
  int32 active_strategies = 2;
  repeated StrategyStatusEntry strategies = 3;
  double total_exposure = 4;
  double total_pnl = 5;
  double drawdown = 6;
  double seconds_since_heartbeat = 7;
}

message StrategyStatusEntry {
  string strategy_id = 1;
  string state = 2;                      // "active", "paused", "error", "stopped"
  double pnl = 3;
  double exposure = 4;
  int32 open_positions = 5;
  string circuit_breaker_state = 6;      // "closed", "half_open", "open"
}

message Empty {}
```

**gRPC server port:** `:50061` (configurable via `ENGINE_CONTROL_GRPC_PORT`)

**Security:** Pod-internal only. Not exposed outside the Kubernetes cluster. Authentication via mTLS between Pod 5 and Pod 6 (configured in K8s service mesh).

**Implementation notes:**
- The Control Plane gRPC server runs in a separate thread (like the health server), not on the main asyncio event loop
- `DeployStrategy` calls `engine.deploy_strategy()` internally
- `UndeployStrategy` calls `engine.undeploy_strategy()` with graceful/forced mode
- `GetStatus` returns the same data as `/status` HTTP endpoint
- All operations are serialised via the engine's internal `_lock` to prevent race conditions

**Startup sequence:**
1. Engine starts health server on `:8002`
2. Engine starts Control Plane gRPC server on `:50061`
3. Engine loads strategy configs from TimescaleDB (if available)
4. Engine auto-deploys enabled strategies
5. Orchestrator (Pod 5) can now send deploy/undeploy/pause/resume commands

---

## 12. Engine Orchestrator (LLD)

### 12.1 StrategyExecutionEngine

**File:** `engine.py`

**Purpose:** Top-level orchestrator that wires all components and runs the main tick loop.

**Class: `StrategyExecutionEngine`**

```python
class StrategyExecutionEngine:
    # ── State ──────────────────────────────────────
    _config: EngineConfig
    _strategies: dict[str, BaseStrategy]           # sid → strategy instance
    _strategy_configs: dict[str, StrategyConfig]   # sid → config
    _strategy_states: dict[str, StrategyState]     # sid → state

    # ── Position Management ────────────────────────
    _position_managers: dict[str, PositionManager]  # one per strategy
    _trailing_stops: dict[str, TrailingStopManager] # one per strategy
    _portfolio: PortfolioState                      # aggregated view

    # ── Risk ───────────────────────────────────────
    _kill_switch: KillSwitch
    _pre_trade: PreTradeValidator
    _realtime_monitor: RealTimeMonitor

    # ── ML ─────────────────────────────────────────
    _model_server: ModelServer

    # ── Communication ──────────────────────────────
    _tick_queue: asyncio.Queue[NormalizedTick]      # 10K bounded
    _grpc_consumer: GrpcTickConsumer
    _order_publisher: OrderPublisher
    _position_reporter: PositionReporter

    # ── Control ────────────────────────────────────
    _shutdown_event: asyncio.Event
    _fill_task: asyncio.Task
```

### 12.2 Lifecycle Flow

```
main() → EngineConfig()
  │
  ├─ _setup_logging()
  │
  ├─ StrategyExecutionEngine(config)
  │     ├─ create KillSwitch(heartbeat_timeout=120s)
  │     ├─ create PreTradeValidator(limits from config)
  │     ├─ create RealTimeMonitor(kill_switch, portfolio, limits)
  │     ├─ create ModelServer(redis_url/4)
  │     ├─ create KafkaEventProducer(bootstrap_servers)
  │     ├─ create DatabaseReader(database_url)           # read-only asyncpg pool
  │     └─ create tick_queue(maxsize=10_000)
  │
  ├─ health_thread (daemon): uvicorn(health_app, :8002)
  ├─ control_plane_thread (daemon): gRPC server(:50061)  # Pod 5 Orchestrator commands
  │
  ├─ engine.start()
  │     ├─ ENGINE_INFO.info(version="3.0.0", pod="6")
  │     ├─ db_reader.connect() → asyncpg pool (Pod 1)
  │     ├─ model_server.load_models() (from Redis DB 4)
  │     ├─ order_publisher.connect() → Redis
  │     ├─ start fill_task → _process_fills()
  │     ├─ start ack_task → _process_acks()              # order lifecycle tracking
  │     ├─ position_reporter.start()
  │     ├─ kafka_producer.connect() → Kafka (Pod 3)
  │     └─ _recover_positions() → load from Redis/DB     # position persistence
  │
  ├─ engine.load_and_deploy_strategies()                  # config source: DB + Orchestrator
  │     ├─ configs = db_reader.load_enabled_strategies()
  │     └─ for config in configs: deploy_strategy(config)
  │
  ├─ engine.deploy_strategy(config)
  │     ├─ STRATEGY_REGISTRY[type] → cls
  │     ├─ cls() → strategy
  │     ├─ strategy.on_start(config)
  │     ├─ PositionManager(strategy_id, ...)
  │     ├─ TrailingStopManager(StopConfig())
  │     ├─ _warm_up_indicators(symbols)                   # load 300 candles from DB
  │     ├─ portfolio.register(sid, pm)
  │     └─ ACTIVE_STRATEGIES.inc()
  │
  ├─ engine.start_tick_consumer(symbols)
  │     └─ GrpcTickConsumer(address, symbols).start(tick_queue)
  │
  ├─ engine.run()  ← BLOCKS until shutdown
  │     └─ while not shutdown:
  │           tick = await tick_queue.get(timeout=1s)
  │           kill_switch.heartbeat()
  │           eod_manager.check_time(tick.timestamp)      # EOD square-off checks
  │           realtime_monitor.check_portfolio()
  │           _evaluate_tick(tick)  ← see Section 4.2
  │
  └─ engine.shutdown()
        ├─ shutdown_event.set()
        ├─ grpc_consumer.stop()
        ├─ fill_task.cancel()
        ├─ ack_task.cancel()
        ├─ _persist_positions() → save to Redis           # survive restarts
        ├─ undeploy all strategies (calls on_stop())
        ├─ kafka_producer.flush_and_close()
        ├─ position_reporter.stop()
        ├─ order_publisher.close()
        ├─ db_reader.close()
        └─ model_server.close()
```

### 12.3 Strategy Deployment Detail

```python
async def deploy_strategy(config: StrategyConfig):
    # 1. Look up strategy class
    cls = STRATEGY_REGISTRY[config.strategy_type]

    # 2. Special handling for ML strategy (needs model_server injection)
    if strategy_type == "ml_signal":
        strategy = MLSignalStrategy(self._model_server)
    else:
        strategy = cls()

    # 3. Initialize strategy
    strategy.on_start(config)

    # 4. Create per-strategy components
    pm = PositionManager(strategy_id, max_position_size, risk_budget)
    tsm = TrailingStopManager(StopConfig())

    # 5. Register in engine
    self._strategies[sid] = strategy
    self._strategy_states[sid] = StrategyState.ACTIVE
    self._position_managers[sid] = pm
    self._trailing_stops[sid] = tsm
    self._portfolio.register(sid, pm)

    # 6. Warm up indicators from historical data
    await self._warm_up_indicators(config.symbols)

    # 7. Metrics
    ACTIVE_STRATEGIES.inc()
    STRATEGY_STATE.labels(strategy_id=sid).set(1)
```

### 12.4 Indicator Warm-Up Procedure

**Purpose:** Load historical 1-minute candles from TimescaleDB to prime indicator state before allowing signal generation. Without warm-up, indicators like SMA(50) or RSI(14) produce unreliable values for the first 50+ minutes of trading.

**Warm-up flow:**

```
deploy_strategy(config)
  │
  └─ _warm_up_indicators(symbols)
        │
        ├─ for each symbol in symbols:
        │     ├─ candles = db_reader.query(
        │     │     "SELECT ts, o, h, l, c, v FROM ohlcv_1m "
        │     │     "WHERE symbol = $1 ORDER BY ts DESC LIMIT 300",
        │     │     symbol
        │     │   )
        │     │
        │     ├─ if len(candles) < 20:
        │     │     └─ log.warning("Insufficient history for warm-up")
        │     │        strategy._warm_up_complete[symbol] = False
        │     │
        │     └─ for candle in reversed(candles):
        │           indicator_engine.feed_candle(symbol, candle)
        │           # Populates: EMA, SMA, RSI, MACD, BB, ATR, Volume
        │
        ├─ strategy._warm_up_complete = {s: True for s in symbols if len >= 20}
        │
        └─ log.info(f"Warmed up {len(symbols)} symbols with {len(candles)} candles")
```

**Warm-up gating:**
- Strategies MUST NOT generate signals for a symbol until `_warm_up_complete[symbol] == True`
- If historical data is unavailable (first deployment, DB down), warm-up completes naturally as candles accumulate from live ticks -- signals are suppressed until `IndicatorEngine` has >= `MIN_CANDLES_FOR_SIGNAL` (default: 20) candles

**Configuration:**
```python
ENGINE_WARMUP_CANDLES: int = 300         # candles to load (5 hours of 1-min data)
ENGINE_MIN_CANDLES_FOR_SIGNAL: int = 20  # minimum candles before signal generation
ENGINE_WARMUP_ENABLED: bool = True       # disable for testing
```

### 12.5 End-of-Day (EOD) Manager

**File:** `eod_manager.py`

**Purpose:** Manage market-close procedures including position square-off, P&L finalization, and daily reset. Addresses the NSE/BSE market hours constraint (09:15-15:30 IST).

**EOD Timeline:**

```
09:15 IST ──────────── Market Open ──────────────────────────────────
  │         Normal trading. All strategies active.
  │
15:20 IST ──────────── T-10: EOD Warning ───────────────────────────
  │         • strategy.on_eod_warning() called for all active strategies
  │         • Strategies can choose to stop generating new entry signals
  │         • Log "EOD warning: 10 minutes to market close"
  │
15:25 IST ──────────── T-5: Exit Signal Phase ──────────────────────
  │         • Generate exit signals for ALL open positions
  │         • Publish SELL orders for long positions, BUY for short positions
  │         • Set engine to "exit-only" mode (no new entry orders accepted)
  │         • engine_eod_exit_signals_total counter incremented
  │
15:28 IST ──────────── T-2: Force Square-Off ──────────────────────
  │         • Any remaining open positions → MARKET orders to close
  │         • Log "Force square-off: {n} positions remaining"
  │
15:30 IST ──────────── Market Close ────────────────────────────────
  │         • Stop all tick processing
  │         • Stop all strategies (on_stop())
  │
15:31 IST ──────────── Post-Close: Finalize ────────────────────────
  │         • Compute final daily P&L per strategy
  │         • Persist position state to Redis
  │         • Reset daily risk counters (PositionManager.reset_daily())
  │         • Reset kill switch state (clearing strategy-level halts)
  │         • Publish end-of-day report to Kafka (strategy.events)
  │         • Log daily P&L summary
  │
09:10 IST (next day) ─ Pre-Market Warmup ──────────────────────────
          • Reload strategy configs (may have changed overnight)
          • Warm up indicators from historical data
          • Verify broker connections
          • Resume tick processing at 09:15
```

**Configuration:**
```python
ENGINE_EOD_WARNING_MINUTES: int = 10      # minutes before close to warn
ENGINE_EOD_EXIT_MINUTES: int = 5          # minutes before close to generate exits
ENGINE_EOD_SQUAREOFF_MINUTES: int = 2     # minutes before close to force square-off
ENGINE_MARKET_OPEN_TIME: str = "09:15"    # IST
ENGINE_MARKET_CLOSE_TIME: str = "15:30"   # IST
ENGINE_EOD_ENABLED: bool = True           # disable for testing
```

**Prometheus metrics:**
```
engine_eod_exit_signals_total{strategy_id}
engine_eod_squareoff_total{strategy_id}
engine_eod_residual_positions{strategy_id}  # positions still open after force square-off
engine_daily_final_pnl{strategy_id}
```

---

## 13. Built-in Strategies

### 13.1 EMACrossoverStrategy

| Attribute | Value |
|-----------|-------|
| **Type** | `ema_crossover` |
| **Class** | Trend-following |
| **Signal** | Fast EMA crosses above/below slow EMA |
| **Version** | 1.0.0 |

**Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `fast_period` | 9 | Fast EMA period |
| `slow_period` | 21 | Slow EMA period |
| `min_signal_interval_ms` | 300,000 (5 min) | Minimum time between signals |

**Logic:**
```
if ema_9 crosses above ema_21 → BUY (confidence=0.7)
if ema_9 crosses below ema_21 → SELL (confidence=0.7)
Minimum 5-minute gap between signals per symbol.
```

### 13.2 MomentumIntradayStrategy

| Attribute | Value |
|-----------|-------|
| **Type** | `momentum_intraday` |
| **Class** | Momentum / Opening Range Breakout |
| **Signal** | Price breaks above/below opening range with volume confirmation |
| **Version** | 1.0.0 |

**Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `opening_range_minutes` | 15 | Minutes to define opening range |
| `volume_multiplier` | 1.5 | Volume must be Nx average |
| `momentum_threshold_pct` | 1.5 | Min price move % to trigger |

**Logic:**
```
Phase 1 (first 15 min × 10 ticks): Accumulate opening range (high, low)
Phase 2: Lock range, wait for breakout
  if price > range_high by momentum_threshold_pct AND volume_ratio >= 1.5:
    → BUY (confidence = breakout_pct / 3.0, capped at 1.0)
  if price < range_low by momentum_threshold_pct AND volume_ratio >= 1.5:
    → SELL
One entry per symbol per day.
```

### 13.3 ChartInk920Strategy

| Attribute | Value |
|-----------|-------|
| **Type** | `chartink_920` |
| **Class** | Scanner-based momentum |
| **Signal** | Pre-screened stocks with RSI + volume confirmation |
| **Version** | 1.0.0 |

**Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `max_stocks` | 5 | Max positions per day |
| `capital_per_trade` | 50,000 | Capital per trade (₹) |
| `scanner_symbols` | [] | Pre-configured scanner results |

**Logic:**
```
if symbol in scanner_results
   AND entries_today < max_stocks
   AND volume_ratio >= 1.5
   AND RSI(14) >= 55:
  → BUY (confidence = RSI/100, capped at 1.0)
Scanner results injected via set_scan_results() method.
```

### 13.4 MeanReversionStrategy

| Attribute | Value |
|-----------|-------|
| **Type** | `mean_reversion` |
| **Class** | Mean reversion with Bollinger Bands + RSI |
| **Signal** | Price at BB extremes with RSI confirmation |
| **Version** | 1.0.0 |

**Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `rsi_oversold` | 30 | RSI oversold threshold |
| `rsi_overbought` | 70 | RSI overbought threshold |

**Logic:**
```
if price <= BB_lower AND RSI < 30 → BUY (confidence = (30-RSI)/30)
if price >= BB_upper AND RSI > 70 → SELL (confidence = (RSI-70)/30)
```

### 13.5 MLSignalStrategy

| Attribute | Value |
|-----------|-------|
| **Type** | `ml_signal` |
| **Class** | Pure ML-based |
| **Signal** | ML model score exceeds confidence threshold |
| **Version** | 1.0.0 |

**Parameters:**

| Param | Default | Description |
|-------|---------|-------------|
| `confidence_threshold` | 0.6 | Minimum ML confidence to act |

**Logic:**
```
1. IndicatorEngine.on_tick(tick) → indicators
2. FeatureComputer.compute(indicators, price) → 11-feature vector
3. ModelServer.predict(features) → {model: score}
4. SignalScorer.score(model_scores) → (signal_type, confidence)
5. if signal_type != HOLD → Signal
```

**Special:** Requires `ModelServer` injection in constructor (handled by engine during deployment).

---

## 14. Health & Observability

### 14.1 Health Server

**File:** `health.py`

FastAPI application running on `:8002` (configurable via `ENGINE_METRICS_PORT`).

| Endpoint | Method | Purpose | Kubernetes Probe |
|----------|--------|---------|------------------|
| `/health` | GET | Liveness check | `livenessProbe` |
| `/ready` | GET | Readiness check (returns 503 if no active strategies) | `readinessProbe` |
| `/metrics` | GET | Prometheus scrape endpoint | Prometheus target |
| `/status` | GET | Detailed JSON status | Debugging |

**`/status` response:**
```json
{
    "status": "running",
    "active_strategies": 3,
    "kill_switch": {
        "engine_halted": false,
        "halted_strategies": [],
        "dead_man_triggered": false,
        "seconds_since_heartbeat": 0.5
    },
    "portfolio": {
        "total_exposure": 1500000.0,
        "total_pnl": 12500.0,
        "drawdown": 500.0
    }
}
```

### 14.2 Structured Logging

```
FORMAT: %(asctime)s.%(msecs)03d %(levelname)-8s [%(name)s] %(message)s
EXAMPLE: 2026-02-10 09:15:00.123 INFO     [src.engine] Deployed strategy: ema_1 (ema_crossover)
```

**Log levels:**
- `grpc` → WARNING (suppress noisy gRPC logs)
- `uvicorn.access` → WARNING (suppress health check logs)
- Application → INFO

---

## 15. Configuration Reference

### 15.1 EngineConfig (Pydantic Settings)

All env vars prefixed with `ENGINE_`.

| Env Variable | Type | Default | Description |
|-------------|------|---------|-------------|
| `ENGINE_FEED_GRPC_HOST` | str | `feed-processor` | Pod 4 gRPC hostname |
| `ENGINE_FEED_GRPC_PORT` | int | `50051` | Pod 4 gRPC port |
| `ENGINE_REDIS_URL` | str | `redis://redis:6379` | Redis connection URL |
| `ENGINE_REDIS_TICK_DB` | int | `1` | Redis DB for tick data |
| `ENGINE_REDIS_SESSION_DB` | int | `2` | Redis DB for session data |
| `ENGINE_REDIS_ML_DB` | int | `4` | Redis DB for ML models |
| `ENGINE_REDIS_OMS_DB` | int | `5` | Redis DB for OMS order channels and book state |
| `ENGINE_ORDER_CHANNEL` | str | `orders:new` | Redis pub/sub order channel (on OMS DB 5) |
| `ENGINE_FILL_CHANNEL` | str | `orders:fill` | Redis pub/sub fill channel (on OMS DB 5) |
| `ENGINE_MAX_POSITION_SIZE` | int | `1000` | Max qty per symbol |
| `ENGINE_MAX_ORDER_VALUE` | float | `500000.0` | Max order value (₹) |
| `ENGINE_MAX_PRICE_DEVIATION_PCT` | float | `5.0` | Max price deviation % |
| `ENGINE_DAILY_LOSS_LIMIT` | float | `25000.0` | Daily loss halt limit (₹) -- conservative default from `risk_policies` |
| `ENGINE_MAX_DRAWDOWN_PCT` | float | `5.0` | Max drawdown % -- conservative default from `risk_policies` |
| `ENGINE_MAX_EXPOSURE` | float | `2000000.0` | Max total exposure (₹) |
| `ENGINE_KILL_SWITCH_HEARTBEAT_TIMEOUT_SEC` | int | `120` | Dead man switch timeout |
| `ENGINE_ML_INFERENCE_ENABLED` | bool | `true` | Enable ML inference |
| `ENGINE_ML_CONFIDENCE_THRESHOLD` | float | `0.6` | ML minimum confidence |
| `ENGINE_ONNX_INFERENCE_ENABLED` | bool | `false` | Enable ONNX Runtime for LSTM/Transformer |
| `ENGINE_PATTERN_FEATURES_ENABLED` | bool | `false` | Enable candlestick pattern features |
| `ENGINE_ORDERFLOW_FEATURES_ENABLED` | bool | `false` | Enable order flow features |
| `ENGINE_METRICS_PORT` | int | `8002` | Health/metrics server port |
| `ENGINE_CONTROL_GRPC_PORT` | int | `50061` | Control Plane gRPC port (Pod 5 → Pod 6) |
| `ENGINE_DATABASE_URL` | str | `postgresql://...` | TimescaleDB read-only connection |
| `ENGINE_KAFKA_BOOTSTRAP_SERVERS` | str | `kafka:9092` | Kafka broker address |
| `ENGINE_KAFKA_ENABLED` | bool | `true` | Enable Kafka event publishing |
| `ENGINE_MAX_ORDERS_PER_SEC` | int | `10` | Order rate limit per strategy (per sec, from `risk_policies`) |
| `ENGINE_WARMUP_CANDLES` | int | `300` | Historical candles for indicator warm-up |
| `ENGINE_MIN_CANDLES_FOR_SIGNAL` | int | `20` | Min candles before signal generation |
| `ENGINE_WARMUP_ENABLED` | bool | `true` | Enable indicator warm-up from DB |
| `ENGINE_EOD_ENABLED` | bool | `true` | Enable End-of-Day square-off |
| `ENGINE_EOD_WARNING_MINUTES` | int | `10` | Minutes before close for EOD warning |
| `ENGINE_EOD_EXIT_MINUTES` | int | `5` | Minutes before close for exit signals |
| `ENGINE_EOD_SQUAREOFF_MINUTES` | int | `2` | Minutes before close for force square-off |
| `ENGINE_MARKET_OPEN_TIME` | str | `09:15` | Market open time (IST) |
| `ENGINE_MARKET_CLOSE_TIME` | str | `15:30` | Market close time (IST) |

### 15.2 Docker Compose Environment

```yaml
strategy-engine:
  image: chetak/strategy-engine:dev
  environment:
    ENGINE_FEED_GRPC_HOST: feed-processor
    ENGINE_FEED_GRPC_PORT: 50051
    ENGINE_REDIS_URL: redis://redis:6379
    ENGINE_MAX_POSITION_SIZE: 1000
    ENGINE_DAILY_LOSS_LIMIT: 25000
    ENGINE_ML_INFERENCE_ENABLED: "true"
  depends_on:
    feed-processor:
      condition: service_healthy
    redis:
      condition: service_healthy
  ports:
    - "8002:8002"
```

### 15.3 Dynamic Configuration Management

**Configuration Sources (Priority Order):**
1. **Redis Dynamic Config:** `config:strategy-engine:active` (hot-reload capable)
2. **Environment Variables:** `ENGINE_*` prefixed (deployment-time)
3. **Default Values:** Built-in fallbacks (code-defined)

**Hot-Reload Mechanism:**
- Configuration changes published via Redis channel `config:updates`
- Pydantic validation before application
- Graceful transition: old config for existing positions, new config for new positions
- Rollback capability within 30 seconds via `config:rollback` command

**Supported Dynamic Parameters:**
- Risk limits: `daily_loss_limit`, `max_exposure`, `max_position_size`
- ML settings: `ml_confidence_threshold`, `model_traffic_split`
- Performance tuning: `tick_queue_size`, `strategy_memory_limit_mb`
- Monitoring: `metrics_export_interval`, `health_check_timeout`

**Configuration Update Flow:**
```python
# 1. Receive config update via Redis pub/sub
# 2. Validate new configuration with Pydantic
# 3. Create new EngineConfig instance
# 4. Atomic swap: old_config → new_config
# 5. Update running components (risk manager, ML server, etc.)
# 6. Log configuration change with audit trail
# 7. Send confirmation via Redis channel
```

**Configuration Persistence:**
- All changes logged to audit trail
- Configuration snapshots stored every 5 minutes
- Last known good configuration maintained for rollback
- Configuration drift detection against deployment manifests

---

## 16. Prometheus Metrics Reference

### 16.1 Complete Metrics Catalog

| Metric | Type | Labels | Description |
|--------|------|--------|-------------|
| `strategy_engine` | Info | `version`, `pod`, `environment` | Build information |
| `engine_ticks_received_total` | Counter | -- | Total ticks consumed from gRPC |
| `engine_ticks_dropped_total` | Counter | -- | Ticks dropped due to full input queue |
| `engine_tick_eval_seconds` | Histogram | -- | Time to evaluate all strategies for one tick |
| `engine_active_strategies` | Gauge | -- | Currently active strategy instances |
| `engine_strategy_state` | Gauge | `strategy_id` | 0=stopped, 1=active, 2=paused, 3=error |
| `engine_signals_generated_total` | Counter | `strategy_id`, `signal_type` | Signals produced by strategies |
| `engine_signals_rejected_total` | Counter | `strategy_id`, `reason` | Signals rejected by risk manager |
| `engine_orders_published_total` | Counter | `strategy_id`, `side` | Orders sent to OMS |
| `engine_fills_received_total` | Counter | `strategy_id` | Fills received from OMS |
| `engine_risk_checks_total` | Counter | `check_name`, `result` | Pre-trade risk checks (pass/fail) |
| `engine_risk_rejections_total` | Counter | `strategy_id`, `reason` | Orders rejected by pre-trade risk |
| `engine_daily_pnl` | Gauge | `strategy_id` | Realised + unrealised P&L for today |
| `engine_drawdown_current` | Gauge | `strategy_id` | Current drawdown from peak |
| `engine_exposure_total` | Gauge | `strategy_id` | Total market exposure |
| `engine_kill_switch_activations_total` | Counter | `level` | Kill switch triggered (strategy/engine/system) |
| `engine_circuit_breaker_state` | Gauge | `strategy_id` | 0=ok, 1=warning, 2=halted |
| `engine_ml_inferences_total` | Counter | -- | ML model predictions made |
| `engine_ml_inference_seconds` | Histogram | -- | ML model inference latency |
| `engine_ml_model_loaded` | Gauge | `model_name` | 1 if model loaded, 0 otherwise |
| `engine_open_positions` | Gauge | `strategy_id` | Number of open positions |
| `engine_var_1day` | Gauge | `strategy_id`, `confidence_level` | Value at Risk (1-day, 95%/99% confidence) |
| `engine_portfolio_correlation` | Gauge | `strategy_pair` | Inter-strategy correlation matrix |
| `engine_stress_test_pnl` | Gauge | `scenario`, `strategy_id` | Stress test P&L impact (market crash, volatility spike) |
| `engine_max_drawdown_simulated` | Gauge | `strategy_id` | Simulated max drawdown from backtests |
| `engine_risk_adjusted_return` | Gauge | `strategy_id`, `metric` | Sharpe ratio, Sortino ratio, Calmar ratio |
| `engine_position_concentration` | Gauge | `strategy_id`, `symbol` | Position size as % of strategy capital |
| `engine_sector_exposure` | Gauge | `strategy_id`, `sector` | Sector allocation exposure |

### 16.2 Histogram Buckets

| Metric | Buckets (seconds) | Purpose |
|--------|-------------------|---------|
| `engine_tick_eval_seconds` | 0.05ms, 0.1ms, 0.2ms, 0.5ms, 1ms, 5ms, 10ms | Track tick evaluation latency |
| `engine_ml_inference_seconds` | 0.05ms, 0.1ms, 0.5ms, 1ms, 5ms | Track ML inference latency |

### 16.3 Key Grafana Dashboard Panels

| Panel | Query | Alert |
|-------|-------|-------|
| Tick Rate | `rate(engine_ticks_received_total[1m])` | <100/min during market hours |
| Signal Rate | `rate(engine_signals_generated_total[5m])` | -- |
| Rejection Rate | `rate(engine_risk_rejections_total[5m]) / rate(engine_signals_generated_total[5m])` | >50% rejection rate |
| Tick Eval Latency p99 | `histogram_quantile(0.99, sum by (le) (rate(engine_tick_eval_seconds_bucket[5m])))` | >2ms |
| ML Inference p99 | `histogram_quantile(0.99, sum by (le) (rate(engine_ml_inference_seconds_bucket[5m])))` | >1ms |
| Daily P&L | `engine_daily_pnl` | < -daily_loss_limit |
| Kill Switch Status | `engine_kill_switch_activations_total` | Any increase |
| Active Strategies | `engine_active_strategies` | 0 during market hours |

---

## 17. Error Handling & Recovery

### 17.1 Failure Modes

| Failure | Detection | Impact | Recovery |
|---------|-----------|--------|----------|
| gRPC stream disconnect | `AioRpcError` | No new ticks | Auto-reconnect with exponential backoff (1-60s) |
| gRPC stubs not generated | `ImportError` | Cannot consume ticks | Log error, retry every 30s |
| Redis connection lost | `ConnectionError` | Cannot publish orders or receive fills | `publish_order()` exception bubbles to main loop; process logs fatal and exits (restart by supervisor) |
| ML model not in Redis | `None` from `redis.get()` | ML inference disabled | Rule-based signals only |
| ML model deserialise fail | Exception in `_deserialize()` | Model not loaded | Other models still work, logged |
| ML inference exception | Exception in `_run_inference()` | Model skipped | Other models still contribute |
| Strategy `on_tick` exception | `except Exception` | Signal lost for this tick | Logged, other strategies continue |
| tick_queue full | `QueueFull` | Tick dropped | Backpressure -- engine must catch up |
| fill_queue full | `QueueFull` | Fill dropped | Warning log, position may be stale |
| Daily loss limit | `RealTimeMonitor` | Strategy halted | Manual `resume_strategy()` |
| Dead man switch | No heartbeat for 120s | Engine halted | Manual `resume_engine()` |

### 17.2 Error Propagation Rules

1. **Strategy errors are isolated** -- `try/except Exception` in `_evaluate_tick`. One strategy crash doesn't affect others.
2. **Risk errors are fail-closed** -- If risk check throws exception, order is rejected.
3. **Communication errors have mixed behaviour** -- gRPC disconnect triggers reconnect loop; Redis publish failures can be fatal to the current process; queue overflows are lossy.
4. **Configuration errors are fatal** -- Invalid `EngineConfig` crashes at startup (Pydantic validation).

### 17.3 Reliability Hardening Roadmap (Deferred)

Current implementation is low-latency-first and intentionally simple:

- Orders are published via Redis pub/sub without persistence/replay.
- Tick queue overflow drops ticks with metric increment (non-blocking).
- Fill queue overflow drops fills with warning logs.
- Basic in-memory idempotency cache for fills (LRU).

Planned hardening (target state) for deterministic recovery:

1. Add order idempotency key in `OrderRequest` payload (and OMS dedupe on key).
2. Move fill deduplication to durable store (Redis) for restart survival.
3. Emit dedicated metrics for publish failures and duplicate fills.
4. Move order transport to Redis Streams (already listed in future enhancements) for durable delivery and replay.

---

## 18. Performance Characteristics

### 18.1 Memory Budget

| Component | Memory | Notes |
|-----------|--------|-------|
| Per-symbol indicator state | ~50 KB | 300 candles × ~160 bytes each |
| Per-strategy instance | ~1 KB | Strategy object + state |
| Position per symbol | ~200 bytes | Position dataclass |
| tick_queue (10K items) | ~1 MB | 10,000 × ~100 bytes |
| ML model (XGBoost) | ~5 MB | Typical serialised model |
| ML model (LightGBM) | ~3 MB | Typical serialised model |
| **Total for 20 strategies × 100 symbols** | ~120 MB | Well within 2 GB budget |

### 18.2 CPU Budget

| Task | CPU Usage | Frequency |
|------|-----------|-----------|
| Tick evaluation (all strategies) | 0.5-2ms | Per tick (~1000/sec) |
| Indicator computation | 0.1-0.3ms | Per candle close (1/min/symbol) |
| ML inference | 0.05-0.1ms | Per signal (0.1-1/min/symbol) |
| Position reporter | ~0.5ms | Every 5s |
| Health server | Negligible | On request only |

### 18.3 Scalability Limits

| Resource | Limit | Bottleneck |
|----------|-------|------------|
| Strategies | ~20 | Tick eval loop becomes >2ms p99 |
| Symbols | ~5,000 | Memory for indicator state (~250 MB) |
| Tick rate | ~10,000/sec | Queue processing + eval |
| Positions | ~2,000 | Mark-to-market on each tick |

### 18.4 Comprehensive Performance Optimization Roadmap

The optimization strategy follows a **library-first, measure-before-optimize** approach, maintaining the existing Python + asyncio architecture while systematically eliminating bottlenecks.

#### **Phase 1: Foundation Optimizations (Immediate Impact)**

| Priority | Area | Implementation | Expected Benefit | Effort |
|----------|------|----------------|-----------------|--------|
| **P0** | Async Runtime | Enable `uvloop` event loop policy | 15-25% reduction in event loop overhead | Low |
| **P0** | Redis Protocol | Integrate `hiredis` parser | 20-30% faster Redis operations | Low |
| **P0** | JSON Serialization | `orjson` for all payloads | 2-3x faster than standard `json` | Already Done |
| **P0** | Memory Pool | Configure `pymalloc` arena management | 10-15% reduction in allocation overhead | Low |
| **P0** | Latency Histograms | Add stage-level metrics (ingest/eval/risk/publish) | Precise bottleneck identification | Medium |

#### **Phase 2: Core Component Acceleration**

| Priority | Area | Implementation | Expected Benefit | Effort |
|----------|------|----------------|-----------------|--------|
| **P1** | Message Decoding | Replace dict parsing with `msgspec` structs | 3-5x faster payload processing | Medium |
| **P1** | Indicator Math | JIT-compile EMA/RSI kernels with `numba` | 5-10x faster technical calculations | Medium |
| **P1** | Risk Calculations | Vectorize position size checks | 50% reduction in risk validation time | Medium |
| **P1** | Feature Engineering | Optimize 11-feature vector computation | 30% faster ML preprocessing | Low |

#### **Phase 3: Advanced Optimizations (High Effort)**

| Priority | Area | Implementation | Expected Benefit | Effort |
|----------|------|----------------|-----------------|--------|
| **P2** | Memory Layout | Custom dataclasses with `__slots__` and memory pooling | 20-30% memory reduction | High |
| **P2** | Garbage Collection | Tune GC thresholds for high-frequency operation | Eliminate GC pauses during trading hours | Medium |
| **P2** | Native Extensions | Rust modules for critical math (via `maturin`) | 10-20x faster for numeric kernels | High |
| **P2** | SIMD Operations | Vectorized operations for batch indicator calculations | 5-15x faster for multi-symbol processing | High |

#### **Benchmarking Methodology**

**Latency Targets by Component:**
```python
# Target p99 latencies (microseconds)
LATENCY_TARGETS = {
    "tick_ingestion": 50,      # gRPC decode + queue put
    "symbol_filter": 5,        # Hashmap lookup
    "mark_to_market": 20,      # Position P&L calculation
    "risk_check": 50,          # Pre-trade validation
    "strategy_eval": 2000,     # Total strategy.on_tick() + signal pipeline
    "ml_inference": 100,       # Model prediction (when enabled)
    "order_publish": 300,      # orjson + Redis publish
    "total_tick_to_order": 2000 # End-to-end target
}
```

**Performance Regression Testing:**
- Automated benchmarks run on every deployment
- Historical performance tracking with statistical significance testing
- Performance budgets enforced in CI/CD pipeline
- Alerting on >5% degradation in any component

#### **Optimization Validation Strategy**

1. **Baseline Measurement:** Establish current performance with comprehensive metrics
2. **Incremental Optimization:** Apply one optimization at a time with before/after measurement
3. **Production Validation:** 24-hour soak testing in staging environment
4. **Gradual Rollout:** Feature flags for performance optimizations
5. **Monitoring:** Continuous performance tracking post-deployment

**Critical Constraints:**
- Strategy contract remains unchanged (no breaking changes to `BaseStrategy` interface)
- Zero network hops added to tick-to-order path
- Fail-safe risk semantics preserved
- Deterministic order handling maintained
- Backward compatibility with existing strategies

---

## 19. Testing Strategy

### 19.1 Unit Tests

| File | Tests | Coverage |
|------|-------|----------|
| `test_strategies.py` | EMA crossover signal generation, momentum breakout, mean reversion BB extremes, ML signal flow | Strategy logic correctness |
| `test_risk.py` | PreTradeValidator (5 checks: pass/fail), RealTimeMonitor daily loss trigger, KillSwitch levels | Risk management correctness |
| `test_positions.py` | Position fill handling (add, reduce, close, flip), mark-to-market P&L, position sizing, daily reset | Position tracking accuracy |
| `test_signal_pipeline.py` | IndicatorEngine candle building, EMA/RSI/MACD/ATR computation, ConditionEvaluator weighting | Indicator correctness |
| `test_ml_parity.py` | Compare `FeatureComputer` output against Pod 7 offline logic on reference data | Strict feature parity |

### 19.2 Integration Tests

| File | Test | Components |
|------|------|------------|
| `test_integration.py` | Full tick → signal → risk check → order publish flow | Engine + Strategy + Risk + Publisher (mocked Redis) |

### 19.3 Test Fixtures

```python
# conftest.py

@pytest.fixture
def engine_config() -> EngineConfig  # pre-configured test config
@pytest.fixture
def sample_tick() -> NormalizedTick  # RELIANCE @ 2456.75
@pytest.fixture
def sample_fill() -> OrderFill      # matching fill
```

---

## 20. Backtesting Integration

### 20.1 Walk-Forward Optimization

**Rolling Validation Framework:**
```python
@dataclass
class WalkForwardConfig:
    training_window_days: int = 180  # 6 months training
    testing_window_days: int = 30    # 1 month testing
    step_days: int = 7               # weekly advancement
    min_trades: int = 50             # minimum trades per window
    confidence_level: float = 0.95   # statistical significance threshold
```

**Out-of-Sample Performance Tracking:**
- Sharpe ratio stability across time windows
- Maximum drawdown consistency
- Win rate preservation
- Profit factor maintenance

**Overfitting Detection:**
- Complexity penalty: Penalize strategies with too many parameters
- Walk-forward Sharpe ratio vs. in-sample Sharpe ratio
- Parameter sensitivity analysis
- Monte Carlo robustness testing

### 20.2 Paper Trading Integration (Pod 8 Only)

> **Note:** Per Design Principle P5, paper trading runs exclusively in **Pod 8 (Simulation & Analysis)**, NOT in Pod 6. The Strategy Engine never operates in paper mode. Pod 6 is live-only.

**Strategy Reuse:** Pod 8 imports the same `BaseStrategy` subclasses and `IndicatorEngine` from a shared library, ensuring identical signal logic. The differences are:

| Aspect | Pod 6 (Live) | Pod 8 (Paper Trading) |
|--------|-------------|----------------------|
| Order routing | Redis pub/sub → Pod 5 OMS → Broker API | SimulatedOMS (in-process) |
| Fill source | Broker fills via `orders:fill` | Simulated fills with slippage model |
| Position state | In-memory + Redis persistence | VirtualPortfolio (isolated) |
| Tick source | gRPC from Pod 4 | Redis tick streams from Pod 2 |
| Risk checks | Full pre-trade + realtime | Same checks, but losses are virtual |

**Slippage & Commission Modeling (Pod 8):**
```python
@dataclass
class MarketImpactModel:
    base_spread_pct: float = 0.05    # 0.05% base spread
    volume_impact_pct: float = 0.02  # 0.02% per 1% of daily volume
    momentum_adjustment: float = 0.01 # adjustment for trending markets

    def calculate_execution_price(self, side: OrderSide, quantity: int,
                                daily_volume: int, current_trend: float) -> float:
        # Realistic price impact calculation (implemented in Pod 8)
        pass
```

See `SYSTEM_ARCHITECTURE.md` Section Pod 8 for full Paper Trading Engine specification.

### 20.3 Strategy Validation Pipeline

**Pre-Deployment Validation:**
1. **Statistical Tests:** Normality, stationarity, autocorrelation
2. **Risk Metrics:** Value-at-Risk, Expected Shortfall, Maximum Drawdown
3. **Robustness Tests:** Parameter sensitivity, market regime analysis
4. **Walk-Forward Analysis:** Out-of-sample performance validation

**Continuous Validation:**
- Daily performance monitoring against backtest expectations
- Statistical process control for key metrics
- Early warning alerts for performance degradation
- Automatic strategy deactivation on threshold breaches

**Performance Attribution:**
```python
@dataclass
class StrategyAttribution:
    total_return: float
    market_contribution: float
    sector_contribution: float
    security_selection: float
    timing_contribution: float
    residual: float
```

---

## 21. Strategy Marketplace Integration

### 21.1 Marketplace Architecture

**Deployment Templates:**
```yaml
strategy:
  name: "Advanced ML Momentum"
  version: "2.1.0"
  author: "QuantResearch Team"
  author_id: "team_quant_001"
  risk_profile: "medium"
  expected_return: "15-25% annual"
  sharpe_ratio_target: 1.8
  max_drawdown_limit: 12.0

  deployment_requirements:
    symbols: ["NIFTY", "BANKNIFTY"]
    capital_minimum: 100000
    ml_models_required: ["momentum_v2", "volatility_filter"]
    data_requirements: ["tick_data", "order_book"]

  performance_metrics:
    backtest_period: "3_years"
    total_trades: 1250
    win_rate: 0.62
    profit_factor: 1.85
    max_drawdown: 8.5
    sharpe_ratio: 2.1

  risk_parameters:
    max_position_size_pct: 5.0
    daily_loss_limit_pct: 2.0
    exposure_limit_pct: 25.0
```

### 21.2 Marketplace API Integration

**Strategy Discovery:**
```python
marketplace = StrategyMarketplace(api_key=config.marketplace_key)

# Search strategies by criteria
strategies = marketplace.search(
    risk_profile="medium",
    min_sharpe_ratio=1.5,
    max_drawdown=15.0,
    tags=["momentum", "ml"]
)

# Get detailed strategy information
strategy_details = marketplace.get_strategy("advanced_ml_momentum_v2")
```

**One-Click Deployment:**
```python
# Deploy from marketplace
deployment_result = engine.deploy_from_marketplace(
    strategy_id="advanced_ml_momentum_v2",
    capital_allocation=250000,
    parameter_overrides={
        "max_position_size_pct": 3.0,  # Customize for risk tolerance
        "symbols": ["NIFTY", "BANKNIFTY", "FINNIFTY"]  # Add more symbols
    }
)
```

**Compatibility Checking:**
- Automatic verification of data requirements
- Capital allocation validation
- ML model availability confirmation
- Broker connectivity verification
- Parameter range validation

### 21.3 Performance Tracking & Updates

**Strategy Performance Dashboard:**
```python
# Get marketplace performance updates
performance_update = marketplace.get_performance_update("strategy_id")

# Compare live performance vs. marketplace benchmarks
comparison = marketplace.compare_performance(
    strategy_id="strategy_id",
    live_metrics=engine.get_strategy_metrics("strategy_id")
)
```

**Automatic Updates:**
- New strategy versions with improved performance
- Bug fixes and security patches
- Performance-based update recommendations
- Gradual rollout of strategy improvements

### 21.4 Marketplace Metrics

```
marketplace_strategies_deployed_total{source}
marketplace_strategy_performance{strategy_id, metric}
marketplace_compatibility_checks_total{outcome}
marketplace_deployment_success_rate
```

---

## 22. Deployment & Build

### 22.1 Docker

**Dockerfile (production):**
```dockerfile
FROM python:3.12-slim as builder
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim
WORKDIR /app
COPY --from=builder /usr/local/lib/python3.12 /usr/local/lib/python3.12
COPY --from=builder /usr/local/bin /usr/local/bin
COPY src/ ./src/
EXPOSE 8002
CMD ["python", "-m", "src.main"]
```

**Dockerfile.dev (hot-reload):**
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt watchfiles
COPY . .
EXPOSE 8002
CMD ["watchfiles", "--filter", "python", "python -m src.main"]
```

### 22.2 Dependencies

**requirements.txt:**
```
grpcio>=1.60
grpcio-tools>=1.60
protobuf>=4.25
fastapi>=0.109
uvicorn>=0.27
pydantic-settings>=2.1
redis>=5.0
orjson>=3.9
numpy>=1.26
prometheus-client>=0.19
xgboost>=2.0
lightgbm>=4.2
asyncpg>=0.29              # read-only TimescaleDB connection (position recovery, config, warm-up)
confluent-kafka>=2.3       # Kafka producer for strategy.signals, risk.events
onnxruntime>=1.17          # optional: LSTM/Transformer inference
```

**Optional performance dependencies (same stack, phased):**
```
uvloop>=0.19           # faster asyncio event loop (Linux)
hiredis>=3.0           # faster Redis protocol parser for redis-py
msgspec>=0.18          # high-performance typed JSON decoding/encoding
numba>=0.59            # JIT acceleration for indicator math kernels
py-spy>=0.3            # low-overhead production-safe profiler
scalene>=1.5           # CPU/memory profiling for optimisation cycles
```

### 22.3 Resource Requirements

| Resource | Request | Limit |
|----------|---------|-------|
| CPU | 1.5 cores | 2.0 cores |
| Memory | 1.5 GB | 2.0 GB |
| Disk | None (state in Redis/DB) | -- |

---

## 23. Module Layout

```
services/strategy-engine/
├── Dockerfile                      # Multi-stage production build
├── Dockerfile.dev                  # Dev with hot-reload (watchfiles)
├── pyproject.toml                  # ruff, mypy config
├── requirements.txt                # Python dependencies
│
├── src/
│   ├── __init__.py
│   ├── main.py                     # Entry point: start engine + health server
│   ├── config.py                   # EngineConfig (Pydantic Settings, ENV prefix ENGINE_)
│   ├── models.py                   # NormalizedTick, Signal, OrderRequest, OrderAck, OrderFill, Position
│   ├── metrics.py                  # All 30+ Prometheus metric definitions
│   ├── engine.py                   # StrategyExecutionEngine (tick loop, deploy, shutdown)
│   ├── eod_manager.py              # End-of-Day procedures (square-off, P&L, reset)
│   ├── health.py                   # FastAPI: /health, /ready, /metrics, /status
│   │
│   ├── strategies/                 # Strategy framework + built-in implementations
│   │   ├── __init__.py             # STRATEGY_REGISTRY dict
│   │   ├── base.py                 # BaseStrategy ABC (on_start, on_tick, on_signal, on_fill, on_stop)
│   │   ├── ema_crossover.py        # EMA crossover (trend-following)
│   │   ├── momentum_intraday.py    # Opening range breakout (momentum)
│   │   ├── chartink_920.py         # ChartInk 9:20 AM scan (scanner-based)
│   │   ├── mean_reversion.py       # Bollinger Band + RSI (mean reversion)
│   │   ├── ml_signal.py            # Pure ML-based (uses ModelServer)
│   │   └── custom.py               # User-defined strategies (sandboxed, marketplace)
│   │
│   ├── signal_pipeline/            # Tick → indicators → conditions → aggregated signal
│   │   ├── __init__.py
│   │   ├── indicator_engine.py     # OHLCV candles, SMA, EMA, RSI, MACD, BB, ATR, Volume
│   │   ├── condition_evaluator.py  # Composable predicates with weighted confidence
│   │   └── signal_aggregator.py    # Rule + ML combination with disagreement penalty
│   │
│   ├── positions/                  # Per-strategy position tracking + portfolio view
│   │   ├── __init__.py
│   │   ├── position_manager.py     # Fill handling, mark-to-market, position sizing
│   │   ├── trailing_stop.py        # Percentage/ATR-based trailing stop (never moves backward)
│   │   └── portfolio_state.py      # Aggregated snapshot, drawdown tracking
│   │
│   ├── risk/                       # 3-layer risk management
│   │   ├── __init__.py
│   │   ├── pre_trade_validator.py  # 6 inline checks: pos_size, value, deviation, exposure, duplicate, rate_limit
│   │   ├── realtime_monitor.py     # Daily P&L, drawdown, exposure monitoring (triggers kill switch)
│   │   └── kill_switch.py          # 3-level halt: strategy, engine, system + dead man switch
│   │
│   ├── ml/                         # Co-located ML inference (<1ms)
│   │   ├── __init__.py
│   │   ├── feature_computer.py     # 11-18 feature vector from indicators (tech + pattern + orderflow)
│   │   ├── model_server.py         # Load XGBoost/LightGBM/ONNX from Redis DB 4, predict
│   │   └── signal_scorer.py        # Ensemble scores → SignalType + confidence
│   │
│   ├── communication/              # Inter-pod communication adapters
│   │   ├── __init__.py
│   │   ├── grpc_tick_consumer.py   # gRPC client to Pod 4 (auto-reconnect, backoff)
│   │   ├── order_publisher.py      # Redis pub/sub: publish orders, subscribe fills + acks
│   │   ├── position_reporter.py    # Periodic Redis SET of portfolio snapshot (5s interval)
│   │   ├── kafka_producer.py       # Kafka producer for strategy.signals, risk.events
│   │   ├── db_reader.py            # Read-only asyncpg to TimescaleDB (recovery, config, warm-up)
│   │   └── control_plane.py        # gRPC server (:50061) for Orchestrator commands
│   │
│   └── generated/                  # Auto-generated gRPC stubs (from proto/)
│       ├── __init__.py
│       ├── marketdata/v1/
│       │   ├── __init__.py
│       │   ├── tick_service_pb2.py
│       │   └── tick_service_pb2_grpc.py
│       └── engine/v1/
│           ├── __init__.py
│           ├── engine_control_pb2.py
│           └── engine_control_pb2_grpc.py
│
└── tests/
    ├── __init__.py
    ├── conftest.py                 # Fixtures: EngineConfig, sample ticks/fills
    ├── test_strategies.py          # Strategy signal generation tests
    ├── test_risk.py                # Risk check pass/fail tests
    ├── test_positions.py           # Fill handling, P&L, sizing tests
    ├── test_signal_pipeline.py     # Indicator computation tests
    └── test_integration.py         # Full tick → signal → risk → order flow
```

---

## 24. Sequence Diagrams

### 24.1 Normal Tick Evaluation (Happy Path)

```
Pod 4           GrpcTickConsumer    tick_queue    Engine           Strategy     Risk         Publisher
(gRPC)          (background task)   (asyncio.Q)  (tick loop)      (on_tick)    (PreTrade)   (Redis)
  │                   │                │             │               │            │            │
  │──StreamTicks───>  │                │             │               │            │            │
  │  tick_proto       │                │             │               │            │            │
  │                   │─put_nowait()─> │             │               │            │            │
  │                   │                │             │               │            │            │
  │                   │                │ ─get()────> │               │            │            │
  │                   │                │             │               │            │            │
  │                   │                │             │──heartbeat()  │            │            │
  │                   │                │             │               │            │            │
  │                   │                │             │──check_port() │            │            │
  │                   │                │             │               │            │            │
  │                   │                │             │──mark_to_mkt  │            │            │
  │                   │                │             │               │            │            │
  │                   │                │             │──check_strat  │            │            │
  │                   │                │             │               │            │            │
  │                   │                │             │──on_tick()──> │            │            │
  │                   │                │             │               │            │            │
  │                   │                │             │ <──Signal──── │            │            │
  │                   │                │             │               │            │            │
  │                   │                │             │──on_signal()─>│            │            │
  │                   │                │             │ <──Order───── │            │            │
  │                   │                │             │               │            │            │
  │                   │                │             │──calc_qty()   │            │            │
  │                   │                │             │               │            │            │
  │                   │                │             │──validate()──────────────> │            │
  │                   │                │             │ <──approved── ─ ─ ─ ─ ─ ─ │            │
  │                   │                │             │               │            │            │
  │                   │                │             │──publish_order()─────────────────────> │
  │                   │                │             │               │            │   Redis    │
  │                   │                │             │               │            │  pub/sub   │
```

### 24.2 Kill Switch Activation

```
RealTimeMonitor     KillSwitch       Engine          Strategy
     │                  │              │                │
     │──check_strat()   │              │                │
     │  total_pnl <     │              │                │
     │  -daily_limit    │              │                │
     │                  │              │                │
     │──halt_strategy() │              │                │
     │────────────────> │              │                │
     │                  │──set halted  │                │
     │                  │              │                │
     │  return false    │              │                │
     │<─────────────────│              │                │
     │                  │              │                │
     │                  │              │──is_halted()?  │
     │                  │              │────────────────>│
     │                  │              │  true           │
     │                  │              │<────────────────│
     │                  │              │                │
     │                  │              │  SKIP strategy │
     │                  │              │  (no on_tick)  │
     │                  │              │                │
     │  Prometheus:     │              │                │
     │  circuit_breaker=2              │                │
     │  kill_switch++   │              │                │
```

### 24.3 Fill Processing

```
Pod 5 (OMS)     Redis        OrderPublisher     fill_queue    Engine._process_fills    PositionMgr    Strategy
     │            │               │                 │                │                      │           │
     │──publish   │               │                 │                │                      │           │
     │  fill JSON │               │                 │                │                      │           │
     │──────────> │               │                 │                │                      │           │
     │            │──message──>   │                 │                │                      │           │
     │            │               │──parse fill──>  │                │                      │           │
     │            │               │  put_nowait()   │                │                      │           │
     │            │               │────────────────>│                │                      │           │
     │            │               │                 │                │                      │           │
     │            │               │                 │ ──get()──────> │                      │           │
     │            │               │                 │                │                      │           │
     │            │               │                 │                │──pm.on_fill(fill)──> │           │
     │            │               │                 │                │                      │           │
     │            │               │                 │                │  update position     │           │
     │            │               │                 │                │  compute realized    │           │
     │            │               │                 │                │  update metrics      │           │
     │            │               │                 │                │                      │           │
     │            │               │                 │                │──strategy.on_fill()───────────> │
     │            │               │                 │                │                      │           │
```

---

## 25. Implementation Checklist

### Phase 3 Completion Status (v2.0)

- [x] Strategy framework (`BaseStrategy` interface, lifecycle hooks)
- [x] Signal pipeline (`IndicatorEngine`, `ConditionEvaluator`, `SignalAggregator`)
- [x] Built-in strategies (EMA crossover, momentum, chartink, mean reversion, ML)
- [x] Position tracker (`PositionManager`, fills, mark-to-market, sizing)
- [x] Trailing stop manager (percentage + ATR modes)
- [x] Portfolio state (aggregated snapshot, drawdown tracking)
- [x] Risk manager Layer 1 (`PreTradeValidator`: 5 checks)
- [x] Risk manager Layer 2 (`RealTimeMonitor`: daily P&L, drawdown, exposure)
- [x] Kill switch (3 levels + dead man switch)
- [x] ML inference (`FeatureComputer`, `ModelServer`, `SignalScorer`)
- [x] gRPC tick consumer (Pod 4, auto-reconnect)
- [x] Order publisher (Redis pub/sub to Pod 5)
- [x] Fill listener (Redis sub from Pod 5)
- [x] Position reporter (Redis snapshot every 5s)
- [x] Health server (`/health`, `/ready`, `/metrics`, `/status`)
- [x] 19 Prometheus metrics
- [x] `EngineConfig` with `ENGINE_` env prefix
- [x] Comprehensive unit tests
- [x] Integration test (tick → signal → risk → order)
- [x] Dockerfile + Dockerfile.dev
- [x] `requirements.txt`, `pyproject.toml`

### Phase 4 Enhancements (v2.1 - Completed)

- [x] **Resource Isolation:** Strategy memory/CPU limits, exception containment, circuit breakers
- [x] **ML Lifecycle Management:** A/B testing, gradual rollout, model versioning, health monitoring
- [x] **Advanced Risk Metrics:** VaR, stress testing, correlation analysis, position concentration
- [x] **Dynamic Configuration:** Hot-reload, rollback, audit trail, validation
- [x] **Corporate Actions:** Stock splits, dividends, mergers, position reconciliation
- [x] **Performance Optimization Roadmap:** Comprehensive benchmarking, library acceleration, validation strategy
- [x] **Backtesting Integration:** Walk-forward optimization, validation pipeline
- [x] **Strategy Marketplace:** Deployment templates, compatibility checking, performance tracking
- [x] **Advanced Circuit Breakers:** Adaptive thresholds, market-aware sensitivity, multi-level recovery

### Phase 5 Cross-Document Alignment (v3.0 - Completed)

- [x] **Control Plane gRPC API:** `EngineControl` service (Pod 5 → Pod 6 deploy/undeploy/pause/resume/status)
- [x] **Order Lifecycle Tracking:** `OrderAck` dataclass, `orders:ack` channel, pending order tracking
- [x] **Broker Routing:** `broker_id` field in `OrderRequest` + `idempotency_key` for OMS dedup
- [x] **Position Persistence:** Redis-backed position state, fill dedup in Redis, DB fallback
- [x] **Indicator Warm-Up:** Load 300 historical candles from TimescaleDB before signal generation
- [x] **End-of-Day Manager:** EOD warning, exit signals, force square-off, daily P&L finalization
- [x] **Order Rate Limiting:** 6th pre-trade check (sliding window, `ENGINE_MAX_ORDERS_PER_SEC`)
- [x] **Kafka Event Producer:** Publish to `strategy.signals`, `risk.events` for audit trail
- [x] **Database Reader:** Read-only asyncpg to TimescaleDB for recovery, config, warm-up, corporate actions
- [x] **ONNX Runtime:** LSTM/Transformer model support via ONNX (optional, `ENGINE_ONNX_INFERENCE_ENABLED`)
- [x] **Extended Features:** PatternFeatures (candlestick, support/resistance), OrderFlowFeatures (bid-ask imbalance)
- [x] **CustomStrategy Sandboxing:** User-defined strategies with import whitelist, CPU/memory limits
- [x] **Corporate Actions Data Source:** Broker API → Pod 7 → TimescaleDB → Pod 6 pipeline
- [x] **Paper Trading Isolation:** Removed from Pod 6 design, references Pod 8 only (P5 compliance)
- [x] **Section Numbering Fix:** Corrected sections 22-26, removed duplicate 10.4 and 10.6

### Future Enhancements (Deferred - Post v3.0)

- [ ] Enable `uvloop` and `hiredis` optimizations (Phase 1 from performance roadmap)
- [ ] `msgspec` for message decoding and `numba` for indicators (Phase 2)
- [ ] Memory pooling and SIMD operations (Phase 3)
- [ ] Dynamic strategy hot-reload (without engine restart)
- [ ] Strategy parameter optimisation (genetic algorithm)
- [ ] Per-symbol risk limits (beyond per-strategy)
- [ ] Multi-timeframe indicators (1m + 5m + 15m)
- [ ] Custom indicator plugin support
- [ ] Strategy performance attribution reporting
- [ ] Redis Streams instead of pub/sub for order durability
- [ ] OpenTelemetry distributed tracing (tick → Pod 4 → Pod 6 → Pod 5 → Broker)
- [ ] Strategy-to-strategy shared state for correlated strategies (pairs trading)

---

## 26. Appendix: Decision Log

| # | Decision | Alternatives | Rationale |
|---|----------|-------------|-----------|
| 1 | Co-locate risk with execution | Risk in Pod 5 (OMS) | Pre-trade checks must be <0.1ms. Network hop to Pod 5 adds 1ms minimum. |
| 2 | Co-locate ML with execution | Separate ML pod | XGBoost/LightGBM inference is <0.1ms. Separate pod adds network latency and complexity. |
| 3 | Redis pub/sub for orders | gRPC bidirectional | <1ms latency, simpler than bidirectional gRPC, Redis already present for other uses. |
| 4 | 1-minute candles for indicators | Tick-by-tick indicators | Noise reduction, consistent with standard technical analysis. Indicators update on candle close. |
| 5 | numpy-only indicators | TA-Lib | No C dependency, easier Docker builds, sufficient for 7 indicators at 300-candle window. |
| 6 | Frozen dataclasses for messages | Dict, Pydantic | Zero serialisation overhead, slots=True for memory, frozen=True for safety. |
| 7 | asyncio Queue for tick buffer | Redis Stream | In-process queue is <0.01ms. Redis Stream adds 0.3ms per tick. Buffer is transient. |
| 8 | Plugin registry dict | Auto-discovery, decorators | Explicit is better than implicit. Registry dict is easy to read, test, and extend. |
| 9 | Percentage trailing stop default | ATR-only | Simpler to configure for new users. ATR available as opt-in via `atr_multiplier > 0`. |
| 10 | 5-second position reporting | Real-time streaming | Position snapshot is non-critical. 5s delay acceptable for frontend display. Reduces Redis writes. |
| 11 | Separate PositionManager per strategy | Global position manager | Strategy isolation. One strategy's fill bug doesn't corrupt another's state. |
| 12 | Confidence weighting for signals | Binary buy/sell | Allows combining rule-based and ML signals with appropriate weighting. Enables filtering weak signals. |
| 13 | gRPC Control Plane (Pod 5 → Pod 6) | REST API, Redis commands | gRPC provides typed contracts, streaming capability, and mTLS security. Proto file serves as API contract between pods. |
| 14 | Kafka for audit events (not orders) | Kafka for order transport | Orders need <1ms latency (Redis pub/sub). Audit events tolerate 5-10ms (Kafka with LZ4). |
| 15 | asyncpg read-only for DB access | Full ORM (SQLAlchemy) | Strategy Engine only reads; no writes. asyncpg is 3x faster than ORM for simple queries. Read-only connection prevents accidental writes. |
| 16 | Redis position persistence (not DB) | TimescaleDB writes on every fill | Redis SET is <0.5ms. DB INSERT would add 2-5ms to the fill processing path. 24-hour TTL with DB fallback. |
| 17 | EOD forced square-off at T-2min | T-0 square-off | 2-minute buffer ensures orders have time to reach broker and fill before market close. |
| 18 | Order rate limit (10/min default) | No rate limit, rely on duplicate check only | Duplicate check has a 1s window but alternating BUY/SELL bypasses it. Rate limit prevents runaway strategies from flooding OMS. |

---

*End of Strategy Engine Architecture Document*

*Version 3.2 | Updated 2026-02-16 | Total: 29 sections, ~3,500 lines*

---

## 27. Concurrency & Threading Model

### 27.1 Process Architecture

```
Pod 6: Strategy Engine (single process, asyncio event loop via Python asyncio.run())

┌────────────────────────────────────────────────────────────────────────┐
│ Main Thread (asyncio event loop)                                       │
│                                                                        │
│  Concurrent coroutines:                                                │
│  ├── StrategyExecutionEngine.run()          # Main tick evaluation loop │
│  │   └── tick_queue.get() → _evaluate_tick() → _handle_signal()        │
│  ├── GrpcTickConsumer._consume_loop()       # gRPC stream → tick_queue │
│  │   └── auto-reconnect with exponential backoff (max 60s)             │
│  ├── OrderPublisher._fill_listener()        # Redis sub → fill_queue   │
│  │   └── pubsub.listen() on "orders:fill"                              │
│  ├── PositionReporter._report_loop()        # Portfolio → Redis (5s)   │
│  ├── KafkaEventProducer (aiokafka)          # Async signal/risk events │
│  ├── EODManager.check_eod()                 # EOD square-off (15:15)   │
│  └── gRPC Control Plane server (:50061)     # Deploy/undeploy RPCs     │
│                                                                        │
│  All I/O is async: aioredis, asyncpg (read-only), aiokafka, grpcio    │
│  Single-threaded: no locks needed for strategy state                   │
└────────────────────────────────────────────────────────────────────────┘
```

### 27.2 Tick Processing Concurrency

| Stage | Concurrency Model | Notes |
|-------|-------------------|-------|
| gRPC tick consumption | Async generator (`async for`) | Single stream from feed-processor:50051 |
| Tick queue | `asyncio.Queue[NormalizedTick]` | Bounded buffer between consumer and engine |
| Strategy evaluation | Sequential per tick | All strategies for a symbol evaluated in loop |
| Signal handling | Sequential per signal | Pre-trade check → order publish → Kafka audit |
| Fill processing | Async fill queue polling | `_process_fills()` between tick evaluations |
| Position reporting | Independent periodic task | Does not block tick processing |

### 27.3 Thread Safety

| Concern | Mitigation |
|---------|------------|
| `_strategies` dict mutation during iteration | Deploy/undeploy modify dict between await points; tick eval iterates copy via `_symbol_index` |
| PositionManager state during fill vs tick | Both run on same event loop; fills processed between ticks in `_process_fills()` |
| KillSwitch state access | Single-threaded; `halt_strategy()` and `is_strategy_halted()` are atomic reads/writes |
| gRPC tick backpressure | Queue full → tick dropped with warning log; prevents memory growth |
| Redis connection loss | `OrderPublisher.connect()` called at startup; reconnect is manual (restart pod) |

---

## 28. Security Considerations

### 28.1 Risk Analysis

| Asset | Threat | Control | Residual Risk |
|-------|--------|---------|---------------|
| Strategy parameters (algo logic) | Unauthorized modification | Loaded from TimescaleDB `strategies` table with `is_active` check; gRPC control plane for changes | Low -- DB access controlled |
| Order publishing channel | Order injection | Redis `orders:new` channel on `chetak-app` Docker network; no external access | Medium -- no Redis auth by default |
| ML model loading | Malicious model (pickle exploit) | Models loaded from trusted Redis DB 4 written by Pod 7 only | Low -- no external upload path |
| Position state in memory | State corruption | Single-threaded async; no concurrent mutation; PositionManager per strategy for isolation | Low |
| Risk policy overrides | Bypassing risk limits | `risk_policies` table loaded every 60s; hard-coded absolute ceiling (₹50L) in OMS Layer 3 | Low -- multi-layer defense |
| gRPC control plane (:50061) | Unauthorized deploy/undeploy | Port only exposed within Docker network; no auth in dev; mTLS required for production | High in production if not configured |
| Kafka events (signals, risk) | Event tampering | Kafka within Docker network; events are informational (not control) | Low |
| Custom strategy code (marketplace) | Malicious code execution | Sandbox: `RestrictedPython` compile, no I/O imports, timeout enforcement | Medium -- sandbox escapes possible |

### 28.2 Input Validation

| Input | Validation | Location |
|-------|------------|----------|
| `NormalizedTick` from gRPC | Frozen dataclass with type enforcement | `GrpcTickConsumer._consume_loop()` |
| `OrderFill` from Redis | JSON deserialized via `orjson`, typed fields | `OrderPublisher._fill_listener()` |
| `StrategyConfig` from DB | Pydantic model with field validation | `DatabaseReader.load_strategies()` |
| `OrderRequest` (outbound) | Pre-trade validation (5 checks), algo_id enforcement | `PreTradeValidator.validate()` |
| Strategy parameters JSON | `dict` from JSONB; individual strategies validate own params | `BaseStrategy.on_start()` |

### 28.3 Production Hardening Checklist

- [ ] Enable mTLS on gRPC control plane (:50061)
- [ ] Enable Redis `requirepass` for session DB (DB 2) and ML DB (DB 4)
- [ ] Add rate limiting on gRPC control plane RPCs
- [ ] Implement strategy code signing for marketplace strategies
- [ ] Add audit logging for deploy/undeploy operations
- [ ] Enable Kafka SASL/SSL for signal and risk event topics

---

## 29. Database Schema DDL

Pod 6 reads from the following tables (read-only via asyncpg).

### 29.1 strategies (Read by DatabaseReader)

```sql
-- Pod 6 loads active strategies at startup
-- Query: SELECT strategy_id, strategy_type, name, parameters, constraints
--        FROM strategies WHERE is_active = TRUE
CREATE TABLE IF NOT EXISTS strategies (
    id             SERIAL PRIMARY KEY,
    strategy_id    VARCHAR(100) UNIQUE NOT NULL,
    strategy_type  VARCHAR(50) NOT NULL,
    name           VARCHAR(255),
    description    TEXT,
    parameters     JSONB DEFAULT '{}',
    constraints    JSONB DEFAULT '{}',
    is_active      BOOLEAN DEFAULT FALSE,
    created_by     INTEGER REFERENCES users(id),
    created_at     TIMESTAMPTZ DEFAULT NOW(),
    updated_at     TIMESTAMPTZ DEFAULT NOW()
);
```

### 29.2 risk_policies (Read by DatabaseReader)

```sql
-- Pod 6 loads risk policies every 60s
-- Used by PreTradeValidator (Layer 1-2) and RealTimeMonitor
CREATE TABLE IF NOT EXISTS risk_policies (
    id                          SERIAL PRIMARY KEY,
    scope                       VARCHAR(20) NOT NULL DEFAULT 'global',
    scope_id                    VARCHAR(100),
    -- Layer 1-2 fields used by Pod 6:
    max_position_size           INTEGER DEFAULT 1000,
    max_drawdown_pct            DOUBLE PRECISION DEFAULT 5.0,
    max_loss_per_trade          DOUBLE PRECISION DEFAULT 5000,
    daily_loss_limit            DOUBLE PRECISION DEFAULT 25000,
    max_price_deviation_pct     DOUBLE PRECISION DEFAULT 5.0,
    max_exposure_inr            DOUBLE PRECISION DEFAULT 2000000,
    duplicate_order_window_ms   INTEGER DEFAULT 1000,
    kill_switch_enabled         BOOLEAN DEFAULT TRUE,
    is_active                   BOOLEAN DEFAULT TRUE,
    updated_at                  TIMESTAMPTZ DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_risk_policies_scope
    ON risk_policies (scope, scope_id) WHERE is_active = TRUE;
```

### 29.3 market_data.ohlcv_1m (Read for Indicator Warm-up)

```sql
-- Pod 6 reads historical candles at strategy deployment for indicator warm-up
-- Query: SELECT ts, symbol, o, h, l, c, v FROM market_data.ohlcv_1m
--        WHERE symbol = $1 AND ts >= NOW() - INTERVAL '7 days' ORDER BY ts
-- See Section 19.2 for full DDL
```

### 29.4 positions (Read/Write for Recovery)

```sql
-- Pod 6 reads positions on startup for recovery
-- Writes position snapshots periodically (via Redis, with DB fallback)
-- See OMS_ARCHITECTURE.md Section 23.3 for full DDL
```
