"""Tests for TieredDispatcher -- three-path tick distribution."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.processing.codec import BinaryTickCodec
from src.config import FeedConfig
from src.processing.dispatcher import TieredDispatcher
from src.grpc.grpc_service import TickServicer
from src.models import NormalizedTick


@pytest.fixture
def config() -> FeedConfig:
    return FeedConfig(
        redis_url="redis://localhost:6379/15",
        kafka_bootstrap_servers="localhost:9092",
        tick_buffer_size=100,
        redis_batch_size=5,
        redis_batch_window_ms=1,
        environment="test",
    )


@pytest.fixture
def grpc_servicer() -> TickServicer:
    servicer = TickServicer()
    # Mock broadcast to avoid needing proto stubs
    servicer.broadcast_tick = AsyncMock()
    return servicer


@pytest.fixture
def tick() -> NormalizedTick:
    BinaryTickCodec.clear()
    BinaryTickCodec.register_symbol("NSE:RELIANCE-EQ")
    return NormalizedTick(
        symbol="NSE:RELIANCE-EQ",
        timestamp=1707580800000,
        price=2456.75,
        volume=1234567,
        bid=2456.50,
        ask=2457.00,
        broker="fyers",
        sequence=42,
    )


class TestTieredDispatcher:
    """Test tick dispatch to all three paths."""

    @pytest.mark.asyncio
    async def test_dispatch_calls_grpc_broadcast(
        self, config: FeedConfig, grpc_servicer: TickServicer, tick: NormalizedTick
    ) -> None:
        """gRPC broadcast must be called for every dispatched tick."""
        dispatcher = TieredDispatcher(config, grpc_servicer)

        # Mock Redis and Kafka to avoid real connections
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()
        dispatcher._shutdown_event = asyncio.Event()

        await dispatcher.dispatch(tick)

        grpc_servicer.broadcast_tick.assert_awaited_once_with(tick)

    @pytest.mark.asyncio
    async def test_dispatch_queues_for_redis(
        self, config: FeedConfig, grpc_servicer: TickServicer, tick: NormalizedTick
    ) -> None:
        """Tick must be queued for the Redis writer."""
        dispatcher = TieredDispatcher(config, grpc_servicer)
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()

        await dispatcher.dispatch(tick)

        assert dispatcher._redis_queue.qsize() == 1
        item = dispatcher._redis_queue.get_nowait()
        assert item["symbol"] == "NSE:RELIANCE-EQ"
        assert item["price"] == 2456.75

    @pytest.mark.asyncio
    async def test_dispatch_queues_for_kafka(
        self, config: FeedConfig, grpc_servicer: TickServicer, tick: NormalizedTick
    ) -> None:
        """Tick must be queued for the Kafka writer as (key, value) tuple."""
        dispatcher = TieredDispatcher(config, grpc_servicer)
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()

        await dispatcher.dispatch(tick)

        assert dispatcher._kafka_queue.qsize() == 1
        key, value = dispatcher._kafka_queue.get_nowait()
        assert key == b"NSE:RELIANCE-EQ"
        assert b'"s":"NSE:RELIANCE-EQ"' in value

    @pytest.mark.asyncio
    async def test_redis_backpressure(
        self, config: FeedConfig, grpc_servicer: TickServicer, tick: NormalizedTick
    ) -> None:
        """When Redis queue is full, dispatch should not raise."""
        config_small = FeedConfig(
            **{**config.model_dump(), "tick_buffer_size": 1}
        )
        dispatcher = TieredDispatcher(config_small, grpc_servicer)
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()

        # Fill the queue
        await dispatcher.dispatch(tick)
        # Second dispatch should not raise (backpressure handled)
        await dispatcher.dispatch(tick)
        # Queue should still be size 1 (second was dropped)
        assert dispatcher._redis_queue.qsize() == 1

    @pytest.mark.asyncio
    async def test_redis_writer_flushes_batch(
        self, config: FeedConfig, grpc_servicer: TickServicer, mock_redis
    ) -> None:
        """Redis writer should flush batched items via pipeline."""
        BinaryTickCodec.clear()
        BinaryTickCodec.register_symbol("NSE:TEST")

        dispatcher = TieredDispatcher(config, grpc_servicer)
        dispatcher._redis = mock_redis

        # Enqueue items
        for i in range(3):
            dispatcher._redis_queue.put_nowait(
                {
                    "symbol": "NSE:TEST",
                    "timestamp": 1000 + i,
                    "price": 100.0 + i,
                    "volume": float(1000 + i),
                    "sequence": i,
                }
            )

        # Run one iteration of the writer
        dispatcher._shutdown_event.set()  # so it exits after one loop
        await dispatcher._redis_writer_loop()

        # Pipeline should have been executed
        mock_redis.pipeline.assert_called()
