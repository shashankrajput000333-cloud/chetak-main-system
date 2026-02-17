"""OrderTypeHandler ABC and order type registry.

Complex order types (bracket, cover, GTT, iceberg, TWAP) decompose a single
user intent into multiple broker API calls and manage the linked legs.

Each handler registers via ``@register_order_type("name")`` so the OMS can
dispatch without modification when new order types are added.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from ..models import FillRecord, ManagedOrder

__all__ = [
    "OrderTypeHandler",
    "OrderLeg",
    "ORDER_TYPE_REGISTRY",
    "register_order_type",
    "get_order_type_handler",
]


# ---------------------------------------------------------------------------
# DTOs
# ---------------------------------------------------------------------------


@dataclass(slots=True)
class OrderLeg:
    """A single leg of a multi-leg order."""

    leg_id: str
    symbol: str
    side: str
    quantity: int
    price: float = 0.0
    order_type: str = "LIMIT"
    role: str = "entry"  # entry, stop_loss, target, trailing
    status: str = "pending"
    broker_order_id: str = ""
    metadata: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Abstract Base Class
# ---------------------------------------------------------------------------


class OrderTypeHandler(ABC):
    """Interface for complex/multi-leg order type handlers.

    Subclasses decompose a user's order intent into one or more ``OrderLeg``
    objects and manage them through their lifecycle (placement, fills, cancels).
    """

    name: str = "base"

    @abstractmethod
    async def place(self, params: dict[str, Any]) -> list[OrderLeg]:
        """Decompose order params into legs and initiate placement.

        Args:
            params: Order parameters (symbol, side, qty, prices, etc.)

        Returns:
            List of OrderLeg objects representing the decomposed order.
        """
        ...

    @abstractmethod
    async def on_fill(self, fill: FillRecord, legs: list[OrderLeg]) -> None:
        """Handle a fill event for one of the order's legs.

        May trigger placement of dependent legs (e.g. target + SL after
        bracket entry fill).

        Args:
            fill: The fill event.
            legs: All legs belonging to this order group.
        """
        ...

    async def on_cancel(self, leg_id: str, legs: list[OrderLeg]) -> None:
        """Handle cancellation of one leg. Override to cancel linked legs."""
        pass

    async def on_reject(self, leg_id: str, reason: str, legs: list[OrderLeg]) -> None:
        """Handle rejection of one leg. Override for cleanup logic."""
        pass


# ---------------------------------------------------------------------------
# Registry (backed by chetak_config_common.Registry[T])
# ---------------------------------------------------------------------------

from chetak_config_common.registry import Registry as _Registry

_registry: _Registry[OrderTypeHandler] = _Registry(
    "order type", base_class=OrderTypeHandler
)

# Backward-compat aliases
ORDER_TYPE_REGISTRY = _registry.entries
register_order_type = _registry.register
get_order_type_handler = _registry.get
