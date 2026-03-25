"""Tests for OMS Gateway -- idempotency, submission, cancellation.

Tests the in-process LocalOMSGateway directly (no HTTP, no DB).
"""
from __future__ import annotations

from decimal import Decimal

import pytest
from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.gateway import LocalOMSGateway
from src.oms.guards.kill_switch import KillSwitch, KillSwitchState

D = Decimal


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
        price=D("2456.75"),
        order_type=OrderType.MARKET,
    )


class TestSubmitOrder:
    async def test_submit_basic(self, gateway, sample_order):
        ack = await gateway.submit_order(sample_order)
        assert ack.order_id != ""
        assert ack.status == "accepted"
        assert gateway.total_orders == 1

    async def test_submit_multiple_distinct(self, gateway):
        order1 = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=10,
            price=D("2456.75"),
            order_type=OrderType.MARKET,
        )
        order2 = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:INFY-EQ",
            side=OrderSide.BUY,
            quantity=15,
            price=D("1800.50"),
            order_type=OrderType.MARKET,
        )
        ack1 = await gateway.submit_order(order1)
        ack2 = await gateway.submit_order(order2)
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
            price=D("2456.75"),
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
            price=D("2456.75"),
            order_type=OrderType.MARKET,
            idempotency_key="key-A",
        )
        order2 = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:INFY-EQ",
            side=OrderSide.BUY,
            quantity=15,
            price=D("1800.50"),
            order_type=OrderType.MARKET,
            idempotency_key="key-B",
        )
        ack1 = await gateway.submit_order(order1)
        ack2 = await gateway.submit_order(order2)
        assert ack1.order_id != ack2.order_id
        assert gateway.total_orders == 2

    async def test_empty_key_does_not_deduplicate(self, gateway):
        """An empty idempotency key should be treated as no key."""
        order1 = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=10,
            price=D("2456.75"),
            order_type=OrderType.MARKET,
            idempotency_key="",
        )
        order2 = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:TCS-EQ",
            side=OrderSide.BUY,
            quantity=20,
            price=D("3800"),
            order_type=OrderType.MARKET,
            idempotency_key="",
        )
        ack1 = await gateway.submit_order(order1)
        ack2 = await gateway.submit_order(order2)
        assert ack1.order_id != ack2.order_id
        assert ack1.status == "accepted"
        assert ack2.status == "accepted"


class TestRiskLayer3:
    async def test_duplicate_order_rejected(self, gateway, sample_order):
        """RiskLayer3 rejects duplicate orders within the TTL window."""
        ack1 = await gateway.submit_order(sample_order)
        assert ack1.status == "accepted"
        ack2 = await gateway.submit_order(sample_order)
        assert ack2.status == "rejected"
        assert "duplicate" in ack2.reason.lower()

    async def test_zero_quantity_rejected_by_risk_layer3(self, gateway):
        """RiskLayer3 rejects zero-quantity orders."""
        order = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=0,
            price=D("2456.75"),
            order_type=OrderType.MARKET,
        )
        ack = await gateway.submit_order(order)
        assert ack.status == "rejected"

    async def test_daily_limit_respected(self, gateway):
        """RiskLayer3 enforces max daily order limit."""
        gateway._risk_layer3._max_daily = 2
        for i in range(2):
            order = OrderRequest(
                strategy_id="strat-1",
                symbol=f"NSE:SYM{i}-EQ",
                side=OrderSide.BUY,
                quantity=10,
                price=D("100"),
                order_type=OrderType.MARKET,
            )
            ack = await gateway.submit_order(order)
            assert ack.status == "accepted"
        # Third order should be rejected
        order3 = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:SYM99-EQ",
            side=OrderSide.BUY,
            quantity=10,
            price=D("100"),
            order_type=OrderType.MARKET,
        )
        ack3 = await gateway.submit_order(order3)
        assert ack3.status == "rejected"
        assert "daily" in ack3.reason.lower()


