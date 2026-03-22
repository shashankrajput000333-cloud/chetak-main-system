"""In-process lifecycle event bus for cross-manager coordination.

Synchronous dispatch within the strategy-engine process.
NOT Redis pub/sub. Exceptions in handlers are logged, not propagated.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class LifecycleEvent:
    """Cross-manager coordination event."""

    source_manager: str
    event_type: str
    from_state: str
    to_state: str
    timestamp_ms: int
    metadata: dict[str, Any] = field(default_factory=dict)


LifecycleHandler = Callable[[LifecycleEvent], None]


class LifecycleEventBus:
    """In-process synchronous pub/sub for cross-manager coordination."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[LifecycleHandler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: LifecycleHandler) -> None:
        """Register handler for event type. '*' matches all events."""
        self._handlers[event_type].append(handler)

    def unsubscribe(self, event_type: str, handler: LifecycleHandler) -> None:
        """Remove handler. No-op if not found."""
        handlers = self._handlers.get(event_type, [])
        if handler in handlers:
            handlers.remove(handler)

    def emit(self, event: LifecycleEvent) -> None:
        """Synchronously dispatch to all matching handlers.

        Specific handlers fire first, then wildcard '*' handlers.
        Exceptions are logged but do not propagate.
        """
        for handler in self._handlers.get(event.event_type, []):
            try:
                handler(event)
            except Exception:
                logger.warning(
                    "Event handler error for %s", event.event_type, exc_info=True
                )
        for handler in self._handlers.get("*", []):
            try:
                handler(event)
            except Exception:
                logger.warning(
                    "Wildcard handler error for %s", event.event_type, exc_info=True
                )
