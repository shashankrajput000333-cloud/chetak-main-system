# ENH-002: DDD Refactoring — R-1 Engine Decomposition, R-2 Risk Unification, R-6 OrderStatus Merge

> **Date**: 2026-02-22 | **Status**: COMPLETE | **Impact**: Structural / Maintainability

## Summary

Three domain-driven design refactorings to improve codebase structure: eliminate enum duplication, unify scattered risk checks, and decompose the God Object engine.py into focused application services. Zero-regression — all public APIs preserved.

## R-6: Merge OrderStatus and OrderState

**Problem**: Two identical enums — `OrderStatus(str, Enum)` in `oms/models.py` and `OrderState(Enum)` in `order_lifecycle.py`. Gateway performed fragile `OrderState(local_order.status.value)` conversions.

**Solution**: Deleted `OrderState` entirely. All code uses `OrderStatus` from `oms/models.py`.

**Files Modified**:
- `services/backend/src/oms/lifecycle/order_lifecycle.py` — deleted `OrderState`, import `OrderStatus`
- `services/backend/src/oms/lifecycle/__init__.py` — removed `OrderState` export
- `services/backend/src/oms/gateway.py` — replaced ~15 `OrderState` refs with `OrderStatus`, eliminated conversion calls
- `services/backend/tests/test_lifecycle_protocols.py` — updated imports and class name

**Tests**: 202 passed (backend)

## R-2: Unify 3 Risk Layers

**Problem**: Three different duplicate detection implementations with divergent key formats, clocks, and semantics:

| Layer | Key Format | Clock | Window |
|-------|-----------|-------|--------|
| PreTradeValidator (engine) | `strategy_id:symbol:side` | `time.time()*1000` (ms) | 1000ms |
| RiskLayer3 (OMS) | `strategy_id:symbol:side:quantity` | `time.monotonic()` (s) | 1.0s |
| DuplicateOrderCheck (shared) | `symbol:side:quantity` | `time.monotonic()` (s) | 1.0s |

**Solution**: Single configurable `DuplicateOrderCheck` in `chetak-risk-common` with `include_strategy_id` and `include_quantity` params. Both PreTradeValidator and RiskLayer3 delegate to shared implementations. `LotSizeCheck` and `CircuitLimitCheck` moved to shared package.

### Phase A: Enhanced chetak-risk-common

**Files**:
- `packages/chetak-risk-common/src/chetak_risk_common/checks.py` — enhanced `DuplicateOrderCheck`, added `LotSizeCheck`, `CircuitLimitCheck`
- `packages/chetak-risk-common/src/chetak_risk_common/__init__.py` — new exports
- `packages/chetak-risk-common/tests/test_checks.py` (NEW) — 17 tests

### Phase B: PreTradeValidator delegation

**Files**:
- `services/strategy-engine/src/risk/pre_trade_validator.py` — delegates to shared `DuplicateOrderCheck(include_strategy_id=True, include_quantity=False)`

**Clock fix**: Replaced `time.time()*1000` (NTP-vulnerable) with `time.monotonic()` via shared check.

### Phase C: RiskLayer3 delegation

**Files**:
- `services/backend/src/oms/guards/risk_layer3.py` — delegates to shared `DuplicateOrderCheck`, `LotSizeCheck`, `CircuitLimitCheck`
- `services/backend/src/oms/guards/risk_pipeline_guard.py` — added `lot_size`, `circuit_limit` to `_DEFAULT_EXCLUDED`

**Tests**: 23 passed (risk-common), 300 passed (strategy-engine), 202 passed (backend)

## R-1: Decompose engine.py into Application Services

**Problem**: `StrategyExecutionEngine` was a God Object (1,144 lines, ~40 instance vars, 27 methods) mixing tick evaluation, signal handling, fill processing, lifecycle management, and position recovery.

**Solution**: Extracted 5 application services. Engine became thin facade (~480 lines) that constructs services and delegates. Services share mutable state via dict references (same objects, no copying).

### New Files

```
services/strategy-engine/src/services/
  __init__.py
  tick_evaluation.py      — run(), _evaluate_tick(), _extract_features()
  signal_service.py       — handle_signal(), publish_order(), _stamp_algo_id()
  fill_processing.py      — _process_fills() loop + DLQ
  strategy_lifecycle.py   — deploy/undeploy/create strategy
  position_recovery.py    — Redis snapshot recovery
```

### Shared State Pattern

All services receive **references** to the same dicts owned by engine:
```python
# Services receive references (NOT copies):
self._tick_eval = TickEvaluationService(
    strategies=self._strategies,           # same dict object
    position_managers=self._position_managers,  # same dict object
    signal_service=self._signal_service,
    ...
)
```

### Late Binding

`OrderPublisher` is created in `engine.start()`, not `__init__()`. Services expose `set_order_publisher(publisher)` called from `engine.start()`.

### What Did NOT Change

- `main.py`, `daily_orchestrator.py`, `health_monitor.py`, `control_plane.py`, `auto_rectifier.py` — all access engine attributes which remain on engine
- All 300 tests — public API preserved, delegation methods added for test compatibility

**Tests**: 300 passed (strategy-engine)

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| Dict references, not copies | Services see mutations immediately (e.g., deploy adds strategy, tick eval sees it) |
| Late-bound OrderPublisher | Created in `start()` after Redis/Kafka connection; services get it via setter |
| Delegation methods on engine | `_evaluate_tick()`, `_stamp_algo_id()` delegate to services — backward compat for tests |
| Configurable key composition | Engine uses `strategy_id:symbol:side` (no qty), OMS uses `strategy_id:symbol:side:qty` |
| `time.monotonic()` everywhere | Fixes engine's `time.time()` NTP vulnerability |
| Backward-compat aliases in RiskLayer3 | `LotSizeCheck = _SharedLotSizeCheck` for any external imports |

## File Matrix

| # | File | R-6 | R-2 | R-1 |
|---|------|-----|-----|-----|
| 1 | `backend/src/oms/lifecycle/order_lifecycle.py` | EDIT | - | - |
| 2 | `backend/src/oms/lifecycle/__init__.py` | EDIT | - | - |
| 3 | `backend/src/oms/gateway.py` | EDIT | - | - |
| 4 | `backend/tests/test_lifecycle_protocols.py` | EDIT | - | - |
| 5 | `chetak-risk-common/src/.../checks.py` | - | EDIT | - |
| 6 | `chetak-risk-common/src/.../__init__.py` | - | EDIT | - |
| 7 | `chetak-risk-common/tests/test_checks.py` | - | NEW | - |
| 8 | `strategy-engine/src/risk/pre_trade_validator.py` | - | EDIT | - |
| 9 | `backend/src/oms/guards/risk_layer3.py` | - | EDIT | - |
| 10 | `backend/src/oms/guards/risk_pipeline_guard.py` | - | EDIT | - |
| 11 | `strategy-engine/src/services/__init__.py` | - | - | NEW |
| 12 | `strategy-engine/src/services/tick_evaluation.py` | - | - | NEW |
| 13 | `strategy-engine/src/services/signal_service.py` | - | - | NEW |
| 14 | `strategy-engine/src/services/fill_processing.py` | - | - | NEW |
| 15 | `strategy-engine/src/services/strategy_lifecycle.py` | - | - | NEW |
| 16 | `strategy-engine/src/services/position_recovery.py` | - | - | NEW |
| 17 | `strategy-engine/src/engine.py` | - | - | EDIT |

**Totals**: 10 files edited, 7 files created
