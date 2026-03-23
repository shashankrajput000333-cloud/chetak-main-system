"""Tests for autonomous lifecycle API endpoints.

Verifies 8 endpoints at /api/v1/autonomous/lifecycle/* with mocked Redis.
"""
from __future__ import annotations

import os
from unittest.mock import AsyncMock, MagicMock

import orjson
import pytest
from httpx import ASGITransport, AsyncClient

# ── Helpers ────────────────────────────────────────────────────────


class _AsyncIterator:
    """Helper for mocking redis.scan_iter()."""

    def __init__(self, items):
        self._items = iter(items)

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self._items)
        except StopIteration:
            raise StopAsyncIteration


# ── Fixtures ───────────────────────────────────────────────────────


def _make_scan_iter(keys):
    """Return a callable that produces a fresh async iterator each call.

    redis.scan_iter() is NOT a coroutine — it returns an async iterator
    directly.  AsyncMock wraps it in a coroutine which breaks ``async for``.
    """
    def scan_iter(pattern="*"):
        return _AsyncIterator(keys)
    return scan_iter


@pytest.fixture
def mock_redis_manager():
    """Create mock RedisManager returning per-DB mock Redis connections."""
    redis3 = AsyncMock()  # DB 3 - autonomous state / overrides / universe
    redis5 = AsyncMock()  # DB 5 - OMS / risk multipliers

    # Default: empty scan_iter
    redis3.scan_iter = _make_scan_iter([])

    async def get_db(db: int, decode_responses: bool = True):
        if db == 3:
            return redis3
        if db == 5:
            return redis5
        return AsyncMock()

    manager = MagicMock()
    manager.get = AsyncMock(side_effect=get_db)
    return manager, redis3, redis5


@pytest.fixture
def app_with_mocks(mock_redis_manager):
    """Create FastAPI app with mocked Redis + auth."""
    manager, redis3, redis5 = mock_redis_manager

    from src.main import app

    app.state.redis_manager = manager

    from src.core.auth import get_current_user

    app.dependency_overrides[get_current_user] = lambda: {
        "username": "admin",
        "role": "admin",
    }

    yield app, redis3, redis5

    app.dependency_overrides.clear()


# ── Redis Key Constants ────────────────────────────────────────────


class TestRedisKeyConstants:
    """Verify Redis key constants exist and follow patterns."""

    def test_autonomous_risk_multipliers_key(self) -> None:
        from src.core.redis_keys import K

        assert K.autonomous.RISK_MULTIPLIERS == "autonomous:risk:multipliers"

    def test_autonomous_state_key(self) -> None:
        from src.core.redis_keys import K

        assert (
            K.autonomous.state("strategy_health", "ema_1")
            == "autonomous:state:strategy_health:ema_1"
        )

    def test_autonomous_lockout_key(self) -> None:
        from src.core.redis_keys import K

        assert K.autonomous.lockout("ema_1") == "autonomous:lockout:ema_1"

    def test_autonomous_universe_keys(self) -> None:
        from src.core.redis_keys import K

        assert K.autonomous.UNIVERSE_PENDING == "autonomous:universe:pending"
        assert K.autonomous.UNIVERSE_CURRENT == "autonomous:universe:current"
        assert K.autonomous.RECOVERY_RAMP == "autonomous:recovery:ramp"


# ── GET /lifecycle/decisions ───────────────────────────────────────


class TestDecisionsEndpoint:
    @pytest.mark.asyncio
    async def test_empty_decisions(self, app_with_mocks) -> None:
        """No autonomous state keys -> empty managers list."""
        app, redis3, _ = app_with_mocks
        redis3.scan_iter = _make_scan_iter([])

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/decisions")

        assert resp.status_code == 200
        data = resp.json()
        assert data["managers"] == []

    @pytest.mark.asyncio
    async def test_decisions_returns_parsed_states(self, app_with_mocks) -> None:
        """State keys present -> returns parsed JSON objects."""
        app, redis3, _ = app_with_mocks

        state_data = {
            "autonomous:state:risk:global": orjson.dumps(
                {"name": "adaptive_risk", "state": "normal"}
            ),
            "autonomous:state:strategy_health:ema_1": orjson.dumps(
                {"name": "strategy_health", "state": "active", "entity": "ema_1"}
            ),
        }
        redis3.scan_iter = _make_scan_iter(list(state_data.keys()))

        async def mock_get(key):
            return state_data.get(key)

        redis3.get = AsyncMock(side_effect=mock_get)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/decisions")

        assert resp.status_code == 200
        data = resp.json()
        assert len(data["managers"]) == 2
        names = {m["name"] for m in data["managers"]}
        assert "adaptive_risk" in names
        assert "strategy_health" in names


