# Autonomous Quant Trading System - Complete Technical Design

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Transform Chetak from a manual trading platform into a fully autonomous, self-learning quant system that downloads historical data, trains ML models, backtests all strategies, selects optimal strategy-symbol pairs per market regime, paper trades with real-time visibility, learns from daily outcomes, and eventually trades real money (₹1,000 seed on Fyers) — with every component wired, tested, visible on UI, and cross-validated.

**Architecture:** 7-phase daily lifecycle. Triple barrier labeling for honest ML training. Meta-labeling gates every signal. Walk-forward validation prevents overfitting. Half-Kelly sizing for micro accounts. All decisions visible on UI dashboard with reasoning. No black boxes, no dormant stubs.

**Tech Stack:** Python 3.12 (FastAPI, Celery, asyncpg, xgboost, lightgbm, hmmlearn, optuna, scikit-learn, pandas-ta, quantstats, joblib), React 18 (TypeScript, shadcn/ui, recharts), TimescaleDB, Redis, Kafka.

**Design Principles:**
- QCLAW (Q-Logic layer has ZERO infra imports)
- SOLID (SRP per module, DIP via protocols)
- No staged "v2 later" — every component wired end-to-end
- Contract tests between every component boundary
- Every component: Input Contract → Processing → Output Contract → Cross-check → UI Visibility
- Prefer pre-built libraries over building from scratch (pandas-ta, hmmlearn, optuna, lightgbm, quantstats, vectorbt, joblib)
- Model serialization: XGBoost native JSON, sklearn/hmmlearn use joblib. Only loaded from own Redis DB 4.

---

## Section 1: Historical Data Pipeline (Task Group A)

### 1.1 Bulk Historical Downloader

**New file:** `services/worker/src/tasks/historical_bulk_download.py`

Downloads 6-12 months of 1m OHLCV data for all Nifty 200 symbols via Fyers broker REST API through scout's `/api/v1/historical` endpoint.

**Input contract:**
```python
@dataclass(frozen=True, slots=True)
class DownloadRequest:
    symbols: list[str]        # ["NSE:RELIANCE", "NSE:TCS", ...]
    start_date: date          # 6 months ago
    end_date: date            # yesterday
    interval: str = "1m"      # 1m | 5m | 15m | 1h | 1d
    broker: str = "fyers"
```

**Output contract:**
```python
@dataclass(frozen=True, slots=True)
class DownloadResult:
    symbol: str
    candles_inserted: int
    start_ts: datetime
    end_ts: datetime
    gaps_detected: int
    status: Literal["success", "partial", "failed"]
```

**Wiring points:**
- Celery task `worker.bulk_historical_download` in `celery_app.py` beat schedule at 22:00 IST (once, then daily incremental at existing 16:30 slot)
- Fetches via `httpx.AsyncClient` to `http://scout:8001/api/v1/historical` (existing endpoint in `services/feed-processor/src/health.py:98`)
- Inserts into `market_data.ohlcv_1m` via asyncpg `COPY` (same pattern as `HistoricalWriter`)
- Progress published to Redis DB 3 key `download:progress:{symbol}` (JSON: `{total, completed, status}`)
- Download log written to new `ml_features.download_log` DB table

**Fyers API constraints (from broker docs):**
- Max 100 days per request for 1m data
- Rate limit: 10 req/sec (use existing `BrokerRateLimiter` from chetak-analytics-common)
- Symbol format: `NSE:RELIANCE-EQ` (Fyers uses exchange:symbol-segment)
- Response: `{"candles": [[ts, o, h, l, c, v], ...]}` — array of arrays, NOT dicts
- Token valid ~24h, auto-refreshed by scout's `IdentityService`

**Chunking strategy:**
- Split date range into 90-day chunks
- Process symbols in batches of 10 (parallel within batch, sequential between batches)
- Use `asyncio.Semaphore(10)` to limit concurrent scout requests
- On 429/5xx: exponential backoff via `@async_retry()` decorator from chetak-config-common

**DB table (new):**
```sql
CREATE TABLE IF NOT EXISTS ml_features.download_log (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol TEXT NOT NULL,
    interval TEXT NOT NULL DEFAULT '1m',
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    candles_inserted INTEGER DEFAULT 0,
    gaps_detected INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',  -- pending|running|success|partial|failed
    error_message TEXT,
    started_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    UNIQUE(symbol, interval, start_date, end_date)
);
```

**Tests (4):**
1. `test_chunk_date_range` — 6-month range splits into 90-day chunks correctly
2. `test_download_inserts_candles` — mock scout response, verify asyncpg COPY called with correct data
3. `test_rate_limit_backoff` — 429 response triggers retry with backoff
4. `test_progress_published_to_redis` — verify Redis key updated during download

---

## Section 2: Enhanced Feature Engineering (Task Group B)

### 2.1 EnhancedFeatureEngineer (pandas-ta)

**New file:** `services/worker/src/ml/enhanced_features.py`

Replaces the existing 11-feature `IndicatorComputer` with a 42-feature pipeline using pandas-ta. The existing `OfflineFeatureEngineer` at `services/worker/src/ml/feature_engineering.py` is kept for backward compatibility but the new class is used for all new training.

**Input contract:**
```python
def compute(self, df: pd.DataFrame) -> pd.DataFrame:
    """
    Input: DataFrame with columns [open, high, low, close, volume, timestamp]
    Output: DataFrame with 42 feature columns, NaN rows dropped
    """
```

