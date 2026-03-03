"""Tests for instrument metadata cache pub/sub refresh."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _make_mock_pubsub(fake_listen_fn):
    """Create a mock pubsub with sync pubsub() and async subscribe/listen."""
    mock_pubsub = MagicMock()
    mock_pubsub.subscribe = AsyncMock()
    mock_pubsub.listen = fake_listen_fn
    return mock_pubsub


def _make_mock_redis(mock_pubsub):
    """Create a mock Redis whose .pubsub() returns the given mock synchronously."""
    mock_redis = MagicMock()
    mock_redis.pubsub.return_value = mock_pubsub
    return mock_redis


@pytest.mark.asyncio
async def test_instrument_update_triggers_cache_refresh():
    """Receiving instruments:updated message triggers cache.refresh()."""
    from src.processing.processor import OptimizedFeedProcessor

    with patch.object(OptimizedFeedProcessor, "__init__", lambda self, *a, **kw: None):
        processor = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        processor._redis_manager = MagicMock()
        processor._shutdown_event = asyncio.Event()
        processor._instrument_cache = MagicMock()
        processor._background_tasks = set()

        async def fake_listen():
            yield {"type": "subscribe", "channel": b"instruments:updated"}
            yield {"type": "message", "channel": b"instruments:updated", "data": b"{}"}
            # After message, set shutdown to break loop
            processor._shutdown_event.set()

        mock_pubsub = _make_mock_pubsub(fake_listen)
        mock_redis = _make_mock_redis(mock_pubsub)
        processor._redis_manager.get = AsyncMock(return_value=mock_redis)

        await processor._listen_instrument_updates()

        # Verify cache was refreshed exactly once (subscribe msg ignored)
        processor._instrument_cache.refresh.assert_called_once()


@pytest.mark.asyncio
async def test_instrument_update_listener_ignores_subscribe_message():
    """Subscribe ack messages (type=subscribe) do not trigger refresh."""
    from src.processing.processor import OptimizedFeedProcessor

    with patch.object(OptimizedFeedProcessor, "__init__", lambda self, *a, **kw: None):
        processor = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        processor._redis_manager = MagicMock()
        processor._shutdown_event = asyncio.Event()
        processor._instrument_cache = MagicMock()
        processor._background_tasks = set()

        async def fake_listen():
            yield {"type": "subscribe", "channel": b"instruments:updated"}
            processor._shutdown_event.set()

        mock_pubsub = _make_mock_pubsub(fake_listen)
        mock_redis = _make_mock_redis(mock_pubsub)
        processor._redis_manager.get = AsyncMock(return_value=mock_redis)

        await processor._listen_instrument_updates()

        processor._instrument_cache.refresh.assert_not_called()


@pytest.mark.asyncio
async def test_instrument_update_listener_error_doesnt_crash():
    """Listener error is caught and logged, doesn't crash processor."""
    from src.processing.processor import OptimizedFeedProcessor

    with patch.object(OptimizedFeedProcessor, "__init__", lambda self, *a, **kw: None):
        processor = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        processor._redis_manager = MagicMock()
        processor._shutdown_event = asyncio.Event()
        processor._instrument_cache = MagicMock()
        processor._background_tasks = set()

        # Mock Redis that raises on get()
        processor._redis_manager.get = AsyncMock(side_effect=ConnectionError("Redis down"))

        # Should not raise -- error is caught and logged
        await processor._listen_instrument_updates()


@pytest.mark.asyncio
async def test_instrument_update_listener_handles_cancelled():
    """CancelledError (shutdown) exits cleanly without logging a warning."""
    from src.processing.processor import OptimizedFeedProcessor

    with patch.object(OptimizedFeedProcessor, "__init__", lambda self, *a, **kw: None):
        processor = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        processor._redis_manager = MagicMock()
        processor._shutdown_event = asyncio.Event()
        processor._instrument_cache = MagicMock()
        processor._background_tasks = set()

        async def fake_listen():
            raise asyncio.CancelledError()
            yield  # noqa: RET503 -- makes this an async generator

        mock_pubsub = _make_mock_pubsub(fake_listen)
        mock_redis = _make_mock_redis(mock_pubsub)
        processor._redis_manager.get = AsyncMock(return_value=mock_redis)

        # Should not raise
        await processor._listen_instrument_updates()
        processor._instrument_cache.refresh.assert_not_called()


@pytest.mark.asyncio
async def test_instrument_update_refresh_failure_continues():
    """If cache.refresh() raises, listener continues processing."""
    from src.processing.processor import OptimizedFeedProcessor

    with patch.object(OptimizedFeedProcessor, "__init__", lambda self, *a, **kw: None):
        processor = OptimizedFeedProcessor.__new__(OptimizedFeedProcessor)
        processor._redis_manager = MagicMock()
        processor._shutdown_event = asyncio.Event()
        processor._instrument_cache = MagicMock()
        processor._instrument_cache.refresh.side_effect = [RuntimeError("boom"), None]
        processor._background_tasks = set()

        async def fake_listen():
            yield {"type": "subscribe", "channel": b"instruments:updated"}
            yield {"type": "message", "channel": b"instruments:updated", "data": b"1"}
            yield {"type": "message", "channel": b"instruments:updated", "data": b"2"}
            processor._shutdown_event.set()

        mock_pubsub = _make_mock_pubsub(fake_listen)
        mock_redis = _make_mock_redis(mock_pubsub)
        processor._redis_manager.get = AsyncMock(return_value=mock_redis)

        await processor._listen_instrument_updates()

        # refresh called twice: first raises, second succeeds
        assert processor._instrument_cache.refresh.call_count == 2
