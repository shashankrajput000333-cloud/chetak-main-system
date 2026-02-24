# Strategy Engine / Brain - Claude Code Context

> Auto-loaded when working in `services/strategy-engine/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
python -m src.main                  # Start engine
pytest tests/ -v                    # 300 tests expected
ruff check src/ tests/
```

## Architecture

Engine facade `engine.py` (~480 lines) delegates to 5 services in `src/services/`:

| Service | Responsibility |
|---------|---------------|
| `tick_evaluation.py` | Tick loop: regime -> ML safety -> correlation -> strategy eval |
| `signal_service.py` | Signal -> order: sizing, algo_id, correlation penalty |
| `fill_processing.py` | Fill loop, DLQ, PnL recording |
| `strategy_lifecycle.py` | Deploy/undeploy strategies |
| `position_recovery.py` | Redis snapshot restore on boot |

## Strategy DI Pattern

Strategies declare dependencies via `required_deps` class attribute. Engine injects from `_dep_registry`:

```python
class MyStrategy(BaseStrategy):
    required_deps = ("model_server", "fundamental_provider")
    def __init__(self, model_server=None, fundamental_provider=None): ...
```

Available DI deps: `model_server` (ML inference), `fundamental_provider` (company financials via backend API).

## Module Notes

- **RegimeDetector** (`chetak_strategies/regime/detector.py`): Pure math (QCLAW Logic). Wired into `tick_evaluation.py:_evaluate_tick()` before strategy eval. Strategies access `self._current_regime`. Reset daily in `_pre_market()`. Sizing: crisis -> 50%, high_vol -> 75% position reduction.
- **CorrelationRiskMonitor** (`chetak_strategies/risk/correlation_monitor.py`): Pure math. Penalty (0.3-1.0 multiplier) applied in `signal_service.py:handle_signal()`. Cache invalidated on every `update()`. Reset daily.
- **PerformanceStore** (`analytics/performance_store.py`): Redis DB 2. Keys: `perf:{strategy_id}:daily_returns` (list), `perf:{strategy_id}:{date}` (hash). 90-day TTL. Restore on boot, save at EOD/post-market.

## Gotchas

### Engine & Fill Processing
- **DailyOrchestrator phase order matters**: `_pre_market()` reloads strategies from DB. `_post_market()` sets `_grpc_consumer = None` -- subsequent phases must handle None. `_eod()` records PnL BEFORE squareoff (position state changes after).
- **`_process_fills` resilience**: `run()` is a supervisor that restarts `_fill_loop()` on crash (1s cooldown). Inner loop catches exceptions and routes to DLQ. Never remove the supervisor wrapper.
- **Paper/live mode parity**: Paper mode fill paths in `order_publisher.py` must match live: `await put()` with timeout (not `put_nowait`), ERROR-level logging, and FILLS_BACKPRESSURE metric on queue full.
- **Load shedding drains to 10**: When tick queue exceeds 100, engine drains oldest ticks until 10 remain (keeps newest). Never revert to single-tick-drop.
- **PnL recording captures pre-fill state**: `_process_fills()` must read `before_qty`, `before_side`, `entry_price` BEFORE calling `pm.on_fill()`. Flipped positions (side change) must also be recorded.
- **EOD squareoff bypasses risk**: Orders tagged `eod_squareoff` skip `_pre_trade.validate()`. Adding new bypass tags requires careful review.
- **EOD squareoff tracks published, not filled**: `execute_squareoff()` counts `close_orders_published` (submitted to OMS), NOT confirmed fills. Fill confirmation arrives asynchronously via `fill_processing`. Summary includes `positions_still_open` count for monitoring.
- **Kill switch sync bidirectional**: Engine `KillSwitchSync._listen()` handles BOTH trigger (`triggered=True` → `halt_engine()`) and reset (`triggered=False` → `resume_engine()`) from OMS. Filters by `source` to prevent feedback loops. `broadcast()` sends trigger, `broadcast_reset()` sends reset.
- **Ack queue overflow metric**: `ACKS_DROPPED` counter tracks dropped order acks. Queue capacity is 100K (increased from 1K).
- **Heartbeat intervals**: 3s check + 8s TTL (reduced from 5s/10s to minimize blind spot).
- **Position snapshot v2**: `engine:positions:snapshot` Redis key has `"version": 2` with per-position entries. `_recover_positions()` handles v1 (logs warning) and v2 (full restore). Keep backward compat.
- **Position recovery PnL warning**: If `daily_realized_pnl` is missing from a v2 snapshot with open positions, a WARNING is logged. Daily loss limits default to 0 (too permissive) until the next PnL event arrives.
- **`publish_order()` return value**: Returns `bool`. ALL callers must check the return value -- unchecked returns silently drop failed orders.
- **`on_signal()` default returns OrderRequest(quantity=0)**: Per bf2e03b fix, `BaseStrategy.on_signal()` returns `OrderRequest(quantity=0)` by default (adaptive sizer picks qty). Previously returned `None` which silently dropped ALL signals for 9 days. No builtin strategy overrides `on_signal()` — they all rely on the default.
- **Signal sizing combined penalty**: `signal_service.py:handle_signal()` multiplies ML, regime, and correlation penalties into `combined_penalty`, then applies a single `max(1, int(qty * combined_penalty))`. Never apply sequential `int()` truncation per penalty — it cascades to zero.
- **Engine tick loop ordering** (`_evaluate_tick`): regime detection -> ML safety (drift/anomaly) -> correlation update -> strategy eval. New pre-strategy checks must respect this order.
- **DailyOrchestrator lifecycle wiring**: New modules need: reset in `_pre_market()`, save/snapshot in `_eod()`, flush/persist in `_post_market()`. Currently wired: regime_detector, correlation_monitor, trade_journal, performance_store.
- **DailyOrchestrator pre_market isolation**: Each step individually wrapped in try/except. One failure must NOT cascade. New steps must follow this pattern.
- **PreTradeValidator attribute path**: Duplicate tracker is at `_pre_trade._dup_check._recent_keys`, NOT `_pre_trade._recent_orders` (never existed).
- **Strategy shared indicators**: All 8 builtin strategies MUST use `self._indicator_state or self._indicator_engine.on_tick(tick)`. Engine sets `strategy._indicator_state = shared_indicators` per tick.
- **Tick evaluation error isolation**: Shared indicators, regime detector, correlation monitor, and ML safety are each wrapped in their own try/except. Never collapse into a single try block.
- **Partial fill PnL**: Records PnL on full close, side flip, AND partial reduction. `close_qty = before_qty - after_qty` for partials.
- **Position snapshot completeness**: `position_reporter.py` serializes `last_price` and `daily_realized_pnl`. Both critical for recovery: `last_price` drives exposure, `daily_realized_pnl` drives loss limits.
- **Tracing configured in main.py only**: `configure_tracing()` is called once in `main.py:_run()` with a conditional `if otlp_endpoint`. `engine.py` does NOT call `configure_tracing()`. Do not add duplicate tracing setup.
