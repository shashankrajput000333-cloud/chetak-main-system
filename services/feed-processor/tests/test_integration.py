"""Integration tests for the Feed Processor tick pipeline.

These tests verify the end-to-end flow from tick ingestion through all three
dispatch paths (gRPC, Redis, Kafka), using mocked external dependencies.

Test matrix (from MARKET_DATA_FEED_ARCHITECTURE.md):
  1. test_end_to_end_tick_flow       -- full pipeline, all three paths receive data
  2. test_on_tick_dispatches_all      -- dispatch() fans out to gRPC, Redis queue, Kafka queue
  3. test_backpressure_on_full_queue  -- full Kafka queue doesn't raise; metric increments
  4. test_kafka_key_partitioning      -- Kafka messages carry symbol-based keys
  5. test_sequence_gap_detection      -- forward gaps detected and recorded
  6. test_duplicate_tick_skipped      -- backward sequence ticks dropped
  7. test_shared_package_types        -- NormalizedTick comes from chetak-models
"""

from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.processing.codec import BinaryTickCodec
from src.config import FeedConfig
from src.processing.dispatcher import TieredDispatcher
from src.grpc.grpc_service import TickServicer
from src.models import NormalizedTick
from src.processing.processor import OptimizedFeedProcessor


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def config() -> FeedConfig:
    """Test configuration with small buffers for fast tests."""
    return FeedConfig(
        grpc_port=50099,
        metrics_port=8099,
        redis_url="redis://localhost:6379/15",
        kafka_bootstrap_servers="localhost:9092",
        tick_buffer_size=100,
        redis_batch_size=5,
        redis_batch_window_ms=1,
        kafka_linger_ms=0,
        fyers_enabled=False,
        zerodha_enabled=False,
        upstox_enabled=False,
        shoonya_enabled=False,
        environment="test",
    )


@pytest.fixture
def grpc_servicer() -> TickServicer:
    servicer = TickServicer()
    servicer.broadcast_tick = AsyncMock()
    return servicer


@pytest.fixture(autouse=True)
def _clear_codec():
    """Reset symbol registrations between tests."""
    BinaryTickCodec.clear()
    yield
    BinaryTickCodec.clear()


def _make_tick(
    symbol: str = "NSE:RELIANCE-EQ",
    price: float = 2456.75,
    sequence: int = 1,
) -> NormalizedTick:
    BinaryTickCodec.register_symbol(symbol)
    return NormalizedTick(
        symbol=symbol,
        timestamp=int(time.time() * 1_000),
        price=price,
        volume=1234567,
        bid=price - 0.25,
        ask=price + 0.25,
        broker="fyers",
        sequence=sequence,
    )


# ---------------------------------------------------------------------------
# 1. End-to-end tick flow
# ---------------------------------------------------------------------------


class TestEndToEndTickFlow:
    """Full pipeline: tick -> processor -> all three dispatch paths."""

    @pytest.mark.asyncio
    async def test_end_to_end_tick_flow(
        self, config: FeedConfig, grpc_servicer: TickServicer
    ) -> None:
        """Tick dispatched through processor reaches gRPC, Redis queue, Kafka queue."""
        dispatcher = TieredDispatcher(config, grpc_servicer)
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()

        tick = _make_tick(sequence=1)
        await dispatcher.dispatch(tick)

        # gRPC (critical path)
        grpc_servicer.broadcast_tick.assert_awaited_once_with(tick)

        # Redis (fast path) -- item queued
        assert dispatcher._redis_queue.qsize() == 1
        redis_item = dispatcher._redis_queue.get_nowait()
        assert redis_item["symbol"] == "NSE:RELIANCE-EQ"
        assert redis_item["price"] == 2456.75

        # Kafka (durable path) -- (key, value) queued
        assert dispatcher._kafka_queue.qsize() == 1
        key, value = dispatcher._kafka_queue.get_nowait()
        assert key == b"NSE:RELIANCE-EQ"

    @pytest.mark.asyncio
    async def test_multiple_ticks_dispatched_in_order(
        self, config: FeedConfig, grpc_servicer: TickServicer
    ) -> None:
        """Multiple ticks should be dispatched in sequence."""
        dispatcher = TieredDispatcher(config, grpc_servicer)
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()

        for i in range(5):
            tick = _make_tick(price=100.0 + i, sequence=i + 1)
            await dispatcher.dispatch(tick)

        assert grpc_servicer.broadcast_tick.await_count == 5
        assert dispatcher._redis_queue.qsize() == 5
        assert dispatcher._kafka_queue.qsize() == 5


# ---------------------------------------------------------------------------
# 2. Dispatch fans out to all paths
# ---------------------------------------------------------------------------


