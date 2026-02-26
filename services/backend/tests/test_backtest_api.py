"""Tests for /api/v1/backtest endpoints.

Endpoints proxy to arena (simulation service) via httpx.
Tests mock the arena_client on app.state to avoid real HTTP calls.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest


def _make_arena_response(json_data: dict | list, status_code: int = 200) -> httpx.Response:
    return httpx.Response(status_code=status_code, json=json_data, request=httpx.Request("GET", "/"))


class TestBacktestEndpoints:
    @pytest.fixture(autouse=True)
    def _setup_arena_client(self, client):
        self.mock_client = MagicMock(spec=httpx.AsyncClient)
        client.state.arena_client = self.mock_client

    @pytest.mark.asyncio
    async def test_run_backtest(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "backtest_id": "bt-123",
            "strategy_name": "ema_crossover",
            "total_pnl": 50_000.0,
            "total_trades": 42,
            "win_rate": 0.58,
            "sharpe_ratio": 1.5,
            "sortino_ratio": 2.1,
            "max_drawdown": 8.3,
            "profit_factor": 1.8,
            "elapsed_ms": 1200.0,
        }))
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
        assert data["backtest_id"] == "bt-123"
        assert data["status"] == "completed"
        assert data["metrics"]["total_pnl"] == 50_000.0
        assert data["metrics"]["sharpe_ratio"] == 1.5
        # Verify arena received correct field mapping
        call_kwargs = self.mock_client.request.call_args
        assert call_kwargs[1]["json"]["strategy_type"] == "ema_crossover"

    @pytest.mark.asyncio
    async def test_get_result(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "backtest_id": "bt-456",
            "strategy_name": "mean_reversion",
            "total_pnl": -5_000.0,
            "total_trades": 10,
            "win_rate": 0.3,
            "sharpe_ratio": -0.5,
            "sortino_ratio": -0.8,
            "max_drawdown": 15.0,
            "profit_factor": 0.6,
            "elapsed_ms": 800.0,
        }))
        resp = await auth_client.get("/api/v1/backtest/results/bt-456")
        assert resp.status_code == 200
        data = resp.json()
        assert data["backtest_id"] == "bt-456"
        assert data["metrics"]["total_pnl"] == -5_000.0

    @pytest.mark.asyncio
    async def test_list_results(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response([
            {"backtest_id": "bt-1", "strategy_name": "ema_crossover", "total_pnl": 1000.0, "total_trades": 5},
            {"backtest_id": "bt-2", "strategy_name": "momentum", "total_pnl": -200.0, "total_trades": 3},
        ]))
        resp = await auth_client.get("/api/v1/backtest/list")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["backtest_id"] == "bt-1"

    @pytest.mark.asyncio
    async def test_arena_unreachable(self, auth_client):
        self.mock_client.request = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))
        resp = await auth_client.post(
            "/api/v1/backtest/run",
            json={
                "strategy_name": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2024-01-01",
                "end_date": "2024-06-30",
            },
        )
        assert resp.status_code == 503

    @pytest.mark.asyncio
    async def test_arena_timeout(self, auth_client):
        self.mock_client.request = AsyncMock(side_effect=httpx.TimeoutException("Read timed out"))
        resp = await auth_client.post(
            "/api/v1/backtest/run",
            json={
                "strategy_name": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2024-01-01",
                "end_date": "2024-06-30",
            },
        )
        assert resp.status_code == 504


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
