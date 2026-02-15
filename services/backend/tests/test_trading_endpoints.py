"""Tests for trading endpoints -- place, list, get, cancel orders.

Uses in-memory mock repositories injected via conftest DI overrides.
No real database or Redis is needed.
"""
from __future__ import annotations

import pytest

from src.repositories.base import OrderRecord


class TestPlaceOrder:
    """POST /api/v1/trading/orders"""

    async def test_place_order_returns_submitted(self, http_client, order_repo):
        resp = await http_client.post(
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
        assert data["status"] == "submitted"
        assert data["order_id"] != ""
        assert data["message"] == "Order queued"

    async def test_place_order_persists_in_repo(self, http_client, order_repo):
        resp = await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:INFY-EQ", "side": "sell", "quantity": 5, "price": 1500.0},
            headers={"X-Trading-PIN": "1234"},
        )
        oid = resp.json()["order_id"]
        record = await order_repo.get_by_id(oid)
        assert record is not None
        assert record.symbol == "NSE:INFY-EQ"
        assert record.side == "sell"
        assert record.quantity == 5
        assert record.status == "submitted"

    async def test_place_order_price_paisa(self, http_client, order_repo):
        """Accepts price_paisa directly (no floating-point conversion)."""
        resp = await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:TCS-EQ", "side": "buy", "quantity": 1, "price_paisa": 350050},
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 200
        oid = resp.json()["order_id"]
        record = await order_repo.get_by_id(oid)
        assert record is not None
        assert record.price_paisa == 350050

    async def test_place_order_requires_price(self, http_client):
        """Fails if neither price nor price_paisa is provided."""
        resp = await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:X", "side": "buy", "quantity": 1},
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 422  # validation error


class TestListOrders:
    """GET /api/v1/trading/orders"""

    async def test_empty_list(self, http_client):
        resp = await http_client.get("/api/v1/trading/orders")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_list_after_place(self, http_client, order_repo):
        # Place two orders
        await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:A", "side": "buy", "quantity": 1, "price": 100.0},
            headers={"X-Trading-PIN": "1234"},
        )
        await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:B", "side": "sell", "quantity": 2, "price": 200.0},
            headers={"X-Trading-PIN": "1234"},
        )
        resp = await http_client.get("/api/v1/trading/orders")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

    async def test_list_filter_by_symbol(self, http_client):
        await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:RELIANCE-EQ", "side": "buy", "quantity": 1, "price": 100.0},
            headers={"X-Trading-PIN": "1234"},
        )
        await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:INFY-EQ", "side": "buy", "quantity": 1, "price": 100.0},
            headers={"X-Trading-PIN": "1234"},
        )
        resp = await http_client.get("/api/v1/trading/orders", params={"symbol": "NSE:RELIANCE-EQ"})
        data = resp.json()
        assert len(data) == 1
        assert data[0]["symbol"] == "NSE:RELIANCE-EQ"


class TestGetOrder:
    """GET /api/v1/trading/orders/{order_id}"""

    async def test_get_existing_order(self, http_client):
        place_resp = await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:HDFC-EQ", "side": "buy", "quantity": 10, "price": 1600.0},
            headers={"X-Trading-PIN": "1234"},
        )
        oid = place_resp.json()["order_id"]
        get_resp = await http_client.get(f"/api/v1/trading/orders/{oid}")
        assert get_resp.status_code == 200
        assert get_resp.json()["order_id"] == oid
        assert get_resp.json()["symbol"] == "NSE:HDFC-EQ"

    async def test_get_unknown_order_returns_404(self, http_client):
        resp = await http_client.get("/api/v1/trading/orders/nonexistent-id")
        assert resp.status_code == 404


class TestCancelOrder:
    """DELETE /api/v1/trading/orders/{order_id}"""

    async def test_cancel_existing_order(self, http_client, order_repo):
        place_resp = await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:SBIN-EQ", "side": "buy", "quantity": 5, "price": 600.0},
            headers={"X-Trading-PIN": "1234"},
        )
        oid = place_resp.json()["order_id"]
        cancel_resp = await http_client.delete(
            f"/api/v1/trading/orders/{oid}",
            headers={"X-Trading-PIN": "1234"},
        )
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "cancelled"

        # Verify persisted status
        record = await order_repo.get_by_id(oid)
        assert record is not None
        assert record.status == "cancelled"

    async def test_cancel_unknown_order_returns_404(self, http_client):
        resp = await http_client.delete(
            "/api/v1/trading/orders/nonexistent-id",
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 404