class TestDispatchFanout:
    """dispatch() must call gRPC and queue to Redis + Kafka."""

    @pytest.mark.asyncio
    async def test_on_tick_dispatches_to_all_paths(
        self, config: FeedConfig, grpc_servicer: TickServicer
    ) -> None:
        """Single dispatch call touches all three paths."""
        dispatcher = TieredDispatcher(config, grpc_servicer)
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()

        tick = _make_tick()
        await dispatcher.dispatch(tick)

        # gRPC called
        assert grpc_servicer.broadcast_tick.await_count == 1
        # Redis queued
        assert dispatcher._redis_queue.qsize() == 1
        # Kafka queued
        assert dispatcher._kafka_queue.qsize() == 1


# ---------------------------------------------------------------------------
# 3. Backpressure handling
# ---------------------------------------------------------------------------


class TestBackpressure:
    """Full queues must not raise -- drop + increment metric."""

    @pytest.mark.asyncio
    async def test_backpressure_on_full_kafka_queue(
        self, config: FeedConfig, grpc_servicer: TickServicer
    ) -> None:
        """Full Kafka queue should not raise; tick is dropped gracefully."""
        tiny_config = FeedConfig(
            **{**config.model_dump(), "tick_buffer_size": 1}
        )
        dispatcher = TieredDispatcher(tiny_config, grpc_servicer)
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()

        tick1 = _make_tick(sequence=1)
        tick2 = _make_tick(sequence=2)

        await dispatcher.dispatch(tick1)  # fills kafka queue
        await dispatcher.dispatch(tick2)  # should NOT raise

        # Kafka queue is bounded at 1
        assert dispatcher._kafka_queue.qsize() == 1

    @pytest.mark.asyncio
    async def test_backpressure_on_full_redis_queue(
        self, config: FeedConfig, grpc_servicer: TickServicer
    ) -> None:
        """Full Redis queue should not raise."""
        tiny_config = FeedConfig(
            **{**config.model_dump(), "tick_buffer_size": 1}
        )
        dispatcher = TieredDispatcher(tiny_config, grpc_servicer)
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()

        tick1 = _make_tick(sequence=1)
        tick2 = _make_tick(sequence=2)

        await dispatcher.dispatch(tick1)
        await dispatcher.dispatch(tick2)

        assert dispatcher._redis_queue.qsize() == 1


# ---------------------------------------------------------------------------
# 4. Kafka key-based partitioning
# ---------------------------------------------------------------------------


class TestKafkaPartitioning:
    """Kafka messages must carry symbol-encoded keys for deterministic partitioning."""

    @pytest.mark.asyncio
    async def test_kafka_key_is_symbol_bytes(
        self, config: FeedConfig, grpc_servicer: TickServicer
    ) -> None:
        """Kafka queue item must be (key, value) with key = symbol.encode()."""
        dispatcher = TieredDispatcher(config, grpc_servicer)
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()

        tick = _make_tick(symbol="NSE:NIFTY50-INDEX")
        await dispatcher.dispatch(tick)

        key, value = dispatcher._kafka_queue.get_nowait()
        assert key == b"NSE:NIFTY50-INDEX"
        assert isinstance(value, bytes)  # orjson output

    @pytest.mark.asyncio
    async def test_different_symbols_get_different_keys(
        self, config: FeedConfig, grpc_servicer: TickServicer
    ) -> None:
        """Each symbol should produce its own key."""
        dispatcher = TieredDispatcher(config, grpc_servicer)
        dispatcher._redis = AsyncMock()
        dispatcher._kafka_producer = AsyncMock()

        tick_a = _make_tick(symbol="NSE:RELIANCE-EQ", sequence=1)
        tick_b = _make_tick(symbol="NSE:INFY-EQ", sequence=1)

        await dispatcher.dispatch(tick_a)
        await dispatcher.dispatch(tick_b)

        key_a, _ = dispatcher._kafka_queue.get_nowait()
        key_b, _ = dispatcher._kafka_queue.get_nowait()

        assert key_a == b"NSE:RELIANCE-EQ"
        assert key_b == b"NSE:INFY-EQ"
        assert key_a != key_b

    @pytest.mark.asyncio
    async def test_kafka_writer_sends_with_key(
        self, config: FeedConfig, grpc_servicer: TickServicer
    ) -> None:
        """The Kafka writer loop must pass key= to producer.send()."""
        dispatcher = TieredDispatcher(config, grpc_servicer)
        dispatcher._redis = AsyncMock()
        kafka_producer = AsyncMock()
        kafka_producer.send = AsyncMock()
        dispatcher._kafka_producer = kafka_producer

        # Enqueue a (key, value) tuple directly
        dispatcher._kafka_queue.put_nowait((b"NSE:TEST", b'{"s":"NSE:TEST"}'))

        # Let the writer run one iteration then stop
        dispatcher._shutdown_event.set()
        await dispatcher._kafka_writer_loop()

        kafka_producer.send.assert_awaited_once_with(
            config.kafka_topic_ticks,
            value=b'{"s":"NSE:TEST"}',
            key=b"NSE:TEST",
        )


