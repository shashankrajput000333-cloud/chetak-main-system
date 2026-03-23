"""Tests for _validate_startup() — fail-hard on DB/Redis, warn on Kafka."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.main import _validate_startup


@pytest.mark.asyncio
async def test_validate_startup_db_ok() -> None:
    """DB + Redis healthy → returns {"database": True, "redis": True}."""
    # Mock DB pool: acquire() returns an async context manager with fetchval
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=1)
    pool = MagicMock()

    async def _acm():
        return conn

    class _AcquireCM:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *exc):
            pass

    pool.acquire.return_value = _AcquireCM()

    # Mock Redis manager: get(db) returns a client with ping()
    redis_client = AsyncMock()
    redis_client.ping = AsyncMock(return_value=True)
    redis_mgr = AsyncMock()
    redis_mgr.get = AsyncMock(return_value=redis_client)

    result = await _validate_startup(pool, redis_mgr)

    assert result["database"] is True
    assert result["redis"] is True
    conn.fetchval.assert_awaited_once_with("SELECT 1")
    # Redis ping for DB 2 (sessions) and DB 5 (OMS)
    assert redis_mgr.get.await_count == 2


@pytest.mark.asyncio
async def test_validate_startup_db_fail_raises() -> None:
    """DB pool error → raises RuntimeError('Database...')."""
    conn = AsyncMock()
    conn.fetchval = AsyncMock(side_effect=Exception("connection refused"))
    pool = MagicMock()

    class _AcquireCM:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *exc):
            pass

    pool.acquire.return_value = _AcquireCM()

    # Redis is healthy
    redis_client = AsyncMock()
    redis_client.ping = AsyncMock(return_value=True)
    redis_mgr = AsyncMock()
    redis_mgr.get = AsyncMock(return_value=redis_client)

    with pytest.raises(RuntimeError, match="Database"):
        await _validate_startup(pool, redis_mgr)


@pytest.mark.asyncio
async def test_validate_startup_redis_fail_raises() -> None:
    """Redis ping error → raises RuntimeError('Redis...')."""
    # DB is healthy
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=1)
    pool = MagicMock()

    class _AcquireCM:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *exc):
            pass

    pool.acquire.return_value = _AcquireCM()

    # Redis fails
    redis_mgr = AsyncMock()
    redis_mgr.get = AsyncMock(side_effect=Exception("redis timeout"))

    with pytest.raises(RuntimeError, match="Redis"):
        await _validate_startup(pool, redis_mgr)


@pytest.mark.asyncio
async def test_validate_startup_kafka_present() -> None:
    """When kafka manager is provided, result includes kafka=True."""
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=1)
    pool = MagicMock()

    class _AcquireCM:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *exc):
            pass

    pool.acquire.return_value = _AcquireCM()

    redis_client = AsyncMock()
    redis_client.ping = AsyncMock(return_value=True)
    redis_mgr = AsyncMock()
    redis_mgr.get = AsyncMock(return_value=redis_client)

    kafka_mgr = MagicMock()

    result = await _validate_startup(pool, redis_mgr, kafka=kafka_mgr)

    assert result["database"] is True
    assert result["redis"] is True
    assert result["kafka"] is True


@pytest.mark.asyncio
async def test_validate_startup_kafka_none() -> None:
    """When kafka is None, result has kafka=False (warn-only)."""
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=1)
    pool = MagicMock()

    class _AcquireCM:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *exc):
            pass

    pool.acquire.return_value = _AcquireCM()

    redis_client = AsyncMock()
    redis_client.ping = AsyncMock(return_value=True)
    redis_mgr = AsyncMock()
    redis_mgr.get = AsyncMock(return_value=redis_client)

    result = await _validate_startup(pool, redis_mgr, kafka=None)

    assert result["kafka"] is False


@pytest.mark.asyncio
async def test_validate_startup_db_none_raises() -> None:
    """If db_pool is None (failed to connect), raises RuntimeError."""
    redis_client = AsyncMock()
    redis_client.ping = AsyncMock(return_value=True)
    redis_mgr = AsyncMock()
    redis_mgr.get = AsyncMock(return_value=redis_client)

    with pytest.raises(RuntimeError, match="Database"):
        await _validate_startup(None, redis_mgr)


@pytest.mark.asyncio
async def test_validate_startup_redis_none_raises() -> None:
    """If redis_manager is None (failed to connect), raises RuntimeError."""
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=1)
    pool = MagicMock()

    class _AcquireCM:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *exc):
            pass

    pool.acquire.return_value = _AcquireCM()

    with pytest.raises(RuntimeError, match="Redis"):
        await _validate_startup(pool, None)


@pytest.mark.asyncio
async def test_validate_startup_logs_results(caplog: pytest.LogCaptureFixture) -> None:
    """Validation logs the check results at INFO level."""
    conn = AsyncMock()
    conn.fetchval = AsyncMock(return_value=1)
    pool = MagicMock()

    class _AcquireCM:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, *exc):
            pass

    pool.acquire.return_value = _AcquireCM()

    redis_client = AsyncMock()
    redis_client.ping = AsyncMock(return_value=True)
    redis_mgr = AsyncMock()
    redis_mgr.get = AsyncMock(return_value=redis_client)

    with caplog.at_level(logging.INFO, logger="src.main"):
        await _validate_startup(pool, redis_mgr)

    assert any("Startup validation" in msg for msg in caplog.messages)
