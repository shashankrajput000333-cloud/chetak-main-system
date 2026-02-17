# Simulation Service (arena)

Simulation service providing event-driven backtesting, paper trading with live ticks, and stock screening.
Codename: **arena** | Port: **8003** | ~20 Python files

## Architecture (QCLAW Layers)

| Layer | Directory | Description |
|-------|-----------|-------------|
| Q-Command | `src/main.py`, `src/api/` | FastAPI entry point, 3 route files (backtest, paper, scanner) |
| Q-Logic | `src/backtesting/`, `src/paper_trading/` (engine, virtual_portfolio), `src/scanner/` | Backtest engine, paper trading, screening |
| Q-Adapter | `src/backtesting/data_loader.py`, `src/paper_trading/simulated_oms.py`, `src/paper_trading/live_tick_consumer.py`, `src/scanner/chartink_scanner.py` | Data loading, simulated execution, live ticks, external APIs |

## Key Modules

| Path | Description | Layer |
|------|-------------|-------|
| `src/main.py` | FastAPI app with backtest/paper/scanner routers | Command |
| `src/api/backtest.py` | Backtest API routes (submit, status, results) | Command |
| `src/api/paper.py` | Paper trading API routes (start, stop, positions) | Command |
| `src/api/scanner.py` | Stock screening API routes | Command |
| `src/backtesting/engine.py` | Event-driven replay engine with realistic fills | Logic |
| `src/backtesting/execution.py` | Fill simulation (slippage, partial fills) | Logic |
| `src/backtesting/transaction_costs.py` | `IndianTransactionCostModel` (STT 0.025%, brokerage 0.03%) | Logic |
| `src/backtesting/performance.py` | Sharpe, drawdown, profit factor, win rate | Logic |
| `src/backtesting/walk_forward.py` | Walk-forward optimization with train/test splits | Logic |
| `src/backtesting/monte_carlo.py` | Monte Carlo simulation for robustness testing | Logic |
| `src/backtesting/data_loader.py` | Load OHLCV from TimescaleDB (`ohlcv_1m` table) | Adapter |
| `src/paper_trading/engine.py` | Live paper trading (subscribes to Redis `ticks:{symbol}`) | Logic |
| `src/paper_trading/virtual_portfolio.py` | Virtual position and PnL tracking | Logic |
| `src/paper_trading/simulated_oms.py` | `SimulatedOMS` with configurable latency and slippage | Adapter |
| `src/paper_trading/live_tick_consumer.py` | Redis pub/sub consumer for live ticks | Adapter |
| `src/scanner/technical_screener.py` | Indicator-based stock screening | Logic |
| `src/scanner/chartink_scanner.py` | ChartInk HTTP API integration | Adapter |

## Indian Transaction Cost Model

| Component | Rate |
|-----------|------|
| STT (Securities Transaction Tax) | 0.025% (sell side) |
| Brokerage | 0.03% or Rs 20 (whichever lower) |
| Exchange charges | 0.00345% (NSE) |
| GST | 18% on brokerage + exchange |
| SEBI charges | 0.0001% |
| Stamp duty | 0.015% (buy side) |

## Configuration

| Env Prefix | Key Settings |
|------------|--------------|
| `SIM_` | `SIM_POSTGRES_DSN`, `SIM_REDIS_URL`, `SIM_MAX_CONCURRENT_BACKTESTS` |
| `SIM_` | `SIM_DEFAULT_SLIPPAGE_BPS=5`, `SIM_CACHE_TTL_HOURS=24` |

## External Connections

| Service | Protocol | Details |
|---------|----------|---------|
| TimescaleDB (vault) | TCP :5432 | `ohlcv_1m` table for historical data |
| Redis (pulse) DB 1 | TCP :6379 | Live tick streams (`ticks:{symbol}` pub/sub) for paper trading |
| Redis (pulse) DB 3 | TCP :6379 | Backtest result cache |
| ChartInk | HTTPS | External stock screener API |

## Key Patterns and Gotchas

- **Event-driven backtest**: Replay engine processes events chronologically (not vectorized). Supports multi-symbol.
- **Realistic fills**: Includes slippage model, partial fills, and full Indian transaction cost model.
- **Paper trading**: Subscribes to same Redis `ticks:{symbol}` pub/sub that live engine uses.
- **SimulatedOMS**: Configurable latency (simulates broker round-trip) and slippage (market impact).
- **Walk-forward**: Train/test splits with anchored or sliding window. Validates out-of-sample performance.
- **Monte Carlo**: Resamples trade returns to estimate confidence intervals on performance metrics.
- **Cache**: Backtest results cached in Redis DB 3 to avoid re-computation.

## Testing

```bash
cd services/simulation && pytest tests/ -v
# 25 tests passing
```

## Common Changes

| Task | Files to Modify |
|------|----------------|
| Add cost component | `src/backtesting/transaction_costs.py` |
| Add performance metric | `src/backtesting/performance.py` |
| Add screener source | `src/scanner/` (new adapter + screener logic) |
| Add backtest mode | `src/backtesting/engine.py` + `src/api/backtest.py` |
| Adjust slippage model | `src/backtesting/execution.py` or `src/paper_trading/simulated_oms.py` |
