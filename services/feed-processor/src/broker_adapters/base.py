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

    # Reconnection parameters
    RECONNECT_BASE_DELAY: float = 1.0     # seconds
    RECONNECT_MAX_DELAY: float = 60.0     # seconds
    RECONNECT_MAX_ATTEMPTS: int = 20

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._tick_queue: asyncio.Queue[NormalizedTick] | None = None
        self._state = ConnectionState.DISCONNECTED
        self._subscribed_symbols: set[str] = set()
        self._ticks_received: int = 0
        self._errors: int = 0
        self._last_tick_at: int = 0
        self._credentials: dict | None = None
        self._reconnect_attempts: int = 0
        self._auto_reconnect: bool = True
        self._credential_refresher: callable | None = None
        self._redis = None  # Optional Redis client for order update forwarding

    # ── Lifecycle ──────────────────────────────────────────────────────

    @abstractmethod
    def connect(self, credentials: dict) -> None:
        """Start the broker WebSocket connection (runs in SDK thread)."""
        ...

    @abstractmethod
    def subscribe(self, symbols: list[str], mode: str = "MODE_L2_FULL") -> None:
        """Subscribe to instruments on an already-connected WebSocket."""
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

    def unsubscribe(self, symbols: list[str]) -> None:
        """Unsubscribe from instruments. Override in subclass for SDK-specific logic."""
        self._subscribed_symbols -= set(symbols)
        logger.info("[%s] Unsubscribed from %d symbols", self.broker_name, len(symbols))

    def get_quote(self, symbols: list[str]) -> dict[str, dict]:
        """REST-based point-in-time quote snapshot.

        Returns ``{symbol: {ltp, bid, ask, volume, ...}}``.
        Override in adapters that support REST quotes.
        Default: raises ``NotImplementedError``.
        """
        raise NotImplementedError(f"{type(self).__name__} does not support get_quote")

    def get_historical(
        self, symbol: str, interval: str, from_date: str, to_date: str
    ) -> list[dict]:
        """Fetch historical OHLCV candles.

        Args:
            symbol: Canonical symbol (e.g. ``NSE:RELIANCE-EQ``).
            interval: One of ``1m``, ``5m``, ``15m``, ``1h``, ``1d``.
            from_date: Start date ``YYYY-MM-DD``.
            to_date: End date ``YYYY-MM-DD``.

        Returns list of dicts with keys: ``date``, ``open``, ``high``,
        ``low``, ``close``, ``volume``.
        Override in adapters that support historical data.
        Default: raises ``NotImplementedError``.
        """
        raise NotImplementedError(f"{type(self).__name__} does not support get_historical")

    # ── Thread-to-async bridge ─────────────────────────────────────────

    def set_tick_queue(self, queue: asyncio.Queue[NormalizedTick]) -> None:
        """Inject the shared tick queue (called by BrokerConnectionManager)."""
        self._tick_queue = queue

    def set_redis(self, redis_client) -> None:
        """Inject Redis client for order update forwarding to OMS Gateway."""
        self._redis = redis_client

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
        except RuntimeError:
            # Event loop is closed (shutdown in progress) -- silently discard
            pass

    # ── SDK callbacks (override in subclass) ───────────────────────────

    def _on_connect(self, *args, **kwargs) -> None:  # noqa: ARG002
        logger.info("[%s] WebSocket connected", self.broker_name)
        self._state = ConnectionState.CONNECTED
        BROKER_CONNECTED.labels(broker=self.broker_name).set(1)

    def _on_close(self, *args, **kwargs) -> None:  # noqa: ARG002
        logger.warning("[%s] WebSocket closed", self.broker_name)
        self._state = ConnectionState.DISCONNECTED
        BROKER_CONNECTED.labels(broker=self.broker_name).set(0)
        self._schedule_reconnect()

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

    # ── Reconnection with exponential backoff ────────────────────────

    def _schedule_reconnect(self) -> None:
        """Schedule a reconnection attempt with exponential backoff.

        Called from the SDK thread when a disconnect is detected.
        """
        if not self._auto_reconnect or self._credentials is None:
            return
        if self._reconnect_attempts >= self.RECONNECT_MAX_ATTEMPTS:
            logger.error(
                "[%s] Max reconnect attempts (%d) reached -- "
                "resetting counter and retrying from max delay",
                self.broker_name, self.RECONNECT_MAX_ATTEMPTS,
            )
            # Reset counter but keep max delay so we don't spam
            self._reconnect_attempts = self.RECONNECT_MAX_ATTEMPTS - 1

        delay = min(
            self.RECONNECT_BASE_DELAY * (2 ** self._reconnect_attempts),
            self.RECONNECT_MAX_DELAY,
        )
        self._reconnect_attempts += 1
        self._state = ConnectionState.RECONNECTING
        BROKER_RECONNECTS.labels(broker=self.broker_name).inc()

        logger.info(
            "[%s] Scheduling reconnect attempt %d/%d in %.1fs",
            self.broker_name, self._reconnect_attempts,
            self.RECONNECT_MAX_ATTEMPTS, delay,
        )

        # Schedule reconnect on the event loop
        try:
            self._loop.call_soon_threadsafe(
                self._loop.call_later,
                delay,
                lambda: asyncio.ensure_future(self._do_reconnect()),
            )
        except RuntimeError:
            # Event loop is closed (shutdown in progress)
            pass

    async def _do_reconnect(self) -> None:
        """Perform the actual reconnection (runs on the event loop).

        If a credential refresher is set, calls it to get fresh credentials
        (e.g. re-running Fyers auto-login when the token has expired).
        """
        if self._credentials is None:
            return
        try:
            logger.info("[%s] Attempting reconnection...", self.broker_name)
            await self._loop.run_in_executor(None, self.disconnect)

            # Refresh credentials (handles token expiry)
            if self._credential_refresher is not None:
                try:
                    # Run synchronous refresher in executor to avoid blocking the loop
                    fresh_creds = await self._loop.run_in_executor(None, self._credential_refresher)
                    self._credentials = fresh_creds
                    logger.info("[%s] Credentials refreshed for reconnection", self.broker_name)
                except Exception:
                    logger.exception("[%s] Credential refresh failed -- using cached", self.broker_name)

            await self._loop.run_in_executor(None, self.connect, self._credentials)

            # Re-subscribe to previously subscribed symbols
            if self._subscribed_symbols:
                symbols = list(self._subscribed_symbols)
                await self._loop.run_in_executor(None, self.subscribe, symbols)
                logger.info("[%s] Re-subscribed to %d symbols after reconnect",
                            self.broker_name, len(symbols))

            self._reconnect_attempts = 0  # Reset on success
            logger.info("[%s] Reconnection successful", self.broker_name)
        except Exception:
            logger.exception("[%s] Reconnection failed", self.broker_name)
            self._schedule_reconnect()

    def store_credentials(self, credentials: dict) -> None:
        """Store credentials for use during reconnection."""
        self._credentials = credentials

    def set_credential_refresher(self, refresher: callable) -> None:
        """Set a callback that returns fresh credentials on reconnection.

        Used by BrokerConnectionManager to inject auto-login logic so that
        reconnections after token expiry get a fresh access token.
        """
        self._credential_refresher = refresher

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
