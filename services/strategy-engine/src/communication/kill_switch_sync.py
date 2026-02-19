"""Kill switch synchronization for Strategy Engine (Pod 6).

Bidirectional sync via Redis pub/sub channel ``killswitch:state``:
- Broadcasts engine kill switch events to OMS
- Listens for OMS kill switch events and halts engine

Redis channel: ``killswitch:state``
"""
from __future__ import annotations

import asyncio
import logging
import time

import orjson
from chetak_infra_common import RedisManager
from chetak_models.kill_switch import KillSwitchSource

from ..risk.kill_switch import KillSwitch

logger = logging.getLogger(__name__)

_CHANNEL = "killswitch:state"


class KillSwitchSync:
    """Bidirectional kill switch synchronization via Redis pub/sub."""

    def __init__(
        self,
        kill_switch: KillSwitch,
        redis_manager: RedisManager,
        redis_db: int = 5,
    ) -> None:
        self._kill_switch = kill_switch
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._listen_task: asyncio.Task | None = None

    async def broadcast(self, reason: str, triggered_by: str = "engine") -> None:
        """Broadcast engine kill switch event to OMS."""
        try:
            redis = await self._redis_manager.get(self._redis_db, decode_responses=False)
            payload = orjson.dumps({
                "source": KillSwitchSource.ENGINE.value,
                "triggered": True,
                "reason": reason,
                "timestamp": time.time(),
                "triggered_by": triggered_by,
            })
            await redis.publish(_CHANNEL, payload)
            logger.info("Engine kill switch broadcast: reason=%s", reason)
        except Exception:
            logger.exception("Failed to broadcast engine kill switch")

    async def start_listener(self) -> None:
        """Start listening for OMS kill switch events."""
        self._listen_task = asyncio.create_task(self._listen(), name="ks-sync-listener")

    async def stop(self) -> None:
        if self._listen_task:
            self._listen_task.cancel()
            try:
                await self._listen_task
            except asyncio.CancelledError:
                pass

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
                    if data.get("source") == KillSwitchSource.OMS.value and data.get("triggered"):
                        logger.critical(
                            "OMS kill switch received: reason=%s",
                            data.get("reason"),
                        )
                        self._kill_switch.halt_engine(
                            reason=f"OMS kill switch: {data.get('reason', 'unknown')}",
                        )
                except Exception:
                    logger.exception("Error processing kill switch sync event")
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("Kill switch sync listener failed")
