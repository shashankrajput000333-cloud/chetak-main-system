"""SubscriptionCoordinator -- coordinate symbol subscriptions with MDF.

When a strategy is deployed, it needs specific symbols subscribed on
the Market Data Feed (Pod 4). This coordinator:
  * Tracks which symbols are needed by which strategies
  * Avoids duplicate subscriptions
  * Delegates subscribe/unsubscribe to a pluggable FeedAdapter
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections import defaultdict

logger = logging.getLogger(__name__)


class FeedAdapter(ABC):
    """Adapter interface for feed processor communication.

    Implementations may use gRPC, REST, or in-process calls.
    """

    @abstractmethod
    async def subscribe(self, symbols: list[str]) -> None:
        """Subscribe to market data for the given symbols."""

    @abstractmethod
    async def unsubscribe(self, symbols: list[str]) -> None:
        """Unsubscribe from market data for the given symbols."""


class LoggingFeedAdapter(FeedAdapter):
    """Default adapter that logs subscription changes (no-op for feed)."""

    async def subscribe(self, symbols: list[str]) -> None:
        logger.info("Feed subscribe requested: %s", symbols)

    async def unsubscribe(self, symbols: list[str]) -> None:
        logger.info("Feed unsubscribe requested: %s", symbols)


class SubscriptionCoordinator:
    def __init__(self, feed_adapter: FeedAdapter | None = None) -> None:
        self._symbol_refs: dict[str, set[str]] = defaultdict(set)  # symbol -> set of strategy_ids
        self._strategy_symbols: dict[str, set[str]] = {}  # strategy_id -> set of symbols
        self._feed: FeedAdapter = feed_adapter or LoggingFeedAdapter()

    async def subscribe(self, strategy_id: str, symbols: list[str]) -> list[str]:
        new_symbols: list[str] = []
        self._strategy_symbols[strategy_id] = set(symbols)
        for sym in symbols:
            was_empty = len(self._symbol_refs[sym]) == 0
            self._symbol_refs[sym].add(strategy_id)
            if was_empty:
                new_symbols.append(sym)
        if new_symbols:
            logger.info("New subscriptions needed: %s (for %s)", new_symbols, strategy_id)
            await self._feed.subscribe(new_symbols)
        return new_symbols

    async def unsubscribe(self, strategy_id: str) -> list[str]:
        symbols = self._strategy_symbols.pop(strategy_id, set())
        removed: list[str] = []
        for sym in symbols:
            self._symbol_refs[sym].discard(strategy_id)
            if not self._symbol_refs[sym]:
                del self._symbol_refs[sym]
                removed.append(sym)
        if removed:
            logger.info("Symbols no longer needed: %s (from %s)", removed, strategy_id)
            await self._feed.unsubscribe(removed)
        return removed

    @property
    def active_symbols(self) -> list[str]:
        return list(self._symbol_refs.keys())

    @property
    def total_subscriptions(self) -> int:
        return len(self._symbol_refs)
