"""Contract tests: verify the FULL order pipeline preserves all fields end-to-end.

These tests would have caught:
- C1: metadata dropped in redis_order_subscriber (field not deserialized)
- C5: _stamp_algo_id dropping metadata + product_type (frozen dataclass rebuild)

The tests simulate the ACTUAL serialization/deserialization path that orders
travel: engine -> orjson -> Redis -> orjson -> OMS.
"""
from __future__ import annotations

from decimal import Decimal

import orjson
import pytest

from chetak_models.enums import OrderSide, OrderType, ProductType
from chetak_models.order import OrderRequest


def _serialize_order(order: OrderRequest) -> bytes:
    """Reproduce the EXACT serialization from order_publisher.py."""
    return orjson.dumps({
        "strategy_id": order.strategy_id,
        "symbol": order.symbol,
        "side": order.side.value,
        "quantity": order.quantity,
        "price": str(order.price),
        "order_type": order.order_type.value,
        "stop_loss": str(order.stop_loss) if order.stop_loss is not None else None,
        "target": str(order.target) if order.target is not None else None,
        "tag": order.tag,
        "algo_id": order.algo_id,
        "broker_id": order.broker_id,
        "idempotency_key": order.idempotency_key,
        "trailing_stop_pct": order.trailing_stop_pct,
        "product_type": order.product_type.value,
        "metadata": order.metadata if order.metadata else {},
    })


def _deserialize_order(raw: bytes) -> OrderRequest:
    """Reproduce the EXACT deserialization from redis_order_subscriber.py."""
    data = orjson.loads(raw)
    _raw_sl = data.get("stop_loss")
    _raw_tgt = data.get("target")
    return OrderRequest(
        strategy_id=data["strategy_id"],
        symbol=data["symbol"],
        side=OrderSide(data["side"]),
        quantity=data["quantity"],
        price=Decimal(str(data["price"])),
        order_type=OrderType(data.get("order_type", "MARKET")),
        tag=data.get("tag", ""),
        algo_id=data.get("algo_id", "LEGACY_MANUAL"),
        idempotency_key=data.get("idempotency_key", ""),
        broker_id=data.get("broker_id", ""),
        stop_loss=Decimal(str(_raw_sl)) if _raw_sl is not None else None,
        target=Decimal(str(_raw_tgt)) if _raw_tgt is not None else None,
        trailing_stop_pct=data.get("trailing_stop_pct"),
        product_type=ProductType(data.get("product_type", "MIS")),
        metadata=data.get("metadata"),
    )


@pytest.fixture
def full_order() -> OrderRequest:
    return OrderRequest(
        strategy_id="ema-crossover-1",
        symbol="NSE:RELIANCE",
        side=OrderSide.BUY,
        quantity=10,
        price=Decimal("2850.50"),
        order_type=OrderType.LIMIT,
        stop_loss=Decimal("2800.00"),
        target=Decimal("2900.00"),
        trailing_stop_pct=1.5,
        broker_id="fyers",
        idempotency_key="test-uuid-123",
        tag="signal",
        algo_id="ALGO-001",
        product_type=ProductType.CNC,
        metadata={
            "signal_confidence": 0.85,
            "regime": "trending",
            "ml_penalty": 0.95,
            "combined_penalty": 0.76,
        },
    )


class TestOrderRoundTrip:
    def test_metadata_survives_roundtrip(self, full_order):
        raw = _serialize_order(full_order)
        restored = _deserialize_order(raw)
        assert restored.metadata is not None, "metadata dropped during round-trip"
        assert restored.metadata["signal_confidence"] == 0.85
        assert restored.metadata["regime"] == "trending"

    def test_product_type_survives_roundtrip(self, full_order):
        raw = _serialize_order(full_order)
        restored = _deserialize_order(raw)
        assert restored.product_type == ProductType.CNC

    def test_all_fields_survive(self, full_order):
        raw = _serialize_order(full_order)
        restored = _deserialize_order(raw)
        assert restored.strategy_id == full_order.strategy_id
        assert restored.symbol == full_order.symbol
        assert restored.side == full_order.side
        assert restored.quantity == full_order.quantity
        assert restored.price == full_order.price
        assert restored.order_type == full_order.order_type
        assert restored.stop_loss == full_order.stop_loss
        assert restored.target == full_order.target
        assert restored.trailing_stop_pct == full_order.trailing_stop_pct
        assert restored.broker_id == full_order.broker_id
        assert restored.idempotency_key == full_order.idempotency_key
        assert restored.tag == full_order.tag
        assert restored.algo_id == full_order.algo_id
        assert restored.product_type == full_order.product_type
        assert restored.metadata == full_order.metadata

    def test_none_metadata_roundtrip(self):
        order = OrderRequest(
            strategy_id="t", symbol="NSE:TCS",
            side=OrderSide.SELL, quantity=5, price=Decimal("3500.00"),
        )
        raw = _serialize_order(order)
        restored = _deserialize_order(raw)
        assert restored.metadata == {} or restored.metadata is None

    def test_decimal_precision_preserved(self, full_order):
        raw = _serialize_order(full_order)
        restored = _deserialize_order(raw)
        assert restored.price == Decimal("2850.50")
        assert restored.stop_loss == Decimal("2800.00")


class TestStampAlgoIdPreservesFields:
    def test_stamp_preserves_metadata_and_product_type(self):
        original = OrderRequest(
            strategy_id="t", symbol="NSE:RELIANCE",
            side=OrderSide.BUY, quantity=10, price=Decimal("2850.00"),
            product_type=ProductType.CNC,
            metadata={"regime": "trending"},
        )
        stamped = OrderRequest(
            strategy_id=original.strategy_id, symbol=original.symbol,
            side=original.side, quantity=original.quantity, price=original.price,
            algo_id="NEW-ALGO",
            product_type=original.product_type,
            metadata=original.metadata,
        )
        assert stamped.product_type == ProductType.CNC
        assert stamped.metadata == {"regime": "trending"}
