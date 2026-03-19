"""SubscriptionManager — dynamic tick subscription based on L1 rankings.

Polls ``universe:top20:{date}`` from Redis DB 3 every 15 min. Computes
diff between current subscriptions and new top-20. Never unsubscribes
symbols with open positions.

QCLAW: Q-Adapter layer (Redis read + subscription management).
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class SubscriptionManager:
    """Manage tick subscriptions based on universe rankings."""

    def __init__(self, current: set[str] | None = None) -> None:
        self._current: set[str] = set(current or set())

    @property
    def current_subscriptions(self) -> set[str]:
        return set(self._current)

    def compute_diff(
        self,
        new_top20: set[str],
        open_positions: set[str] | None = None,
    ) -> tuple[set[str], set[str]]:
        """Compute subscribe/unsubscribe diff with position protection.

        Parameters
        ----------
        new_top20:
            New set of top-20 symbols from L1 ranking.
        open_positions:
            Symbols with open positions (never unsubscribe these).

        Returns
        -------
        (to_subscribe, to_unsubscribe) — sets of symbols.
        """
        positions = open_positions or set()

        to_subscribe = new_top20 - self._current
        candidates_unsub = self._current - new_top20

        # Never unsubscribe symbols with open positions
        to_unsubscribe = candidates_unsub - positions

        return to_subscribe, to_unsubscribe

    def apply_diff(
        self,
        to_subscribe: set[str],
        to_unsubscribe: set[str],
    ) -> None:
        """Apply subscription changes."""
        self._current -= to_unsubscribe
        self._current |= to_subscribe

        if to_subscribe:
            logger.info("Subscribed: %s", to_subscribe)
        if to_unsubscribe:
            logger.info("Unsubscribed: %s", to_unsubscribe)
