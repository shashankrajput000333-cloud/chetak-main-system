"""Backtesting engine. Replays historical data through strategies.

Usage:
    result = await BacktestEngine.run(
        strategy=EMACrossover(fast=9, slow=21),
        symbol="NSE:RELIANCE",
        start="2025-01-01", end="2025-12-31",
        capital=100000, slippage_pct=0.05
    )
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class BacktestConfig:
    """Configuration for a backtest run."""

    strategy_name: str
    strategy_params: dict
    symbol: str
    start_date: str
    end_date: str
    initial_capital: float = 1_000_000.0
    slippage_pct: float = 0.05
    commission_pct: float = 0.03


@dataclass
class Trade:
    """Single trade record."""

    entry_time: str
    exit_time: str
    symbol: str
    side: str
    quantity: int
    entry_price: float
    exit_price: float
    pnl: float
    commission: float


@dataclass
class BacktestResult:
    """Results from a backtest run."""

    config: BacktestConfig
    total_pnl: float = 0.0
    total_trades: int = 0
    win_rate: float = 0.0
    sharpe_ratio: float = 0.0
    sortino_ratio: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_duration_days: int = 0
    profit_factor: float = 0.0
    avg_win: float = 0.0
    avg_loss: float = 0.0
    equity_curve: list[float] = field(default_factory=list)
    trades: list[Trade] = field(default_factory=list)


class BacktestEngine:
    """Backtesting engine. Replays historical data from TimescaleDB through strategies."""

    async def run(self, config: BacktestConfig) -> BacktestResult:
        """Run a backtest.

        Steps:
        1. Load historical data from TimescaleDB (Pod 1) via DataLoader
        2. Initialize strategy with config
        3. Replay data bar-by-bar through strategy
        4. Apply simulated execution (slippage, commission, partial fills)
        5. Compute performance metrics
        6. Return BacktestResult
        """
        logger.info(
            "Starting backtest: %s on %s (%s to %s)",
            config.strategy_name,
            config.symbol,
            config.start_date,
            config.end_date,
        )

        # TODO: Phase 6 implementation
        # - DataLoader: async read from TimescaleDB
        # - StrategyRunner: replay through BaseStrategy.on_tick()
        # - SimulatedExecution: slippage + commission models
        # - PerformanceCalc: Sharpe, Sortino, drawdown, win rate

        return BacktestResult(config=config)
