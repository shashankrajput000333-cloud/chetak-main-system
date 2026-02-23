"""BrokerExecutionBase ABC and execution adapter registry.

This module defines the Open/Closed extension point for broker order execution.
Each broker (Fyers, Zerodha, Upstox, Shoonya, etc.) implements this ABC and
registers itself via the ``@register_execution_adapter`` decorator.

The ``OrderRouter`` selects the best adapter at runtime based on broker health,
latency, and strategy preference, then delegates via the uniform interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from ..models import FillRecord, ManagedOrder

__all__ = [
    "BrokerExecutionBase",
    "BrokerFunds",
    "BrokerOrderAck",
    "BrokerPosition",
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


@dataclass(frozen=True, slots=True)
class BrokerFunds:
    """Account funds/margin snapshot from a broker."""

    available_cash: float
    used_margin: float
    total_balance: float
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

    async def modify_order(
        self, broker_order_id: str, changes: dict[str, Any]
    ) -> BrokerOrderAck:
        """Modify a pending order (quantity, price, trigger_price, order_type).

        Override in adapters that support order modification.
        Default: raises ``NotImplementedError`` (caller falls back to cancel+replace).
        """
        raise NotImplementedError(f"{type(self).__name__} does not support modify_order")

    async def get_holdings(self) -> list[BrokerPosition]:
        """Get delivery holdings (CNC equity).

        Override in adapters that support holdings queries.
        Default: raises ``NotImplementedError``.
        """
        raise NotImplementedError(f"{type(self).__name__} does not support get_holdings")

    async def get_funds(self) -> BrokerFunds:
        """Get account funds/margin from the broker.

        Override in adapters that support fund queries.
        Default: raises ``NotImplementedError``.
        """
        raise NotImplementedError(f"{type(self).__name__} does not support get_funds")

    async def get_order_book(self) -> list[dict[str, Any]]:
        """Get all orders for the current trading day.

        Override in adapters that support full order book queries.
        Default: raises ``NotImplementedError``.
        """
        raise NotImplementedError(f"{type(self).__name__} does not support get_order_book")

    async def position_convert(
        self, symbol: str, qty: int, from_product: str, to_product: str
    ) -> bool:
        """Convert position product type (MIS/CNC/NRML).

        Override in adapters that support position conversion.
        Default: raises ``NotImplementedError``.
        """
        raise NotImplementedError(f"{type(self).__name__} does not support position_convert")

    async def get_option_chain(
        self, symbol: str, expiry: str
    ) -> list[dict[str, Any]]:
        """Get option chain data. Override in adapters that support it.

        Default: returns empty list (non-abstract — adapters without
        option chain API simply return no data).
        """
        return []

    async def shutdown(self) -> None:
        """Gracefully shutdown the broker connection. Override if needed."""
        pass


# ---------------------------------------------------------------------------
# Registry (backed by chetak_config_common.Registry[T])
# ---------------------------------------------------------------------------

from chetak_config_common.registry import Registry as _Registry

_registry: _Registry[BrokerExecutionBase] = _Registry(
    "execution adapter", base_class=BrokerExecutionBase
)

# Backward-compat aliases
EXECUTION_REGISTRY = _registry.entries
register_execution_adapter = _registry.register
get_execution_adapter = _registry.get
