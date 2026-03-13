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
    # Options (lazy — requires py_vollib_vectorized)
    "VectorizedGreeksCalculator",
    "GreeksResult",
    # Options pricer (lazy — uses QuantLib if available, else pure-Python BS)
    "QuantLibPricer",
    "OptionPrice",
]


def __getattr__(name: str):
    """Lazy-load options module to avoid hard dependency on py_vollib_vectorized."""
    if name in ("VectorizedGreeksCalculator", "GreeksResult"):
        from chetak_analytics_common.options.greeks import (
            GreeksResult as _GreeksResult,
        )
        from chetak_analytics_common.options.greeks import (
            VectorizedGreeksCalculator as _VectorizedGreeksCalculator,
        )
        globals()["VectorizedGreeksCalculator"] = _VectorizedGreeksCalculator
        globals()["GreeksResult"] = _GreeksResult
        return globals()[name]
    if name in ("QuantLibPricer", "OptionPrice"):
        from chetak_analytics_common.options.quantlib_pricer import (
            OptionPrice as _OptionPrice,
        )
        from chetak_analytics_common.options.quantlib_pricer import (
            QuantLibPricer as _QuantLibPricer,
        )
        globals()["QuantLibPricer"] = _QuantLibPricer
        globals()["OptionPrice"] = _OptionPrice
        return globals()[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
