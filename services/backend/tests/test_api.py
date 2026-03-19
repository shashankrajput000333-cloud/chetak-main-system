"""Tests for Backend API endpoints.

Uses shared ``auth_client`` and ``client`` fixtures from conftest.py
which provide DI-overridden app with auth/rate-limit bypassed.
"""
from __future__ import annotations

import pytest


class TestHealthEndpoints:
    @pytest.mark.asyncio
    async def test_health(self, http_client):
        resp = await http_client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "alive"
        assert data["pod"] == 5


class TestAuthEndpoints:
    @pytest.mark.asyncio
    async def test_login(self, http_client):
        resp = await http_client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "secret"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data

    @pytest.mark.asyncio
    async def test_register(self, http_client):
        resp = await http_client.post(
            "/api/v1/auth/register",
            json={
                "username": "newuser",
                "email": "test@test.com",
                "password": "pass123",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data.get("username") == "newuser" or "message" in data


class TestStrategyEndpoints:
    @pytest.mark.asyncio
    async def test_list_strategies(self, auth_client):
        resp = await auth_client.get("/api/v1/strategies/")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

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
        data = resp.json()
        assert "order_id" in data or "status" in data


class TestBrokerEndpoints:
    @pytest.mark.asyncio
    async def test_list_brokers(self, auth_client):
        resp = await auth_client.get("/api/v1/brokers/")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 4
