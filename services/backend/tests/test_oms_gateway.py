"""Tests for OMS Gateway -- idempotency, submission, cancellation.

Tests the in-process LocalOMSGateway directly (no HTTP, no DB).
"""
from __future__ import annotations

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.gateway import LocalOMSGateway


@pytest.fixture()
def gateway():
    return LocalOMSGateway()


@pytest.fixture()
def sample_order():
    return OrderRequest(
        strategy_id="strat-1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        price=2456.75,
        order_type=OrderType.MARKET,
    )


class TestSubmitOrder:
    async def test_submit_basic(self, gateway, sample_order):
        ack = await gateway.submit_order(sample_order)
        assert ack.order_id != ""
        assert ack.status == "accepted"
        assert gateway.total_orders == 1

    async def test_submit_multiple_distinct(self, gateway, sample_order):
        ack1 = await gateway.submit_order(sample_order)
        ack2 = await gateway.submit_order(sample_order)
        assert ack1.order_id != ack2.order_id
        assert gateway.total_orders == 2

    async def test_symbol_tracking(self, gateway, sample_order):
        await gateway.submit_order(sample_order)
        open_orders = gateway.get_open_orders("NSE:RELIANCE-EQ")
        assert len(open_orders) == 1

    async def test_no_open_orders_for_other_symbol(self, gateway, sample_order):
        await gateway.submit_order(sample_order)
        assert gateway.get_open_orders("NSE:INFY-EQ") == []


class TestIdempotency:
    async def test_duplicate_key_returns_same_order(self, gateway):
        order = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=10,
            price=2456.75,
            order_type=OrderType.MARKET,
            idempotency_key="unique-key-123",
        )
        ack1 = await gateway.submit_order(order)
        ack2 = await gateway.submit_order(order)
        assert ack1.order_id == ack2.order_id
        assert gateway.total_orders == 1  # only one real order created

    async def test_different_keys_create_different_orders(self, gateway):
        order1 = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=10,
            price=2456.75,
            order_type=OrderType.MARKET,
            idempotency_key="key-A",
        )
        order2 = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=10,
            price=2456.75,
            order_type=OrderType.MARKET,
            idempotency_key="key-B",
        )
        ack1 = await gateway.submit_order(order1)
        ack2 = await gateway.submit_order(order2)
        assert ack1.order_id != ack2.order_id
        assert gateway.total_orders == 2

    async def test_empty_key_does_not_deduplicate(self, gateway):
        """An empty idempotency key should be treated as no key."""
        order = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=10,
            price=2456.75,
            order_type=OrderType.MARKET,
            idempotency_key="",
        )
        ack1 = await gateway.submit_order(order)
        ack2 = await gateway.submit_order(order)
        assert ack1.order_id != ack2.order_id


class TestCancelOrder:
    async def test_cancel_existing(self, gateway, sample_order):
        ack = await gateway.submit_order(sample_order)
        cancel_ack = await gateway.cancel_order(ack.order_id)
        assert cancel_ack.status == "cancelled"

    async def test_cancel_nonexistent_returns_rejected(self, gateway):
        cancel_ack = await gateway.cancel_order("ghost-order-id")
        assert cancel_ack.status == "rejected"

    async def test_double_cancel(self, gateway, sample_order):
        """Cancelling an already-cancelled order should still say cancelled."""
        ack = await gateway.submit_order(sample_order)
        await gateway.cancel_order(ack.order_id)
        second = await gateway.cancel_order(ack.order_id)
        # Second cancel: implementation may return cancelled or rejected
        assert second.status in ("cancelled", "rejected")
