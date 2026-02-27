"""gRPC TickService server -- Critical Path for Strategy Engine (Pod 6).

Provides server-streaming RPC so the Strategy Engine can receive ticks with
~100-200 us latency (vs ~500 us+ via Redis).  This is the **fastest**
dispatch path in the tiered architecture.

Typical flow::

    Strategy Engine (Pod 6)              Feed Processor (Pod 4)
    -------------------              ----------------------
    StreamTicks(symbols) ------------>   register subscriber queue
                         <------------   yield Tick protobuf messages
                         <------------   ...
                         <------------   (until client disconnects)

Proto definition: ``main-system/proto/marketdata/v1/tick_service.proto``

If generated stubs are not available (``grpc_tools`` not run yet), the
module still loads but ``start_grpc_server`` will raise with a clear error.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict

import grpc

from ..metrics import GRPC_BACKPRESSURE, GRPC_SUBSCRIBERS, GRPC_TICKS_SENT
from ..models import NormalizedTick

logger = logging.getLogger(__name__)

# -- Try to load generated protobuf stubs --------------------------------------
# If the stubs haven't been generated yet (``python -m grpc_tools.protoc``),
# we define lightweight stand-in classes so the rest of the module can load.

# Pre-load well-known protobuf types needed by generated stubs.
# In protobuf 5.29+, these must be in the descriptor pool before
# AddSerializedFile() is called for protos that reference them.
try:
    import google.protobuf.empty_pb2  # noqa: F401
    import google.protobuf.timestamp_pb2  # noqa: F401
except Exception:
    pass

try:
    from chetak_stubs.marketdata.v1 import tick_service_pb2, tick_service_pb2_grpc

    _PROTO_AVAILABLE = True
except Exception:
    _PROTO_AVAILABLE = False
    logger.warning(
        "gRPC protobuf stubs not available (missing or version mismatch).  "
        "gRPC streaming will be unavailable.  "
        "Redis + Kafka paths still active."
    )


# -- Tick protobuf helper ------------------------------------------------------

def _tick_to_proto(tick: NormalizedTick):
    """Convert a ``NormalizedTick`` to a protobuf ``Tick`` message."""
    if not _PROTO_AVAILABLE:
        return None

    from google.protobuf.timestamp_pb2 import Timestamp

    ts = Timestamp()
    ts.FromMilliseconds(tick.timestamp)

    return tick_service_pb2.Tick(
        symbol_hash=0,          # filled by caller if needed
        symbol=tick.symbol,
        ltp=tick.price,
        bid=tick.bid,
        ask=tick.ask,
        volume=tick.volume,
        exchange_ts=ts,
        sequence=tick.sequence,
    )


# -- TickServicer --------------------------------------------------------------

class TickServicer:
    """gRPC server embedded in the Feed Processor.

    Manages per-symbol subscriber queues so ``broadcast_tick`` is O(subscribers).
    Each ``StreamTicks`` call creates a dedicated asyncio.Queue for the client.
    """

    def __init__(self, broker_mgr=None) -> None:
        # symbol -> [asyncio.Queue, ...]
        self._subscribers: dict[str, list[asyncio.Queue]] = defaultdict(list)
        self._lock = asyncio.Lock()
        self._total_subscribers = 0
        self._broker_mgr = broker_mgr

    # -- RPC implementations ---------------------------------------------------

    async def StreamTicks(self, request, context):
        """Server-streaming RPC: yields ``Tick`` messages for requested symbols."""
        queue: asyncio.Queue = asyncio.Queue(maxsize=10_000)
        symbols = set(request.symbols)

        # Register
        async with self._lock:
            for symbol in symbols:
                self._subscribers[symbol].append(queue)
            self._total_subscribers += 1
            GRPC_SUBSCRIBERS.set(self._total_subscribers)

        peer = context.peer()
        logger.info(
            "gRPC StreamTicks: peer=%s symbols=%d", peer, len(symbols)
        )

        try:
            while not context.cancelled():
                try:
                    tick_proto = await asyncio.wait_for(queue.get(), timeout=1.0)
                    yield tick_proto
                    GRPC_TICKS_SENT.inc()
                except TimeoutError:
                    continue  # keep-alive; check context.cancelled()
        except asyncio.CancelledError:
            pass
        finally:
            async with self._lock:
                for symbol in symbols:
                    subs = self._subscribers.get(symbol, [])
                    if queue in subs:
                        subs.remove(queue)
                    if not subs:
                        self._subscribers.pop(symbol, None)
                self._total_subscribers = max(0, self._total_subscribers - 1)
                GRPC_SUBSCRIBERS.set(self._total_subscribers)
            logger.info("gRPC StreamTicks: peer=%s disconnected", peer)

    async def Subscribe(self, request, context):  # noqa: ARG002
        """Subscribe symbols to the live feed (management RPC)."""
        if not _PROTO_AVAILABLE:
            return None

        mode_str = "MODE_L2_FULL"
        if getattr(request, "mode", None) == tick_service_pb2.MODE_L1_QUOTE:
            mode_str = "MODE_L1_QUOTE"

        if self._broker_mgr and request.symbols:
            logger.info("gRPC Subscribe received: %d symbols (mode=%s)", len(request.symbols), mode_str)
            # Fire-and-forget the actual broker subscription
            asyncio.create_task(
                self._broker_mgr.subscribe(list(request.symbols), mode=mode_str)
            )

        return tick_service_pb2.SubscribeResponse(
            success=True,
            message=f"Subscribed to {len(request.symbols)} symbols in {mode_str}",
        )

    async def Unsubscribe(self, request, context):  # noqa: ARG002
        """Unsubscribe symbols from the live feed."""
        if not _PROTO_AVAILABLE:
            return None

        symbols = list(request.symbols)
        if self._broker_mgr and symbols:
            logger.info("gRPC Unsubscribe received: %d symbols", len(symbols))
            asyncio.create_task(
                self._broker_mgr.unsubscribe(symbols)
            )

        return tick_service_pb2.UnsubscribeResponse(
            success=True,
            message=f"Unsubscribed from {len(symbols)} symbols",
        )

    async def GetHealth(self, request, context):  # noqa: ARG002
        """Health check RPC."""
        if not _PROTO_AVAILABLE:
            return None
        total_symbols = sum(
            1 for subs in self._subscribers.values() if subs
        )
        return tick_service_pb2.HealthResponse(
            status="healthy",
            active_symbols=total_symbols,
            ticks_per_second=0,  # updated by metrics
        )

    # -- Broadcast (called by TieredDispatcher) --------------------------------

    async def broadcast_tick(self, tick: NormalizedTick) -> None:
        """Fan-out a tick to all gRPC subscribers for that symbol.

        Non-blocking: if a subscriber queue is full the tick is dropped
        for that subscriber only (backpressure).
        Short-circuits when no subscribers exist for the symbol to avoid
        unnecessary protobuf object allocation.
        """
        # Short-circuit: skip protobuf creation when no subscribers
        # C-01 fix: snapshot under lock to prevent TOCTOU race with StreamTicks cleanup
        async with self._lock:
            queues = list(self._subscribers.get(tick.symbol, []))
        if not queues:
            return

        tick_proto = _tick_to_proto(tick)
        if tick_proto is None:
            return
        for queue in queues:
            try:
                queue.put_nowait(tick_proto)
            except asyncio.QueueFull:
                GRPC_BACKPRESSURE.inc()

    @property
    def subscriber_count(self) -> int:
        return self._total_subscribers


# -- Server lifecycle ----------------------------------------------------------

async def start_grpc_server(
    servicer: TickServicer,
    port: int = 50051,
    max_workers: int = 4,
) -> grpc.aio.Server:
    """Create and start the gRPC async server.

    Returns the running ``grpc.aio.Server`` instance (caller must ``stop()``
    it during shutdown).
    """
    if not _PROTO_AVAILABLE:
        raise RuntimeError(
            "Cannot start gRPC server: protobuf stubs not generated.  "
            "Run: python -m grpc_tools.protoc "
            "-I../../proto --python_out=src/generated --grpc_python_out=src/generated "
            "../../proto/marketdata/v1/tick_service.proto"
        )

    server = grpc.aio.server(
        options=[
            ("grpc.so_reuseport", 1),
            ("grpc.max_send_message_length", 4 * 1024 * 1024),  # 4 MB
            ("grpc.keepalive_time_ms", 10_000),
            ("grpc.keepalive_timeout_ms", 5_000),
            ("grpc.keepalive_permit_without_calls", 1),
        ],
    )
    tick_service_pb2_grpc.add_TickServiceServicer_to_server(servicer, server)
    listen_addr = f"[::]:{port}"
    server.add_insecure_port(listen_addr)
    await server.start()
    logger.info("gRPC server listening on %s", listen_addr)
    return server
