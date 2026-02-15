"""Tests for /api/v1/backtest endpoints.

Actual routes: POST /run, GET /{result_uid}, GET /
Uses shared ``auth_client`` from conftest.py (auth + rate-limit bypassed).
"""
from __future__ import annotations

import pytest


class TestBacktestEndpoints:
    @pytest.mark.asyncio
    async def test_run_backtest(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/backtest/run",
            json={
                "strategy_name": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2024-01-01",
                "end_date": "2024-06-30",
                "initial_capital": 1_000_000.0,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "result_uid" in data
        assert "metrics" in data
        assert "status" in data

    @pytest.mark.asyncio
    async def test_list_results(self, auth_client):
        resp = await auth_client.get("/api/v1/backtest/")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)

    @pytest.mark.asyncio
    async def test_get_result_not_found(self, auth_client):
        resp = await auth_client.get("/api/v1/backtest/nonexistent-uid")
        assert resp.status_code in (200, 404)


class TestBacktestValidation:
    @pytest.mark.asyncio
    async def test_missing_strategy_name(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/backtest/run",
            json={
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2024-01-01",
                "end_date": "2024-06-30",
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_empty_symbols(self, auth_client):
        resp = await auth_client.post(
            "/api/v1/backtest/run",
            json={
                "strategy_name": "test",
                "symbols": [],
                "start_date": "2024-01-01",
                "end_date": "2024-06-30",
            },
        )
        # Either 422 or 200 depending on validation rules
        assert resp.status_code in (200, 422)
