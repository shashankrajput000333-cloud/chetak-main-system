"""Signal pipeline: IndicatorEngine -> ConditionEvaluator -> SignalAggregator."""
from __future__ import annotations

from .condition_evaluator import Condition, ConditionEvaluator, ConditionResult
from .signal_aggregator import SignalAggregator

__all__ = [
    "Condition",
    "ConditionEvaluator",
    "ConditionResult",
    "SignalAggregator",
]
