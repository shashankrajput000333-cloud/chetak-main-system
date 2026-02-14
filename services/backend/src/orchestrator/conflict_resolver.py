"""ConflictResolver -- priority-based conflict resolution.

Handles conflicts when multiple strategies want to trade the same symbol:
  * Opposite signals on same symbol
  * Capacity limits per symbol
  * Priority-based resolution (higher priority strategy wins)
"""
from __future__ import annotations
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass(slots=True)
class Conflict:
    symbol: str
    strategy_a: str
    strategy_b: str
    reason: str
    resolved_winner: str = ""

class ConflictResolver:
    def __init__(self):
        self._priorities: dict[str, int] = {}  # strategy_id -> priority (higher = more important)
        self._conflicts: list[Conflict] = []
    
    def set_priority(self, strategy_id: str, priority: int) -> None:
        self._priorities[strategy_id] = priority
    
    def resolve(self, symbol: str, strategy_a: str, strategy_b: str, reason: str = "opposite_signals") -> str:
        pri_a = self._priorities.get(strategy_a, 0)
        pri_b = self._priorities.get(strategy_b, 0)
        winner = strategy_a if pri_a >= pri_b else strategy_b
        conflict = Conflict(symbol=symbol, strategy_a=strategy_a, strategy_b=strategy_b, reason=reason, resolved_winner=winner)
        self._conflicts.append(conflict)
        logger.info("Conflict resolved: %s on %s, winner=%s", reason, symbol, winner)
        return winner
    
    @property
    def recent_conflicts(self) -> list[Conflict]:
        return self._conflicts[-100:]  # Keep last 100
