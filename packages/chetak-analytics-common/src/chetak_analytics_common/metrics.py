"""Canonical analytics calculations shared across services.

Every function is pure (no side-effects, no I/O) and accepts generic
numeric sequences so callers can keep their own TradeRecord schemas.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

__all__ = [
    "sharpe_ratio",
    "max_drawdown_pct",
    "max_drawdown_abs",
    "profit_factor",
    "win_rate",
    "expectancy",
    "consecutive_streaks",
]


def sharpe_ratio(
    returns: Sequence[float],
    *,
    risk_free_rate: float = 0.0,
    periods_per_year: int = 252,
    sample_variance: bool = True,
) -> float:
    """Annualized Sharpe ratio.

    Args:
        returns: Per-period returns (daily P&L, daily % returns, etc.).
        risk_free_rate: Annual risk-free rate (e.g. 0.06 for 6%).
        periods_per_year: Annualization factor (252 for daily, 52 for weekly).
        sample_variance: True for Bessel-corrected (n-1), False for population (n).

    Returns:
        Annualized Sharpe ratio, or 0.0 if insufficient data.
    """
    n = len(returns)
    if n < 2:
        return 0.0

    rf_per_period = risk_free_rate / periods_per_year
    mean = sum(returns) / n
    excess_mean = mean - rf_per_period

    divisor = n - 1 if sample_variance else n
    variance = sum((r - mean) ** 2 for r in returns) / divisor
    std = math.sqrt(variance) if variance > 0 else 0.0

    if std == 0:
        return 0.0
    return (excess_mean / std) * math.sqrt(periods_per_year)


def max_drawdown_pct(equity_curve: Sequence[float]) -> float:
    """Maximum drawdown as a percentage from an equity curve.

    Args:
        equity_curve: Sequence of portfolio values over time.

    Returns:
        Max drawdown as a percentage (0-100 scale), or 0.0 if empty.
    """
    if not equity_curve:
        return 0.0

    peak = equity_curve[0]
    max_dd = 0.0
    for val in equity_curve:
        if val > peak:
            peak = val
        if peak > 0:
            dd = (peak - val) / peak * 100
            if dd > max_dd:
                max_dd = dd
    return max_dd


def max_drawdown_abs(pnl_series: Sequence[float]) -> tuple[float, float]:
    """Maximum absolute drawdown from a cumulative P&L series.

    Args:
        pnl_series: Sequence of cumulative P&L values (or pass running totals).

    Returns:
        Tuple of (max_drawdown_amount, peak_value). Both 0.0 if empty.
    """
    if not pnl_series:
        return 0.0, 0.0

    peak = pnl_series[0]
    max_dd = 0.0
    for val in pnl_series:
        if val > peak:
            peak = val
        dd = peak - val
        if dd > max_dd:
            max_dd = dd
    return max_dd, peak


def profit_factor(gross_profit: float, gross_loss: float) -> float:
    """Ratio of gross profit to gross loss.

    Args:
        gross_profit: Sum of all winning trade P&Ls (positive).
        gross_loss: Sum of all losing trade absolute P&Ls (positive).

    Returns:
        Profit factor, or inf if no losses, or 0.0 if no profits.
    """
    if gross_loss <= 0:
        return float("inf") if gross_profit > 0 else 0.0
    return gross_profit / gross_loss


def win_rate(winning_trades: int, total_trades: int) -> float:
    """Fraction of winning trades (0.0 to 1.0).

    Args:
        winning_trades: Count of trades with positive P&L.
        total_trades: Total trade count.

    Returns:
        Win rate as a fraction (0.0-1.0), or 0.0 if no trades.
    """
    if total_trades <= 0:
        return 0.0
    return winning_trades / total_trades


def expectancy(total_pnl: float, total_trades: int) -> float:
    """Average P&L per trade.

    Args:
        total_pnl: Sum of all trade P&Ls.
        total_trades: Total trade count.

    Returns:
        Expected value per trade, or 0.0 if no trades.
    """
    if total_trades <= 0:
        return 0.0
    return total_pnl / total_trades


def consecutive_streaks(pnls: Sequence[float]) -> tuple[int, int]:
    """Maximum consecutive winning and losing streaks.

    Args:
        pnls: Sequence of per-trade P&L values.

    Returns:
        Tuple of (max_consecutive_wins, max_consecutive_losses).
    """
    max_wins = max_losses = 0
    cur_wins = cur_losses = 0
    for p in pnls:
        if p > 0:
            cur_wins += 1
            cur_losses = 0
        else:
            cur_losses += 1
            cur_wins = 0
        max_wins = max(max_wins, cur_wins)
        max_losses = max(max_losses, cur_losses)
    return max_wins, max_losses
