"""PolicyLoader: reads risk_policies from TimescaleDB, caches for 60 seconds.

Source: DOMAIN_ANALYSIS.md R3
"""

from __future__ import annotations

import time
from typing import Any, Protocol

from chetak_risk_common.policy import RiskPolicy, RiskThresholds


class DatabaseConnection(Protocol):
    """Protocol for database query execution (injected at runtime)."""

    async def fetch(self, query: str, *args: Any) -> list[dict[str, Any]]:
        ...


class PolicyLoader:
    """Loads risk policies from TimescaleDB and caches them.

    Both Pod 5 (OMS) and Pod 6 (Engine) create an instance of this class
    and call load_policies() every 60 seconds.
    """

    CACHE_TTL_SEC = 60.0
    QUERY = """
        SELECT scope, scope_id,
               max_position_size, max_drawdown_pct, max_loss_per_trade,
               daily_loss_limit, max_price_deviation_pct, max_exposure_inr,
               duplicate_order_window_ms,
               rate_limit_per_sec, global_rate_limit_per_sec,
               per_broker_rate_limit_per_sec, max_order_value_inr,
               max_concurrent_orders,
               enforce_market_hours, market_open_time, market_close_time,
               market_hours_buffer_min, kill_switch_enabled
        FROM risk_policies
        WHERE is_active = TRUE
    """

    def __init__(self) -> None:
        self._cache: dict[str, RiskPolicy] = {}
        self._last_load: float = 0.0

    @property
    def is_stale(self) -> bool:
        return time.monotonic() - self._last_load > self.CACHE_TTL_SEC

    def get_policy(self, scope: str = "global", scope_id: str | None = None) -> RiskPolicy:
        """Get cached policy. Returns default if not loaded yet."""
        key = f"{scope}:{scope_id or ''}"
        return self._cache.get(key, RiskPolicy())

    async def load_policies(self, db: DatabaseConnection) -> int:
        """Reload all active policies from database. Returns count loaded."""
        rows = await db.fetch(self.QUERY)
        new_cache: dict[str, RiskPolicy] = {}

        for row in rows:
            engine = RiskThresholds(
                max_position_size=row.get("max_position_size", 1000),
                max_drawdown_pct=row.get("max_drawdown_pct", 5.0),
                max_loss_per_trade=row.get("max_loss_per_trade", 5000.0),
                daily_loss_limit=row.get("daily_loss_limit", 25000.0),
                max_price_deviation_pct=row.get("max_price_deviation_pct", 5.0),
                max_exposure_inr=row.get("max_exposure_inr", 2_000_000.0),
                duplicate_order_window_ms=row.get("duplicate_order_window_ms", 1000),
            )
            policy = RiskPolicy(
                scope=row.get("scope", "global"),
                scope_id=row.get("scope_id"),
                engine=engine,
                rate_limit_per_sec=row.get("rate_limit_per_sec", 10),
                global_rate_limit_per_sec=row.get("global_rate_limit_per_sec", 20),
                per_broker_rate_limit_per_sec=row.get("per_broker_rate_limit_per_sec", 5),
                max_order_value_inr=row.get("max_order_value_inr", 500_000.0),
                max_concurrent_orders=row.get("max_concurrent_orders", 100),
                enforce_market_hours=row.get("enforce_market_hours", True),
                market_open_time=str(row.get("market_open_time", "09:15:00")),
                market_close_time=str(row.get("market_close_time", "15:30:00")),
                market_hours_buffer_min=row.get("market_hours_buffer_min", 5),
                kill_switch_enabled=row.get("kill_switch_enabled", True),
            )
            key = f"{policy.scope}:{policy.scope_id or ''}"
            new_cache[key] = policy

        self._cache = new_cache
        self._last_load = time.monotonic()
        return len(new_cache)
