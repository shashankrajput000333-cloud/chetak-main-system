"""Strategy statistical validation -- rolling chi-squared test.

For each strategy, maintains a rolling window of signal outcomes.
Tests if the strategy's signal accuracy is statistically different
from random (50% baseline) using a chi-squared goodness-of-fit test.

If the strategy is NOT statistically significant (p-value > alpha),
its sizing multiplier is reduced to ``penalty_multiplier`` (default 0.5).

Q-Logic layer -- pure math, zero infra imports.
"""
from __future__ import annotations

import math
from collections import defaultdict, deque
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """Result of statistical validation for a strategy."""

    strategy_id: str
    total_signals: int
    correct_signals: int
    accuracy: float
    chi_squared: float
    p_value: float
    is_significant: bool
    multiplier: float


class StrategyStatValidator:
    """Rolling chi-squared validation of strategy signal effectiveness.

    For each strategy, tracks whether signals correctly predicted direction.
    Uses a chi-squared goodness-of-fit test (df=1) against 50% baseline
    (i.e., random coin-flip).

    When a strategy is NOT statistically significant (p-value >= alpha),
    the sizing multiplier is reduced. Strategies with insufficient data
    are given a pass-through multiplier of 1.0 (benefit of the doubt).

    Usage::

        validator = StrategyStatValidator()

        # Record outcomes as fills come in
        validator.record_outcome("ema_crossover", signal_direction=1, actual_return=0.005)

        # Get sizing multiplier before sending order
        mult = validator.get_multiplier("ema_crossover")  # 1.0 or 0.5
    """

    def __init__(
        self,
        *,
        window_size: int = 200,
        min_signals: int = 30,
        alpha: float = 0.05,
        penalty_multiplier: float = 0.5,
    ) -> None:
        self._window_size = window_size
        self._min_signals = min_signals
        self._alpha = alpha
        self._penalty = penalty_multiplier
        # Per-strategy rolling history of (was_correct,) booleans
        self._history: dict[str, deque[bool]] = defaultdict(
            lambda: deque(maxlen=window_size)
        )

    @property
    def window_size(self) -> int:
        """Configured rolling window size."""
        return self._window_size

    @property
    def min_signals(self) -> int:
        """Minimum signals before the test is applied."""
        return self._min_signals

    @property
    def alpha(self) -> float:
        """Significance level (default 0.05)."""
        return self._alpha

    def record_outcome(
        self,
        strategy_id: str,
        signal_direction: int,
        actual_return: float,
    ) -> None:
        """Record a signal outcome for statistical tracking.

        Args:
            strategy_id: Strategy identifier.
            signal_direction: +1 for BUY signal, -1 for SELL signal.
            actual_return: Realized return of the trade (positive = profit).
        """
        # A signal is "correct" if BUY + positive return, or SELL + negative return
        signal_positive = signal_direction > 0
        outcome_positive = actual_return > 0
        correct = signal_positive == outcome_positive
        self._history[strategy_id].append(correct)

    def get_multiplier(self, strategy_id: str) -> float:
        """Get sizing multiplier based on statistical significance.

        Returns:
            1.0 if strategy is statistically significant or insufficient data.
            penalty_multiplier (default 0.5) if not significant.
        """
        result = self.validate(strategy_id)
        return result.multiplier

    def validate(self, strategy_id: str) -> ValidationResult:
        """Perform chi-squared validation for a strategy.

        Returns:
            ValidationResult with all statistical details.
        """
        history = self._history.get(strategy_id)
        if not history or len(history) < self._min_signals:
            return ValidationResult(
                strategy_id=strategy_id,
                total_signals=len(history) if history else 0,
                correct_signals=0,
                accuracy=0.0,
                chi_squared=0.0,
                p_value=1.0,
                is_significant=False,
                multiplier=1.0,  # Not enough data -- pass through
            )

        total = len(history)
        correct = sum(1 for was_correct in history if was_correct)
        accuracy = correct / total

        # Chi-squared goodness-of-fit test (df=1) against 50% baseline.
        # H0: strategy accuracy == 0.5 (random)
        # H1: strategy accuracy != 0.5
        expected = total / 2.0
        chi2 = (
            (correct - expected) ** 2 / expected
            + (total - correct - expected) ** 2 / expected
        )

        # P-value from chi-squared distribution with df=1.
        # For df=1, P(X > x) = erfc(sqrt(x/2)) = erfc(sqrt(x) / sqrt(2)).
        # Using the survival function of the standard normal squared.
        p_value = self._chi2_sf(chi2, df=1)

        is_significant = p_value < self._alpha

        # Only apply full multiplier if statistically significant
        # (i.e., strategy IS beating random). Otherwise, penalize.
        multiplier = 1.0 if is_significant else self._penalty

        return ValidationResult(
            strategy_id=strategy_id,
            total_signals=total,
            correct_signals=correct,
            accuracy=accuracy,
            chi_squared=chi2,
            p_value=p_value,
            is_significant=is_significant,
            multiplier=multiplier,
        )

    def get_all_validations(self) -> list[ValidationResult]:
        """Get validation results for all tracked strategies."""
        return [self.validate(sid) for sid in self._history]

    def reset(self, strategy_id: str | None = None) -> None:
        """Reset history for a strategy or all strategies.

        Args:
            strategy_id: If provided, reset only that strategy.
                         If None, reset all strategies.
        """
        if strategy_id:
            self._history.pop(strategy_id, None)
        else:
            self._history.clear()

    @staticmethod
    def _chi2_sf(x: float, *, df: int = 1) -> float:
        """Survival function (1 - CDF) for chi-squared distribution.

        For df=1, the chi-squared distribution is the distribution of Z^2
        where Z ~ N(0,1). The survival function is:
            P(X > x) = erfc(sqrt(x/2))

        For general df, uses the regularized incomplete gamma function
        approximation. Currently only df=1 is supported exactly.

        Args:
            x: Chi-squared test statistic.
            df: Degrees of freedom (only df=1 is exact).

        Returns:
            P-value (probability of observing a value >= x under H0).
        """
        if x <= 0:
            return 1.0
        if df == 1:
            # Exact for df=1: P(chi2 > x) = erfc(sqrt(x/2))
            return math.erfc(math.sqrt(x / 2.0))
        # Fallback for other df (not currently used, but future-proof).
        # Use the regularized upper incomplete gamma function:
        # P(chi2 > x | df) = 1 - gammainc(df/2, x/2)
        # Without scipy, use the series expansion for small df.
        # For now, raise since we only use df=1.
        msg = f"_chi2_sf only supports df=1 exactly, got df={df}"
        raise NotImplementedError(msg)
