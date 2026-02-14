"""Shared fixtures for feed-processor tests."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.config import FeedConfig
from src.models import NormalizedTick


@pytest.fixture
def sample_tick() -> NormalizedTick:
    """A normalised tick for testing."""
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


@pytest.fixture
def sample_tick_dict() -> dict:
    """A raw tick dict (before normalisation)."""
    return {
        "symbol": "NSE:RELIANCE-EQ",
        "ltp": 2456.75,
        "volume": 1234567,
        "bid": 2456.50,
        "ask": 2457.00,
        "timestamp": 1707580800000,
        "seq_no": 42,
    }


@pytest.fixture
def feed_config() -> FeedConfig:
    """Test configuration with sane defaults."""
    return FeedConfig(
        grpc_port=50051,
        metrics_port=8001,
        redis_url="redis://localhost:6379/15",  # use DB 15 for tests
        kafka_bootstrap_servers="localhost:9092",
        tick_buffer_size=100,
        redis_batch_size=10,
        redis_batch_window_ms=1,
        fyers_enabled=False,
        zerodha_enabled=False,
        upstox_enabled=False,
        shoonya_enabled=False,
        environment="test",
    )


@pytest.fixture
def event_loop():
    """Create an event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def mock_redis():
    """Mock Redis client."""
    redis = AsyncMock()
    redis.ping = AsyncMock(return_value=True)
    redis.xadd = AsyncMock()
    redis.close = AsyncMock()
    pipe = AsyncMock()
    pipe.xadd = MagicMock()
    pipe.execute = AsyncMock(return_value=[])
    redis.pipeline = MagicMock(return_value=pipe)
    return redis
