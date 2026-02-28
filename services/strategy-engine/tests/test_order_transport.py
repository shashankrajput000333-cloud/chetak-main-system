"""Tests for OrderTransport protocol implementations."""
from __future__ import annotations

from unittest.mock import AsyncMock

import pytest


@pytest.mark.asyncio
async def test_stream_transport_xadd() -> None:
    """StreamTransport uses XADD with maxlen."""
    from src.communication.order_transport import StreamTransport

    mock_redis = AsyncMock()
    mock_redis.xadd = AsyncMock(return_value=b"1234-0")

    transport = StreamTransport(mock_redis, stream_key="orders:stream")
    result = await transport.send(b'{"test": true}')

    assert result is True
    mock_redis.xadd.assert_awaited_once()
    call_args = mock_redis.xadd.call_args
    assert call_args[0][0] == "orders:stream"
    assert "payload" in call_args[0][1]


@pytest.mark.asyncio
async def test_pubsub_transport_publish() -> None:
    """PubSubTransport uses PUBLISH (existing behavior)."""
    from src.communication.order_transport import PubSubTransport

    mock_redis = AsyncMock()
    mock_redis.publish = AsyncMock(return_value=1)

    transport = PubSubTransport(mock_redis, channel="orders:new")
    result = await transport.send(b'{"test": true}')

    assert result is True
    mock_redis.publish.assert_awaited_once_with("orders:new", b'{"test": true}')


@pytest.mark.asyncio
async def test_stream_transport_returns_false_on_error() -> None:
    from src.communication.order_transport import StreamTransport

    mock_redis = AsyncMock()
    mock_redis.xadd = AsyncMock(side_effect=ConnectionError("Redis down"))

    transport = StreamTransport(mock_redis)
    result = await transport.send(b'{"test": true}')
    assert result is False