**42 features (6 categories):**

| Category | Features | pandas-ta function |
|----------|----------|--------------------|
| Momentum (8) | RSI_14, RSI_7, STOCH_K, STOCH_D, WILLR_14, CCI_20, MFI_14, ROC_10 | `ta.rsi()`, `ta.stoch()`, `ta.willr()`, `ta.cci()`, `ta.mfi()`, `ta.roc()` |
| Trend (8) | EMA_9_ratio, EMA_21_ratio, SMA_50_ratio, ADX_14, PLUS_DI, MINUS_DI, AROON_OSC, PSAR_direction | `ta.ema()`, `ta.adx()`, `ta.aroon()`, `ta.psar()` |
| Volatility (6) | BB_position, BB_width, ATR_14_pct, NATR_14, KC_position, DC_position | `ta.bbands()`, `ta.atr()`, `ta.natr()`, `ta.kc()`, `ta.donchian()` |
| Volume (6) | OBV_slope, VWAP_ratio, AD_slope, CMF_20, volume_ratio_20, volume_zscore | `ta.obv()`, `ta.vwap()`, `ta.ad()`, `ta.cmf()`, numpy |
| Microstructure (6) | spread_pct, tick_intensity, price_impact, kyle_lambda, amihud_illiq, realized_vol_20 | numpy (custom, no library needed) |
| Time (8) | minute_of_day, hour_sin, hour_cos, day_of_week_sin, day_of_week_cos, minutes_since_open, minutes_to_close, is_first_30min | numpy (pure math) |

**Training-serving parity:**
The `compute()` method is used in both batch training and live inference. For live inference, the brain's `TickEvaluationService._extract_features()` (line 347) must produce the SAME feature vector. This is achieved by:
1. Both import from `chetak_features.compute.FeatureComputer` (existing shared package)
2. The enhanced features are appended to the existing 11 features (backward compatible)
3. Live inference uses a rolling window of the last 50 ticks to compute pandas-ta indicators

**Wiring:**
- `services/worker/src/ml/enhanced_features.py` — new file, QCLAW Q-Logic (zero infra imports)
- Called by training pipeline in `services/worker/src/tasks/ml_tasks.py` (modify existing `train_model` task)
- Feature names stored in model metadata (Redis DB 4 key `ml:model:{symbol}:features`)

**Tests (4):**
1. `test_42_features_computed` — verify all 42 columns present
2. `test_nan_handling` — insufficient lookback produces NaN, dropped correctly
3. `test_parity_with_live` — batch compute matches live compute for same data
4. `test_empty_input` — empty DataFrame returns empty DataFrame

### 2.2 Triple Barrier Labeling

**New file:** `services/worker/src/ml/labeling.py`

Implements Lopez de Prado's triple barrier method for generating honest ML training labels.

**Input contract:**
```python
@dataclass(frozen=True, slots=True)
class BarrierConfig:
    profit_take_atr: float = 2.0   # Upper barrier: 2x ATR
    stop_loss_atr: float = 1.0     # Lower barrier: 1x ATR
    max_holding_bars: int = 60     # Time barrier: 60 minutes
    min_samples: int = 50          # Minimum candles for ATR calculation
```

**Output contract:**
```python
@dataclass(frozen=True, slots=True)
class Label:
    index: int                     # Candle index
    label: int                     # 1 (profit), 0 (loss), -1 (time-expired)
    barrier_hit: str               # "upper" | "lower" | "time"
    return_pct: float              # Actual return when barrier hit
    holding_bars: int              # How many bars until barrier hit
    volatility: float              # ATR at entry (for position sizing)
```

**Algorithm:**
```python
def label(closes: np.ndarray, highs: np.ndarray, lows: np.ndarray,
          atr: np.ndarray, config: BarrierConfig) -> list[Label]:
    labels = []
    for i in range(len(closes) - config.max_holding_bars):
        if np.isnan(atr[i]):
            continue
        entry = closes[i]
        upper = entry + config.profit_take_atr * atr[i]
        lower = entry - config.stop_loss_atr * atr[i]

        for j in range(1, config.max_holding_bars + 1):
            if highs[i + j] >= upper:
                labels.append(Label(i, 1, "upper", (upper - entry) / entry, j, atr[i]))
                break
            if lows[i + j] <= lower:
                labels.append(Label(i, 0, "lower", (lower - entry) / entry, j, atr[i]))
                break
        else:
            final_return = (closes[i + config.max_holding_bars] - entry) / entry
            labels.append(Label(i, 1 if final_return > 0 else 0, "time", final_return,
                               config.max_holding_bars, atr[i]))
    return labels
```

**DB table (new):**
```sql
CREATE TABLE IF NOT EXISTS ml_features.labels (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    label INTEGER NOT NULL,          -- 1=profit, 0=loss
    barrier_hit TEXT NOT NULL,        -- upper|lower|time
    return_pct DOUBLE PRECISION,
    holding_bars INTEGER,
    volatility DOUBLE PRECISION,
    config_json JSONB,               -- BarrierConfig used
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(symbol, timestamp)
);
```

**Tests (4):**
1. `test_upper_barrier_hit` — price rises above 2x ATR → label=1
2. `test_lower_barrier_hit` — price drops below 1x ATR → label=0
3. `test_time_barrier_hit` — no barrier hit within 60 bars → label based on final return
4. `test_volatility_adaptive` — high ATR produces wider barriers

