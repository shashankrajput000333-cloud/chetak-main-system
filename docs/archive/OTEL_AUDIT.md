# CHETAK PLATFORM - OTEL INSTRUMENTATION AUDIT SUMMARY

## EXECUTIVE SUMMARY

The codebase has **132 files** using standard Python logging with **ZERO structlog** usage.
Only **7 files** currently reference tracing (mostly definitions in 2 tracing modules).
Strategic opportunity for OTel Phase 4-6 implementation focusing on hot path files.

---

## 1. LOGGING IMPORT STATISTICS

### Total Files with Logging Imports: 132

**BREAKDOWN BY SERVICE/PACKAGE:**
- 46 files - services/backend
- 32 files - services/strategy-engine ⭐ **HOT PATH**
- 18 files - services/worker
- 13 files - services/feed-processor
- 12 files - services/simulation
- 5 files - packages/chetak-projections
- 3 files - packages/chetak-config-common
- 1 file - services/telegram-bot
- 1 file - packages/chetak-strategies
- 1 file - packages/chetak-events

**LOGGING PATTERN:** All use standard library `import logging`.
**NO structlog or alternative structured logging frameworks detected.**

---

## 2. EXISTING TRACING INFRASTRUCTURE

### Tracing Modules Found: 2
1. `packages/chetak-config-common/src/chetak_config_common/tracing.py`
2. `services/backend/src/core/tracing.py`

### Core API Exported:
- `configure_tracing(service_name, otlp_endpoint="http://tempo:4317", environment)`
- `trace_span(name: str, attributes: dict | None)` context manager
- `get_tracer()` returns tracer or None
- `get_meter()` returns meter or None (backend only)
- `instrument_fastapi(app)`
- `instrument_redis()`
- `trace_db_query(query_type, table="", operation="")` context manager
- `inject_trace_headers(headers)` dict with W3C traceparent

### Current trace_span Usage: 9 instances
- 6 instances: definition and examples in tracing.py modules
- 3 instances: exported/re-exported in __init__.py files
- **0 instances: active use in business logic**

**STATUS:** Infrastructure is ready but **UNUSED**. No business logic currently traces spans.

**LAZY IMPORT PATTERN:** Both modules use try/except ImportError to gracefully degrade if OpenTelemetry packages are not installed.

---

## 3. STRUCTURED LOGGING PATTERNS

### Current Pattern: 71 files use kwargs-based logging

**EXAMPLE FROM `services/backend/src/oms/order_router.py`:**
```python
logger.info(
    "Order routed: %s -> %s (broker_id=%s, %.0fms)",
    order.order_id, broker_name, broker_id, duration_ms
)
```

**PATTERN DETECTED:** Format string with positional args (not structured JSON)
- NO JSON logging backend configured
- NO structlog usage for key-value structured logs

**ANALYSIS:** While logger calls have multiple parameters, they use old-style format strings, not structured key=value pairs that structlog provides. This is inefficient for distributed tracing and log aggregation.

---

## 4. STRATEGY-ENGINE HOT PATH FILES

### PRIMARY HOT PATH (tick processing loop)
**`/services/strategy-engine/src/engine.py`**
- **Line 317-340:** `run()` - main tick loop (asyncio.Queue.get, timeout handling)
- **Line 342-405:** `_evaluate_tick(tick)` - per-strategy evaluation ⭐
- **Line 388-399:** `strategy.on_tick(tick)` - strategy signal generation
- **Line 428-486:** `_handle_signal()` - order generation pipeline ⭐
- **Line 517-565:** `_process_fills()` - fill processing loop

### SIGNAL PIPELINE (deterministic pure logic)
**`/services/strategy-engine/src/signal_pipeline/signal_aggregator.py`**
- **Line 51-103:** `combine()` - multi-source signal aggregation (rule-based + ML + weighting scheme) ⭐

**`/services/strategy-engine/src/signal_pipeline/condition_evaluator.py`**
- **Line 67-89:** `evaluate()` - indicator-based condition evaluation ⭐
- Called per tick per strategy, runs user-defined predicates

### COMMUNICATION LAYER (async I/O)
**`/services/strategy-engine/src/communication/grpc_tick_consumer.py`**
- gRPC subscription to Feed Processor (Pod 4)
- Pushes ticks into asyncio.Queue

**`/services/strategy-engine/src/communication/order_publisher.py`**
- **Line 80+:** `publish_order()` - send orders to OMS via Redis pub/sub
- **Line ~100+:** `_fill_listener()` - receive fills from OMS
- Uses orjson serialization

### RISK & POSITION MANAGEMENT (critical path)
**`/services/strategy-engine/src/risk/pre_trade_validator.py`**
- Validates orders before sending to OMS

**`/services/strategy-engine/src/positions/position_manager.py`**
- Manages open positions and sizing
- `on_fill()` processing

**`/services/strategy-engine/src/risk/realtime_monitor.py`**
- Portfolio-level and strategy-level risk checks
- Daily loss + drawdown monitoring

