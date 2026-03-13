"""Portfolio optimization via PyPortfolioOpt.

Wraps HRP, Efficient Frontier, and Black-Litterman for strategy allocation.
Pure Q-Logic — PyPortfolioOpt is a math library, no I/O.
Risk-free rate: 7% (India 10Y government bond yield).

Usage:
    optimizer = PortfolioOptimizer()
    weights = optimizer.optimize_hrp(returns_df)  # Most robust for small portfolios
"""
from __future__ import annotations

import logging

import pandas as pd

logger = logging.getLogger(__name__)


class PortfolioOptimizer:
    """Strategy allocation via PyPortfolioOpt.

    Three optimization methods:
    - HRP: No covariance inversion needed. Best for <50 assets, short history.
    - Efficient Frontier: Classic Markowitz. Needs stable covariance.
    - Black-Litterman: Incorporates quant views (backtest Sharpe ratios).

    Falls back to equal weight if optimization fails.
    """

    RISK_FREE_RATE: float = 0.07  # India 10Y ~7%

    def optimize_hrp(self, returns: pd.DataFrame) -> dict[str, float]:
        """Hierarchical Risk Parity — most robust for our use case."""
        try:
            from pypfopt import HRPOpt

            hrp = HRPOpt(returns)
            weights = hrp.optimize()
            return dict(weights)
        except Exception:
            logger.exception("HRP optimization failed, falling back to equal weight")
            return self._equal_weight(returns.columns)

    def optimize_efficient_frontier(
        self,
        returns: pd.DataFrame,
        target: str = "max_sharpe",
    ) -> dict[str, float]:
        """Mean-Variance Optimization with Ledoit-Wolf shrinkage."""
        try:
            from pypfopt import EfficientFrontier, expected_returns, risk_models

            mu = expected_returns.mean_historical_return(
                returns,
                compounding=True,
                frequency=252,
            )
            cov = risk_models.CovarianceShrinkage(returns).ledoit_wolf()
            ef = EfficientFrontier(mu, cov, weight_bounds=(0, 1))

            if target == "max_sharpe":
                ef.max_sharpe(risk_free_rate=self.RISK_FREE_RATE)
            elif target == "min_volatility":
                ef.min_volatility()
            elif target == "max_quadratic_utility":
                ef.max_quadratic_utility(risk_aversion=2.5)
            else:
                ef.max_sharpe(risk_free_rate=self.RISK_FREE_RATE)

            return ef.clean_weights()
        except Exception:
            logger.exception("EF optimization failed, falling back to equal weight")
            return self._equal_weight(returns.columns)

    def optimize_black_litterman(
        self,
        returns: pd.DataFrame,
        views: dict[str, float],
        view_confidences: list[float] | None = None,
    ) -> dict[str, float]:
        """Black-Litterman with quant views from backtest/live Sharpe."""
        try:
            from pypfopt import BlackLittermanModel, EfficientFrontier, risk_models

            cov = risk_models.CovarianceShrinkage(returns).ledoit_wolf()
            omega = "idzorek" if view_confidences else "default"
            bl = BlackLittermanModel(
                cov,
                absolute_views=views,
                omega=omega,
                view_confidences=view_confidences,
                tau=0.05,
            )
            bl_returns = bl.bl_returns()
            ef = EfficientFrontier(bl_returns, cov)
            ef.max_sharpe(risk_free_rate=self.RISK_FREE_RATE)
            return ef.clean_weights()
        except Exception:
            logger.exception("BL optimization failed, falling back to HRP")
            return self.optimize_hrp(returns)

    def compare_methods(self, returns: pd.DataFrame) -> dict[str, dict[str, float]]:
        """Compare all optimization methods side-by-side."""
        return {
            "hrp": self.optimize_hrp(returns),
            "max_sharpe": self.optimize_efficient_frontier(returns, "max_sharpe"),
            "min_volatility": self.optimize_efficient_frontier(
                returns, "min_volatility"
            ),
        }

    @staticmethod
    def _equal_weight(columns: pd.Index) -> dict[str, float]:
        n = len(columns)
        if n == 0:
            return {}
        w = 1.0 / n
        return {col: w for col in columns}