---

## Section 3: ML Training Pipeline (Task Group C)

### 3.1 Training Orchestrator

**New file:** `services/worker/src/ml/training_pipeline.py`

Orchestrates the full training cycle: features → labels → train → validate → store.

**Input contract:**
```python
@dataclass(frozen=True, slots=True)
class TrainingConfig:
    symbol: str
    lookback_days: int = 180       # 6 months
    model_types: list[str] = ("lightgbm", "xgboost")
    n_folds: int = 5               # PurgedTimeSeriesCV folds
    purge_bars: int = 10           # Purge zone (prevent leakage)
    embargo_bars: int = 5          # Embargo zone after test fold
    optuna_trials: int = 50        # Hyperopt trials per model
    min_samples: int = 1000        # Minimum training samples
```

**Output contract:**
```python
@dataclass(frozen=True, slots=True)
class TrainingResult:
    symbol: str
    best_model_type: str
    best_params: dict
    cv_log_loss: float
    cv_brier_score: float
    cv_accuracy: float
    feature_importance: dict[str, float]
    train_samples: int
    test_samples: int
    training_time_sec: float
    model_version: str             # "v{date}_{symbol}_{model_type}"
```

**Pipeline flow:**
1. Load OHLCV from `market_data.ohlcv_1m` (asyncpg)
2. Compute 42 features via `EnhancedFeatureEngineer`
3. Compute triple barrier labels via `TripleBarrierLabeler`
4. For each model type:
   a. Run `BayesianHyperOptimizer.optimize()` (existing, currently dormant — wire it)
   b. Cross-validate with `PurgedTimeSeriesCV` (existing, currently dormant — wire it)
   c. Score with proper scoring rules (existing `scoring.py`)
5. Select best model by lowest log loss
6. Save model to Redis DB 4 (joblib for sklearn, native JSON for xgboost/lightgbm)
7. Save metadata + results to `ml_features.models` DB table
8. Publish training complete event to Kafka `strategy.signals` topic

**Wiring to existing code:**
- `BayesianHyperOptimizer` at `services/worker/src/ml/hyperopt.py` — FULLY BUILT but never called. Wire by calling `optimizer.optimize(X_train, y_train)` in step 4a
- `PurgedTimeSeriesCV` at `services/worker/src/ml/purged_cv.py` — FULLY BUILT but never called. Wire as CV splitter for model evaluation
- `scoring.py` at `services/worker/src/ml/scoring.py` — FULLY BUILT. Wire `compute_all_scores(y_true, y_proba)` in step 4c
- `ModelTrainerRegistry` at `services/worker/src/ml/model_registry.py` — FULLY BUILT. Wire `get_trainer(model_type)` in step 4a
- `_select_best_model` at `services/worker/src/tasks/ml_tasks.py` — PARTIALLY BUILT. Enhance to use hyperopt results

**Model storage (Redis DB 4):**
```
ml:model:{symbol}:champion       → serialized model bytes (joblib/JSON)
ml:model:{symbol}:champion:meta  → {"model_type", "version", "cv_log_loss", "features", "trained_at"}
ml:model:{symbol}:challenger     → serialized model bytes (for A/B testing)
```

**DB table (new):**
```sql
CREATE TABLE IF NOT EXISTS ml_features.models (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol TEXT NOT NULL,
    model_type TEXT NOT NULL,
    model_version TEXT NOT NULL UNIQUE,
    cv_log_loss DOUBLE PRECISION,
    cv_brier_score DOUBLE PRECISION,
    cv_accuracy DOUBLE PRECISION,
    feature_importance JSONB,
    hyperparams JSONB,
    train_samples INTEGER,
    train_start TIMESTAMPTZ,
    train_end TIMESTAMPTZ,
    training_time_sec DOUBLE PRECISION,
    status TEXT DEFAULT 'active',    -- active|retired|failed
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

**Tests (6):**
1. `test_full_pipeline_end_to_end` — mock DB data, verify model saved to Redis
2. `test_min_samples_guard` — fewer than 1000 samples → skip training, log warning
3. `test_hyperopt_wired` — verify `BayesianHyperOptimizer.optimize()` actually called
4. `test_purged_cv_wired` — verify `PurgedTimeSeriesCV.split()` used (not random splits)
5. `test_best_model_selected_by_log_loss` — model with lowest log loss wins
6. `test_model_serialization_roundtrip` — save → load → predict produces same output

---

## Section 4: Walk-Forward Validation (Task Group D)

### 4.1 Walk-Forward Engine

**New file:** `services/worker/src/ml/walk_forward.py`

Rolling train/test windows for honest out-of-sample validation.

**Input contract:**
```python
@dataclass(frozen=True, slots=True)
class WalkForwardConfig:
    train_window_days: int = 120    # 4 months training
    test_window_days: int = 20      # ~1 month testing
    step_days: int = 20             # Advance by 1 month
    min_train_samples: int = 1000
    retrain_on_each_step: bool = True
```

**Output contract:**
```python
@dataclass(frozen=True, slots=True)
class WalkForwardResult:
    symbol: str
    windows: list[WindowResult]     # One per step
    aggregate_sharpe: float
    aggregate_accuracy: float
    aggregate_profit_factor: float
    is_viable: bool                 # Sharpe > 0.3 across all windows

