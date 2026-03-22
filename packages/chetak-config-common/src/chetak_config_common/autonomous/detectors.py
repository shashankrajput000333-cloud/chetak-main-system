"""Statistical detectors for autonomous lifecycle management.

Q-Logic layer -- zero I/O, zero external deps. Pure math.
"""
from __future__ import annotations

import logging
import math
from collections import deque

logger = logging.getLogger(__name__)


class CUSUMDetector:
    """Cumulative Sum control chart for persistent shift detection (Page, 1954).

    Tracks the cumulative sum of standardized deviations from a target mean.
    During burnin, accumulates mean and variance. After burnin, computes:
        z = (target_mean - value) / std   (positive when underperforming)
        S_t = max(0, S_{t-1} + z - k)
    Alarm when S_t > h.
    """

    __slots__ = (
        "_k", "_h", "_target_mean", "_burnin",
        "_n", "_sum", "_sum_sq",
        "_score", "_alarmed",
        "_mean", "_std", "_auto_target",
    )

    def __init__(
        self,
        k: float = 0.5,
        h: float = 5.0,
        target_mean: float = 0.0,
        burnin: int = 30,
    ) -> None:
        self._k = k
        self._h = h
        self._target_mean = target_mean
        self._burnin = burnin
        self._auto_target = target_mean == 0.0
        self._n: int = 0
        self._sum: float = 0.0
        self._sum_sq: float = 0.0
        self._score: float = 0.0
        self._alarmed: bool = False
        self._mean: float = 0.0
        self._std: float = 1.0

    @property
    def score(self) -> float:
        return self._score

    @property
    def is_alarmed(self) -> bool:
        return self._alarmed

    def update(self, value: float) -> bool:
        """Add observation. Returns True if alarm triggered."""
        self._n += 1
        self._sum += value
        self._sum_sq += value * value

        if self._n <= self._burnin:
            # Still in burnin phase -- accumulate stats
            if self._n == self._burnin:
                self._mean = self._sum / self._n
                variance = self._sum_sq / self._n - self._mean * self._mean
                self._std = math.sqrt(max(variance, 1e-20))
                if self._auto_target:
                    self._target_mean = self._mean
            return False

        # Post-burnin: compute CUSUM
        z = (self._target_mean - value) / self._std
        self._score = max(0.0, self._score + z - self._k)

        if self._score > self._h:
            self._alarmed = True
            return True
        return False

    def reset(self) -> None:
        """Clear all state."""
        self._n = 0
        self._sum = 0.0
        self._sum_sq = 0.0
        self._score = 0.0
        self._alarmed = False
        self._mean = 0.0
        self._std = 1.0

class SPRTDetector:
    """Sequential Probability Ratio Test for strategy health.

    Tests H0 (strategy working, returns ~ N(h0_mean, sigma^2)) vs
    H1 (strategy broken, returns ~ N(h1_mean, sigma^2)) using Wald
    sequential boundaries.

    On each observation x:
        llr += (x - (h0_mean + h1_mean)/2) * (h0_mean - h1_mean) / sigma^2
    Upper boundary: log((1-beta)/alpha)  -> accept H0 (working)
    Lower boundary: log(beta/(1-alpha))  -> accept H1 (broken)
    """

    __slots__ = (
        "_alpha", "_beta", "_h0_mean", "_h1_mean",
        "_sigma", "_sigma_sq",
        "_upper_boundary", "_lower_boundary",
        "_llr", "_observations", "_decision",
    )

    def __init__(
        self,
        alpha: float = 0.05,
        beta: float = 0.10,
        h0_mean: float = 0.0,
        h1_mean: float = -0.001,
        sigma: float = 0.01,
    ) -> None:
        self._alpha = alpha
        self._beta = beta
        self._h0_mean = h0_mean
        self._h1_mean = h1_mean
        self._sigma = sigma
        self._sigma_sq = sigma * sigma
        # Wald boundaries
        self._upper_boundary = math.log((1.0 - beta) / alpha)
        self._lower_boundary = math.log(beta / (1.0 - alpha))
        self._llr: float = 0.0
        self._observations: int = 0
        self._decision: str = "continue"

    @property
    def log_likelihood_ratio(self) -> float:
        return self._llr

    @property
    def observations(self) -> int:
        return self._observations

    @property
    def decision(self) -> str:
        return self._decision

    def update(self, value: float) -> str:
        """Add observation. Returns decision string.

        Returns:
            "continue": no decision yet
            "accept_h0": strategy is working (H0)
            "accept_h1": strategy is broken (H1)
        """
        if self._decision != "continue":
            return self._decision

        self._observations += 1

        # Log-likelihood ratio increment for normal distributions
        midpoint = (self._h0_mean + self._h1_mean) / 2.0
        mean_diff = self._h0_mean - self._h1_mean
        self._llr += (value - midpoint) * mean_diff / self._sigma_sq

        # Check boundaries
        if self._llr >= self._upper_boundary:
            self._decision = "accept_h0"
        elif self._llr <= self._lower_boundary:
            self._decision = "accept_h1"

        return self._decision

    def reset(self) -> None:
        """Clear all state."""
        self._llr = 0.0
        self._observations = 0
        self._decision = "continue"

