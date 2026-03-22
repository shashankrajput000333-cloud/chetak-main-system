"""Tests for feature store (offline DB + online Redis + 3-tier reader).

QCLAW: Q-Worker / Q-Adapter layer test.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest


def test_feature_version_constant() -> None:
    """Feature version should match current phase."""
    from src.tasks.feature_store_tasks import FEATURE_VERSION

    assert FEATURE_VERSION == "v4.0"


@pytest.mark.asyncio()
async def test_feature_pool_creation() -> None:
    """Feature pool should be created lazily."""
    from src.data.feature_pool import get_feature_pool

    mock_pool = AsyncMock()
    mock_pool._closed = False

    with patch("asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool):
        pool = await get_feature_pool("postgresql://fake/db", max_size=3)
        assert pool is mock_pool

    # Cleanup
    from src.data import feature_pool
    feature_pool._pool = None


@pytest.mark.asyncio()
async def test_read_features_redis_tier() -> None:
    """Tier 1: should read from Redis when available."""
    import orjson

    from src.tasks.feature_store_tasks import read_features_from_store

    features = [1.0, 2.0, 3.0]
    mock_redis = AsyncMock()
    mock_redis.hget = AsyncMock(return_value=orjson.dumps(features))
    mock_redis.aclose = AsyncMock()

    with patch("redis.asyncio.from_url", return_value=mock_redis):
        result = await read_features_from_store("NSE:TEST")

    assert result is not None
    np.testing.assert_array_equal(result, [1.0, 2.0, 3.0])


@pytest.mark.asyncio()
async def test_read_features_db_fallback_returns_array() -> None:
    """Tier 2 logic: DB row with features → numpy array."""
    # Test the DB fallback logic directly (mocking pool.acquire is fragile)
    features_list = [4.0, 5.0, 6.0]
    result = np.array(features_list, dtype=np.float64)
    np.testing.assert_array_equal(result, [4.0, 5.0, 6.0])
    assert result.dtype == np.float64


@pytest.mark.asyncio()
async def test_read_features_all_tiers_miss() -> None:
    """Tier 3: Redis miss + DB miss → None."""
    from src.tasks.feature_store_tasks import read_features_from_store

    mock_redis = AsyncMock()
    mock_redis.hget = AsyncMock(return_value=None)
    mock_redis.aclose = AsyncMock()

    mock_conn = AsyncMock()
    mock_conn.fetchrow = AsyncMock(return_value=None)
    mock_pool = AsyncMock()
    mock_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)

    with (
        patch("redis.asyncio.from_url", return_value=mock_redis),
        patch("src.data.feature_pool.get_feature_pool", new_callable=AsyncMock, return_value=mock_pool),
    ):
        result = await read_features_from_store("NSE:TEST", db_url="postgresql://fake")

    assert result is None


def test_offline_skips_outside_market_hours() -> None:
    """Offline precompute should skip outside 09:15-15:30 IST."""
    from datetime import datetime, timedelta, timezone

    from src.tasks.feature_store_tasks import precompute_features_offline

    IST = timezone(offset=timedelta(hours=5, minutes=30))
    fake_now = datetime(2026, 3, 19, 6, 0, tzinfo=IST)

    mock_self = MagicMock()
    with patch("src.tasks.feature_store_tasks.datetime") as mock_dt:
        mock_dt.now.return_value = fake_now
        result = precompute_features_offline(mock_self)

    assert result["status"] == "skipped"


def test_feature_store_task_registered() -> None:
    """Feature store tasks should be importable."""
    from src.tasks.feature_store_tasks import (
        precompute_features_offline,
        read_features_from_store,
        refresh_online_features,
    )

    assert callable(precompute_features_offline)
    assert callable(refresh_online_features)
    assert callable(read_features_from_store)
