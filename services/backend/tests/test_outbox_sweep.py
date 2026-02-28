"""Tests for outbox sweep wiring in backend lifespan."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import orjson
import pytest

from src.oms.lifecycle.outbox_publisher import OutboxPublisher


@pytest.mark.asyncio
async def test_sweep_publishes_to_redis_channel() -> None:
    """Outbox sweep dispatches 'redis' channel rows to Redis pub/sub handler."""
    publisher = OutboxPublisher()

    published: list[str] = []

    async def redis_handler(payload: str) -> None:
        published.append(payload)

    publisher.register_channel("redis", redis_handler)

    # Mock DB pool with pending outbox rows
    row = {
        "id": 1,
        "channel": "redis",
        "payload": orjson.dumps({
            "event": "order_fill",
            "order_id": "abc-123",
            "fill_qty": 10,
            "fill_price": "100.50",
            "strategy_id": "momentum_1",
            "symbol": "NSE:RELIANCE",
            "side": "buy",
        }).decode(),
    }

    mock_conn = AsyncMock()
    mock_conn.fetch = AsyncMock(return_value=[row])
    mock_conn.execute = AsyncMock()

    mock_pool = AsyncMock()
    mock_pool.acquire = MagicMock(return_value=AsyncMock(
        __aenter__=AsyncMock(return_value=mock_conn),
        __aexit__=AsyncMock(return_value=False),
    ))

    publisher.set_db_pool(mock_pool)
    count = await publisher.sweep()

    assert count == 1
    assert len(published) == 1
    assert "momentum_1" in published[0]
    # Verify the outbox row was marked as published
    mock_conn.execute.assert_awaited_once()
    assert "published_at" in str(mock_conn.execute.call_args)


@pytest.mark.asyncio
async def test_periodic_outbox_sweep_runs() -> None:
    """Periodic outbox sweep function calls sweep() at interval."""
    from src.main import _periodic_outbox_sweep

    mock_publisher = AsyncMock(spec=OutboxPublisher)
    mock_publisher.sweep = AsyncMock(return_value=2)

    task = asyncio.create_task(_periodic_outbox_sweep(mock_publisher, interval=0))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert mock_publisher.sweep.await_count >= 1


@pytest.mark.asyncio
async def test_periodic_outbox_sweep_error_resilient() -> None:
    """Sweep errors don't crash the periodic task."""
    from src.main import _periodic_outbox_sweep

    mock_publisher = AsyncMock(spec=OutboxPublisher)
    mock_publisher.sweep = AsyncMock(side_effect=ConnectionError("DB down"))

    task = asyncio.create_task(_periodic_outbox_sweep(mock_publisher, interval=0))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # Should have retried despite errors
    assert mock_publisher.sweep.await_count >= 1
