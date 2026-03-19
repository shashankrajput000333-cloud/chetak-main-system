# Strategy Engine / Brain - Claude Code Context

> Auto-loaded when working in `services/strategy-engine/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
python -m src.main                  # Start engine
pytest tests/ -v                    # 544 tests expected
ruff check src/ tests/
```

## Architecture

Engine facade `engine.py` (~480 lines) delegates to 5 services in `src/services/`:

```
src/
├── engine.py                       # Facade: startup, tick loop, shutdown
├── main.py                         # Entry point: config, tracing, run()
├── config.py                       # EngineConfig (pydantic, ENGINE_ prefix)
├── health.py                       # /health, /ready endpoints
├── metrics.py                      # Prometheus collectors (engine_*)
├── models.py                       # Internal DTOs
├── services/
│   ├── tick_evaluation.py          # Tick loop: regime → ML → correlation → strategy
│   ├── signal_service.py           # Signal → order: sizing, algo_id, penalties
│   ├── fill_processing.py          # Fill loop, DLQ, PnL recording
│   ├── strategy_lifecycle.py       # Deploy/undeploy strategies
│   ├── position_recovery.py        # Redis snapshot restore on boot
│   ├── mwcb_monitor.py             # Market-Wide Circuit Breaker monitor
│   └── regime_publisher.py         # Regime state → Redis DB 2 publisher
├── communication/                  # Q-Adapter layer (Redis, gRPC, Kafka)
│   ├── order_publisher.py          # Redis pub/sub orders:new + ack queue
│   ├── order_transport.py          # Order transport abstraction (pub/sub vs streams)
│   ├── kill_switch_sync.py         # Bidirectional kill switch (Redis pub/sub)
│   ├── grpc_tick_consumer.py       # gRPC TickService client (from scout)
│   ├── kafka_producer.py           # Kafka signals + risk events
│   ├── ml_state_publisher.py       # ML state → Redis publisher
│   ├── position_reporter.py        # Redis position snapshots
│   ├── db_reader.py                # TimescaleDB strategy/instrument reads
│   └── control_plane.py            # Config hot-reload subscriber
├── lifecycle/
│   ├── daily_orchestrator.py       # 6-phase daily lifecycle (see below)
│   ├── warmup.py                   # Historical data warmup for indicators
│   ├── health_monitor.py           # OMS heartbeat + connectivity checks
│   ├── strategy_scheduler.py       # Scheduled strategy enable/disable
│   └── ab_tester.py                # Strategy A/B testing framework
├── ml/                             # ML pipeline components
│   ├── model_server.py             # Champion/challenger model inference
│   ├── drift_monitor.py            # PSI-based feature drift detection
│   ├── drift_reference_loader.py   # Load drift reference distributions
│   ├── accuracy_tracker.py         # ML prediction accuracy (Redis-persisted)
│   ├── feature_computer.py         # Tick → feature vector (18 features)
│   └── signal_scorer.py            # ML confidence scoring
├── analytics/
│   ├── performance_store.py        # Redis-backed daily PnL persistence
│   ├── performance_tracker.py      # In-memory PnL/win-rate tracking
│   ├── trade_journal.py            # Trade logging for analysis
│   └── correlation_monitor.py      # CorrelationRiskMonitor adapter
├── positions/
│   ├── adaptive_sizer.py           # ML-adjusted position sizing
│   ├── position_manager.py         # Position state + P&L computation
│   ├── portfolio_state.py          # Portfolio-level state tracking
│   ├── trailing_stop.py            # Trailing stop-loss management
│   ├── exit_manager.py             # Exit signal coordination
│   └── eod_handler.py              # End-of-day position handling
├── risk/
│   ├── pre_trade_validator.py      # Risk checks before order submission
│   ├── anomaly_detector.py         # Mahalanobis distance anomaly detection
│   ├── realtime_monitor.py         # Runtime risk metrics
│   └── stop_manager.py             # Stop-loss/take-profit management
├── signal_pipeline/
│   ├── indicator_engine.py         # Re-export (edit packages/chetak-strategies)
│   ├── signal_aggregator.py        # Multi-signal combination
│   └── condition_evaluator.py      # Rule-based signal conditions
├── strategies/                     # Local strategy copies (imported from registry)
├── execution/                      # Execution adapters (paper/live mode)
├── optimization/                   # Parameter optimization
├── external/                       # External data (Chartink scanner)
└── data/                           # Fundamental data provider
```

