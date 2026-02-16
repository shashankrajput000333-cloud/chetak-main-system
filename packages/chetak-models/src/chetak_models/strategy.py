"""Strategy configuration and state DTOs."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class StrategyState(str, Enum):
    PENDING = "pending"
    DEPLOYING = "deploying"
    ACTIVE = "active"
    PAUSED = "paused"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass(slots=True)
class StrategyConfig:
    """Deployment configuration injected into a strategy instance."""

    strategy_id: str
    name: str
    strategy_type: str  # registry key: "ema_crossover", "momentum", etc.
    symbols: list[str]
    params: dict[str, Any] = field(default_factory=dict)
    risk_budget: float = 50_000.0
    max_position_size: int = 100
    enabled: bool = True
    algo_id: str = "LEGACY_MANUAL"  # SEBI-registered algo ID for this strategy
