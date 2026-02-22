"""Shared analytics calculations for Chetak Trading Platform.

Pure functions — no infrastructure dependencies. Each function accepts
generic numeric sequences so callers keep their own TradeRecord schemas.
"""

from chetak_analytics_common.fill_math import (
    realized_pnl,
    slippage_bps,
    unrealized_pnl,
    update_avg_price,
    weighted_avg_price,
)
from chetak_analytics_common.metrics import (
    consecutive_streaks,
    expectancy,
    max_drawdown_abs,
    max_drawdown_pct,
    profit_factor,
    sharpe_ratio,
    win_rate,
)
from chetak_analytics_common.options.greeks import (
    GreeksResult,
    VectorizedGreeksCalculator,
)

__all__ = [
    # Portfolio metrics
    "sharpe_ratio",
    "max_drawdown_pct",
    "max_drawdown_abs",
    "profit_factor",
    "win_rate",
    "expectancy",
    "consecutive_streaks",
    # Fill math
    "weighted_avg_price",
    "update_avg_price",
    "slippage_bps",
    "realized_pnl",
    "unrealized_pnl",
    # Options
    "VectorizedGreeksCalculator",
    "GreeksResult",
]
