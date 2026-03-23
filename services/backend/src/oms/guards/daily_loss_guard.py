"""OMS Daily Loss Guard -- defense-in-depth P&L limit with active enforcement.

QCLAW: Q-Logic layer (receives redis_manager as parameter, no direct infra imports).

Reads ``engine:daily_pnl`` key from Redis DB 2 (written by brain every 5s).
Reads ``autonomous:risk:multipliers`` from Redis DB 5 to scale the limit
based on the engine's adaptive risk regime (fail-open: missing key -> 1.0).
Fail-open on missing data or Redis errors. Fail-closed on confirmed breach.

Active mode: fires ``on_breach`` callback once per breach event. Gateway wires
this to activate kill switch + cancel all orders (SRP: guard detects, gateway acts).
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

import orjson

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
      - Adaptive: reads risk multiplier from Redis DB 5 to scale the limit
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

    async def _read_risk_multiplier(self, redis_manager) -> float:
        """Read daily_loss_limit multiplier from autonomous risk regime.

        Returns 1.0 on missing key or error (fail-open).
        """
        try:
            oms_redis = await redis_manager.get(5)
            raw = await oms_redis.get("autonomous:risk:multipliers")
            if raw is None:
                return 1.0
            data = orjson.loads(raw)
            mult = float(data.get("daily_loss_limit", 1.0))
            # Clamp to (0, 1.0] -- never exceed base limit
            return max(0.01, min(mult, 1.0))
        except Exception:
            logger.debug("Risk multiplier unavailable, using default", exc_info=True)
            return 1.0

    async def check(self, request, redis_manager) -> object | None:
        """Return rejection OrderAck if daily loss exceeded, else None."""
        try:
            engine_redis = await redis_manager.get(2)
            raw = await engine_redis.get("engine:daily_pnl")
            if raw is None:
                return None  # No data -- fail-open

            # Read adaptive multiplier (fail-open: 1.0 if unavailable)
            multiplier = await self._read_risk_multiplier(redis_manager)
            effective_limit = self._limit * multiplier

            daily_pnl = float(raw)
            if daily_pnl < -effective_limit:
                # Fire breach callback once
                if not self._breach_fired and self._on_breach is not None:
                    self._breach_fired = True
                    try:
                        await self._on_breach(daily_pnl, effective_limit)
                    except Exception:
                        logger.exception("Daily loss breach callback failed")

                return OrderAckFactory.rejected(
                    request,
                    f"Daily loss {daily_pnl:.0f} exceeds OMS limit {-effective_limit:.0f}",
                )
        except Exception:
            logger.warning("Daily loss guard check failed", exc_info=True)
            return None  # Fail-open on error
        return None
