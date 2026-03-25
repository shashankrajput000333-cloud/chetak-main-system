"""Strategy Correlation Monitor -- tracks signal correlation between strategies.

Monitors:
  * Signal correlation between active strategies
  * Alerts when correlated signals create risk concentration
  * Portfolio-level diversification score

Runs periodically (every N ticks or every M seconds) to compute
rolling correlation of signals across strategy pairs.
"""
from __future__ import annotations

import logging
import math
from collections import deque
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Rolling window for correlation calculation
DEFAULT_WINDOW = 100


@dataclass(slots=True)
class CorrelationPair:
    """Correlation state between two strategies."""
    strategy_a: str
    strategy_b: str
    correlation: float = 0.0
    sample_count: int = 0


class CorrelationMonitor:
    """Monitor signal correlation between strategies.

    Records signals as +1 (buy), -1 (sell), 0 (hold) per tick,
    then computes rolling Pearson correlation between strategy pairs.

    Usage::

        monitor = CorrelationMonitor(window=100)
        monitor.register("strat_a")
        monitor.register("strat_b")
        monitor.record_signal("strat_a", 1)  # buy
        monitor.record_signal("strat_b", 1)  # buy (correlated!)
        correlations = monitor.compute_correlations()
    """

    def __init__(
        self,
        window: int = DEFAULT_WINDOW,
        alert_threshold: float = 0.8,
    ) -> None:
        self._window = window
        self._alert_threshold = alert_threshold
        # Strategy signal history: deque of +1/-1/0
        self._signals: dict[str, deque[float]] = {}
        self._tick_counter: int = 0

    def register(self, strategy_id: str) -> None:
        """Register a strategy for correlation tracking."""
        self._signals[strategy_id] = deque(maxlen=self._window)

    def unregister(self, strategy_id: str) -> None:
        self._signals.pop(strategy_id, None)

    def record_signal(self, strategy_id: str, direction: float) -> None:
        """Record a signal direction: +1 (buy), -1 (sell), 0 (hold/no signal)."""
        signals = self._signals.get(strategy_id)
        if signals is not None:
            signals.append(direction)

    def record_tick(self) -> None:
        """Record a tick (no signal) for all strategies that didn't signal."""
        self._tick_counter += 1
        for sid, signals in self._signals.items():
            # If no signal was recorded this tick, append 0
            if len(signals) < self._tick_counter:
                signals.append(0.0)

    def compute_correlations(self) -> list[CorrelationPair]:
        """Compute pairwise Pearson correlations between all strategy signal streams."""
        strategy_ids = list(self._signals.keys())
        pairs: list[CorrelationPair] = []

        for i in range(len(strategy_ids)):
            for j in range(i + 1, len(strategy_ids)):
                sid_a = strategy_ids[i]
                sid_b = strategy_ids[j]
                corr = self._pearson(
                    list(self._signals[sid_a]),
                    list(self._signals[sid_b]),
                )
                pairs.append(
                    CorrelationPair(
                        strategy_a=sid_a,
                        strategy_b=sid_b,
                        correlation=corr,
                        sample_count=min(
                            len(self._signals[sid_a]),
                            len(self._signals[sid_b]),
                        ),
                    )
                )

        return pairs

    def check_alerts(self) -> list[CorrelationPair]:
        """Check for high-correlation pairs that exceed the alert threshold."""
        pairs = self.compute_correlations()
        alerts = [p for p in pairs if abs(p.correlation) >= self._alert_threshold]

        for alert in alerts:
            logger.warning(
                "HIGH CORRELATION ALERT: %s <-> %s = %.2f (threshold=%.2f, n=%d)",
                alert.strategy_a,
                alert.strategy_b,
                alert.correlation,
                self._alert_threshold,
                alert.sample_count,
            )

        return alerts

    def diversification_score(self) -> float:
        """Compute portfolio-level diversification score.

        Returns a score between 0 (fully correlated) and 1 (fully diversified).
        Based on the average absolute pairwise correlation.
        """
        pairs = self.compute_correlations()
        if not pairs:
            return 1.0
        avg_abs_corr = sum(abs(p.correlation) for p in pairs) / len(pairs)
        return max(0.0, 1.0 - avg_abs_corr)

    @staticmethod
    def _pearson(x: list[float], y: list[float]) -> float:
        """Compute Pearson correlation coefficient."""
        n = min(len(x), len(y))
        if n < 5:  # need minimum samples
            return 0.0

        # Align to same length
        x = x[-n:]
        y = y[-n:]

        mean_x = sum(x) / n
        mean_y = sum(y) / n

        cov = sum((xi - mean_x) * (yi - mean_y) for xi, yi in zip(x, y, strict=False))
        var_x = sum((xi - mean_x) ** 2 for xi in x)
        var_y = sum((yi - mean_y) ** 2 for yi in y)

        denom = math.sqrt(var_x * var_y)
        if denom == 0:
            return 0.0

        return cov / denom
