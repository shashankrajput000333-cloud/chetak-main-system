"""Tests for Hurst exponent computation (R/S analysis)."""
from __future__ import annotations

import numpy as np

from chetak_strategies.regime.hurst import compute_hurst


class TestComputeHurst:
    """Test compute_hurst() with synthetic series covering all regimes."""

    def test_trending_series_high_hurst(self) -> None:
        """A strongly trending series should have H > 0.6 (persistent)."""
        rng = np.random.default_rng(42)
        # Cumulative sum of biased positive increments -> strong trend
        increments = 0.5 + rng.normal(0, 0.1, size=500)
        prices = np.cumsum(increments) + 100.0
        h = compute_hurst(prices, max_lag=20)
        assert h > 0.6, f"Trending series should have H > 0.6, got {h}"

    def test_random_walk_hurst_near_half(self) -> None:
        """A pure random walk should have H ~ 0.5 (within R/S estimator tolerance).

        R/S has a known small upward bias (Anis-Lloyd, 1976).  Using a larger
        max_lag on a long series reduces this.  We accept 0.35-0.70 as the
        realistic R/S band for a true random walk.
        """
        rng = np.random.default_rng(123)
        increments = rng.normal(0, 1, size=5000)
        prices = np.cumsum(increments) + 1000.0
        h = compute_hurst(prices, max_lag=100)
        assert 0.35 <= h <= 0.70, f"Random walk should have H ~ 0.5, got {h}"

    def test_mean_reverting_series_low_hurst(self) -> None:
        """A mean-reverting (anti-persistent) series should have H < 0.5."""
        rng = np.random.default_rng(99)
        n = 5000
        prices = np.empty(n)
        prices[0] = 100.0
        # Ornstein-Uhlenbeck-like: strong pull toward mean
        mean_level = 100.0
        for i in range(1, n):
            reversion = 0.8 * (mean_level - prices[i - 1])
            prices[i] = prices[i - 1] + reversion + rng.normal(0, 0.5)
        h = compute_hurst(prices, max_lag=100)
        assert h < 0.5, f"Mean-reverting series should have H < 0.5, got {h}"

    def test_short_array_returns_default(self) -> None:
        """Arrays with fewer than 4 elements should return 0.5 default."""
        assert compute_hurst(np.array([100.0])) == 0.5
        assert compute_hurst(np.array([100.0, 101.0])) == 0.5
        assert compute_hurst(np.array([100.0, 101.0, 99.0])) == 0.5

    def test_result_clamped_to_zero_one(self) -> None:
        """Result must always be in [0.0, 1.0]."""
        for seed in range(5):
            rng2 = np.random.default_rng(seed)
            prices = np.cumsum(rng2.normal(0, 1, size=200)) + 500.0
            h = compute_hurst(prices)
            assert 0.0 <= h <= 1.0, f"Hurst must be in [0,1], got {h}"

    def test_max_lag_auto_reduced_for_short_array(self) -> None:
        """When array length < 2*max_lag, max_lag is reduced to len//2."""
        rng = np.random.default_rng(55)
        # 10 elements -> max_lag should be reduced to 5 (10//2)
        prices = np.cumsum(rng.normal(0, 1, size=10)) + 100.0
        h = compute_hurst(prices, max_lag=20)
        # Should not crash and should return a valid float
        assert isinstance(h, float)
        assert 0.0 <= h <= 1.0

    def test_constant_prices_returns_clamped(self) -> None:
        """Constant prices have zero std; blocks should be skipped gracefully."""
        prices = np.full(100, 50.0)
        h = compute_hurst(prices, max_lag=20)
        assert isinstance(h, float)
        assert 0.0 <= h <= 1.0
