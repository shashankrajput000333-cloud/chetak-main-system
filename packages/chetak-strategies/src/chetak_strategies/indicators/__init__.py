"""Indicator Registry -- Open/Closed extension point for technical indicators.

NOTE: This sub-package (``chetak_strategies.indicators``) should not be confused
with the top-level ``chetak_strategies.indicators`` module (``indicators.py``)
which contains the ``IndicatorEngine``.  This sub-package provides the
*pluggable indicator registry*.  The IndicatorEngine will be refactored to use
registered indicators in a future phase.

Usage::

    from chetak_strategies.indicators.registry import register_indicator, BaseIndicator

    @register_indicator("vwap")
    class VWAPIndicator(BaseIndicator):
        ...
"""

from .registry import (
    INDICATOR_REGISTRY,
    BaseIndicator,
    get_indicator,
    list_indicators,
    register_indicator,
)

# Re-export core engine classes previously defined in indicators.py
# (now renamed to indicator_engine.py to avoid name collision with this package).
from ..indicator_engine import (
    Candle,
    IndicatorEngine,
    SymbolState,
    TimeframeState,
    TIMEFRAME_MS,
    MAX_CANDLE_HISTORY,
)

__all__ = [
    "BaseIndicator",
    "INDICATOR_REGISTRY",
    "register_indicator",
    "get_indicator",
    "list_indicators",
    "Candle",
    "IndicatorEngine",
    "SymbolState",
    "TimeframeState",
    "TIMEFRAME_MS",
    "MAX_CANDLE_HISTORY",
]
