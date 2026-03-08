# Phase 3+4: Intelligence & Market Coverage — Design

> **Approved**: 2026-03-03 | **Duration**: ~26 days | **New Tests**: ~45 | **New Files**: ~14
> **Prerequisite**: Phase 1 (Feed Deviation) + Phase 2 (SOLID + ML) — both COMPLETE

## Design Decisions (Locked)

| Decision | Choice | Rationale |
|----------|--------|-----------|
| HMM regime detector | Enhanced threshold (not full HMM) | Transparent, debuggable, no new deps. Add HMM later if thresholds insufficient. |
| SectorRotation data | Assume live ticks, fallback daily OHLCV | Verify Fyers sector index access. Daily OHLCV fallback is easy. |
| FeatureExpander cross-service | Direct import (not Celery RPC) | Pure numpy, QCLAW Q-Logic layer, safe to import anywhere. |
| New Python deps | None | Dropped hmmlearn. sklearn GaussianMixture available if needed later. |
| Wiring policy | Every feature wired end-to-end | No feature left blind — creation, call site, API exposure, health signal. |

## What's Already Done (Foundations)

- `RegimeDetector` (ATR/ADX, 5 regimes) — extend with Hurst + better thresholds
- `BacktestEngine` (event-driven) + `WalkForwardOptimizer` + `MonteCarloSimulator` — base for advanced engines
- `CircuitLimitCheck` — already reads `circuit_limit_pct` from metadata (just needs data population)
- `FeatureExpander` (220 features, pure numpy) — ready for ML backtest integration
- `InstrumentMetadataCache` — has `instrument_type` field, extend with circuit bands
- 20+ builtin strategies — targets for regime-aware parameter adjustment

---

## Phase 3: Intelligence (Weeks 1-3, ~18 days)

### Area 5: Regime Detection Enhancement (11 days)

#### 5.1 Hurst Exponent — Pure Function (1 day)

**File**: `packages/chetak-strategies/src/chetak_strategies/regime/hurst.py`

Pure function: `compute_hurst(prices: np.ndarray, max_lag: int = 20) → float`

R/S analysis algorithm:
1. For each lag k in [2, max_lag]: split series into k-length blocks
2. Per block: compute mean-adjusted cumulative deviate → range R, std S
3. Average R/S across blocks for each k
4. Fit log(R/S) vs log(k) → slope = H (Hurst exponent)

Interpretation:
- H > 0.5 → trending (momentum strategies favored)
- H < 0.5 → mean-reverting (reversion strategies favored)
- H ≈ 0.5 → random walk (reduce position sizing)

**Tests**: 4 (synthetic trending series → H>0.6, random walk → H≈0.5, mean-reverting → H<0.4, edge cases)

#### 5.2 Enhanced RegimeDetector (2 days)

**File**: Modify `packages/chetak-strategies/src/chetak_strategies/regime/detector.py`

Extend existing `RegimeDetector._classify()` with Hurst as 4th feature alongside ATR ratio, ADX, price-vs-MA. Improved classification logic:

```
if atr_ratio > crisis_threshold:     → CRISIS
elif H > 0.6 and price > MA:        → TRENDING_UP
elif H > 0.6 and price < MA:        → TRENDING_DOWN
elif atr_ratio > high_vol_threshold: → HIGH_VOL_RANGE
else:                                → LOW_VOL_RANGE
```

Add `regime_confidence: float` (0-1) based on how far features are from classification boundaries.

Also add: `get_hurst(symbol) → float` accessor for direct Hurst queries.

**Tests**: 5 (Hurst-driven classification, confidence scoring, backward compat with existing tests)

#### 5.3 SectorRotationDetector (4 days)

**File**: `packages/chetak-strategies/src/chetak_strategies/regime/sector_rotation.py`

8 NSE sector indices: NIFTY BANK, IT, PHARMA, AUTO, METAL, ENERGY, FMCG, REALTY.

Algorithm:
1. Track rolling 20-day returns per sector index
2. Compute relative strength = sector_return / nifty50_return
3. Compute momentum = current RS / RS_10_days_ago
4. Classify into 4 phases:
   - **Leading**: RS > 1 AND momentum > 1 (outperforming + accelerating)
   - **Weakening**: RS > 1 AND momentum < 1 (outperforming + decelerating)
   - **Lagging**: RS < 1 AND momentum < 1 (underperforming + decelerating)
   - **Improving**: RS < 1 AND momentum > 1 (underperforming + accelerating)

