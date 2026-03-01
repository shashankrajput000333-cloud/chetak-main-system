"""Round-trip serialization parity tests for chetak-models."""

from __future__ import annotations

import json
from decimal import Decimal

from chetak_models import (
    NormalizedTick,
    OrderFill,
    OrderRequest,
    OrderSide,
    OrderType,
    ProductType,
)

D = Decimal


def test_order_request_roundtrip() -> None:
    """OrderRequest serializes to dict (JSON-compat) and back."""
    req = OrderRequest(
        strategy_id="ema_1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        price=D("2456.75"),
        order_type=OrderType.MARKET,
        broker_id="fyers",
        idempotency_key="uuid-123",
        product_type=ProductType.CNC,
    )
    # Simulate orjson.dumps/loads: enums and Decimals become strings
    data = {
        "strategy_id": req.strategy_id,
        "symbol": req.symbol,
        "side": req.side.value,
        "quantity": req.quantity,
        "price": str(req.price),
        "order_type": req.order_type.value,
        "broker_id": req.broker_id,
        "idempotency_key": req.idempotency_key,
        "product_type": req.product_type.value,
    }
    json_str = json.dumps(data)
    loaded = json.loads(json_str)
    assert loaded["product_type"] == "CNC"
    restored = OrderRequest(
        strategy_id=loaded["strategy_id"],
        symbol=loaded["symbol"],
        side=OrderSide(loaded["side"]),
        quantity=loaded["quantity"],
        price=D(loaded["price"]),
        order_type=OrderType(loaded["order_type"]),
        broker_id=loaded.get("broker_id", ""),
        idempotency_key=loaded.get("idempotency_key", ""),
        product_type=ProductType(loaded.get("product_type", "MIS")),
    )
    assert restored.strategy_id == req.strategy_id
    assert restored.side == req.side
    assert restored.price == req.price
    assert restored.product_type == ProductType.CNC


def test_order_fill_roundtrip() -> None:
    """OrderFill serializes to dict (JSON-compat) and back."""
    fill = OrderFill(
        order_id="ord-1",
        strategy_id="ema_1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        fill_price=D("2456.50"),
        timestamp=1707523200000,
        fees=D("5"),
    )
    data = {
        "order_id": fill.order_id,
        "strategy_id": fill.strategy_id,
        "symbol": fill.symbol,
        "side": fill.side.value,
        "quantity": fill.quantity,
        "fill_price": str(fill.fill_price),
        "timestamp": fill.timestamp,
        "fees": str(fill.fees),
    }
    loaded = json.loads(json.dumps(data))
    restored = OrderFill(
        order_id=loaded["order_id"],
        strategy_id=loaded["strategy_id"],
        symbol=loaded["symbol"],
        side=OrderSide(loaded["side"]),
        quantity=loaded["quantity"],
        fill_price=D(loaded["fill_price"]),
        timestamp=loaded["timestamp"],
        fees=D(loaded.get("fees", "0")),
    )
    assert restored == fill


def test_order_fill_is_decimal() -> None:
    """OrderFill.fill_price and fees must be Decimal."""
    fill = OrderFill(
        order_id="ord-1",
        strategy_id="ema_1",
        symbol="NSE:A",
        side=OrderSide.BUY,
        quantity=10,
        fill_price=D("100.50"),
        timestamp=1000,
    )
    assert isinstance(fill.fill_price, Decimal)
    assert isinstance(fill.fees, Decimal)


def test_order_request_price_is_decimal() -> None:
    """OrderRequest.price, stop_loss, target must be Decimal."""
    req = OrderRequest(
        strategy_id="ema_1",
        symbol="NSE:A",
        side=OrderSide.BUY,
        quantity=10,
        price=D("100.50"),
        stop_loss=D("95"),
        target=D("110"),
    )
    assert isinstance(req.price, Decimal)
    assert isinstance(req.stop_loss, Decimal)
    assert isinstance(req.target, Decimal)


def test_normalized_tick_roundtrip() -> None:
    """NormalizedTick serializes to dict (JSON-compat) and back."""
    tick = NormalizedTick(
        symbol="NSE:RELIANCE-EQ",
        timestamp=1707523200000,
        price=2456.75,
        volume=1000,
        bid=2456.50,
        ask=2457.0,
        broker="fyers",
        sequence=42,
    )
    data = {
        "symbol": tick.symbol,
        "timestamp": tick.timestamp,
        "price": tick.price,
        "volume": tick.volume,
        "bid": tick.bid,
        "ask": tick.ask,
        "broker": tick.broker,
        "sequence": tick.sequence,
    }
    loaded = json.loads(json.dumps(data))
    restored = NormalizedTick(
        symbol=loaded["symbol"],
        timestamp=loaded["timestamp"],
        price=loaded["price"],
        volume=loaded["volume"],
        bid=loaded.get("bid", 0.0),
        ask=loaded.get("ask", 0.0),
        broker=loaded.get("broker", ""),
        sequence=loaded.get("sequence", 0),
    )
    assert restored.symbol == tick.symbol
    assert restored.price == tick.price
