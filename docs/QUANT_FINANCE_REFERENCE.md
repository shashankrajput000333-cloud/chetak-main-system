# Chetak Quant Finance Reference

> Mathematical models, formulas, thresholds, and their code locations.
>
> **Audience:** Claude agents + human developers. For system-level composition, see `SYSTEM_PRINCIPLES.md`.

---

## 1. Position Sizing

### 1.1 Half-Kelly Criterion

**Location:** `strategy-engine/src/positions/adaptive_sizer.py:124-135`

```
Full Kelly:  f* = (p × b - q) / b
Half Kelly:  f  = f* / 2

Where:
  p = win_rate (historical fraction of winning trades)
  q = 1 - p (loss rate)
  b = avg_win / avg_loss (payoff ratio)
```

**Why half-Kelly:** Full Kelly maximizes long-run growth but has ~50% drawdowns. Half-Kelly sacrifices ~25% of growth for ~75% less drawdown. Standard practice in quant finance.

**Edge case:** If `avg_loss = 0` (no losing trades yet), Kelly is undefined. Returns scale = 1.0 (full size). This is conservative because it only happens with very few trades.

### 1.2 Volatility-Inverse Sizing

**Location:** `strategy-engine/src/positions/adaptive_sizer.py:137-150`

```
vol_scale = min(1.0, target_risk_pct / atr_pct)

Where:
  target_risk_pct = 2.0% (configurable)
  atr_pct = ATR / price × 100 (14-period ATR as % of price)
```

**Intuition:** If a stock moves 4% per day (high ATR), and your target risk is 2%, you take a half-sized position: `2% / 4% = 0.5`. If a stock moves 1% per day, you take a double-sized position (capped at 1.0): `2% / 1% = 2.0 → capped to 1.0`.

**Default ATR:** If ATR is missing (warmup period), uses `2% × price` as default → vol_scale = 1.0 (no adjustment).

### 1.3 Drawdown Brake

**Location:** `strategy-engine/src/positions/adaptive_sizer.py:152-170`

```
if drawdown_pct < 2.0%:
    dd_scale = 1.0  (no braking)
elif drawdown_pct >= max_drawdown_limit (10%):
    dd_scale = 0.1  (10% of normal size)
else:
    dd_scale = 1.0 - 0.9 × (drawdown_pct - 2.0) / (10.0 - 2.0)
    # Linear ramp from 1.0 to 0.1
```

**Design:** The 2% threshold avoids noise-induced braking. Normal intraday fluctuations (1-2%) don't trigger reduction. Aggressive braking only kicks in during sustained drawdowns.

### 1.4 Final Sizing Formula

```python
combined = min(kelly_scale, vol_scale, dd_scale)
risk_capital = base_capital × combined × target_risk_pct
qty = max(0, min(int(risk_capital / price), max_position_size))
```

The `min()` of three independent estimates ensures the most cautious one always wins.

---

## 2. Risk Management Mathematics

### 2.1 Mahalanobis Distance (Anomaly Detection)

**Location:** `strategy-engine/src/risk/anomaly_detector.py`

```
D(x) = √((x - μ)ᵀ Σ⁻¹ (x - μ))

Where:
  x = current feature vector (8 normalized features)
  μ = mean of training/warmup feature vectors
  Σ = covariance matrix of training features
  Σ⁻¹ = inverse covariance matrix
```

**Threshold:** 4.5 (chi-squared 99th percentile for 8 dimensions)

**Threshold scaling by dimension:**

| Dimensions | Threshold (χ² 99th) |
|-----------|---------------------|
| 5 | 3.3 |
| 8 | 4.5 |
| 11 | 5.0 |
| 20 | 6.2 |

**Warmup:** Needs 200 ticks to build reliable mean/covariance. Returns `is_anomaly=False` (penalty=1.0) during warmup.

**Feature vector (normalized, relative):** RSI, MACD histogram, ATR%, EMA spread%, BB position, volume ratio, etc. NOT raw prices (which create multi-modal distributions across symbols).

### 2.2 PSI (Population Stability Index) — Drift Detection

**Location:** `packages/chetak-features/src/chetak_features/drift.py`

```
PSI = Σᵢ (pᵢ - qᵢ) × ln(pᵢ / qᵢ)

Where:
  pᵢ = proportion of current data in bin i
  qᵢ = proportion of reference data in bin i
  n_bins = 10 (equal-frequency binning)
```

**Classification:**