Interface: `on_tick(sector_symbol, price) → SectorPhase`
Query: `get_phase(sector) → SectorPhase`, `get_leading_sectors() → list[str]`

**Tests**: 4 (phase classification, multiple sectors, rotation cycle detection, missing data handling)

#### 5.4 RegimeStatePublisher (1 day)

**File**: `services/strategy-engine/src/services/regime_publisher.py`

Q-Adapter layer. Writes to Redis DB 2:
- `regime:state:{symbol}` → `{regime, confidence, hurst, timestamp}` (TTL 300s)
- `regime:sector:{sector}` → `{phase, relative_strength, momentum, timestamp}` (TTL 300s)

Published on regime change OR every 100 ticks (whichever first). Uses `RedisManager.get(2)`.

**Tests**: 2 (publish on change, TTL verification)

#### 5.5 Strategy↔Regime Mapping (3 days)

**File**: Modify `packages/chetak-strategies/src/chetak_strategies/base.py`
**File**: Modify select builtin strategies

Add to `BaseStrategy`:
```python
def adjust_for_regime(self, regime: MarketRegime, hurst: float) -> None:
    """Override in subclasses to adjust parameters by regime. Default: no-op."""
    pass
```

Implement in 3 key strategies:
- `ema_crossover`: TRENDING → shorter periods (faster signals), LOW_VOL → wider periods
- `rsi_reversal`: CRISIS → disable (skip signals), HIGH_VOL → tighter thresholds
- `momentum`: TRENDING_UP + H>0.6 → aggressive sizing, mean-reverting → reduce

**Call site**: `TickEvaluationService._evaluate_tick()` reads `regime:state:{symbol}` from Redis before calling `strategy.on_tick()`, calls `strategy.adjust_for_regime()`.

**Tests**: 5 (each strategy adjustment, no-op default, regime transition)

---

### Area 1 (remainder): Advanced Backtesting (7 days)

#### 1.1 VectorizedBacktestEngine (3 days)

**File**: `services/simulation/src/backtesting/vectorized_engine.py`

Same `BacktestConfig` input, same `BacktestResult` output.

Algorithm:
1. Load all candles into numpy arrays: `(N_timestamps, N_symbols, 5)` [OHLCV]
2. Compute indicator arrays vectorized (EMA, RSI, etc. as full-array operations)
3. Generate signal arrays: boolean masks for entry/exit conditions
4. Vectorized fill simulation: `fill_prices = close * (1 + slippage_bps/10000 * side_sign)`
5. Compute equity curve from cumulative PnL array
6. Calculate metrics from final arrays

**Limitation**: Only supports strategies expressible as indicator threshold rules. Complex strategies (multi-symbol, stateful) still use event-driven engine.

**Strategy compatibility**: Add `vectorizable: bool = False` attribute to `BaseStrategy`. Override to `True` in strategies that support it + implement `get_vectorized_signals(indicators: dict) → np.ndarray`.

**Tests**: 5 (simple strategy parity with event-driven, multi-symbol, performance benchmark, edge cases)

#### 1.2 PortfolioBacktestEngine (2 days)

**File**: `services/simulation/src/backtesting/portfolio_engine.py`

```python
@dataclass(frozen=True, slots=True)
class PortfolioBacktestConfig:
    strategies: list[BacktestConfig]
    total_capital: Decimal
    allocation: str  # "equal_weight" | "risk_parity" | "custom"
    custom_weights: dict[str, float] | None = None
    rebalance_frequency: str = "monthly"  # "daily" | "weekly" | "monthly"
```

Returns `PortfolioBacktestResult`:
- Per-strategy `BacktestResult`
- Portfolio aggregate metrics (combined equity curve, Sharpe, max DD)
- Correlation matrix (inter-strategy return correlations)
- Diversification ratio = sum(individual vols) / portfolio vol

Uses existing `BacktestEngine.run()` per strategy, then aggregates.

**Tests**: 5 (2-strategy portfolio, equal weight, risk parity, correlation matrix, rebalancing)

#### 1.3 StressTestEngine (2 days)

