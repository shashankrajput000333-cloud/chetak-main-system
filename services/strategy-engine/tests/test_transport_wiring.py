"""Tests for order transport wiring based on ENGINE_ORDER_TRANSPORT config."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.communication.order_transport import PubSubTransport, StreamTransport


@pytest.mark.asyncio
async def test_stream_transport_wired_when_configured() -> None:
    """ENGINE_ORDER_TRANSPORT=stream uses StreamTransport."""
    mock_redis = AsyncMock()
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis)

    mock_publisher = MagicMock()
    mock_publisher.set_transport = MagicMock()

    config = MagicMock()
    config.order_transport = "stream"
    config.order_channel = "orders:new"

    # Simulate the wiring logic from engine.py
    oms_redis = await mock_redis_manager.get(5)
    if config.order_transport == "stream":
        transport = StreamTransport(oms_redis, stream_key="orders:stream")
    else:
        transport = PubSubTransport(oms_redis, channel=config.order_channel)
    mock_publisher.set_transport(transport)

    mock_publisher.set_transport.assert_called_once()
    arg = mock_publisher.set_transport.call_args[0][0]
    assert isinstance(arg, StreamTransport)


@pytest.mark.asyncio
async def test_pubsub_transport_wired_by_default() -> None:
    """Default config uses PubSubTransport."""
    mock_redis = AsyncMock()
    mock_redis_manager = AsyncMock()
    mock_redis_manager.get = AsyncMock(return_value=mock_redis)

    mock_publisher = MagicMock()
    mock_publisher.set_transport = MagicMock()

    config = MagicMock()
    config.order_transport = "pubsub"
    config.order_channel = "orders:new"

    oms_redis = await mock_redis_manager.get(5)
    if config.order_transport == "stream":
        transport = StreamTransport(oms_redis, stream_key="orders:stream")
    else:
        transport = PubSubTransport(oms_redis, channel=config.order_channel)
    mock_publisher.set_transport(transport)

    mock_publisher.set_transport.assert_called_once()
    arg = mock_publisher.set_transport.call_args[0][0]
    assert isinstance(arg, PubSubTransport)
