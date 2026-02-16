"""SubscriptionCoordinator -- coordinate symbol subscriptions with MDF.

When a strategy is deployed, it needs specific symbols subscribed on
the Market Data Feed (Pod 4). This coordinator:
  * Tracks which symbols are needed by which strategies
  * Avoids duplicate subscriptions
  * Delegates subscribe/unsubscribe to a pluggable FeedAdapter

Ref-counting is done via Redis SADD/SREM when a Redis client is
provided, ensuring multi-instance safety.  Falls back to in-memory
``defaultdict(set)`` when Redis is ``None`` (unit tests / single
instance).
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from collections import defaultdict

from redis.asyncio import Redis

logger = logging.getLogger(__name__)

_KEY_PREFIX = "sub:sym:"        # sub:sym:{symbol} -> set of strategy_ids
_STRAT_KEY_PREFIX = "sub:strat:"  # sub:strat:{strategy_id} -> set of symbols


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
    def __init__(
        self,
        feed_adapter: FeedAdapter | None = None,
        redis: Redis | None = None,
    ) -> None:
        self._feed: FeedAdapter = feed_adapter or LoggingFeedAdapter()
        self._redis = redis

        # In-memory fallback (used when redis is None)
        self._symbol_refs: dict[str, set[str]] = defaultdict(set)
        self._strategy_symbols: dict[str, set[str]] = {}

    # ── Public API ────────────────────────────────────────────────────

    async def subscribe(self, strategy_id: str, symbols: list[str]) -> list[str]:
        """Subscribe *strategy_id* to *symbols*.  Returns newly-subscribed symbols."""
        if self._redis is not None:
            return await self._subscribe_redis(strategy_id, symbols)
        return await self._subscribe_memory(strategy_id, symbols)

    async def unsubscribe(self, strategy_id: str) -> list[str]:
        """Unsubscribe *strategy_id* from all its symbols.  Returns released symbols."""
        if self._redis is not None:
            return await self._unsubscribe_redis(strategy_id)
        return await self._unsubscribe_memory(strategy_id)

    @property
    def active_symbols(self) -> list[str]:
        """Return list of currently subscribed symbols (in-memory only)."""
        return list(self._symbol_refs.keys())

    @property
    def total_subscriptions(self) -> int:
        return len(self._symbol_refs)

    # ── Redis-backed (multi-instance safe) ────────────────────────────

    async def _subscribe_redis(self, strategy_id: str, symbols: list[str]) -> list[str]:
        assert self._redis is not None
        new_symbols: list[str] = []

        pipe = self._redis.pipeline(transaction=True)
        # Record which symbols this strategy uses
        strat_key = f"{_STRAT_KEY_PREFIX}{strategy_id}"
        pipe.delete(strat_key)
        if symbols:
            pipe.sadd(strat_key, *symbols)

        # For each symbol, atomically add strategy_id to its ref set
        for sym in symbols:
            pipe.sadd(f"{_KEY_PREFIX}{sym}", strategy_id)
        await pipe.execute()

        # Check which symbols are newly subscribed (ref-count was 0 before)
        # SADD returns 1 if the member was new; we use SCARD to detect first subscriber
        for sym in symbols:
            count = await self._redis.scard(f"{_KEY_PREFIX}{sym}")
            if count == 1:
                new_symbols.append(sym)

        if new_symbols:
            logger.info("New subscriptions needed: %s (for %s)", new_symbols, strategy_id)
            await self._feed.subscribe(new_symbols)
        return new_symbols

    async def _unsubscribe_redis(self, strategy_id: str) -> list[str]:
        assert self._redis is not None
        strat_key = f"{_STRAT_KEY_PREFIX}{strategy_id}"
        symbols_bytes = await self._redis.smembers(strat_key)
        symbols = [s.decode() if isinstance(s, bytes) else s for s in symbols_bytes]

        removed: list[str] = []
        pipe = self._redis.pipeline(transaction=True)
        pipe.delete(strat_key)
        for sym in symbols:
            pipe.srem(f"{_KEY_PREFIX}{sym}", strategy_id)
        await pipe.execute()

        # Check which symbols now have zero subscribers
        for sym in symbols:
            count = await self._redis.scard(f"{_KEY_PREFIX}{sym}")
            if count == 0:
                await self._redis.delete(f"{_KEY_PREFIX}{sym}")
                removed.append(sym)

        if removed:
            logger.info("Symbols no longer needed: %s (from %s)", removed, strategy_id)
            await self._feed.unsubscribe(removed)
        return removed

    # ── In-memory fallback (single instance / tests) ──────────────────

    async def _subscribe_memory(self, strategy_id: str, symbols: list[str]) -> list[str]:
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

    async def _unsubscribe_memory(self, strategy_id: str) -> list[str]:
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
