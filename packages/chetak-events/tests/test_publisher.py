"""Unit tests for EventPublisher."""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from chetak_events import EventPublisher, OrderEvent


@pytest.fixture
def mock_kafka_producer():
    """Mock AIOKafkaProducer."""
    with patch("chetak_events.publisher.AIOKafkaProducer") as mock:
        producer = AsyncMock()
        mock.return_value = producer
        yield producer


@pytest.mark.asyncio
async def test_event_publisher_start_stop(mock_kafka_producer):
    """Test EventPublisher start and stop."""
    publisher = EventPublisher("localhost:9092")
    
    # Start publisher
    await publisher.start()
    assert publisher._started is True
    mock_kafka_producer.start.assert_called_once()
    
    # Stop publisher
    await publisher.stop()
    assert publisher._started is False
    mock_kafka_producer.stop.assert_called_once()


@pytest.mark.asyncio
async def test_event_publisher_publish(mock_kafka_producer):
    """Test publishing an event."""
    publisher = EventPublisher("localhost:9092")
    await publisher.start()
    
    # Create test event
    event = OrderEvent(
        event_id="evt_001",
        timestamp=1234567890000,
        order_id="ord_001",
        symbol="NSE:NIFTY 50",
        user_id="user_001",
    )
    
    # Publish event
    await publisher.publish(event)
    
    # Verify Kafka send was called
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
    
    # Should be stopped after context exit
    mock_kafka_producer.stop.assert_called_once()


@pytest.mark.asyncio
async def test_event_publisher_not_started():
    """Test publishing without starting raises error."""
    publisher = EventPublisher("localhost:9092")
    
    event = OrderEvent(
        event_id="evt_001",
        timestamp=1234567890000,
        order_id="ord_001",
        symbol="NSE:NIFTY 50",
        user_id="user_001",
    )
    
    with pytest.raises(RuntimeError, match="EventPublisher not started"):
        await publisher.publish(event)
