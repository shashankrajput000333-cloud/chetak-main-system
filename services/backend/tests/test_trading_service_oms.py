"""Test TradingService manual order routing through OMS."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.services.impl.trading_service import TradingServiceImpl


def _make_svc(gateway=None, fill_repo=None):
    return TradingServiceImpl(
        order_repo=AsyncMock(),
        fill_repo=fill_repo or AsyncMock(),
        oms_gateway=gateway,
    )


@pytest.mark.asyncio
async def test_submit_manual_order_routes_through_gateway():
    ack = MagicMock(status="accepted", order_id="ord-123", reason=None)
    gw = MagicMock(submit_order=AsyncMock(return_value=ack))
    result = await _make_svc(gateway=gw).submit_manual_order(
        symbol="NSE:RELIANCE", side="buy", quantity=10,
        price=Decimal("2500.50"), order_type="MARKET", user_id="admin",
    )
    assert result["status"] == "accepted"
    assert result["order_id"] == "ord-123"
    gw.submit_order.assert_called_once()
    req = gw.submit_order.call_args[0][0]
    assert req.algo_id == "MANUAL_UI"
    assert req.strategy_id == "manual"


@pytest.mark.asyncio
async def test_submit_manual_order_rejected():
    ack = MagicMock(status="rejected", order_id="ord-456", reason="Kill switch active")
    gw = MagicMock(submit_order=AsyncMock(return_value=ack))
    result = await _make_svc(gateway=gw).submit_manual_order(
        symbol="NSE:TCS", side="buy", quantity=5,
        price=Decimal("3800"), order_type="MARKET", user_id="admin",
    )
    assert result["status"] == "rejected"
    assert "Kill switch" in result["reason"]


@pytest.mark.asyncio
async def test_submit_manual_order_no_gateway():
    result = await _make_svc(gateway=None).submit_manual_order(
        symbol="NSE:TCS", side="buy", quantity=5, price=Decimal("100"),
    )
    assert result["status"] == "rejected"
    assert "gateway" in result["reason"].lower()


@pytest.mark.asyncio
async def test_submit_manual_order_limit_type():
    ack = MagicMock(status="accepted", order_id="ord-789", reason=None)
    gw = MagicMock(submit_order=AsyncMock(return_value=ack))
    result = await _make_svc(gateway=gw).submit_manual_order(
        symbol="NSE:INFY", side="sell", quantity=5,
        price=Decimal("1500"), order_type="LIMIT", user_id="admin",
    )
    assert result["status"] == "accepted"
    req = gw.submit_order.call_args[0][0]
    assert req.order_type.value == "LIMIT"


@pytest.mark.asyncio
async def test_submit_manual_order_sell_side():
    ack = MagicMock(status="accepted", order_id="ord-sell", reason=None)
    gw = MagicMock(submit_order=AsyncMock(return_value=ack))
    await _make_svc(gateway=gw).submit_manual_order(
        symbol="NSE:TCS", side="sell", quantity=5,
        price=Decimal("3800"), order_type="MARKET",
    )
    req = gw.submit_order.call_args[0][0]
    assert req.side.value == "sell"


@pytest.mark.asyncio
async def test_close_position_sell_counter_order():
    fill = MagicMock(symbol="NSE:RELIANCE", side="buy", quantity=10)
    fill_repo = AsyncMock(list_recent=AsyncMock(return_value=[fill]))
    ack = MagicMock(status="accepted", order_id="close-1", reason=None)
    gw = MagicMock(submit_order=AsyncMock(return_value=ack))
    result = await _make_svc(gateway=gw, fill_repo=fill_repo).close_position(
        symbol="NSE:RELIANCE", user_id="admin",
    )
    assert result["status"] == "accepted"
    req = gw.submit_order.call_args[0][0]
    # Counter-order should be SELL for long position
    assert req.side.value == "sell"
    assert req.quantity == 10


@pytest.mark.asyncio
async def test_close_position_buy_counter_order_for_short():
    fill = MagicMock(symbol="NSE:RELIANCE", side="sell", quantity=5)
    fill_repo = AsyncMock(list_recent=AsyncMock(return_value=[fill]))
    ack = MagicMock(status="accepted", order_id="close-2", reason=None)
    gw = MagicMock(submit_order=AsyncMock(return_value=ack))
    result = await _make_svc(gateway=gw, fill_repo=fill_repo).close_position(
        symbol="NSE:RELIANCE", user_id="admin",
    )
    assert result["status"] == "accepted"
    req = gw.submit_order.call_args[0][0]
    # Counter-order should be BUY for short position
    assert req.side.value == "buy"
    assert req.quantity == 5


@pytest.mark.asyncio
async def test_close_position_no_position():
    fill_repo = AsyncMock(list_recent=AsyncMock(return_value=[]))
    result = await _make_svc(fill_repo=fill_repo).close_position(symbol="NSE:RELIANCE")
    assert result["status"] == "rejected"
    assert "No open position" in result["reason"]


@pytest.mark.asyncio
async def test_close_position_net_zero():
    fills = [
        MagicMock(symbol="NSE:RELIANCE", side="buy", quantity=10),
        MagicMock(symbol="NSE:RELIANCE", side="sell", quantity=10),
    ]
    fill_repo = AsyncMock(list_recent=AsyncMock(return_value=fills))
    result = await _make_svc(fill_repo=fill_repo).close_position(symbol="NSE:RELIANCE")
    assert result["status"] == "rejected"
    assert "No open position" in result["reason"]


@pytest.mark.asyncio
async def test_run_reconciliation_delegates():
    report = MagicMock(
        total_discrepancies=0, has_critical=False,
        brokers_checked=["fyers"], duration_ms=50,
        position_discrepancies=[], order_discrepancies=[],
    )
    gw = MagicMock(run_reconciliation=AsyncMock(return_value=report))
    result = await _make_svc(gateway=gw).run_reconciliation()
    assert result["total_discrepancies"] == 0
    gw.run_reconciliation.assert_called_once()


@pytest.mark.asyncio
async def test_run_reconciliation_no_gateway():
    result = await _make_svc(gateway=None).run_reconciliation()
    assert result["total_discrepancies"] == 0
    assert result["brokers_checked"] == []


@pytest.mark.asyncio
async def test_run_reconciliation_with_discrepancies():
    pos_disc = MagicMock(
        discrepancy_type=MagicMock(value="position_mismatch"),
        severity=MagicMock(value="warning"),
        symbol="NSE:RELIANCE",
        broker="fyers",
        message="Qty mismatch: OMS=10, broker=8",
    )
    ord_disc = MagicMock(
        discrepancy_type=MagicMock(value="order_state_mismatch"),
        severity=MagicMock(value="critical"),
        symbol="NSE:TCS",
        broker="fyers",
        message="Status mismatch",
    )
    report = MagicMock(
        total_discrepancies=2, has_critical=True,
        brokers_checked=["fyers"], duration_ms=120,
        position_discrepancies=[pos_disc], order_discrepancies=[ord_disc],
    )
    gw = MagicMock(run_reconciliation=AsyncMock(return_value=report))
    result = await _make_svc(gateway=gw).run_reconciliation()
    assert result["total_discrepancies"] == 2
    assert result["has_critical"] is True
    assert len(result["position_discrepancies"]) == 1
    assert result["position_discrepancies"][0]["type"] == "position_mismatch"
    assert len(result["order_discrepancies"]) == 1
    assert result["order_discrepancies"][0]["severity"] == "critical"