## DailyOrchestrator Lifecycle (6 Phases)

`lifecycle/daily_orchestrator.py` manages the daily trading cycle:

| Phase | IST Time | Key Actions |
|-------|----------|-------------|
| `_pre_market()` | ~09:00 | Reload strategies from DB, reset regime_detector, reset correlation_monitor, reset trade_journal, warm up indicators |
| `_pre_open()` | 09:00 | Pre-open auction simulation, MWCB opening price setup |
| `_market_open()` | 09:15 | Start gRPC tick consumer, begin tick evaluation loop |
| `_eod()` | 15:15 | Record PnL (BEFORE squareoff), execute squareoff, snapshot positions, save performance |
| `_post_market()` | 15:30 | Stop gRPC consumer, flush performance_store, persist trade_journal |
| `_overnight()` | 15:45 | Overnight maintenance: DB archival, cleanup, next-day prep |

**Wiring rule**: New modules need reset in `_pre_market()`, save/snapshot in `_eod()`, flush/persist in `_post_market()`. Each step is individually wrapped in try/except — one failure must NOT cascade.

## Cross-Service Wiring

| Channel | Direction | Purpose |
|---------|-----------|---------|
| `orders:new` (Redis DB 5) | Brain → Forge | Order submission |
| `orders:ack` (Redis DB 5) | Forge → Brain | Order accept/reject feedback |
| `orders:fill` (Redis DB 5) | Forge → Brain | Fill notifications |
| `orders:cancel` (Redis DB 5) | Brain → Forge | EOD cancel all |
| `orders:cancel_ack` (Redis DB 5) | Forge → Brain | Cancel result counts |
| `killswitch:state` (Redis) | Bidirectional | Kill switch sync (filters by `source`) |
| `config:strategy_updated` (Redis DB 2) | Forge → Brain | Strategy param hot-reload |
| `identity:token_refreshed` (Redis DB 2) | Scout → Forge | Broker token refresh (forge re-inits adapters) |
| gRPC `StreamTicks` | Scout → Brain | Live tick stream |
| Kafka `strategy.signals` | Brain → * | Published signals |
| Kafka `risk.events` | Brain → * | Risk events |
| `engine:positions:snapshot` (Redis DB 5) | Brain read/write | Position recovery on restart |
| `oms:heartbeat` (Redis DB 5) | Forge → Brain (read) | OMS availability check (3s/8s TTL) |
| `engine:daily_pnl` (Redis DB 2) | Brain → Forge (write) | Aggregate P&L for OMS DailyLossGuard (5s throttle, 30s TTL) |
| `killswitch:strategy` (Redis DB 2) | Forge → Brain | Per-strategy halt/resume |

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
- **Regime affinity pipeline** (`signal_service.py:142`): Full 5-regime matrix replaces old 2-case switch. Flow: `get_regime(symbol)` → `strategy.regime_affinity[regime]` → adaptive factor from `performance_tracker.get_regime_win_rate()` → `combined_penalty *= affinity * adaptive`. Win-rate < 0.3 → tighten (0.1 floor). Win-rate > 0.7 → loosen (1.3 cap).
- **Regime outcome recording** (`fill_processing.py`): On trade completion, calls `performance_tracker.record_regime_outcome(strategy_id, regime, win=(pnl > 0))`. Rolling 50-trade deque per `{strategy_id}:{regime}`.
- **Sector rotation now wired** (`tick_evaluation.py`): Return value stored in `_sector_phases`, published on phase change via `regime_publisher.publish_sector()`, injected into strategies as `strategy._current_sector_phase`.
- **Dormant components activated in engine.py**: StrategyScheduler, ABTester, SignalAggregator, ChartInkScanner, VolatilitySurface — each wrapped in try/except (graceful degradation). Chartink runs as background task. IV Surface registered in `_dep_registry["iv_surface"]`.
- **FillQualityScorer** (`analytics/fill_quality_scorer.py`): Tracks slippage_bps + time_to_fill_ms per trade. `reset_daily()` in pre_market. Instantiated in `engine.py`.
- **Champion/challenger auto-promotion**: `_eod()` calls `model_server.get_champion_accuracy()` vs `get_challenger_accuracy()`. If challenger > champion by 2%+ with 100+ predictions, promotes automatically.
- **TradeJournal incremental flush**: `flush_trade()` pushes single trade to Redis `trade_journal:buffer` after each completion. Full `flush()` still runs at post_market.
- **CorrelationRiskMonitor** (`chetak_strategies/risk/correlation_monitor.py`): Pure math. Penalty (0.3-1.0 multiplier) applied in `signal_service.py:handle_signal()`. Cache invalidated on every `update()`. Reset daily.
- **PerformanceStore** (`analytics/performance_store.py`): Redis DB 2. Keys: `perf:{strategy_id}:daily_returns` (list), `perf:{strategy_id}:{date}` (hash). 90-day TTL. Restore on boot, save at EOD/post-market.
- **AnomalyDetector** (`risk/anomaly_detector.py`): **Per-symbol self-tuning** Mahalanobis distance on feature vectors. Each symbol maintains its own rolling buffer + covariance matrix + **adaptive threshold multiplier** (prevents cross-symbol distribution mixing). Threshold auto-computed from chi-squared p99 for feature dimensionality (8D → 4.48). **Self-tuning via FPR feedback loop**: starts lenient (1.5× base threshold), every 200 post-warmup observations compares actual false positive rate to target (1%), widens on high FPR (10% step) or tightens on low FPR (5% step). Multiplier clamped to [0.8×, 2.0×]. Needs 500-tick warmup per symbol. Uses proportional regularization (5% of avg variance). Pass `symbol=tick.symbol` to `check()`. Override threshold via `ENGINE_ANOMALY_THRESHOLD` env var (0.0 = auto). Monitor via `effective_threshold(symbol)` and `symbol_fpr(symbol)` methods.
- **DriftMonitor** (`ml/drift_monitor.py`): PSI per feature vs reference distribution. `DriftReferenceLoader` loads reference from Redis at pre-market, saves at post-market. Needs 200+ samples to activate (returns 1.0 until then). Needs 2000+ reference samples for stable PSI.
- **AdaptiveSizer** (`positions/adaptive_sizer.py`): Adjusts quantity based on combined ML/regime/correlation penalty. `on_signal()` returns `OrderRequest(quantity=0)` — sizer picks final qty.
- **ModelServer** (`ml/model_server.py`): Champion/challenger model serving. In-memory accuracy tracking (not persisted — resets on restart). `record_outcome(model_type, predicted_score, actual_direction)` called by `MLSignalStrategy.on_tick()` with deferred 1-tick evaluation.
- **MLSignalStrategy** (`strategies/ml_signal.py`): Stores `_last_predictions[symbol] = (model_type, score, price)`. On next tick for same symbol, computes `actual_direction = price - prev_price` and calls `record_outcome()`. First tick per symbol has no outcome evaluation.
- **OrderPublisher** (`communication/order_publisher.py`): Pluggable transport via `set_transport()`. Default: `PubSubTransport` (Redis pub/sub to `orders:new`). Opt-in: `ENGINE_ORDER_TRANSPORT=stream` uses `StreamTransport` (Redis Streams with XADD to `orders:stream`). Paper mode simulates fills locally. `publish_order()` returns `bool` — ALL callers must check return value.
- **Paper fill persistence** (`order_publisher.py`): `_persist_paper_fill()` publishes every simulated paper fill to Redis Stream `fills:persist` (DB 5) as fire-and-forget. Non-blocking — fill processing continues even if Redis write fails. Paper mode uses `connect_redis()` (not `connect()`) — connects Redis without starting OMS pub/sub listeners or heartbeat. Required for `self._redis` to be non-None.
- **Trade log persistence** (`fill_processing.py`): `_persist_trade_log()` publishes trade completions (position close/partial/flip) to Redis Stream `trade_log:persist` (DB 2). Includes realized PnL, regime, strategy metadata.
- **`_publish_daily_pnl()`** (`services/tick_evaluation.py`): Publishes aggregate `daily_realized_pnl + total_unrealized_pnl` across all position managers to `engine:daily_pnl` Redis key (DB 2). Throttled to every 5s. 30s TTL. Called in tick loop after `check_portfolio()`. Errors are swallowed (warning logged).

