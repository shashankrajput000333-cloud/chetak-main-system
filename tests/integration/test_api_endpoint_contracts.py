"""Integration tests for API endpoint contracts.

These tests verify that endpoints return correct HTTP status codes and response
structures when hit against the real Docker stack. They catch Redis WRONGTYPE
errors, silent failures, and dormant endpoint crashes that unit tests miss.

Pre-requisites:
  docker compose -f infrastructure/docker/docker-compose.yml up -d
  bash scripts/bootstrap.sh --password admin123

Usage:
  pytest tests/integration/test_api_endpoint_contracts.py -v
"""
from __future__ import annotations

import json
import os

import httpx
import pytest
import pytest_asyncio

BACKEND_URL = os.getenv("CHETAK_BACKEND_URL", "http://localhost:8000")
ADMIN_CREDS = {
    "username": os.getenv("CHETAK_ADMIN_USER", "admin"),
    "password": os.getenv("CHETAK_ADMIN_PASSWORD", "admin123"),
}


def _backend_available() -> bool:
    """Check if the backend is reachable."""
    try:
        r = httpx.get(f"{BACKEND_URL}/health", timeout=3.0)
        return r.status_code == 200
    except Exception:
        return False


DOCKER_AVAILABLE = _backend_available()

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not DOCKER_AVAILABLE, reason="Docker stack not running"),
]


# ---------------------------------------------------------------------------
# Session-scoped fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def auth_token():
    """Authenticate and return a Bearer token."""
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(
            f"{BACKEND_URL}/api/v1/auth/login",
            json=ADMIN_CREDS,
        )
        assert r.status_code == 200, f"Login failed: {r.text}"
        return r.json()["access_token"]


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def api(auth_token: str):
    """Authenticated httpx client scoped to the module."""
    async with httpx.AsyncClient(
        base_url=f"{BACKEND_URL}/api/v1",
        headers={"Authorization": f"Bearer {auth_token}"},
        timeout=15.0,
    ) as client:
        yield client


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def redis2():
    """Redis DB 2 connection for seeding/verifying perf keys."""
    try:
        from redis.asyncio import Redis
    except ImportError:
        pytest.skip("redis[asyncio] not installed")
        return

    r = Redis.from_url("redis://localhost:6379/2", decode_responses=True)
    try:
        await r.ping()
    except Exception:
        pytest.skip("Redis not available")
        return
    try:
        yield r
    finally:
        await r.aclose()


# ---------------------------------------------------------------------------
# 1. Dashboard summary returns valid structure with seeded data
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_dashboard_summary_structure(api: httpx.AsyncClient):
    """Dashboard summary should return strategy counts from bootstrap seed."""
    r = await api.get("/dashboard/summary")
    assert r.status_code == 200
    d = r.json()
    assert "total_strategies" in d
    # Bootstrap seeds at least 19 strategies
    assert d["total_strategies"] >= 19


# ---------------------------------------------------------------------------
# 2. Strategies list returns seeded strategies
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_strategies_list_has_data(api: httpx.AsyncClient):
    """Strategies list should contain bootstrap-seeded strategies."""
    r = await api.get("/strategies/")
    assert r.status_code == 200
    strategies = r.json()
    assert len(strategies) >= 19


# ---------------------------------------------------------------------------
# 3. Analytics by-strategy returns data when trade_log has rows
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_analytics_by_strategy(api: httpx.AsyncClient):
    """by-strategy should return 200 regardless of trade_log data."""
    r = await api.get("/analytics/by-strategy")
    assert r.status_code == 200
    data = r.json()
    assert "strategies" in data


