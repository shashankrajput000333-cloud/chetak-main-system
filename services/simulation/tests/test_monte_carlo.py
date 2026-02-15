"""Tests for Monte Carlo simulation engine."""
from __future__ import annotations

import pytest

from src.backtesting.monte_carlo import MonteCarloConfig, MonteCarloResult, MonteCarloSimulator


class TestMonteCarloSimulator:
    def test_basic_run(self):
        config = MonteCarloConfig(n_simulations=100, initial_capital=100_000, seed=42)
        mc = MonteCarloSimulator(config=config)
        pnls = [100, -50, 200, -30, 150, -80, 120, 60, -40, 300]
        result = mc.run(pnls)

        assert isinstance(result, MonteCarloResult)
        assert result.n_simulations == 100
        assert result.n_trades == 10
        assert result.initial_capital == 100_000

    def test_probability_of_ruin_bounds(self):
        config = MonteCarloConfig(n_simulations=200, initial_capital=100_000, seed=42)
        mc = MonteCarloSimulator(config=config)
        pnls = [100, -50, 200, -30, 150, -80, 120, 60, -40, 300]
        result = mc.run(pnls)

        assert 0 <= result.probability_of_ruin <= 1.0

    def test_confidence_intervals_ordered(self):
        config = MonteCarloConfig(n_simulations=500, initial_capital=100_000, seed=42)
        mc = MonteCarloSimulator(config=config)
        pnls = [100, -50, 200, -30, 150] * 20  # 100 trades
        result = mc.run(pnls)

        # CI percentiles should be ordered: p5 <= p25 <= p50 <= p75 <= p95
        assert result.ci_5 <= result.ci_25
        assert result.ci_25 <= result.ci_50
        assert result.ci_50 <= result.ci_75
        assert result.ci_75 <= result.ci_95

    def test_fan_chart_populated(self):
        config = MonteCarloConfig(n_simulations=50, initial_capital=100_000, seed=42)
        mc = MonteCarloSimulator(config=config)
        pnls = [100, -50, 200, -30, 150]
        result = mc.run(pnls)

        assert len(result.fan_chart) > 0
        # Each point should have required keys
        for point in result.fan_chart:
            assert "step" in point
            assert "p5" in point
            assert "p50" in point
            assert "p95" in point

    def test_deterministic_with_seed(self):
        config = MonteCarloConfig(n_simulations=100, initial_capital=100_000, seed=42)
        pnls = [100, -50, 200, -30, 150]

        mc1 = MonteCarloSimulator(config=config)
        result1 = mc1.run(pnls)

        mc2 = MonteCarloSimulator(config=config)
        result2 = mc2.run(pnls)

        assert result1.median_final_equity == result2.median_final_equity
        assert result1.probability_of_ruin == result2.probability_of_ruin

    def test_too_few_trades(self):
        mc = MonteCarloSimulator()
        result = mc.run([100])  # Only 1 trade, needs >= 2

        assert result.n_simulations == 0
        assert result.n_trades == 1

    def test_all_losses_high_ruin(self):
        config = MonteCarloConfig(
            n_simulations=200,
            initial_capital=1_000,
            ruin_threshold_pct=50.0,
            seed=42,
        )
        mc = MonteCarloSimulator(config=config)
        # All losses should give high probability of ruin
        pnls = [-100] * 20
        result = mc.run(pnls)

        assert result.probability_of_ruin > 0.5

    def test_all_wins_zero_ruin(self):
        config = MonteCarloConfig(
            n_simulations=200,
            initial_capital=100_000,
            ruin_threshold_pct=50.0,
            seed=42,
        )
        mc = MonteCarloSimulator(config=config)
        pnls = [100] * 20
        result = mc.run(pnls)

        assert result.probability_of_ruin == 0.0

    def test_equity_distribution_populated(self):
        config = MonteCarloConfig(n_simulations=100, initial_capital=100_000, seed=42)
        mc = MonteCarloSimulator(config=config)
        pnls = [100, -50, 200, -30, 150] * 10
        result = mc.run(pnls)

        assert len(result.equity_distribution) > 0
        # Should be sorted
        assert result.equity_distribution == sorted(result.equity_distribution)

    def test_drawdown_metrics(self):
        config = MonteCarloConfig(n_simulations=200, initial_capital=100_000, seed=42)
        mc = MonteCarloSimulator(config=config)
        pnls = [100, -50, 200, -30, 150, -200, 100] * 5
        result = mc.run(pnls)

        assert result.median_max_dd >= 0
        assert result.p95_max_dd >= result.median_max_dd
        assert result.mean_max_dd >= 0
