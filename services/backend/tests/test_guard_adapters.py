"""Tests for OrderGuard adapter wrappers.

Validates that each of the 10 adapters correctly translates the underlying
guard interface to the unified ``OrderGuard`` protocol.
"""
from __future__ import annotations

import time
from collections import OrderedDict
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from chetak_models.enums import OrderSide, OrderType, ProductType
from chetak_models.order import OrderRequest

from src.oms.guards.adapters import (
    AlgoIdAdapter,
    BrokerRateLimitAdapter,
    DailyLossAdapter,
    IdempotencyAdapter,
    KillSwitchAdapter,
    MarginAdapter,
    QuantityAdapter,
    RiskLayer3Adapter,
    RiskPipelineAdapter,
    WashTradeAdapter,
)
from src.oms.guards.protocol import GuardContext, OrderGuard
from src.oms.models import ManagedOrder, OrderAckFactory, OrderStatus


# Helpers
def _make_request(**overrides) -> OrderRequest:
    defaults = dict(
        strategy_id="strat_1",
        symbol="NSE:RELIANCE",
        side=OrderSide.BUY,
        quantity=10,
        price=Decimal("2500.00"),
        order_type=OrderType.LIMIT,
        algo_id="ALGO_001",
        idempotency_key="idem-001",
        broker_id="fyers",
        product_type=ProductType.MIS,
    )
    defaults.update(overrides)
    return OrderRequest(**defaults)


def _make_ctx(**overrides) -> GuardContext:
    return GuardContext(**overrides)

# Protocol conformance
class TestProtocolConformance:
    """Verify all 10 adapters satisfy the OrderGuard protocol."""

    def test_kill_switch_is_order_guard(self) -> None:
        assert isinstance(KillSwitchAdapter(MagicMock()), OrderGuard)

    def test_algo_id_is_order_guard(self) -> None:
        assert isinstance(AlgoIdAdapter(None), OrderGuard)

    def test_idempotency_is_order_guard(self) -> None:
        assert isinstance(IdempotencyAdapter(), OrderGuard)

    def test_risk_layer3_is_order_guard(self) -> None:
        assert isinstance(RiskLayer3Adapter(MagicMock()), OrderGuard)

    def test_risk_pipeline_is_order_guard(self) -> None:
        assert isinstance(RiskPipelineAdapter(MagicMock()), OrderGuard)

    def test_quantity_is_order_guard(self) -> None:
        assert isinstance(QuantityAdapter(), OrderGuard)

    def test_wash_trade_is_order_guard(self) -> None:
        assert isinstance(WashTradeAdapter(), OrderGuard)

    def test_broker_rate_limit_is_order_guard(self) -> None:
        assert isinstance(BrokerRateLimitAdapter(MagicMock()), OrderGuard)

    def test_daily_loss_is_order_guard(self) -> None:
        assert isinstance(DailyLossAdapter(MagicMock()), OrderGuard)

    def test_margin_is_order_guard(self) -> None:
        assert isinstance(MarginAdapter(), OrderGuard)


class TestKillSwitchAdapter:
    @pytest.mark.asyncio
    async def test_pass_when_armed(self) -> None:
        ks = MagicMock()
        ks.check_order_allowed.return_value = (True, "")
        result = await KillSwitchAdapter(ks).check(_make_request(), _make_ctx())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_when_triggered(self) -> None:
        ks = MagicMock()
        ks.check_order_allowed.return_value = (False, "Kill switch active")
        result = await KillSwitchAdapter(ks).check(_make_request(), _make_ctx())
        assert result is not None
        assert result.status == "rejected"
        assert "Kill switch" in result.reason

    def test_priority_is_1(self) -> None:
        assert KillSwitchAdapter(MagicMock()).priority == 1

    def test_name(self) -> None:
        assert KillSwitchAdapter(MagicMock()).name == "kill_switch"


class TestAlgoIdAdapter:
    @pytest.mark.asyncio
    async def test_pass_when_valid(self) -> None:
        v = AsyncMock()
        v.validate.return_value = (True, "")
        result = await AlgoIdAdapter(v).check(_make_request(), _make_ctx())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_when_invalid(self) -> None:
        v = AsyncMock()
        v.validate.return_value = (False, "algo_id not approved: BAD")
        result = await AlgoIdAdapter(v).check(_make_request(algo_id="BAD"), _make_ctx())
        assert result is not None
        assert result.status == "rejected"

    @pytest.mark.asyncio
    async def test_pass_when_no_validator(self) -> None:
        result = await AlgoIdAdapter(None).check(_make_request(), _make_ctx())
        assert result is None

    def test_priority_is_5(self) -> None:
        assert AlgoIdAdapter(None).priority == 5

