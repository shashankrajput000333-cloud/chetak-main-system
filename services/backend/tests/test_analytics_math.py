"""Tests for analytics math helpers — Sharpe, Sortino, drawdown, histogram."""
from __future__ import annotations

import pytest

from src.services.impl.analytics_service import (
    compute_drawdown,
    compute_histogram,
    compute_time_of_day,
    sharpe,
    sortino,
)


class TestSharpe:
    def test_empty_returns(self):
        assert sharpe([]) == 0.0

    def test_single_return(self):
        assert sharpe([0.01]) == 0.0

    def test_positive_returns(self):
        # Needs non-zero variance for Sharpe to be non-zero
        returns = [0.01, 0.02, 0.015, 0.025, 0.01] * 6  # 30 returns with variance
        result = sharpe(returns)
        assert result > 0

    def test_negative_returns(self):
        returns = [-0.01, -0.02, -0.015, -0.025, -0.01] * 6
        result = sharpe(returns)
        assert result < 0

    def test_zero_std(self):
        returns = [0.0] * 10
        assert sharpe(returns) == 0.0

    def test_mixed_returns(self):
        returns = [0.02, -0.01, 0.015, -0.005, 0.01]
        result = sharpe(returns)
        assert isinstance(result, float)


class TestSortino:
    def test_empty_returns(self):
        assert sortino([]) == 0.0

    def test_no_downside(self):
        returns = [0.01, 0.02, 0.03]
        assert sortino(returns) == 0.0  # no negative returns → denominator zero

    def test_only_negative(self):
        returns = [-0.01, -0.02, -0.03]
        result = sortino(returns)
        assert result < 0

    def test_mixed_returns(self):
        returns = [0.02, -0.01, 0.015, -0.005, 0.01]
        result = sortino(returns)
        assert isinstance(result, float)


class TestDrawdown:
    def test_empty(self):
        result = compute_drawdown({})
        assert result.max_drawdown_pct == 0.0

    def test_monotonic_increase(self):
        daily_pnl = {"2026-03-01": 100, "2026-03-02": 200, "2026-03-03": 150}
        result = compute_drawdown(daily_pnl)
        assert result.max_drawdown_pct == 0.0  # never drawdown if always positive cumulative

    def test_drawdown_calculation(self):
        daily_pnl = {
            "2026-03-01": 1000,
            "2026-03-02": -200,
            "2026-03-03": -300,
            "2026-03-04": 100,
        }
        result = compute_drawdown(daily_pnl)
        assert result.max_drawdown_pct < 0
        assert len(result.dates) == 4
        assert len(result.underwater_curve) == 4
        assert result.peak_value > 0

    def test_full_recovery(self):
        daily_pnl = {
            "2026-03-01": 1000,
            "2026-03-02": -500,
            "2026-03-03": 1000,
        }
        result = compute_drawdown(daily_pnl)
        assert result.current_drawdown_pct == 0.0  # fully recovered

    def test_dates_sorted(self):
        daily_pnl = {"2026-03-03": 10, "2026-03-01": 20, "2026-03-02": 30}
        result = compute_drawdown(daily_pnl)
        assert result.dates == ["2026-03-01", "2026-03-02", "2026-03-03"]


class TestHistogram:
    def test_empty(self):
        result = compute_histogram([])
        assert result["bins"] == []

    def test_all_zeros(self):
        result = compute_histogram([0.0, 0.0, 0.0])
        assert result["bins"] == []

    def test_single_value(self):
        result = compute_histogram([100.0, 100.0])
        assert len(result["bins"]) == 1

    def test_normal_distribution(self):
        pnls = list(range(-50, 51))  # -50 to 50
        result = compute_histogram(pnls, num_bins=10)
        assert len(result["bins"]) == 10
        total = sum(b["count"] for b in result["bins"])
        assert total == 100  # excludes 0.0

    def test_mean_median(self):
        pnls = [10.0, 20.0, 30.0]
        result = compute_histogram(pnls, num_bins=3)
        assert result["mean"] == 20.0
        assert result["median"] == 20.0


class TestTimeOfDay:
    def test_empty(self):
        result = compute_time_of_day([])
        assert len(result) == 7  # hours 9-15

    def test_all_hours_present(self):
        result = compute_time_of_day([])
        hours = [e["hour"] for e in result]
        assert hours == [9, 10, 11, 12, 13, 14, 15]
