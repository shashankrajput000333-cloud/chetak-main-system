"""SEBI algo_id validation -- ensures only APPROVED algos can submit orders.

Loads approved algo_ids from the ``algo_registry`` DB table into an
in-memory cache with a configurable TTL (default 60 s).  The special
value ``LEGACY_MANUAL`` is always permitted so that manually-entered
orders are never blocked.

This is an **Adapter-layer** component: it depends on the ``Database``
infrastructure class and must NOT be imported from the Logic layer.
"""
from __future__ import annotations

import logging
import time

from ...core.database import Database

logger = logging.getLogger(__name__)

__all__ = ["AlgoRegistryValidator"]

# algo_id that is always allowed regardless of DB state
_ALWAYS_ALLOWED = frozenset({"LEGACY_MANUAL"})

_DEFAULT_CACHE_TTL_S = 60.0

_FETCH_APPROVED_SQL = (
    "SELECT algo_id FROM algo_registry WHERE approval_status = 'APPROVED'"
)


class AlgoRegistryValidator:
    """Validate algo_id against the SEBI algo registry.

    Parameters
    ----------
    db:
        The ``Database`` wrapper providing an asyncpg connection pool.
    cache_ttl:
        How many seconds to cache the approved set before querying DB
        again.  Defaults to 60.
    """

    def __init__(self, db: Database, cache_ttl: float = _DEFAULT_CACHE_TTL_S) -> None:
        self._db = db
        self._cache_ttl = cache_ttl
        self._approved: frozenset[str] = frozenset()
        self._last_refresh: float = 0.0

    # ── Public API ────────────────────────────────────────────────────

    async def validate(self, algo_id: str) -> tuple[bool, str]:
        """Check whether *algo_id* is approved for order submission.

        Returns
        -------
        (is_valid, reason)
            ``(True, "")`` when the algo is approved or always-allowed.
            ``(False, "<explanation>")`` when the algo is missing or not
            approved.
        """
        if algo_id in _ALWAYS_ALLOWED:
            return True, ""

        await self._ensure_cache_fresh()

        if algo_id in self._approved:
            return True, ""

        return False, f"algo_id not approved: {algo_id}"

    async def refresh(self) -> None:
        """Force-reload the approved algo set from the database."""
        try:
            rows = await self._db.fetch(_FETCH_APPROVED_SQL)
            self._approved = frozenset(row["algo_id"] for row in rows)
            self._last_refresh = time.monotonic()
            logger.info(
                "AlgoRegistryValidator refreshed: %d approved algos",
                len(self._approved),
            )
        except Exception:
            logger.exception("Failed to refresh algo registry cache")
            # Keep stale cache rather than blocking all orders

    # ── Internals ─────────────────────────────────────────────────────

    async def _ensure_cache_fresh(self) -> None:
        """Refresh the cache if the TTL has elapsed."""
        now = time.monotonic()
        if now - self._last_refresh >= self._cache_ttl:
            await self.refresh()