**File**: `services/simulation/src/backtesting/stress_test.py`

Two modes:

**Historical replay**:
```python
CRISIS_SCENARIOS = {
    "covid_crash": ("2020-03-01", "2020-03-31"),
    "demonetization": ("2016-11-08", "2016-12-31"),
    "ilfs_crisis": ("2018-09-01", "2018-10-31"),
    "budget_shock_2018": ("2018-02-01", "2018-02-10"),
}
```

**Synthetic shocks**:
- Price drop: multiply close by (1 - shock_pct) on shock_date, then normal
- Volatility spike: multiply (high - low) by vol_multiplier for N days
- Liquidity drain: reduce volume by drain_pct for N days

Returns `StressTestResult`: per-scenario max drawdown, recovery days, position-level P&L.

**Tests**: 5 (historical replay, synthetic drop, vol spike, multi-scenario, empty data)

---

## Phase 4: Market Coverage (Weeks 4-5, ~8 days)

### Area 6: Indian Market Enhancements (5 days)

#### 6.1 Per-Stock Circuit Band Classification (1.5 days)

**File**: `packages/chetak-risk-common/src/chetak_risk_common/circuit_bands.py`

Pure function module:
```python
def get_circuit_band_pct(
    symbol: str,
    is_fno: bool = False,
    is_asm: bool = False,
    market_cap_tier: str = "large",  # "large" | "mid" | "small" | "micro"
) -> float:
```

NSE rules:
- F&O securities: no circuit limit → `float('inf')`
- ASM/GSM securities: 2% or 5%
- Large-cap (Nifty 100): 20%
- Mid-cap: 10%
- Small-cap: 5%
- Micro-cap: 5%

**Wiring**: `RiskContextBuilder` (forge) calls `get_circuit_band_pct()` using data from `InstrumentMetadataCache`. Populates `metadata["circuit_limit_pct"]`. No change to `CircuitLimitCheck` itself.

**Tests**: 4 (F&O no limit, ASM 2%, large-cap 20%, small-cap 5%)

#### 6.2 MWCB Detection (1.5 days)

**File**: `services/strategy-engine/src/services/mwcb_monitor.py`

Monitors Nifty 50 index for 3-level Market-Wide Circuit Breaker:

| Level | Decline | Before 13:00 | 13:00-14:30 | After 14:30 |
|-------|---------|-------------|-------------|-------------|
| 1 | 10% | 45 min halt | 15 min halt | No halt |
| 2 | 15% | 1h45m halt | 45 min halt | Close |
| 3 | 20% | Close | Close | Close |

Interface:
```python
class MWCBMonitor:
    def set_opening_price(self, nifty_open: float) -> None: ...
    def on_tick(self, nifty_price: float, timestamp: datetime) -> MWCBState: ...

@dataclass(frozen=True)
class MWCBState:
    level: int  # 0=normal, 1/2/3
    is_halted: bool
    halt_until: datetime | None
    decline_pct: float
```

**Wiring**: `TickEvaluationService` feeds Nifty ticks to `MWCBMonitor`. On halt → pauses all strategies via existing `_pause_all()` mechanism (same as kill switch). Resumes when `halt_until` passed.

**Tests**: 4 (each MWCB level, time-of-day logic, resume after halt, no halt after 14:30 for L1)

#### 6.3 Pre-Open Auction Simulation (1 day)

**File**: `services/simulation/src/backtesting/preopen_sim.py`

Extends `BacktestEngine` with pre-open phase modeling:
- 9:00-9:15 IST: accumulate orders, no fills
- 9:15: calculate opening price = prev_close × (1 + gap_pct)
- `gap_pct` estimated from: daily OHLCV open vs prev close (historical gap distribution)
- First candle at 9:15 has wider spread (2× normal slippage)

**Config**: `BacktestConfig.simulate_preopen: bool = False` (opt-in, backward compatible)

**Tests**: 2 (gap-up scenario, gap-down scenario)

#### 6.4 Corporate Action Adjustments (1 day)

**File**: `services/simulation/src/backtesting/adjustments.py`

