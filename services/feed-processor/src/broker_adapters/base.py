"""Abstract base class for broker WebSocket adapters.

Each broker SDK runs its WebSocket in a **separate OS thread** (the SDKs are
synchronous / threaded).  The adapter normalises raw broker payloads into
``NormalizedTick`` and *safely* pushes them into the asyncio event-loop via
``call_soon_threadsafe``.

Thread-to-async bridge diagram::

    SDK thread (blocking)             asyncio loop (main thread)
    ─────────────────────             ──────────────────────────
    on_message(raw) ──►               ┌──────────────────────┐
      normalize(raw)                  │ _tick_queue.put_nowait│
      _bridge_tick(tick) ─────────►   │  (thread-safe)       │
                                      └──────────────────────┘
"""

from __future__ import annotations

import asyncio
import logging
import time
from abc import ABC, abstractmethod

from ..metrics import (
    BROKER_CONNECTED,
    BROKER_ERRORS,
    BROKER_RECONNECTS,
    TICKS_DROPPED,
    TICKS_RECEIVED,
)
from ..models import BrokerHealth, ConnectionState, NormalizedTick

logger = logging.getLogger(__name__)


class BrokerAdapterBase(ABC):
    """Interface and shared plumbing for all broker WebSocket adapters.

    Subclasses must implement:
        * ``connect(credentials)`` – start the SDK WebSocket
        * ``subscribe(symbols)``   – subscribe to market data
        * ``disconnect()``         – cleanly shut down the SDK
        * ``normalize(raw)``       – convert broker-specific payload
    """

    broker_name: str = "unknown"

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._tick_queue: asyncio.Queue[NormalizedTick] | None = None
        self._state = ConnectionState.DISCONNECTED
        self._subscribed_symbols: set[str] = set()
        self._ticks_received: int = 0
        self._errors: int = 0
        self._last_tick_at: int = 0

    # ── Lifecycle ──────────────────────────────────────────────────────

    @abstractmethod
    def connect(self, credentials: dict) -> None:
        """Start the broker WebSocket connection (runs in SDK thread)."""
        ...

    @abstractmethod
    def subscribe(self, symbols: list[str]) -> None:
        """Subscribe to symbols on an already-connected WebSocket."""
        ...

    @abstractmethod
    def disconnect(self) -> None:
        """Gracefully disconnect the broker WebSocket."""
        ...

    @abstractmethod
    def normalize(self, raw: dict) -> NormalizedTick:
        """Translate broker-specific tick payload to ``NormalizedTick``."""
        ...

    def is_connected(self) -> bool:
        return self._state == ConnectionState.CONNECTED

    # ── Thread-to-async bridge ─────────────────────────────────────────

    def set_tick_queue(self, queue: asyncio.Queue[NormalizedTick]) -> None:
        """Inject the shared tick queue (called by BrokerConnectionManager)."""
        self._tick_queue = queue

    def _bridge_tick(self, tick: NormalizedTick) -> None:
        """Called from the **SDK thread**.  Thread-safe push into asyncio queue.

        If the queue is full the tick is dropped and a Prometheus counter
        is incremented (backpressure signal).
        """
        if self._tick_queue is None:
            return
        try:
            self._loop.call_soon_threadsafe(self._tick_queue.put_nowait, tick)
            self._ticks_received += 1
            self._last_tick_at = int(time.time() * 1_000)
            TICKS_RECEIVED.labels(broker=self.broker_name).inc()
        except asyncio.QueueFull:
            TICKS_DROPPED.labels(
                broker=self.broker_name, reason="queue_full"
            ).inc()

    # ── SDK callbacks (override in subclass) ───────────────────────────

    def _on_connect(self, *args, **kwargs) -> None:  # noqa: ARG002
        logger.info("[%s] WebSocket connected", self.broker_name)
        self._state = ConnectionState.CONNECTED
        BROKER_CONNECTED.labels(broker=self.broker_name).set(1)

    def _on_close(self, *args, **kwargs) -> None:  # noqa: ARG002
        logger.warning("[%s] WebSocket closed", self.broker_name)
        self._state = ConnectionState.DISCONNECTED
        BROKER_CONNECTED.labels(broker=self.broker_name).set(0)

    def _on_error(self, *args, **kwargs) -> None:
        self._errors += 1
        error_msg = args[0] if args else kwargs.get("error", "unknown")
        logger.error("[%s] WebSocket error: %s", self.broker_name, error_msg)
        self._state = ConnectionState.ERROR
        BROKER_ERRORS.labels(
            broker=self.broker_name, error_type="websocket"
        ).inc()

    def _on_reconnect(self, *args, **kwargs) -> None:  # noqa: ARG002
        logger.info("[%s] Reconnecting...", self.broker_name)
        self._state = ConnectionState.RECONNECTING
        BROKER_RECONNECTS.labels(broker=self.broker_name).inc()

    # ── Health ─────────────────────────────────────────────────────────

    def get_health(self) -> BrokerHealth:
        return BrokerHealth(
            broker=self.broker_name,
            state=self._state,
            subscribed_symbols=len(self._subscribed_symbols),
            ticks_received=self._ticks_received,
            errors=self._errors,
            last_tick_at=self._last_tick_at,
        )
