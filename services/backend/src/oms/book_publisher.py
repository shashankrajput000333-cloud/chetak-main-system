"""BookPublisher -- abstract interface for publishing order book state.

Logic layer uses BookPublisher ABC only.  Concrete RedisBookPublisher
lives in the adapter layer and is injected at startup.

Key pattern: oms:book:{symbol}
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from .models import ManagedOrder

__all__ = ["BookPublisher"]


class BookPublisher(ABC):
    """Abstract interface for order book publication (CLAW Logic layer)."""

    @abstractmethod
    async def publish_order(self, order: ManagedOrder) -> None:
        """Publish/update an order in the book."""
        ...

    @abstractmethod
    async def remove_order(self, symbol: str, order_id: str) -> None:
        """Remove an order from the book."""
        ...
