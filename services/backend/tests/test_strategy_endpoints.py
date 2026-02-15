"""Tests for strategy CRUD endpoints.

Uses in-memory mock repositories injected via conftest DI overrides.
"""
from __future__ import annotations

import pytest


class TestListStrategies:
    """GET /api/v1/strategies/"""

    async def test_empty_list(self, http_client):
        resp = await http_client.get("/api/v1/strategies/")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_list_after_create(self, http_client):
        await http_client.post(
            "/api/v1/strategies/",
            json={"name": "EMA Crossover", "strategy_type": "ema_crossover", "symbols": ["NSE:RELIANCE-EQ"]},
        )
        resp = await http_client.get("/api/v1/strategies/")
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "EMA Crossover"


class TestCreateStrategy:
    """POST /api/v1/strategies/"""

    async def test_create_returns_201(self, http_client):
        resp = await http_client.post(
            "/api/v1/strategies/",
            json={"name": "RSI Mean Revert", "strategy_type": "rsi_mr", "symbols": ["NSE:INFY-EQ"]},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["name"] == "RSI Mean Revert"
        assert data["strategy_type"] == "rsi_mr"
        assert data["enabled"] is True
        assert "strategy_id" in data

    async def test_create_with_custom_params(self, http_client, strategy_repo):
        resp = await http_client.post(
            "/api/v1/strategies/",
            json={
                "name": "Custom Strat",
                "strategy_type": "custom",
                "symbols": ["NSE:A", "NSE:B"],
                "params": {"lookback": 20, "threshold": 1.5},
                "risk_budget": 25000.0,
                "max_position_size": 50,
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["params"]["lookback"] == 20
        # Verify persisted
        record = await strategy_repo.get_by_id(data["strategy_id"])
        assert record is not None
        assert record.risk_budget == 25000.0
        assert record.max_position_size == 50

    async def test_create_missing_name_returns_422(self, http_client):
        resp = await http_client.post(
            "/api/v1/strategies/",
            json={"strategy_type": "ema", "symbols": []},
        )
        assert resp.status_code == 422


class TestGetStrategy:
    """GET /api/v1/strategies/{strategy_id}"""

    async def test_get_existing(self, http_client):
        create_resp = await http_client.post(
            "/api/v1/strategies/",
            json={"name": "Test", "strategy_type": "test", "symbols": ["NSE:X"]},
        )
        sid = create_resp.json()["strategy_id"]
        get_resp = await http_client.get(f"/api/v1/strategies/{sid}")
        assert get_resp.status_code == 200
        assert get_resp.json()["strategy_id"] == sid

    async def test_get_unknown_returns_404(self, http_client):
        resp = await http_client.get("/api/v1/strategies/nonexistent")
        assert resp.status_code == 404


class TestUpdateStrategy:
    """PATCH /api/v1/strategies/{strategy_id}"""

    async def test_partial_update_name(self, http_client, strategy_repo):
        create_resp = await http_client.post(
            "/api/v1/strategies/",
            json={"name": "OldName", "strategy_type": "ema", "symbols": ["NSE:X"]},
        )
        sid = create_resp.json()["strategy_id"]
        patch_resp = await http_client.patch(
            f"/api/v1/strategies/{sid}",
            json={"name": "NewName"},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["name"] == "NewName"

    async def test_update_enable_flag(self, http_client, strategy_repo):
        create_resp = await http_client.post(
            "/api/v1/strategies/",
            json={"name": "Strat", "strategy_type": "ema", "symbols": []},
        )
        sid = create_resp.json()["strategy_id"]
        await http_client.patch(f"/api/v1/strategies/{sid}", json={"enabled": False})
        record = await strategy_repo.get_by_id(sid)
        assert record is not None
        assert record.enabled is False

    async def test_update_nonexistent_returns_404(self, http_client):
        resp = await http_client.patch("/api/v1/strategies/ghost", json={"name": "X"})
        assert resp.status_code == 404


class TestDeleteStrategy:
    """DELETE /api/v1/strategies/{strategy_id}"""

    async def test_delete_existing(self, http_client, strategy_repo):
        create_resp = await http_client.post(
            "/api/v1/strategies/",
            json={"name": "Temp", "strategy_type": "ema", "symbols": []},
        )
        sid = create_resp.json()["strategy_id"]
        del_resp = await http_client.delete(f"/api/v1/strategies/{sid}")
        assert del_resp.status_code == 204
        # Verify gone
        record = await strategy_repo.get_by_id(sid)
        assert record is None

    async def test_delete_nonexistent_returns_404(self, http_client):
        resp = await http_client.delete("/api/v1/strategies/ghost")
        assert resp.status_code == 404
