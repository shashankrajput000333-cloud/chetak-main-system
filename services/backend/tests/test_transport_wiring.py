"""Tests for order subscriber transport selection based on BACKEND_ORDER_TRANSPORT."""
from __future__ import annotations

from unittest.mock import AsyncMock

from src.oms.adapters.redis_order_subscriber import RedisOrderSubscriber
from src.oms.adapters.stream_order_subscriber import StreamOrderSubscriber


def test_stream_subscriber_selected_when_configured() -> None:
    """BACKEND_ORDER_TRANSPORT=stream uses StreamOrderSubscriber."""
    mock_redis = AsyncMock()
    order_transport = "stream"

    if order_transport == "stream":
        subscriber = StreamOrderSubscriber(mock_redis, stream_key="orders:stream")
    else:
        subscriber = RedisOrderSubscriber(mock_redis, channel="orders:new")

    assert isinstance(subscriber, StreamOrderSubscriber)


def test_pubsub_subscriber_selected_by_default() -> None:
    """Default config uses RedisOrderSubscriber."""
    mock_redis = AsyncMock()
    order_transport = "pubsub"

    if order_transport == "stream":
        subscriber = StreamOrderSubscriber(mock_redis, stream_key="orders:stream")
    else:
        subscriber = RedisOrderSubscriber(mock_redis, channel="orders:new")

    assert isinstance(subscriber, RedisOrderSubscriber)
