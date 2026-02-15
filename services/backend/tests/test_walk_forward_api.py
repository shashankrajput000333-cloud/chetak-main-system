"""Tests for /api/v1/walk-forward endpoints.

Actual routes: POST /run, GET /{result_uid}, GET /
Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).
"""
from __future__ import annotations

import pytest


class TestWalkForwardEndpoints:
    @pytest.mark.asyncio
    async def test_run_walk_forward(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/walk-forward/run",
            json={
                "strategy_name": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2024-01-01",
                "end_date": "2024-12-31",
                "param_grid": {"fast_period": [5, 10, 20], "slow_period": [20, 50]},
                "n_windows": 4,
                "train_pct": 0.7,
                "initial_capital": 1_000_000.0,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "result_uid" in data
        assert "windows" in data

    @pytest.mark.asyncio
    async def test_list_results(self, auth_client):
        resp = await auth_client.get("/api/v1/walk-forward/")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)

    @pytest.mark.asyncio
    async def test_get_result_not_found(self, auth_client):
        resp = await auth_client.get("/api/v1/walk-forward/nonexistent-uid")
        assert resp.status_code in (200, 404)


class TestWalkForwardValidation:
    @pytest.mark.asyncio
    async def test_missing_strategy(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/walk-forward/run",
            json={
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2024-01-01",
                "end_date": "2024-12-31",
                "param_grid": {},
            },
        )
        assert resp.status_code == 422