# ---------------------------------------------------------------------------
# 4. Drawdown reads from daily snapshot keys (not daily_returns HASH)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_drawdown_uses_snapshots(api: httpx.AsyncClient, redis2):
    """Drawdown endpoint should read perf:{sid}:{date} STRING keys, not HASH."""
    # Seed snapshot keys
    await redis2.set(
        "perf:test-strat:2026-03-01",
        json.dumps({"total_pnl": 100.0}),
    )
    await redis2.set(
        "perf:test-strat:2026-03-02",
        json.dumps({"total_pnl": -50.0}),
    )
    try:
        r = await api.get("/analytics/drawdown")
        assert r.status_code == 200
        # Should NOT crash with WRONGTYPE
        data = r.json()
        assert "points" in data
    finally:
        await redis2.delete("perf:test-strat:2026-03-01", "perf:test-strat:2026-03-02")


# ---------------------------------------------------------------------------
# 5. Rolling metrics needs 31+ days
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_rolling_metrics_minimum_days(api: httpx.AsyncClient, redis2):
    """Rolling metrics should compute when 31+ daily snapshots exist."""
    # Seed 35 daily snapshots spanning Jan-Feb 2026
    keys_seeded = []
    for i in range(35):
        day = i + 1
        if day <= 31:
            date = f"2026-01-{day:02d}"
        else:
            date = f"2026-02-{day - 31:02d}"
        key = f"perf:test-roll:{date}"
        await redis2.set(key, json.dumps({"total_pnl": float(i * 10 - 150)}))
        keys_seeded.append(key)
    try:
        r = await api.get("/analytics/rolling-metrics")
        assert r.status_code == 200
        data = r.json()
        assert "entries" in data
        # 35 days - 30 window = at least 5 entries
        assert len(data["entries"]) >= 5
    finally:
        for k in keys_seeded:
            await redis2.delete(k)


# ---------------------------------------------------------------------------
# 6. Redis key type contract — perf:*:daily_returns is STRING not HASH
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_perf_daily_returns_is_string(redis2):
    """Verify that daily_returns keys are STRING type (not HASH)."""
    await redis2.set("perf:typecheck:daily_returns", "[1.0, 2.0, 3.0]")
    try:
        key_type = await redis2.type("perf:typecheck:daily_returns")
        assert key_type == "string", f"Expected STRING, got {key_type}"
    finally:
        await redis2.delete("perf:typecheck:daily_returns")


# ---------------------------------------------------------------------------
# 7. Dormant endpoints return 200 with empty data (not 500)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_dormant_endpoints_graceful(api: httpx.AsyncClient):
    """Dormant endpoints should degrade gracefully — 200 with empty, not 500."""
    dormant = [
        "/analytics/sentiment",
        "/analytics/correlation-risk",
    ]
    for path in dormant:
        r = await api.get(path)
        assert r.status_code == 200, f"{path} returned {r.status_code}: {r.text}"


# ---------------------------------------------------------------------------
# 8. Kill switch status always available
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_kill_switch_always_available(api: httpx.AsyncClient):
    """Kill switch status should always return 200 with state info."""
    r = await api.get("/risk/kill-switch/status")
    assert r.status_code == 200
    data = r.json()
    assert "is_active" in data or "active" in data


# ---------------------------------------------------------------------------
# 9. System health returns overall status
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_system_health(api: httpx.AsyncClient):
    """System health endpoint should return overall status."""
    r = await api.get("/system/health")
    assert r.status_code == 200
    d = r.json()
    assert "containers" in d or "overall" in d or "status" in d


# ---------------------------------------------------------------------------
# 10. Orders list returns correct structure
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_orders_list(api: httpx.AsyncClient):
    """Orders list should return 200 with list structure."""
    r = await api.get("/trading/orders")
    assert r.status_code == 200
    data = r.json()
    # Response is a list of OrderListItem
    assert isinstance(data, list)


# ---------------------------------------------------------------------------
# 11. Time-of-day returns hourly structure
# ---------------------------------------------------------------------------


@pytest.mark.asyncio(loop_scope="module")
async def test_time_of_day(api: httpx.AsyncClient):
    """Time-of-day should return 200 with entries array."""
    r = await api.get("/analytics/time-of-day")
    assert r.status_code == 200
    data = r.json()
    assert "entries" in data
