"""Tests for PyPortfolioOpt wrapper."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


class TestPortfolioOptimizer:
    def _make_returns(self, n_assets: int = 5, n_days: int = 60) -> pd.DataFrame:
        np.random.seed(42)
        return pd.DataFrame(
            np.random.randn(n_days, n_assets) * 0.02,
            columns=[f"strategy_{i}" for i in range(n_assets)],
        )

    def test_hrp_returns_valid_weights(self) -> None:
        pytest.importorskip("pypfopt")
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns()
        weights = opt.optimize_hrp(returns)
        assert isinstance(weights, dict)
        assert len(weights) == 5
        assert all(0 <= w <= 1 for w in weights.values())
        assert abs(sum(weights.values()) - 1.0) < 0.01

    def test_efficient_frontier_max_sharpe(self) -> None:
        pytest.importorskip("pypfopt")
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns()
        weights = opt.optimize_efficient_frontier(returns, target="max_sharpe")
        assert isinstance(weights, dict)
        assert abs(sum(weights.values()) - 1.0) < 0.01

    def test_efficient_frontier_min_vol(self) -> None:
        pytest.importorskip("pypfopt")
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns()
        weights = opt.optimize_efficient_frontier(returns, target="min_volatility")
        assert isinstance(weights, dict)

    def test_black_litterman_with_views(self) -> None:
        pytest.importorskip("pypfopt")
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns()
        views = {"strategy_0": 0.10, "strategy_1": -0.05}
        weights = opt.optimize_black_litterman(returns, views)
        assert isinstance(weights, dict)

    def test_compare_methods(self) -> None:
        pytest.importorskip("pypfopt")
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns()
        comparison = opt.compare_methods(returns)
        assert "hrp" in comparison
        assert "max_sharpe" in comparison

    def test_risk_free_rate_india(self) -> None:
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        assert opt.RISK_FREE_RATE == 0.07  # India 10Y ~7%

    def test_too_few_assets_returns_valid(self) -> None:
        pytest.importorskip("pypfopt")
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        opt = PortfolioOptimizer()
        returns = self._make_returns(n_assets=2, n_days=10)
        weights = opt.optimize_hrp(returns)
        assert len(weights) == 2

    def test_equal_weight_fallback(self) -> None:
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        result = PortfolioOptimizer._equal_weight(pd.Index(["a", "b", "c"]))
        assert len(result) == 3
        assert abs(sum(result.values()) - 1.0) < 1e-10

    def test_equal_weight_empty(self) -> None:
        from chetak_analytics_common.portfolio_optimizer import PortfolioOptimizer

        result = PortfolioOptimizer._equal_weight(pd.Index([]))
        assert result == {}
