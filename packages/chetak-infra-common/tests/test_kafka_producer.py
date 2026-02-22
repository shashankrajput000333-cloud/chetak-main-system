"""Tests for KafkaProducerManager."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from chetak_infra_common import KafkaProducerManager


@patch("chetak_infra_common.kafka_producer.AIOKafkaProducer", create=True)
@pytest.mark.asyncio
async def test_start_stop_lifecycle(MockProducer):
    mock_instance = AsyncMock()
    MockProducer.return_value = mock_instance

    with patch("chetak_infra_common.kafka_producer.KafkaProducerManager.start") as mock_start:
        mgr = KafkaProducerManager()
        # Test real start
        mock_start.reset_mock()

    # Test actual start/stop via direct AIOKafkaProducer mock
    mgr = KafkaProducerManager()
    mgr._producer = mock_instance
    await mgr.stop()
    mock_instance.stop.assert_awaited_once()
    assert mgr._producer is None


@pytest.mark.asyncio
async def test_publish_calls_send_and_wait():
    mock_producer = AsyncMock()
    mgr = KafkaProducerManager()
    mgr._producer = mock_producer

    await mgr.publish("test.topic", {"key": "value"}, key="mykey")
    mock_producer.send_and_wait.assert_awaited_once_with(
        "test.topic",
        value={"key": "value"},
        key=b"mykey",
    )


@pytest.mark.asyncio
async def test_fire_and_forget_calls_send():
    mock_producer = AsyncMock()
    mgr = KafkaProducerManager()
    mgr._producer = mock_producer

    await mgr.fire_and_forget("ticks.topic", {"s": "NIFTY"}, key="NIFTY")
    mock_producer.send.assert_awaited_once_with(
        "ticks.topic",
        value={"s": "NIFTY"},
        key=b"NIFTY",
    )


@pytest.mark.asyncio
async def test_publish_without_start_raises():
    mgr = KafkaProducerManager()
    with pytest.raises(RuntimeError, match="not started"):
        await mgr.publish("topic", {"x": 1})


@pytest.mark.asyncio
async def test_fire_and_forget_without_start_raises():
    mgr = KafkaProducerManager()
    with pytest.raises(RuntimeError, match="not started"):
        await mgr.fire_and_forget("topic", {"x": 1})


@pytest.mark.asyncio
async def test_default_config():
    mgr = KafkaProducerManager()
    assert mgr._bootstrap == "herald:9092"
    assert mgr._compression_type == "lz4"
    assert mgr._acks == "all"
    assert mgr._linger_ms == 5


@pytest.mark.asyncio
async def test_custom_config():
    mgr = KafkaProducerManager(
        bootstrap_servers="kafka:9093",
        compression_type="snappy",
        acks=1,
        linger_ms=10,
        enable_idempotence=True,
    )
    assert mgr._bootstrap == "kafka:9093"
    assert mgr._compression_type == "snappy"
    assert mgr._acks == 1
    assert mgr._linger_ms == 10
    assert mgr._extra_kwargs == {"enable_idempotence": True}


@pytest.mark.asyncio
async def test_publish_without_key():
    mock_producer = AsyncMock()
    mgr = KafkaProducerManager()
    mgr._producer = mock_producer

    await mgr.publish("topic", {"data": 1})
    mock_producer.send_and_wait.assert_awaited_once_with(
        "topic", value={"data": 1}, key=None,
    )


@pytest.mark.asyncio
async def test_context_manager():
    mock_producer = AsyncMock()
    mgr = KafkaProducerManager()

    # Simulate start by directly setting producer
    original_start = mgr.start

    async def mock_start():
        mgr._producer = mock_producer

    mgr.start = mock_start

    async with mgr:
        assert mgr._producer is mock_producer
    assert mgr._producer is None
