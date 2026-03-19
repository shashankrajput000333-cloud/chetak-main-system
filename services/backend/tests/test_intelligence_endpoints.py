"""Tests for Intelligence Center API endpoints.

Uses mock RedisManager + RedisAdapter so the IntelligenceService
flows through the same code paths as production.
"""
from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient


def _make_scan_iter(keys_list: list[str]):
    """Create an async generator that yields keys, compatible with scan_iter()."""
    async def _scan_iter(*, match: str = "*", count: int = 100):
        for k in keys_list:
            yield k
    return _scan_iter


def _make_redis_mock(*, keys: list[str] | None = None) -> AsyncMock:
    """Create a Redis connection mock that supports scan_iter + get/set/setex."""
    mock = AsyncMock()
    mock.scan_iter = _make_scan_iter(keys or [])
    return mock


@pytest.fixture
def mock_redis_manager():
    """Create mock RedisManager that returns mock Redis connections."""
    redis3 = _make_redis_mock()
    redis4 = _make_redis_mock()
    redis2 = _make_redis_mock()

    async def get_db(db: int, **kwargs):
        if db == 2:
            return redis2
        if db == 3:
            return redis3
        if db == 4:
            return redis4
        return AsyncMock()

    manager = MagicMock()
    manager.get = AsyncMock(side_effect=get_db)
    return manager, redis2, redis3, redis4


@pytest.fixture
def app_with_mocks(mock_redis_manager):
    """Create FastAPI app with mocked dependencies."""
    manager, redis2, redis3, redis4 = mock_redis_manager

    from src.main import app

    app.state.redis_manager = manager

    # Override auth dependency
    from src.core.auth import get_current_user

    app.dependency_overrides[get_current_user] = lambda: {
        "username": "admin",
        "role": "admin",
    }

    # Override intelligence service with one backed by mock Redis
    from src.api.deps import get_intelligence_service
    from src.services.impl.intelligence_service import IntelligenceServiceImpl
    from src.services.impl.redis_adapter import RedisReaderAdapter, RedisWriterAdapter

    reader = RedisReaderAdapter(manager)
    writer = RedisWriterAdapter(manager)
    svc = IntelligenceServiceImpl(redis_reader=reader, redis_writer=writer)
    app.dependency_overrides[get_intelligence_service] = lambda: svc

    yield app, redis2, redis3, redis4

    app.dependency_overrides.clear()


class TestLeaderboard:
    @pytest.mark.asyncio
    async def test_returns_empty_when_no_snapshot(self, app_with_mocks) -> None:
        app, _, redis3, _ = app_with_mocks
        redis3.get = AsyncMock(return_value=None)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/intelligence/leaderboard")
        assert resp.status_code == 200
        assert resp.json() == []

    @pytest.mark.asyncio
    async def test_returns_ranked_entries(self, app_with_mocks) -> None:
        app, _, redis3, _ = app_with_mocks
        snapshot = [
            {
                "strategy_type": "ema_crossover",
                "symbol": "NSE:RELIANCE",
                "blended_sharpe": 1.5,
                "allocation": 100000,
                "active": True,
                "reason": "promoted",
            },
            {
                "strategy_type": "macd_momentum",
                "symbol": "NSE:TCS",
                "blended_sharpe": 0.8,
                "allocation": 50000,
                "active": True,
                "reason": "promoted",
            },
        ]
        redis3.get = AsyncMock(return_value=json.dumps(snapshot))

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/intelligence/leaderboard")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["rank"] == 1


class TestAllocation:
    @pytest.mark.asyncio
    async def test_returns_allocation_breakdown(self, app_with_mocks) -> None:
        app, _, redis3, _ = app_with_mocks
        snapshot = [
            {
                "strategy_type": "ema_crossover",
                "symbol": "NSE:RELIANCE",
                "allocation": 100000,
                "active": True,
            },
            {
                "strategy_type": "ema_crossover",
                "symbol": "NSE:TCS",
                "allocation": 50000,
                "active": True,
            },
            {
                "strategy_type": "macd_momentum",
                "symbol": "NSE:INFY",
                "allocation": 0,
                "active": False,
            },
        ]
        snapshot_json = json.dumps(snapshot)

        async def _get_by_key(key):
            if key == "autopilot:config":
                return None  # use default budget
            return snapshot_json

        redis3.get = AsyncMock(side_effect=_get_by_key)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/intelligence/allocation")
        assert resp.status_code == 200
        data = resp.json()
        assert data["active_capital"] == 150000
        assert data["by_strategy_type"]["ema_crossover"] == 150000

    @pytest.mark.asyncio
    async def test_returns_full_cash_when_no_snapshot(self, app_with_mocks) -> None:
        app, _, redis3, _ = app_with_mocks
        redis3.get = AsyncMock(return_value=None)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/intelligence/allocation")
        assert resp.status_code == 200
        assert resp.json()["cash"] == 500000


