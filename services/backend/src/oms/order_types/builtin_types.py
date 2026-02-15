"""Built-in order type handlers -- auto-registered via decorators.

Migrated from ``advanced_orders.py`` into the composable registry pattern.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from ..models import FillRecord
from .registry import OrderLeg, OrderTypeHandler, register_order_type

logger = logging.getLogger(__name__)

__all__ = ["BracketOrderHandler", "CoverOrderHandler", "GTTOrderHandler"]


@register_order_type("bracket")
class BracketOrderHandler(OrderTypeHandler):
    """Bracket order: entry + stop loss + target (3 linked legs).

    On entry fill: places SL and target legs.
    On SL fill: cancels target.
    On target fill: cancels SL.
    """

    async def place(self, params: dict[str, Any]) -> list[OrderLeg]:
        group_id = str(uuid.uuid4())[:8]
        entry = OrderLeg(
            leg_id=f"{group_id}-entry",
            symbol=params["symbol"],
            side=params["side"],
            quantity=params["quantity"],
            price=params["entry_price"],
            order_type="LIMIT",
            role="entry",
        )
        stop_loss = OrderLeg(
            leg_id=f"{group_id}-sl",
            symbol=params["symbol"],
            side="SELL" if params["side"] == "BUY" else "BUY",
            quantity=params["quantity"],
            price=params["stop_loss"],
            order_type="SL",
            role="stop_loss",
            status="pending",  # placed after entry fill
        )
        target = OrderLeg(
            leg_id=f"{group_id}-tgt",
            symbol=params["symbol"],
            side="SELL" if params["side"] == "BUY" else "BUY",
            quantity=params["quantity"],
            price=params["target"],
            order_type="LIMIT",
            role="target",
            status="pending",  # placed after entry fill
        )
        logger.info(
            "Bracket order created: %s %s %d @ %.2f SL=%.2f TGT=%.2f",
            params["symbol"], params["side"], params["quantity"],
            params["entry_price"], params["stop_loss"], params["target"],
        )
        return [entry, stop_loss, target]

    async def on_fill(self, fill: FillRecord, legs: list[OrderLeg]) -> None:
        entry = next((l for l in legs if l.role == "entry"), None)
        sl = next((l for l in legs if l.role == "stop_loss"), None)
        tgt = next((l for l in legs if l.role == "target"), None)

        if entry and fill.order_id == entry.broker_order_id:
            # Entry filled: activate SL and target
            if sl:
                sl.status = "active"
            if tgt:
                tgt.status = "active"
            logger.info("Bracket entry filled, activating SL + target")
        elif sl and fill.order_id == sl.broker_order_id:
            # SL filled: cancel target
            if tgt:
                tgt.status = "cancelled"
            logger.info("Bracket SL hit, cancelling target")
        elif tgt and fill.order_id == tgt.broker_order_id:
            # Target filled: cancel SL
            if sl:
                sl.status = "cancelled"
            logger.info("Bracket target hit, cancelling SL")


@register_order_type("cover")
class CoverOrderHandler(OrderTypeHandler):
    """Cover order: entry + stop loss (2 linked legs).

    On entry fill: places SL leg.
    On SL fill: order complete.
    """

    async def place(self, params: dict[str, Any]) -> list[OrderLeg]:
        group_id = str(uuid.uuid4())[:8]
        entry = OrderLeg(
            leg_id=f"{group_id}-entry",
            symbol=params["symbol"],
            side=params["side"],
            quantity=params["quantity"],
            price=params.get("price", 0.0),
            order_type=params.get("order_type", "MARKET"),
            role="entry",
        )
        stop_loss = OrderLeg(
            leg_id=f"{group_id}-sl",
            symbol=params["symbol"],
            side="SELL" if params["side"] == "BUY" else "BUY",
            quantity=params["quantity"],
            price=params["stop_loss"],
            order_type="SL",
            role="stop_loss",
            status="pending",
        )
        logger.info(
            "Cover order created: %s %s %d SL=%.2f",
            params["symbol"], params["side"], params["quantity"], params["stop_loss"],
        )
        return [entry, stop_loss]

    async def on_fill(self, fill: FillRecord, legs: list[OrderLeg]) -> None:
        entry = next((l for l in legs if l.role == "entry"), None)
        sl = next((l for l in legs if l.role == "stop_loss"), None)
        if entry and fill.order_id == entry.broker_order_id and sl:
            sl.status = "active"
            logger.info("Cover entry filled, activating SL")


@register_order_type("gtt")
class GTTOrderHandler(OrderTypeHandler):
    """Good-Till-Triggered: monitors trigger price, then places order.

    The GTT stays dormant until the trigger price is hit, at which point
    the actual order leg is placed.
    """

    async def place(self, params: dict[str, Any]) -> list[OrderLeg]:
        group_id = str(uuid.uuid4())[:8]
        trigger = OrderLeg(
            leg_id=f"{group_id}-trigger",
            symbol=params["symbol"],
            side=params.get("side", "BUY"),
            quantity=params.get("quantity", 0),
            price=params["trigger_price"],
            order_type="GTT_TRIGGER",
            role="entry",
            status="watching",
            metadata={"actual_order": params.get("order", {})},
        )
        logger.info(
            "GTT order created: %s trigger @ %.2f",
            params["symbol"], params["trigger_price"],
        )
        return [trigger]

    async def on_fill(self, fill: FillRecord, legs: list[OrderLeg]) -> None:
        # GTT doesn't have a traditional fill -- trigger converts to actual order
        pass