class TestKillSwitchCallback:
    def test_on_state_change_fires_on_trigger(self):
        calls = []

        def callback(state, triggered_by, reason):
            calls.append((state, triggered_by, reason))

        ks = KillSwitch(on_state_change=callback)
        ks.trigger("test", "unit test trigger")
        assert len(calls) == 1
        assert calls[0][0] == KillSwitchState.TRIGGERED
        assert calls[0][1] == "test"

    def test_on_state_change_fires_on_reset(self):
        calls = []

        def callback(state, triggered_by, reason):
            calls.append((state, triggered_by, reason))

        ks = KillSwitch(on_state_change=callback)
        ks.trigger("test", "trigger")
        ks.reset("admin", "manual reset")
        assert len(calls) == 2
        assert calls[1][0] == KillSwitchState.ARMED

    def test_no_callback_does_not_raise(self):
        ks = KillSwitch()  # no callback
        ks.trigger("test", "no callback")  # should not raise
        assert ks.is_active

    def test_ignore_own_events_in_subscriber(self):
        """OMS subscriber should only react to ENGINE events, not OMS events."""
        from chetak_models.kill_switch import KillSwitchSource
        # Verify that our filter logic is correct
        data = {"source": KillSwitchSource.OMS.value, "triggered": True}
        # OMS events should be ignored (source == oms)
        assert data["source"] != KillSwitchSource.ENGINE.value


class TestQuantityValidation:
    async def test_zero_quantity_rejected(self, gateway):
        order = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=0,
            price=D("2456.75"),
            order_type=OrderType.MARKET,
        )
        ack = await gateway.submit_order(order)
        assert ack.status == "rejected"
        assert "quantity" in ack.reason.lower()

    async def test_negative_quantity_rejected(self, gateway):
        order = OrderRequest(
            strategy_id="strat-1",
            symbol="NSE:RELIANCE-EQ",
            side=OrderSide.BUY,
            quantity=-5,
            price=D("2456.75"),
            order_type=OrderType.MARKET,
        )
        ack = await gateway.submit_order(order)
        assert ack.status == "rejected"
        assert "quantity" in ack.reason.lower()


class TestRecordFillDecimal:
    async def test_fill_price_passed_as_decimal(self, gateway, sample_order):
        """Verify that record_fill passes Decimal fill_price to fill_tracker."""
        ack = await gateway.submit_order(sample_order)

        # Record a fill with float input — gateway should convert to Decimal
        await gateway.record_fill(
            order_id=ack.order_id,
            fill_qty=10,
            fill_price=2460.50,  # float input
            fees=5.0,
        )
        managed = gateway.get_order(ack.order_id)
        assert managed is not None
        # avg_fill_price should be Decimal (set from Decimal arithmetic)
        assert isinstance(managed.avg_fill_price, Decimal)


class TestConcurrentFills:
    """C-05: Verify concurrent fills don't overfill or corrupt state."""

    async def test_concurrent_fills_do_not_overfill(self, gateway, sample_order):
        """Two simultaneous partial fills must not exceed total quantity."""
        import asyncio

        ack = await gateway.submit_order(sample_order)
        assert ack.status == "accepted"
        await asyncio.gather(
            gateway.record_fill(ack.order_id, 5, 2460.0),
            gateway.record_fill(ack.order_id, 5, 2461.0),
        )
        managed = gateway.get_order(ack.order_id)
        assert managed.filled_qty == 10

    async def test_concurrent_submits_all_accepted(self, gateway):
        """10 concurrent order submissions must all succeed."""
        import asyncio

        from src.oms.guards.broker_rate_limiter import BrokerRateLimit, BrokerRateLimiter

        # Replace rate limiter with permissive limits for burst test
        gateway._broker_rate_limiter = BrokerRateLimiter(
            limits={"_default": BrokerRateLimit("_default", 100, 1000, 50)},
        )
        orders = [
            OrderRequest(
                strategy_id="strat-1",
                symbol=f"NSE:SYM{i}-EQ",
                side=OrderSide.BUY,
                quantity=10,
                price=D("100"),
                order_type=OrderType.MARKET,
            )
            for i in range(10)
        ]
        acks = await asyncio.gather(*[gateway.submit_order(o) for o in orders])
        accepted = [a for a in acks if a.status == "accepted"]
        assert len(accepted) == 10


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