class TestIdempotencyAdapter:
    @pytest.mark.asyncio
    async def test_pass_no_duplicate(self) -> None:
        ctx = _make_ctx(idempotency_map=OrderedDict())
        result = await IdempotencyAdapter().check(_make_request(), ctx)
        assert result is None

    @pytest.mark.asyncio
    async def test_detect_duplicate(self) -> None:
        idem_map = OrderedDict()
        idem_map["idem-001"] = ("order-123", time.time())
        managed = ManagedOrder(
            order_id="order-123",
            request=_make_request(),
            status=OrderStatus.SUBMITTED,
        )
        ctx = _make_ctx(idempotency_map=idem_map, orders={"order-123": managed})
        result = await IdempotencyAdapter().check(_make_request(), ctx)
        assert result is not None
        assert result.status == "submitted"

    @pytest.mark.asyncio
    async def test_evicts_stale_keys(self) -> None:
        idem_map = OrderedDict()
        idem_map["old-key"] = ("order-old", time.time() - 2000)
        idem_map["idem-001"] = ("order-123", time.time())
        managed = ManagedOrder(
            order_id="order-123",
            request=_make_request(),
            status=OrderStatus.NEW,
        )
        ctx = _make_ctx(idempotency_map=idem_map, orders={"order-123": managed})
        result = await IdempotencyAdapter().check(_make_request(), ctx)
        assert "old-key" not in ctx.idempotency_map
        assert result is not None

    def test_priority_is_10(self) -> None:
        assert IdempotencyAdapter().priority == 10


class TestRiskLayer3Adapter:
    @pytest.mark.asyncio
    async def test_pass_when_approved(self) -> None:
        rl3 = MagicMock()
        rl3.check.return_value = MagicMock(approved=True)
        result = await RiskLayer3Adapter(rl3).check(_make_request(), _make_ctx())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_when_not_approved(self) -> None:
        rl3 = MagicMock()
        rl3.check.return_value = MagicMock(approved=False, reason="Daily limit reached")
        result = await RiskLayer3Adapter(rl3).check(_make_request(), _make_ctx())
        assert result is not None
        assert result.status == "rejected"
        assert "risk_layer3" in result.reason

    def test_priority_is_20(self) -> None:
        assert RiskLayer3Adapter(MagicMock()).priority == 20


class TestRiskPipelineAdapter:
    @pytest.mark.asyncio
    async def test_pass_when_none(self) -> None:
        rp = MagicMock()
        rp.check.return_value = None
        result = await RiskPipelineAdapter(rp).check(_make_request(), _make_ctx())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_when_ack_returned(self) -> None:
        ack = OrderAckFactory.rejected(_make_request(), "concentration limit")
        rp = MagicMock()
        rp.check.return_value = ack
        result = await RiskPipelineAdapter(rp).check(_make_request(), _make_ctx())
        assert result is not None
        assert result.status == "rejected"

    def test_priority_is_25(self) -> None:
        assert RiskPipelineAdapter(MagicMock()).priority == 25


class TestQuantityAdapter:
    @pytest.mark.asyncio
    async def test_pass_positive(self) -> None:
        result = await QuantityAdapter().check(_make_request(quantity=10), _make_ctx())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_zero(self) -> None:
        result = await QuantityAdapter().check(_make_request(quantity=0), _make_ctx())
        assert result is not None
        assert result.status == "rejected"
        assert "quantity" in result.reason

    @pytest.mark.asyncio
    async def test_reject_negative(self) -> None:
        result = await QuantityAdapter().check(_make_request(quantity=-5), _make_ctx())
        assert result is not None
        assert result.status == "rejected"

    def test_priority_is_30(self) -> None:
        assert QuantityAdapter().priority == 30

