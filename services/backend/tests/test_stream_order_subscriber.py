"""Tests for StreamOrderSubscriber — Redis Streams consumer."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio
async def test_stream_subscriber_creates_group() -> None:
    """Subscriber creates consumer group on start."""
    from src.oms.adapters.stream_order_subscriber import StreamOrderSubscriber

    mock_redis = AsyncMock()
    mock_redis.xgroup_create = AsyncMock()
    # Return empty on first call (pending recovery), then block indefinitely
    mock_redis.xreadgroup = AsyncMock(side_effect=[[], asyncio.CancelledError()])

    sub = StreamOrderSubscriber(mock_redis, stream_key="orders:stream", group="oms")

    callback = AsyncMock()
    with pytest.raises(asyncio.CancelledError):
        await sub.start(callback)

    mock_redis.xgroup_create.assert_awaited_once()


@pytest.mark.asyncio
async def test_stream_subscriber_processes_and_acks() -> None:
    """Messages are processed then acknowledged."""
    from src.oms.adapters.stream_order_subscriber import StreamOrderSubscriber

    mock_redis = AsyncMock()
    mock_redis.xgroup_create = AsyncMock()
    mock_redis.xack = AsyncMock()

    # Simulate one message then cancel
    import orjson
    msg_data = orjson.dumps({
        "strategy_id": "test",
        "symbol": "NSE:RELIANCE",
        "side": "buy",
        "quantity": 10,
        "price": "2500.00",
    })

    mock_redis.xreadgroup = AsyncMock(side_effect=[
        [],  # pending recovery (empty)
        [["orders:stream", [("1-0", {"payload": msg_data})]]],  # new message
        asyncio.CancelledError(),
    ])

    sub = StreamOrderSubscriber(mock_redis, stream_key="orders:stream", group="oms")
    callback = AsyncMock()

    with pytest.raises(asyncio.CancelledError):
        await sub.start(callback)

    callback.assert_awaited_once()
    mock_redis.xack.assert_awaited_once()


@pytest.mark.asyncio
async def test_stream_subscriber_group_already_exists() -> None:
    """If group exists, creation is silently skipped."""
    from src.oms.adapters.stream_order_subscriber import StreamOrderSubscriber

    mock_redis = AsyncMock()
    mock_redis.xgroup_create = AsyncMock(
        side_effect=Exception("BUSYGROUP Consumer Group name already exists"),
    )
    mock_redis.xreadgroup = AsyncMock(side_effect=[[], asyncio.CancelledError()])

    sub = StreamOrderSubscriber(mock_redis, stream_key="orders:stream", group="oms")

    with pytest.raises(asyncio.CancelledError):
        await sub.start(AsyncMock())

    # Should not raise — BUSYGROUP is expected
