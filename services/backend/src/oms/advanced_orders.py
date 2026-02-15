"""Advanced order types: Bracket, Cover, GTT, Iceberg, TWAP.

Each order type is managed by the OMS, decomposed into individual
broker API calls, and tracked through a linked-leg state machine.

Uses the Open/Closed extension pattern:
  @register_advanced_order_handler("bracket")
  class BracketOrderHandler(AdvancedOrderHandlerBase): ...
"""
from __future__ import annotations

import asyncio
import logging
import random
import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Registry (OpenClaw pattern)
# ---------------------------------------------------------------------------

ADVANCED_ORDER_REGISTRY: dict[str, type[AdvancedOrderHandlerBase]] = {}


def register_advanced_order_handler(order_type: str):
    """Decorator to register an advanced order handler."""
    def decorator(cls):
        ADVANCED_ORDER_REGISTRY[order_type] = cls
        return cls
    return decorator


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

class LegState(str, Enum):
    PENDING = "pending"
    SUBMITTED = "submitted"
    FILLED = "filled"
    CANCELLED = "cancelled"
    MODIFIED = "modified"
    FAILED = "failed"


@dataclass
class OrderLeg:
    """Single leg of a multi-leg order."""

    leg_id: str = ""
    leg_type: str = ""  # entry, stop_loss, target, iceberg_chunk, twap_slice
    symbol: str = ""
    side: str = ""
    quantity: int = 0
    price: float = 0.0
    trigger_price: float = 0.0
    state: LegState = LegState.PENDING
    broker_order_id: str = ""
    fill_price: float = 0.0
    fill_qty: int = 0
    timestamp: float = 0.0

    def __post_init__(self):
        if not self.leg_id:
            self.leg_id = uuid.uuid4().hex[:8]
        if not self.timestamp:
            self.timestamp = time.time()


@dataclass
class AdvancedOrder:
    """Multi-leg managed order."""

    order_id: str = ""
    order_type: str = ""  # bracket, cover, gtt, iceberg, twap
    symbol: str = ""
    side: str = ""
    total_quantity: int = 0
    legs: list[OrderLeg] = field(default_factory=list)
    state: str = "pending"  # pending, active, partial, completed, cancelled, failed
    created_at: float = 0.0
    updated_at: float = 0.0
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        if not self.order_id:
            self.order_id = f"adv-{uuid.uuid4().hex[:8]}"
        now = time.time()
        if not self.created_at:
            self.created_at = now
        self.updated_at = now


# ---------------------------------------------------------------------------
# Abstract base handler
# ---------------------------------------------------------------------------

class AdvancedOrderHandlerBase(ABC):
    """Abstract base for advanced order type handlers."""

    @abstractmethod
    async def create(self, order: AdvancedOrder, oms_submit) -> AdvancedOrder:
        """Create and submit the order legs."""
        ...

    @abstractmethod
    async def on_fill(self, order: AdvancedOrder, filled_leg_id: str, fill_price: float, fill_qty: int, oms_submit) -> AdvancedOrder:
        """Handle a fill on one of the legs."""
        ...

    @abstractmethod
    async def cancel(self, order: AdvancedOrder, oms_cancel) -> AdvancedOrder:
        """Cancel the entire advanced order."""
        ...


# ---------------------------------------------------------------------------
# Bracket Order (3-leg: Entry + Stop Loss + Target)
# ---------------------------------------------------------------------------

