"""EODManager -- end-of-day position squareoff and cleanup.

Handles:
  * Intraday position squareoff at configurable cutoff time (default 15:15 IST)
  * Session cleanup (reset counters, archive positions)
  * P&L finalization
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from .models import OrderRequest, OrderSide, OrderType, Signal

if TYPE_CHECKING:
    from .engine import StrategyExecutionEngine

logger = logging.getLogger(__name__)


def _now_ist() -> datetime:
    """Current time in IST (no DST; India does not observe DST)."""
    utc_now = datetime.now(timezone.utc)
    return utc_now.astimezone(timezone(timedelta(hours=5, minutes=30)))


class EODManager:
    """End-of-day position squareoff and cleanup."""

    def __init__(
        self,
        engine: StrategyExecutionEngine,
        cutoff_hour: int = 15,
        cutoff_minute: int = 15,
    ) -> None:
        self._engine = engine
        self._cutoff_hour = cutoff_hour
        self._cutoff_minute = cutoff_minute
        self._eod_triggered = False

    async def check_eod(self) -> None:
        """Check if we've crossed EOD cutoff, trigger squareoff."""
        if self._eod_triggered:
            return

        now = _now_ist()
        cutoff = now.replace(
            hour=self._cutoff_hour,
            minute=self._cutoff_minute,
            second=0,
            microsecond=0,
        )

        if now >= cutoff:
            logger.info("EOD cutoff reached (%02d:%02d IST), triggering squareoff", now.hour, now.minute)
            self._eod_triggered = True
            await self.squareoff_all()
            await self.cleanup_session()

    async def squareoff_all(self) -> None:
        """Generate SELL signals for all open positions.

        For each open position: long (BUY) -> SELL, short (SELL) -> BUY.
        Creates market orders and publishes via engine.
        """
        count = 0
        for strategy_id, pos in self._engine.portfolio.iter_open_positions():
            if pos.current_qty <= 0:
                continue

            # Opposite side to close
            close_side = OrderSide.SELL if pos.side == OrderSide.BUY else OrderSide.BUY
            price = pos.last_price if pos.last_price > 0 else pos.avg_entry_price
            if price <= 0:
                logger.warning(
                    "[%s] %s: no price for squareoff, skipping",
                    strategy_id,
                    pos.symbol,
                )
                continue

            order = OrderRequest(
                strategy_id=strategy_id,
                symbol=pos.symbol,
                side=close_side,
                quantity=pos.current_qty,
                price=price,
                order_type=OrderType.MARKET,
                tag="eod_squareoff",
            )

            published = await self._engine.publish_order(order)
            if published:
                count += 1
                logger.info(
                    "[%s] EOD squareoff: %s %s qty=%d @ %.2f",
                    strategy_id,
                    close_side.value,
                    pos.symbol,
                    pos.current_qty,
                    price,
                )
            else:
                logger.warning(
                    "[%s] EOD squareoff rejected for %s qty=%d",
                    strategy_id,
                    pos.symbol,
                    pos.current_qty,
                )

        if count > 0:
            logger.info("EOD squareoff: %d orders published", count)

    async def cleanup_session(self) -> None:
        """Archive positions, reset daily counters."""
        self._engine.portfolio.reset_daily()
        self._eod_triggered = True
        logger.info("EOD session cleanup complete: daily counters reset")

    def reset_daily(self) -> None:
        """Reset for next trading day -- must be called at start of session.

        Without this, _eod_triggered stays True and no squareoff will fire
        on subsequent trading days.
        """
        self._eod_triggered = False
        logger.info("EODManager reset for new trading day")
