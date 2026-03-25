"""RegimeStatePublisher -- publish regime and sector rotation state to Redis.

Q-Adapter layer. Writes regime classification and sector rotation phase
data to Redis so that other services (forge, visor) can read the current
market regime without querying brain directly.

Keys written:
    ``regime:state:{symbol}``   — regime, confidence, hurst, timestamp
    ``regime:sector:{sector}``  — phase, rs, momentum, timestamp

Both keys have a 300s TTL. Regime publishes are rate-limited: only on
regime change OR every 100 ticks per symbol (whichever comes first).

Follows the same resilience pattern as ``_publish_daily_pnl()`` in
``tick_evaluation.py`` — all exceptions are swallowed with a warning log.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

import orjson

from chetak_config_common.logging import get_logger

if TYPE_CHECKING:
    from chetak_infra_common import RedisManager

logger = get_logger(__name__)

_TTL_SECONDS = 300
_TICK_PUBLISH_INTERVAL = 100


@dataclass(slots=True)
class _SymbolPublishState:
    """Per-symbol rate-limit tracking."""

    last_regime: str | None = None
    tick_count: int = 0


class RegimeStatePublisher:
    """Publish regime and sector rotation state to Redis.

    Parameters
    ----------
    redis_manager:
        Shared ``RedisManager`` instance.  ``None`` disables publishing.
    redis_db:
        Redis DB number for engine state (default 2).
    """

    def __init__(
        self,
        redis_manager: RedisManager | None = None,
        redis_db: int = 2,
    ) -> None:
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._symbol_states: dict[str, _SymbolPublishState] = {}

    async def publish_regime(
        self,
        symbol: str,
        regime: str,
        confidence: float,
        hurst: float,
    ) -> None:
        """Write regime state for *symbol* to Redis.

        Rate-limited: only publishes on regime change or every 100 ticks
        per symbol.  Errors are swallowed (warning logged, never crash).
        """
        if self._redis_manager is None:
            return

        # Rate-limit tracking
        state = self._symbol_states.get(symbol)
        if state is None:
            state = _SymbolPublishState()
            self._symbol_states[symbol] = state

        state.tick_count += 1
        regime_changed = regime != state.last_regime
        at_tick_boundary = state.tick_count % _TICK_PUBLISH_INTERVAL == 0

        if not regime_changed and not at_tick_boundary:
            return

        try:
            payload = orjson.dumps({
                "regime": regime,
                "confidence": confidence,
                "hurst": hurst,
                "timestamp": time.time(),
            })
            r = await self._redis_manager.get(self._redis_db)
            await r.set(f"regime:state:{symbol}", payload, ex=_TTL_SECONDS)
            state.last_regime = regime
        except Exception:
            logger.warning(
                "Failed to publish regime state for %s to Redis",
                symbol,
                exc_info=True,
            )

    async def publish_sector(
        self,
        sector: str,
        phase: str,
        rs: float = 0.0,
        momentum: float = 0.0,
    ) -> None:
        """Write sector rotation phase for *sector* to Redis.

        No rate-limiting — sector publishes are infrequent by nature.
        Errors are swallowed (warning logged, never crash).
        """
        if self._redis_manager is None:
            return

        try:
            payload = orjson.dumps({
                "phase": phase,
                "rs": rs,
                "momentum": momentum,
                "timestamp": time.time(),
            })
            r = await self._redis_manager.get(self._redis_db)
            await r.set(f"regime:sector:{sector}", payload, ex=_TTL_SECONDS)
        except Exception:
            logger.warning(
                "Failed to publish sector state for %s to Redis",
                sector,
                exc_info=True,
            )
