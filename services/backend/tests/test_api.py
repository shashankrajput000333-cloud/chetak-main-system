"""Tests for Backend API endpoints."""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from src.main import app


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def auth_client():
    """Authenticated client fixture for protected endpoints."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        # Login to get access token
        login_resp = await c.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "secret"},
        )
        assert login_resp.status_code == 200
        token = login_resp.json()["access_token"]
        
        # Set authorization header for subsequent requests
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


class TestHealthEndpoints:
    @pytest.mark.asyncio
    async def test_health(self, client):
        resp = await client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "alive"
        assert data["pod"] == 5


class TestAuthEndpoints:
    @pytest.mark.asyncio
    async def test_login(self, client):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "secret"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data

    @pytest.mark.asyncio
    async def test_register(self, client):
        resp = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "newuser",
                "email": "test@test.com",
                "password": "pass123",
            },
        )
        assert resp.status_code == 201


class TestStrategyEndpoints:
    @pytest.mark.asyncio
    async def test_list_strategies(self, auth_client):
        resp = await auth_client.get("/api/v1/strategies/")
        assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_create_strategy(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/strategies/",
            json={
                "name": "Test EMA",
                "strategy_type": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "Test EMA"


class TestTradingEndpoints:
    @pytest.mark.asyncio
    async def test_place_order(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/trading/orders",
            json={
                "symbol": "NSE:RELIANCE-EQ",
                "side": "buy",
                "quantity": 10,
                "price": 2456.75,
            },
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 200


class TestBrokerEndpoints:
    @pytest.mark.asyncio
    async def test_list_brokers(self, auth_client):
        resp = await auth_client.get("/api/v1/brokers/")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 4
