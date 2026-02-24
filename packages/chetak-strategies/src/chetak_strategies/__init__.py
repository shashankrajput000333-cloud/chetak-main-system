"""Shared BaseStrategy + IndicatorEngine for Chetak Trading Platform.

CRITICAL: This package must NOT import Redis, gRPC, Kafka, or Prometheus.
All infrastructure wiring is in the StrategyExecutionEngine (Pod 6 service).
"""

from chetak_strategies.base import BaseStrategy
from chetak_strategies.conditions import Condition, ConditionEvaluator, ConditionResult
from chetak_strategies.indicators import Candle, IndicatorEngine, SymbolState
from chetak_strategies.options import OptionsStrategy
from chetak_strategies.registry import (
    STRATEGY_REGISTRY,
    get_strategy,
    list_strategies,
    register_strategy,
)

__all__ = [
    "BaseStrategy",
    "OptionsStrategy",
    "IndicatorEngine",
    "Candle",
    "SymbolState",
    "Condition",
    "ConditionEvaluator",
    "ConditionResult",
    "STRATEGY_REGISTRY",
    "register_strategy",
    "get_strategy",
    "list_strategies",
]
