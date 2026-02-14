"""ConditionEvaluator: rule-based signal generation from indicators.

Source: STRATEGY_ENGINE_ARCHITECTURE.md Section 10
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from chetak_models import NormalizedTick
from chetak_models.enums import SignalType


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
    """Evaluates buy/sell condition sets against indicator values."""

    def __init__(self) -> None:
        self._buy_conditions: list[Condition] = []
        self._sell_conditions: list[Condition] = []
        self._min_confidence: float = 0.0

    def add_buy_condition(self, condition: Condition) -> None:
        self._buy_conditions.append(condition)

    def add_sell_condition(self, condition: Condition) -> None:
        self._sell_conditions.append(condition)

    def set_min_confidence(self, threshold: float) -> None:
        self._min_confidence = threshold

    def evaluate(
        self,
        indicators: dict[str, float],
        tick: NormalizedTick,
    ) -> ConditionResult:
        """Evaluate all conditions and return signal."""
        buy_result = self._evaluate_side(self._buy_conditions, indicators)
        sell_result = self._evaluate_side(self._sell_conditions, indicators)

        if buy_result.confidence > sell_result.confidence and buy_result.confidence >= self._min_confidence:
            return ConditionResult(
                signal_type=SignalType.BUY,
                confidence=buy_result.confidence,
                triggered_conditions=buy_result.triggered_conditions,
            )
        if sell_result.confidence > buy_result.confidence and sell_result.confidence >= self._min_confidence:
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
        triggered_names: list[str] = []

        for cond in conditions:
            try:
                if cond.evaluate(indicators):
                    triggered_weight += cond.weight
                    triggered_names.append(cond.name)
            except (KeyError, ZeroDivisionError, ValueError):
                pass

        confidence = triggered_weight / total_weight if total_weight > 0 else 0.0
        return ConditionResult(
            confidence=confidence,
            triggered_conditions=triggered_names,
        )
