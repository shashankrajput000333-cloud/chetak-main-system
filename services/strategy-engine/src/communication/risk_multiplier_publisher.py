"""Publish adaptive risk multipliers to Redis for OMS consumption.

The AdaptiveRiskManager computes regime-based risk multipliers (position_size,
daily_loss_limit, sector_cap, kelly_fraction) in the engine.  This module
bridges them to Redis DB 5 so the OMS DailyLossGuard can read and apply them.

QCLAW: Q-Adapter layer (Redis I/O only -- pure passthrough, no logic).
"""
from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

import orjson

if TYPE_CHECKING:
    from chetak_infra_common import RedisManager

    from ..autonomous.adaptive_risk_manager import AdaptiveRiskManager

logger = logging.getLogger(__name__)

_KEY = "autonomous:risk:multipliers"
_TTL = 120  # seconds
_THROTTLE_S = 30.0  # min interval between publishes


class RiskMultiplierPublisher:
    """Publishes risk multipliers to Redis DB 5 with throttling."""

    def __init__(self, redis_manager: RedisManager, oms_db: int = 5) -> None:
        self._redis_manager = redis_manager
        self._oms_db = oms_db
        self._last_publish: float = 0.0

    async def publish(self, manager: AdaptiveRiskManager, *, force: bool = False) -> bool:
        """Publish current multipliers to Redis.

        Returns True if published, False if throttled or failed.
        """
        now = time.monotonic()
        if not force and (now - self._last_publish) < _THROTTLE_S:
            return False
        try:
            data = manager.get_multipliers_dict()
            r = await self._redis_manager.get(self._oms_db)
            await r.set(_KEY, orjson.dumps(data), ex=_TTL)
            self._last_publish = now
            return True
        except Exception:
            logger.warning("Failed to publish risk multipliers", exc_info=True)
            return False
