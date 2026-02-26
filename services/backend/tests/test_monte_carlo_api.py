"""Tests for /api/v1/monte-carlo endpoints.

Endpoints proxy to arena (simulation service) via httpx.
Tests mock the arena_client on app.state to avoid real HTTP calls.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest


def _make_arena_response(json_data: dict | list, status_code: int = 200) -> httpx.Response:
    return httpx.Response(status_code=status_code, json=json_data, request=httpx.Request("GET", "/"))


class TestMonteCarloSimulation:
    @pytest.fixture(autouse=True)
    def _setup_arena_client(self, client):
        self.mock_client = MagicMock(spec=httpx.AsyncClient)
        client.state.arena_client = self.mock_client

    @pytest.mark.asyncio
    async def test_run_simulation(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "status": "completed",
            "probability_of_ruin": 0.05,
            "median_final_capital": 1_200_000.0,
            "mean_final_capital": 1_180_000.0,
            "percentile_5": 800_000.0,
            "percentile_25": 1_050_000.0,
            "percentile_75": 1_350_000.0,
            "percentile_95": 1_600_000.0,
            "median_max_dd": 12.5,
            "p95_max_dd": 25.0,
            "fan_chart": [{"step": 0, "p5": 1e6, "p25": 1e6, "p50": 1e6, "p75": 1e6, "p95": 1e6}],
        }))
        resp = await auth_client.post(
            "/api/v1/monte-carlo/run",
            json={
                "trade_pnls": [100, -50, 200, -30, 150, -80, 120, 60],
                "initial_capital": 1_000_000.0,
                "num_simulations": 1000,
                "num_trades_forward": 252,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "completed"
        assert data["probability_of_ruin"] == 0.05
        assert data["median_final_capital"] == 1_200_000.0
        assert len(data["fan_chart"]) == 1

    @pytest.mark.asyncio
    async def test_arena_unreachable(self, auth_client):
        self.mock_client.request = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))
        resp = await auth_client.post(
            "/api/v1/monte-carlo/run",
            json={
                "trade_pnls": [100, -50, 200],
                "num_simulations": 100,
            },
        )
        assert resp.status_code == 503

    @pytest.mark.asyncio
    async def test_arena_timeout(self, auth_client):
        self.mock_client.request = AsyncMock(side_effect=httpx.TimeoutException("Read timed out"))
        resp = await auth_client.post(
            "/api/v1/monte-carlo/run",
            json={
                "trade_pnls": [100, -50, 200],
                "num_simulations": 100,
            },
        )
        assert resp.status_code == 504


class TestMonteCarloValidation:
    @pytest.mark.asyncio
    async def test_empty_pnls(self, auth_client):
        """Empty trade_pnls returns failed status without calling arena."""
        resp = await auth_client.post(
            "/api/v1/monte-carlo/run",
            json={
                "trade_pnls": [],
                "initial_capital": 1_000_000.0,
                "num_simulations": 1000,
                "num_trades_forward": 252,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "failed"
        assert "No trade" in data["message"]

    @pytest.mark.asyncio
    async def test_missing_trade_pnls(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/monte-carlo/run",
            json={
                "initial_capital": 1_000_000.0,
                "num_simulations": 1000,
            },
        )
        assert resp.status_code == 422
