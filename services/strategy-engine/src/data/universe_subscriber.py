"""UniverseSubscriber — reads L1 universe rankings from Redis.

Brain polls ``universe:top20:{date}`` from Redis DB 3 at pre-market
and every 15 minutes during market hours. Provides the current
active symbol list for tick subscriptions and strategy evaluation.

QCLAW: Q-Adapter layer (Redis read).
"""
from __future__ import annotations

import json
import logging
from datetime import date

logger = logging.getLogger(__name__)


class UniverseSubscriber:
    """Reads universe top-20 from Redis DB 3.

    Usage::

        subscriber = UniverseSubscriber()
        await subscriber.refresh(redis_manager)
        symbols = subscriber.get_top_symbols()
    """

    def __init__(self, default_symbols: list[str] | None = None) -> None:
        self._top_symbols: list[str] = list(default_symbols or [])
        self._last_refresh_date: str = ""
        self._full_rankings: list[dict] = []

    @property
    def top_symbols(self) -> list[str]:
        """Current top-20 symbols."""
        return list(self._top_symbols)

    @property
    def has_rankings(self) -> bool:
        """Whether rankings have been loaded at least once."""
        return len(self._top_symbols) > 0

    def get_alpha_score(self, symbol: str) -> float | None:
        """Get alpha score for a symbol from full rankings."""
        for entry in self._full_rankings:
            if entry.get("symbol") == symbol:
                return entry.get("alpha_score")
        return None

    async def refresh(self, redis_manager: object, redis_db: int = 3) -> bool:
        """Poll Redis DB 3 for latest universe rankings.

        Parameters
        ----------
        redis_manager:
            RedisManager instance (from chetak-infra-common).
        redis_db:
            Redis DB to read from (default 3).

        Returns
        -------
        True if rankings were updated, False if unchanged or unavailable.
        """
        today = date.today().isoformat()

        try:
            r = await redis_manager.get(redis_db)

            # Read top-20 symbol list
            top20_raw = await r.get(f"universe:top20:{today}")
            if top20_raw is None:
                logger.debug("No universe:top20:%s in Redis", today)
                return False

            top20 = json.loads(top20_raw)
            if not isinstance(top20, list) or not top20:
                return False

            # Read full rankings for alpha scores
            ranked_raw = await r.get(f"universe:ranked:{today}")
            if ranked_raw:
                self._full_rankings = json.loads(ranked_raw)

            if top20 == self._top_symbols and today == self._last_refresh_date:
                return False  # No change

            self._top_symbols = top20
            self._last_refresh_date = today
            logger.info(
                "Universe updated: %d symbols (date=%s)",
                len(top20), today,
            )
            return True

        except Exception:
            logger.warning("Failed to refresh universe rankings", exc_info=True)
            return False

    def reset(self) -> None:
        """Clear cached rankings."""
        self._top_symbols.clear()
        self._full_rankings.clear()
        self._last_refresh_date = ""