@dataclass(frozen=True, slots=True)
class WindowResult:
    train_start: date
    train_end: date
    test_start: date
    test_end: date
    accuracy: float
    sharpe: float
    profit_factor: float
    max_drawdown_pct: float
    trades: int
    model_version: str
```

**Algorithm:**
```
For each window:
  1. Train model on [train_start, train_end]
  2. Generate predictions on [test_start, test_end]
  3. Simulate trades using predictions (existing backtest engine in arena)
  4. Compute metrics (Sharpe, PF, accuracy)
  5. Store results
Aggregate: mean Sharpe across all windows
Viable if: aggregate Sharpe > 0.3 AND no window has Sharpe < -0.5
```

**Wiring:**
- Uses `TrainingPipeline` for model training per window
- Uses existing `market_data.ohlcv_1m` for test data
- Results stored in existing `public.walk_forward_results` table (already in init.sql)
- Celery task `worker.walk_forward_validate` scheduled after training completes

**Tests (4):**
1. `test_window_generation` — 6 months data → correct number of windows
2. `test_viable_detection` — good strategy passes, bad strategy fails
3. `test_no_lookahead` — test window strictly after train window
4. `test_aggregate_metrics` — mean Sharpe computed correctly

---

## Section 5: HMM Regime Detection (Task Group E)

### 5.1 HMM Regime Model

**New file:** `services/worker/src/ml/hmm_regime.py`

Replaces hardcoded threshold-based regime detection with a proper Hidden Markov Model.

**Input contract:**
```python
def train_hmm(returns: np.ndarray, volatilities: np.ndarray,
              n_states: int = 4) -> HMMRegimeModel:
    """
    Input: daily returns + rolling 20-day volatility
    Output: trained GaussianHMM with 4 states
    """
```

**Output contract:**
```python
@dataclass(frozen=True, slots=True)
class RegimeState:
    state_id: int                   # 0-3
    label: str                      # "low_vol" | "trending" | "high_vol" | "crisis"
    probability: float              # P(state | observations)
    transition_probs: list[float]   # P(next_state | current_state)
```

**4 regimes (mapped by volatility ordering after training):**
- State with lowest mean volatility → `low_vol` (NORMAL in existing system)
- State with moderate vol + positive returns → `trending` (TRENDING)
- State with high vol → `high_vol` (HIGH_VOL)
- State with highest vol + negative returns → `crisis` (CRISIS)

**Wiring to existing RegimeDetector:**
- Current `RegimeDetector` at `packages/chetak-strategies/src/chetak_strategies/regime/detector.py` uses simple threshold-based detection
- HMM model loaded at brain startup from Redis DB 4 key `ml:regime:hmm_model`
- `RegimeDetector.detect()` enhanced with HMM path: if model available, use `model.predict_proba(observation)` instead of thresholds
- Fallback: if no HMM model, use existing threshold logic (graceful degradation)
- HMM trained nightly by worker at 22:00 IST using last 6 months of daily data

**Dependencies:** `hmmlearn>=0.3.0` (already in strategy-engine requirements, add to worker requirements-ml.txt)

**Tests (4):**
1. `test_hmm_4_states` — trained model has 4 states
2. `test_state_label_mapping` — states correctly mapped by volatility ordering
3. `test_predict_returns_probabilities` — output includes transition probabilities
4. `test_fallback_on_missing_model` — RegimeDetector works without HMM

---

## Section 6: Meta-Labeling (Task Group F)

### 6.1 MetaLabeler

**New file:** `services/strategy-engine/src/ml/meta_labeler.py`

Secondary ML model that gates primary strategy signals. "Should I trade this signal?"

**Input contract:**
```python
@dataclass(frozen=True, slots=True)
class MetaLabelInput:
    signal: Signal                  # From strategy.on_tick()
    features: np.ndarray            # 42-feature vector from tick
    regime: str                     # Current market regime
    strategy_win_rate: float        # Rolling 50-trade win rate
    volatility: float               # Current ATR%
    time_features: dict             # minutes_since_open, etc.
```

**Output contract:**
```python
@dataclass(frozen=True, slots=True)
class MetaLabelResult:
    should_trade: bool              # Gate decision
    confidence: float               # P(profitable) from meta model
    reasoning: str                  # Human-readable explanation
    model_version: str
```

**CRITICAL wiring point — `tick_evaluation.py` line 329:**
```python
# CURRENT CODE (line 322-330):
signal = strategy.on_tick(tick)
# ...
if signal is not None:
    await self._signal_service.handle_signal(signal, sid, ml_penalty=ml_penalty)

# NEW CODE — insert between signal generation and handling:
signal = strategy.on_tick(tick)
# ...
if signal is not None:
    # Meta-labeling gate
    if self._meta_labeler is not None:
        meta_result = self._meta_labeler.evaluate(
            signal=signal,
            features=feature_vec,
            regime=current_regime,
            strategy_win_rate=self._perf_tracker.get_regime_win_rate(sid, current_regime),
            volatility=indicators.get("atr_14_pct", 0.0),
        )
        if not meta_result.should_trade:
            continue  # Skip this signal
        ml_penalty *= meta_result.confidence  # Adjust sizing by meta confidence
    await self._signal_service.handle_signal(signal, sid, ml_penalty=ml_penalty)
