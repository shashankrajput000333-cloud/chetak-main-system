"""Tests for OMS (Order Management System)."""
from __future__ import annotations

from decimal import Decimal

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.gateway import LocalOMSGateway
from src.oms.guards.risk_layer3 import RiskLayer3
from src.oms.guards.risk_pipeline_guard import RiskContextBuilder, RiskPipelineGuard
from src.oms.guards.slippage_monitor import SlippageMonitor

D = Decimal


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
        price=D("2456.75"),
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
            price=D("100"),
        )
        result = risk.check(order)
        assert not result.approved
        assert "max_value" in result.check_name

    def test_reject_daily_limit(self, sample_order):
        risk = RiskLayer3(max_daily_orders=2)
        result1 = risk.check(sample_order)
        assert result1.approved
        # Gateway increments _daily_count after all guards pass
        risk._daily_count += 1
        order2 = OrderRequest(
            strategy_id="s2",
            symbol="NSE:TEST2",
            side=OrderSide.BUY,
            quantity=5,
            price=D("100"),
        )
        result2 = risk.check(order2)
        assert result2.approved
        risk._daily_count += 1
        order3 = OrderRequest(
            strategy_id="s3",
            symbol="NSE:TEST3",
            side=OrderSide.BUY,
            quantity=5,
            price=D("100"),
        )
        result = risk.check(order3)
        assert not result.approved

    def test_reset_daily(self, sample_order):
        risk = RiskLayer3(max_daily_orders=1)
        result = risk.check(sample_order)
        assert result.approved
        risk._daily_count += 1
        risk.reset_daily()
        result = risk.check(sample_order)
        assert result.approved


class TestRiskPipelineGuard:
    def test_all_checks_pass(self, sample_order):
        guard = RiskPipelineGuard()
        from chetak_risk_common import RiskContext
        ctx = RiskContext(capital=2_000_000.0, max_capital_per_order_pct=5.0)
        result = guard.check(sample_order, context=ctx)
        assert result is None  # pass

    def test_position_concentration_rejects(self):
        guard = RiskPipelineGuard()
        # Order uses >5% of capital (100 * 10000 = 1M on capital of 2M = 50%)
        big_order = OrderRequest(
            strategy_id="s1",
            symbol="NSE:TEST",
            side=OrderSide.BUY,
            quantity=100,
            price=D("10000"),
        )
        from chetak_risk_common import RiskContext
        ctx = RiskContext(capital=2_000_000.0, max_capital_per_order_pct=5.0)
        result = guard.check(big_order, context=ctx)
        assert result is not None
        assert result.status == "rejected"
        assert "position_concentration" in result.reason

    def test_excludes_duplicate_and_max_value(self):
        guard = RiskPipelineGuard()
        # Only position_concentration should remain
        assert "duplicate_order" not in guard.check_names
        assert "max_order_value" not in guard.check_names
        assert "daily_order_limit" not in guard.check_names
        assert "position_concentration" in guard.check_names

    def test_context_builder(self):
        builder = RiskContextBuilder(capital=1_000_000.0, max_capital_per_order_pct=10.0)
        ctx = builder.build(daily_order_count=5, daily_pnl=-500.0)
        assert ctx.capital == 1_000_000.0
        assert ctx.daily_order_count == 5
        assert ctx.max_capital_per_order_pct == 10.0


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
