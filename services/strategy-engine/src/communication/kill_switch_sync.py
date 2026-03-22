"""Kill switch synchronization for Strategy Engine (Pod 6).

Two Redis pub/sub channels:
- ``killswitch:state`` (DB 5): Bidirectional global kill switch (OMS <-> Engine)
- ``killswitch:strategy`` (DB 2): Per-strategy halt/resume from forge API
"""
from __future__ import annotations

import asyncio
import contextlib
import logging

import orjson

from chetak_config_common.clock import now_ms
from chetak_infra_common import RedisManager
from chetak_models.kill_switch import KillSwitchSource

from ..risk.kill_switch import KillSwitch

logger = logging.getLogger(__name__)

_CHANNEL = "killswitch:state"
_STRATEGY_CHANNEL = "killswitch:strategy"


class KillSwitchSync:
    """Bidirectional kill switch synchronization via Redis pub/sub."""

    def __init__(
        self,
        kill_switch: KillSwitch,
        redis_manager: RedisManager,
        redis_db: int = 5,
        session_redis_db: int = 2,
    ) -> None:
        self._kill_switch = kill_switch
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._session_redis_db = session_redis_db
        self._listen_task: asyncio.Task | None = None
        self._strategy_listen_task: asyncio.Task | None = None

    async def broadcast(self, reason: str, triggered_by: str = "engine") -> None:
        """Broadcast engine kill switch trigger event to OMS."""
        await self._broadcast_state(triggered=True, reason=reason, triggered_by=triggered_by)

    async def broadcast_reset(self, reason: str = "manual reset", reset_by: str = "engine") -> None:
        """Broadcast engine kill switch reset event to OMS."""
        await self._broadcast_state(triggered=False, reason=reason, triggered_by=reset_by)

    async def _broadcast_state(self, *, triggered: bool, reason: str, triggered_by: str) -> None:
        """Broadcast kill switch state change to OMS via Redis pub/sub."""
        try:
            redis = await self._redis_manager.get(self._redis_db, decode_responses=False)
            payload = orjson.dumps({
                "source": KillSwitchSource.ENGINE.value,
                "triggered": triggered,
                "reason": reason,
                "timestamp": now_ms(),
                "triggered_by": triggered_by,
            })
            await redis.publish(_CHANNEL, payload)
            logger.info("Engine kill switch broadcast: triggered=%s reason=%s", triggered, reason)
        except Exception:
            logger.exception("Failed to broadcast engine kill switch")

    async def start_listener(self) -> None:
        """Start listening for OMS kill switch events."""
        self._listen_task = asyncio.create_task(self._listen(), name="ks-sync-listener")

    async def start_strategy_listener(self) -> None:
        """Start listening for per-strategy halt/resume events."""
        self._strategy_listen_task = asyncio.create_task(
            self._listen_strategy_channel(), name="ks-strategy-listener",
        )

    async def stop(self) -> None:
        for task in (self._listen_task, self._strategy_listen_task):
            if task:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    async def _listen(self) -> None:
        try:
            redis = await self._redis_manager.get(self._redis_db, decode_responses=True)
            pubsub = redis.pubsub()
            await pubsub.subscribe(_CHANNEL)
            logger.info("Kill switch sync listener started on channel: %s", _CHANNEL)
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    data = orjson.loads(message["data"])
                    # Only react to OMS events (prevent feedback loop)
                    if data.get("source") != KillSwitchSource.OMS.value:
                        continue
                    if data.get("triggered"):
                        logger.critical(
                            "OMS kill switch received: reason=%s",
                            data.get("reason"),
                        )
                        self._kill_switch.halt_engine(
                            reason=f"OMS kill switch: {data.get('reason', 'unknown')}",
                        )
                    else:
                        logger.info(
                            "OMS kill switch RESET received: reason=%s",
                            data.get("reason"),
                        )
                        if hasattr(self._kill_switch, "resume_engine"):
                            self._kill_switch.resume_engine()
                except Exception:
                    logger.exception("Error processing kill switch sync event")
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("Kill switch sync listener failed")

    async def _listen_strategy_channel(self) -> None:
        """Listen for per-strategy halt/resume on ``killswitch:strategy`` (DB 2)."""
        try:
            redis = await self._redis_manager.get(self._session_redis_db, decode_responses=True)
            pubsub = redis.pubsub()
            await pubsub.subscribe(_STRATEGY_CHANNEL)
            logger.info("Strategy kill switch listener started on channel: %s", _STRATEGY_CHANNEL)
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    data = orjson.loads(message["data"])
                    action = data.get("action")
                    strategy_id = data.get("strategy_id")
                    if not strategy_id:
                        continue
                    if action == "halt":
                        reason = data.get("reason", "api")
                        self._kill_switch.halt_strategy(strategy_id, reason)
                        logger.warning(
                            "Strategy %s HALTED via API: reason=%s triggered_by=%s",
                            strategy_id, reason, data.get("triggered_by"),
                        )
                    elif action == "resume":
                        self._kill_switch.resume_strategy(strategy_id)
                        logger.info(
                            "Strategy %s RESUMED via API: triggered_by=%s",
                            strategy_id, data.get("triggered_by"),
                        )
                    else:
                        logger.debug("Unknown strategy kill switch action: %s", action)
                except Exception:
                    logger.exception("Error processing strategy kill switch event")
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("Strategy kill switch listener failed")