```

**Model loading:**
- At engine startup (`main.py`, after model_server init): load meta model from Redis DB 4
- At pre-market (`daily_orchestrator.py:_pre_market()`): reload latest meta model
- Model key: `ml:meta:{strategy_type}:model` (one meta model per strategy TYPE, not per instance)

**Training (in worker):**
- Labels: actual trade outcomes from `trade_journal` table
- Features: same 42 features + signal confidence + regime + strategy win rate
- Trained nightly alongside primary models
- Minimum 200 trades before meta model activates (until then, all signals pass through)

**DI wiring in engine.py (after line 252):**
```python
from .ml.meta_labeler import MetaLabeler
self._meta_labeler = MetaLabeler(
    redis_manager=self._redis_manager,
    redis_db=config.redis_ml_db,
)
```

**DI wiring in tick_evaluation.py constructor (after `daily_ohlc_provider`):**
```python
self._meta_labeler = meta_labeler  # Optional[MetaLabeler]
```

**Tests (6):**
1. `test_meta_gates_low_confidence` — confidence < 0.5 → should_trade=False
2. `test_meta_passes_high_confidence` — confidence > 0.7 → should_trade=True
3. `test_meta_adjusts_ml_penalty` — confidence 0.8 → ml_penalty reduced to 0.8
4. `test_meta_disabled_when_no_model` — None model → all signals pass through
5. `test_meta_minimum_trades_guard` — fewer than 200 trades → passthrough
6. `test_meta_per_strategy_type` — different models for ema_crossover vs bollinger_breakout

---

## Section 7: Micro Position Sizer (Task Group G)

### 7.1 MicroPositionSizer

**New file:** `services/strategy-engine/src/positions/micro_sizer.py`

Half-Kelly position sizing for ₹1,000 micro accounts with 5x intraday leverage.

**Input contract:**
```python
@dataclass(frozen=True, slots=True)
class SizingInput:
    capital: float                  # Available capital (₹1,000 initially)
    leverage: float = 5.0           # MIS intraday leverage
    win_rate: float                 # From performance tracker
    avg_win: float                  # Average winning trade return
    avg_loss: float                 # Average losing trade return
    meta_confidence: float          # From MetaLabeler
    current_positions: int          # Open position count
    max_positions: int = 2          # Max concurrent for micro account
    price: float                    # Current stock price
    lot_size: int = 1               # Equity lot size (always 1)
```

**Output contract:**
```python
@dataclass(frozen=True, slots=True)
class SizingResult:
    quantity: int                   # Shares to buy/sell
    capital_allocated: float        # ₹ allocated to this trade
    kelly_fraction: float           # Raw Kelly fraction
    half_kelly: float               # Halved for safety
    risk_per_trade: float           # ₹ at risk (stop loss distance × quantity)
    reasoning: str                  # "Half-Kelly=0.12, meta_conf=0.85, qty=2"
```

**Algorithm:**
```python
def size(self, input: SizingInput) -> SizingResult:
    # Kelly criterion: f* = (p * b - q) / b
    # where p=win_rate, q=1-p, b=avg_win/avg_loss
    if input.avg_loss == 0 or input.win_rate < 0.01:
        return SizingResult(quantity=0, ...)

    b = abs(input.avg_win / input.avg_loss)
    p = input.win_rate
    q = 1.0 - p
    kelly = (p * b - q) / b
    half_kelly = max(0.0, kelly / 2.0)  # Half-Kelly for safety

    # Scale by meta confidence
    fraction = half_kelly * input.meta_confidence

    # Capital allocation with leverage
    effective_capital = input.capital * input.leverage
    per_position_cap = effective_capital / input.max_positions
    allocated = per_position_cap * fraction

    # Convert to shares
    quantity = max(1, int(allocated / input.price))

    # Cap: never risk more than 2% of capital per trade
    max_risk = input.capital * 0.02
    if input.price * quantity > max_risk * 10:  # rough 10:1 risk:reward
        quantity = max(1, int(max_risk * 10 / input.price))

    return SizingResult(quantity=quantity, capital_allocated=input.price * quantity,
                        kelly_fraction=kelly, half_kelly=half_kelly, ...)
```

**Wiring to existing AdaptiveSizer:**
- Current `AdaptiveSizer` at `services/strategy-engine/src/positions/adaptive_sizer.py` adjusts quantity by combined ML/regime/correlation penalty
- `MicroPositionSizer` replaces the base quantity calculation (currently hardcoded from strategy config `risk_budget`)
- Insert BEFORE `AdaptiveSizer` in signal pipeline: `MicroSizer.size()` → base qty → `AdaptiveSizer` applies penalties

**Fyers cost model (intraday non-F&O, from broker docs):**
- Brokerage: 0.03% OR ₹20, whichever is LOWER (for ₹1,000 trades = ₹0.30/order)
- STT: 0.025% sell side only
- Exchange: 0.00325% (NSE)
- GST: 18% on brokerage
- SEBI: ₹10 per crore
- **Round-trip cost for ₹1,000 trade: ~₹1.06 (0.11%)**
- **Minimum profitable trade: 0.11% return after costs**

**Tests (4):**
1. `test_half_kelly_sizing` — win_rate=0.6, avg_win=2%, avg_loss=1% → correct fraction
2. `test_zero_quantity_on_low_edge` — win_rate < 0.5 with b=1 → quantity=0
3. `test_max_risk_cap` — never allocates more than 2% capital at risk
4. `test_leverage_applied` — ₹1,000 capital × 5x leverage = ₹5,000 effective

---

## Section 8: Self-Learning Feedback Loop (Task Group H)

### 8.1 DailyLearner

**New file:** `services/worker/src/ml/daily_learner.py`

Post-market analysis: compares predictions vs actuals, computes model accuracy, triggers retraining if performance degrades.

**Input contract:**
```python
@dataclass(frozen=True, slots=True)
class DailyLearningInput:
    date: date
    trades: list[TradeOutcome]      # From trade_journal
    predictions: list[Prediction]    # Meta-labeler predictions for the day
    regime_states: list[RegimeSnapshot]  # Regime timeline for the day
