"""Common response schemas shared across domains."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class StatusResponse(BaseModel):
    """Generic status response for actions."""
    status: str = "ok"
    message: str = ""


class OverrideResponse(BaseModel):
    status: str = "ok"
    expires_in: str = "24h"


class AlphaAttributionResponse(BaseModel):
    date: str = ""
    attributions: list[dict[str, Any]] = []
    total_alpha: float = 0.0


class BrinsonAttributionResponse(BaseModel):
    period_days: int = 0
    portfolio_return: float = 0.0
    benchmark_return: float = 0.0
    active_return: float = 0.0
    allocation_effect: float = 0.0
    selection_effect: float = 0.0
    interaction_effect: float = 0.0
    sectors: list[dict[str, Any]] = []
