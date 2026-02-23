# Chetak Analytics Common Package - Claude Code Context

> Auto-loaded when working in `packages/chetak-analytics-common/`. See root `CLAUDE.md` for platform-wide context.

## Quick Start

```bash
pytest tests/ -v                     # 53 tests expected
ruff check src/ tests/
```

## Purpose

Shared analytics functions for PnL, performance metrics, and attribution. Used by strategy engine (fill processing, performance tracker), backend (analytics endpoints), simulation (backtest reporting), and worker (daily narrative).

**Q-Logic layer** — pure Python + numpy. No infra imports.

## Two Module Boundary: Decimal vs Float

| Module | Type | Why | When to Use |
|--------|------|-----|-------------|
| `fill_math.py` | `Decimal` | Financial precision for money | PnL, VWAP, slippage — anywhere money is calculated |
| `metrics.py` | `float` | Statistical functions | Sharpe, drawdown, win rate — performance analytics |

**Boundary rule**: When passing fill_math output to metrics functions, convert: `float(decimal_value)`. When passing metrics output to financial contexts, convert: `Decimal(str(float_value))`.

## fill_math.py — 5 Decimal Functions

| Function | Signature | Key Behavior |
|----------|-----------|-------------|
| `weighted_avg_price(fills)` | `list[tuple[Decimal, Decimal]] -> Decimal` | Batch VWAP. Returns `Decimal('0')` on empty input |
| `update_avg_price(current_avg, current_qty, new_price, new_qty)` | `4x Decimal -> Decimal` | Incremental VWAP for position tracking |
| `slippage_bps(avg_fill, expected, is_buy)` | `Decimal, Decimal, bool -> Decimal` | Signed slippage. **Positive = worse execution** |
| `realized_pnl(entry, close, qty, is_long)` | `3x Decimal, bool -> Decimal` | PnL on position close |
| `unrealized_pnl(entry, current, qty, is_long)` | `3x Decimal, bool -> Decimal` | Mark-to-market PnL |

**Never hand-roll PnL or average price math.** These functions handle edge cases (zero quantity, zero price, side flips) that are easy to get wrong.

## metrics.py — 7 Float Functions

| Function | Signature | Key Gotcha |
|----------|-----------|-----------|
| `sharpe_ratio(returns, risk_free_rate, periods_per_year, sample_variance)` | `list[float], ... -> float` | **India risk-free rate = ~7%** (10Y G-Sec), not US 4%. `periods_per_year=252` for daily |
| `max_drawdown_pct(equity_curve)` | `list[float] -> float` | Returns 0-100 (percentage), NOT 0-1 fraction |
| `max_drawdown_abs(pnl_series)` | `list[float] -> tuple[float, float]` | Returns `(drawdown_amount, peak_value)` |
| `profit_factor(gross_profit, gross_loss)` | `float, float -> float` | **Loss must be POSITIVE** input. `profit_factor(5000, 3000)` = 1.67 |
| `win_rate(winning, total)` | `int, int -> float` | Returns 0-1 fraction. Total=0 → returns 0.0 |
| `expectancy(total_pnl, total_trades)` | `float, int -> float` | Average PnL per trade |
| `consecutive_streaks(pnls)` | `list[float] -> tuple[int, int]` | Returns `(max_wins, max_losses)`. **PnL=0 counts as LOSS** |

## Indian Market Analytics Context

### Risk-Free Rate
India 10-year G-Sec yield is ~7% (not US ~4%). This affects:
- Sharpe ratio calculation (pass `risk_free_rate=0.07/252` for daily)
- Options pricing (Black-Scholes `r` parameter)
- Discounted cash flow valuations

### Trading Days
NSE has ~252 trading days/year. Use `periods_per_year=252` for daily return annualization.

### Transaction Cost Impact on PnL
Indian transaction costs have 6 components (STT, brokerage, exchange charges, GST, SEBI fee, stamp duty). See `services/simulation/src/backtesting/transaction_costs.py` for the full model. When computing net PnL, costs must be subtracted from `realized_pnl()` output.

### Indian Numbering Convention
For display purposes (not computation): ₹1,00,000 = 1 lakh, ₹1,00,00,000 = 1 crore. The `Intl.NumberFormat('en-IN')` handles this in the frontend.

## Gotchas

- **`slippage_bps` sign convention**: Positive = worse (you paid more on buy or received less on sell). This is counterintuitive — "positive slippage" sounds good but means bad execution.
- **`profit_factor` loss sign**: Pass gross loss as a POSITIVE number. `profit_factor(5000, -3000)` is WRONG and returns negative infinity.
- **`consecutive_streaks` zero handling**: A trade with PnL exactly 0.0 counts as a loss, not a win. This matches industry convention (breakeven = not a win).
- **`max_drawdown_pct` vs `max_drawdown_abs`**: `_pct` returns percentage (0-100), `_abs` returns absolute currency amount. Don't mix them up.
- **`sharpe_ratio` with no variance**: If all returns are identical, standard deviation = 0, returns `float('inf')` if mean > 0, `0.0` if mean = 0.
- **`sample_variance` parameter**: Default `True` uses ddof=1 (sample). Set `False` for population variance. For daily returns with 252+ observations, the difference is negligible.
