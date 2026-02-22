"""Tests for PerformanceStore (E4: Performance Persistence)."""
from __future__ import annotations

import json
from collections import deque
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.analytics.performance_store import PerformanceStore
from src.analytics.performance_tracker import PerformanceTracker, StrategyPerformance


@pytest.fixture
def mock_redis_manager():
    """Create a mock RedisManager with an in-memory dict backend."""
    manager = AsyncMock()
    store: dict[str, str] = {}

    async def mock_get(db, decode_responses=True):
        redis = AsyncMock()

        async def mock_set(key, value, ex=None):
            store[key] = value

        async def mock_get_val(key):
            return store.get(key)

        async def mock_scan(cursor, match=None, count=100):
            keys = [k for k in store if match is None or k.replace("*", "") in k]
            if match:
                import fnmatch
                keys = [k for k in store if fnmatch.fnmatch(k, match)]
            return 0, keys

        redis.set = mock_set
        redis.get = mock_get_val
        redis.scan = mock_scan
        return redis

    manager.get = mock_get
    manager._store = store  # for inspection
    return manager


class TestPerformanceStore:
    @pytest.mark.asyncio
    async def test_save_and_load_daily_returns(self, mock_redis_manager) -> None:
        store = PerformanceStore(mock_redis_manager, db=2)
        returns = [100.0, -50.0, 200.0, -30.0]
        await store.save_daily_returns("strat_1", returns)
        loaded = await store.load_daily_returns("strat_1")
        assert loaded == returns

    @pytest.mark.asyncio
    async def test_load_empty_returns(self, mock_redis_manager) -> None:
        store = PerformanceStore(mock_redis_manager, db=2)
        loaded = await store.load_daily_returns("nonexistent")
        assert loaded == []

    @pytest.mark.asyncio
    async def test_save_daily_snapshot(self, mock_redis_manager) -> None:
        store = PerformanceStore(mock_redis_manager, db=2)
        snapshot = {"total_trades": 10, "total_pnl": 500.0, "win_rate": 0.6}
        await store.save_daily("strat_1", snapshot)
        # Check the key was stored
        keys = [k for k in mock_redis_manager._store if k.startswith("perf:strat_1:")]
        assert len(keys) >= 1

    @pytest.mark.asyncio
    async def test_restore_tracker(self, mock_redis_manager) -> None:
        store = PerformanceStore(mock_redis_manager, db=2)
        # Pre-populate Redis with daily returns
        returns = [100.0, -50.0, 200.0]
        r = await mock_redis_manager.get(2)
        await r.set("perf:strat_1:daily_returns", json.dumps(returns))

        tracker = PerformanceTracker()
        await store.restore_tracker(tracker)

        perf = tracker.get_performance("strat_1")
        assert perf is not None
        assert list(perf.daily_returns) == returns

    @pytest.mark.asyncio
    async def test_save_all(self, mock_redis_manager) -> None:
        store = PerformanceStore(mock_redis_manager, db=2)
        tracker = PerformanceTracker()

        # Create some performance data
        perf = tracker._get_or_create("strat_1")
        perf.total_trades = 5
        perf.total_pnl = 300.0
        perf.daily_returns.extend([100.0, 200.0])

        await store.save_all(tracker)

        # Verify data was saved
        loaded = await store.load_daily_returns("strat_1")
        assert loaded == [100.0, 200.0]

    @pytest.mark.asyncio
    async def test_load_history(self, mock_redis_manager) -> None:
        store = PerformanceStore(mock_redis_manager, db=2)
        snapshot = {"total_trades": 10, "total_pnl": 500.0}
        await store.save_daily("strat_1", snapshot)
        history = await store.load_history("strat_1", days=7)
        assert len(history) >= 1
        assert history[0]["total_trades"] == 10

    @pytest.mark.asyncio
    async def test_restore_non_tracker_does_nothing(self, mock_redis_manager) -> None:
        store = PerformanceStore(mock_redis_manager, db=2)
        # Should not crash with non-PerformanceTracker
        await store.restore_tracker("not_a_tracker")

    @pytest.mark.asyncio
    async def test_save_all_non_tracker_does_nothing(self, mock_redis_manager) -> None:
        store = PerformanceStore(mock_redis_manager, db=2)
        await store.save_all("not_a_tracker")
