"""Portfolio backtesting engine -- multi-strategy allocation and aggregation.

Delegates per-strategy execution to :class:`BacktestEngine`, then aggregates
equity curves, computes inter-strategy correlation, diversification ratio,
and portfolio-level performance metrics.

Usage::

    engine = PortfolioBacktestEngine(backtest_engine=BacktestEngine(dsn="..."))
    result = await engine.run(PortfolioBacktestConfig(
        strategies=[
            {"name": "ema_crossover", "params": {"fast": 9}, "symbols": ["NSE:RELIANCE-EQ"]},
            {"name": "rsi_mean_reversion", "params": {}, "symbols": ["NSE:TCS-EQ"]},
        ],
        total_capital=1_000_000,
        allocation="equal_weight",
    ))
"""
from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field

import numpy as np

from .engine import BacktestConfig, BacktestEngine, BacktestResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class PortfolioBacktestConfig:
    """Configuration for a portfolio-level backtest.

    Attributes:
        strategies: List of dicts, each with ``name``, ``params``, ``symbols``.
        total_capital: Total capital to allocate across strategies.
        allocation: ``"equal_weight"`` or ``"risk_parity"``.
        rebalance_frequency: ``"none"``, ``"monthly"``, ``"quarterly"``.
        start_date / end_date: ISO date strings for the backtest window.
        slippage_bps: Slippage applied to each strategy backtest.
    """

    strategies: list[dict] = field(default_factory=list)
    total_capital: float = 1_000_000.0
    allocation: str = "equal_weight"
    rebalance_frequency: str = "none"
    start_date: str = ""
    end_date: str = ""
    slippage_bps: float = 5.0


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------

@dataclass
class PortfolioBacktestResult:
    """Aggregated results from a portfolio backtest.

    Attributes:
        config: The portfolio config used.
        per_strategy_results: Individual :class:`BacktestResult` per strategy.
        aggregate_equity_curve: Summed equity curve across all strategies.
        aggregate_pnl: Sum of per-strategy PnL.
        aggregate_sharpe: Sharpe ratio computed from aggregate equity returns.
        aggregate_max_drawdown: Max drawdown (%) of the aggregate curve.
        correlation_matrix: NxN return-correlation matrix (list of lists).
        diversification_ratio: Weighted avg vol / portfolio vol (>= 1.0).
        weights: Final capital weights per strategy.
        elapsed_ms: Wall-clock time for the full portfolio backtest.
    """

    config: PortfolioBacktestConfig
    per_strategy_results: list[BacktestResult] = field(default_factory=list)
    aggregate_equity_curve: list[float] = field(default_factory=list)
    aggregate_pnl: float = 0.0
    aggregate_sharpe: float = 0.0
    aggregate_max_drawdown: float = 0.0
    correlation_matrix: list[list[float]] = field(default_factory=list)
    diversification_ratio: float = 1.0
    weights: list[float] = field(default_factory=list)
    elapsed_ms: float = 0.0


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class PortfolioBacktestEngine:
    """Multi-strategy portfolio backtesting engine.

    Delegates per-strategy runs to an existing :class:`BacktestEngine`,
    then aggregates the results.
    """

    def __init__(self, backtest_engine: BacktestEngine | None = None, dsn: str = "") -> None:
        self._engine = backtest_engine or BacktestEngine(dsn=dsn)

    async def run(self, config: PortfolioBacktestConfig) -> PortfolioBacktestResult:
        """Execute the portfolio backtest.

        1. Allocate capital per strategy (equal_weight or risk_parity).
        2. Run each strategy via BacktestEngine.
        3. Aggregate equity curves and compute portfolio metrics.
        """
        t0 = time.monotonic()
        n = len(config.strategies)
        if n == 0:
            return PortfolioBacktestResult(config=config)

        # ── 1. Determine capital allocation ───────────────────────────
        if config.allocation == "risk_parity":
            results, weights = await self._risk_parity_run(config)
        else:
            weights = [1.0 / n] * n
            results = await self._run_strategies(config, weights)

        # ── 2. Aggregate equity curves ────────────────────────────────
        agg_equity = _aggregate_equity_curves(results, weights, config.total_capital)
        agg_pnl = sum(r.total_pnl for r in results)

        # ── 3. Compute portfolio-level metrics ────────────────────────
        agg_sharpe = _compute_sharpe_from_equity(agg_equity)
        agg_max_dd = _max_drawdown_pct(agg_equity)
        corr_matrix = _correlation_matrix(results)
        div_ratio = _diversification_ratio(results, weights)

        elapsed = (time.monotonic() - t0) * 1000

        return PortfolioBacktestResult(
            config=config,
            per_strategy_results=results,
            aggregate_equity_curve=agg_equity,
            aggregate_pnl=agg_pnl,
            aggregate_sharpe=round(agg_sharpe, 3),
            aggregate_max_drawdown=round(agg_max_dd, 2),
            correlation_matrix=corr_matrix,
            diversification_ratio=round(div_ratio, 4),
            weights=[round(w, 4) for w in weights],
            elapsed_ms=round(elapsed, 1),
        )

    # ── Internal helpers ──────────────────────────────────────────────

    async def _run_strategies(
        self, config: PortfolioBacktestConfig, weights: list[float],
    ) -> list[BacktestResult]:
        """Run each strategy with the given capital weights."""
        results: list[BacktestResult] = []
        for i, strat in enumerate(config.strategies):
            capital = config.total_capital * weights[i]
            bt_config = BacktestConfig(
                strategy_name=strat["name"],
                strategy_params=strat.get("params", {}),
                symbols=strat.get("symbols", []),
                start_date=config.start_date,
                end_date=config.end_date,
                initial_capital=capital,
                slippage_bps=config.slippage_bps,
            )
            result = await self._engine.run(bt_config)
            results.append(result)
        return results

    async def _risk_parity_run(
        self, config: PortfolioBacktestConfig,
    ) -> tuple[list[BacktestResult], list[float]]:
        """Two-pass risk parity: equal-weight first, then inverse-vol."""
        n = len(config.strategies)
        equal_weights = [1.0 / n] * n

        # First pass: equal weight to estimate volatility
        first_results = await self._run_strategies(config, equal_weights)

        # Compute volatility of each strategy's equity returns
        vols: list[float] = []
        for r in first_results:
            ret = _equity_returns(r.equity_curve)
            vol = float(np.std(ret)) if len(ret) > 1 else 1e-8
            vols.append(max(vol, 1e-8))  # floor to avoid div-by-zero

        # Inverse-volatility weights
        inv_vols = [1.0 / v for v in vols]
        total_inv = sum(inv_vols)
        rp_weights = [iv / total_inv for iv in inv_vols]

        # Second pass: risk-parity weighted
        final_results = await self._run_strategies(config, rp_weights)
        return final_results, rp_weights


