"""Test Kafka startup retry configuration."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest


@pytest.mark.asyncio
async def test_kafka_retries_five_times() -> None:
    """Kafka connection should retry 5 times before giving up."""
    attempts = []

    class FailingKafkaManager:
        def __init__(self, **kwargs):
            pass

        async def start(self):
            attempts.append(1)
            raise ConnectionError("Kafka not ready")

    with patch("src.main.KafkaProducerManager", FailingKafkaManager):
        from src.main import _kafka_connect

        result = await _kafka_connect("herald:9092", initial_delay=0)
        assert result is None  # Failed to connect
        assert len(attempts) == 5  # Retried 5 times


@pytest.mark.asyncio
async def test_kafka_succeeds_on_third_attempt() -> None:
    """Kafka should succeed if available after a few failures."""
    attempts = []

    class EventuallyWorksKafkaManager:
        def __init__(self, **kwargs):
            pass

        async def start(self):
            attempts.append(1)
            if len(attempts) < 3:
                raise ConnectionError("Not yet")

        async def stop(self):
            pass

    mock_ep = AsyncMock()
    mock_ep.start = AsyncMock()

    with patch("src.main.KafkaProducerManager", EventuallyWorksKafkaManager), \
         patch("src.main.EventPublisher", return_value=mock_ep):
        from src.main import _kafka_connect

        result = await _kafka_connect("herald:9092", initial_delay=0)
        assert result is not None
        kafka_mgr, event_pub = result
        assert kafka_mgr is not None
        assert len(attempts) == 3  # Failed twice, succeeded third
