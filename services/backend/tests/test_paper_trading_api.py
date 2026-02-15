"""Tests for /api/v1/paper-trading endpoints.

Actual routes: POST /start, GET /{session_id}/status,
               GET /{session_id}/portfolio, POST /{session_id}/stop
Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).
"""
from __future__ import annotations

import pytest


class TestPaperTradingEndpoints:
    @pytest.mark.asyncio
    async def test_start_session(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/paper-trading/start",
            json={
                "strategy_name": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
                "initial_capital": 1_000_000.0,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "session_id" in data
        assert "status" in data

    @pytest.mark.asyncio
    async def test_get_session_status(self, auth_client):
        resp = await auth_client.get("/api/v1/paper-trading/test-session/status")
        assert resp.status_code in (200, 404)

    @pytest.mark.asyncio
    async def test_get_portfolio(self, auth_client):
        resp = await auth_client.get("/api/v1/paper-trading/test-session/portfolio")
        assert resp.status_code in (200, 404)

    @pytest.mark.asyncio
    async def test_stop_session(self, auth_client):
        resp = await auth_client.post("/api/v1/paper-trading/test-session/stop")
        assert resp.status_code in (200, 404)


class TestPaperTradingValidation:
    @pytest.mark.asyncio
    async def test_missing_strategy(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/paper-trading/start",
            json={
                "symbols": ["NSE:RELIANCE-EQ"],
                "initial_capital": 1_000_000.0,
            },
        )
        assert resp.status_code == 422
