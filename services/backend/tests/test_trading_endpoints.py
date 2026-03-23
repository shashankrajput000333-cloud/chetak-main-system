"""Tests for trading endpoints -- place, list, get, cancel orders.

Uses in-memory mock repositories injected via conftest DI overrides.
No real database or Redis is needed.
"""
from __future__ import annotations


class TestPlaceOrder:
    """POST /api/v1/trading/orders — routes through OMS guard chain."""

    async def test_place_order_returns_accepted(self, http_client, order_repo):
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
        assert data["status"] == "accepted"
        assert data["order_id"] != ""

    async def test_place_order_returns_order_id(self, http_client, order_repo):
        resp = await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:INFY-EQ", "side": "sell", "quantity": 5, "price": 1500.0},
            headers={"X-Trading-PIN": "1234"},
        )
        data = resp.json()
        assert data["order_id"] != ""
        assert data["status"] == "accepted"

    async def test_place_order_price_paisa(self, http_client, order_repo):
        """Accepts price_paisa directly (no floating-point conversion)."""
        resp = await http_client.post(
            "/api/v1/trading/orders",
            json={"symbol": "NSE:TCS-EQ", "side": "buy", "quantity": 1, "price_paisa": 350050},
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "accepted"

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

    async def test_list_after_insert(self, http_client, order_repo):
        """Insert directly into repo and verify list endpoint reads them."""
        from src.repositories.base import OrderRecord

        await order_repo.insert(OrderRecord(
            order_id="ord-1", symbol="NSE:A", side="buy", quantity=1,
            price_paisa=10000, order_type="MARKET", status="submitted",
            user_id="test", strategy_id="manual", broker_order_id="", created_at=0,
        ))
        await order_repo.insert(OrderRecord(
            order_id="ord-2", symbol="NSE:B", side="sell", quantity=2,
            price_paisa=20000, order_type="MARKET", status="submitted",
            user_id="test", strategy_id="manual", broker_order_id="", created_at=0,
        ))
        resp = await http_client.get("/api/v1/trading/orders")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2

    async def test_list_filter_by_symbol(self, http_client, order_repo):
        from src.repositories.base import OrderRecord

        await order_repo.insert(OrderRecord(
            order_id="ord-a", symbol="NSE:RELIANCE-EQ", side="buy", quantity=1,
            price_paisa=10000, order_type="MARKET", status="submitted",
            user_id="test", strategy_id="manual", broker_order_id="", created_at=0,
        ))
        await order_repo.insert(OrderRecord(
            order_id="ord-b", symbol="NSE:INFY-EQ", side="buy", quantity=1,
            price_paisa=10000, order_type="MARKET", status="submitted",
            user_id="test", strategy_id="manual", broker_order_id="", created_at=0,
        ))
        resp = await http_client.get("/api/v1/trading/orders", params={"symbol": "NSE:RELIANCE-EQ"})
        data = resp.json()
        assert len(data) == 1
        assert data[0]["symbol"] == "NSE:RELIANCE-EQ"


class TestGetOrder:
    """GET /api/v1/trading/orders/{order_id}"""

    async def test_get_existing_order(self, http_client, order_repo):
        from src.repositories.base import OrderRecord

        await order_repo.insert(OrderRecord(
            order_id="ord-get", symbol="NSE:HDFC-EQ", side="buy", quantity=10,
            price_paisa=160000, order_type="MARKET", status="submitted",
            user_id="test", strategy_id="manual", broker_order_id="", created_at=0,
        ))
        get_resp = await http_client.get("/api/v1/trading/orders/ord-get")
        assert get_resp.status_code == 200
        assert get_resp.json()["order_id"] == "ord-get"
        assert get_resp.json()["symbol"] == "NSE:HDFC-EQ"

    async def test_get_unknown_order_returns_404(self, http_client):
        resp = await http_client.get("/api/v1/trading/orders/nonexistent-id")
        assert resp.status_code == 404


class TestCancelOrder:
    """DELETE /api/v1/trading/orders/{order_id}"""

    async def test_cancel_existing_order(self, http_client, order_repo):
        from src.repositories.base import OrderRecord

        await order_repo.insert(OrderRecord(
            order_id="ord-cancel", symbol="NSE:SBIN-EQ", side="buy", quantity=5,
            price_paisa=60000, order_type="MARKET", status="submitted",
            user_id="test", strategy_id="manual", broker_order_id="", created_at=0,
        ))
        cancel_resp = await http_client.delete(
            "/api/v1/trading/orders/ord-cancel",
            headers={"X-Trading-PIN": "1234"},
        )
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["status"] == "cancelled"

        # Verify persisted status
        record = await order_repo.get_by_id("ord-cancel")
        assert record is not None
        assert record.status == "cancelled"

    async def test_cancel_unknown_order_returns_404(self, http_client):
        resp = await http_client.delete(
            "/api/v1/trading/orders/nonexistent-id",
            headers={"X-Trading-PIN": "1234"},
        )
        assert resp.status_code == 404
