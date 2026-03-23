"""Publish autonomous transition records to Redis Stream for DB persistence.

Brain fires ``AutonomousStateMachine.fire()`` → persist callback → this module
→ XADD to ``autonomous:transitions:persist`` (Redis DB 3) → worker drains and
writes to ``autonomous_transitions`` table.

QCLAW: Q-Adapter layer (Redis I/O only — thin transport, no logic).
"""
from __future__ import annotations

import logging
from typing import Any

import orjson

logger = logging.getLogger(__name__)

_STREAM_KEY = "autonomous:transitions:persist"
_MAX_STREAM_LEN = 100_000


class TransitionPersistPublisher:
    """Publishes TransitionRecord dicts to a Redis Stream.

    Designed to be wired as the ``_on_persist`` callback of each
    AutonomousStateMachine instance.  All calls are fire-and-forget:
    errors are logged but never propagated.

    Note: ``publish()`` is synchronous and schedules the async XADD via
    ``asyncio.create_task()``.  This is required because ``fire()`` is
    synchronous (Q-Logic layer).
    """

    def __init__(self, redis_manager, db: int = 3) -> None:
        self._redis_manager = redis_manager
        self._db = db
        self._loop = None

    def set_loop(self, loop) -> None:
        """Set the event loop for scheduling async XADD from sync context."""
        self._loop = loop

    def publish(self, record_dict: dict[str, Any]) -> None:
        """Synchronous entry point — schedules async XADD.

        Called from ``AutonomousStateMachine.fire()`` which is synchronous.
        """
        if self._loop is None or self._loop.is_closed():
            return
        try:
            self._loop.create_task(self._async_publish(record_dict))
        except RuntimeError:
            # Event loop already closed (shutdown)
            pass

    async def _async_publish(self, record_dict: dict[str, Any]) -> None:
        """Async XADD to Redis Stream."""
        try:
            r = await self._redis_manager.get(self._db)
            # Redis Streams store string values only — serialize complex fields
            fields = {
                "manager": record_dict.get("manager", ""),
                "entity_id": _extract_entity_id(record_dict.get("manager", "")),
                "from_state": record_dict.get("from_state", ""),
                "to_state": record_dict.get("to_state", ""),
                "trigger": record_dict.get("trigger", ""),
                "reason": record_dict.get("reason", ""),
                "actor": record_dict.get("actor", ""),
                "timestamp_ms": str(record_dict.get("timestamp_ms", 0)),
                "metrics_snapshot": orjson.dumps(
                    record_dict.get("metrics_snapshot", {})
                ).decode(),
                "guards_evaluated": orjson.dumps(
                    record_dict.get("guards_evaluated", [])
                ).decode(),
                "guards_passed": orjson.dumps(
                    record_dict.get("guards_passed", [])
                ).decode(),
            }
            await r.xadd(
                _STREAM_KEY,
                fields,
                maxlen=_MAX_STREAM_LEN,
                approximate=True,
            )
        except Exception:
            logger.warning(
                "Transition stream publish failed (non-blocking)",
                exc_info=True,
            )


def _extract_entity_id(manager_name: str) -> str:
    """Extract entity_id from manager name.

    Manager names follow pattern ``"manager_type:entity_id"``
    (e.g., ``"strategy_health:ema_1"``).  Global managers have no colon
    (e.g., ``"adaptive_risk"``).
    """
    if ":" in manager_name:
        return manager_name.split(":", 1)[1]
    return "global"
