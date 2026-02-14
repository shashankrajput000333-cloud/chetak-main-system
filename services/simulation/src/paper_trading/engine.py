"""Paper trading engine. Simulated execution against live market data.

Uses the same BaseStrategy interface as live trading (Pod 6).
Subscribes to live tick streams from Redis (Pod 2).
Orders go to SimulatedOMS instead of real broker.
Switch via config: EXECUTION_MODE=paper
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class VirtualPosition:
    """Simulated position in paper trading."""

    symbol: str
    quantity: int = 0
    avg_price: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0


@dataclass
class VirtualPortfolio:
    """Paper trading portfolio state."""

    initial_capital: float = 1_000_000.0
    available_capital: float = 1_000_000.0
    positions: dict[str, VirtualPosition] = field(default_factory=dict)
    total_pnl: float = 0.0
    trade_count: int = 0


class PaperTradingEngine:
    """Paper trading engine with simulated OMS.

    Identical strategy execution to live (Pod 6), but with:
    - SimulatedOMS instead of real broker routing
    - Virtual portfolio tracking
    - Realistic slippage and latency modeling
    """

    def __init__(self, initial_capital: float = 1_000_000.0) -> None:
        self.portfolio = VirtualPortfolio(
            initial_capital=initial_capital,
            available_capital=initial_capital,
        )

    async def start(self) -> None:
        """Start paper trading.

        1. Connect to Redis (Pod 2) tick streams
        2. Load strategy configs
        3. Start tick evaluation loop (same as Pod 6)
        4. Route orders to SimulatedOMS
        """
        logger.info("Paper trading engine starting with capital %.0f", self.portfolio.initial_capital)
        # TODO: Phase 6 implementation

    async def stop(self) -> None:
        """Stop paper trading, save results."""
        logger.info("Paper trading engine stopped. P&L: %.2f", self.portfolio.total_pnl)