| PSI Range | Status | Action |
|-----------|--------|--------|
| < 0.10 | Normal | No action |
| 0.10 - 0.20 | Warning | Monitor closely |
| 0.20 - 0.25 | Moderate | Consider retraining |
| > 0.25 | Critical | Retrain immediately |

**Minimum samples:** 2000+ reference samples for reliable PSI. Below 200, estimates are noisy/unreliable.

**Current state:** `DriftMonitor.set_reference()` needs training data from `DriftReferenceLoader`. Reference is saved at post-market, loaded at pre-market. Needs 200+ samples in Redis to activate.

### 2.3 Pearson Correlation (Portfolio Risk)

**Location:** `packages/chetak-strategies/risk/correlation_monitor.py`

```
ρ(X, Y) = cov(X, Y) / (σ_X × σ_Y)

cov(X, Y) = E[(X - μ_X)(Y - μ_Y)]
           = (1/n) × Σ(xᵢ - x̄)(yᵢ - ȳ)
```

**Computed on:** Tick-by-tick returns (not prices). Return = `(price_t - price_{t-1}) / price_{t-1}`.

**Window:** 100 ticks (rolling `deque(maxlen=100)`).

**Minimum samples:** 20 pairs required for valid correlation. Below that, returns 0.0 (no penalty).

### 2.4 Regime Detection Thresholds

**Location:** `packages/chetak-strategies/regime/detector.py`

| Metric | Threshold | Meaning |
|--------|-----------|---------|
| ATR ratio ≥ 3.0 | CRISIS | Current volatility 3× historical average |
| ADX ≥ 25.0 | Trending | Strong directional movement |
| ADX < 20.0 | Ranging | No clear trend |
| ATR ratio ≥ 1.5 | HIGH_VOL | Elevated volatility but not crisis |
| Price vs MA ≥ +0.5% | Trending UP | Price above moving average |
| Price vs MA ≤ -0.5% | Trending DOWN | Price below moving average |

**ADX minimum bars:** 28 (14-period smoothed TR/DM → 14-period smoothed DX).

---

## 3. PnL Calculation

### 3.1 Realized PnL

**Location:** `packages/chetak-analytics-common/fill_math.py:realized_pnl()`

```
LONG:  pnl = (close_price - avg_entry_price) × quantity
SHORT: pnl = (avg_entry_price - close_price) × quantity
```

All values are `Decimal` for paisa precision.

**Known gap:** Transaction costs (fees) are NOT subtracted. Live PnL is overstated by ~0.05-0.15% per trade (brokerage + STT + exchange + GST + stamp + SEBI turnover).

### 3.2 Unrealized PnL (Mark-to-Market)

**Location:** `packages/chetak-analytics-common/fill_math.py:unrealized_pnl()`

Same formula as realized PnL but uses `current_price` instead of `close_price`. Updated on every tick via `PositionManager.mark_to_market()`.

### 3.3 Weighted Average Price (VWAP)

**Location:** `packages/chetak-analytics-common/fill_math.py:weighted_avg_price()` and `update_avg_price()`

```
VWAP = Σ(price_i × qty_i) / Σ(qty_i)

Incremental: new_avg = (current_avg × current_qty + new_price × new_qty) / (current_qty + new_qty)
```

Used for tracking average entry price across partial fills.

### 3.4 Slippage (Basis Points)

**Location:** `packages/chetak-analytics-common/fill_math.py:slippage_bps()`

```
BUY:  slippage = (avg_fill_price - expected_price) / expected_price × 10000
SELL: slippage = (expected_price - avg_fill_price) / expected_price × 10000
```

**Sign convention:** POSITIVE = WORSE execution (higher fill for buys, lower fill for sells).

### 3.5 Partial Fill PnL Recording

**Location:** `strategy-engine/src/services/fill_processing.py`

Records PnL on three events:
1. **Full close:** Position goes to zero
2. **Side flip:** Position changes direction (BUY → SELL or vice versa)
3. **Partial reduction:** Position shrinks but doesn't close

```python
close_qty = before_qty - after_qty  # For partial reduction
pnl = realized_pnl(avg_entry, fill_price, close_qty, is_long=before_side=="BUY")
```

**Important:** Must capture `before_qty`, `before_side`, `entry_price` BEFORE calling `pm.on_fill()`, because `on_fill()` mutates position state.

### 3.6 Transaction Cost Model (Simulation Only)

**Location:** `services/simulation/src/execution/transaction_cost.py`