class TestMlComparison:
    @pytest.mark.asyncio
    async def test_returns_model_entries(self, app_with_mocks) -> None:
        app, _, _, redis4 = app_with_mocks
        redis4.scan_iter = _make_scan_iter(["ml:model:RELIANCE:meta"])
        redis4.get = AsyncMock(
            return_value=json.dumps(
                {
                    "symbol": "NSE:RELIANCE",
                    "champion_model": "xgboost",
                    "accuracy_pct": 62.5,
                    "prediction_count": 500,
                    "pnl_attribution": 12000,
                }
            )
        )

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/intelligence/ml-comparison")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["champion_model"] == "xgboost"

    @pytest.mark.asyncio
    async def test_returns_empty_when_no_models(self, app_with_mocks) -> None:
        app, _, _, redis4 = app_with_mocks
        redis4.scan_iter = _make_scan_iter([])

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/intelligence/ml-comparison")
        assert resp.status_code == 200
        assert resp.json() == []


class TestAutoPilotLog:
    @pytest.mark.asyncio
    async def test_returns_log_entries(self, app_with_mocks) -> None:
        app, _, redis3, _ = app_with_mocks
        log_data = [
            {
                "timestamp": "2026-03-08T12:00:00Z",
                "action": "Promoted",
                "strategy_type": "ema_crossover",
                "symbol": "NSE:RELIANCE",
                "allocation": 100000,
                "blended_sharpe": 1.5,
                "reason": "promoted",
            },
        ]
        redis3.scan_iter = _make_scan_iter(["autopilot:log:2026-03-08"])
        redis3.get = AsyncMock(return_value=json.dumps(log_data))

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/intelligence/autopilot-log")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1

    @pytest.mark.asyncio
    async def test_pagination(self, app_with_mocks) -> None:
        app, _, redis3, _ = app_with_mocks
        entries = [
            {
                "timestamp": f"2026-03-08T{i:02d}:00:00Z",
                "action": "Promoted",
                "strategy_type": "s",
                "symbol": "NSE:X",
                "allocation": 1000,
                "blended_sharpe": 1.0,
                "reason": "promoted",
            }
            for i in range(10)
        ]
        redis3.scan_iter = _make_scan_iter(["autopilot:log:2026-03-08"])
        redis3.get = AsyncMock(return_value=json.dumps(entries))

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/intelligence/autopilot-log?page=1&limit=5")
        assert resp.status_code == 200
        assert len(resp.json()) == 5


class TestOverride:
    @pytest.mark.asyncio
    async def test_creates_override(self, app_with_mocks) -> None:
        app, redis2, redis3, _ = app_with_mocks
        redis3.setex = AsyncMock()
        redis2.publish = AsyncMock()

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/api/v1/intelligence/override",
                json={
                    "strategy_type": "ema_crossover",
                    "symbol": "NSE:RELIANCE",
                    "active": False,
                },
            )
        assert resp.status_code == 200
        # Writer adapter calls setex (with TTL) not set
        redis3.setex.assert_called_once()
        redis2.publish.assert_called_once()


    @pytest.mark.asyncio
    async def test_publishes_config_update_on_override(self, app_with_mocks) -> None:
        app, redis2, redis3, _ = app_with_mocks
        redis3.setex = AsyncMock()
        redis2.publish = AsyncMock()

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/api/v1/intelligence/override",
                json={
                    "strategy_type": "macd_momentum",
                    "symbol": "NSE:TCS",
                    "active": True,
                },
            )
        assert resp.status_code == 200
        assert resp.json()["expires_in"] == "24h"
        # Verify the published message contains correct data
        published_payload = json.loads(redis2.publish.call_args[0][1])
        assert published_payload["strategy_type"] == "macd_momentum"
        assert published_payload["reason"] == "manual_override"


class TestConfig:
    @pytest.mark.asyncio
    async def test_get_default_config(self, app_with_mocks) -> None:
        app, _, redis3, _ = app_with_mocks
        redis3.get = AsyncMock(return_value=None)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/intelligence/config")
        assert resp.status_code == 200
        assert resp.json()["risk_budget"] == 500000

    @pytest.mark.asyncio
    async def test_update_config(self, app_with_mocks) -> None:
        app, _, redis3, _ = app_with_mocks
        redis3.get = AsyncMock(return_value=None)
        redis3.set = AsyncMock()

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.put(
                "/api/v1/intelligence/config",
                json={
                    "risk_budget": 1_000_000,
                    "min_sharpe": 0.5,
                    "max_single_pct": 0.25,
                    "max_type_pct": 0.40,
                    "enabled": True,
                },
            )
        assert resp.status_code == 200
        assert resp.json()["risk_budget"] == 1000000
