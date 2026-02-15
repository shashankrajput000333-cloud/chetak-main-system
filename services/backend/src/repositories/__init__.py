"""Repository layer -- Adapter interfaces for persistence.

Follows CLAW architecture: Logic layer depends on these *interfaces* (ABCs),
Adapter layer provides concrete implementations backed by asyncpg/Redis/etc.

This ensures the Logic layer has zero infrastructure imports and is testable
with in-memory stubs.
"""

from .base import OrderRepository, StrategyRepository, UserRepository
from .postgres import PgOrderRepository, PgStrategyRepository, PgUserRepository

__all__ = [
    # Interfaces (import these in Logic layer)
    "OrderRepository",
    "StrategyRepository",
    "UserRepository",
    # Concrete implementations (wire these at startup)
    "PgOrderRepository",
    "PgStrategyRepository",
    "PgUserRepository",
]