6-component Indian market transaction cost model:

| Component | Rate | Applied To |
|-----------|------|------------|
| Brokerage | ₹20/order or 0.03% (Discount broker) | All orders |
| STT (Securities Transaction Tax) | 0.1% delivery BUY, 0.025% intraday SELL | Equity trades |
| Exchange fees | 0.00345% (NSE) | All trades |
| GST | 18% of (brokerage + exchange fees) | All trades |
| Stamp duty | 0.015% (varies by state) | BUY trades only |
| SEBI turnover fee | 0.0001% | All trades |

**Gap:** This model exists in simulation but is NOT integrated into live `PositionManager` PnL. Tracked as a P0 gap.

---

## 4. Indian Market Constants

### 4.1 Market Sessions (IST)

| Session | Time | Trading |
|---------|------|---------|
| Pre-open | 09:00 - 09:08 | Auction orders only |
| Pre-open matching | 09:08 - 09:12 | Price discovery |
| Buffer | 09:12 - 09:15 | No orders |
| Continuous trading | 09:15 - 15:30 | Normal trading |
| Closing auction | 15:30 - 15:40 | VWAP-based close |
| Post-market | 15:40 - 16:00 | At closing price only |

### 4.2 MIS Squareoff

Brokers force-close MIS (intraday) positions between **15:15 - 15:20 IST**. Chetak's EOD phase starts at 15:15 to execute squareoff BEFORE broker force-close.

### 4.3 Settlement

**T+1 settlement** (since Jan 2023). Equity settlement happens next business day. `eod-settlement` Celery task runs at 15:35 IST (5-min buffer for last trades).

### 4.4 F&O Lot Sizes

| Index | Lot Size |
|-------|----------|
| NIFTY | 25 |
| BANKNIFTY | 15 |
| Stock F&O | 100 - 10,000 (varies) |

Orders for F&O MUST be multiples of lot size. `LotSizeCheck` validates this.

### 4.5 Circuit Limits

NSE circuit limit bands by volatility:

| Band | Limit | Applied To |
|------|-------|------------|
| Band 1 | ±2% | Highly volatile stocks |
| Band 2 | ±5% | Volatile stocks |
| Band 3 | ±10% | Normal stocks |
| Band 4 | ±20% | Default / indices |

`CircuitLimitCheck` compares `abs(last_price - prev_close) / prev_close` against the instrument's circuit limit percentage.

### 4.6 Symbol Format

```
Equity: NSE:RELIANCE-EQ  (exchange:symbol-series)
F&O:    NSE:NIFTY25MARCE (exchange:symbol + expiry + CE/PE, no hyphen)
```

**Derivative detection:** Use `symbol.endswith("CE")` or `symbol.endswith("PE")`, NOT `"CE" in symbol` (matches equities like "ICEMEN").

---

## 5. ML Pipeline

### 5.1 Feature Vector (18 Core Features)

**Location:** `packages/chetak-features/registry.py`

| Idx | Feature | Category | Nullable |
|-----|---------|----------|----------|
| 0 | rsi_14 | Technical | No |
| 1 | macd | Technical | No |
| 2 | macd_signal | Technical | No |
| 3 | macd_histogram | Technical | No |
| 4 | ema_9_ratio | Technical | No |
| 5 | ema_21_ratio | Technical | No |
| 6 | sma_20_ratio | Technical | No |
| 7 | sma_50_ratio | Technical | No |
| 8 | bb_position | Technical | No |
| 9 | atr_14_pct | Technical | No |
| 10 | volume_ratio | Technical | No |
| 11 | doji_score | Pattern | No |
| 12 | engulfing_score | Pattern | No |
| 13 | support_distance | Pattern | **Yes** |
| 14 | resistance_distance | Pattern | **Yes** |
| 15 | bid_ask_imbalance | OrderFlow | **Yes** |
| 16 | trade_flow_ratio | OrderFlow | **Yes** |
| 17 | spread_pct | OrderFlow | **Yes** |

**Index immutability:** Changing any feature's index corrupts ALL persisted ML models. Never reorder `CORE_FEATURES`.

**Online/offline parity:** `test_parity.py` enforces byte-identical output between Pod 6 (brain, online) and Pod 7 (guru, offline).

### 5.2 FeatureComputer Modes

```python
fc = FeatureComputer(include_pattern=False, include_orderflow=False)
# Default: 11 features (technical only, indices 0-10)
# With patterns: 15 features (indices 0-14)
# With orderflow: 14 features (indices 0-10, 15-17)
# All: 18 features (indices 0-17)
```

