"""Tests for built-in risk checks (DuplicateOrderCheck, LotSizeCheck, CircuitLimitCheck)."""
from __future__ import annotations

import time

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest
from chetak_risk_common.checks import (
    CircuitLimitCheck,
    DuplicateOrderCheck,
    LotSizeCheck,
)
from chetak_risk_common.registry import RiskContext


def _make_order(
    symbol: str = "RELIANCE",
    side: OrderSide = OrderSide.BUY,
    quantity: int = 100,
    strategy_id: str = "strat_1",
) -> OrderRequest:
    return OrderRequest(
        strategy_id=strategy_id,
        symbol=symbol,
        side=side,
        quantity=quantity,
        price=1500,
        order_type=OrderType.MARKET,
    )


# ── DuplicateOrderCheck ───────────────────────────────────────────────


class TestDuplicateOrderCheckDefault:
    """Default config: key = symbol:side:quantity (backward-compatible)."""

    def test_first_order_passes(self) -> None:
        check = DuplicateOrderCheck(window_sec=1.0)
        result = check.check(_make_order(), RiskContext())
        assert result.approved

    def test_duplicate_rejected(self) -> None:
        check = DuplicateOrderCheck(window_sec=10.0)
        check.check(_make_order(), RiskContext())
        result = check.check(_make_order(), RiskContext())
        assert not result.approved
        assert "Duplicate" in (result.reason or "")

    def test_different_qty_passes(self) -> None:
        check = DuplicateOrderCheck(window_sec=10.0)
        check.check(_make_order(quantity=100), RiskContext())
        result = check.check(_make_order(quantity=200), RiskContext())
        assert result.approved

    def test_different_symbol_passes(self) -> None:
        check = DuplicateOrderCheck(window_sec=10.0)
        check.check(_make_order(symbol="RELIANCE"), RiskContext())
        result = check.check(_make_order(symbol="TCS"), RiskContext())
        assert result.approved


class TestDuplicateOrderCheckWithStrategyId:
    """include_strategy_id=True → key includes strategy_id."""

    def test_same_strategy_rejected(self) -> None:
        check = DuplicateOrderCheck(
            window_sec=10.0, include_strategy_id=True, include_quantity=False,
        )
        check.check(_make_order(strategy_id="A"), RiskContext())
        result = check.check(_make_order(strategy_id="A"), RiskContext())
        assert not result.approved

    def test_different_strategy_passes(self) -> None:
        check = DuplicateOrderCheck(
            window_sec=10.0, include_strategy_id=True, include_quantity=False,
        )
        check.check(_make_order(strategy_id="A"), RiskContext())
        result = check.check(_make_order(strategy_id="B"), RiskContext())
        assert result.approved


class TestDuplicateOrderCheckWithoutQuantity:
    """include_quantity=False → key = symbol:side (ignores qty)."""

    def test_different_qty_still_rejected(self) -> None:
        check = DuplicateOrderCheck(
            window_sec=10.0, include_quantity=False,
        )
        check.check(_make_order(quantity=100), RiskContext())
        result = check.check(_make_order(quantity=200), RiskContext())
        assert not result.approved


class TestDuplicateOrderCheckExpiry:
    """Entries expire after window_sec."""

    def test_expired_entry_passes(self) -> None:
        check = DuplicateOrderCheck(window_sec=0.01)
        check.check(_make_order(), RiskContext())
        time.sleep(0.02)  # Wait for window to expire
        result = check.check(_make_order(), RiskContext())
        assert result.approved


# ── LotSizeCheck ──────────────────────────────────────────────────────


class TestLotSizeCheck:
    def test_no_lot_size_passes(self) -> None:
        check = LotSizeCheck()
        result = check.check(_make_order(quantity=7), RiskContext())
        assert result.approved

    def test_lot_size_1_passes(self) -> None:
        check = LotSizeCheck()
        ctx = RiskContext(metadata={"lot_size": 1})
        result = check.check(_make_order(quantity=7), ctx)
        assert result.approved

    def test_valid_multiple_passes(self) -> None:
        check = LotSizeCheck()
        ctx = RiskContext(metadata={"lot_size": 50})
        result = check.check(_make_order(quantity=100), ctx)
        assert result.approved

    def test_invalid_multiple_rejected(self) -> None:
        check = LotSizeCheck()
        ctx = RiskContext(metadata={"lot_size": 50})
        result = check.check(_make_order(quantity=75), ctx)
        assert not result.approved
        assert "lot_size" in (result.reason or "")


# ── CircuitLimitCheck ─────────────────────────────────────────────────


class TestCircuitLimitCheck:
    def test_no_price_data_passes(self) -> None:
        check = CircuitLimitCheck()
        result = check.check(_make_order(), RiskContext())
        assert result.approved

    def test_within_limit_passes(self) -> None:
        check = CircuitLimitCheck()
        ctx = RiskContext(metadata={"last_price": 105.0, "prev_close": 100.0})
        result = check.check(_make_order(), ctx)
        assert result.approved

    def test_upper_circuit_rejected(self) -> None:
        check = CircuitLimitCheck()
        ctx = RiskContext(metadata={"last_price": 120.0, "prev_close": 100.0})
        result = check.check(_make_order(), ctx)
        assert not result.approved
        assert "upper circuit" in (result.reason or "")

    def test_lower_circuit_rejected(self) -> None:
        check = CircuitLimitCheck()
        ctx = RiskContext(metadata={"last_price": 80.0, "prev_close": 100.0})
        result = check.check(_make_order(), ctx)
        assert not result.approved
        assert "lower circuit" in (result.reason or "")

    def test_custom_circuit_pct(self) -> None:
        check = CircuitLimitCheck()
        ctx = RiskContext(metadata={
            "last_price": 106.0, "prev_close": 100.0, "circuit_limit_pct": 5.0,
        })
        result = check.check(_make_order(), ctx)
        assert not result.approved
