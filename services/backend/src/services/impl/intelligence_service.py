"""Concrete IntelligenceService — AutoPilot leaderboard, allocation, ML comparison."""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from chetak_config_common.clock import now_ms

from ..base import (
    AllocationResult,
    IntelligenceService,
    RedisReader,
    RedisWriter,
)

logger = logging.getLogger(__name__)


class IntelligenceServiceImpl(IntelligenceService):
    """Pure Q-Logic intelligence service.

    All Redis access flows through ``RedisReader``/``RedisWriter`` protocols.
    """

    def __init__(
        self,
        redis_reader: RedisReader | None = None,
        redis_writer: RedisWriter | None = None,
    ) -> None:
        self._reader = redis_reader
        self._writer = redis_writer

    async def get_leaderboard(self, date: str | None = None) -> list[dict[str, Any]]:
        if self._reader is None:
            return []

        import orjson
        date_str = date or datetime.now(UTC).strftime("%Y-%m-%d")
        raw = await self._reader.get(3, f"autopilot:snapshot:{date_str}")
        if not raw:
            return []

        entries = orjson.loads(raw)
        return [
            {
                "rank": i + 1,
                "strategy_type": e.get("strategy_type", ""),
                "symbol": e.get("symbol", ""),
                "blended_sharpe": e.get("blended_sharpe", 0.0),
                "pnl_20d": e.get("pnl_20d", 0.0),
                "win_rate": e.get("win_rate_20d", 0.0),
                "allocation": e.get("allocation", 0.0),
                "active": e.get("active", False),
                "reason": e.get("reason", ""),
            }
            for i, e in enumerate(entries)
        ]

    async def get_allocation(self, date: str | None = None) -> AllocationResult:
        if self._reader is None:
            return AllocationResult(total_budget=500_000, active_capital=0, cash=500_000)

        import orjson
        # Read config for total budget
        config_raw = await self._reader.get(3, "autopilot:config")
        config = orjson.loads(config_raw) if config_raw else {}
        total_budget = config.get("risk_budget", 500_000)

        date_str = date or datetime.now(UTC).strftime("%Y-%m-%d")
        raw = await self._reader.get(3, f"autopilot:snapshot:{date_str}")
        if not raw:
            return AllocationResult(
                total_budget=total_budget, active_capital=0,
                cash=total_budget, by_strategy_type={},
            )

        entries = orjson.loads(raw)
        by_type: dict[str, float] = {}
        active_capital = 0.0
        for e in entries:
            if e.get("active"):
                alloc = e.get("allocation", 0.0)
                st = e.get("strategy_type", "other")
                by_type[st] = by_type.get(st, 0) + alloc
                active_capital += alloc

        return AllocationResult(
            total_budget=total_budget,
            active_capital=round(active_capital, 2),
            cash=round(total_budget - active_capital, 2),
            entries=entries,
            by_strategy_type=by_type,
        )

    async def get_ml_comparison(self) -> list[dict[str, Any]]:
        if self._reader is None:
            return []

        import orjson
        keys = await self._reader.scan_keys(4, "ml:model:*:meta")
        result = []
        for key in keys:
            raw = await self._reader.get(4, key)
            if not raw:
                continue
            data = orjson.loads(raw)
            result.append({
                "symbol": data.get("symbol", ""),
                "champion_model": data.get("champion_model", "none"),
                "accuracy_pct": data.get("accuracy_pct", 0.0),
                "prediction_count": data.get("prediction_count", 0),
                "pnl_attribution": data.get("pnl_attribution", 0.0),
                "challenger": data.get("challenger"),
            })
        return result

    async def get_autopilot_log(self, start: int = 0, limit: int = 50) -> list[dict[str, Any]]:
        if self._reader is None:
            return []

        import orjson
        keys = await self._reader.scan_keys(3, "autopilot:log:*")
        all_entries: list[dict[str, Any]] = []
        for key in keys:
            raw = await self._reader.get(3, key)
            if raw:
                try:
                    entries = orjson.loads(raw)
                    all_entries.extend(entries)
                except Exception:
                    pass

        all_entries.sort(key=lambda e: e.get("timestamp", ""), reverse=True)
        return all_entries[start: start + limit]

    async def create_override(
        self, strategy_type: str, symbol: str, allocation: float,
    ) -> dict[str, Any]:
        if self._writer is None:
            return {"status": "error", "message": "Redis not available"}

        import orjson
        key = f"autopilot:override:{strategy_type}:{symbol}"
        payload = orjson.dumps({
            "active": allocation > 0,
            "allocation": allocation,
            "timestamp": now_ms(),
        }).decode()
        await self._writer.set(3, key, payload, ttl=86400)

        # Publish hot-reload notification
        try:
            msg = orjson.dumps({
                "strategy_type": strategy_type,
                "symbol": symbol,
                "active": allocation > 0,
                "reason": "manual_override",
            }).decode()
            await self._writer.publish(2, "config:strategy_updated", msg)
        except Exception:
            logger.warning("Failed to publish override notification")

        return {"status": "ok", "expires_in": "24h"}

    async def get_config(self) -> dict[str, Any]:
        if self._reader is None:
            return {
                "risk_budget": 500_000, "min_sharpe": 0.3,
                "max_single_pct": 0.30, "max_type_pct": 0.50, "enabled": True,
            }

        import orjson
        raw = await self._reader.get(3, "autopilot:config")
        if not raw:
            return {
                "risk_budget": 500_000, "min_sharpe": 0.3,
                "max_single_pct": 0.30, "max_type_pct": 0.50, "enabled": True,
            }
        return orjson.loads(raw)

    async def update_config(self, **fields: Any) -> dict[str, Any]:
        current = await self.get_config()
        current.update({k: v for k, v in fields.items() if v is not None})

        if self._writer is not None:
            import orjson
            await self._writer.set(3, "autopilot:config", orjson.dumps(current).decode())
        return current
