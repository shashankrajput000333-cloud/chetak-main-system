"""Tests for Brinson-Fachler factor attribution."""
from __future__ import annotations

import pytest


class TestBrinsonFachler:
    def test_allocation_effect(self):
        """When we overweight a good sector, allocation effect is positive."""
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={"IT": 0.6, "Finance": 0.4},
            benchmark_weights={"IT": 0.4, "Finance": 0.6},
            portfolio_returns={"IT": 0.05, "Finance": 0.02},
            benchmark_returns={"IT": 0.04, "Finance": 0.03},
        )
        assert result.allocation_effect > 0

    def test_selection_effect(self):
        """When our stock picks beat benchmark in a sector, selection is positive."""
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={"IT": 0.5, "Finance": 0.5},
            benchmark_weights={"IT": 0.5, "Finance": 0.5},
            portfolio_returns={"IT": 0.08, "Finance": 0.03},
            benchmark_returns={"IT": 0.04, "Finance": 0.03},
        )
        assert result.selection_effect > 0
        assert result.allocation_effect == pytest.approx(0.0, abs=1e-10)

    def test_total_active_return_decomposition(self):
        """Allocation + selection + interaction = total active return."""
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={"IT": 0.7, "Finance": 0.3},
            benchmark_weights={"IT": 0.4, "Finance": 0.6},
            portfolio_returns={"IT": 0.10, "Finance": 0.02},
            benchmark_returns={"IT": 0.06, "Finance": 0.04},
        )
        total = result.allocation_effect + result.selection_effect + result.interaction_effect
        assert total == pytest.approx(result.active_return, abs=1e-10)

    def test_empty_sectors(self):
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={}, benchmark_weights={},
            portfolio_returns={}, benchmark_returns={},
        )
        assert result.active_return == 0.0

    def test_single_sector(self):
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={"IT": 1.0},
            benchmark_weights={"IT": 1.0},
            portfolio_returns={"IT": 0.05},
            benchmark_returns={"IT": 0.03},
        )
        assert result.active_return == pytest.approx(0.02, abs=1e-10)
        assert result.selection_effect == pytest.approx(0.02, abs=1e-10)
        assert result.allocation_effect == pytest.approx(0.0, abs=1e-10)

    def test_sector_contributions_returned(self):
        from src.analytics.performance_attribution import brinson_decompose

        result = brinson_decompose(
            portfolio_weights={"IT": 0.6, "Finance": 0.4},
            benchmark_weights={"IT": 0.5, "Finance": 0.5},
            portfolio_returns={"IT": 0.05, "Finance": 0.03},
            benchmark_returns={"IT": 0.04, "Finance": 0.02},
        )
        assert len(result.sectors) == 2
        assert result.sectors[0].sector in ("IT", "Finance")
