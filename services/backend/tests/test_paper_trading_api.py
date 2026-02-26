"""Tests for /api/v1/paper-trading endpoints.

Endpoints proxy to arena (simulation service) via httpx.
Tests mock the arena_client on app.state to avoid real HTTP calls.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest


def _make_arena_response(json_data: dict | list, status_code: int = 200) -> httpx.Response:
    """Create a mock httpx.Response."""
    return httpx.Response(status_code=status_code, json=json_data, request=httpx.Request("GET", "/"))


class TestPaperTradingEndpoints:
    @pytest.fixture(autouse=True)
    def _setup_arena_client(self, client):
        """Inject a mock arena_client into app.state (``client`` yields the app)."""
        self.mock_client = MagicMock(spec=httpx.AsyncClient)
        client.state.arena_client = self.mock_client

    @pytest.mark.asyncio
    async def test_start_session(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "session_id": "paper_123",
            "status": "running",
            "strategy": "ema_crossover",
            "symbols": ["NSE:RELIANCE-EQ"],
        }))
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
        assert data["session_id"] == "paper_123"
        assert data["status"] == "running"
        assert data["strategy"] == "ema_crossover"
        # Verify arena was called with correct field mapping
        self.mock_client.request.assert_awaited_once()
        call_kwargs = self.mock_client.request.call_args
        assert call_kwargs[0] == ("POST", "/paper/start")
        assert call_kwargs[1]["json"]["strategy_type"] == "ema_crossover"

    @pytest.mark.asyncio
    async def test_get_session_status(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "session_id": "paper_123",
            "running": True,
            "equity": 1_050_000.0,
            "available_capital": 800_000.0,
            "total_pnl": 50_000.0,
            "total_fees": 1_200.0,
            "trade_count": 15,
            "open_positions": 3,
            "max_drawdown_pct": 2.5,
            "tick_count": 12000,
            "signal_count": 42,
        }))
        resp = await auth_client.get("/api/v1/paper-trading/paper_123/status")
        assert resp.status_code == 200
        data = resp.json()
        assert data["running"] is True
        assert data["equity"] == 1_050_000.0
        assert data["tick_count"] == 12000

    @pytest.mark.asyncio
    async def test_get_portfolio(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response([
            {
                "symbol": "NSE:RELIANCE-EQ",
                "side": "BUY",
                "quantity": 100,
                "avg_price": 2500.0,
                "unrealized_pnl": 5000.0,
                "realized_pnl": 0.0,
            },
        ]))
        resp = await auth_client.get("/api/v1/paper-trading/paper_123/portfolio")
        assert resp.status_code == 200
        data = resp.json()
        assert data["session_id"] == "paper_123"
        assert len(data["positions"]) == 1
        assert data["positions"][0]["symbol"] == "NSE:RELIANCE-EQ"

    @pytest.mark.asyncio
    async def test_stop_session(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response({
            "session_id": "paper_123",
            "status": "stopped",
            "total_pnl": 25_000.0,
            "total_fees": 800.0,
            "trade_count": 12,
            "max_drawdown_pct": 1.8,
            "final_equity": 1_025_000.0,
        }))
        resp = await auth_client.post("/api/v1/paper-trading/paper_123/stop")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "stopped"
        assert data["total_pnl"] == 25_000.0
        assert data["final_equity"] == 1_025_000.0

    @pytest.mark.asyncio
    async def test_list_sessions(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response([
            {"session_id": "paper_1", "running": True, "equity": 1_000_000.0},
            {"session_id": "paper_2", "running": False, "equity": 950_000.0},
        ]))
        resp = await auth_client.get("/api/v1/paper-trading/sessions")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2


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


class TestPaperTradingArenaErrors:
    @pytest.fixture(autouse=True)
    def _setup_arena_client(self, client):
        self.mock_client = MagicMock(spec=httpx.AsyncClient)
        client.state.arena_client = self.mock_client

    @pytest.mark.asyncio
    async def test_arena_unreachable(self, auth_client):
        self.mock_client.request = AsyncMock(
            side_effect=httpx.ConnectError("Connection refused"),
        )
        resp = await auth_client.post(
            "/api/v1/paper-trading/start",
            json={
                "strategy_name": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
            },
        )
        assert resp.status_code == 503
        assert "unreachable" in resp.json()["detail"]

    @pytest.mark.asyncio
    async def test_arena_timeout(self, auth_client):
        self.mock_client.request = AsyncMock(
            side_effect=httpx.TimeoutException("Read timed out"),
        )
        resp = await auth_client.post(
            "/api/v1/paper-trading/start",
            json={
                "strategy_name": "ema_crossover",
                "symbols": ["NSE:RELIANCE-EQ"],
            },
        )
        assert resp.status_code == 504
        assert "timed out" in resp.json()["detail"]

    @pytest.mark.asyncio
    async def test_arena_session_not_found(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response(
            {"detail": "Session not found"}, status_code=404,
        ))
        resp = await auth_client.get("/api/v1/paper-trading/nonexistent/status")
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_arena_bad_strategy(self, auth_client):
        self.mock_client.request = AsyncMock(return_value=_make_arena_response(
            {"detail": "Unknown strategy: bad_strat"}, status_code=400,
        ))
        resp = await auth_client.post(
            "/api/v1/paper-trading/start",
            json={
                "strategy_name": "bad_strat",
                "symbols": ["NSE:RELIANCE-EQ"],
            },
        )
        assert resp.status_code == 400
        assert "Unknown strategy" in resp.json()["detail"]