# Regime ordering: lower index = lower volatility
_REGIME_ORDER = {
    "low_vol": 0,
    "normal": 1,
    "high_vol": 2,
    "crisis": 3,
}


class VolatilityRegimeDetector:
    """Rolling volatility regime classification with hysteresis.

    Maintains a rolling window of daily returns, computes annualized vol,
    and classifies into one of four regimes: low_vol, normal, high_vol, crisis.

    Hysteresis rules:
        - Tightening (moving to higher vol regime) is immediate.
        - Loosening (moving to lower vol regime) requires hysteresis_days
          consecutive days in the new regime before transitioning.
    """

    _SQRT_252: float = math.sqrt(252)

    __slots__ = (
        "_lookback", "_hysteresis_days", "_thresholds",
        "_returns", "_regime", "_days_in_regime",
        "_annualized_vol", "_pending_regime",
        "_pending_count",
    )

    def __init__(
        self,
        lookback: int = 20,
        hysteresis_days: int = 5,
        thresholds: tuple[float, float, float] = (0.12, 0.20, 0.30),
    ) -> None:
        self._lookback = lookback
        self._hysteresis_days = hysteresis_days
        self._thresholds = thresholds
        self._returns: deque[float] = deque(maxlen=lookback)
        self._regime: str = "normal"
        self._days_in_regime: int = 0
        self._annualized_vol: float = 0.0
        self._pending_regime: str | None = None
        self._pending_count: int = 0

    @property
    def regime(self) -> str:
        return self._regime

    @property
    def annualized_vol(self) -> float:
        return self._annualized_vol

    @property
    def days_in_regime(self) -> int:
        return self._days_in_regime

    def _classify(self, ann_vol: float) -> str:
        """Classify annualized volatility into a regime."""
        low, mid, high = self._thresholds
        if ann_vol < low:
            return "low_vol"
        if ann_vol < mid:
            return "normal"
        if ann_vol < high:
            return "high_vol"
        return "crisis"

    def _compute_vol(self) -> float:
        """Compute annualized volatility from rolling window."""
        n = len(self._returns)
        if n < 2:
            return 0.0
        mean = sum(self._returns) / n
        var = sum((r - mean) ** 2 for r in self._returns) / (n - 1)
        return math.sqrt(max(var, 0.0)) * self._SQRT_252

    def update(self, daily_return: float) -> str:
        """Add a daily return observation and return current regime."""
        self._returns.append(daily_return)

        if len(self._returns) < 2:
            return self._regime

        self._annualized_vol = self._compute_vol()
        raw_regime = self._classify(self._annualized_vol)

        current_order = _REGIME_ORDER[self._regime]
        new_order = _REGIME_ORDER[raw_regime]

        if new_order > current_order:
            # Tightening -- immediate transition
            self._regime = raw_regime
            self._days_in_regime = 1
            self._pending_regime = None
            self._pending_count = 0
        elif new_order < current_order:
            # Loosening -- requires hysteresis
            if self._pending_regime == raw_regime:
                self._pending_count += 1
            else:
                self._pending_regime = raw_regime
                self._pending_count = 1

            if self._pending_count >= self._hysteresis_days:
                self._regime = raw_regime
                self._days_in_regime = 1
                self._pending_regime = None
                self._pending_count = 0
            else:
                self._days_in_regime += 1
        else:
            # Same regime
            self._days_in_regime += 1
            self._pending_regime = None
            self._pending_count = 0

        return self._regime
