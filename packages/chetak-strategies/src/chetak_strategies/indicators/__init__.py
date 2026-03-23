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

# Core engine classes (moved from top-level indicator_engine.py into this package).
from .engine import (
    MAX_CANDLE_HISTORY,
    TIMEFRAME_MS,
    Candle,
    IndicatorEngine,
    SymbolState,
    TimeframeState,
)

# Standalone indicator helpers
from .fibonacci import FIB_RATIOS, compute_fibonacci_levels  # noqa: F401
from .liquidity_levels import KeyLevel, LiquidityLevelDetector, SweepEvent  # noqa: F401
from .pattern_detector import AscendingTrianglePattern, PatternDetector, SwingPoint  # noqa: F401
from .registry import (
    INDICATOR_REGISTRY,
    BaseIndicator,
    get_indicator,
    list_indicators,
    register_indicator,
)
from .supertrend import Supertrend
from .support_resistance import SRLevel, compute_support_resistance  # noqa: F401

__all__ = [
    "AscendingTrianglePattern",
    "BaseIndicator",
    "Candle",
    "compute_fibonacci_levels",
    "compute_support_resistance",
    "FIB_RATIOS",
    "get_indicator",
    "INDICATOR_REGISTRY",
    "IndicatorEngine",
    "KeyLevel",
    "LiquidityLevelDetector",
    "list_indicators",
    "MAX_CANDLE_HISTORY",
    "PatternDetector",
    "register_indicator",
    "SRLevel",
    "Supertrend",
    "SweepEvent",
    "SwingPoint",
    "SymbolState",
    "TIMEFRAME_MS",
    "TimeframeState",
]
