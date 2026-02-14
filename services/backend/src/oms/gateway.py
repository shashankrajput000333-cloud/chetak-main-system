"""OMSGateway -- public facade for the Order Management System.

All external interactions with OMS go through this gateway.
Internally delegates to OrderRouter, OrderLifecycle, FillTracker.
"""
from __future__ import annotations

import logging
import uuid

from chetak_models.order import OrderAck, OrderRequest

from .models import ManagedOrder, OrderStatus

logger = logging.getLogger(__name__)

__all__ = ["OMSGateway"]


class OMSGateway:
    def __init__(self) -> None:
        self._orders: dict[str, ManagedOrder] = {}  # order_id -> ManagedOrder
        self._symbol_orders: dict[str, list[str]] = {}  # symbol -> [order_ids]

    async def submit_order(self, request: OrderRequest) -> OrderAck:
        order_id = str(uuid.uuid4())
        managed = ManagedOrder(order_id=order_id, request=request)
        self._orders[order_id] = managed
        self._symbol_orders.setdefault(request.symbol, []).append(order_id)
        logger.info(
            "Order submitted: %s %s %s qty=%d",
            order_id,
            request.symbol,
            request.side.value,
            request.quantity,
        )
        # Return acknowledgement
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=request.idempotency_key,
            status="accepted",
        )

    async def cancel_order(self, order_id: str, reason: str = "user_cancel") -> OrderAck:
        managed = self._orders.get(order_id)
        if not managed:
            return OrderAck(
                order_id=order_id,
                strategy_id="",
                symbol="",
                idempotency_key="",
                status="rejected",
                reason="order not found",
            )
        managed.status = OrderStatus.CANCELLED
        return OrderAck(
            order_id=order_id,
            strategy_id=managed.request.strategy_id,
            symbol=managed.request.symbol,
            idempotency_key=managed.request.idempotency_key,
            status="cancelled",
            reason=reason,
        )

    def get_order(self, order_id: str) -> ManagedOrder | None:
        return self._orders.get(order_id)

    def get_open_orders(self, symbol: str | None = None) -> list[ManagedOrder]:
        if symbol:
            ids = self._symbol_orders.get(symbol, [])
            return [
                self._orders[oid]
                for oid in ids
                if self._orders[oid].status
                in (OrderStatus.NEW, OrderStatus.SUBMITTED, OrderStatus.PARTIAL)
            ]
        return [
            o
            for o in self._orders.values()
            if o.status in (OrderStatus.NEW, OrderStatus.SUBMITTED, OrderStatus.PARTIAL)
        ]

    @property
    def total_orders(self) -> int:
        return len(self._orders)
