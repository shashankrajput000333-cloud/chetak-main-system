"""Indicator engine -- delegates to shared chetak_strategies package.

This module re-exports the consolidated IndicatorEngine from the shared
chetak_strategies package to maintain backward compatibility for imports
within the strategy-engine service.
"""
from __future__ import annotations

from chetak_strategies.indicators.engine import (
    Candle,
    IndicatorEngine,
    SymbolState,
    TimeframeState,
    TIMEFRAME_MS,
    MAX_CANDLE_HISTORY,
)

__all__ = [
    "Candle",
    "IndicatorEngine",
    "MAX_CANDLE_HISTORY",
    "SymbolState",
    "TIMEFRAME_MS",
    "TimeframeState",
]
