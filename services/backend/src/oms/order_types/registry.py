"""OrderTypeHandler ABC and order type registry.

Complex order types (bracket, cover, GTT, iceberg, TWAP) decompose a single
user intent into multiple broker API calls and manage the linked legs.

Each handler registers via ``@register_order_type("name")`` so the OMS can
dispatch without modification when new order types are added.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from ..models import FillRecord, ManagedOrder

logger = logging.getLogger(__name__)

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
# Registry
# ---------------------------------------------------------------------------

ORDER_TYPE_REGISTRY: dict[str, type[OrderTypeHandler]] = {}


def register_order_type(name: str):
    """Decorator to register an order type handler.

    Usage::

        @register_order_type("bracket")
        class BracketOrderHandler(OrderTypeHandler):
            ...
    """

    def decorator(cls: type[OrderTypeHandler]) -> type[OrderTypeHandler]:
        if not issubclass(cls, OrderTypeHandler):
            raise TypeError(
                f"{cls.__name__} must extend OrderTypeHandler to be registered"
            )
        if name in ORDER_TYPE_REGISTRY:
            logger.warning(
                "Overwriting order type '%s' (%s -> %s)",
                name,
                ORDER_TYPE_REGISTRY[name].__name__,
                cls.__name__,
            )
        ORDER_TYPE_REGISTRY[name] = cls
        cls.name = name
        logger.debug("Registered order type: %s -> %s", name, cls.__name__)
        return cls

    return decorator


def get_order_type_handler(name: str) -> type[OrderTypeHandler]:
    """Retrieve a registered order type handler by name.

    Raises:
        KeyError: If the handler is not registered.
    """
    if name not in ORDER_TYPE_REGISTRY:
        available = ", ".join(sorted(ORDER_TYPE_REGISTRY.keys())) or "(none)"
        raise KeyError(
            f"Order type '{name}' not registered. Available: {available}"
        )
    return ORDER_TYPE_REGISTRY[name]
