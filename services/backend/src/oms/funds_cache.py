"""Broker funds cache with TTL — replaces hardcoded capital values.

QCLAW: Q-Logic layer (no infrastructure imports).

When no broker data is available, returns the configured default capital.
Stale data (past TTL) returns last known value rather than default —
better to use slightly outdated real data than a hardcoded default.
"""
from __future__ import annotations

import logging
import time

logger = logging.getLogger(__name__)


class FundsCache:
    """Caches broker funds with configurable TTL.

    Thread-safe for reads (single writer expected from periodic fetch task).
    """

    def __init__(self, default_capital: float = 2_000_000.0, ttl_seconds: float = 900.0) -> None:
        self._default = default_capital
        self._ttl = ttl_seconds
        self._available_cash: float | None = None
        self._used_margin: float = 0.0
        self._total_balance: float = 0.0
        self._last_update: float = 0.0

    @property
    def available_capital(self) -> float:
        """Return broker-reported available cash, or default if never fetched."""
        if self._available_cash is not None:
            return self._available_cash
        return self._default

    @property
    def is_stale(self) -> bool:
        """True if cache has never been populated or TTL has expired."""
        if self._last_update == 0.0:
            return True
        return (time.monotonic() - self._last_update) >= self._ttl

    def update(self, available_cash: float, used_margin: float, total_balance: float) -> None:
        """Update cache with fresh broker funds data."""
        self._available_cash = available_cash
        self._used_margin = used_margin
        self._total_balance = total_balance
        self._last_update = time.monotonic()
        logger.info("Funds cache updated: available=%.2f, margin=%.2f", available_cash, used_margin)
