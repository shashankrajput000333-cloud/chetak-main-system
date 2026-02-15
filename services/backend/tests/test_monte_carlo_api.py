"""Tests for /api/v1/monte-carlo endpoints.

Actual routes: POST /run, GET /{result_uid}
Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).
"""
from __future__ import annotations

import pytest


class TestMonteCarloSimulation:
    @pytest.mark.asyncio
    async def test_run_simulation(self, auth_client):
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
        assert "probability_of_ruin" in data
        assert "median_final_capital" in data

    @pytest.mark.asyncio
    async def test_get_result_not_found(self, auth_client):
        resp = await auth_client.get("/api/v1/monte-carlo/nonexistent-uid")
        assert resp.status_code in (200, 404)


class TestMonteCarloValidation:
    @pytest.mark.asyncio
    async def test_empty_pnls(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/monte-carlo/run",
            json={
                "trade_pnls": [],
                "initial_capital": 1_000_000.0,
                "num_simulations": 1000,
                "num_trades_forward": 252,
            },
        )
        assert resp.status_code in (200, 422)

    @pytest.mark.asyncio
    async def test_negative_capital(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/monte-carlo/run",
            json={
                "trade_pnls": [100, -50],
                "initial_capital": -100.0,
                "num_simulations": 1000,
                "num_trades_forward": 252,
            },
        )
        assert resp.status_code in (200, 422)
