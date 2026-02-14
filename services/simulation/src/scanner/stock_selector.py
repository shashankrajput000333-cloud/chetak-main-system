"""StockSelector -- selection logic for strategy universes."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class StockUniverse:
    name: str
    symbols: list[str] = field(default_factory=list)
    max_size: int = 50


class StockSelector:
    """Select stocks for strategy universes based on screening results."""

    def __init__(self, max_universe_size: int = 50):
        self._max_size = max_universe_size
        self._universes: dict[str, StockUniverse] = {}

    def select_top(self, screen_results: list, n: int | None = None) -> list[str]:
        """Select top N symbols from screening results by score."""
        limit = n or self._max_size
        return [r.symbol for r in screen_results[:limit]]

    def create_universe(self, name: str, symbols: list[str]) -> StockUniverse:
        universe = StockUniverse(name=name, symbols=symbols[: self._max_size], max_size=self._max_size)
        self._universes[name] = universe
        return universe

    def get_universe(self, name: str) -> StockUniverse | None:
        return self._universes.get(name)