```

**Output contract:**
```python
@dataclass(frozen=True, slots=True)
class LearningResult:
    date: date
    accuracy: float                 # Prediction accuracy
    profit_factor: float            # Gross profit / gross loss
    sharpe_estimate: float          # Annualized from daily return
    model_degraded: bool            # True if accuracy < threshold
    retrain_triggered: bool         # True if retraining was kicked off
    insights: list[str]             # ["RSI signals underperformed in high_vol regime", ...]
    next_day_adjustments: dict      # {"reduce_exposure_high_vol": True, ...}
```

**Algorithm:**
1. Load today's trades from `trade_journal` table
2. Load today's meta-labeler predictions from Redis
3. Compare: for each prediction, did the actual outcome match?
4. Compute accuracy, profit factor, Sharpe
5. If accuracy < 45% for 3 consecutive days → trigger retraining
6. Generate insights (which regime × strategy combos underperformed)
7. Store results in `ml_features.learning_log` table
8. Publish adjustments to Redis for next-day use

**DB table (new):**
```sql
CREATE TABLE IF NOT EXISTS ml_features.learning_log (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date DATE NOT NULL UNIQUE,
    accuracy DOUBLE PRECISION,
    profit_factor DOUBLE PRECISION,
    sharpe_estimate DOUBLE PRECISION,
    total_trades INTEGER,
    winning_trades INTEGER,
    model_degraded BOOLEAN DEFAULT FALSE,
    retrain_triggered BOOLEAN DEFAULT FALSE,
    insights JSONB,
    adjustments JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

**Celery wiring:**
- Task `worker.daily_learning` at 17:00 IST (after auto_backtest at 17:00, before autopilot at 17:30)
- Actually: move to 16:45 to not conflict with auto_backtest

**Tests (4):**
1. `test_accuracy_computed` — 7 correct out of 10 → 0.7
2. `test_degradation_detection` — 3 days < 45% → model_degraded=True
3. `test_retrain_triggered` — degraded model kicks off Celery retraining task
4. `test_insights_generated` — identifies underperforming regime×strategy pairs

---

## Section 9: Real Money Module (Task Group I)

### 9.1 RealMoneyGuard

**New file:** `services/strategy-engine/src/risk/real_money_guard.py`

Safety layer for real money trading with ₹1,000 seed.

**Rules (all must pass):**
1. **Minimum paper track record**: 20 profitable paper days in last 30
2. **Walk-forward viability**: aggregate Sharpe > 0.5 across all windows
3. **Daily loss limit**: ₹50 (5% of capital) — triggers kill switch
4. **Position limit**: Max 2 concurrent positions
5. **Symbol whitelist**: Only F&O-eligible NSE equities (from instruments table)
6. **Market hours only**: 09:20-15:10 IST (5 min buffer on each side)
7. **Meta confidence floor**: > 0.7 for real money (vs 0.5 for paper)
8. **Cost check**: Expected return > 0.15% (covers 0.11% round-trip + buffer)

**Wiring:**
- Runs BEFORE `PreTradeValidator` in the existing risk chain
- Config via Redis DB 2 key `engine:real_money:config` (JSON: `{enabled, capital, max_daily_loss, ...}`)
- Disabled by default — must be explicitly enabled via API endpoint

**Tests (4):**
1. `test_blocks_without_paper_track_record` — fewer than 20 profitable days → rejected
2. `test_daily_loss_triggers_kill` — cumulative loss > ₹50 → kill switch activated
3. `test_cost_check` — expected return 0.08% → rejected (< 0.15% threshold)
4. `test_real_money_disabled_by_default` — guard is no-op until explicitly enabled

---

## Section 10: UI Dashboard (Task Group J)

### 10.1 Four New Pages

Based on the reference mockup at `C:\Users\shash\Downloads\chetak-visor.jsx`.

**Page 1: Training Dashboard** (`/training`)
- Historical download progress bars (per symbol, from Redis `download:progress:*`)
- Feature engineering status (42 features × N symbols)
- Model training progress (hyperopt trials, CV folds)
- Walk-forward results table (Sharpe, PF, accuracy per window)
- Model comparison chart (log loss by model type)

**Page 2: Battle Plan** (`/battle-plan`)
- Today's regime state (HMM probabilities, transition matrix heatmap)
- Strategy allocation donut (from autopilot, which strategy×symbol is active)
- Meta-labeler confidence distribution (histogram)
- Position sizing breakdown (Kelly fraction, leverage, allocated capital)
- Expected vs actual P&L comparison

**Page 3: Report Card** (`/report-card`)
- Daily P&L curve (from trade_journal + learning_log)
- Prediction accuracy timeline (rolling 20-day)
- Strategy-level performance table (win rate, Sharpe, PF per strategy)
- Regime performance heatmap (5 regimes × 19 strategies, color = Sharpe)
- DrawdownPeriod chart

**Page 4: Learning Log** (`/learning-log`)
- Daily learning results (from `ml_features.learning_log`)
- Insight cards (which strategy underperformed and why)
- Model version history (retrain events, accuracy before/after)
- Self-correction timeline (what the system changed and outcome)

**Backend API endpoints (6 new, all in `services/backend/src/api/v1/endpoints/autonomous.py`):**

```python
GET /api/v1/autonomous/training-status    → download + training progress
GET /api/v1/autonomous/battle-plan        → regime + allocation + meta stats
GET /api/v1/autonomous/report-card        → daily P&L + accuracy + strategy perf
GET /api/v1/autonomous/learning-log       → learning results + insights + corrections
GET /api/v1/autonomous/models             → model registry (versions, metrics)
POST /api/v1/autonomous/real-money/toggle → enable/disable real money trading
```

**Frontend files (4 new pages + 1 shared component):**
- `services/frontend/src/pages/TrainingDashboard.tsx`
- `services/frontend/src/pages/BattlePlan.tsx`
- `services/frontend/src/pages/ReportCard.tsx`
- `services/frontend/src/pages/LearningLog.tsx`
- `services/frontend/src/components/autonomous/` (shared widgets)

**Tests:**
- Backend: 6 endpoint tests (mock DB, verify response shapes)
- Frontend: 4 page render tests + 4 data-fetching tests

---

## Section 11: Contract Tests (Task Group K)

### 11.1 Component Boundary Contracts

Every component boundary gets a contract test verifying type shapes match.

**Contract pairs:**
1. `EnhancedFeatureEngineer.compute()` output shape == `MetaLabeler` input shape
2. `TripleBarrierLabeler.label()` output == `TrainingPipeline` expected labels
3. `TrainingPipeline` model output == `ModelServer.predict()` input format
4. `WalkForwardEngine` window dates == no overlap with training dates
5. `HMMRegimeModel.predict()` output == `RegimeDetector.detect()` return type
6. `MetaLabeler.evaluate()` output == `TickEvaluationService` expected type
7. `MicroPositionSizer.size()` output == `AdaptiveSizer` expected input
8. `DailyLearner` trade outcomes == `TradeJournal` output format
9. Backend API response shapes == Frontend TypeScript interfaces
10. Redis key formats consistent between writer (worker) and reader (brain)

**Tests (10, in `tests/contract/test_autonomous_contracts.py`):**

---

## Section 12: Docker & Dependencies (Task Group L)

### 12.1 New Dependencies

**`services/worker/requirements-ml.txt` (add):**
```
pandas-ta>=0.3.14b1
hmmlearn>=0.3.0
quantstats>=0.0.62
vectorbt>=0.26.0
joblib>=1.3.0
```

**`infrastructure/docker/Dockerfile.deps-base` (no change needed):**
Worker ML deps go in guru container only via `requirements-ml.txt`, NOT in deps-base.

### 12.2 DB Migration

**`infrastructure/timescaledb/init.sql` additions (4 new tables):**
- `ml_features.download_log`
- `ml_features.labels`
- `ml_features.models`
- `ml_features.learning_log`

Note: `walk_forward_results` already exists in init.sql.

---

## Section 13: Architecture Flow Diagrams

### 13.1 Daily Lifecycle (7 Phases)

```
22:00 [OVERNIGHT]
  ├── Bulk historical download (worker)
  ├── ML training pipeline (worker/guru)
  ├── Walk-forward validation (worker)
  └── HMM regime training (worker)

06:00 [PRE-MARKET]
  ├── Load trained models into brain (Redis DB 4 → memory)
  ├── HMM regime prediction for today
  ├── Strategy allocation (StrategyAllocator + meta confidence)
  └── Warm up indicators with recent data

09:15 [MARKET OPEN]
  ├── Tick evaluation loop (existing)
  ├── Meta-labeling gates every signal (NEW)
  ├── Micro position sizing (NEW)
  └── Paper + real money execution

15:15 [EOD]
  ├── Square off all positions
  └── Record daily PnL

15:30 [POST-MARKET]
  ├── Flush trade journal
  └── Save performance store

16:45 [LEARNING]
  ├── Daily learner: compare predictions vs actuals
  ├── Generate insights
  └── Trigger retraining if degraded

17:30 [AUTOPILOT]
  ├── Run auto-backtest
  ├── Strategy allocation for tomorrow
  └── Update strategy configs in DB
```

### 13.2 Signal Flow (Enhanced)

```
Tick → SharedIndicators → RegimeDetector(HMM) → AnomalyDetector
  → Strategy.on_tick() → Signal
  → MetaLabeler.evaluate() → {should_trade, confidence}  [NEW]
  → MicroPositionSizer.size() → quantity  [NEW]
  → AdaptiveSizer (penalties) → final_quantity
  → PreTradeValidator → RealMoneyGuard  [NEW]
  → OrderPublisher → OMS
```

---

## Section 14: Library Map

| Library | Version | Used For | Service |
|---------|---------|----------|---------|
| pandas-ta | >=0.3.14b1 | 42-feature computation | worker (guru) |
| hmmlearn | >=0.3.0 | HMM regime detection | worker + brain |
| optuna | >=3.6.0 | Bayesian hyperopt (EXISTING, dormant) | worker |
| lightgbm | >=4.0.0 | Gradient boosting (EXISTING) | worker + brain |
| xgboost | >=2.0.0 | Gradient boosting (EXISTING) | worker + brain |
| quantstats | >=0.0.62 | Performance analytics | worker |
| vectorbt | >=0.26.0 | Vectorized backtesting | worker |
| joblib | >=1.3.0 | Model serialization | worker + brain |
| scikit-learn | >=1.5.0 | ML utilities (EXISTING) | worker + brain |

---

## Section 15: Failure Modes & Graceful Degradation

| Component | Failure Mode | Degradation |
|-----------|-------------|-------------|
| Historical download | Scout unreachable | Use existing DB data, log warning |
| Feature engineering | pandas-ta import error | Fall back to existing 11 features |
| ML training | Insufficient samples | Skip symbol, use previous model |
| HMM regime | Training fails | Use threshold-based detection (existing) |
| Meta-labeler | No model available | Passthrough (all signals accepted) |
| Walk-forward | Single window fails | Exclude from aggregate, continue |
| Position sizer | Zero edge detected | Quantity = 0 (no trade) |
| Daily learner | DB read fails | Skip learning, use yesterday's model |
| Real money guard | Any check fails | Block trade (fail-closed) |

---

## Section 16: Task Breakdown Summary

| Group | Name | New Files | Modified Files | New Tests |
|-------|------|-----------|----------------|-----------|
| A | Historical Data Pipeline | 1 | 2 | 4 |
| B | Enhanced Features + Labels | 2 | 1 | 8 |
| C | ML Training Pipeline | 1 | 2 | 6 |
| D | Walk-Forward Validation | 1 | 1 | 4 |
| E | HMM Regime Detection | 1 | 2 | 4 |
| F | Meta-Labeling | 1 | 3 | 6 |
| G | Micro Position Sizer | 1 | 2 | 4 |
| H | Self-Learning | 1 | 1 | 4 |
| I | Real Money Guard | 1 | 1 | 4 |
| J | UI Dashboard | 9 | 3 | 14 |
| K | Contract Tests | 1 | 0 | 10 |
| L | Docker & DB | 0 | 3 | 0 |
| **Total** | | **20** | **21** | **68** |

**Dependency order:**
```
A → B → C → {D, E, F} (parallel) → G → H → I → K → L
J runs parallel with C through I
```

**Expected test total after completion:** 2,225 + 68 = 2,293

---

## Agent Implementation Notes

### Critical Wiring Points (Exact Line Numbers)

1. **engine.py:252** — After `_rectifier`, before Application Services section. Insert `MetaLabeler` and `MicroPositionSizer` instantiation.
2. **engine.py:173-176** — DI registry. Add `"meta_labeler": self._meta_labeler`.
3. **tick_evaluation.py:322-330** — Signal interception point. Meta-labeling gate inserts between `strategy.on_tick()` and `handle_signal()`.
4. **tick_evaluation.py:70** — Constructor. Accept `meta_labeler=None` parameter.
5. **daily_orchestrator.py:~294** — `_pre_market()` step 8 area. Load ML models from Redis.
6. **daily_orchestrator.py:~622** — `_overnight()`. Trigger training pipeline via Celery.
7. **celery_app.py:216** — After existing ML training beat entry. Add bulk download + daily learning tasks.
8. **main.py:207** — After warmup. Load meta model at startup (for mid-day restarts).
9. **signal_service.py:~142** — Regime affinity pipeline. MicroPositionSizer overrides base quantity.
10. **init.sql:~600** — After existing `ml_features` schema. Add 4 new tables.
11. **worker/tasks/__init__.py** — Add new task module imports for autodiscovery.
12. **worker/requirements-ml.txt** — Add pandas-ta, hmmlearn, quantstats, vectorbt.
13. **backend/api/v1/router.py:~59** — Add autonomous router with 6 endpoints.
14. **frontend/src/App.tsx** — Add 4 new route entries with lazy loading.
15. **services/strategy-engine/src/services/tick_evaluation.py:283** — `TickEvaluationService` constructor receives `meta_labeler` from engine.

### Type Contracts Between Services

- **Worker → Brain (via Redis DB 4):** Model bytes (joblib serialized), metadata JSON with feature names list
- **Brain → Worker (via Redis DB 2):** Trade outcomes in `trade_journal` table format
- **Worker → DB:** All timestamps as `TIMESTAMPTZ` (asyncpg handles timezone)
- **Backend → Frontend:** JSON with camelCase keys (FastAPI's `response_model` with `alias_generator`)
- **MetaLabeler input:** `Signal` (from chetak_models) + `np.ndarray` (feature vector) + `str` (regime)
- **MicroPositionSizer input:** `float` capital + performance stats from `PerformanceTracker`

### Test Patterns (Follow Existing Convention)

- **Worker tests:** Use `conftest.py` Celery stubbing pattern (fake task decorator, asyncpg pool mock)
- **Brain tests:** Use `TickEvaluationService` constructor with 16+ kwargs, MagicMock for deps
- **Contract tests:** In `tests/contract/` directory at repo root, test type shapes across boundaries
- **Mock pattern for Redis:** `MagicMock(spec=RedisManager)` with `get()` returning `AsyncMock`
- **Mock pattern for asyncpg:** `pool = MagicMock()`, `pool.acquire.return_value = _make_async_cm(conn)`
