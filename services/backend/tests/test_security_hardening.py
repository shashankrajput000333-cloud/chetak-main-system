"""Security hardening tests for auth, CSRF, and revocation publish."""
from __future__ import annotations

import json

import pytest
from httpx import ASGITransport, AsyncClient

from src.core import auth as auth_module
from src.main import app


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


class _FakeRedis:
    def __init__(self) -> None:
        self.published: list[tuple[str, str]] = []

    async def publish(self, channel: str, message: str) -> None:
        self.published.append((channel, message))


class _FakeRedisManager:
    def __init__(self, fake_redis: _FakeRedis) -> None:
        self._fake_redis = fake_redis

    async def get(self, db: int = 0) -> _FakeRedis:
        assert db == 2
        return self._fake_redis


class TestCSRFMiddleware:
    @pytest.mark.asyncio
    async def test_cookie_auth_state_change_without_csrf_rejected(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:RELIANCE-EQ", "side": "buy", "quantity": 1, "price": 10.5},
            cookies={"access_token": "dummy-cookie-token"},
        )
        assert resp.status_code == 403
        assert resp.json()["detail"] == "CSRF token missing or invalid"

    @pytest.mark.asyncio
    async def test_bearer_mode_bypasses_csrf_guard(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:RELIANCE-EQ", "side": "buy", "quantity": 1, "price": 10.5},
            headers={"Authorization": "Bearer invalid-token"},
        )
        # CSRF must be bypassed in bearer mode; downstream auth/pin checks may fail.
        assert resp.status_code != 403

    @pytest.mark.asyncio
    async def test_csrf_issue_sets_cookie_and_response_token(self, client: AsyncClient):
        access_token = auth_module.create_access_token({"sub": "admin", "role": "admin"})
        resp = await client.get("/api/v1/auth/csrf", headers={"Authorization": f"Bearer {access_token}"})
        assert resp.status_code == 200
        body = resp.json()
        cookie_token = resp.cookies.get("csrf_token")
        assert isinstance(body.get("csrf_token"), str) and body["csrf_token"] != ""
        assert cookie_token == body["csrf_token"]


class TestLogoutRevocationPublish:
    @pytest.mark.asyncio
    async def test_logout_publishes_session_revoked_event(self, client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
        fake_redis = _FakeRedis()
        fake_manager = _FakeRedisManager(fake_redis)
        monkeypatch.setattr(app.state, "redis_manager", fake_manager, raising=False)
        monkeypatch.setattr(app.state, "session_revoke_channel", "auth:session_revoked", raising=False)

        refresh_token = auth_module.create_refresh_token({"sub": "admin", "role": "admin"})
        csrf_token = "csrf-test-token"
        resp = await client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": csrf_token},
            cookies={"refresh_token": refresh_token, "csrf_token": csrf_token},
        )

        assert resp.status_code == 204
        assert len(fake_redis.published) == 1
        channel, payload_raw = fake_redis.published[0]
        assert channel == "auth:session_revoked"

        payload = json.loads(payload_raw)
        assert payload["event"] == "session_revoked"
        assert payload["username"] == "admin"
        assert isinstance(payload["request_id"], str) and payload["request_id"] != ""
