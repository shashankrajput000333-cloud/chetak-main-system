"""OMS Gateway ABC -- single entry point for all OMS operations.

Two implementations:
- LocalOMSGateway: in-process (default, OMS_MODE=local)
- GrpcOMSGateway: remote stub (OMS_MODE=remote, future)

Toggled via OMS_MODE environment variable.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from chetak_models.order import OrderAck, OrderRequest

from .models import ManagedOrder

__all__ = ["OMSGateway"]


class OMSGateway(ABC):
    """Abstract base for OMS operations.

    All external interactions with the Order Management System go through
    a concrete implementation of this gateway.
    """

    # ── Order submission ──────────────────────────────────────────────

    @abstractmethod
    async def submit_order(self, request: OrderRequest) -> OrderAck:
        """Accept an order request, validate, route to broker, and return ack.

        Idempotency: if the request carries an ``idempotency_key`` that has
        already been processed, the original OrderAck is returned immediately
        without creating a duplicate order.
        """

    # ── Cancellation ──────────────────────────────────────────────────

    @abstractmethod
    async def cancel_order(self, order_id: str, reason: str = "user_cancel") -> OrderAck:
        """Cancel an existing order and return acknowledgement."""

    # ── Fills ─────────────────────────────────────────────────────────

    @abstractmethod
    async def record_fill(
        self,
        order_id: str,
        fill_qty: int,
        fill_price: float,
        broker_fill_id: str = "",
        fees: float = 0.0,
    ) -> None:
        """Record a fill event for an order."""

    # ── Queries ───────────────────────────────────────────────────────

    @abstractmethod
    def get_order(self, order_id: str) -> ManagedOrder | None:
        """Get order by ID."""

    @abstractmethod
    def get_open_orders(self, symbol: str | None = None) -> list[ManagedOrder]:
        """Get open orders, optionally filtered by symbol."""

    @property
    @abstractmethod
    def total_orders(self) -> int:
        """Total number of orders tracked by this gateway."""

    @property
    def order_router(self):
        """Return the OrderRouter instance for advanced order routing.

        Default returns None -- subclasses override when router is available.
        """
        return None
