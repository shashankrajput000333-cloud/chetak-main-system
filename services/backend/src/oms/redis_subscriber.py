"""OrderSubscriber -- abstract interface for receiving order requests.

Logic layer uses OrderSubscriber ABC only.  Concrete RedisOrderSubscriber
lives in the adapter layer and is injected at startup.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable

from chetak_models.order import OrderRequest

__all__ = ["OrderSubscriber"]


class OrderSubscriber(ABC):
    """Abstract interface for order subscription (CLAW Logic layer)."""

    @abstractmethod
    async def start(self, callback: Callable[[OrderRequest], Awaitable[None]]) -> None:
        """Start listening for order requests and invoke callback for each."""
        ...

    @abstractmethod
    async def stop(self) -> None:
        """Stop listening."""
        ...
