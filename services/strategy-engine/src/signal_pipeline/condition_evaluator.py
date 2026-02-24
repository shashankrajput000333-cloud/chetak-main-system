"""ConditionEvaluator -- evaluate strategy-specific entry/exit conditions.

Takes a dict of indicator values and the current tick, and evaluates
conditions defined by the strategy.  Conditions are small, composable
predicates that can be combined with AND/OR logic.

Example conditions::

    Condition("ema_crossover", lambda ind: ind.get("ema_9", 0) > ind.get("ema_21", 0))
    Condition("rsi_oversold",  lambda ind: ind.get("rsi_14", 50) < 30)
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field

from ..models import NormalizedTick, SignalType

logger = logging.getLogger(__name__)


@dataclass(slots=True, frozen=True)
class Condition:
    """A named predicate on indicator values."""

    name: str
    evaluate: Callable[[dict[str, float]], bool]
    weight: float = 1.0


@dataclass(slots=True)
class ConditionResult:
    """Result of evaluating a condition set."""

    signal_type: SignalType = SignalType.HOLD
    confidence: float = 0.0
    triggered_conditions: list[str] = field(default_factory=list)


class ConditionEvaluator:
    """Evaluate buy/sell conditions against indicator values.

    Usage::

        evaluator = ConditionEvaluator()
        evaluator.add_buy_condition(Condition("ema_cross", lambda i: i["ema_9"] > i["ema_21"]))
        evaluator.add_sell_condition(Condition("ema_cross", lambda i: i["ema_9"] < i["ema_21"]))
        result = evaluator.evaluate(indicators, tick)
    """

    def __init__(self) -> None:
        self._buy_conditions: list[Condition] = []
        self._sell_conditions: list[Condition] = []
        self._min_confidence: float = 0.0  # configurable threshold

    def add_buy_condition(self, condition: Condition) -> None:
        self._buy_conditions.append(condition)

    def add_sell_condition(self, condition: Condition) -> None:
        self._sell_conditions.append(condition)

    def set_min_confidence(self, threshold: float) -> None:
        self._min_confidence = threshold

    def evaluate(
        self,
        indicators: dict[str, float],
        tick: NormalizedTick,  # noqa: ARG002
    ) -> ConditionResult:
        """Evaluate all conditions.  Returns BUY, SELL, or HOLD with confidence.

        Confidence = (sum of triggered weights) / (sum of all weights).
        """
        if not indicators:
            return ConditionResult()

        # Check buy conditions
        buy_result = self._evaluate_side(self._buy_conditions, indicators)
        sell_result = self._evaluate_side(self._sell_conditions, indicators)

        # Buy takes priority if both trigger (configurable in future)
        if (
            buy_result.confidence > sell_result.confidence
            and buy_result.confidence >= self._min_confidence
        ):
            return ConditionResult(
                signal_type=SignalType.BUY,
                confidence=buy_result.confidence,
                triggered_conditions=buy_result.triggered_conditions,
            )
        if sell_result.confidence >= self._min_confidence:
            return ConditionResult(
                signal_type=SignalType.SELL,
                confidence=sell_result.confidence,
                triggered_conditions=sell_result.triggered_conditions,
            )

        return ConditionResult()

    @staticmethod
    def _evaluate_side(
        conditions: list[Condition],
        indicators: dict[str, float],
    ) -> ConditionResult:
        if not conditions:
            return ConditionResult()

        total_weight = sum(c.weight for c in conditions)
        triggered_weight = 0.0
        triggered: list[str] = []

        for cond in conditions:
            try:
                if cond.evaluate(indicators):
                    triggered_weight += cond.weight
                    triggered.append(cond.name)
            except (KeyError, TypeError, ZeroDivisionError):
                pass  # missing indicator -> condition not met

        confidence = triggered_weight / total_weight if total_weight > 0 else 0.0
        return ConditionResult(
            confidence=confidence,
            triggered_conditions=triggered,
        )
