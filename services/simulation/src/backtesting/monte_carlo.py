"""Monte Carlo simulation -- trade reshuffling for risk estimation.

Reshuffles historical trade returns to generate N equity curves,
then computes:
  - Probability of ruin (equity dropping below threshold)
  - Confidence intervals on annual return
  - Expected max drawdown distribution
  - Fan chart data (percentile bands at each trade step)
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class MonteCarloConfig:
    """Configuration for Monte Carlo simulation."""

    n_simulations: int = 1000
    initial_capital: float = 1_000_000.0
    ruin_threshold_pct: float = 50.0  # equity drops below this % of initial
    confidence_levels: list[float] = field(default_factory=lambda: [0.05, 0.25, 0.50, 0.75, 0.95])
    seed: int = 42


@dataclass
class MonteCarloResult:
    """Results from Monte Carlo simulation."""

    n_simulations: int
    n_trades: int
    initial_capital: float
    # Probability of ruin
    probability_of_ruin: float = 0.0  # 0.0 to 1.0
    ruin_threshold_pct: float = 50.0
    # Return distribution
    median_final_equity: float = 0.0
    mean_final_equity: float = 0.0
    std_final_equity: float = 0.0
    # Confidence intervals on final equity
    ci_5: float = 0.0
    ci_25: float = 0.0
    ci_50: float = 0.0  # median
    ci_75: float = 0.0
    ci_95: float = 0.0
    # Return confidence intervals (annualized %)
    return_ci_5: float = 0.0
    return_ci_50: float = 0.0
    return_ci_95: float = 0.0
    # Max drawdown distribution
    median_max_dd: float = 0.0
    p95_max_dd: float = 0.0  # 95th percentile worst case
    mean_max_dd: float = 0.0
    # Fan chart data: at each trade step, percentile values
    fan_chart: list[dict[str, float]] = field(default_factory=list)
    # Distribution of final equities (for histogram)
    equity_distribution: list[float] = field(default_factory=list)


class MonteCarloSimulator:
    """Monte Carlo simulation via trade reshuffling.

    Usage::

        mc = MonteCarloSimulator(config=MonteCarloConfig(n_simulations=2000))
        result = mc.run(trade_pnls=[-100, 200, -50, 300, ...])
    """

    def __init__(self, config: MonteCarloConfig | None = None) -> None:
        self._config = config or MonteCarloConfig()

    def run(self, trade_pnls: list[float]) -> MonteCarloResult:
        """Run Monte Carlo simulation by reshuffling trade P&Ls.

        Args:
            trade_pnls: List of individual trade P&L values (₹).

        Returns:
            MonteCarloResult with full distribution analysis.
        """
        cfg = self._config
        n = len(trade_pnls)
        if n < 2:
            return MonteCarloResult(
                n_simulations=0,
                n_trades=n,
                initial_capital=cfg.initial_capital,
            )

        rng = np.random.default_rng(cfg.seed)
        pnl_array = np.array(trade_pnls, dtype=np.float64)

        # Storage for sim results
        final_equities = np.empty(cfg.n_simulations)
        max_drawdowns = np.empty(cfg.n_simulations)
        ruin_count = 0
        ruin_threshold = cfg.initial_capital * (cfg.ruin_threshold_pct / 100)

        # Fan chart: track equity at each trade step across all sims
        equity_matrix = np.empty((cfg.n_simulations, n + 1))

        for sim_idx in range(cfg.n_simulations):
            # Shuffle trade order
            shuffled = rng.permutation(pnl_array)

            # Build equity curve
            equity = np.empty(n + 1)
            equity[0] = cfg.initial_capital
            for i in range(n):
                equity[i + 1] = equity[i] + shuffled[i]

            equity_matrix[sim_idx] = equity
            final_equities[sim_idx] = equity[-1]

            # Max drawdown
            peak = np.maximum.accumulate(equity)
            dd = (peak - equity) / np.maximum(peak, 1e-10) * 100
            max_drawdowns[sim_idx] = np.max(dd)

            # Ruin check
            if np.min(equity) <= ruin_threshold:
                ruin_count += 1

        # ── Compute results ───────────────────────────────────────────
        prob_ruin = ruin_count / cfg.n_simulations

        # Equity distribution
        ci_5 = float(np.percentile(final_equities, 5))
        ci_25 = float(np.percentile(final_equities, 25))
        ci_50 = float(np.percentile(final_equities, 50))
        ci_75 = float(np.percentile(final_equities, 75))
        ci_95 = float(np.percentile(final_equities, 95))

        # Annualized returns (assuming 252 trading days / year, ~1 trade per day)
        trades_per_year = min(252, n)
        returns = (final_equities - cfg.initial_capital) / cfg.initial_capital
        annual_factor = trades_per_year / n if n > 0 else 1
        annualized_returns = returns * annual_factor * 100

        # Drawdown distribution
        median_dd = float(np.percentile(max_drawdowns, 50))
        p95_dd = float(np.percentile(max_drawdowns, 95))
        mean_dd = float(np.mean(max_drawdowns))

        # Fan chart: percentiles at each trade step
        fan_chart = []
        for step in range(n + 1):
            step_equities = equity_matrix[:, step]
            fan_chart.append({
                "step": step,
                "p5": round(float(np.percentile(step_equities, 5)), 2),
                "p25": round(float(np.percentile(step_equities, 25)), 2),
                "p50": round(float(np.percentile(step_equities, 50)), 2),
                "p75": round(float(np.percentile(step_equities, 75)), 2),
                "p95": round(float(np.percentile(step_equities, 95)), 2),
            })

        # Subsample fan chart if too many points
        if len(fan_chart) > 500:
            step_size = max(1, len(fan_chart) // 500)
            fan_chart = fan_chart[::step_size]

        return MonteCarloResult(
            n_simulations=cfg.n_simulations,
            n_trades=n,
            initial_capital=cfg.initial_capital,
            probability_of_ruin=round(prob_ruin, 4),
            ruin_threshold_pct=cfg.ruin_threshold_pct,
            median_final_equity=round(ci_50, 2),
            mean_final_equity=round(float(np.mean(final_equities)), 2),
            std_final_equity=round(float(np.std(final_equities)), 2),
            ci_5=round(ci_5, 2),
            ci_25=round(ci_25, 2),
            ci_50=round(ci_50, 2),
            ci_75=round(ci_75, 2),
            ci_95=round(ci_95, 2),
            return_ci_5=round(float(np.percentile(annualized_returns, 5)), 2),
            return_ci_50=round(float(np.percentile(annualized_returns, 50)), 2),
            return_ci_95=round(float(np.percentile(annualized_returns, 95)), 2),
            median_max_dd=round(median_dd, 2),
            p95_max_dd=round(p95_dd, 2),
            mean_max_dd=round(mean_dd, 2),
            fan_chart=fan_chart,
            equity_distribution=sorted(round(float(e), 2) for e in final_equities[::max(1, cfg.n_simulations // 100)]),
        )