### 5.3 Champion/Challenger Model Serving

**Location:** `strategy-engine/src/ml/model_server.py`

Two models loaded simultaneously:
- **Champion:** Current production model, used for all signals
- **Challenger:** New model, runs in shadow mode

Auto-promote after 100 predictions if challenger accuracy > champion accuracy. All accuracy tracking is in-memory (resets on restart — known gap).

### 5.4 ML Penalty Integration

```
ml_penalty = 1.0  (default, no ML model loaded)

If anomaly_detector.detect(features) → is_anomaly:
    ml_penalty *= anomaly_confidence  (0.0 - 1.0)

If drift_monitor.check(features) → drift_detected:
    ml_penalty *= drift_confidence  (0.0 - 1.0)

Decision:
  if ml_penalty < 0.5 → signal REJECTED (hard floor)
  else → quantity × ml_penalty (proportional reduction)
```

---

## 6. Key Thresholds Reference

| Parameter | Value | Location | Configurable |
|-----------|-------|----------|-------------|
| **Sizing** | | | |
| Target risk % | 2.0% | `adaptive_sizer.py` | Yes (init param) |
| Drawdown brake start | 2.0% | `adaptive_sizer.py` | No (constant) |
| Drawdown brake floor | 0.1 | `adaptive_sizer.py` | No (constant) |
| Max drawdown limit | 10.0% | `adaptive_sizer.py` | Yes (init param) |
| **Risk Checks** | | | |
| Duplicate window | 1s | `chetak-risk-common` | Yes |
| Max order value | ₹5,00,000 | `chetak-risk-common` | Yes |
| Max position size | 1000 qty | `chetak-risk-common` | Yes |
| Daily order limit | 1000 | `chetak-risk-common` | Yes |
| Max exposure | ₹20,00,000 | `chetak-risk-common` | Yes |
| Price deviation (equity) | 5% | `pre_trade_validator.py` | Yes |
| Price deviation (options) | 200% | `pre_trade_validator.py` | Yes |
| Circuit limit default | 20% | `chetak-risk-common` | Per instrument |
| **Daily Loss** | | | |
| Engine per-strategy limit | ₹25,000 | `RiskThresholds` | Yes |
| OMS aggregate limit | ₹50,000 | `DailyLossGuard` | Yes (init param) |
| Engine P&L publish interval | 5s | `tick_evaluation.py` | No (constant) |
| Engine P&L Redis TTL | 30s | `tick_evaluation.py` | No (constant) |
| **ML** | | | |
| ML penalty hard floor | 0.5 | `signal_service.py` | No (constant) |
| Anomaly threshold (8D) | 4.5 | `anomaly_detector.py` | Yes |
| Anomaly warmup ticks | 200 | `anomaly_detector.py` | Yes |
| PSI critical threshold | 0.25 | `chetak-features/drift.py` | Yes |
| Drift reference samples | 2000+ | `chetak-features/drift.py` | Minimum |
| **Regime** | | | |
| Crisis ATR multiplier | 3.0× | `detector.py` | Yes (init param) |
| High vol threshold | 1.5× | `detector.py` | Yes (init param) |
| Trend ADX threshold | 25 | `detector.py` | Yes (init param) |
| **Correlation** | | | |
| Critical threshold | 0.7 | `correlation_monitor.py` | Yes (init param) |
| Warning threshold | 0.5 | `correlation_monitor.py` | Yes (init param) |
| Lookback window | 100 ticks | `correlation_monitor.py` | Yes |
| Min samples | 20 | `correlation_monitor.py` | Yes |
| **Heartbeat** | | | |
| OMS write interval | 3s | `main.py` (forge) | No |
| OMS heartbeat TTL | 8s | `main.py` (forge) | No |
| **Margin (Derivatives)** | | | |
| Naked margin rate | 15% | `margin_simulator.py` | Yes (init param) |
| Spread reduction | 10% | `margin_simulator.py` | Yes (init param) |
| Max portfolio delta | 10,000 | `gateway.py` | No (constant) |
| Max global margin | ₹25,00,000 | `gateway.py` | No (constant) |
| **OTR** | | | |
| SEBI limit | 50 | `otr_calculator.py` | Yes |
| Alert threshold | 40 (80%) | `otr_calculator.py` | Yes |
| Check interval | 60s | `otr_calculator.py` | Yes |
