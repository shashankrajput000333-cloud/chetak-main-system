"""Shared analytics calculations for Chetak Trading Platform.

Pure functions — no infrastructure dependencies. Each function accepts
generic numeric sequences so callers keep their own TradeRecord schemas.
"""

from chetak_analytics_common.metrics import (
    consecutive_streaks,
    expectancy,
    max_drawdown_abs,
    max_drawdown_pct,
    profit_factor,
    sharpe_ratio,
    win_rate,
)

__all__ = [
    "sharpe_ratio",
    "max_drawdown_pct",
    "max_drawdown_abs",
    "profit_factor",
    "win_rate",
    "expectancy",
    "consecutive_streaks",
]
