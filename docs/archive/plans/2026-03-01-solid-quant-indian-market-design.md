# Chetak Platform — SOLID / Quant / Indian Market Improvement Design

> **Approved**: 2026-03-01 | **Duration**: ~59 days (4 phases) | **New Tests**: ~235 | **Source Plan**: `wise-watching-balloon.md`

## Design Decisions (Locked)

| Decision | Choice | Rationale |
|----------|--------|-----------|
| NormalizedTick fields | All 8 at once | One migration, all with defaults, single breaking-change window |
| Gateway decomposition | Full (3 services + thin facade) | 977-line monolith → ~100-line facade + 3 focused services |
| ML model deps | Add all 3 (lightgbm + catboost + optuna) | Full FreqAI-style multi-model. ~200MB Docker image increase |

## What's Already Done (Pre-Existing)

- `margin_rates.py` + `detect_segment()` — reusable for Area 2 feed deviation
- `margin_simulator.py` with FundsCache injection — Area 6 margin work complete
- `ProductType` on OrderRequest + pipeline wiring — Area 6 order flow complete
- 7 individual guard classes in `oms/guards/` — Area 3 foundation exists
- Basic `RegimeDetector` (ATR/ADX) — Area 5 baseline exists
- Core `BacktestEngine` + `SmartExecutor` — Area 1 engine exists
- Offline `ModelTrainer` (XGBoost) — Area 4 baseline exists

## Phase 1: Foundation (Weeks 1-2, ~12 days)

### Area 2: Feed Deviation Redesign (9 days)

**Goal**: Replace flat 200% deviation threshold with per-asset-class thresholds, enrich ticks with market context.

1. **NormalizedTick metadata extension** (1 day) — Add 8 fields to `tick.py` with defaults
2. **InstrumentMetadataCache** (2 days) — New file in feed-processor, reads from Redis DB 3
3. **Per-asset-class threshold matrix** (2 days) — 22-row `DEVIATION_MATRIX` dict, pure function
4. **Options price-tier logic** (1 day) — Penny/Low/Mid/High/DeepITM classification
5. **Regime multiplier integration** (1 day) — Subscribe to `regime:state:{symbol}` in processor
6. **Dual-anchor validation** (1 day) — vs prev_close AND vs prev_tick
7. **Circuit state passthrough** (1 day) — Enrich tick with halt/normal state from instrument cache

**Tests**: ~30 new (18 threshold + 5 tier + 4 regime + 3 dual-anchor)

### Area 1 (partial): Auto Self-Backtesting (3 days)

**Goal**: Nightly strategy health check via Celery Beat at 16:30 IST.

1. **auto_backtest.py** Celery task (1.5 days) — Iterate active strategies, run 90-day backtest
2. **rankings.py** storage (0.5 days) — `BacktestRanking` dataclass, Redis storage
3. **Degradation detection + alerts** (1 day) — Sharpe drop >20%, max DD increase >50% → Telegram

**Tests**: ~8 new

## Phase 2: Architecture (Weeks 3-5, ~21 days)

### Area 3: SOLID Refactoring (10 days)

**Goal**: gateway.py from 977 lines → ~100-line thin facade.

1. **GuardPipeline + OrderGuard ABC** (2 days) — `pipeline.py`, Chain of Responsibility
2. **Guard registry** (1 day) — `@register_guard(priority=N)`, auto-sort by priority
3. **Wrap existing 7 guards** (2 days) — Each implements OrderGuard ABC
4. **OrderSubmissionService** (2 days) — Extract from gateway: guard pipeline + routing
5. **OrderFillService** (1.5 days) — Extract from gateway: fill processing + PnL
6. **OrderReconciliationService** (1 day) — Extract from gateway: broker state sync
7. **Gateway thin facade** (0.5 days) — Delegates to 3 services, backward compat

**Tests**: ~20 new

### Area 4: ML Pipeline Upgrade (11 days)

**Goal**: FreqAI-style feature expansion + multi-model + Bayesian hyperopt.

1. **FeatureExpander** (3 days) — Auto-expand across timeframes × periods × pairs × shifts
2. **PurgedTimeSeriesCV** (2 days) — De Prado's purged K-fold with embargo
3. **Multi-model registry** (2 days) — `@register_model_trainer`, XGBoost/LightGBM/CatBoost/Linear
4. **BayesianHyperOptimizer** (2 days) — Optuna-based, works with any registered trainer
5. **Proper scoring rules** (1 day) — Brier score, log loss, calibration error in AccuracyTracker
6. **Auto-retrain scheduling** (1 day) — Celery task, weekly retrain with best model

**Tests**: ~25 new
**New deps**: `lightgbm>=4.0`, `catboost>=1.2`, `optuna>=3.6` (worker requirements)

## Phase 3: Intelligence (Weeks 6-8, ~18 days)

### Area 5: Regime Detection Enhancement (11 days)

**Goal**: HMM-based regime detection + sector rotation + Hurst exponent.

1. **HMMRegimeDetector** (3 days) — Gaussian HMM, 3-5 states, returns + vol features
2. **SectorRotationDetector** (4 days) — 8 NSE sector indices, relative strength, cycle phase
3. **Hurst exponent** (1 day) — R/S analysis, trending vs mean-reverting classification
4. **RegimeStatePublisher** (1 day) — Redis keys `regime:state:{symbol}`, `regime:sector:{sector}`
5. **Strategy↔regime mapping** (2 days) — Strategies auto-adjust params based on regime

**Tests**: ~15 new
**New dep**: `hmmlearn>=0.3` (strategies package, lazy import)

### Area 1 (remainder): Advanced Backtesting (7 days)

**Goal**: Vectorized, portfolio, and stress testing modes.

1. **VectorizedBacktestEngine** (3 days) — NumPy/pandas, 1000+ param combos in seconds
2. **PortfolioBacktestEngine** (2 days) — Multi-strategy, capital allocation, correlation matrix
3. **StressTestEngine** (2 days) — Historical crises (COVID, demonetization) + synthetic shocks

**Tests**: ~15 new

## Phase 4: Market Coverage (Weeks 9-10, ~8 days)

### Area 6: Indian Market Enhancements (remaining, 5 days)

**Goal**: Circuit bands, MWCB, pre-open simulation. (Margin work already done.)

1. **Per-stock circuit band classification** (1.5 days) — F&O=no limit, ASM=2%, others by cap
2. **MWCB detection** (1.5 days) — 3-level Nifty decline detection with time-based halt rules
3. **Pre-open auction simulation** (1 day) — 9:00-9:15 IST gap-open modeling
4. **Corporate action adjustments** (1 day) — Split/dividend/bonus price adjustment in backtest

**Tests**: ~10 new

### Area 1 (final): Backtest-Live Parity (3 days)

**Goal**: Compare backtest predictions vs actual live fills.

1. **ParityTracker** (2 days) — Store live fills, replay same period in backtest, compute divergence
2. **ML backtest integration** (1 day) — Rolling retrain backtest connected to FeatureExpander

**Tests**: ~5 new

## Summary

| Metric | Value |
|--------|-------|
| Total phases | 4 |
| Total duration | ~59 days (down from 84) |
| New test estimate | ~235 |
| Grand total tests | ~1,767 |
| New files | ~20 |
| Modified files | ~15 |
| New dependencies | 4 (lightgbm, catboost, optuna, hmmlearn) |
| ADRs to write | 3 (GuardPipeline, Feed Deviation, ML Feature Expansion) |
