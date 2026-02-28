"""OMS Daily Loss Guard -- defense-in-depth P&L limit with active enforcement.

QCLAW: Q-Logic layer (receives redis_manager as parameter, no direct infra imports).

Reads ``engine:daily_pnl`` key from Redis DB 2 (written by brain every 5s).
Fail-open on missing data or Redis errors. Fail-closed on confirmed breach.

Active mode: fires ``on_breach`` callback once per breach event. Gateway wires
this to activate kill switch + cancel all orders (SRP: guard detects, gateway acts).
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from ..models import OrderAckFactory

logger = logging.getLogger(__name__)

# Callback type: (current_pnl, limit) -> None
OnBreachCallback = Callable[[float, float], Awaitable[None]]


class DailyLossGuard:
    """Blocks new orders when engine-reported daily loss exceeds limit.

    Design:
      - Fail-open: missing key or Redis error -> allow (engine may be starting)
      - Fail-closed: confirmed loss > limit -> reject
      - Active: fires on_breach callback once per breach (SRP: guard reports, caller acts)
    """

    def __init__(
        self,
        daily_loss_limit: float = 50_000.0,
        on_breach: OnBreachCallback | None = None,
    ) -> None:
        self._limit = daily_loss_limit
        self._on_breach = on_breach
        self._breach_fired = False

    def reset_daily(self) -> None:
        """Reset breach flag for new trading day."""
        self._breach_fired = False

    async def check(self, request, redis_manager) -> object | None:
        """Return rejection OrderAck if daily loss exceeded, else None."""
        try:
            engine_redis = await redis_manager.get(2)
            raw = await engine_redis.get("engine:daily_pnl")
            if raw is None:
                return None  # No data -- fail-open
            daily_pnl = float(raw)
            if daily_pnl < -self._limit:
                # Fire breach callback once
                if not self._breach_fired and self._on_breach is not None:
                    self._breach_fired = True
                    try:
                        await self._on_breach(daily_pnl, self._limit)
                    except Exception:
                        logger.exception("Daily loss breach callback failed")

                return OrderAckFactory.rejected(
                    request,
                    f"Daily loss {daily_pnl:.0f} exceeds OMS limit {-self._limit:.0f}",
                )
        except Exception:
            logger.warning("Daily loss guard check failed", exc_info=True)
            return None  # Fail-open on error
        return None
