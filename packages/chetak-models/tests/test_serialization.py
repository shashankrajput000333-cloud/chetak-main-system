"""Round-trip serialization parity tests for chetak-models."""

from __future__ import annotations

import json

import pytest

from chetak_models import (
    NormalizedTick,
    OrderFill,
    OrderRequest,
    OrderSide,
    OrderType,
)


def test_order_request_roundtrip() -> None:
    """OrderRequest serializes to dict (JSON-compat) and back."""
    req = OrderRequest(
        strategy_id="ema_1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        price=2456.75,
        order_type=OrderType.MARKET,
        broker_id="fyers",
        idempotency_key="uuid-123",
    )
    # Simulate orjson.dumps/loads: enums become strings
    data = {
        "strategy_id": req.strategy_id,
        "symbol": req.symbol,
        "side": req.side.value,
        "quantity": req.quantity,
        "price": req.price,
        "order_type": req.order_type.value,
        "broker_id": req.broker_id,
        "idempotency_key": req.idempotency_key,
    }
    json_str = json.dumps(data)
    loaded = json.loads(json_str)
    restored = OrderRequest(
        strategy_id=loaded["strategy_id"],
        symbol=loaded["symbol"],
        side=OrderSide(loaded["side"]),
        quantity=loaded["quantity"],
        price=loaded["price"],
        order_type=OrderType(loaded["order_type"]),
        broker_id=loaded.get("broker_id", ""),
        idempotency_key=loaded.get("idempotency_key", ""),
    )
    assert restored.strategy_id == req.strategy_id
    assert restored.side == req.side


def test_order_fill_roundtrip() -> None:
    """OrderFill serializes to dict (JSON-compat) and back."""
    fill = OrderFill(
        order_id="ord-1",
        strategy_id="ema_1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        fill_price=2456.50,
        timestamp=1707523200000,
        fees=5.0,
    )
    data = {
        "order_id": fill.order_id,
        "strategy_id": fill.strategy_id,
        "symbol": fill.symbol,
        "side": fill.side.value,
        "quantity": fill.quantity,
        "fill_price": fill.fill_price,
        "timestamp": fill.timestamp,
        "fees": fill.fees,
    }
    loaded = json.loads(json.dumps(data))
    restored = OrderFill(
        order_id=loaded["order_id"],
        strategy_id=loaded["strategy_id"],
        symbol=loaded["symbol"],
        side=OrderSide(loaded["side"]),
        quantity=loaded["quantity"],
        fill_price=loaded["fill_price"],
        timestamp=loaded["timestamp"],
        fees=loaded.get("fees", 0.0),
    )
    assert restored == fill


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
