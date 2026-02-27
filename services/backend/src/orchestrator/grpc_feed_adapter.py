"""gRPC FeedAdapter -- concrete FeedAdapter for feed-processor communication.

Wraps the Feed Processor's gRPC TickService Subscribe/Unsubscribe RPCs.
Falls back gracefully (logs warning, no-op) if the channel is unavailable.
"""
from __future__ import annotations

import logging

import grpc

from .subscription_coordinator import FeedAdapter

logger = logging.getLogger(__name__)


class GrpcFeedAdapter(FeedAdapter):
    """FeedAdapter implementation using gRPC to communicate with Feed Processor (Pod 4).

    Usage::

        adapter = GrpcFeedAdapter("scout:50051")
        coordinator = SubscriptionCoordinator(feed_adapter=adapter)
    """

    def __init__(self, channel_address: str = "scout:50051") -> None:
        self._address = channel_address
        self._channel: grpc.aio.Channel | None = None
        self._stub = None

    async def _ensure_channel(self) -> bool:
        """Create channel and stub if not already connected. Returns True if ready."""
        if self._channel is not None:
            return self._stub is not None

        try:
            self._channel = grpc.aio.insecure_channel(
                self._address,
                options=[
                    ("grpc.keepalive_time_ms", 10_000),
                    ("grpc.keepalive_timeout_ms", 5_000),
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
                    tick_service_pb2_grpc,
                )
                self._stub = tick_service_pb2_grpc.TickServiceStub(self._channel)
            except Exception:
                logger.warning(
                    "gRPC stubs not available for FeedAdapter. "
                    "Feed subscriptions will be no-ops until stubs are generated."
                )
                return False
            return True
        except Exception:
            logger.warning("Failed to create gRPC channel to %s", self._address)
            return False

    async def subscribe(self, symbols: list[str], mode: str = "MODE_L2_FULL") -> None:
        """Subscribe to market data for the given symbols via gRPC."""
        if not symbols:
            return

        ready = await self._ensure_channel()
        if not ready or self._stub is None:
            logger.warning("gRPC feed adapter not ready, skipping subscribe for %s", symbols)
            return

        try:
            from chetak_stubs.marketdata.v1 import tick_service_pb2

            proto_mode = tick_service_pb2.MODE_L2_FULL
            if mode == "MODE_L1_QUOTE":
                proto_mode = tick_service_pb2.MODE_L1_QUOTE

            request = tick_service_pb2.SubscribeRequest(symbols=symbols, mode=proto_mode)
            await self._stub.Subscribe(request, timeout=10.0)
            logger.info("gRPC subscribe succeeded for %d symbols in %s mode", len(symbols), mode)
        except grpc.aio.AioRpcError as e:
            logger.warning("gRPC subscribe failed (%s): %s", e.code(), e.details())
        except Exception:
            logger.exception("Unexpected error in gRPC subscribe")

    async def unsubscribe(self, symbols: list[str]) -> None:
        """Unsubscribe from market data for the given symbols via gRPC."""
        if not symbols:
            return

        ready = await self._ensure_channel()
        if not ready or self._stub is None:
            logger.warning("gRPC feed adapter not ready, skipping unsubscribe for %s", symbols)
            return

        try:
            from chetak_stubs.marketdata.v1 import tick_service_pb2

            request = tick_service_pb2.UnsubscribeRequest(symbols=symbols)
            await self._stub.Unsubscribe(request, timeout=10.0)
            logger.info("gRPC unsubscribe succeeded for %d symbols", len(symbols))
        except grpc.aio.AioRpcError as e:
            logger.warning("gRPC unsubscribe failed (%s): %s", e.code(), e.details())
        except Exception:
            logger.exception("Unexpected error in gRPC unsubscribe")

    async def close(self) -> None:
        """Close the gRPC channel."""
        if self._channel:
            await self._channel.close()
            self._channel = None
            self._stub = None