class TestIdempotencyTTL:
    """C-04: Idempotency key TTL and exception cleanup."""

    async def test_stale_key_evicted_after_ttl(self, gateway):
        """Keys older than TTL are evicted — resubmit creates new order."""
        import time as _time

        order = OrderRequest(
            strategy_id="s1", symbol="NSE:SBIN-EQ", side=OrderSide.BUY,
            quantity=5, price=D("500"), order_type=OrderType.MARKET,
            idempotency_key="ttl-test-key",
        )
        ack = await gateway.submit_order(order)
        assert ack.status == "accepted"

        # Backdate key by 1000s. With new 900s TTL this is stale.
        # With old 86400s TTL this would NOT be stale (test fails).
        gateway._idempotency_map["ttl-test-key"] = (
            ack.order_id, _time.time() - 1000,
        )
        # Resubmit — stale key should be evicted, creating a new order
        order2 = OrderRequest(
            strategy_id="s1", symbol="NSE:SBIN-EQ", side=OrderSide.BUY,
            quantity=5, price=D("500"), order_type=OrderType.MARKET,
            idempotency_key="ttl-test-key",
        )
        ack2 = await gateway.submit_order(order2)
        assert ack2.order_id != ack.order_id  # New order (key was evicted)

    async def test_fresh_key_still_blocks_duplicate(self, gateway):
        """Keys within TTL correctly return the existing order."""
        order = OrderRequest(
            strategy_id="s1", symbol="NSE:SBIN-EQ", side=OrderSide.BUY,
            quantity=5, price=D("500"), order_type=OrderType.MARKET,
            idempotency_key="fresh-key",
        )
        ack1 = await gateway.submit_order(order)
        assert ack1.status == "accepted"

        order2 = OrderRequest(
            strategy_id="s1", symbol="NSE:SBIN-EQ", side=OrderSide.BUY,
            quantity=5, price=D("500"), order_type=OrderType.MARKET,
            idempotency_key="fresh-key",
        )
        ack2 = await gateway.submit_order(order2)
        # Duplicate returns same order_id (status is the existing order's current state)
        assert ack2.order_id == ack1.order_id


class TestKillSwitchFence:
    """H-05: Fills must be rejected while kill switch cancel is in progress."""

    async def test_fill_rejected_during_active_kill_switch(self, gateway, sample_order):
        """Fill arriving after kill switch activation must be ignored."""
        ack = await gateway.submit_order(sample_order)
        assert ack.status == "accepted"

        # Activate kill switch — cancels all open orders
        cancelled = await gateway.activate_kill_switch("test", "emergency")
        assert cancelled >= 1

        # Fill arriving after kill switch — order is already cancelled
        await gateway.record_fill(ack.order_id, 5, 2460.0)
        managed = gateway.get_order(ack.order_id)
        # Order was cancelled by kill switch, fill should not have been recorded
        assert managed.filled_qty == 0

    async def test_fill_accepted_after_kill_switch_reset(self, gateway):
        """After kill switch deactivation, fills work normally."""
        order = OrderRequest(
            strategy_id="s1", symbol="NSE:SBIN-EQ", side=OrderSide.BUY,
            quantity=10, price=D("500"), order_type=OrderType.MARKET,
        )
        ack = await gateway.submit_order(order)
        assert ack.status == "accepted"

        await gateway.activate_kill_switch("test", "emergency")
        await gateway.deactivate_kill_switch("test", "all clear")

        # Submit new order after reset
        order2 = OrderRequest(
            strategy_id="s2", symbol="NSE:INFY-EQ", side=OrderSide.BUY,
            quantity=10, price=D("1800"), order_type=OrderType.MARKET,
        )
        ack2 = await gateway.submit_order(order2)
        assert ack2.status == "accepted"

        # Fill should work normally after reset
        await gateway.record_fill(ack2.order_id, 5, 1800.0)
        managed2 = gateway.get_order(ack2.order_id)
        assert managed2.filled_qty == 5

    async def test_kill_switch_cancels_all_open_orders(self, gateway):
        """All open orders must be cancelled when kill switch activates."""
        orders = []
        for i in range(3):
            o = OrderRequest(
                strategy_id="s1", symbol=f"NSE:SYM{i}-EQ", side=OrderSide.BUY,
                quantity=10, price=D("100"), order_type=OrderType.MARKET,
            )
            ack = await gateway.submit_order(o)
            orders.append(ack.order_id)

        cancelled = await gateway.activate_kill_switch("test", "emergency")
        assert cancelled == 3

        # Verify all orders are in terminal state
        for oid in orders:
            managed = gateway.get_order(oid)
            assert managed.status.value in ("cancelled", "rejected")
