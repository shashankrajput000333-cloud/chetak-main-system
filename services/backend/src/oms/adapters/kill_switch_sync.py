"""Kill switch synchronization adapters for OMS (Pod 5).

Broadcasts local kill switch state changes to Redis pub/sub and listens
for remote kill switch events from the Strategy Engine (Pod 6).

Redis pub/sub channel: ``killswitch:state``
"""
from __future__ import annotations

import asyncio
import logging

import orjson

from chetak_config_common.clock import now_ms
from chetak_infra_common import RedisManager
from chetak_models.kill_switch import KillSwitchSource, KillSwitchSyncMessage

from ..guards.kill_switch import KillSwitch, KillSwitchState

logger = logging.getLogger(__name__)

_CHANNEL = "killswitch:state"


class KillSwitchBroadcaster:
    """Publishes kill switch state changes to Redis pub/sub.

    Designed as the ``on_state_change`` callback for the OMS KillSwitch.
    Because the callback is sync (KillSwitch Logic layer has no async),
    we schedule the async publish on the running event loop.
    """

    def __init__(self, redis_manager: RedisManager, redis_db: int = 5) -> None:
        self._redis_manager = redis_manager
        self._redis_db = redis_db

    def on_state_change(self, state: KillSwitchState, triggered_by: str, reason: str) -> None:
        """Sync callback invoked by KillSwitch.trigger() / reset()."""
        msg = KillSwitchSyncMessage(
            source=KillSwitchSource.OMS,
            triggered=(state == KillSwitchState.TRIGGERED),
            reason=reason,
            timestamp=now_ms(),
            triggered_by=triggered_by,
        )
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self._publish(msg), name="ks-broadcast")
        except RuntimeError:
            logger.warning("Cannot broadcast kill switch state -- no running event loop")

    async def _publish(self, msg: KillSwitchSyncMessage) -> None:
        try:
            redis = await self._redis_manager.get(self._redis_db, decode_responses=False)
            payload = orjson.dumps({
                "source": msg.source.value,
                "triggered": msg.triggered,
                "reason": msg.reason,
                "timestamp": msg.timestamp,
                "triggered_by": msg.triggered_by,
            })
            await redis.publish(_CHANNEL, payload)
            logger.info("Kill switch state broadcast: triggered=%s", msg.triggered)
        except Exception:
            logger.exception("Failed to broadcast kill switch state")


class KillSwitchSubscriber:
    """Listens for remote kill switch events and applies to local OMS KillSwitch.

    Only reacts to events from the Engine (ignores own OMS events to prevent loops).
    """

    def __init__(
        self,
        kill_switch: KillSwitch,
        redis_manager: RedisManager,
        redis_db: int = 5,
    ) -> None:
        self._kill_switch = kill_switch
        self._redis_manager = redis_manager
        self._redis_db = redis_db
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._listen(), name="ks-subscriber")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _listen(self) -> None:
        try:
            redis = await self._redis_manager.get(self._redis_db, decode_responses=True)
            pubsub = redis.pubsub()
            await pubsub.subscribe(_CHANNEL)
            logger.info("Kill switch subscriber started on channel: %s", _CHANNEL)
            async for message in pubsub.listen():
                if message["type"] != "message":
                    continue
                try:
                    data = orjson.loads(message["data"])
                    # Only react to Engine events (prevent feedback loop)
                    if data.get("source") != KillSwitchSource.ENGINE.value:
                        continue
                    if data.get("triggered"):
                        logger.critical(
                            "Engine kill switch received: reason=%s triggered_by=%s",
                            data.get("reason"), data.get("triggered_by"),
                        )
                        self._kill_switch.trigger(
                            triggered_by=f"engine:{data.get('triggered_by', 'unknown')}",
                            reason=f"Engine kill switch: {data.get('reason', 'unknown')}",
                        )
                    else:
                        logger.info(
                            "Engine kill switch RESET received: reason=%s triggered_by=%s",
                            data.get("reason"), data.get("triggered_by"),
                        )
                        self._kill_switch.reset(
                            reset_by=f"engine:{data.get('triggered_by', 'unknown')}",
                            reason=f"Engine reset: {data.get('reason', 'manual reset')}",
                        )
                except Exception:
                    logger.exception("Error processing kill switch event")
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("Kill switch subscriber failed")