# ---------------------------------------------------------------------------
# 5. Sequence gap detection
# ---------------------------------------------------------------------------


class TestSequenceGapDetection:
    """Processor must detect forward and backward sequence gaps."""

    @pytest.mark.asyncio
    async def test_forward_gap_detected(self, config: FeedConfig) -> None:
        """Missing sequence numbers should trigger gap detection."""
        processor = OptimizedFeedProcessor(config)
        processor._grpc_servicer = TickServicer()
        processor._grpc_servicer.broadcast_tick = AsyncMock()

        # Mock dispatcher and Redis
        processor._dispatcher = MagicMock()
        processor._dispatcher.dispatch = AsyncMock()
        processor._redis = AsyncMock()

        # Tick 1
        tick1 = _make_tick(sequence=1)
        await processor._process_tick(tick1)

        # Tick 5 (gap: 2, 3, 4 missing)
        tick5 = _make_tick(sequence=5)
        await processor._process_tick(tick5)

        # Gap should have been recorded in Redis
        processor._redis.xadd.assert_called()
        call_args = processor._redis.xadd.call_args
        assert call_args[0][0] == "gaps:detected"
        assert call_args[0][1]["symbol"] == "NSE:RELIANCE-EQ"

    @pytest.mark.asyncio
    async def test_no_gap_for_sequential_ticks(self, config: FeedConfig) -> None:
        """Sequential ticks should not trigger gap detection."""
        processor = OptimizedFeedProcessor(config)
        processor._grpc_servicer = TickServicer()
        processor._grpc_servicer.broadcast_tick = AsyncMock()
        processor._dispatcher = MagicMock()
        processor._dispatcher.dispatch = AsyncMock()
        processor._redis = AsyncMock()

        for seq in range(1, 4):
            tick = _make_tick(sequence=seq)
            await processor._process_tick(tick)

        # Redis xadd should NOT have been called (no gaps)
        processor._redis.xadd.assert_not_called()


# ---------------------------------------------------------------------------
# 6. Duplicate tick handling
# ---------------------------------------------------------------------------


class TestDuplicateHandling:
    """Backward-sequence ticks must be dropped."""

    @pytest.mark.asyncio
    async def test_duplicate_tick_skipped(self, config: FeedConfig) -> None:
        """A tick with sequence <= last should not be dispatched."""
        processor = OptimizedFeedProcessor(config)
        processor._grpc_servicer = TickServicer()
        processor._grpc_servicer.broadcast_tick = AsyncMock()
        processor._dispatcher = MagicMock()
        processor._dispatcher.dispatch = AsyncMock()
        processor._redis = AsyncMock()

        # Tick 5 first
        tick5 = _make_tick(sequence=5)
        await processor._process_tick(tick5)

        # Tick 3 (duplicate / out of order)
        tick3 = _make_tick(sequence=3)
        await processor._process_tick(tick3)

        # Dispatcher should only have been called once (for tick 5)
        assert processor._dispatcher.dispatch.await_count == 1


# ---------------------------------------------------------------------------
# 7. Shared package type verification
# ---------------------------------------------------------------------------


class TestSharedPackageTypes:
    """Verify that feed-processor uses types from chetak-models / chetak-broker-common."""

    def test_normalized_tick_is_from_chetak_models(self) -> None:
        """NormalizedTick imported via models.py should be the shared package version."""
        from chetak_models.tick import NormalizedTick as SharedTick

        from src.models import NormalizedTick as LocalTick

        assert LocalTick is SharedTick

    def test_broker_name_is_from_chetak_broker_common(self) -> None:
        """BrokerName imported via models.py should be the shared package version."""
        from chetak_broker_common.enums import BrokerName as SharedBrokerName

        from src.models import BrokerName as LocalBrokerName

        assert LocalBrokerName is SharedBrokerName

    def test_connection_state_is_from_chetak_broker_common(self) -> None:
        """ConnectionState imported via models.py should be the shared version."""
        from chetak_broker_common.enums import ConnectionState as SharedCS

        from src.models import ConnectionState as LocalCS

        assert LocalCS is SharedCS

    def test_tick_data_is_from_chetak_models(self) -> None:
        """TickData imported via models.py should be the shared package version."""
        from chetak_models.tick import TickData as SharedTickData

        from src.models import TickData as LocalTickData

        assert LocalTickData is SharedTickData
