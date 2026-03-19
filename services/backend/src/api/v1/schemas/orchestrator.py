"""Response schemas for orchestrator endpoints."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class StrategyActionResponse(BaseModel):
    status: str = "ok"
    strategy_id: str = ""
    message: str = ""


class OrchestratorStatusResponse(BaseModel):
    engine_connected: bool = False
    strategies: list[dict[str, Any]] = []
    subscriptions: list[str] = []
    conflicts: list[str] = []
    total_strategies: int = 0