Pure functions:
```python
@dataclass(frozen=True)
class CorporateAction:
    action_type: str  # "split" | "bonus" | "dividend"
    date: date
    ratio: float  # split: 0.5 for 1:2, bonus: 2.0 for 1:1
    amount: float  # dividend: absolute amount per share

def adjust_prices(
    candles: list[dict],
    actions: list[CorporateAction],
) -> list[dict]:
    """Adjust OHLCV prices backward from each action date."""
```

Split: divide pre-split prices by ratio, multiply volume by ratio.
Bonus: divide pre-bonus prices by (1 + bonus_ratio).
Dividend: subtract dividend from pre-ex-date prices (approximate).

**Data source**: Manual `CorporateAction` list in backtest config for now.

**Tests**: 3 (split adjustment, bonus adjustment, dividend adjustment)

---

### Area 1 (final): Backtest-Live Parity (3 days)

#### 1.4 ParityTracker (2 days)

**File**: `services/simulation/src/parity/tracker.py`

**DB table** (add to `init.sql`):
```sql
CREATE TABLE IF NOT EXISTS analytics.parity_fills (
    id BIGSERIAL PRIMARY KEY,
    strategy_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    fill_price DECIMAL(18,4) NOT NULL,
    backtest_price DECIMAL(18,4),
    signal_timestamp TIMESTAMPTZ NOT NULL,
    fill_timestamp TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_parity_fills_strategy ON analytics.parity_fills(strategy_id, fill_timestamp);
```

**Recording**: Subscribe to `orders:fill` Redis channel (forge → parity tracker). Store fills.

**Replay**: `async def compute_parity(strategy_id, start, end) → ParityReport`:
1. Load live fills from DB
2. Run same strategy through `BacktestEngine` over same period
3. Match fills by timestamp proximity (±5s window)
4. Compute divergence metrics

**ParityReport**:
```python
@dataclass(frozen=True)
class ParityReport:
    signal_match_pct: float      # % of backtest signals matched by live
    fill_price_slippage_bps: float  # avg |live - backtest| fill price diff
    pnl_divergence_pct: float    # (live - backtest) / |backtest| PnL
    missed_trades: int           # backtest had, live didn't
    extra_trades: int            # live had, backtest didn't
    total_live_trades: int
    total_backtest_trades: int
```

**Tests**: 3 (exact match, slippage divergence, missed trades)

#### 1.5 ML Backtest Integration (1 day)

**File**: `services/simulation/src/parity/ml_backtest.py`

Connects `FeatureExpander` (direct import — pure numpy) to `BacktestEngine`:

```python
async def run_ml_backtest(
    strategy_name: str,
    symbols: list[str],
    start_date: date,
    end_date: date,
    model_type: str = "xgboost",
    train_pct: float = 0.8,
) -> MLBacktestResult:
```

Algorithm:
1. Load OHLCV → `FeatureExpander.expand()` → (N, 220) feature matrix
2. Create labels: next-bar return > 0 → 1, else 0
3. Train model on first `train_pct` of data
4. Predict on remaining — generate signal overrides
5. Run `BacktestEngine` with prediction-based signals
6. Return `MLBacktestResult` (backtest metrics + model accuracy + feature importance)

**Tests**: 2 (basic ML backtest run, feature importance output)

---

## Wiring Verification Matrix

> **Policy**: Every feature MUST have all 4 wiring points. No feature left blind.

