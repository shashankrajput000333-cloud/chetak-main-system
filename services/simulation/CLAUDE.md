# Simulation Service (Arena) - Claude Code Context

> Auto-loaded when working in `services/simulation/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
uvicorn src.main:app --reload --port 8003
pytest tests/ -v                     # 106 tests expected
ruff check src/ tests/
```

## Architecture

FastAPI server on :8003 providing backtesting, paper trading, and stock scanning. Proxied through forge (backend API) for frontend access.

**Frontend access**: Visor calls forge `/api/v1/backtest/*` and `/api/v1/paper/*` endpoints, which proxy to `arena:8003`. Arena is NOT directly exposed to the frontend.

```
src/
├── main.py                    # FastAPI app factory
├── config.py                  # SimulationConfig (SIM_ env prefix)
├── health.py                  # /health, /ready, /metrics
├── metrics.py                 # Prometheus collectors
├── api/
│   ├── backtest_routes.py     # POST /backtest/run, GET /backtest/{id}
│   ├── monte_carlo_routes.py  # POST /monte-carlo/run
│   ├── paper_trading_routes.py # POST /paper/start, GET /paper/{id}
│   └── scanner_routes.py     # POST /scanner/scan, GET /scanner/results
├── backtesting/
│   ├── engine.py              # BacktestEngine — event-driven replay
│   ├── data_loader.py         # DataLoader — TimescaleDB historical candles
│   ├── simulated_execution.py # SimulatedExecution — fill simulation (random + impact model)
│   ├── transaction_costs.py   # IndianTransactionCostModel
│   ├── performance.py         # PerformanceCalculator
│   ├── report_generator.py    # HTML/JSON report output
│   ├── monte_carlo.py         # Monte Carlo simulation
│   ├── walk_forward.py        # Walk-forward optimization
│   ├── vectorized_engine.py   # Vectorized backtest (numpy, no tick loop)
│   ├── portfolio_engine.py    # Multi-strategy portfolio backtest
│   ├── stress_test.py         # Historical stress scenarios
│   ├── preopen_sim.py         # Pre-open auction simulation
│   └── adjustments.py         # Corporate action adjustments
├── execution/                 # Smart execution algorithms
│   ├── __init__.py            # Exports: SmartExecutor, ExecutionAlgo, SquareRootImpactModel
│   ├── market_impact.py       # Square-root impact model + NSE volume profile
│   └── smart_executor.py      # TWAP, VWAP, Iceberg, Adaptive algorithms
├── paper_trading/
│   ├── engine.py              # PaperTradingEngine
│   ├── simulated_oms.py       # SimulatedOMS (virtual order matching)
│   ├── virtual_portfolio.py   # VirtualPortfolio (position tracking)
│   ├── live_tick_consumer.py  # Redis tick stream consumer
│   └── session_registry.py   # Session management
├── parity/                    # Live vs backtest parity tracking
│   ├── tracker.py             # ParityTracker — drift monitoring
│   └── ml_backtest.py         # ML-integrated backtest engine
└── scanner/
    ├── chartink_scanner.py    # Chartink API integration
    ├── technical_screener.py  # Local technical screening
    └── stock_selector.py      # Rule-based stock selection
```

## Indian Transaction Cost Model

`transaction_costs.py:IndianTransactionCostModel` — the core financial model for realistic backtesting.

### 6-Component Cost Breakdown

| Component | MIS (Intraday) | CNC (Delivery) | Applied To |
|-----------|---------------|----------------|------------|
| **Brokerage** | min(0.03% turnover, ₹20 flat) | Same | Both sides |
| **STT** | 0.025% sell side only | 0.1% both sides | Per leg |
| **Exchange charges** | 0.00345% | 0.00345% | Both sides |
| **GST** | 18% of (brokerage + exchange) | Same | Both sides |
| **SEBI fee** | ₹10 per crore (0.0001%) | Same | Both sides |
| **Stamp duty** | 0.003% buy side only | 0.015% buy side only | Buy only |

**Key methods**:
- `calculate(price, quantity, side)` → total cost as float
- `calculate_detailed(price, quantity, side)` → `CostBreakdown` with all 6 components
- `round_trip_cost(price, quantity)` → buy + sell total

### Usage

```python
model = IndianTransactionCostModel(product_type="MIS")  # or "CNC"
cost = model.round_trip_cost(price=2450.0, quantity=100)
# Returns ~₹42 for ₹2,45,000 turnover (MIS)
```

## BacktestEngine

Event-driven historical replay. Strategy receives ticks from `DataLoader`, generates signals, fills simulated by `SimulatedExecution` with slippage model.

