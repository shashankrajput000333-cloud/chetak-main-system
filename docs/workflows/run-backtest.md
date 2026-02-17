# Workflow: Run a Backtest

## Overview
Complete guide to backtesting a strategy against historical data using the Chetak Simulation service.

## Prerequisites
- Historical OHLCV data loaded in TimescaleDB
- Strategy registered in `STRATEGY_REGISTRY`
- Simulation service running (`docker compose -f infrastructure/docker/docker-compose.yml up -d arena`)
- Authentication token

---

## Step 1: Verify Historical Data

```sql
-- Check available data range for a symbol
SELECT
    MIN(bucket) as earliest,
    MAX(bucket) as latest,
    COUNT(*) as candle_count
FROM candles_1m
WHERE symbol = 'RELIANCE';
```

If data is missing, load it first (see Step 1a).

### Step 1a: Load Historical Data

```bash
# Via worker task (preferred)
curl -X POST http://localhost:8000/api/v1/admin/tasks/load-historical \
  -H "Authorization: Bearer $TOKEN" \
  -d '{
    "symbol": "RELIANCE",
    "from_date": "2024-01-01",
    "to_date": "2024-12-31",
    "timeframe": "1m",
    "broker": "fyers"
  }'
```

## Step 2: Configure Backtest Parameters

```json
{
    "strategy_name": "ema_crossover",
    "symbols": ["RELIANCE", "TCS", "INFY"],
    "start_date": "2024-01-01",
    "end_date": "2024-12-31",
    "timeframe": "1m",
    "initial_capital": 1000000,
    "params": {
        "fast_period": 9,
        "slow_period": 21,
        "quantity": 10
    },
    "slippage_pct": 0.05,
    "commission_pct": 0.03,
    "include_transaction_costs": true
}
```

### Parameter Guidelines:

| Parameter | Recommended | Notes |
|-----------|-------------|-------|
| `initial_capital` | ₹10,00,000 | Realistic starting capital |
| `slippage_pct` | 0.05% | Conservative for liquid stocks |
| `commission_pct` | 0.03% | Approximate all-in broker charges |
| `include_transaction_costs` | true | STT + GST + stamp + exchange fees |

## Step 3: Submit Backtest

### Via API:
```bash
curl -X POST http://localhost:8003/api/v1/backtests \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d @backtest_config.json
```

### Via Frontend:
1. Navigate to Simulation > Backtesting tab.
2. Select strategy from dropdown.
3. Configure date range, symbols, and parameters.
4. Click "Run Backtest".

## Step 4: Monitor Progress

```bash
# Check backtest status
curl http://localhost:8003/api/v1/backtests/{backtest_id} \
  -H "Authorization: Bearer $TOKEN"
```

Status progression: `queued` -> `running` -> `completed` (or `failed`).

## Step 5: Analyze Results

### Key Metrics to Review:

| Metric | Acceptable | Good | Excellent |
|--------|-----------|------|-----------|
| Sharpe Ratio | > 1.0 | > 1.5 | > 2.0 |
| Max Drawdown | < 20% | < 15% | < 10% |
| Profit Factor | > 1.2 | > 1.5 | > 2.0 |
| Win Rate | > 40% | > 50% | > 60% |
| Avg Win / Avg Loss | > 1.5 | > 2.0 | > 3.0 |
| Total Return (annual) | > 15% | > 25% | > 40% |

### Red Flags (Reject Strategy):
- Sharpe Ratio < 0.5
- Max Drawdown > 30%
- Profit Factor < 1.0
- Win rate > 90% (likely overfitting or look-ahead bias)
- P&L curve with long flat periods followed by spikes (regime-dependent)

## Step 6: Walk-Forward Validation

Split data into in-sample (training) and out-of-sample (validation):

```json
{
    "strategy_name": "ema_crossover",
    "walk_forward": {
        "in_sample_months": 6,
        "out_of_sample_months": 2,
        "windows": 3,
        "optimize_metric": "sharpe_ratio"
    }
}
```

Walk-forward ensures the strategy works on unseen data, not just the training period.

## Step 7: Parameter Sensitivity Analysis

Test parameter ranges to ensure the strategy isn't fragile:

```json
{
    "parameter_grid": {
        "fast_period": [5, 7, 9, 12, 15],
        "slow_period": [15, 18, 21, 25, 30],
        "quantity": [10]
    }
}
```

A robust strategy should perform reasonably across a range of parameters, not just one specific combination.

## Step 8: Review Trade Log

```bash
# Download trade log
curl http://localhost:8003/api/v1/backtests/{backtest_id}/trades \
  -H "Authorization: Bearer $TOKEN" \
  -o trades.csv
```

Spot-check:
- [ ] No trades before 9:15 AM or after 3:30 PM IST
- [ ] Entry and exit prices are realistic (within day's range)
- [ ] No look-ahead bias (signal uses only data available at that time)
- [ ] Slippage applied correctly
- [ ] Transaction costs deducted

## Step 9: Compare Against Benchmark

```sql
-- Compare vs buy-and-hold
SELECT
    (final_price - start_price) / start_price * 100 as buy_hold_return_pct
FROM (
    SELECT
        FIRST(close, bucket) as start_price,
        LAST(close, bucket) as final_price
    FROM candles_1d
    WHERE symbol = 'RELIANCE'
      AND bucket BETWEEN '2024-01-01' AND '2024-12-31'
) t;
```

The strategy should outperform buy-and-hold on a risk-adjusted basis (higher Sharpe).

## Step 10: Decide Next Action

| Result | Action |
|--------|--------|
| All metrics excellent, walk-forward validates | Proceed to paper trading |
| Metrics good but needs parameter tuning | Re-run with adjusted parameters |
| Walk-forward fails but in-sample is good | Likely overfitting, redesign strategy logic |
| All metrics poor | Archive strategy, investigate why |

---

## Checklist
- [ ] Historical data loaded for target date range
- [ ] Backtest parameters configured with realistic costs
- [ ] Backtest completed without errors
- [ ] Sharpe > 1.0 and max drawdown < 20%
- [ ] Walk-forward validation passed
- [ ] Parameter sensitivity shows robustness
- [ ] Trade log manually reviewed for anomalies
- [ ] Outperforms buy-and-hold on risk-adjusted basis
- [ ] Results documented for future reference