| Feature | Creation Point | Call Site | API/Dashboard Exposure | Health Signal |
|---------|---------------|-----------|----------------------|---------------|
| **Hurst exponent** | `RegimeDetector.__init__()` | `_classify()` internal | `regime:state:{symbol}.hurst` Redis key | Hurst value in regime state JSON |
| **Enhanced RegimeDetector** | `TickEvaluationService.__init__()` (existing) | `_evaluate_tick()` (existing) | No change — already wired | `regime_confidence` added to state |
| **SectorRotationDetector** | `engine.py` startup | Fed Nifty sector ticks in `_evaluate_tick()` | `regime:sector:{sector}` Redis keys | `GET /api/v1/regime/sectors` new endpoint |
| **RegimeStatePublisher** | `engine.py` startup | Called by `_evaluate_tick()` after regime classification | Redis keys readable by any service | TTL expiry = stale detection |
| **Strategy↔regime mapping** | `BaseStrategy` subclasses | `TickEvaluationService._evaluate_tick()` before `on_tick()` | Strategy params visible in `/api/v1/strategies/{id}` | Log line: `"Regime adjustment: {strategy} → {regime}"` |
| **VectorizedBacktestEngine** | API route handler | `POST /api/v1/backtests` with `engine=vectorized` | Same backtest API | Execution time metric (should be 10-100× faster) |
| **PortfolioBacktestEngine** | API route handler | `POST /api/v1/backtests/portfolio` new endpoint | New API endpoint | Returns per-strategy + aggregate results |
| **StressTestEngine** | API route handler | `POST /api/v1/backtests/stress` new endpoint | New API endpoint | Returns per-scenario results |
| **Circuit band classification** | `RiskContextBuilder` (forge) | `submit_order()` guard chain via metadata | Existing `/api/v1/instruments` with circuit_band field | Log: `"Circuit band: {symbol} → {pct}%"` |
| **MWCB monitor** | `engine.py` startup | `_evaluate_tick()` with Nifty index tick | `GET /api/v1/market/mwcb-status` new endpoint | Prometheus: `engine_mwcb_level` gauge |
| **Pre-open auction sim** | `BacktestEngine.run()` (opt-in) | Config flag `simulate_preopen=True` | Backtest API config parameter | Result includes pre-open gap stats |
| **Corp action adjustments** | `BacktestEngine.run()` | Called before candle replay if actions provided | Backtest API config parameter | Adjusted vs raw price comparison in result |
| **ParityTracker** | Celery task or API handler | `POST /api/v1/parity/compute` + background recording | New API endpoint + parity dashboard | Prometheus: `parity_signal_match_pct` gauge |
| **ML backtest integration** | Celery task or API handler | `POST /api/v1/backtests/ml` new endpoint | New API endpoint | Returns model accuracy + backtest PnL |

### New API Endpoints (Phase 3+4)

| Method | Path | Service | Purpose |
|--------|------|---------|---------|
| GET | `/api/v1/regime/sectors` | forge (proxy) → brain | Current sector rotation phases |
| GET | `/api/v1/market/mwcb-status` | forge (proxy) → brain | Current MWCB level + halt state |
| POST | `/api/v1/backtests/portfolio` | forge (proxy) → arena | Multi-strategy portfolio backtest |
| POST | `/api/v1/backtests/stress` | forge (proxy) → arena | Stress test scenarios |
| POST | `/api/v1/backtests/ml` | forge (proxy) → arena | ML-integrated backtest |
| POST | `/api/v1/parity/compute` | forge (proxy) → arena | Compute backtest-live parity |
| GET | `/api/v1/parity/{strategy_id}` | forge | Get parity report for strategy |

### New Redis Keys (Phase 3+4)

| Key Pattern | DB | Writer | Reader | TTL |
|-------------|-----|--------|--------|-----|
| `regime:state:{symbol}` | 2 | RegimeStatePublisher (brain) | strategies, TickEvalService | 300s |
| `regime:sector:{sector}` | 2 | RegimeStatePublisher (brain) | strategies, API | 300s |
| `mwcb:state` | 2 | MWCBMonitor (brain) | kill switch, API | 60s |

### New DB Table (Phase 4)

| Table | Schema | Purpose |
|-------|--------|---------|
| `analytics.parity_fills` | analytics | Live fill recording for parity comparison |

---

## Execution Order

**Phase 3 (18 days)**:
1. Hurst exponent (pure function, no deps)
2. Enhanced RegimeDetector (extends existing, uses Hurst)
3. SectorRotationDetector (independent, pure math)
4. RegimeStatePublisher (needs detector, writes Redis)
5. Strategy↔regime mapping (needs publisher, modifies strategies)
6. VectorizedBacktestEngine (independent)
7. PortfolioBacktestEngine (uses existing BacktestEngine)
8. StressTestEngine (uses existing BacktestEngine)

**Phase 4 (8 days)**:
9. Per-stock circuit band classification (pure function)
10. MWCB detection (needs Nifty tick feed)
11. Pre-open auction simulation (extends BacktestEngine)
12. Corporate action adjustments (pure functions)
13. ParityTracker (needs DB table + BacktestEngine)
14. ML backtest integration (needs FeatureExpander + BacktestEngine)

**Wiring verification**: After each phase, verify ALL wiring points before marking complete.
