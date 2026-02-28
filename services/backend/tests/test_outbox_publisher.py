"""Tests for OutboxPublisher — at-least-once fill event delivery."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest


class TestOutboxPublisher:
    @pytest.mark.asyncio
    async def test_sweep_publishes_pending_rows(self) -> None:
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        publisher = OutboxPublisher()

        # Mock Redis channel
        mock_redis = AsyncMock()
        mock_redis.publish = AsyncMock(return_value=1)
        publisher.register_channel("redis", mock_redis.publish)

        # Mock DB pool returning pending outbox rows
        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[
            {"id": 1, "channel": "redis", "payload": '{"event": "fill", "order_id": "o1"}'},
            {"id": 2, "channel": "redis", "payload": '{"event": "fill", "order_id": "o2"}'},
        ])
        mock_conn.execute = AsyncMock()

        mock_pool = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))
        publisher.set_db_pool(mock_pool)

        count = await publisher.sweep()
        assert count == 2
        assert mock_redis.publish.await_count == 2

    @pytest.mark.asyncio
    async def test_sweep_skips_unknown_channels(self) -> None:
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        publisher = OutboxPublisher()

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[
            {"id": 1, "channel": "unknown_channel", "payload": '{}'},
        ])
        mock_conn.execute = AsyncMock()

        mock_pool = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))
        publisher.set_db_pool(mock_pool)

        count = await publisher.sweep()
        assert count == 0

    @pytest.mark.asyncio
    async def test_sweep_no_pending_rows(self) -> None:
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        publisher = OutboxPublisher()

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[])

        mock_pool = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))
        publisher.set_db_pool(mock_pool)

        count = await publisher.sweep()
        assert count == 0

    @pytest.mark.asyncio
    async def test_channel_error_does_not_mark_published(self) -> None:
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        publisher = OutboxPublisher()

        failing_handler = AsyncMock(side_effect=ConnectionError("Redis down"))
        publisher.register_channel("redis", failing_handler)

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[
            {"id": 1, "channel": "redis", "payload": '{"event": "fill"}'},
        ])
        mock_conn.execute = AsyncMock()

        mock_pool = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))
        publisher.set_db_pool(mock_pool)

        count = await publisher.sweep()
        assert count == 0
        # execute (UPDATE published_at) should NOT have been called
        mock_conn.execute.assert_not_awaited()
