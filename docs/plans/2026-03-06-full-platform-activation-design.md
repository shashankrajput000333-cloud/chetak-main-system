# Design: Full Platform Activation — Regime Intelligence + Dormant Feature Wiring

**Date:** 2026-03-06
**Status:** Approved
**Trigger:** Second live session revealed -Rs.71K MACD loss in range-bound market. Audit found 23 gaps: built features never wired, regime system partially connected, ML pipeline incomplete.

---

## Problem Statement

The Chetak platform has 626 lines of regime detection code, 6 dormant lifecycle components, and an ML pipeline with key gaps — all built but not producing value. Today's paper trading session proved the cost: momentum strategies ran unchecked in a range-bound market because the regime detector classifies correctly but signal_service only handles 2 of 5 regime values.

### Quantified Impact (2026-03-06 Session)

| Strategy Type | Regime Fit | PnL | Would-Be PnL with Gate |
|--------------|-----------|-----|----------------------|
| stochastic_scalper (mean-reversion) | LOW_VOL_RANGE: ideal | +Rs.37,063 | +Rs.37,063 (unchanged) |
| vwap_reversion (mean-reversion) | LOW_VOL_RANGE: ideal | +Rs.18,379 | +Rs.18,379 (unchanged) |
| rsi_adx_trend (pullback) | LOW_VOL_RANGE: acceptable | +Rs.6,825 | +Rs.6,825 (unchanged) |
| supertrend_follow (trend) | LOW_VOL_RANGE: poor | -Rs.4,645 | ~Rs.0 (suppressed) |
| bollinger_breakout (trend) | LOW_VOL_RANGE: poor | -Rs.8,177 | ~Rs.0 (suppressed) |
| vwap_momentum (trend) | LOW_VOL_RANGE: poor | -Rs.22,747 | ~-Rs.3,400 (85% reduced) |
| macd_momentum (trend) | LOW_VOL_RANGE: poor | -Rs.71,564 | ~-Rs.10,700 (85% reduced) |
| **NET** | | **-Rs.44,866** | **+Rs.48,167** |

Gate alone swings the day from -Rs.45K to +Rs.48K.

---

## Audit Summary: 23 Gaps in 3 Categories

### Category A: Regime System (Partially Wired)

