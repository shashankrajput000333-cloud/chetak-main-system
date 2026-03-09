"""DailyLearner — post-market self-learning feedback loop.

Compares ML predictions vs actual outcomes, detects model degradation,
and generates regime x strategy insights. Pure Q-Logic, zero infra imports.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True, slots=True)
class TradeOutcome:
    """Single trade prediction vs actual result."""

    predicted: int
    actual: int
    regime: str = ""
    strategy: str = ""


@dataclass(frozen=True, slots=True)
class LearningResult:
    """Output of a daily learning analysis."""

    date: date
    accuracy: float
    total_trades: int
    winning_trades: int
    model_degraded: bool
    retrain_triggered: bool
    insights: list[str]


class DailyLearner:
    """Post-market feedback loop that tracks prediction accuracy over time.

    Detects model degradation when accuracy stays below threshold for
    consecutive days, and generates regime x strategy insights.
    """

    def __init__(
        self,
        degradation_threshold: float = 0.45,
        consecutive_days: int = 3,
    ) -> None:
        self._degradation_threshold = degradation_threshold
        self._consecutive_days = consecutive_days
        self._daily_accuracies: list[tuple[date, float]] = []

    @property
    def is_degraded(self) -> bool:
        """True if last N daily accuracies are all below threshold."""
        if len(self._daily_accuracies) < self._consecutive_days:
            return False
        recent = self._daily_accuracies[-self._consecutive_days :]
        return all(acc < self._degradation_threshold for _, acc in recent)

    def analyze(self, d: date, outcomes: list[TradeOutcome]) -> LearningResult:
        """Analyze a day's trade outcomes and return learning result."""
        total = len(outcomes)
        if total == 0:
            self._daily_accuracies.append((d, 0.0))
            return LearningResult(
                date=d,
                accuracy=0.0,
                total_trades=0,
                winning_trades=0,
                model_degraded=self.is_degraded,
                retrain_triggered=False,
                insights=[],
            )

        correct = sum(1 for o in outcomes if o.predicted == o.actual)
        accuracy = correct / total
        winning = sum(1 for o in outcomes if o.actual == 1)

        self._daily_accuracies.append((d, accuracy))

        degraded = self.is_degraded
        retrain = degraded and len(self._daily_accuracies) >= self._consecutive_days

        insights = self._generate_insights(outcomes)

        return LearningResult(
            date=d,
            accuracy=accuracy,
            total_trades=total,
            winning_trades=winning,
            model_degraded=degraded,
            retrain_triggered=retrain,
            insights=insights,
        )

    @staticmethod
    def _generate_insights(outcomes: list[TradeOutcome]) -> list[str]:
        """Group by (regime, strategy) and flag underperformers."""
        groups: dict[tuple[str, str], list[TradeOutcome]] = defaultdict(list)
        for o in outcomes:
            if o.regime and o.strategy:
                groups[(o.regime, o.strategy)].append(o)

        insights: list[str] = []
        for (regime, strategy), group in sorted(groups.items()):
            n = len(group)
            if n < 2:
                continue
            correct = sum(1 for o in group if o.predicted == o.actual)
            acc = correct / n
            if acc < 0.4:
                insights.append(
                    f"{strategy} underperforms in {regime} regime "
                    f"(accuracy={acc:.2f}, n={n})"
                )

        return insights
