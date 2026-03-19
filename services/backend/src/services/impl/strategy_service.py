"""Concrete StrategyService — manages strategy CRUD, versioning, hot-reload."""
from __future__ import annotations

import logging
import uuid
from typing import Any

from ...core.error_handling import NotFoundError
from ...repositories.base import StrategyRecord, StrategyRepository, TradeLogRepository
from ..base import (
    PnLSummary,
    RedisReader,
    RedisWriter,
    StrategyDetail,
    StrategyService,
)

logger = logging.getLogger(__name__)


def _record_to_detail(r: StrategyRecord) -> StrategyDetail:
    return StrategyDetail(
        strategy_id=r.strategy_id,
        name=r.name,
        strategy_type=r.strategy_type,
        symbols=r.symbols,
        params=r.params,
        enabled=r.enabled,
        risk_budget=r.risk_budget,
        max_position_size=r.max_position_size,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


class StrategyServiceImpl(StrategyService):
    """Pure Q-Logic strategy management.

    Takes repository ABCs and Redis protocols via constructor.
    ZERO direct infra imports (redis, asyncpg, kafka).
    """

    def __init__(
        self,
        strategy_repo: StrategyRepository,
        trade_log_repo: TradeLogRepository,
        redis_reader: RedisReader | None = None,
        redis_writer: RedisWriter | None = None,
    ) -> None:
        self._repo = strategy_repo
        self._trade_log_repo = trade_log_repo
        self._redis_reader = redis_reader
        self._redis_writer = redis_writer

    async def list_strategies(self, *, enabled: bool | None = None) -> list[StrategyDetail]:
        records = await self._repo.list_strategies(enabled=enabled)
        return [_record_to_detail(r) for r in records]

    async def get_strategy(self, strategy_id: str) -> StrategyDetail:
        record = await self._repo.get_by_id(strategy_id)
        if not record:
            raise NotFoundError("Strategy", strategy_id)
        return _record_to_detail(record)

    async def create_strategy(self, name: str, strategy_type: str, **kwargs: Any) -> StrategyDetail:
        record = StrategyRecord(
            strategy_id=str(uuid.uuid4()),
            name=name,
            strategy_type=strategy_type,
            symbols=kwargs.get("symbols", []),
            params=kwargs.get("params", {}),
            enabled=True,
            risk_budget=kwargs.get("risk_budget", 50_000.0),
            max_position_size=kwargs.get("max_position_size", 100),
        )
        await self._repo.insert(record)
        return _record_to_detail(record)

    async def update_strategy(self, strategy_id: str, **fields: Any) -> StrategyDetail:
        record = await self._repo.get_by_id(strategy_id)
        if not record:
            raise NotFoundError("Strategy", strategy_id)

        update_fields = {k: v for k, v in fields.items() if v is not None}
        if update_fields:
            await self._repo.update(strategy_id, **update_fields)

            # Publish hot-reload signal
            if self._redis_writer is not None:
                try:
                    import orjson
                    await self._redis_writer.publish(
                        2,
                        "config:strategy_updated",
                        orjson.dumps({"strategy_id": strategy_id, "params": update_fields}).decode(),
                    )
                except Exception:
                    logger.warning("Failed to publish config update for %s", strategy_id)

        updated = await self._repo.get_by_id(strategy_id)
        return _record_to_detail(updated)  # type: ignore[arg-type]

    async def delete_strategy(self, strategy_id: str) -> None:
        record = await self._repo.get_by_id(strategy_id)
        if not record:
            raise NotFoundError("Strategy", strategy_id)
        await self._repo.delete(strategy_id)

    async def enable_strategy(self, strategy_id: str) -> StrategyDetail:
        return await self.update_strategy(strategy_id, enabled=True)

    async def disable_strategy(self, strategy_id: str) -> StrategyDetail:
        return await self.update_strategy(strategy_id, enabled=False)

    async def get_strategy_metrics(self, strategy_id: str) -> PnLSummary:
        """Compute PnL metrics from trade log entries."""
        record = await self._repo.get_by_id(strategy_id)
        if not record:
            raise NotFoundError("Strategy", strategy_id)

        trades = await self._trade_log_repo.list_trades(strategy_id=strategy_id, limit=10_000)
        total_pnl = 0.0
        winning = 0
        losing = 0

        for t in trades:
            net = t.fill_price * t.quantity - t.total_charges
            pnl = net if t.side == "sell" else -net
            total_pnl += pnl
            if pnl > 0:
                winning += 1
            elif pnl < 0:
                losing += 1

        total = len(trades)
        win_rate = (winning / total * 100) if total > 0 else 0.0
        return PnLSummary(
            strategy_id=strategy_id,
            total_pnl=round(total_pnl, 2),
            trade_count=total,
            win_count=winning,
            loss_count=losing,
            win_rate=round(win_rate, 2),
        )

    async def get_regime_performance(self, strategy_id: str) -> list[dict[str, Any]]:
        """Read regime performance from Redis perf store."""
        record = await self._repo.get_by_id(strategy_id)
        if not record:
            raise NotFoundError("Strategy", strategy_id)

        if self._redis_reader is None:
            return []

        try:
            raw = await self._redis_reader.get(2, f"perf:{strategy_id}:regime")
            if raw:
                import orjson
                data = orjson.loads(raw)
                return [
                    {
                        "regime": e.get("regime", "unknown"),
                        "trades": int(e.get("trades", 0)),
                        "win_rate": round(float(e.get("win_rate", 0.0)), 2),
                        "total_pnl": round(float(e.get("total_pnl", 0.0)), 2),
                    }
                    for e in data.get("regimes", [])
                ]
        except Exception:
            logger.warning("get_regime_performance Redis read failed for %s", strategy_id)
        return []
