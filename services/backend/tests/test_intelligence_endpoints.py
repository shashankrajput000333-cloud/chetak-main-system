"""Tests for Intelligence Center API endpoints."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient


@pytest.fixture
def mock_redis_manager():
    """Create mock RedisManager that returns mock Redis connections."""
    redis3 = AsyncMock()  # DB 3 - autopilot
    redis4 = AsyncMock()  # DB 4 - ML
    redis2 = AsyncMock()  # DB 2 - config publish

    async def get_db(db: int):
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
        redis4.keys = AsyncMock(return_value=["ml:model:RELIANCE:meta"])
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
        redis4.keys = AsyncMock(return_value=[])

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
        redis3.scan = AsyncMock(return_value=(b"0", ["autopilot:log:2026-03-08"]))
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
        redis3.scan = AsyncMock(return_value=(b"0", ["autopilot:log:2026-03-08"]))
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
        redis3.set = AsyncMock()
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
        redis3.set.assert_called_once()
        redis2.publish.assert_called_once()


    @pytest.mark.asyncio
    async def test_publishes_config_update_on_override(self, app_with_mocks) -> None:
        app, redis2, redis3, _ = app_with_mocks
        redis3.set = AsyncMock()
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
