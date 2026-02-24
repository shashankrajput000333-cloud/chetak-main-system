"""PortfolioState -- aggregated view across all strategy positions.

Provides a single-pane view of:
  * Total exposure across all strategies
  * Aggregate P&L (realised + unrealised)
  * Per-strategy breakdown
  * Risk budget utilisation
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass, field

from ..metrics import DRAWDOWN, EXPOSURE
from ..models import Position
from .position_manager import PositionManager

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class StrategySnapshot:
    """Point-in-time snapshot of one strategy's positions."""

    strategy_id: str
    open_position_count: int = 0
    total_exposure: float = 0.0
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    total_pnl: float = 0.0


@dataclass(slots=True)
class PortfolioSnapshot:
    """Aggregated portfolio snapshot."""

    strategies: list[StrategySnapshot] = field(default_factory=list)
    total_exposure: float = 0.0
    total_realized_pnl: float = 0.0
    total_unrealized_pnl: float = 0.0
    total_pnl: float = 0.0
    peak_pnl: float = 0.0
    drawdown: float = 0.0


class PortfolioState:
    """Aggregate position state across all strategy managers.

    Usage::

        portfolio = PortfolioState()
        portfolio.register(strategy_id, position_manager)
        snapshot = portfolio.snapshot()
    """

    def __init__(self) -> None:
        self._managers: dict[str, PositionManager] = {}
        self._peak_pnl: float = 0.0

    def register(self, strategy_id: str, manager: PositionManager) -> None:
        self._managers[strategy_id] = manager

    def unregister(self, strategy_id: str) -> None:
        self._managers.pop(strategy_id, None)

    def iter_open_positions(self) -> Iterator[tuple[str, Position]]:
        """Yield (strategy_id, position) for each open position across all strategies."""
        for sid, mgr in self._managers.items():
            for pos in mgr.open_positions:
                yield (sid, pos)

    def snapshot(self) -> PortfolioSnapshot:
        """Compute current portfolio snapshot."""
        strategies: list[StrategySnapshot] = []
        total_exposure = 0.0
        total_realized = 0.0
        total_unrealized = 0.0

        for sid, mgr in self._managers.items():
            exposure = mgr.total_exposure
            realized = mgr.daily_realized_pnl
            unrealized = mgr.total_unrealized_pnl

            strategies.append(
                StrategySnapshot(
                    strategy_id=sid,
                    open_position_count=len(mgr.open_positions),
                    total_exposure=exposure,
                    realized_pnl=realized,
                    unrealized_pnl=unrealized,
                    total_pnl=realized + unrealized,
                )
            )

            total_exposure += exposure
            total_realized += realized
            total_unrealized += unrealized

            # Prometheus per-strategy
            EXPOSURE.labels(strategy_id=sid).set(exposure)

        total_pnl = total_realized + total_unrealized

        # Track peak and drawdown
        if total_pnl > self._peak_pnl:
            self._peak_pnl = total_pnl
        drawdown = self._peak_pnl - total_pnl if self._peak_pnl > 0 else 0.0

        # Prometheus drawdown
        for sid in self._managers:
            DRAWDOWN.labels(strategy_id=sid).set(drawdown)

        return PortfolioSnapshot(
            strategies=strategies,
            total_exposure=total_exposure,
            total_realized_pnl=total_realized,
            total_unrealized_pnl=total_unrealized,
            total_pnl=total_pnl,
            peak_pnl=self._peak_pnl,
            drawdown=drawdown,
        )

    def reset_daily(self) -> None:
        """Reset daily tracking at start of trading day."""
        self._peak_pnl = 0.0
        for mgr in self._managers.values():
            mgr.reset_daily()
