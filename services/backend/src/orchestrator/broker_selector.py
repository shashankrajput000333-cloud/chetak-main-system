"""BrokerSelector -- weighted broker selection for order routing.

Scores brokers based on:
  * Latency (lower is better)
  * Error rate (lower is better)
  * Cost (lower is better)
  * User preference
"""
from __future__ import annotations
import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass(slots=True)
class BrokerScore:
    broker: str
    score: float
    latency_ms: float = 0.0
    error_rate: float = 0.0
    cost_factor: float = 1.0

class BrokerSelector:
    def __init__(self):
        self._scores: dict[str, BrokerScore] = {}
        self._preferences: dict[str, str] = {}  # strategy_id -> preferred broker
    
    def update_score(self, broker: str, latency_ms: float, error_rate: float, cost_factor: float = 1.0) -> None:
        # Higher score = better (max 100)
        latency_score = max(0, 100 - latency_ms / 10)
        error_score = max(0, 100 - error_rate * 1000)
        cost_score = max(0, 100 - (cost_factor - 1) * 100)
        total = latency_score * 0.4 + error_score * 0.4 + cost_score * 0.2
        self._scores[broker] = BrokerScore(broker=broker, score=total, latency_ms=latency_ms, error_rate=error_rate, cost_factor=cost_factor)
    
    def select(self, strategy_id: str | None = None, symbol: str | None = None) -> str | None:
        # Check preference first
        if strategy_id and strategy_id in self._preferences:
            return self._preferences[strategy_id]
        # Return highest scored broker
        if not self._scores:
            return None
        return max(self._scores.values(), key=lambda s: s.score).broker
    
    def set_preference(self, strategy_id: str, broker: str) -> None:
        self._preferences[strategy_id] = broker
