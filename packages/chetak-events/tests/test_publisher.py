"""Unit tests for EventPublisher."""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from chetak_events import EventPublisher, OrderEvent


@pytest.fixture
def mock_kafka_producer():
    """Mock AIOKafkaProducer (patched at import site inside start())."""
    with patch("aiokafka.AIOKafkaProducer") as mock:
        producer = AsyncMock()
        mock.return_value = producer
        yield producer


@pytest.fixture
def mock_kafka_manager():
    """Mock KafkaProducerManager."""
    mgr = AsyncMock()
    mgr.fire_and_forget = AsyncMock()
    mgr.publish = AsyncMock()
    return mgr


def _make_order_event() -> OrderEvent:
    return OrderEvent(
        event_id="evt_001",
        timestamp=1234567890000,
        order_id="ord_001",
        symbol="NSE:NIFTY 50",
        user_id="user_001",
    )


# ── Standalone mode tests ────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_event_publisher_start_stop(mock_kafka_producer):
    """Test EventPublisher start and stop in standalone mode."""
    publisher = EventPublisher("localhost:9092")

    await publisher.start()
    assert publisher._started is True
    mock_kafka_producer.start.assert_called_once()

    await publisher.stop()
    assert publisher._started is False
    mock_kafka_producer.stop.assert_called_once()


@pytest.mark.asyncio
async def test_event_publisher_publish(mock_kafka_producer):
    """Test publishing an event in standalone mode."""
    publisher = EventPublisher("localhost:9092")
    await publisher.start()

    event = _make_order_event()
    await publisher.publish(event)

    mock_kafka_producer.send_and_wait.assert_called_once()
    call_args = mock_kafka_producer.send_and_wait.call_args
    assert call_args.kwargs["topic"] == "trading.events.orders"
    assert call_args.kwargs["key"] == b"evt_001"

    await publisher.stop()


@pytest.mark.asyncio
async def test_event_publisher_context_manager(mock_kafka_producer):
    """Test EventPublisher as async context manager."""
    async with EventPublisher("localhost:9092") as publisher:
        assert publisher._started is True
        mock_kafka_producer.start.assert_called_once()

    mock_kafka_producer.stop.assert_called_once()


@pytest.mark.asyncio
async def test_event_publisher_not_started():
    """Test publishing without starting raises error."""
    publisher = EventPublisher("localhost:9092")
    event = _make_order_event()

    with pytest.raises(RuntimeError, match="EventPublisher not started"):
        await publisher.publish(event)


# ── Shared KafkaProducerManager mode tests ───────────────────────────────


@pytest.mark.asyncio
async def test_publisher_with_kafka_manager(mock_kafka_manager):
    """Test EventPublisher using shared KafkaProducerManager."""
    publisher = EventPublisher(kafka_manager=mock_kafka_manager)
    await publisher.start()
    assert publisher._started is True

    event = _make_order_event()
    await publisher.publish(event)

    mock_kafka_manager.fire_and_forget.assert_called_once()
    call_args = mock_kafka_manager.fire_and_forget.call_args
    # fire_and_forget(topic, value=..., key=...) -- topic is first positional arg
    assert call_args.args[0] == "trading.events.orders"

    await publisher.stop()
    assert publisher._started is False


@pytest.mark.asyncio
async def test_publisher_manager_mode_no_standalone_producer(mock_kafka_manager):
    """Manager mode should not create a standalone AIOKafkaProducer."""
    publisher = EventPublisher(kafka_manager=mock_kafka_manager)
    await publisher.start()
    assert publisher._standalone_producer is None
    await publisher.stop()


@pytest.mark.asyncio
async def test_publisher_manager_graceful_on_failure(mock_kafka_manager):
    """Manager mode logs warning but does not raise on publish failure."""
    mock_kafka_manager.fire_and_forget.side_effect = Exception("Kafka down")
    publisher = EventPublisher(kafka_manager=mock_kafka_manager)
    await publisher.start()

    event = _make_order_event()
    # Should not raise -- fire-and-forget is best-effort
    await publisher.publish(event)
    await publisher.stop()
