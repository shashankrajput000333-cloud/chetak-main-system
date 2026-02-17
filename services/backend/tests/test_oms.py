"""Tests for OMS (Order Management System)."""
from __future__ import annotations

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.gateway import LocalOMSGateway
from src.oms.guards.risk_layer3 import RiskLayer3
from src.oms.guards.slippage_monitor import SlippageMonitor


@pytest.fixture
def gateway():
    return LocalOMSGateway()


@pytest.fixture
def sample_order():
    return OrderRequest(
        strategy_id="strat-1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        price=2456.75,
        order_type=OrderType.MARKET,
    )


class TestOMSGateway:
    @pytest.mark.asyncio
    async def test_submit_order(self, gateway, sample_order):
        ack = await gateway.submit_order(sample_order)
        assert ack.status == "accepted"
        assert ack.order_id != ""
        assert gateway.total_orders == 1

    @pytest.mark.asyncio
    async def test_cancel_order(self, gateway, sample_order):
        ack = await gateway.submit_order(sample_order)
        cancel_ack = await gateway.cancel_order(ack.order_id)
        assert cancel_ack.status == "cancelled"

    @pytest.mark.asyncio
    async def test_cancel_unknown_order(self, gateway):
        ack = await gateway.cancel_order("nonexistent")
        assert ack.status == "rejected"

    @pytest.mark.asyncio
    async def test_get_open_orders(self, gateway, sample_order):
        await gateway.submit_order(sample_order)
        open_orders = gateway.get_open_orders("NSE:RELIANCE-EQ")
        assert len(open_orders) == 1


class TestRiskLayer3:
    def test_approve_valid_order(self, sample_order):
        risk = RiskLayer3()
        result = risk.check(sample_order)
        assert result.approved

    def test_reject_high_value(self):
        risk = RiskLayer3(max_order_value=1000)
        order = OrderRequest(
            strategy_id="s1",
            symbol="NSE:TEST",
            side=OrderSide.BUY,
            quantity=100,
            price=100.0,
        )
        result = risk.check(order)
        assert not result.approved
        assert "max_value" in result.check_name

    def test_reject_daily_limit(self, sample_order):
        risk = RiskLayer3(max_daily_orders=2)
        risk.check(sample_order)
        order2 = OrderRequest(
            strategy_id="s2",
            symbol="NSE:TEST2",
            side=OrderSide.BUY,
            quantity=5,
            price=100.0,
        )
        risk.check(order2)
        order3 = OrderRequest(
            strategy_id="s3",
            symbol="NSE:TEST3",
            side=OrderSide.BUY,
            quantity=5,
            price=100.0,
        )
        result = risk.check(order3)
        assert not result.approved

    def test_reset_daily(self, sample_order):
        risk = RiskLayer3(max_daily_orders=1)
        risk.check(sample_order)
        risk.reset_daily()
        result = risk.check(sample_order)
        assert result.approved


class TestSlippageMonitor:
    def test_record_fill(self):
        monitor = SlippageMonitor()
        record = monitor.record_fill("ord-1", expected=100.0, actual=100.5)
        assert record.slippage_bps == pytest.approx(50.0, abs=0.1)

    def test_avg_slippage(self):
        monitor = SlippageMonitor()
        monitor.record_fill("ord-1", expected=100.0, actual=100.5)
        monitor.record_fill("ord-2", expected=100.0, actual=100.0)
        assert monitor.avg_slippage_bps == pytest.approx(25.0, abs=0.1)