# ---------------------------------------------------------------------------
# Pure helper functions
# ---------------------------------------------------------------------------

def _equity_returns(equity: list[float]) -> list[float]:
    """Compute period-over-period returns from an equity curve."""
    if len(equity) < 2:
        return []
    return [
        (equity[i] - equity[i - 1]) / equity[i - 1]
        for i in range(1, len(equity))
        if equity[i - 1] != 0
    ]


def _aggregate_equity_curves(
    results: list[BacktestResult],
    weights: list[float],
    total_capital: float,
) -> list[float]:
    """Sum per-strategy equity curves into a portfolio-level curve.

    Each strategy's equity curve is scaled by its weight relative to
    the initial capital allocation.
    """
    if not results:
        return []

    # Find the minimum length across all curves
    min_len = min(len(r.equity_curve) for r in results)
    if min_len == 0:
        return []

    agg: list[float] = []
    for t in range(min_len):
        total = 0.0
        for i, r in enumerate(results):
            total += r.equity_curve[t]
        agg.append(round(total, 2))
    return agg


def _compute_sharpe_from_equity(
    equity: list[float], risk_free_rate: float = 0.07,
) -> float:
    """Compute annualized Sharpe ratio from equity curve."""
    returns = _equity_returns(equity)
    if len(returns) < 2:
        return 0.0
    arr = np.array(returns)
    daily_rf = risk_free_rate / 252
    excess = arr - daily_rf
    std = float(np.std(excess, ddof=0))
    if std == 0:
        return 0.0
    mean_excess = float(np.mean(excess))
    return mean_excess / std * math.sqrt(252)


def _max_drawdown_pct(equity: list[float]) -> float:
    """Compute max drawdown as a percentage."""
    if len(equity) < 2:
        return 0.0
    peak = equity[0]
    max_dd = 0.0
    for val in equity:
        if val > peak:
            peak = val
        dd = (peak - val) / peak * 100 if peak > 0 else 0.0
        max_dd = max(max_dd, dd)
    return max_dd


def _correlation_matrix(results: list[BacktestResult]) -> list[list[float]]:
    """Compute NxN correlation matrix from equity curve returns.

    Uses numpy's corrcoef for numerical stability.
    """
    n = len(results)
    if n < 2:
        return [[1.0]] if n == 1 else []

    # Build return series (all same length)
    all_returns: list[list[float]] = []
    min_len = min(len(_equity_returns(r.equity_curve)) for r in results)
    if min_len < 2:
        # Not enough data -- return identity
        return [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]

    for r in results:
        ret = _equity_returns(r.equity_curve)[:min_len]
        all_returns.append(ret)

    arr = np.array(all_returns)
    corr = np.corrcoef(arr)
    return [[round(float(corr[i][j]), 4) for j in range(n)] for i in range(n)]


def _diversification_ratio(
    results: list[BacktestResult], weights: list[float],
) -> float:
    """Diversification ratio = weighted avg vol / portfolio vol.

    A ratio > 1 indicates diversification benefit.
    """
    n = len(results)
    if n < 2:
        return 1.0

    # Per-strategy volatility (std of returns)
    vols: list[float] = []
    all_returns: list[list[float]] = []
    min_len = min(len(_equity_returns(r.equity_curve)) for r in results)
    if min_len < 2:
        return 1.0

    for r in results:
        ret = _equity_returns(r.equity_curve)[:min_len]
        all_returns.append(ret)
        vols.append(float(np.std(ret, ddof=0)))

    w = np.array(weights[:n])
    v = np.array(vols)

    # Weighted average volatility
    weighted_avg_vol = float(np.dot(w, v))

    # Portfolio volatility: sqrt(w' * Sigma * w) where Sigma is covariance
    # Use ddof=0 (population) to be consistent with vol calculation above
    ret_matrix = np.array(all_returns)
    cov = np.cov(ret_matrix, ddof=0)
    # For single strategy, cov is scalar
    if cov.ndim == 0:
        return 1.0
    portfolio_var = float(w @ cov @ w)
    portfolio_vol = math.sqrt(max(portfolio_var, 0))

    if portfolio_vol == 0:
        return 1.0
    return weighted_avg_vol / portfolio_vol