```python
result = await engine.run(BacktestConfig(
    strategy_name="ema_crossover",       # Must be in STRATEGY_REGISTRY
    strategy_params={"fast_period": 9},
    symbols=["NSE:RELIANCE-EQ"],
    start_date="2025-01-01",
    end_date="2025-12-31",
    initial_capital=1_000_000,
    slippage_bps=5.0,
    use_indian_cost_model=True,          # Default: True
))
```

**Config defaults**: `initial_capital=₹10L`, `slippage_bps=5.0`, `use_indian_cost_model=True`, `flat_commission_pct=0.03` (fallback).

## Smart Execution Module

`execution/` provides realistic order slicing algorithms for backtesting large orders.

### Market Impact Model

`market_impact.py:SquareRootImpactModel` — industry-standard price impact model:
- Formula: `impact_bps = η × σ × √(Q/ADV) × 10,000`
- Defaults: `eta=0.5`, `gamma=0.6` (60% temporary / 40% permanent split)
- `VolumeProfileImpact` extends with NSE intraday U-shaped volume profile (12 half-hour buckets)

### Smart Executor Algorithms

`smart_executor.py:SmartExecutor` — auto-selects algorithm based on participation rate:

| Participation Rate | Algorithm | Description |
|-------------------|-----------|-------------|
| < 0.5% ADV | MARKET | Single fill, negligible impact |
| 0.5-2% ADV | TWAP | Equal-sized time slices (12 buckets) |
| 2-5% ADV | VWAP | Volume-weighted slices matching NSE profile |
| > 5% ADV | ICEBERG | Hidden order, 10% visible clips |

```python
executor = SmartExecutor()
plan = executor.plan(quantity=30_000, daily_volume=1_000_000)  # auto-selects VWAP
result = executor.simulate_fill(plan, price=2000.0, side="buy", daily_volume=1_000_000)
# result.vwap_fill_price, result.total_impact_bps, result.fills
```

### SimulatedExecution Integration

`simulated_execution.py` supports two modes:
- **Random slippage** (default): `SimulatedExecution(slippage_bps=5.0)`
- **Impact-based**: `SimulatedExecution(use_impact_model=True)` — uses `SquareRootImpactModel` when `daily_volume` is passed to `execute()`

## Gotchas

### Cost Model
- **MIS is default**: `IndianTransactionCostModel(product_type="MIS")`. If backtesting delivery strategies (CNC), explicitly pass `product_type="CNC"` — otherwise STT is wrong (0.025% sell-only vs 0.1% both sides).
- **STT asymmetry**: MIS STT is only on sell side. A strategy that opens but doesn't close within a backtest will undercount costs. Ensure all positions are closed at end of backtest period.
- **Decimal internally, float externally**: Cost model uses `Decimal` for all internal math but returns `float` from `calculate()` for backward compatibility. Use `calculate_detailed()` for `Decimal` precision.
- **Rates are 2025 SEBI/NSE schedule**: If SEBI changes rates (happens annually), update the class constants in `transaction_costs.py`.

### Backtesting
- **Strategy from registry**: `BacktestConfig.strategy_name` must match a `@register_strategy("name")` entry. Invalid names cause `KeyError`.
- **Symbol format**: Must be `NSE:RELIANCE-EQ` (exchange:symbol-series), matching the normalized tick format. Not `RELIANCE` or `NSE:RELIANCE`.
- **DataLoader needs TimescaleDB**: Backtesting requires historical data in `market_data.ohlcv_*` tables. If HistoricalWriter hasn't persisted data, backtests return empty results.
- **No pre-open/closing auction simulation**: Backtesting replays continuous trading session (09:15-15:30) only. Pre-open auction dynamics are not modeled.

### Paper Trading
- **Redis tick stream**: Paper trading consumes live ticks from Redis DB 1 (same as strategy engine). Subscribes to `ticks:{symbol}` streams.
- **Virtual portfolio**: In-memory position tracking with `VirtualPortfolio`. NOT persisted to DB — restarting arena loses paper trading state.
- **SimulatedOMS**: Matches orders at last tick price + slippage. No order book simulation (no partial fills, no queue position).

### Scanner
- **Chartink dependency**: `chartink_scanner.py` calls `https://chartink.com/screener/process`. External API — may rate limit or change format.
- **Technical screener**: Local computation using `chetak-strategies` IndicatorEngine. Requires historical data in DB.

### Indian Market Context
- **Trading hours gap**: No data between 15:30 (close) and 09:15 next day (open). Backtesting must handle overnight gaps — indicators should not treat the gap as a single long candle.
- **252 trading days/year**: Use this for annualized metrics (Sharpe, annualized return). Actual trading days vary (holidays, exchange closures).
- **Currency**: All monetary values in INR (₹). `initial_capital=1_000_000` means ₹10 lakh.
