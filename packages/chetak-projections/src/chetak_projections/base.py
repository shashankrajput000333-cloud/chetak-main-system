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
    
    def __init__(self, name: str):
        self.name = name
    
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