@register_advanced_order_handler("bracket")
class BracketOrderHandler(AdvancedOrderHandlerBase):
    """Bracket order: Entry + Stop Loss + Target.

    On entry fill:
      - SL and Target legs become active
    On SL fill:
      - Cancel Target leg
    On Target fill:
      - Cancel SL leg
    On partial entry fill:
      - Modify SL/Target quantities
    """

    async def create(self, order: AdvancedOrder, oms_submit) -> AdvancedOrder:
        meta = order.metadata
        entry_price = meta.get("entry_price", 0)
        stop_loss = meta.get("stop_loss", 0)
        target = meta.get("target", 0)

        entry_leg = OrderLeg(
            leg_type="entry", symbol=order.symbol, side=order.side,
            quantity=order.total_quantity, price=entry_price,
        )
        sl_leg = OrderLeg(
            leg_type="stop_loss", symbol=order.symbol,
            side="SELL" if order.side == "BUY" else "BUY",
            quantity=order.total_quantity, trigger_price=stop_loss, price=0,
        )
        tgt_leg = OrderLeg(
            leg_type="target", symbol=order.symbol,
            side="SELL" if order.side == "BUY" else "BUY",
            quantity=order.total_quantity, price=target,
        )
        order.legs = [entry_leg, sl_leg, tgt_leg]
        order.state = "active"

        # Submit entry leg
        result = await oms_submit(order.symbol, order.side, order.total_quantity, entry_price)
        entry_leg.broker_order_id = result.get("order_id", "")
        entry_leg.state = LegState.SUBMITTED

        logger.info("Bracket order created: %s, entry=%.2f SL=%.2f TGT=%.2f", order.order_id, entry_price, stop_loss, target)
        return order

    async def on_fill(self, order: AdvancedOrder, filled_leg_id: str, fill_price: float, fill_qty: int, oms_submit) -> AdvancedOrder:
        filled_leg = next((l for l in order.legs if l.leg_id == filled_leg_id), None)
        if not filled_leg:
            return order

        filled_leg.fill_price = fill_price
        filled_leg.fill_qty = fill_qty
        filled_leg.state = LegState.FILLED

        if filled_leg.leg_type == "entry":
            # Activate SL and Target legs
            for leg in order.legs:
                if leg.leg_type in ("stop_loss", "target") and leg.state == LegState.PENDING:
                    result = await oms_submit(leg.symbol, leg.side, fill_qty, leg.price or leg.trigger_price)
                    leg.broker_order_id = result.get("order_id", "")
                    leg.state = LegState.SUBMITTED
                    leg.quantity = fill_qty  # Match partial fill qty

        elif filled_leg.leg_type == "stop_loss":
            # Cancel target
            for leg in order.legs:
                if leg.leg_type == "target" and leg.state == LegState.SUBMITTED:
                    leg.state = LegState.CANCELLED
            order.state = "completed"

        elif filled_leg.leg_type == "target":
            # Cancel SL
            for leg in order.legs:
                if leg.leg_type == "stop_loss" and leg.state == LegState.SUBMITTED:
                    leg.state = LegState.CANCELLED
            order.state = "completed"

        order.updated_at = time.time()
        return order

    async def cancel(self, order: AdvancedOrder, oms_cancel) -> AdvancedOrder:
        for leg in order.legs:
            if leg.state == LegState.SUBMITTED:
                leg.state = LegState.CANCELLED
        order.state = "cancelled"
        order.updated_at = time.time()
        return order


# ---------------------------------------------------------------------------
# Cover Order (2-leg: Entry + Compulsory SL)
# ---------------------------------------------------------------------------

