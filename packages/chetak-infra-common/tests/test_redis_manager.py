"""Tests for RedisManager."""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from chetak_infra_common import RedisManager


@pytest.fixture
def mock_redis():
    """Return a mock Redis client."""
    client = AsyncMock()
    client.ping = AsyncMock()
    client.close = AsyncMock()
    return client


@patch("chetak_infra_common.redis_manager.Redis.from_url")
@pytest.mark.asyncio
async def test_lazy_connection(mock_from_url, mock_redis):
    mock_from_url.return_value = mock_redis
    mgr = RedisManager("redis://localhost:6379")

    r = await mgr.get(0)
    assert r is mock_redis
    mock_from_url.assert_called_once_with(
        "redis://localhost:6379/0",
        decode_responses=True,
        socket_keepalive=True,
    )
    mock_redis.ping.assert_awaited_once()


@patch("chetak_infra_common.redis_manager.Redis.from_url")
@pytest.mark.asyncio
async def test_db_routing_creates_separate_connections(mock_from_url, mock_redis):
    client0 = AsyncMock()
    client5 = AsyncMock()
    mock_from_url.side_effect = [client0, client5]

    mgr = RedisManager("redis://localhost:6379")
    r0 = await mgr.get(0)
    r5 = await mgr.get(5)

    assert r0 is client0
    assert r5 is client5
    assert mock_from_url.call_count == 2


@patch("chetak_infra_common.redis_manager.Redis.from_url")
@pytest.mark.asyncio
async def test_same_db_reuses_connection(mock_from_url, mock_redis):
    mock_from_url.return_value = mock_redis
    mgr = RedisManager("redis://localhost:6379")

    r1 = await mgr.get(3)
    r2 = await mgr.get(3)
    assert r1 is r2
    assert mock_from_url.call_count == 1


@patch("chetak_infra_common.redis_manager.Redis.from_url")
@pytest.mark.asyncio
async def test_decode_responses_creates_separate_connection(mock_from_url):
    text_client = AsyncMock()
    binary_client = AsyncMock()
    mock_from_url.side_effect = [text_client, binary_client]

    mgr = RedisManager("redis://localhost:6379")
    r_text = await mgr.get(4, decode_responses=True)
    r_binary = await mgr.get(4, decode_responses=False)

    assert r_text is text_client
    assert r_binary is binary_client
    assert mock_from_url.call_count == 2


@patch("chetak_infra_common.redis_manager.Redis.from_url")
@pytest.mark.asyncio
async def test_close_all(mock_from_url):
    c1 = AsyncMock()
    c2 = AsyncMock()
    mock_from_url.side_effect = [c1, c2]

    mgr = RedisManager("redis://localhost:6379")
    await mgr.get(0)
    await mgr.get(5)
    await mgr.close_all()

    c1.close.assert_awaited_once()
    c2.close.assert_awaited_once()


@patch("chetak_infra_common.redis_manager.Redis.from_url")
@pytest.mark.asyncio
async def test_strips_trailing_db(mock_from_url, mock_redis):
    mock_from_url.return_value = mock_redis
    mgr = RedisManager("redis://pulse:6379/0")

    await mgr.get(5)
    mock_from_url.assert_called_once_with(
        "redis://pulse:6379/5",
        decode_responses=True,
        socket_keepalive=True,
    )


@patch("chetak_infra_common.redis_manager.Redis.from_url")
@pytest.mark.asyncio
async def test_context_manager(mock_from_url, mock_redis):
    mock_from_url.return_value = mock_redis
    async with RedisManager("redis://localhost:6379") as mgr:
        await mgr.get(0)
    mock_redis.close.assert_awaited_once()


@patch("chetak_infra_common.redis_manager.Redis.from_url")
@pytest.mark.asyncio
async def test_convenience_properties(mock_from_url):
    clients = {db: AsyncMock() for db in (1, 3, 5)}
    mock_from_url.side_effect = lambda *a, **kw: clients[int(a[0].split("/")[-1])]

    mgr = RedisManager("redis://localhost:6379")
    await mgr.get(1)
    await mgr.get(3)
    await mgr.get(5)

    assert mgr.feed is clients[1]
    assert mgr.cache is clients[3]
    assert mgr.oms is clients[5]
    assert mgr.ml is None  # not connected yet
