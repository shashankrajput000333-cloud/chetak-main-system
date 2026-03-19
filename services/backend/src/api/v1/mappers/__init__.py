"""DTO Mapper Layer — converts service DTOs to API response models.

Each mapper module handles one domain:

    from src.api.v1.mappers.strategy_mapper import to_strategy_response
    from src.api.v1.mappers.analytics_mapper import to_drawdown_response

Mappers are pure functions (no I/O, no side effects).
"""
from __future__ import annotations
