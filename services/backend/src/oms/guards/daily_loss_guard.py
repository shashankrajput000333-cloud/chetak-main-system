"""OMS Daily Loss Guard -- defense-in-depth P&L limit.

QCLAW: Q-Logic layer (receives redis_manager as parameter, no direct infra imports).

Reads ``engine:daily_pnl`` key from Redis DB 2 (written by brain every 5s).
Fail-open on missing data or Redis errors. Fail-closed on confirmed breach.
"""
from __future__ import annotations

import logging

from ..models import OrderAckFactory

logger = logging.getLogger(__name__)


class DailyLossGuard:
    """Blocks new orders when engine-reported daily loss exceeds limit.

    Design:
      - Fail-open: missing key or Redis error -> allow (engine may be starting)
      - Fail-closed: confirmed loss > limit -> reject
    """

    def __init__(self, daily_loss_limit: float = 50_000.0) -> None:
        self._limit = daily_loss_limit

    async def check(self, request, redis_manager) -> object | None:
        """Return rejection OrderAck if daily loss exceeded, else None."""
        try:
            engine_redis = await redis_manager.get(2)
            raw = await engine_redis.get("engine:daily_pnl")
            if raw is None:
                return None  # No data -- fail-open
            daily_pnl = float(raw)
            if daily_pnl < -self._limit:
                return OrderAckFactory.rejected(
                    request,
                    f"Daily loss {daily_pnl:.0f} exceeds OMS limit {-self._limit:.0f}",
                )
        except Exception:
            logger.warning("Daily loss guard check failed", exc_info=True)
            return None  # Fail-open on error
        return None