# ── GET /lifecycle/risk-regime ─────────────────────────────────────


class TestRiskRegimeEndpoint:
    @pytest.mark.asyncio
    async def test_missing_key_returns_defaults(self, app_with_mocks) -> None:
        """No risk multipliers key -> return normal defaults with stale=True."""
        app, _, redis5 = app_with_mocks
        redis5.get = AsyncMock(return_value=None)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/risk-regime")

        assert resp.status_code == 200
        data = resp.json()
        assert data["regime"] == "normal"
        assert data["stale"] is True
        assert data["multipliers"]["position_size"] == 1.0
        assert data["multipliers"]["daily_loss_limit"] == 1.0

    @pytest.mark.asyncio
    async def test_present_key_returns_parsed_data(self, app_with_mocks) -> None:
        """Risk multipliers key present -> return parsed data with stale=False."""
        app, _, redis5 = app_with_mocks

        multipliers = {
            "regime": "cautious",
            "multipliers": {
                "position_size": 0.6,
                "daily_loss_limit": 0.7,
                "sector_cap": 0.20,
                "kelly_fraction": 0.5,
            },
            "vol": 0.25,
        }
        redis5.get = AsyncMock(return_value=orjson.dumps(multipliers))

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/risk-regime")

        assert resp.status_code == 200
        data = resp.json()
        assert data["regime"] == "cautious"
        assert data["stale"] is False
        assert data["multipliers"]["position_size"] == 0.6


# ── GET /lifecycle/health-summary ──────────────────────────────────


class TestHealthSummaryEndpoint:
    @pytest.mark.asyncio
    async def test_empty_health_summary(self, app_with_mocks) -> None:
        app, redis3, _ = app_with_mocks
        redis3.scan_iter = _make_scan_iter([])

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/health-summary")

        assert resp.status_code == 200
        assert resp.json()["strategies"] == []

    @pytest.mark.asyncio
    async def test_health_summary_with_strategies(self, app_with_mocks) -> None:
        app, redis3, _ = app_with_mocks

        health_data = {
            "autonomous:state:strategy_health:ema_1": orjson.dumps(
                {"strategy_id": "ema_1", "state": "active"}
            ),
            "autonomous:state:strategy_health:rsi_bb": orjson.dumps(
                {"strategy_id": "rsi_bb", "state": "degraded"}
            ),
        }
        redis3.scan_iter = _make_scan_iter(list(health_data.keys()))

        async def mock_get(key):
            return health_data.get(key)

        redis3.get = AsyncMock(side_effect=mock_get)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/health-summary")

        assert resp.status_code == 200
        data = resp.json()
        assert len(data["strategies"]) == 2
        states = {s["strategy_id"]: s["state"] for s in data["strategies"]}
        assert states["ema_1"] == "active"
        assert states["rsi_bb"] == "degraded"


# ── GET /lifecycle/timeline ────────────────────────────────────────


class TestTimelineEndpoint:
    @pytest.mark.asyncio
    async def test_empty_timeline(self, app_with_mocks) -> None:
        app, redis3, _ = app_with_mocks
        redis3.scan_iter = _make_scan_iter([])

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/timeline")

        assert resp.status_code == 200
        assert resp.json()["timeline"] == []

    @pytest.mark.asyncio
    async def test_timeline_sorted_desc_with_limit(self, app_with_mocks) -> None:
        """History records from multiple managers sorted by timestamp descending."""
        app, redis3, _ = app_with_mocks

        state_data = {
            "autonomous:state:risk:global": orjson.dumps({
                "name": "adaptive_risk",
                "history": [
                    {"trigger": "vol_spike", "timestamp_ms": 1000},
                    {"trigger": "vol_normal", "timestamp_ms": 3000},
                ],
            }),
            "autonomous:state:strategy_health:ema_1": orjson.dumps({
                "name": "strategy_health",
                "history": [
                    {"trigger": "cusum_alarm", "timestamp_ms": 2000},
                ],
            }),
        }
        redis3.scan_iter = _make_scan_iter(list(state_data.keys()))

        async def mock_get(key):
            return state_data.get(key)

        redis3.get = AsyncMock(side_effect=mock_get)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get(
                "/api/v1/autonomous/lifecycle/timeline", params={"limit": 2}
            )

        assert resp.status_code == 200
        data = resp.json()
        assert len(data["timeline"]) == 2
        # Most recent first
        assert data["timeline"][0]["timestamp_ms"] == 3000
        assert data["timeline"][1]["timestamp_ms"] == 2000


