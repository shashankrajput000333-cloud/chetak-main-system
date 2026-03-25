"""Tests for OrderAckFactory."""
from __future__ import annotations

from decimal import Decimal

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.models import OrderAckFactory


def _sample_request() -> OrderRequest:
    return OrderRequest(
        strategy_id="strat-1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        price=Decimal("2456.75"),
        order_type=OrderType.MARKET,
    )


class TestOrderAckFactory:
    def test_accepted(self):
        req = _sample_request()
        ack = OrderAckFactory.accepted("order-123", req)
        assert ack.order_id == "order-123"
        assert ack.status == "accepted"
        assert ack.strategy_id == "strat-1"
        assert ack.symbol == "NSE:RELIANCE-EQ"

    def test_rejected(self):
        req = _sample_request()
        ack = OrderAckFactory.rejected(req, "kill switch active")
        assert ack.order_id == ""
        assert ack.status == "rejected"
        assert ack.reason == "kill switch active"

    def test_rejected_with_order_id(self):
        req = _sample_request()
        ack = OrderAckFactory.rejected(req, "broker timeout", order_id="order-456")
        assert ack.order_id == "order-456"

    def test_cancelled(self):
        req = _sample_request()
        ack = OrderAckFactory.cancelled("order-789", req, "user_cancel")
        assert ack.status == "cancelled"
        assert ack.reason == "user_cancel"

    def test_duplicate(self):
        req = _sample_request()
        ack = OrderAckFactory.duplicate("order-existing", req, "submitted")
        assert ack.order_id == "order-existing"
        assert ack.status == "submitted"
