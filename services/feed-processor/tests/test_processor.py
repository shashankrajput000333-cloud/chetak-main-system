"""Tests for OptimizedFeedProcessor -- sequence validation, DLQ, shutdown."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.processing.codec import BinaryTickCodec
from src.config import FeedConfig
from src.models import NormalizedTick
from src.processing.processor import OptimizedFeedProcessor


@pytest.fixture
def config() -> FeedConfig:
    return FeedConfig(
        redis_url="redis://localhost:6379/15",
        kafka_bootstrap_servers="localhost:9092",
        tick_buffer_size=100,
        fyers_enabled=False,
        zerodha_enabled=False,
        upstox_enabled=False,
        shoonya_enabled=False,
        environment="test",
    )


def _make_tick(symbol: str = "NSE:RELIANCE-EQ", seq: int = 1) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        timestamp=1707580800000,
        price=2456.75,
        volume=1234567,
        broker="fyers",
        sequence=seq,
    )


class TestSequenceValidation:
    """P0 fix: Sequence gap detection per symbol."""

    @pytest.mark.asyncio
    async def test_sequential_ticks_are_processed(self, config: FeedConfig) -> None:
        """Ticks with consecutive sequences should all be dispatched."""
        processor = OptimizedFeedProcessor(config)
        processor._dispatcher = AsyncMock()
        processor._dispatcher.dispatch = AsyncMock()
        processor._redis = AsyncMock()

        BinaryTickCodec.clear()

        for seq in range(1, 5):
            tick = _make_tick(seq=seq)
            await processor._process_tick(tick)

        assert processor._dispatcher.dispatch.await_count == 4

    @pytest.mark.asyncio
    async def test_duplicate_tick_is_skipped(self, config: FeedConfig) -> None:
        """Duplicate sequence number should be dropped."""
        processor = OptimizedFeedProcessor(config)
        processor._dispatcher = AsyncMock()
        processor._dispatcher.dispatch = AsyncMock()
        processor._redis = AsyncMock()

        BinaryTickCodec.clear()

        await processor._process_tick(_make_tick(seq=5))
        await processor._process_tick(_make_tick(seq=5))  # duplicate

        assert processor._dispatcher.dispatch.await_count == 1

    @pytest.mark.asyncio
    async def test_gap_is_recorded(self, config: FeedConfig) -> None:
        """Forward sequence gap should trigger gap recording."""
        processor = OptimizedFeedProcessor(config)
        processor._dispatcher = AsyncMock()
        processor._dispatcher.dispatch = AsyncMock()
        processor._redis = AsyncMock()
        processor._redis.xadd = AsyncMock()

        BinaryTickCodec.clear()

        await processor._process_tick(_make_tick(seq=1))
        await processor._process_tick(_make_tick(seq=5))  # gap: 2, 3, 4 missing

        # Gap should be recorded in Redis
        processor._redis.xadd.assert_awaited()
        # Both ticks should still be dispatched
        assert processor._dispatcher.dispatch.await_count == 2

    @pytest.mark.asyncio
    async def test_zero_sequence_skips_validation(self, config: FeedConfig) -> None:
        """Sequence 0 means broker doesn't provide sequences -- skip check."""
        processor = OptimizedFeedProcessor(config)
        processor._dispatcher = AsyncMock()
        processor._dispatcher.dispatch = AsyncMock()
        processor._redis = AsyncMock()

        BinaryTickCodec.clear()

        await processor._process_tick(_make_tick(seq=0))
        await processor._process_tick(_make_tick(seq=0))

        assert processor._dispatcher.dispatch.await_count == 2


class TestDLQ:
    """Dead-letter queue for failed ticks."""

    @pytest.mark.asyncio
    async def test_dispatch_failure_sends_to_dlq(self, config: FeedConfig) -> None:
        processor = OptimizedFeedProcessor(config)
        processor._dispatcher = AsyncMock()
        processor._dispatcher.dispatch = AsyncMock(side_effect=RuntimeError("fail"))
        processor._redis = AsyncMock()
        processor._redis.xadd = AsyncMock()

        BinaryTickCodec.clear()

        await processor._process_tick(_make_tick(seq=1))

        # Should have written to DLQ
        calls = processor._redis.xadd.await_args_list
        dlq_calls = [c for c in calls if c.args[0] == "tick:dlq"]
        assert len(dlq_calls) == 1


class TestGracefulShutdown:
    """P0 fix: Per-component timeouts during shutdown."""

    @pytest.mark.asyncio
    async def test_shutdown_stops_all_components(self, config: FeedConfig) -> None:
        processor = OptimizedFeedProcessor(config)
        processor._broker_mgr = AsyncMock()
        processor._broker_mgr.stop = AsyncMock()
        processor._dispatcher = AsyncMock()
        processor._dispatcher.shutdown = AsyncMock()
        processor._dispatcher.redis_queue_size = 0
        processor._dispatcher.kafka_queue_size = 0
        processor._grpc_server = AsyncMock()
        processor._grpc_server.stop = AsyncMock()
        processor._redis_manager = AsyncMock()
        processor._redis_manager.close_all = AsyncMock()

        await processor.shutdown()

        processor._broker_mgr.stop.assert_awaited_once()
        processor._dispatcher.shutdown.assert_awaited_once()
        processor._redis_manager.close_all.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_shutdown_handles_timeout(self, config: FeedConfig) -> None:
        """Shutdown should not raise even if a component times out."""
        processor = OptimizedFeedProcessor(config)

        # Broker stop hangs forever
        async def hang_forever():
            await asyncio.sleep(100)

        processor._broker_mgr = AsyncMock()
        processor._broker_mgr.stop = hang_forever
        processor._dispatcher = AsyncMock()
        processor._dispatcher.shutdown = AsyncMock()
        processor._dispatcher.redis_queue_size = 0
        processor._dispatcher.kafka_queue_size = 0
        processor._grpc_server = None
        processor._redis = AsyncMock()
        processor._redis.close = AsyncMock()

        # Should complete without raising (5s timeout on broker stop)
        await asyncio.wait_for(processor.shutdown(), timeout=10)