# ── GET /lifecycle/universe ────────────────────────────────────────


class TestUniverseEndpoint:
    @pytest.mark.asyncio
    async def test_empty_universe(self, app_with_mocks) -> None:
        app, redis3, _ = app_with_mocks
        redis3.smembers = AsyncMock(return_value=set())
        redis3.get = AsyncMock(return_value=None)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/universe")

        assert resp.status_code == 200
        data = resp.json()
        assert data["active"] == []
        assert data["count"] == 0

    @pytest.mark.asyncio
    async def test_universe_with_members_and_pending(self, app_with_mocks) -> None:
        app, redis3, _ = app_with_mocks
        redis3.smembers = AsyncMock(
            return_value={"NSE:RELIANCE", "NSE:TCS", "NSE:INFY"}
        )
        redis3.get = AsyncMock(
            return_value=orjson.dumps({
                "symbols_to_add": ["NSE:HDFCBANK"],
                "symbols_to_remove": ["NSE:INFY"],
            })
        )

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/universe")

        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 3
        assert "NSE:RELIANCE" in data["active"]
        assert data["pending_add"] == ["NSE:HDFCBANK"]
        assert data["pending_remove"] == ["NSE:INFY"]


# ── POST /lifecycle/override ───────────────────────────────────────


class TestOverrideEndpoint:
    @pytest.mark.asyncio
    async def test_override_writes_to_redis(self, app_with_mocks) -> None:
        """Override should write to Redis with 24h TTL."""
        app, redis3, _ = app_with_mocks
        redis3.set = AsyncMock()

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.post(
                "/api/v1/autonomous/lifecycle/override",
                params={
                    "manager": "strategy_health",
                    "entity_id": "ema_1",
                    "action": "force_enable",
                },
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "override_queued"
        assert data["manager"] == "strategy_health"
        assert data["entity_id"] == "ema_1"

        # Verify Redis write
        redis3.set.assert_called_once()
        call_args = redis3.set.call_args
        assert "autonomous:override:strategy_health:ema_1" in call_args.args
        assert call_args.kwargs.get("ex") == 86400  # 24h TTL


# ── GET /lifecycle/overrides ───────────────────────────────────────


class TestOverridesListEndpoint:
    @pytest.mark.asyncio
    async def test_empty_overrides(self, app_with_mocks) -> None:
        app, redis3, _ = app_with_mocks
        redis3.scan_iter = _make_scan_iter([])

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/overrides")

        assert resp.status_code == 200
        assert resp.json()["overrides"] == []

    @pytest.mark.asyncio
    async def test_overrides_returns_active_overrides(self, app_with_mocks) -> None:
        app, redis3, _ = app_with_mocks

        override_data = {
            "autonomous:override:strategy_health:ema_1": orjson.dumps({
                "manager": "strategy_health",
                "entity_id": "ema_1",
                "action": "force_enable",
                "timestamp_ms": 1000,
            }),
        }
        redis3.scan_iter = _make_scan_iter(list(override_data.keys()))

        async def mock_get(key):
            return override_data.get(key)

        redis3.get = AsyncMock(side_effect=mock_get)

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/overrides")

        assert resp.status_code == 200
        data = resp.json()
        assert len(data["overrides"]) == 1
        assert data["overrides"][0]["action"] == "force_enable"


# ── DB Schema ──────────────────────────────────────────────────────


class TestDBTableSchema:
    """Verify autonomous_transitions table is in init.sql."""

    def test_init_sql_has_autonomous_transitions(self) -> None:
        """init.sql should contain CREATE TABLE autonomous_transitions."""
        base = os.path.dirname(
            os.path.dirname(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            )
        )
        init_sql_path = os.path.join(
            base, "infrastructure", "timescaledb", "init.sql"
        )
        with open(init_sql_path) as f:
            sql = f.read()
        assert "autonomous_transitions" in sql
        assert "manager TEXT NOT NULL" in sql
        assert "entity_id TEXT NOT NULL" in sql
        assert "from_state TEXT NOT NULL" in sql
        assert "metrics_snapshot JSONB" in sql
        assert "idx_autonomous_transitions_time" in sql