class TestWashTradeAdapter:
    @pytest.mark.asyncio
    async def test_pass_market_order(self) -> None:
        result = await WashTradeAdapter().check(
            _make_request(order_type=OrderType.MARKET), _make_ctx()
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_pass_no_crossing(self) -> None:
        existing_req = _make_request(
            strategy_id="strat_2", side=OrderSide.SELL, price=Decimal("2600.00")
        )
        managed = ManagedOrder(
            order_id="order-999", request=existing_req, status=OrderStatus.SUBMITTED,
        )
        ctx = _make_ctx(
            orders={"order-999": managed},
            symbol_orders={"NSE:RELIANCE": ["order-999"]},
        )
        result = await WashTradeAdapter().check(
            _make_request(side=OrderSide.BUY, price=Decimal("2500.00")), ctx
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_buy_crosses_sell(self) -> None:
        existing_req = _make_request(
            strategy_id="strat_2", side=OrderSide.SELL, price=Decimal("2500.00")
        )
        managed = ManagedOrder(
            order_id="order-999", request=existing_req, status=OrderStatus.SUBMITTED,
        )
        ctx = _make_ctx(
            orders={"order-999": managed},
            symbol_orders={"NSE:RELIANCE": ["order-999"]},
        )
        result = await WashTradeAdapter().check(
            _make_request(side=OrderSide.BUY, price=Decimal("2600.00")), ctx
        )
        assert result is not None
        assert result.status == "rejected"
        assert "Wash trade" in result.reason

    @pytest.mark.asyncio
    async def test_skip_same_strategy(self) -> None:
        existing_req = _make_request(
            strategy_id="strat_1", side=OrderSide.SELL, price=Decimal("2500.00")
        )
        managed = ManagedOrder(
            order_id="order-999", request=existing_req, status=OrderStatus.SUBMITTED,
        )
        ctx = _make_ctx(
            orders={"order-999": managed},
            symbol_orders={"NSE:RELIANCE": ["order-999"]},
        )
        result = await WashTradeAdapter().check(
            _make_request(strategy_id="strat_1", side=OrderSide.BUY, price=Decimal("2600.00")),
            ctx,
        )
        assert result is None

    def test_priority_is_35(self) -> None:
        assert WashTradeAdapter().priority == 35

class TestBrokerRateLimitAdapter:
    @pytest.mark.asyncio
    async def test_pass(self) -> None:
        limiter = MagicMock()
        limiter.check.return_value = None
        result = await BrokerRateLimitAdapter(limiter).check(_make_request(), _make_ctx())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject(self) -> None:
        ack = OrderAckFactory.rejected(_make_request(), "rate limited")
        limiter = MagicMock()
        limiter.check.return_value = ack
        result = await BrokerRateLimitAdapter(limiter).check(_make_request(), _make_ctx())
        assert result is not None
        assert result.status == "rejected"

    def test_priority_is_40(self) -> None:
        assert BrokerRateLimitAdapter(MagicMock()).priority == 40


class TestDailyLossAdapter:
    @pytest.mark.asyncio
    async def test_pass_no_redis(self) -> None:
        guard = AsyncMock()
        result = await DailyLossAdapter(guard).check(_make_request(), _make_ctx(redis_manager=None))
        assert result is None
        guard.check.assert_not_called()

    @pytest.mark.asyncio
    async def test_pass_when_guard_returns_none(self) -> None:
        guard = AsyncMock()
        guard.check.return_value = None
        redis_mgr = MagicMock()
        result = await DailyLossAdapter(guard).check(_make_request(), _make_ctx(redis_manager=redis_mgr))
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_when_guard_returns_ack(self) -> None:
        ack = OrderAckFactory.rejected(_make_request(), "daily loss exceeded")
        guard = AsyncMock()
        guard.check.return_value = ack
        redis_mgr = MagicMock()
        result = await DailyLossAdapter(guard).check(_make_request(), _make_ctx(redis_manager=redis_mgr))
        assert result is not None
        assert result.status == "rejected"

    def test_priority_is_45(self) -> None:
        assert DailyLossAdapter(MagicMock()).priority == 45


class TestMarginAdapter:
    @pytest.mark.asyncio
    async def test_pass_no_simulator(self) -> None:
        result = await MarginAdapter(None).check(_make_request(), _make_ctx(margin_simulator=None))
        assert result is None

    @pytest.mark.asyncio
    async def test_pass_within_limits(self) -> None:
        sim = AsyncMock()
        sim.simulate_trade.return_value = MagicMock(
            net_delta=100.0, margin_span=Decimal("50000")
        )
        sim.max_portfolio_delta = 10000.0
        sim.max_margin = Decimal("2000000")
        result = await MarginAdapter(sim).check(_make_request(), _make_ctx())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_excessive_delta(self) -> None:
        sim = AsyncMock()
        sim.simulate_trade.return_value = MagicMock(
            net_delta=15000.0, margin_span=Decimal("50000")
        )
        sim.max_portfolio_delta = 10000.0
        sim.max_margin = Decimal("2000000")
        result = await MarginAdapter(sim).check(_make_request(), _make_ctx())
        assert result is not None
        assert result.status == "rejected"
        assert "Delta" in result.reason

    @pytest.mark.asyncio
    async def test_reject_insufficient_margin(self) -> None:
        sim = AsyncMock()
        sim.simulate_trade.return_value = MagicMock(
            net_delta=100.0, margin_span=Decimal("3000000")
        )
        sim.max_portfolio_delta = 10000.0
        sim.max_margin = Decimal("2000000")
        result = await MarginAdapter(sim).check(_make_request(), _make_ctx())
        assert result is not None
        assert result.status == "rejected"
        assert "margin" in result.reason.lower()

    @pytest.mark.asyncio
    async def test_reject_on_exception(self) -> None:
        sim = AsyncMock()
        sim.simulate_trade.side_effect = RuntimeError("boom")
        sim.max_portfolio_delta = 10000.0
        sim.max_margin = Decimal("2000000")
        result = await MarginAdapter(sim).check(_make_request(), _make_ctx())
        assert result is not None
        assert result.status == "rejected"
        assert "Margin simulation error" in result.reason

    @pytest.mark.asyncio
    async def test_uses_ctx_simulator_as_fallback(self) -> None:
        sim = AsyncMock()
        sim.simulate_trade.return_value = MagicMock(
            net_delta=100.0, margin_span=Decimal("50000")
        )
        sim.max_portfolio_delta = 10000.0
        sim.max_margin = Decimal("2000000")
        result = await MarginAdapter(None).check(_make_request(), _make_ctx(margin_simulator=sim))
        assert result is None
        sim.simulate_trade.assert_called_once()

    def test_priority_is_50(self) -> None:
        assert MarginAdapter().priority == 50
