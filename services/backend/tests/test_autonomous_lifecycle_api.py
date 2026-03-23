"""Tests for autonomous lifecycle API endpoints.

Verifies 8 endpoints at /api/v1/autonomous/lifecycle/* with mocked Redis DI.
"""
from __future__ import annotations

import os

import orjson
import pytest
from httpx import ASGITransport, AsyncClient

from src.api.deps import get_redis_reader, get_redis_writer

# ── Mock RedisReader/Writer ──────────────────────────────────────────


class _MockRedisReader:
    """In-memory mock conforming to the RedisReader protocol."""

    def __init__(self) -> None:
        self._store: dict[int, dict[str, str | bytes | None]] = {}
        self._sets: dict[int, dict[str, set[str]]] = {}

    def seed(self, db: int, key: str, value: str | bytes) -> None:
        self._store.setdefault(db, {})[key] = value

    def seed_set(self, db: int, key: str, members: set[str]) -> None:
        self._sets.setdefault(db, {})[key] = members

    async def get(self, db: int, key: str) -> str | None:
        raw = self._store.get(db, {}).get(key)
        if raw is None:
            return None
        return raw.decode() if isinstance(raw, bytes) else raw

    async def hgetall(self, db: int, key: str) -> dict[str, str]:
        return {}

    async def scan_keys(self, db: int, pattern: str) -> list[str]:
        import fnmatch
        all_keys = list(self._store.get(db, {}).keys())
        return [k for k in all_keys if fnmatch.fnmatch(k, pattern)]

    async def lrange(self, db: int, key: str, start: int, stop: int) -> list[str]:
        return []

    async def smembers(self, db: int, key: str) -> set[str]:
        return self._sets.get(db, {}).get(key, set())


class _MockRedisWriter:
    """In-memory mock conforming to the RedisWriter protocol."""

    def __init__(self) -> None:
        self.writes: list[tuple[int, str, str, int | None]] = []

    async def set(self, db: int, key: str, value: str, *, ttl: int | None = None) -> None:
        self.writes.append((db, key, value, ttl))

    async def publish(self, db: int, channel: str, message: str) -> None:
        pass

    async def delete(self, db: int, key: str) -> None:
        pass


# ── Fixtures ───────────────────────────────────────────────────────


@pytest.fixture
def mock_reader():
    return _MockRedisReader()


@pytest.fixture
def mock_writer():
    return _MockRedisWriter()


@pytest.fixture
def app_with_mocks(mock_reader, mock_writer):
    """Create FastAPI app with mocked Redis DI + auth."""
    from src.core.auth import get_current_user
    from src.main import app

    app.dependency_overrides[get_redis_reader] = lambda: mock_reader
    app.dependency_overrides[get_redis_writer] = lambda: mock_writer
    app.dependency_overrides[get_current_user] = lambda: {
        "username": "admin",
        "role": "admin",
    }

    yield app, mock_reader, mock_writer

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
        app, reader, _ = app_with_mocks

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
        app, reader, _ = app_with_mocks

        reader.seed(3, "autonomous:state:risk:global", orjson.dumps(
            {"name": "adaptive_risk", "state": "normal"}
        ).decode())
        reader.seed(3, "autonomous:state:strategy_health:ema_1", orjson.dumps(
            {"name": "strategy_health", "state": "active", "entity": "ema_1"}
        ).decode())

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
        app, _, _ = app_with_mocks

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
        app, reader, _ = app_with_mocks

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
        reader.seed(5, "autonomous:risk:multipliers", orjson.dumps(multipliers).decode())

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
        app, _, _ = app_with_mocks

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/health-summary")

        assert resp.status_code == 200
        assert resp.json()["strategies"] == []

    @pytest.mark.asyncio
    async def test_health_summary_with_strategies(self, app_with_mocks) -> None:
        app, reader, _ = app_with_mocks

        reader.seed(3, "autonomous:state:strategy_health:ema_1", orjson.dumps(
            {"strategy_id": "ema_1", "state": "active"}
        ).decode())
        reader.seed(3, "autonomous:state:strategy_health:rsi_bb", orjson.dumps(
            {"strategy_id": "rsi_bb", "state": "degraded"}
        ).decode())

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
        app, _, _ = app_with_mocks

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/timeline")

        assert resp.status_code == 200
        assert resp.json()["timeline"] == []

    @pytest.mark.asyncio
    async def test_timeline_sorted_desc_with_limit(self, app_with_mocks) -> None:
        """History records from multiple managers sorted by timestamp descending."""
        app, reader, _ = app_with_mocks

        reader.seed(3, "autonomous:state:risk:global", orjson.dumps({
            "name": "adaptive_risk",
            "history": [
                {"trigger": "vol_spike", "timestamp_ms": 1000},
                {"trigger": "vol_normal", "timestamp_ms": 3000},
            ],
        }).decode())
        reader.seed(3, "autonomous:state:strategy_health:ema_1", orjson.dumps({
            "name": "strategy_health",
            "history": [
                {"trigger": "cusum_alarm", "timestamp_ms": 2000},
            ],
        }).decode())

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
        app, _, _ = app_with_mocks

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
        app, reader, _ = app_with_mocks

        reader.seed_set(3, "autonomous:universe:current", {"NSE:RELIANCE", "NSE:TCS", "NSE:INFY"})
        reader.seed(3, "autonomous:universe:pending", orjson.dumps({
            "symbols_to_add": ["NSE:HDFCBANK"],
            "symbols_to_remove": ["NSE:INFY"],
        }).decode())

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
        app, _, writer = app_with_mocks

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
        assert len(writer.writes) == 1
        db, key, value, ttl = writer.writes[0]
        assert db == 3
        assert key == "autonomous:override:strategy_health:ema_1"
        assert ttl == 86400


# ── GET /lifecycle/overrides ───────────────────────────────────────


class TestOverridesListEndpoint:
    @pytest.mark.asyncio
    async def test_empty_overrides(self, app_with_mocks) -> None:
        app, _, _ = app_with_mocks

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            resp = await client.get("/api/v1/autonomous/lifecycle/overrides")

        assert resp.status_code == 200
        assert resp.json()["overrides"] == []

    @pytest.mark.asyncio
    async def test_overrides_returns_active_overrides(self, app_with_mocks) -> None:
        app, reader, _ = app_with_mocks

        reader.seed(3, "autonomous:override:strategy_health:ema_1", orjson.dumps({
            "manager": "strategy_health",
            "entity_id": "ema_1",
            "action": "force_enable",
            "timestamp_ms": 1000,
        }).decode())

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
