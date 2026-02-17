"""Tests for chetak_analytics_common.metrics."""
from __future__ import annotations

import math

import pytest

from chetak_analytics_common.metrics import (
    consecutive_streaks,
    expectancy,
    max_drawdown_abs,
    max_drawdown_pct,
    profit_factor,
    sharpe_ratio,
    win_rate,
)


# ── sharpe_ratio ──────────────────────────────────────────────────────


class TestSharpeRatio:
    def test_insufficient_data(self) -> None:
        assert sharpe_ratio([]) == 0.0
        assert sharpe_ratio([0.01]) == 0.0

    def test_constant_returns(self) -> None:
        # Std = 0 -> Sharpe = 0
        assert sharpe_ratio([100.0] * 20) == 0.0

    def test_positive_returns_sample_variance(self) -> None:
        returns = [0.01, 0.02, 0.015, 0.01, 0.025, 0.012, 0.018, 0.02, 0.014, 0.016]
        result = sharpe_ratio(returns, risk_free_rate=0.0, sample_variance=True)
        assert result > 0

    def test_risk_free_rate_reduces_sharpe(self) -> None:
        returns = [0.01, 0.02, 0.015, 0.01, 0.025]
        s_no_rf = sharpe_ratio(returns, risk_free_rate=0.0)
        s_with_rf = sharpe_ratio(returns, risk_free_rate=0.06)
        assert s_with_rf < s_no_rf

    def test_population_vs_sample_variance(self) -> None:
        returns = [0.01, 0.02, 0.015, 0.01, 0.025]
        s_sample = sharpe_ratio(returns, sample_variance=True)
        s_population = sharpe_ratio(returns, sample_variance=False)
        # Sample variance (n-1) gives larger std, so lower Sharpe
        assert s_sample < s_population

    def test_annualization_factor(self) -> None:
        returns = [0.01, 0.02, 0.015, 0.01, 0.025]
        s_daily = sharpe_ratio(returns, periods_per_year=252)
        s_weekly = sharpe_ratio(returns, periods_per_year=52)
        # Daily annualization amplifies more than weekly
        assert abs(s_daily) > abs(s_weekly)

    def test_known_value(self) -> None:
        # 20 returns of alternating 100 and 200 -> mean=150, std calculable
        returns = [100.0 + (i % 2) * 100 for i in range(20)]
        mean = sum(returns) / 20
        var = sum((r - mean) ** 2 for r in returns) / 19  # sample
        std = math.sqrt(var)
        expected = (mean / std) * math.sqrt(252)
        assert sharpe_ratio(returns, risk_free_rate=0.0) == pytest.approx(expected, rel=1e-9)


# ── max_drawdown_pct ──────────────────────────────────────────────────


class TestMaxDrawdownPct:
    def test_empty(self) -> None:
        assert max_drawdown_pct([]) == 0.0

    def test_monotonic_up(self) -> None:
        assert max_drawdown_pct([100, 200, 300, 400]) == 0.0

    def test_simple_drawdown(self) -> None:
        # Peak 200, trough 100 -> 50% drawdown
        result = max_drawdown_pct([100, 200, 100])
        assert result == pytest.approx(50.0)

    def test_multiple_drawdowns(self) -> None:
        # Peak 300, trough 150 (50%), then peak 400, trough 360 (10%)
        curve = [100, 200, 300, 150, 250, 400, 360]
        assert max_drawdown_pct(curve) == pytest.approx(50.0)


# ── max_drawdown_abs ──────────────────────────────────────────────────


class TestMaxDrawdownAbs:
    def test_empty(self) -> None:
        dd, peak = max_drawdown_abs([])
        assert dd == 0.0
        assert peak == 0.0

    def test_monotonic_up(self) -> None:
        dd, peak = max_drawdown_abs([100, 200, 300])
        assert dd == 0.0
        assert peak == 300

    def test_simple_drawdown(self) -> None:
        dd, peak = max_drawdown_abs([0, 200, 50])
        assert dd == 150
        assert peak == 200


# ── profit_factor ──────────────────────────────────────────────────────


class TestProfitFactor:
    def test_no_trades(self) -> None:
        assert profit_factor(0, 0) == 0.0

    def test_no_losses(self) -> None:
        assert profit_factor(1000, 0) == float("inf")

    def test_no_profits(self) -> None:
        assert profit_factor(0, 500) == 0.0

    def test_normal(self) -> None:
        assert profit_factor(1000, 500) == pytest.approx(2.0)


# ── win_rate ──────────────────────────────────────────────────────────


class TestWinRate:
    def test_no_trades(self) -> None:
        assert win_rate(0, 0) == 0.0

    def test_all_winners(self) -> None:
        assert win_rate(10, 10) == pytest.approx(1.0)

    def test_mixed(self) -> None:
        assert win_rate(7, 10) == pytest.approx(0.7)


# ── expectancy ────────────────────────────────────────────────────────


class TestExpectancy:
    def test_no_trades(self) -> None:
        assert expectancy(0, 0) == 0.0

    def test_positive(self) -> None:
        assert expectancy(500, 10) == pytest.approx(50.0)

    def test_negative(self) -> None:
        assert expectancy(-200, 10) == pytest.approx(-20.0)


# ── consecutive_streaks ──────────────────────────────────────────────


class TestConsecutiveStreaks:
    def test_empty(self) -> None:
        assert consecutive_streaks([]) == (0, 0)

    def test_all_wins(self) -> None:
        assert consecutive_streaks([10, 20, 30]) == (3, 0)

    def test_all_losses(self) -> None:
        assert consecutive_streaks([-10, -20, -30]) == (0, 3)

    def test_mixed(self) -> None:
        pnls = [10, 20, -5, -10, -15, 30, 40]
        wins, losses = consecutive_streaks(pnls)
        assert wins == 2
        assert losses == 3
