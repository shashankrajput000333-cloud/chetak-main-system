"""Test RedisReaderAdapter.smembers() method."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from src.services.impl.redis_adapter import RedisReaderAdapter


@pytest.mark.asyncio
async def test_smembers_returns_decoded_set():
    manager = MagicMock()
    conn = AsyncMock()
    conn.smembers = AsyncMock(return_value={b"NSE:RELIANCE", b"NSE:TCS"})
    manager.get = AsyncMock(return_value=conn)
    adapter = RedisReaderAdapter(manager)
    result = await adapter.smembers(3, "autonomous:universe:current")
    assert result == {"NSE:RELIANCE", "NSE:TCS"}


@pytest.mark.asyncio
async def test_smembers_empty_key():
    manager = MagicMock()
    conn = AsyncMock()
    conn.smembers = AsyncMock(return_value=set())
    manager.get = AsyncMock(return_value=conn)
    adapter = RedisReaderAdapter(manager)
    result = await adapter.smembers(3, "missing:key")
    assert result == set()


@pytest.mark.asyncio
async def test_smembers_returns_empty_on_error():
    manager = MagicMock()
    manager.get = AsyncMock(side_effect=Exception("redis down"))
    adapter = RedisReaderAdapter(manager)
    result = await adapter.smembers(3, "any:key")
    assert result == set()
