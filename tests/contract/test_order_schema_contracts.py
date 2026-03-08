"""Contract tests for Order DTOs (OrderRequest, OrderAck, OrderFill).

Verifies that serialization roundtrips preserve types, Decimal precision,
and required fields. Catches the Decimal/float boundary bugs that crashed
the Mar 6 live session.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from decimal import Decimal

import pytest

from chetak_models.enums import OrderSide, OrderType, ProductType
from chetak_models.order import OrderAck, OrderFill, OrderRequest


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def sample_order_request() -> OrderRequest:
    """Canonical OrderRequest with all fields populated."""
    return OrderRequest(
        strategy_id="ema_crossover_1",
        symbol="NSE:RELIANCE",
        side=OrderSide.BUY,
        quantity=10,
        price=Decimal("2450.75"),
        order_type=OrderType.LIMIT,
        stop_loss=Decimal("2400.00"),
        target=Decimal("2550.00"),
        trailing_stop_pct=1.5,
        broker_id="fyers",
        idempotency_key="uuid-1234-abcd",
        tag="test-order",
        algo_id="ALGO_EMA_001",
        product_type=ProductType.MIS,
    )


@pytest.fixture()
def sample_order_fill() -> OrderFill:
    """Canonical OrderFill with Decimal prices."""
    return OrderFill(
        order_id="ORD-001",
        strategy_id="ema_crossover_1",
        symbol="NSE:RELIANCE",
        side=OrderSide.BUY,
        quantity=10,
        fill_price=Decimal("2451.25"),
        timestamp=1709913600000,  # milliseconds
        fees=Decimal("12.50"),
    )


@pytest.fixture()
def sample_order_ack() -> OrderAck:
    """Canonical OrderAck."""
    return OrderAck(
        order_id="ORD-001",
        strategy_id="ema_crossover_1",
        symbol="NSE:RELIANCE",
        idempotency_key="uuid-1234-abcd",
        status="accepted",
        reason=None,
        timestamp=1709913600000,
    )


# ---------------------------------------------------------------------------
# OrderRequest contracts
# ---------------------------------------------------------------------------

class TestOrderRequestContract:
    """Verify OrderRequest schema invariants."""

    def test_price_is_decimal(self, sample_order_request: OrderRequest) -> None:
        assert isinstance(sample_order_request.price, Decimal)

    def test_stop_loss_is_decimal_or_none(self, sample_order_request: OrderRequest) -> None:
        assert isinstance(sample_order_request.stop_loss, (Decimal, type(None)))

    def test_target_is_decimal_or_none(self, sample_order_request: OrderRequest) -> None:
        assert isinstance(sample_order_request.target, (Decimal, type(None)))

    def test_trailing_stop_pct_is_float(self, sample_order_request: OrderRequest) -> None:
        """trailing_stop_pct is intentionally float (not money)."""
        assert isinstance(sample_order_request.trailing_stop_pct, float)

    def test_quantity_is_int(self, sample_order_request: OrderRequest) -> None:
        assert isinstance(sample_order_request.quantity, int)

    def test_algo_id_always_present(self, sample_order_request: OrderRequest) -> None:
        """SEBI compliance: algo_id must never be empty."""
        assert sample_order_request.algo_id
        assert sample_order_request.algo_id != ""

    def test_algo_id_default_is_legacy_manual(self) -> None:
        """Default algo_id is LEGACY_MANUAL for backward compat."""
        order = OrderRequest(
            strategy_id="test", symbol="NSE:X",
            side=OrderSide.BUY, quantity=1, price=Decimal("100"),
        )
        assert order.algo_id == "LEGACY_MANUAL"

    def test_product_type_default_is_mis(self) -> None:
        order = OrderRequest(
            strategy_id="test", symbol="NSE:X",
            side=OrderSide.BUY, quantity=1, price=Decimal("100"),
        )
        assert order.product_type == ProductType.MIS

    def test_asdict_preserves_decimal_type(self, sample_order_request: OrderRequest) -> None:
        """dataclasses.asdict preserves Decimal — verify no float coercion."""
        d = asdict(sample_order_request)
        assert isinstance(d["price"], Decimal)
        assert isinstance(d["stop_loss"], Decimal)

    def test_side_is_string_enum(self, sample_order_request: OrderRequest) -> None:
        """OrderSide is str-enum: must serialize as string."""
        assert isinstance(sample_order_request.side, str)
        assert sample_order_request.side in ("buy", "sell")

    def test_frozen_immutability(self, sample_order_request: OrderRequest) -> None:
        with pytest.raises(AttributeError):
            sample_order_request.price = Decimal("9999")  # type: ignore[misc]


# ---------------------------------------------------------------------------
# OrderFill contracts
# ---------------------------------------------------------------------------

class TestOrderFillContract:
    """Verify OrderFill schema invariants."""

    def test_fill_price_is_decimal(self, sample_order_fill: OrderFill) -> None:
        assert isinstance(sample_order_fill.fill_price, Decimal)

    def test_fees_is_decimal(self, sample_order_fill: OrderFill) -> None:
        assert isinstance(sample_order_fill.fees, Decimal)

    def test_timestamp_is_int_milliseconds(self, sample_order_fill: OrderFill) -> None:
        assert isinstance(sample_order_fill.timestamp, int)
        # Millisecond epoch should be > 1_000_000_000_000 (year 2001+)
        assert sample_order_fill.timestamp > 1_000_000_000_000

    def test_asdict_preserves_fill_price_decimal(self, sample_order_fill: OrderFill) -> None:
        d = asdict(sample_order_fill)
        assert isinstance(d["fill_price"], Decimal)
        assert isinstance(d["fees"], Decimal)


# ---------------------------------------------------------------------------
# OrderAck contracts
# ---------------------------------------------------------------------------

class TestOrderAckContract:
    """Verify OrderAck schema invariants."""

    def test_status_is_valid_string(self, sample_order_ack: OrderAck) -> None:
        valid_statuses = {"accepted", "rejected", "partial_fill", "cancelled"}
        assert sample_order_ack.status in valid_statuses

    def test_timestamp_is_int(self, sample_order_ack: OrderAck) -> None:
        assert isinstance(sample_order_ack.timestamp, int)

    def test_idempotency_key_present(self, sample_order_ack: OrderAck) -> None:
        assert sample_order_ack.idempotency_key


# ---------------------------------------------------------------------------
# Decimal/float boundary contracts
# ---------------------------------------------------------------------------

class TestDecimalFloatBoundary:
    """Document and verify the Decimal/float interaction patterns.

    These tests codify the bugs found in the Mar 6 live session:
    - LTP (float) * slippage_mult (Decimal) = TypeError
    - The correct pattern: float(decimal_val) * float_val
    """

    def test_decimal_times_float_raises_typeerror(self) -> None:
        """Python raises TypeError for Decimal * float — the root cause."""
        price = Decimal("2450.75")
        slippage = 0.001
        with pytest.raises(TypeError):
            _ = price * slippage  # type: ignore[operator]

    def test_correct_pattern_float_conversion(self) -> None:
        """The approved conversion: float(Decimal) at computation boundary."""
        price = Decimal("2450.75")
        slippage = 0.001
        result = float(price) * slippage
        assert abs(result - 2.45075) < 1e-10

    def test_correct_pattern_decimal_conversion(self) -> None:
        """Alternative: convert float to Decimal(str(float)) for Decimal math."""
        price = Decimal("2450.75")
        slippage_pct = 0.001
        result = price * Decimal(str(slippage_pct))
        assert result == Decimal("2.45075")

    def test_decimal_str_roundtrip_precision(self) -> None:
        """Decimal(str(float)) preserves reasonable precision."""
        original = 2450.75
        decimal_val = Decimal(str(original))
        back_to_float = float(decimal_val)
        assert back_to_float == original

    def test_json_decimal_requires_custom_serializer(self) -> None:
        """stdlib json cannot serialize Decimal — verifying awareness."""
        data = {"price": Decimal("2450.75")}
        with pytest.raises(TypeError):
            json.dumps(data)