@register_advanced_order_handler("cover")
class CoverOrderHandler(AdvancedOrderHandlerBase):
    """Cover order: Entry + compulsory Stop Loss."""

    async def create(self, order: AdvancedOrder, oms_submit) -> AdvancedOrder:
        meta = order.metadata
        entry_price = meta.get("entry_price", 0)
        stop_loss = meta.get("stop_loss", 0)

        entry_leg = OrderLeg(
            leg_type="entry", symbol=order.symbol, side=order.side,
            quantity=order.total_quantity, price=entry_price,
        )
        sl_leg = OrderLeg(
            leg_type="stop_loss", symbol=order.symbol,
            side="SELL" if order.side == "BUY" else "BUY",
            quantity=order.total_quantity, trigger_price=stop_loss,
        )
        order.legs = [entry_leg, sl_leg]
        order.state = "active"

        result = await oms_submit(order.symbol, order.side, order.total_quantity, entry_price)
        entry_leg.broker_order_id = result.get("order_id", "")
        entry_leg.state = LegState.SUBMITTED

        logger.info("Cover order created: %s, entry=%.2f SL=%.2f", order.order_id, entry_price, stop_loss)
        return order

    async def on_fill(self, order: AdvancedOrder, filled_leg_id: str, fill_price: float, fill_qty: int, oms_submit) -> AdvancedOrder:
        filled_leg = next((l for l in order.legs if l.leg_id == filled_leg_id), None)
        if not filled_leg:
            return order
        filled_leg.fill_price = fill_price
        filled_leg.fill_qty = fill_qty
        filled_leg.state = LegState.FILLED

        if filled_leg.leg_type == "entry":
            sl_leg = next((l for l in order.legs if l.leg_type == "stop_loss"), None)
            if sl_leg and sl_leg.state == LegState.PENDING:
                result = await oms_submit(sl_leg.symbol, sl_leg.side, fill_qty, sl_leg.trigger_price)
                sl_leg.broker_order_id = result.get("order_id", "")
                sl_leg.state = LegState.SUBMITTED
        elif filled_leg.leg_type == "stop_loss":
            order.state = "completed"

        order.updated_at = time.time()
        return order

    async def cancel(self, order: AdvancedOrder, oms_cancel) -> AdvancedOrder:
        for leg in order.legs:
            if leg.state == LegState.SUBMITTED:
                leg.state = LegState.CANCELLED
        order.state = "cancelled"
        order.updated_at = time.time()
        return order


# ---------------------------------------------------------------------------
# GTT (Good-Till-Triggered)
# ---------------------------------------------------------------------------

@register_advanced_order_handler("gtt")
class GTTOrderHandler(AdvancedOrderHandlerBase):
    """GTT: monitors trigger price via periodic polling, then places order."""

    async def create(self, order: AdvancedOrder, oms_submit) -> AdvancedOrder:
        meta = order.metadata
        trigger_price = meta.get("trigger_price", 0)
        limit_price = meta.get("limit_price", 0)

        trigger_leg = OrderLeg(
            leg_type="trigger", symbol=order.symbol, side=order.side,
            quantity=order.total_quantity, trigger_price=trigger_price,
            price=limit_price,
        )
        order.legs = [trigger_leg]
        order.state = "monitoring"

        logger.info("GTT order created: %s, trigger=%.2f, limit=%.2f", order.order_id, trigger_price, limit_price)
        return order

    async def check_trigger(self, order: AdvancedOrder, current_price: float, oms_submit) -> AdvancedOrder:
        """Check if GTT trigger condition is met."""
        if order.state != "monitoring":
            return order

        trigger_leg = order.legs[0]
        trigger_price = trigger_leg.trigger_price

        # For BUY: trigger when price drops to or below trigger
        # For SELL: trigger when price rises to or above trigger
        triggered = False
        if order.side == "BUY" and current_price <= trigger_price:
            triggered = True
        elif order.side == "SELL" and current_price >= trigger_price:
            triggered = True

        if triggered:
            result = await oms_submit(
                trigger_leg.symbol, order.side,
                trigger_leg.quantity, trigger_leg.price or current_price,
            )
            trigger_leg.broker_order_id = result.get("order_id", "")
            trigger_leg.state = LegState.SUBMITTED
            order.state = "active"
            logger.info("GTT triggered: %s at price %.2f", order.order_id, current_price)

        return order

    async def on_fill(self, order: AdvancedOrder, filled_leg_id: str, fill_price: float, fill_qty: int, oms_submit) -> AdvancedOrder:
        filled_leg = next((l for l in order.legs if l.leg_id == filled_leg_id), None)
        if filled_leg:
            filled_leg.fill_price = fill_price
            filled_leg.fill_qty = fill_qty
            filled_leg.state = LegState.FILLED
            order.state = "completed"
        order.updated_at = time.time()
        return order

    async def cancel(self, order: AdvancedOrder, oms_cancel) -> AdvancedOrder:
        order.state = "cancelled"
        for leg in order.legs:
            leg.state = LegState.CANCELLED
        order.updated_at = time.time()
        return order


