"""Tests for InstrumentMetadataCache -- fast instrument lookup for tick enrichment."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.processing.instrument_metadata_cache import InstrumentMetadata, InstrumentMetadataCache


@pytest.fixture
def mock_redis_manager():
    """Mock RedisManager that returns a mock client for DB 3."""
    manager = MagicMock()
    client = AsyncMock()
    manager.get = AsyncMock(return_value=client)
    return manager, client


class TestInstrumentMetadataCache:
    async def test_get_from_redis_hit(self, mock_redis_manager) -> None:
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(return_value={
            b"symbol": b"RELIANCE",
            b"exchange": b"NSE",
            b"instrument_type": b"EQ",
            b"lot_size": b"1",
            b"tick_size": b"0.05",
            b"segment": b"equity",
        })
        cache = InstrumentMetadataCache(redis_manager=manager)
        meta = await cache.get("NSE:RELIANCE")
        assert meta is not None
        assert meta.instrument_type == "EQ"
        assert meta.lot_size == 1
        assert meta.exchange == "NSE"

    async def test_get_from_local_cache(self, mock_redis_manager) -> None:
        """Second call should use local dict, not Redis."""
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(return_value={
            b"symbol": b"TCS",
            b"exchange": b"NSE",
            b"instrument_type": b"EQ",
            b"lot_size": b"1",
            b"tick_size": b"0.05",
        })
        cache = InstrumentMetadataCache(redis_manager=manager)
        await cache.get("NSE:TCS")
        await cache.get("NSE:TCS")
        # Only one Redis call
        assert client.hgetall.call_count == 1

    async def test_get_miss_returns_none(self, mock_redis_manager) -> None:
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(return_value={})
        cache = InstrumentMetadataCache(redis_manager=manager)
        meta = await cache.get("NSE:UNKNOWN_SYMBOL")
        assert meta is None

    async def test_get_graceful_on_redis_error(self, mock_redis_manager) -> None:
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(side_effect=ConnectionError("Redis down"))
        cache = InstrumentMetadataCache(redis_manager=manager)
        meta = await cache.get("NSE:RELIANCE")
        assert meta is None  # fail-open: don't crash

    async def test_refresh_clears_local_cache(self, mock_redis_manager) -> None:
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(return_value={
            b"symbol": b"RELIANCE",
            b"exchange": b"NSE",
            b"instrument_type": b"EQ",
            b"lot_size": b"1",
            b"tick_size": b"0.05",
        })
        cache = InstrumentMetadataCache(redis_manager=manager)
        await cache.get("NSE:RELIANCE")
        cache.refresh()
        await cache.get("NSE:RELIANCE")
        assert client.hgetall.call_count == 2

    def test_metadata_dataclass_defaults(self) -> None:
        meta = InstrumentMetadata(symbol="NSE:X", exchange="NSE", instrument_type="EQ")
        assert meta.lot_size == 1
        assert meta.tick_size == 0.05
        assert meta.prev_close == 0.0
        assert meta.upper_circuit == 0.0
        assert meta.lower_circuit == 0.0
        assert meta.market_cap_tier == ""
        assert meta.is_asm is False

    async def test_get_with_no_redis_manager(self) -> None:
        """When redis_manager is None, should return None gracefully."""
        cache = InstrumentMetadataCache(redis_manager=None)
        meta = await cache.get("NSE:RELIANCE")
        assert meta is None

    async def test_single_part_symbol_returns_none(self, mock_redis_manager) -> None:
        """Symbol without exchange prefix cannot build valid Redis key."""
        manager, _client = mock_redis_manager
        cache = InstrumentMetadataCache(redis_manager=manager)
        meta = await cache.get("RELIANCE")
        assert meta is None

    async def test_bulk_warmup(self, mock_redis_manager) -> None:
        """Warmup preloads cache for a list of symbols."""
        manager, client = mock_redis_manager
        client.hgetall = AsyncMock(return_value={
            b"symbol": b"RELIANCE",
            b"exchange": b"NSE",
            b"instrument_type": b"EQ",
            b"lot_size": b"1",
            b"tick_size": b"0.05",
        })
        cache = InstrumentMetadataCache(redis_manager=manager)
        await cache.warmup(["NSE:RELIANCE", "NSE:TCS"])
        assert client.hgetall.call_count == 2
