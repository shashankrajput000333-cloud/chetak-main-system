"""Indicator Registry -- Open/Closed extension point for technical indicators.

This sub-package provides:
- The ``IndicatorEngine`` (multi-timeframe technical indicator computation)
- The *pluggable indicator registry* for custom indicators

Usage::

    from chetak_strategies.indicators import IndicatorEngine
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

# Core engine classes (moved from top-level indicator_engine.py into this package).
from .engine import (
    Candle,
    IndicatorEngine,
    SymbolState,
    TimeframeState,
    TIMEFRAME_MS,
    MAX_CANDLE_HISTORY,
)

# Standalone indicator helpers
from .supertrend import Supertrend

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
    "Supertrend",
]
