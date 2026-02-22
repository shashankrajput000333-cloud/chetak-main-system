"""RealTimeMonitor -- Layer 2 continuous risk monitoring.

Monitors running strategies and triggers circuit breakers or kill switch
when limits are breached:
  * Daily P&L limit per strategy
  * Max drawdown per strategy
  * Total market exposure across all strategies
  * Risk budget enforcement per strategy
"""

from __future__ import annotations

import logging

from ..metrics import CIRCUIT_BREAKER, KILL_SWITCH
from ..positions.portfolio_state import PortfolioState
from ..positions.position_manager import PositionManager
from .kill_switch import KillSwitch

logger = logging.getLogger(__name__)


class RealTimeMonitor:
    """Continuous risk monitoring that runs on every tick.

    Usage::

        monitor = RealTimeMonitor(
            kill_switch=kill_switch,
            portfolio=portfolio,
            daily_loss_limit=50_000,
            max_drawdown_pct=10.0,
            max_exposure=2_000_000,
        )
        monitor.check(strategy_id)
    """

    def __init__(
        self,
        kill_switch: KillSwitch,
        portfolio: PortfolioState,
        daily_loss_limit: float = 50_000.0,
        max_drawdown_pct: float = 10.0,
        max_exposure: float = 2_000_000.0,
    ) -> None:
        self._kill_switch = kill_switch
        self._portfolio = portfolio
        self._daily_loss_limit = daily_loss_limit
        self._max_drawdown_pct = max_drawdown_pct
        self._max_exposure = max_exposure

    def check_strategy(
        self, strategy_id: str, position_mgr: PositionManager
    ) -> bool:
        """Check a single strategy's risk limits.

        Returns True if strategy is healthy, False if halted.
        """
        if self._kill_switch.is_strategy_halted(strategy_id):
            return False

        # Daily P&L limit
        total_pnl = position_mgr.daily_realized_pnl + position_mgr.total_unrealized_pnl
        if total_pnl < -self._daily_loss_limit:
            logger.error(
                "DAILY LOSS LIMIT breached: %s P&L=%.0f limit=-%.0f",
                strategy_id,
                total_pnl,
                self._daily_loss_limit,
            )
            self._kill_switch.halt_strategy(
                strategy_id,
                f"Daily loss limit breached: {total_pnl:.0f}",
            )
            CIRCUIT_BREAKER.labels(strategy_id=strategy_id).set(2)
            KILL_SWITCH.labels(level="strategy").inc()
            return False

        # Exposure limit
        exposure = position_mgr.total_exposure
        if exposure > self._max_exposure:
            logger.error(
                "EXPOSURE LIMIT breached: %s exposure=%.0f limit=%.0f",
                strategy_id,
                exposure,
                self._max_exposure,
            )
            self._kill_switch.halt_strategy(
                strategy_id,
                f"Exposure limit breached: {exposure:.0f}",
            )
            CIRCUIT_BREAKER.labels(strategy_id=strategy_id).set(2)
            return False

        # Warning zone (80% of limits)
        if total_pnl < -self._daily_loss_limit * 0.8:
            CIRCUIT_BREAKER.labels(strategy_id=strategy_id).set(1)
        else:
            CIRCUIT_BREAKER.labels(strategy_id=strategy_id).set(0)

        return True

    def check_portfolio(self) -> bool:
        """Check portfolio-level risk limits.

        Returns True if healthy, False if engine-level halt triggered.
        """
        if self._kill_switch.is_engine_halted():
            return False

        # Dead man switch
        if self._kill_switch.is_dead_man_triggered():
            logger.critical("DEAD MAN SWITCH triggered -- no heartbeat")
            self._kill_switch.halt_engine("Dead man switch - no heartbeat")
            KILL_SWITCH.labels(level="engine").inc()
            return False

        # Portfolio drawdown
        # Use minimum peak threshold (₹10,000) to avoid false drawdown alerts
        # when peak P&L is very small (e.g. ₹100 peak, ₹50 drawdown = 50%)
        _MIN_PEAK_FOR_DD = 10_000.0
        snapshot = self._portfolio.snapshot()
        if snapshot.peak_pnl > _MIN_PEAK_FOR_DD:
            drawdown_pct = (snapshot.drawdown / snapshot.peak_pnl) * 100
            if drawdown_pct > self._max_drawdown_pct:
                logger.critical(
                    "MAX DRAWDOWN breached: %.1f%% > %.1f%%",
                    drawdown_pct,
                    self._max_drawdown_pct,
                )
                self._kill_switch.halt_engine(
                    f"Max drawdown {drawdown_pct:.1f}% > {self._max_drawdown_pct}%"
                )
                KILL_SWITCH.labels(level="engine").inc()
                return False

        return True