### INDICATOR ENGINE (shared computation)
**`/packages/chetak-strategies/src/chetak_strategies/indicator_engine.py`**
- Line 1-200: Multi-timeframe OHLCV buffer management
- Indicator computation: SMA, EMA, RSI, MACD, Bollinger, ATR, VWAP, ADX
- Uses numpy + optional numba JIT acceleration
- `on_tick()` called once per symbol per tick

---

## 5. OTel INSTRUMENTATION OPPORTUNITIES

### PRIORITY 1 (Sub-millisecond visibility, per-tick)
**A. `engine.py::_evaluate_tick()`**
- WHY: Called for every tick, loops over all strategies for that symbol
- SPAN: "engine.evaluate_tick" with attrs {symbol, num_strategies, duration_ms}

**B. `signal_pipeline/signal_aggregator.py::combine()`**
- WHY: Deterministic computation, clear boundary (rule + ML weighting)
- SPAN: "signal.aggregate" with attrs {strategy_id, symbol, confidence}

**C. `signal_pipeline/condition_evaluator.py::evaluate()`**
- WHY: User-defined predicate evaluation, variable cost per strategy
- SPAN: "condition.evaluate" with attrs {strategy_id, triggered_count}

### PRIORITY 2 (Trade flow, medium latency)
**D. `engine.py::_handle_signal()`**
- WHY: Order generation + risk validation pipeline
- SPAN: "signal.handle" with attrs {strategy_id, signal_type, qty, action}

**E. `communication/order_publisher.py::publish_order()`**
- WHY: Cross-pod communication to OMS (Pod 5)
- SPAN: "order.publish" with attrs {order_id, symbol, qty, channel}

### PRIORITY 3 (Async I/O, latency variance)
**F. `communication/grpc_tick_consumer.py` - tick subscription**
- WHY: Identify network latency + queue delays
- SPAN: "grpc.tick_received" with attrs {symbol, timestamp, delay_ms}

**G. `communication/order_publisher.py::_fill_listener()`**
- WHY: Track fill latency from OMS back to engine
- SPAN: "fill.received" with attrs {order_id, fill_qty, rtt_ms}

### PRIORITY 4 (Risk checks, gating)
**H. `risk/realtime_monitor.py` - portfolio + strategy checks**
- WHY: Conditional halting/throttling, good for alerting
- SPAN: "risk.check" with attrs {strategy_id, check_name, passed, reason}

### PRIORITY 5 (Position tracking)
**I. `positions/position_manager.py::on_fill()`**
- WHY: State mutation point, good for detecting issues
- SPAN: "position.fill" with attrs {strategy_id, symbol, qty_before, qty_after}

---

## 6. LOGGING VOLUME BY FILE

Logging imports exist in strategy-engine files:
- engine.py - 2 logging calls
- order_publisher.py - 3+ logging calls
- grpc_tick_consumer.py - 2+ logging calls
- signal_aggregator.py - 1 import (no active logging calls)
- condition_evaluator.py - 1 import (no active logging calls)
- position_manager.py - 2+ logging calls
- pre_trade_validator.py - 1+ logging call
- ... (32 files total, most with 1-3 logging calls each)

**OBSERVATION:** Very minimal logging in hot path. Good opportunity to add structured spans without replacing existing logs.

---

## 7. RECOMMENDATIONS FOR PHASE 4-6

### PHASE 4: Add structlog integration
- Install: pip install structlog
- Create structured context (strategy_id, symbol, order_id) to all business logic
- Update logger calls to use kwargs

### PHASE 5: Hot path OTel spans
- Focus on engine.py, signal_pipeline/ files first
- Add span attributes: symbol, strategy_id, confidence, qty, duration_ms
- Use start_as_current_span() for nested operations
- Batched export to Tempo every 15 seconds (already configured)

### PHASE 6: Load testing with k6
- Use OTel traces to identify bottlenecks
- Measure p50/p95/p99 for _evaluate_tick (target: <1ms per strategy)
- Measure _handle_signal overhead (target: <5ms)

### QUICK WINS (immediate benefit)
1. instrument_redis() already available - call in strategy-engine startup
2. instrument_fastapi() available for backend FastAPI app
3. Add trace_span() context manager to engine.run() loop
4. Add trace_span() to _evaluate_tick() for per-symbol visibility

---

## 8. FILE REFERENCES FOR IMPLEMENTATION

### Tracing Infrastructure (2 files)
- packages/chetak-config-common/src/chetak_config_common/tracing.py (123 lines)
- services/backend/src/core/tracing.py (241 lines)

### Strategy Engine Hot Path (8 key files)
- services/strategy-engine/src/engine.py
- services/strategy-engine/src/signal_pipeline/signal_aggregator.py
- services/strategy-engine/src/signal_pipeline/condition_evaluator.py
- services/strategy-engine/src/communication/order_publisher.py
- services/strategy-engine/src/communication/grpc_tick_consumer.py
- services/strategy-engine/src/risk/pre_trade_validator.py
- services/strategy-engine/src/positions/position_manager.py
- packages/chetak-strategies/src/chetak_strategies/indicator_engine.py
