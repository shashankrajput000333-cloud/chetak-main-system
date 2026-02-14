"""SubscriptionCoordinator -- coordinate symbol subscriptions with MDF.

When a strategy is deployed, it needs specific symbols subscribed on
the Market Data Feed (Pod 4). This coordinator:
  * Tracks which symbols are needed by which strategies
  * Avoids duplicate subscriptions
  * Sends gRPC subscribe/unsubscribe requests to Feed Processor
"""
from __future__ import annotations
import logging
from collections import defaultdict

logger = logging.getLogger(__name__)

class SubscriptionCoordinator:
    def __init__(self):
        self._symbol_refs: dict[str, set[str]] = defaultdict(set)  # symbol -> set of strategy_ids
        self._strategy_symbols: dict[str, set[str]] = {}  # strategy_id -> set of symbols
    
    async def subscribe(self, strategy_id: str, symbols: list[str]) -> list[str]:
        new_symbols = []
        self._strategy_symbols[strategy_id] = set(symbols)
        for sym in symbols:
            was_empty = len(self._symbol_refs[sym]) == 0
            self._symbol_refs[sym].add(strategy_id)
            if was_empty:
                new_symbols.append(sym)
        if new_symbols:
            logger.info("New subscriptions needed: %s (for %s)", new_symbols, strategy_id)
            # TODO: Send gRPC subscribe to Feed Processor
        return new_symbols
    
    async def unsubscribe(self, strategy_id: str) -> list[str]:
        symbols = self._strategy_symbols.pop(strategy_id, set())
        removed = []
        for sym in symbols:
            self._symbol_refs[sym].discard(strategy_id)
            if not self._symbol_refs[sym]:
                del self._symbol_refs[sym]
                removed.append(sym)
        if removed:
            logger.info("Symbols no longer needed: %s (from %s)", removed, strategy_id)
            # TODO: Send gRPC unsubscribe to Feed Processor
        return removed
    
    @property
    def active_symbols(self) -> list[str]:
        return list(self._symbol_refs.keys())
    
    @property
    def total_subscriptions(self) -> int:
        return len(self._symbol_refs)
