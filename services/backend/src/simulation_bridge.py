"""Simulation bridge -- factory functions for cross-service Logic layer access.

These functions provide lazy imports for simulation engines that live in the
simulation service.  The Backend API uses these as thin proxies to delegate
computation to the Logic layer without importing Adapter-layer code.
"""
from __future__ import annotations


def get_backtest_engine():
    """Return a BacktestEngine instance (lazy import)."""
    try:
        from simulation.src.backtesting.engine import BacktestEngine
        return BacktestEngine()
    except ImportError:
        # Fallback stub when simulation package is not on sys.path
        return _BacktestStub()


def get_monte_carlo_simulator():
    """Return a MonteCarloSimulator instance (lazy import)."""
    try:
        from simulation.src.backtesting.monte_carlo import MonteCarloSimulator
        return MonteCarloSimulator()
    except ImportError:
        return _MonteCarloStub()


class _BacktestStub:
    """Stub used when the simulation service is not importable."""

    async def run_backtest(self, **kwargs) -> dict:
        return {"metrics": {}, "status": "stub"}


class _MonteCarloStub:
    """Stub used when the simulation service is not importable.

    Field names match ``MonteCarloResult`` from the simulation service so the
    endpoint mapping layer works identically regardless of which impl runs.
    """

    def run(self, trade_pnls: list[float]):
        from dataclasses import dataclass
        from dataclasses import field as dc_field

        @dataclass
        class _StubResult:
            n_simulations: int = 0
            n_trades: int = 0
            initial_capital: float = 1_000_000.0
            probability_of_ruin: float = 0.0
            median_final_equity: float = 0.0
            mean_final_equity: float = 0.0
            ci_5: float = 0.0
            ci_25: float = 0.0
            ci_50: float = 0.0
            ci_75: float = 0.0
            ci_95: float = 0.0
            median_max_dd: float = 0.0
            p95_max_dd: float = 0.0
            mean_max_dd: float = 0.0
            fan_chart: list = dc_field(default_factory=list)

        return _StubResult(n_trades=len(trade_pnls))
