"""gRPC tick stream consumer -- connects to Feed Processor (Pod 4).

Opens a server-streaming gRPC call to ``TickService.StreamTicks`` and
yields ``NormalizedTick`` objects into an asyncio queue for the engine.

Handles:
  * Automatic reconnection with exponential backoff
  * Dynamic symbol subscribe/unsubscribe (soft reconnect)
  * Prometheus metrics for tick rate and latency
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime

import grpc

from chetak_config_common.clock import now_ms

from ..metrics import TICKS_DROPPED, TICKS_RECEIVED
from ..models import NormalizedTick

logger = logging.getLogger(__name__)


class GrpcTickConsumer:
    """Consume ticks from Feed Processor gRPC stream.

    Usage::

        consumer = GrpcTickConsumer("scout:50051", symbols)
        await consumer.start(tick_queue)
        # ticks flow into tick_queue until stop() is called
        await consumer.stop()

        # Dynamic subscription:
        await consumer.subscribe(["NSE:TCS", "NSE:INFY"])
        await consumer.unsubscribe(["NSE:TCS"])
    """

    def __init__(
        self,
        feed_address: str,
        symbols: list[str],
        max_reconnect_delay: float = 60.0,
        heartbeat_timeout_ms: int = 500,
    ) -> None:
        self._address = feed_address
        self._symbols = set(symbols)
        self._max_reconnect_delay = max_reconnect_delay
        self._heartbeat_timeout_s = heartbeat_timeout_ms / 1000.0
        self._channel: grpc.aio.Channel | None = None
        self._task: asyncio.Task | None = None
        self._watchdog_task: asyncio.Task | None = None
        self._shutdown = asyncio.Event()
        self._reconnect_event = asyncio.Event()
        self._last_tick_time: float = 0.0  # monotonic timestamp of last tick
        self._stream_active: bool = False  # True when actively streaming

    @property
    def symbols(self) -> list[str]:
        """Currently subscribed symbols."""
        return sorted(self._symbols)

    async def start(self, tick_queue: asyncio.Queue[NormalizedTick]) -> None:
        """Start consuming ticks in a background task."""
        self._task = asyncio.create_task(
            self._consume_loop(tick_queue), name="grpc-consumer"
        )
        self._watchdog_task = asyncio.create_task(
            self._heartbeat_watchdog(), name="grpc-heartbeat-watchdog"
        )

    async def stop(self) -> None:
        """Stop the consumer and close the gRPC channel."""
        self._shutdown.set()
        self._reconnect_event.set()  # unblock any wait
        if self._watchdog_task:
            self._watchdog_task.cancel()
            try:
                await self._watchdog_task
            except asyncio.CancelledError:
                pass
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._channel:
            await self._channel.close()

    async def subscribe(self, symbols: list[str]) -> None:
        """Add symbols to subscription. Triggers soft reconnect."""
        added = set(symbols) - self._symbols
        if not added:
            return
        self._symbols |= added
        logger.info("Subscribing to %d new symbols: %s", len(added), added)
        self._trigger_reconnect()

    async def unsubscribe(self, symbols: list[str]) -> None:
        """Remove symbols from subscription. Triggers soft reconnect."""
        removed = set(symbols) & self._symbols
        if not removed:
            return
        self._symbols -= removed
        logger.info("Unsubscribing from %d symbols: %s", len(removed), removed)
        self._trigger_reconnect()

    def update_symbols(self, symbols: list[str]) -> None:
        """Replace subscribed symbols entirely. Triggers soft reconnect."""
        new_set = set(symbols)
        if new_set == self._symbols:
            return
        self._symbols = new_set
        logger.info("Updated symbol subscription to %d symbols", len(new_set))
        self._trigger_reconnect()

    def _trigger_reconnect(self) -> None:
        """Signal the consume loop to reconnect with updated symbols."""
        self._reconnect_event.set()

    async def _consume_loop(
        self, tick_queue: asyncio.Queue[NormalizedTick]
    ) -> None:
        """Reconnecting consume loop with dynamic symbol support."""
        backoff = 1.0

        while not self._shutdown.is_set():
            self._reconnect_event.clear()

            try:
                self._channel = grpc.aio.insecure_channel(
                    self._address,
                    options=[
                        ("grpc.keepalive_time_ms", 10_000),
                        ("grpc.keepalive_timeout_ms", 5_000),
                        ("grpc.keepalive_permit_without_calls", 1),
                    ],
                )

                # Pre-load well-known protobuf types for protobuf 5.29+ compat
                try:
                    import google.protobuf.empty_pb2  # noqa: F401
                    import google.protobuf.timestamp_pb2  # noqa: F401
                except Exception:
                    pass

                # Try to import generated stubs
                try:
                    from chetak_stubs.marketdata.v1 import (
                        tick_service_pb2,
                        tick_service_pb2_grpc,
                    )

                    stub = tick_service_pb2_grpc.TickServiceStub(self._channel)
                    request = tick_service_pb2.StreamTicksRequest(
                        symbols=sorted(self._symbols)
                    )
                except Exception:
                    logger.error(
                        "gRPC stubs not available. Cannot consume ticks. "
                        "Generate stubs first."
                    )
                    await asyncio.sleep(30)
                    continue

                logger.info(
                    "Connecting to Feed Processor at %s for %d symbols...",
                    self._address,
                    len(self._symbols),
                )

                self._stream_active = True
                async for tick_proto in stub.StreamTicks(request):
                    if self._shutdown.is_set():
                        break

                    # Check if reconnect was requested (symbol change)
                    if self._reconnect_event.is_set():
                        logger.info(
                            "Symbol subscription changed, reconnecting..."
                        )
                        break

                    tick = NormalizedTick(
                        symbol=tick_proto.symbol,
                        timestamp=tick_proto.exchange_ts.ToMilliseconds()
                        if tick_proto.exchange_ts.seconds > 0 or tick_proto.exchange_ts.nanos > 0
                        else now_ms(),
                        price=tick_proto.ltp,
                        volume=int(tick_proto.volume),
                        bid=tick_proto.bid,
                        ask=tick_proto.ask,
                        sequence=tick_proto.sequence,
                    )

                    try:
                        tick_queue.put_nowait(tick)
                        TICKS_RECEIVED.inc()
                        self._last_tick_time = time.monotonic()
                    except asyncio.QueueFull:
                        TICKS_DROPPED.inc()
                        logger.warning(
                            "Tick queue full (%d) -- tick dropped: %s",
                            tick_queue.maxsize,
                            tick.symbol,
                        )

                    backoff = 1.0  # reset on success

            except grpc.aio.AioRpcError as e:
                self._stream_active = False
                logger.warning(
                    "gRPC stream error: %s. Reconnecting in %.0fs...",
                    e.code(),
                    backoff,
                )
            except asyncio.CancelledError:
                self._stream_active = False
                break
            except Exception:
                self._stream_active = False
                logger.exception("Unexpected error in gRPC consumer")

            # Close current channel before reconnect
            if self._channel:
                try:
                    await self._channel.close()
                except Exception:
                    pass
                self._channel = None

            if not self._shutdown.is_set():
                # If reconnect was requested (symbol change), reconnect immediately
                if self._reconnect_event.is_set():
                    backoff = 0.1
                await asyncio.sleep(backoff)
                if not self._reconnect_event.is_set():
                    backoff = min(backoff * 2, self._max_reconnect_delay)

    @staticmethod
    def _is_market_hours() -> bool:
        """Check if current time is within NSE market hours (09:10-15:35 IST, weekdays)."""
        from chetak_config_common.clock import IST

        now = datetime.now(IST)
        if now.weekday() >= 5:  # Saturday/Sunday
            return False
        t = now.hour * 60 + now.minute
        return 550 <= t <= 935  # 09:10 to 15:35

    async def _heartbeat_watchdog(self) -> None:
        """Detect silent feed failures and trigger reconnect.

        If no ticks are received within ``heartbeat_timeout_ms`` while the
        stream is active, this indicates a silent feed failure (network issue,
        frozen broker websocket, etc). Triggers a reconnect to recover.

        Suppresses reconnect attempts outside NSE market hours to avoid
        futile reconnect spam when no ticks are expected.
        """
        while not self._shutdown.is_set():
            try:
                await asyncio.sleep(self._heartbeat_timeout_s)
                if not self._stream_active or self._shutdown.is_set():
                    continue
                if self._last_tick_time > 0:
                    silence = time.monotonic() - self._last_tick_time
                    if silence > self._heartbeat_timeout_s * 10:  # 5s at default
                        if not self._is_market_hours():
                            # Outside market hours — sleep longer, don't reconnect
                            await asyncio.sleep(60)
                            continue
                        logger.warning(
                            "SILENT FEED FAILURE: no ticks for %.1fs, triggering reconnect",
                            silence,
                        )
                        self._trigger_reconnect()
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Heartbeat watchdog error")

    @property
    def last_tick_age_ms(self) -> float:
        """Milliseconds since last tick was received (for monitoring)."""
        if self._last_tick_time <= 0:
            return -1.0
        return (time.monotonic() - self._last_tick_time) * 1000
