from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import orjson

from src.protocols import Event

logger = logging.getLogger(__name__)

# -- Channel → event type mappings ------------------------------------------

_DB5_CHANNELS: dict[str, str] = {
    "orders:new": "signal",
    "orders:fill": "fill",
    "orders:ack": "_ack",
    "orders:cancel": "eod_cancel",
    "orders:cancel_ack": "eod_cancel_ack",
    "killswitch:state": "kill_switch",
}

_DB2_CHANNELS: dict[str, str] = {
    "killswitch:strategy": "_strategy_action",
    "config:strategy_updated": "config_update",
    "identity:token_refreshed": "token_refresh",
    "instruments:updated": "instruments_updated",
}

_MAX_BACKOFF = 30.0


# -- Classifiers ------------------------------------------------------------

def _classify_ack(data: dict[str, Any]) -> str:
    """Split orders:ack into accepted / rejected."""
    status = str(data.get("status", "")).lower()
    if status == "rejected":
        return "ack_rejected"
    return "ack_accepted"


def _classify_strategy(data: dict[str, Any]) -> str:
    """Split killswitch:strategy into halt / resume."""
    action = str(data.get("action", "")).lower()
    if action == "halt":
        return "strategy_halt"
    return "strategy_resume"


# -- Subscriber -------------------------------------------------------------

class RedisSubscriber:
    """Subscribes to Redis pub/sub channels on DB 2 and DB 5."""

    def __init__(self, redis_url: str) -> None:
        self._url = redis_url
        self._tasks: list[asyncio.Task[None]] = []

    async def start(self, queue: asyncio.Queue[Event]) -> None:
        """Launch two subscription tasks (DB 2 and DB 5)."""
        self._tasks = [
            asyncio.create_task(
                self._subscribe(queue, db=5, channels=_DB5_CHANNELS),
                name="redis-sub-db5",
            ),
            asyncio.create_task(
                self._subscribe(queue, db=2, channels=_DB2_CHANNELS),
                name="redis-sub-db2",
            ),
        ]
        logger.info(
            "Redis subscriber started — DB5 (%d ch), DB2 (%d ch)",
            len(_DB5_CHANNELS),
            len(_DB2_CHANNELS),
        )

    async def stop(self) -> None:
        """Cancel all subscription tasks."""
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._tasks.clear()
        logger.info("Redis subscriber stopped")

    async def _subscribe(
        self,
        queue: asyncio.Queue[Event],
        db: int,
        channels: dict[str, str],
    ) -> None:
        """Connect, subscribe, and listen with reconnect backoff."""
        import redis.asyncio as aioredis

        backoff = 1.0
        while True:
            try:
                client = aioredis.from_url(self._url, db=db, decode_responses=False)
                pubsub = client.pubsub()
                await pubsub.subscribe(*channels.keys())
                logger.info("Subscribed to %d channels on DB %d", len(channels), db)
                backoff = 1.0  # reset on success

                async for message in pubsub.listen():
                    if message["type"] != "message":
                        continue

                    channel_raw = message["channel"]
                    channel = (
                        channel_raw.decode()
                        if isinstance(channel_raw, bytes)
                        else channel_raw
                    )

                    raw_data = message["data"]
                    try:
                        data: dict[str, Any] = orjson.loads(raw_data)
                    except Exception:
                        data = {"raw": raw_data.decode() if isinstance(raw_data, bytes) else str(raw_data)}

                    mapped = channels.get(channel, channel)

                    # Split compound types
                    if mapped == "_ack":
                        event_type = _classify_ack(data)
                    elif mapped == "_strategy_action":
                        event_type = _classify_strategy(data)
                    else:
                        event_type = mapped

                    event: Event = {
                        "type": event_type,
                        "tier": "",  # stamped by EventRouter
                        "timestamp": time.time(),
                        "data": data,
                    }
                    await queue.put(event)

            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning(
                    "Redis DB %d connection lost, reconnecting in %.0fs",
                    db,
                    backoff,
                    exc_info=True,
                )
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, _MAX_BACKOFF)
