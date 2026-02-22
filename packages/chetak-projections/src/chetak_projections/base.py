"""Base class for all projections."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any
import logging

from chetak_events.base import BaseEvent

logger = logging.getLogger(__name__)


class BaseProjection(ABC):
    """
    Abstract base class for CQRS projections.
    
    A projection listens to events and updates a read-optimized view
    (e.g., in Redis or TimescaleDB).
    """
    
    def __init__(self, name: str, redis_client: redis.Redis | None = None):
        self.name = name
        self.redis = redis_client
    
    async def is_processed(self, event_id: str) -> bool:
        """Check if an event has already been processed by this projection."""
        if not self.redis or not event_id:
            return False
        key = f"projection:processed:{self.name}:{event_id}"
        return await self.redis.exists(key)

    async def mark_processed(self, event_id: str, ttl: int = 86400) -> None:
        """Mark an event as processed by this projection."""
        if not self.redis or not event_id:
            return
        key = f"projection:processed:{self.name}:{event_id}"
        await self.redis.setex(key, ttl, "1")

    @abstractmethod
    async def handle_event(self, event: BaseEvent) -> None:
        """
        Handle an event and update the projection.
        
        Args:
            event: The event to process
        """
        pass
    
    async def reset(self) -> None:
        """
        Reset the projection state.
        
        Useful for replaying events from scratch.
        Default implementation does nothing.
        """
        logger.warning(f"Reset not implemented for projection {self.name}")