# ---------------------------------------------------------------------------
# Iceberg Order
# ---------------------------------------------------------------------------

@register_advanced_order_handler("iceberg")
class IcebergOrderHandler(AdvancedOrderHandlerBase):
    """Iceberg: splits large order into smaller chunks with random intervals."""

    async def create(self, order: AdvancedOrder, oms_submit) -> AdvancedOrder:
        meta = order.metadata
        chunk_size = meta.get("chunk_size", max(1, order.total_quantity // 10))
        interval_min = meta.get("interval_min_sec", 5)
        interval_max = meta.get("interval_max_sec", 30)
        price = meta.get("price", 0)

        remaining = order.total_quantity
        chunk_idx = 0
        while remaining > 0:
            qty = min(chunk_size, remaining)
            leg = OrderLeg(
                leg_type=f"chunk_{chunk_idx}",
                symbol=order.symbol, side=order.side,
                quantity=qty, price=price,
            )
            order.legs.append(leg)
            remaining -= qty
            chunk_idx += 1

        order.state = "active"
        order.metadata["interval_min_sec"] = interval_min
        order.metadata["interval_max_sec"] = interval_max

        # Submit first chunk immediately
        if order.legs:
            first = order.legs[0]
            result = await oms_submit(first.symbol, first.side, first.quantity, first.price)
            first.broker_order_id = result.get("order_id", "")
            first.state = LegState.SUBMITTED

        logger.info(
            "Iceberg order created: %s, %d chunks of ~%d, total=%d",
            order.order_id, len(order.legs), chunk_size, order.total_quantity,
        )
        return order

    async def on_fill(self, order: AdvancedOrder, filled_leg_id: str, fill_price: float, fill_qty: int, oms_submit) -> AdvancedOrder:
        filled_leg = next((l for l in order.legs if l.leg_id == filled_leg_id), None)
        if not filled_leg:
            return order
        filled_leg.fill_price = fill_price
        filled_leg.fill_qty = fill_qty
        filled_leg.state = LegState.FILLED

        # Find next pending chunk and submit after random delay
        next_chunk = next((l for l in order.legs if l.state == LegState.PENDING), None)
        if next_chunk:
            interval_min = order.metadata.get("interval_min_sec", 5)
            interval_max = order.metadata.get("interval_max_sec", 30)
            delay = random.uniform(interval_min, interval_max)
            await asyncio.sleep(delay)
            result = await oms_submit(next_chunk.symbol, next_chunk.side, next_chunk.quantity, next_chunk.price or fill_price)
            next_chunk.broker_order_id = result.get("order_id", "")
            next_chunk.state = LegState.SUBMITTED
        else:
            order.state = "completed"

        order.updated_at = time.time()
        return order

    async def cancel(self, order: AdvancedOrder, oms_cancel) -> AdvancedOrder:
        for leg in order.legs:
            if leg.state in (LegState.PENDING, LegState.SUBMITTED):
                leg.state = LegState.CANCELLED
        order.state = "cancelled"
        order.updated_at = time.time()
        return order


# ---------------------------------------------------------------------------
# TWAP (Time-Weighted Average Price)
# ---------------------------------------------------------------------------

@register_advanced_order_handler("twap")
class TWAPOrderHandler(AdvancedOrderHandlerBase):
    """TWAP: distributes order evenly over a time period."""

    async def create(self, order: AdvancedOrder, oms_submit) -> AdvancedOrder:
        meta = order.metadata
        duration_sec = meta.get("duration_sec", 300)  # 5 minutes default
        num_slices = meta.get("num_slices", 10)
        price = meta.get("price", 0)

        slice_qty = order.total_quantity // num_slices
        remainder = order.total_quantity - slice_qty * num_slices
        interval = duration_sec / num_slices

        for i in range(num_slices):
            qty = slice_qty + (1 if i < remainder else 0)
            if qty <= 0:
                continue
            leg = OrderLeg(
                leg_type=f"slice_{i}",
                symbol=order.symbol, side=order.side,
                quantity=qty, price=price,
            )
            order.legs.append(leg)

        order.state = "active"
        order.metadata["interval_sec"] = interval

        # Submit first slice
        if order.legs:
            first = order.legs[0]
            result = await oms_submit(first.symbol, first.side, first.quantity, first.price)
            first.broker_order_id = result.get("order_id", "")
            first.state = LegState.SUBMITTED

        logger.info(
            "TWAP order created: %s, %d slices over %ds, total=%d",
            order.order_id, len(order.legs), duration_sec, order.total_quantity,
        )
        return order

    async def on_fill(self, order: AdvancedOrder, filled_leg_id: str, fill_price: float, fill_qty: int, oms_submit) -> AdvancedOrder:
        filled_leg = next((l for l in order.legs if l.leg_id == filled_leg_id), None)
        if not filled_leg:
            return order
        filled_leg.fill_price = fill_price
        filled_leg.fill_qty = fill_qty
        filled_leg.state = LegState.FILLED

        next_slice = next((l for l in order.legs if l.state == LegState.PENDING), None)
        if next_slice:
            interval = order.metadata.get("interval_sec", 30)
            await asyncio.sleep(interval)
            result = await oms_submit(next_slice.symbol, next_slice.side, next_slice.quantity, next_slice.price or fill_price)
            next_slice.broker_order_id = result.get("order_id", "")
            next_slice.state = LegState.SUBMITTED
        else:
            order.state = "completed"

        order.updated_at = time.time()
        return order

    async def cancel(self, order: AdvancedOrder, oms_cancel) -> AdvancedOrder:
        for leg in order.legs:
            if leg.state in (LegState.PENDING, LegState.SUBMITTED):
                leg.state = LegState.CANCELLED
        order.state = "cancelled"
        order.updated_at = time.time()
        return order


# ---------------------------------------------------------------------------
# Engine facade
# ---------------------------------------------------------------------------

class AdvancedOrderEngine:
    """Manages multi-leg and conditional order types.

    Delegates to registered handlers via ADVANCED_ORDER_REGISTRY.

    Parameters
    ----------
    order_router : OrderRouter | None
        When supplied, every leg submission goes through the real OMS
        smart-routing pipeline (broker scoring, retry, fallback).
        When *None* (e.g. in tests or when router not yet initialised),
        a lightweight stub is used that returns a synthetic order ID.
    """

    def __init__(self, order_router=None) -> None:
        self._active_orders: dict[str, AdvancedOrder] = {}
        self._handlers: dict[str, AdvancedOrderHandlerBase] = {}
        self._order_router = order_router
        for name, cls in ADVANCED_ORDER_REGISTRY.items():
            self._handlers[name] = cls()

    # -- Internal submit callback handed to handlers -------------------------

    async def _submit_via_router(
        self, symbol: str, side: str, qty: int, price: float,
    ) -> dict:
        """Submit an individual leg through the real OrderRouter.

        Constructs a lightweight ``ManagedOrder`` wrapping the leg params
        and delegates to ``OrderRouter.route_order()``.  Returns a dict
        compatible with what the handlers expect:
        ``{"order_id": ..., "status": ...}``.
        """
        from .models import ManagedOrder, OrderStatus  # local import to avoid circulars
        from chetak_models.order import OrderRequest, OrderSide, OrderType

        req = OrderRequest(
            symbol=symbol,
            side=OrderSide.BUY if side.upper() == "BUY" else OrderSide.SELL,
            quantity=qty,
            order_type=OrderType.LIMIT if price > 0 else OrderType.MARKET,
            price=price,
        )
        managed = ManagedOrder(
            order_id=f"leg-{uuid.uuid4().hex[:8]}",
            request=req,
        )

        ack = await self._order_router.route_order(managed)
        return {
            "order_id": ack.broker_order_id or managed.order_id,
            "status": "submitted" if ack.status == "accepted" else ack.status,
        }

    async def _submit(
        self, symbol: str, side: str, qty: int, price: float,
    ) -> dict:
        """Resolve the submit callback: real router if available, else stub."""
        if self._order_router is not None:
            return await self._submit_via_router(symbol, side, qty, price)
        return await self._fallback_submit(symbol, side, qty, price)

    @staticmethod
    async def _fallback_submit(
        symbol: str, side: str, qty: int, price: float,
    ) -> dict:
        """Fallback stub for tests or when no router is wired."""
        logger.warning(
            "AdvancedOrderEngine: no OrderRouter wired -- using fallback stub "
            "for %s %s %d @ %.2f",
            side, symbol, qty, price,
        )
        return {"order_id": uuid.uuid4().hex[:8], "status": "submitted"}

    # -- Public placement methods --------------------------------------------

    async def place_bracket_order(
        self, symbol: str, side: str, qty: int, entry_price: float,
        stop_loss: float, target: float,
    ) -> dict:
        order = AdvancedOrder(
            order_type="bracket", symbol=symbol, side=side, total_quantity=qty,
            metadata={"entry_price": entry_price, "stop_loss": stop_loss, "target": target},
        )
        handler = self._handlers.get("bracket")
        if handler:
            order = await handler.create(order, self._submit)
        self._active_orders[order.order_id] = order
        return {"order_id": order.order_id, "type": "bracket", "legs": len(order.legs), "state": order.state}

    async def place_cover_order(
        self, symbol: str, side: str, qty: int, price: float, stop_loss: float,
    ) -> dict:
        order = AdvancedOrder(
            order_type="cover", symbol=symbol, side=side, total_quantity=qty,
            metadata={"entry_price": price, "stop_loss": stop_loss},
        )
        handler = self._handlers.get("cover")
        if handler:
            order = await handler.create(order, self._submit)
        self._active_orders[order.order_id] = order
        return {"order_id": order.order_id, "type": "cover", "legs": len(order.legs), "state": order.state}

    async def place_gtt_order(
        self, symbol: str, side: str, qty: int, trigger_price: float,
        limit_price: float = 0.0,
    ) -> dict:
        order = AdvancedOrder(
            order_type="gtt", symbol=symbol, side=side, total_quantity=qty,
            metadata={"trigger_price": trigger_price, "limit_price": limit_price},
        )
        handler = self._handlers.get("gtt")
        if handler:
            order = await handler.create(order, self._submit)
        self._active_orders[order.order_id] = order
        return {"order_id": order.order_id, "type": "gtt", "state": order.state}

    async def place_iceberg_order(
        self, symbol: str, side: str, qty: int, price: float,
        chunk_size: int = 0,
    ) -> dict:
        order = AdvancedOrder(
            order_type="iceberg", symbol=symbol, side=side, total_quantity=qty,
            metadata={"price": price, "chunk_size": chunk_size or max(1, qty // 10)},
        )
        handler = self._handlers.get("iceberg")
        if handler:
            order = await handler.create(order, self._submit)
        self._active_orders[order.order_id] = order
        return {"order_id": order.order_id, "type": "iceberg", "chunks": len(order.legs), "state": order.state}

    async def place_twap_order(
        self, symbol: str, side: str, qty: int, price: float,
        duration_sec: int = 300, num_slices: int = 10,
    ) -> dict:
        order = AdvancedOrder(
            order_type="twap", symbol=symbol, side=side, total_quantity=qty,
            metadata={"price": price, "duration_sec": duration_sec, "num_slices": num_slices},
        )
        handler = self._handlers.get("twap")
        if handler:
            order = await handler.create(order, self._submit)
        self._active_orders[order.order_id] = order
        return {"order_id": order.order_id, "type": "twap", "slices": len(order.legs), "state": order.state}

    def get_order(self, order_id: str) -> AdvancedOrder | None:
        return self._active_orders.get(order_id)