## Gotchas

### CRITICAL — Signal Pipeline
- **`on_signal()` default returns OrderRequest(quantity=0)**: Per bf2e03b fix, `BaseStrategy.on_signal()` returns `OrderRequest(quantity=0)` by default (adaptive sizer picks qty). Previously returned `None` which silently dropped ALL signals for 9 days. No builtin strategy overrides `on_signal()` — they all rely on the default.
- **Signal sizing combined penalty**: `signal_service.py:handle_signal()` multiplies ML, regime, and correlation penalties into `combined_penalty`, then applies a single `max(1, int(qty * combined_penalty))`. Never apply sequential `int()` truncation per penalty — it cascades to zero.
- **Frozen dataclass field propagation**: When reconstructing `OrderRequest` (frozen=True), MUST copy ALL fields including `metadata` and `product_type`. Missing `product_type` defaults to MIS (forced squareoff for CNC). Missing `metadata` loses SEBI audit trail. Affected: `_stamp_algo_id()`, `handle_signal()` OrderRequest construction. Test: `test_order_pipeline_integrity.py`.

### Engine & Fill Processing
- **Decimal/float at position boundaries**: `Position.avg_entry_price` is `Decimal` but tick prices and config percentages are `float`. Three crash sites fixed (2026-03-06): `order_publisher.py:_simulate_fill` (`Decimal(str(float(price)))`), `exit_manager.py:_check_target` (`float(entry)`), `trailing_stop.py:initialize_stop` (`float(entry)`). Grep for `avg_entry_price *` to find new instances.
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
- **Engine tick loop ordering** (`_evaluate_tick`): regime detection -> ML safety (drift/anomaly) -> correlation update -> strategy eval. New pre-strategy checks must respect this order.
- **DailyOrchestrator pre_market isolation**: Each step individually wrapped in try/except. One failure must NOT cascade. New steps must follow this pattern.
- **PreTradeValidator attribute path**: Duplicate tracker is at `_pre_trade._dup_check._recent_keys`, NOT `_pre_trade._recent_orders` (never existed).
- **Strategy shared indicators**: All 19 builtin strategies MUST use `self._indicator_state or self._indicator_engine.on_tick(tick)`. Engine sets `strategy._indicator_state = shared_indicators` per tick.
- **Tick evaluation error isolation**: Shared indicators, regime detector, correlation monitor, and ML safety are each wrapped in their own try/except. Never collapse into a single try block.
- **Partial fill PnL**: Records PnL on full close, side flip, AND partial reduction. `close_qty = before_qty - after_qty` for partials.
- **Position snapshot completeness**: `position_reporter.py` serializes `last_price` and `daily_realized_pnl`. Both critical for recovery: `last_price` drives exposure, `daily_realized_pnl` drives loss limits.
- **Tracing configured in main.py only**: `configure_tracing()` is called once in `main.py:_run()` with a conditional `if otlp_endpoint`. `engine.py` does NOT call `configure_tracing()`. Do not add duplicate tracing setup.
- **`killswitch:strategy` listener wired**: Brain subscribes to `killswitch:strategy` (DB 2) via `KillSwitchSync.start_strategy_listener()`. Forge publishes halt/resume from API. Global kill switch remains on `killswitch:state` (DB 5).
- **MWCB opening price dual source**: `_market_open()` reads NIFTY LTP from Redis DB 1 (`ticks:NSE:NIFTY50-INDEX`). First-tick fallback in `tick_evaluation.py` sets opening price from first NIFTY tick (excludes BANKNIFTY). Both paths call `mwcb_monitor.set_opening_price()`.
- **StrategyAllocator** (`analytics/strategy_allocator.py`): Pure-function capital allocator (QCLAW Logic, zero I/O). Half-Kelly sizing with correlation penalty, tiered filters (emergency 3-loss disable, min Sharpe 0.3, pair_trading manual-only, ml_signal requires model). Outputs `AllocationDecision` per strategy×symbol. Used by AutoPilotTask (worker) at 17:30 IST daily. Caps: 30% single strategy×symbol, 50% single strategy type.
- **DailyOHLCProvider** (`data/daily_ohlc_provider.py`): Loads previous-day `ohlcv_daily` into in-memory cache. Injected per-tick as `strategy._daily_ohlc` via `tick_evaluation.py`. Load: `_pre_market()` step 8b (reuses DB pool) + `main.py` startup (for mid-day restarts). Reset: `_overnight()`. Strategies `gap_and_go` and `pivot_bounce` depend on this — they return `None` from `on_tick()` if `_daily_ohlc` is unset.
