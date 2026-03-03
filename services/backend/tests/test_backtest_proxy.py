"""Tests for Phase 3+4 backtest proxy routes (forge -> arena).

Endpoints proxy to arena (simulation service) via httpx.
Tests mock the arena_client on app.state to avoid real HTTP calls.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest


def _make_arena_response(json_data: dict | list, status_code: int = 200) -> httpx.Response:
    return httpx.Response(status_code=status_code, json=json_data, request=httpx.Request("GET", "/"))


class TestVectorizedBacktest:
    @pytest.fixture(autouse=True)
    def _setup_arena_client(self, client):
        self.mock_client = MagicMock(spec=httpx.AsyncClient)
        client.state.arena_client = self.mock_client

    @pytest.mark.asyncio
    async def test_run_vectorized(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "backtest_id": "vec-123",
            "strategy_name": "ema_crossover",
            "total_pnl": 80_000.0,
            "total_trades": 55,
            "win_rate": 0.62,
            "sharpe_ratio": 1.8,
            "sortino_ratio": 2.3,
            "max_drawdown": 6.5,
            "profit_factor": 2.1,
            "elapsed_ms": 450.0,
        }))
        resp = await auth_client.post(
            "/api/v1/backtest/run-vectorized",
            json={
                "strategy_name": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2024-01-01",
                "end_date": "2024-06-30",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["backtest_id"] == "vec-123"
        assert data["total_pnl"] == 80_000.0
        # Verify arena received strategy_type (not strategy_name)
        call_kwargs = self.mock_client.request.call_args
        assert call_kwargs[1]["json"]["strategy_type"] == "ema_crossover"
        assert "/backtest/run-vectorized" in str(call_kwargs)


class TestPortfolioBacktest:
    @pytest.fixture(autouse=True)
    def _setup_arena_client(self, client):
        self.mock_client = MagicMock(spec=httpx.AsyncClient)
        client.state.arena_client = self.mock_client

    @pytest.mark.asyncio
    async def test_run_portfolio(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "backtest_id": "port-456",
            "per_strategy": [
                {"strategy_name": "ema_crossover", "total_pnl": 30_000.0},
                {"strategy_name": "momentum", "total_pnl": 20_000.0},
            ],
            "aggregate_pnl": 50_000.0,
            "aggregate_sharpe": 1.4,
            "elapsed_ms": 2500.0,
        }))
        resp = await auth_client.post(
            "/api/v1/backtest/portfolio",
            json={
                "strategies": [
                    {"name": "ema_crossover", "symbols": ["NSE:RELIANCE-EQ"]},
                    {"name": "momentum", "symbols": ["NSE:TCS-EQ"]},
                ],
                "start_date": "2024-01-01",
                "end_date": "2024-12-31",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["aggregate_pnl"] == 50_000.0
        assert len(data["per_strategy"]) == 2
        # Verify arena path
        call_kwargs = self.mock_client.request.call_args
        assert call_kwargs[0] == ("POST", "/backtest/portfolio")
        payload = call_kwargs[1]["json"]
        assert len(payload["strategies"]) == 2
        assert payload["allocation"] == "equal_weight"


class TestStressTest:
    @pytest.fixture(autouse=True)
    def _setup_arena_client(self, client):
        self.mock_client = MagicMock(spec=httpx.AsyncClient)
        client.state.arena_client = self.mock_client

    @pytest.mark.asyncio
    async def test_run_stress(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "strategy_name": "ema_crossover",
            "scenarios": [
                {"scenario_name": "covid_crash", "max_drawdown": 35.0},
            ],
            "worst_scenario": "covid_crash",
            "aggregate_max_drawdown": 35.0,
            "elapsed_ms": 3200.0,
        }))
        resp = await auth_client.post(
            "/api/v1/backtest/stress",
            json={
                "strategy_name": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
                "scenarios": ["covid_crash", "demonetization"],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["worst_scenario"] == "covid_crash"
        # Verify arena received strategy_type (not strategy_name)
        call_kwargs = self.mock_client.request.call_args
        assert call_kwargs[1]["json"]["strategy_type"] == "ema_crossover"


class TestMLBacktest:
    @pytest.fixture(autouse=True)
    def _setup_arena_client(self, client):
        self.mock_client = MagicMock(spec=httpx.AsyncClient)
        client.state.arena_client = self.mock_client

    @pytest.mark.asyncio
    async def test_run_ml(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "backtest_id": "ml-789",
            "total_pnl": 42_000.0,
            "total_trades": 38,
            "model_accuracy": 0.65,
            "feature_importance": [{"feature_name": "rsi", "importance": 0.35}],
            "elapsed_ms": 5000.0,
        }))
        resp = await auth_client.post(
            "/api/v1/backtest/ml",
            json={
                "strategy_name": "ml_signal",
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2024-01-01",
                "end_date": "2024-12-31",
                "model_type": "xgboost",
                "train_pct": 0.7,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["model_accuracy"] == 0.65
        # Verify arena received strategy_name (ML route uses strategy_name, not strategy_type)
        call_kwargs = self.mock_client.request.call_args
        assert call_kwargs[1]["json"]["strategy_name"] == "ml_signal"
        assert call_kwargs[1]["json"]["model_type"] == "xgboost"


class TestParityCompute:
    @pytest.fixture(autouse=True)
    def _setup_arena_client(self, client):
        self.mock_client = MagicMock(spec=httpx.AsyncClient)
        client.state.arena_client = self.mock_client

    @pytest.mark.asyncio
    async def test_compute_parity(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "signal_match_pct": 92.5,
            "fill_price_slippage_bps": 3.2,
            "pnl_divergence_pct": 1.8,
            "missed_trades": 2,
            "extra_trades": 1,
        }))
        resp = await auth_client.post(
            "/api/v1/backtest/parity/compute",
            json={
                "strategy_id": "strat-abc",
                "start_date": "2025-01-01",
                "end_date": "2025-01-31",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["signal_match_pct"] == 92.5
        assert data["missed_trades"] == 2
        call_kwargs = self.mock_client.request.call_args
        assert call_kwargs[0] == ("POST", "/backtest/parity/compute")

    @pytest.mark.asyncio
    async def test_get_parity_history(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "strategy_id": "strat-abc",
            "history": [],
        }))
        resp = await auth_client.get("/api/v1/backtest/parity/strat-abc")
        assert resp.status_code == 200
        call_kwargs = self.mock_client.request.call_args
        assert call_kwargs[0] == ("GET", "/backtest/parity/strat-abc")


class TestProxyErrorHandling:
    @pytest.fixture(autouse=True)
    def _setup_arena_client(self, client):
        self.mock_client = MagicMock(spec=httpx.AsyncClient)
        client.state.arena_client = self.mock_client

    @pytest.mark.asyncio
    async def test_arena_unreachable_vectorized(self, auth_client):
        self.mock_client.request = AsyncMock(side_effect=httpx.ConnectError("Connection refused"))
        resp = await auth_client.post(
            "/api/v1/backtest/run-vectorized",
            json={
                "strategy_name": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2024-01-01",
                "end_date": "2024-06-30",
            },
        )
        assert resp.status_code == 503


class TestProxyValidation:
    @pytest.mark.asyncio
    async def test_vectorized_missing_strategy(self, auth_client):
        """Missing required field returns 422."""
        resp = await auth_client.post(
            "/api/v1/backtest/run-vectorized",
            json={
                "symbols": ["NSE:RELIANCE-EQ"],
                "start_date": "2024-01-01",
                "end_date": "2024-06-30",
            },
        )
        assert resp.status_code == 422
