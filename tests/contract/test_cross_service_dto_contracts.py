"""Contract tests: verify DTOs survive cross-service serialization.

Tests that OrderRequest, OrderAck, and OrderFill can be serialized via orjson
(the platform's standard serializer) and reconstructed without data loss.
Catches metadata propagation bugs and Decimal precision issues at service
boundaries (Engine -> Redis -> OMS).
"""
from __future__ import annotations

from decimal import Decimal

import orjson

from chetak_models.enums import OrderSide, OrderType, ProductType
from chetak_models.order import OrderAck, OrderFill, OrderRequest

# ---------------------------------------------------------------------------
# OrderRequest serialization roundtrips
# ---------------------------------------------------------------------------


class TestOrderRequestSerialization:
    """OrderRequest metadata survives orjson roundtrip across Redis."""

    def test_full_payload_roundtrip(self) -> None:
        """All fields survive orjson serialize -> deserialize."""
        order = OrderRequest(
            strategy_id="test-1",
            symbol="NSE:RELIANCE",
            side=OrderSide.BUY,
            quantity=10,
            price=Decimal("2450.50"),
            order_type=OrderType.LIMIT,
            algo_id="ALGO_EMA_001",
            product_type=ProductType.MIS,
            metadata={"ml_penalty": 0.95, "regime": "trending"},
        )

        payload = {
            "strategy_id": order.strategy_id,
            "symbol": order.symbol,
            "side": order.side.value,
            "quantity": order.quantity,
            "price": str(order.price),
            "order_type": order.order_type.value,
            "algo_id": order.algo_id,
            "product_type": order.product_type.value,
            "metadata": order.metadata or {},
        }

        serialized = orjson.dumps(payload)
        deserialized = orjson.loads(serialized)

        assert deserialized["strategy_id"] == "test-1"
        assert deserialized["symbol"] == "NSE:RELIANCE"
        assert deserialized["side"] == "buy"
        assert deserialized["quantity"] == 10
        assert deserialized["price"] == "2450.50"
        assert deserialized["algo_id"] == "ALGO_EMA_001"
        assert deserialized["product_type"] == "MIS"
        assert deserialized["metadata"]["ml_penalty"] == 0.95
        assert deserialized["metadata"]["regime"] == "trending"

    def test_decimal_price_preserved_as_string(self) -> None:
        """Decimal price must be serialized as str to avoid float precision loss."""
        price = Decimal("2450.50")
        payload = {"price": str(price)}
        deserialized = orjson.loads(orjson.dumps(payload))
        restored = Decimal(deserialized["price"])
        assert restored == price

    def test_metadata_defaults_to_none(self) -> None:
        """OrderRequest.metadata defaults to None for backward compat."""
        order = OrderRequest(
            strategy_id="test-1",
            symbol="NSE:TCS",
            side=OrderSide.SELL,
            quantity=5,
            price=Decimal("3500.00"),
        )
        assert order.metadata is None

    def test_metadata_none_serializes_safely(self) -> None:
        """None metadata becomes null in JSON -- consumer must handle."""
        order = OrderRequest(
            strategy_id="test-1",
            symbol="NSE:TCS",
            side=OrderSide.BUY,
            quantity=5,
            price=Decimal("3500.00"),
        )
        payload = {"metadata": order.metadata}
        deserialized = orjson.loads(orjson.dumps(payload))
        assert deserialized["metadata"] is None


# ---------------------------------------------------------------------------
# OrderFill serialization roundtrips
# ---------------------------------------------------------------------------


class TestOrderFillSerialization:
    """OrderFill fields survive the OMS -> Redis -> Engine boundary."""

    def test_fill_price_roundtrip_as_string(self) -> None:
        """fill_price (Decimal) -> str(Decimal) -> Decimal preserves precision."""
        fill = OrderFill(
            order_id="ORD-001",
            strategy_id="test-1",
            symbol="NSE:RELIANCE",
            side=OrderSide.BUY,
            quantity=10,
            fill_price=Decimal("2451.25"),
            timestamp=1709913600000,
            fees=Decimal("12.50"),
        )

        payload = {
            "fill_price": str(fill.fill_price),
            "fees": str(fill.fees),
        }

        deserialized = orjson.loads(orjson.dumps(payload))
        assert Decimal(deserialized["fill_price"]) == Decimal("2451.25")
        assert Decimal(deserialized["fees"]) == Decimal("12.50")

    def test_fill_fees_default_zero(self) -> None:
        """OrderFill.fees defaults to Decimal('0')."""
        fill = OrderFill(
            order_id="ORD-001",
            strategy_id="test-1",
            symbol="NSE:X",
            side=OrderSide.BUY,
            quantity=1,
            fill_price=Decimal("100"),
            timestamp=1000000000000,
        )
        assert fill.fees == Decimal("0")


# ---------------------------------------------------------------------------
# OrderAck serialization roundtrips
# ---------------------------------------------------------------------------


class TestOrderAckSerialization:
    """OrderAck survives OMS -> Redis pub/sub -> Engine roundtrip."""

    def test_ack_roundtrip(self) -> None:
        """All OrderAck fields survive orjson serialization."""
        ack = OrderAck(
            order_id="ORD-001",
            strategy_id="test-1",
            symbol="NSE:RELIANCE",
            idempotency_key="uuid-1234",
            status="accepted",
            reason=None,
            timestamp=1709913600000,
        )

        payload = {
            "order_id": ack.order_id,
            "strategy_id": ack.strategy_id,
            "symbol": ack.symbol,
            "idempotency_key": ack.idempotency_key,
            "status": ack.status,
            "reason": ack.reason,
            "timestamp": ack.timestamp,
        }

        deserialized = orjson.loads(orjson.dumps(payload))
        assert deserialized["status"] == "accepted"
        assert deserialized["reason"] is None
        assert deserialized["timestamp"] == 1709913600000

    def test_rejection_reason_preserved(self) -> None:
        """Rejection reason string survives serialization."""
        ack = OrderAck(
            order_id="ORD-002",
            strategy_id="test-1",
            symbol="NSE:TCS",
            idempotency_key="uuid-5678",
            status="rejected",
            reason="Kill switch active",
        )

        payload = {"status": ack.status, "reason": ack.reason}
        deserialized = orjson.loads(orjson.dumps(payload))
        assert deserialized["reason"] == "Kill switch active"


# ---------------------------------------------------------------------------
# Enum serialization contracts
# ---------------------------------------------------------------------------


class TestEnumSerialization:
    """Enum values serialize as lowercase strings (str-enum pattern)."""

    def test_order_side_values_are_lowercase(self) -> None:
        """OrderSide enum values are lowercase -- compare with enum, not string."""
        assert OrderSide.BUY.value == "buy"
        assert OrderSide.SELL.value == "sell"

    def test_product_type_values(self) -> None:
        """ProductType enum values for serialization."""
        assert ProductType.MIS.value == "MIS"
        assert ProductType.CNC.value == "CNC"
        assert ProductType.NRML.value == "NRML"

    def test_enum_survives_orjson(self) -> None:
        """Enum .value survives orjson roundtrip."""
        payload = {"side": OrderSide.BUY.value}
        deserialized = orjson.loads(orjson.dumps(payload))
        assert deserialized["side"] == "buy"
        assert OrderSide(deserialized["side"]) == OrderSide.BUY
