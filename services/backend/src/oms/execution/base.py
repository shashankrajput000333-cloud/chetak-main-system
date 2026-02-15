"""BrokerExecutionBase ABC and execution adapter registry.

This module defines the Open/Closed extension point for broker order execution.
Each broker (Fyers, Zerodha, Upstox, Shoonya, etc.) implements this ABC and
registers itself via the ``@register_execution_adapter`` decorator.

The ``OrderRouter`` selects the best adapter at runtime based on broker health,
latency, and strategy preference, then delegates via the uniform interface.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from ..models import FillRecord, ManagedOrder

logger = logging.getLogger(__name__)

__all__ = [
    "BrokerExecutionBase",
    "BrokerOrderAck",
    "EXECUTION_REGISTRY",
    "register_execution_adapter",
    "get_execution_adapter",
]


# ---------------------------------------------------------------------------
# Data transfer objects
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class BrokerOrderAck:
    """Acknowledgement returned by a broker after placing an order."""

    broker_order_id: str
    status: str  # "accepted", "rejected", "pending"
    message: str = ""
    raw: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class BrokerPosition:
    """Position snapshot from a broker."""

    symbol: str
    quantity: int
    avg_price: float
    pnl: float = 0.0
    broker_data: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Abstract Base Class
# ---------------------------------------------------------------------------


class BrokerExecutionBase(ABC):
    """Interface for broker order execution adapters.

    Subclasses must implement all abstract methods.  The adapter is responsible
    for translating internal ``ManagedOrder`` objects into broker-specific API
    calls and returning standardised results.

    Lifecycle:
        initialize(credentials) -> place_order / cancel_order / ... -> shutdown()
    """

    name: str = "base"

    @abstractmethod
    async def initialize(self, credentials: dict[str, str]) -> None:
        """Initialize the broker connection with API credentials."""
        ...

    @abstractmethod
    async def place_order(self, order: ManagedOrder) -> BrokerOrderAck:
        """Place an order with the broker and return acknowledgement."""
        ...

    @abstractmethod
    async def cancel_order(self, broker_order_id: str) -> bool:
        """Cancel an existing order. Return True if successfully cancelled."""
        ...

    @abstractmethod
    async def get_order_status(self, broker_order_id: str) -> str:
        """Get the current status of a broker order.

        Returns one of: 'open', 'partial', 'filled', 'cancelled', 'rejected'.
        """
        ...

    @abstractmethod
    async def get_positions(self) -> list[BrokerPosition]:
        """Get all open positions from the broker."""
        ...

    @abstractmethod
    async def get_fills(self, broker_order_id: str) -> list[FillRecord]:
        """Get fill records for a specific order."""
        ...

    async def shutdown(self) -> None:
        """Gracefully shutdown the broker connection. Override if needed."""
        pass


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

EXECUTION_REGISTRY: dict[str, type[BrokerExecutionBase]] = {}


def register_execution_adapter(name: str):
    """Decorator to register a broker execution adapter.

    Usage::

        @register_execution_adapter("fyers")
        class FyersExecution(BrokerExecutionBase):
            ...
    """

    def decorator(cls: type[BrokerExecutionBase]) -> type[BrokerExecutionBase]:
        if not issubclass(cls, BrokerExecutionBase):
            raise TypeError(
                f"{cls.__name__} must extend BrokerExecutionBase to be registered"
            )
        if name in EXECUTION_REGISTRY:
            logger.warning(
                "Overwriting execution adapter '%s' (%s -> %s)",
                name,
                EXECUTION_REGISTRY[name].__name__,
                cls.__name__,
            )
        EXECUTION_REGISTRY[name] = cls
        cls.name = name
        logger.debug("Registered execution adapter: %s -> %s", name, cls.__name__)
        return cls

    return decorator


def get_execution_adapter(name: str) -> type[BrokerExecutionBase]:
    """Retrieve a registered execution adapter class by broker name.

    Raises:
        KeyError: If the adapter is not registered.
    """
    if name not in EXECUTION_REGISTRY:
        available = ", ".join(sorted(EXECUTION_REGISTRY.keys())) or "(none)"
        raise KeyError(
            f"Execution adapter '{name}' not registered. Available: {available}"
        )
    return EXECUTION_REGISTRY[name]