| # | Gap | Location | Impact |
|---|-----|----------|--------|
| A1 | 3 of 5 MarketRegime values never trigger sizing adjustment | signal_service.py:142-148 | Momentum runs unchecked in LOW_VOL |
| A2 | 8 of 11 strategies have no-op adjust_for_regime() | builtin/*.py | Strategies ignore regime changes |
| A3 | SectorRotationDetector computes every tick, output discarded | tick_evaluation.py:217-222 | 193 lines of wasted CPU |
| A4 | publish_sector() method exists but never called | regime_publisher.py | Sector data never reaches Redis |
| A5 | Hurst exponent computed every 50 ticks, used by 1/11 strategies | detector.py:148-150 | Underutilized persistence metric |
| A6 | No regime-strategy compatibility matrix | signal_service.py | No mechanism to suppress incompatible strategies |
| A7 | No API endpoint to query regime state | backend/api/ | Frontend can't display regime |
| A8 | No frontend regime dashboard | frontend/src/ | Traders blind to regime |

### Category B: ML Pipeline (Key Gaps)

| # | Gap | Location | Impact |
|---|-----|----------|--------|
| B1 | ModelServer hot-reload listeners never started | engine.py | Models can't update mid-day |
| B2 | Champion/challenger promotion never called | daily_orchestrator.py | Challenger data wasted |
| B3 | MLSignalStrategy silent no-op when models absent | ml_signal.py | No warning, no fallback |
| B4 | FillQualityScorer never implemented | (planned E2) | No slippage analysis |
| B5 | TradeJournal in-memory until post-market | fill_processing.py | Crash = data loss |

### Category C: Execution & Lifecycle (Dormant Components)

| # | Gap | Location | Impact |
|---|-----|----------|--------|
| C1 | A/B Tester: fully built, never instantiated | lifecycle/ab_tester.py | Can't compare strategy variants |
| C2 | Strategy Scheduler: fully built, never instantiated | lifecycle/strategy_scheduler.py | All strategies run all day |
| C3 | Signal Aggregator: fully built, never instantiated | signal_pipeline/signal_aggregator.py | No multi-strategy consensus |
| C4 | Condition Evaluator: fully built, never instantiated | signal_pipeline/condition_evaluator.py | No declarative signal rules |
| C5 | Chartink Scanner: built but task never started | external/chartink_scanner.py | 09:20 scan never runs |
| C6 | Fundamental Provider: DI-wired but endpoint missing | data/fundamental_provider.py | No fundamental data available |
| C7 | IV Surface: fully built, never instantiated | risk/iv_surface.py | No volatility surface for options |
| C8 | OptionsStrategy: base class only, 0 concrete impls | chetak-strategies/options.py | Options framework dormant |

---

## Design

### Approach: Complete Existing Wiring

No new abstractions. The coordination layer already exists (`StrategyExecutionEngine` + `DailyOrchestrator` + `TickEvaluationService` + `SignalService`). Every component is already instantiated in engine.py or importable. The fix is completing the connections.

### Section 1: Regime-Strategy Compatibility Engine

#### 1.1 Strategy Regime Affinity (class attribute on BaseStrategy)

Each strategy declares a `regime_affinity` dict mapping MarketRegime to a float multiplier:

```python
# base.py — new class attribute with sensible default
class BaseStrategy(ABC):
    regime_affinity: dict[MarketRegime, float] = {
        MarketRegime.LOW_VOL_RANGE: 0.5,
        MarketRegime.HIGH_VOL_RANGE: 0.5,
        MarketRegime.TRENDING_UP: 0.5,
        MarketRegime.TRENDING_DOWN: 0.5,
        MarketRegime.CRISIS: 0.0,
    }
```

Strategy-specific overrides:

| Strategy | LOW_VOL | HIGH_VOL | TREND_UP | TREND_DOWN | CRISIS |
|----------|---------|----------|----------|------------|--------|
| ema_crossover | 0.4 | 0.6 | 1.0 | 1.0 | 0.0 |
| macd_momentum | 0.15 | 0.5 | 1.0 | 1.0 | 0.0 |
| supertrend_follow | 0.2 | 0.5 | 1.0 | 1.0 | 0.0 |
| bollinger_breakout | 0.15 | 0.7 | 1.0 | 0.8 | 0.0 |
| vwap_momentum | 0.2 | 0.5 | 1.0 | 1.0 | 0.0 |
| momentum_intraday | 0.2 | 0.6 | 1.0 | 1.0 | 0.0 |
| stochastic_scalper | 1.2 | 0.7 | 0.4 | 0.4 | 0.0 |
| vwap_reversion | 1.2 | 0.8 | 0.3 | 0.3 | 0.0 |
| mean_reversion | 1.2 | 0.6 | 0.3 | 0.3 | 0.0 |
| rsi_adx_trend | 0.6 | 0.7 | 1.0 | 1.0 | 0.0 |
| ml_signal | 0.8 | 0.8 | 0.8 | 0.8 | 0.0 |

Values > 1.0 = boost (mean-reversion thrives in low-vol). Values < 0.3 = near-suppression.

#### 1.2 Adaptive Learning Layer

PerformanceTracker gets a new method: `record_regime_outcome(strategy_id, regime, win: bool)`.

Internally tracks rolling win-rate per (strategy_id, regime) pair over last 50 trades.

SignalService computes adaptive penalty:

```python
static_affinity = strategy.regime_affinity.get(current_regime, 0.5)
regime_win_rate = perf_tracker.get_regime_win_rate(strategy_id, current_regime)

if regime_win_rate is not None and regime_win_rate < 0.3:
    adaptive_factor = max(0.1, regime_win_rate)  # Auto-tighten
elif regime_win_rate is not None and regime_win_rate > 0.7:
    adaptive_factor = min(1.3, 0.7 + regime_win_rate)  # Auto-loosen
else:
    adaptive_factor = 1.0

regime_penalty = static_affinity * adaptive_factor
```

This replaces the current 2-case `if CRISIS / elif HIGH_VOL` switch in signal_service.py:142-148.

#### 1.3 adjust_for_regime() for All 11 Strategies

| Strategy | LOW_VOL_RANGE | TRENDING_UP/DOWN | CRISIS |
|----------|--------------|-----------------|--------|
| macd_momentum | Widen MACD periods (16/34/12) | Tighten (10/22/7) | Set _disabled=True |
| supertrend_follow | Increase candle_ticks (15→20) | Decrease multiplier (3.0→2.5) | Set _disabled=True |
| stochastic_scalper | Tighten bands (15/85) | Widen bands (25/75) | Set _disabled=True |
| vwap_reversion | Reduce multiplier (2.0→1.5) | Increase multiplier (2.0→3.0) | Set _disabled=True |
| vwap_momentum | Require stronger EMA slope threshold | Default params | Set _disabled=True |
| bollinger_breakout | Require higher volume (1.5x) | Default volume (1.2x) | Set _disabled=True |
| rsi_adx_trend | Lower ADX threshold (20) | Default (25) | Set _disabled=True |
| ml_signal | Pass regime as feature to model | Pass regime as feature | Set _disabled=True |

All use `_disabled` flag pattern from mean_reversion (return None early in on_tick if crisis).

#### 1.4 Sector Rotation Output Wiring

In tick_evaluation.py, after calling `self._sector_rotation.on_tick()`:
- Store return value in `self._sector_phases[symbol]`
- Call `self._regime_publisher.publish_sector(symbol, phase)` on phase change
- Make phase accessible to strategies via `strategy._current_sector_phase`

#### 1.5 Hurst Integration

Pass Hurst value into regime_affinity evaluation. If Hurst < 0.4 (anti-persistent), boost mean-reversion affinity by 1.2x. If Hurst > 0.6 (persistent), boost momentum affinity by 1.2x. Applied multiplicatively on top of static affinity.

### Section 2: Dormant Component Wiring

#### 2.1 Strategy Scheduler

**Instantiate**: engine.py `__init__`
**Wire**:
- `_pre_market()`: `scheduler.load_schedules_from_db()` + `asyncio.create_task(scheduler.run())`
- `_post_market()`: `scheduler.stop()`
- Scheduler reads `strategy_schedules` DB table (needs Alembic migration + init.sql update)
- Scheduler calls `engine._strategy_lifecycle.deploy/undeploy` for auto-management

#### 2.2 A/B Tester

**Instantiate**: engine.py `__init__`
**Wire**:
- `_pre_market()`: `ab_tester.start_pending_tests()`
- `_eod()`: `ab_tester.evaluate_day(performance_tracker)`
- After test duration: `ab_tester.conclude_test()` calls `strategy_lifecycle.undeploy(loser_id)`
- New API endpoint: `POST/GET /api/v1/ab-tests` in forge

#### 2.3 Signal Aggregator

**Wire into**: signal_service.py between signal generation and order submission.
- Buffer signals per symbol in a 5-second window
- If 2+ strategies fire on same symbol:
  - Same direction: aggregate confidence (weighted by regime_affinity), submit single order
  - Opposite direction: apply 0.7x conflict penalty to both, submit independently
- Single-strategy signals pass through unchanged (no latency added)

#### 2.4 Chartink Scanner

**Instantiate**: engine.py `__init__`
**Wire**: main.py startup: `asyncio.create_task(engine._chartink_scanner.schedule(engine))`
- Runs daily at 09:20 IST
- Injects candidates into `chartink_920` strategy (already registered)

#### 2.5 Fundamental Provider Endpoint

**New file**: `services/backend/src/api/v1/endpoints/fundamentals.py`
- `GET /api/v1/market-data/fundamentals/{symbol}` reads from `fundamental_data` table
- Returns PE, PB, market_cap, sector, dividend_yield
- Register in router.py

#### 2.6 IV Surface DI Registration

**Wire**: engine.py `__init__`:
```python
from .risk.iv_surface import VolatilitySurface
self._iv_surface = VolatilitySurface()
self._dep_registry["iv_surface"] = self._iv_surface
```
Available for future option strategies via `required_deps = ("iv_surface",)`.

#### 2.7 Condition Evaluator Availability

Export from `signal_pipeline/__init__.py`. Document in strategies CLAUDE.md as optional helper for custom strategy authoring. No mandatory wiring — strategies opt-in.

### Section 3: ML Pipeline Completion

#### 3.1 ModelServer Hot-Reload

Add to engine `start()`:
```python
await self._model_server.start_reload_listener()
await self._model_server.start_expiry_listener()
```

#### 3.2 Champion/Challenger Auto-Promotion

Add to `daily_orchestrator._eod()` after performance save:
```python
for model_type in engine._model_server.model_types:
    promoted = engine._model_server.check_promotion(model_type)
    if promoted:
        logger.info("Model promoted: %s challenger → champion", model_type)
```

#### 3.3 TradeJournal Incremental Flush

In fill_processing.py, after recording a completed trade:
```python
if trade_completed:
    await self._trade_journal.flush_trade(trade_id, self._redis_manager, db=redis_db)
```
Post-market flush remains as full backup.

#### 3.4 FillQualityScorer (New Implementation)

**New file**: `services/strategy-engine/src/analytics/fill_quality_scorer.py`

Metrics per fill:
- `slippage_bps`: (fill_price - signal_price) / signal_price * 10000
- `time_to_fill_ms`: fill_timestamp - signal_timestamp
- `market_impact_bps`: price move in 30s after fill vs pre-fill VWAP

Storage: Redis hash `fill_quality:{strategy_id}:{date}` with 30-day TTL.
Wire into: fill_processing.py after each fill event.
Aggregate: daily summary per strategy, accessible via API.

### Section 4: API + Frontend

#### 4.1 Regime API Endpoints

New file: `services/backend/src/api/v1/endpoints/regimes.py`

| Method | Path | Source | Response |
|--------|------|--------|----------|
| GET | /api/v1/regimes | Redis `regime:state:*` | All symbols' regime + confidence + hurst |
| GET | /api/v1/regimes/{symbol} | Redis `regime:state:{symbol}` | Single symbol state |
| GET | /api/v1/regimes/sector-rotation | Redis `regime:sector:*` | All sectors' RRG phase |

#### 4.2 A/B Test API

| Method | Path | Action |
|--------|------|--------|
| GET | /api/v1/ab-tests | List active + completed tests |
| POST | /api/v1/ab-tests | Create new test {strategy_a, strategy_b, duration, metric} |
| DELETE | /api/v1/ab-tests/{id} | Cancel running test |

#### 4.3 Frontend Widgets

1. **Regime State Panel** (dashboard): Per-symbol regime badge + confidence bar + hurst gauge. Reads from `/api/v1/regimes`.

2. **Sector Rotation RRG Chart**: 4-quadrant scatter plot (Leading/Weakening/Lagging/Improving). Reads from `/api/v1/regimes/sector-rotation`.

3. **Strategy-Regime Heatmap**: 11 strategies x 5 regimes grid. Cell color = historical win-rate in that regime. Shows which strategies thrive where. Reads from new performance endpoint.

---

## How Institutional Algo Desks Do This

### Regime-Conditional Allocation (Two Sigma / Citadel pattern)
Quant funds classify strategies into "style factors" (momentum, mean-reversion, carry, volatility). Each factor has a target allocation weight that shifts based on regime detection — typically HMM-based with 3-5 hidden states. Our regime_affinity matrix is a simplified version of factor-timing models.

### Multi-Model Ensemble (Renaissance / DE Shaw pattern)
Never trade on a single signal. Multiple models vote, and consensus increases position size. Our Signal Aggregator implements this at the strategy level — when multiple strategies agree on a symbol, confidence is boosted.

### Adaptive Learning (AQR pattern)
Strategy weights aren't static — they adapt based on recent performance per regime. Our adaptive_factor (win-rate tracking per strategy-per-regime) mirrors this approach without requiring a full ML model (appropriate for our 11-strategy scale).

### Session-Based Scheduling (Prop desk pattern)
Different algos for different sessions: opening momentum (09:15-10:00), mid-day mean-reversion (11:00-14:00), closing momentum (14:30-15:15). Our Strategy Scheduler enables this with time windows + market condition triggers.

### Retail platforms (Zerodha Streak / Tradetron)
Run strategies blindly regardless of market conditions. No regime awareness, no adaptive sizing, no multi-strategy consensus. This is what Chetak currently does — this design moves it to institutional-grade.

---

## Testing Strategy

Each section gets dedicated tests:
1. Regime affinity: Unit test each strategy's affinity dict, test adaptive learning convergence
2. adjust_for_regime: Test parameter changes for all 5 regimes x 11 strategies
3. Signal aggregator: Test consensus boost, conflict penalty, single-strategy passthrough
4. Scheduler: Test time-window deploy/undeploy, market-condition triggers
5. A/B tester: Test evaluation logic, winner selection, auto-undeploy
6. FillQualityScorer: Test slippage calculation, impact estimation
7. API endpoints: Test regime/sector/AB-test routes
8. Integration: Full tick → regime → affinity → signal → order flow

---

## Files Changed Summary

| Area | Files | New Files |
|------|-------|-----------|
| Regime compatibility | signal_service.py, base.py, performance_tracker.py | - |
| Strategy regimes | 11 builtin/*.py files | - |
| Sector wiring | tick_evaluation.py, regime_publisher.py | - |
| Scheduler wiring | engine.py, daily_orchestrator.py | 1 migration |
| A/B tester wiring | engine.py, daily_orchestrator.py | - |
| Signal aggregator | signal_service.py | - |
| Chartink scanner | engine.py, main.py | - |
| ML completion | engine.py, daily_orchestrator.py, fill_processing.py | - |
| FillQualityScorer | fill_processing.py | analytics/fill_quality_scorer.py |
| Fundamental endpoint | backend/api/ | endpoints/fundamentals.py |
| Regime API | backend/api/ | endpoints/regimes.py |
| Frontend | frontend/src/ | 3 new component files |
| IV Surface DI | engine.py | - |

**Estimated total**: ~40 files modified, ~6 new files, ~2500 lines added/changed.
