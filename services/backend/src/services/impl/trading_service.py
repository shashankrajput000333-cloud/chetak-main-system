"""Concrete TradingService — position aggregation, live PnL, latency."""
from __future__ import annotations

import logging
from collections import defaultdict
from typing import Any

from ...core.error_handling import NotFoundError
from ...repositories.base import FillRepository, OrderRepository
from ..base import PositionSummary, RedisReader, TradingService

logger = logging.getLogger(__name__)


class TradingServiceImpl(TradingService):
    """Pure Q-Logic trading service.

    Position aggregation and PnL computation extracted from endpoint handlers.
    OMS gateway accessed via duck-typing (no direct import).
    """

    def __init__(
        self,
        order_repo: OrderRepository,
        fill_repo: FillRepository,
        oms_gateway: Any = None,
        redis_reader: RedisReader | None = None,
    ) -> None:
        self._order_repo = order_repo
        self._fill_repo = fill_repo
        self._gateway = oms_gateway
        self._redis = redis_reader

    async def list_positions(self) -> list[PositionSummary]:
        """Aggregate fills into net positions grouped by symbol:side."""
        fills = await self._fill_repo.list_recent(limit=10_000)
        buckets: dict[str, dict[str, Any]] = defaultdict(lambda: {"qty": 0, "cost": 0.0})

        for f in fills:
            key = f"{f.symbol}:{f.side}"
            buckets[key]["qty"] += f.quantity
            buckets[key]["cost"] += f.price_paisa * f.quantity

        positions = []
        for key, data in buckets.items():
            if data["qty"] <= 0:
                continue
            symbol, side = key.rsplit(":", 1)
            avg_paisa = data["cost"] / data["qty"] if data["qty"] > 0 else 0
            positions.append(PositionSummary(
                symbol=symbol,
                side=side,
                quantity=data["qty"],
                avg_price=round(avg_paisa / 100, 2),
                cost=round(data["cost"] / 100, 2),
            ))
        return positions

    async def get_live_pnl(self) -> dict[str, Any]:
        """Live PnL from OMS gateway orders."""
        if self._gateway is None:
            return {
                "total_pnl": 0.0, "unrealized_pnl": 0.0,
                "open_orders": 0, "filled_orders": 0, "total_orders": 0,
            }

        orders = getattr(self._gateway, "_orders", {})
        open_count = 0
        filled_count = 0

        for order in orders.values():
            status = getattr(order, "status", "")
            if hasattr(status, "value"):
                status = status.value
            if status in ("submitted", "open", "partial"):
                open_count += 1
            elif status == "filled":
                filled_count += 1

        return {
            "total_pnl": 0.0,
            "unrealized_pnl": 0.0,
            "open_orders": open_count,
            "filled_orders": filled_count,
            "total_orders": len(orders),
        }

    async def get_order_latency(self, order_id: str) -> dict[str, Any]:
        """Get latency waterfall for a specific order from OMS gateway."""
        if self._gateway is None:
            raise NotFoundError("Order", order_id)

        orders = getattr(self._gateway, "_orders", {})
        order = orders.get(order_id)
        if order is None:
            raise NotFoundError("Order", order_id)

        waterfall = getattr(order, "latency_waterfall", {})
        oms_received = waterfall.get("oms_received", 0)
        broker_ack = waterfall.get("broker_ack", 0)
        fill_received = waterfall.get("fill_received", 0)

        total = (fill_received - oms_received) if fill_received and oms_received else (
            (broker_ack - oms_received) if broker_ack and oms_received else 0
        )

        return {
            "order_id": order_id,
            "waterfall": waterfall,
            "total_latency_ms": round(total, 1),
        }

    async def get_order_decision(self, order_id: str) -> dict[str, Any]:
        """Get decision context from order metadata."""
        record = await self._order_repo.get_by_id(order_id)
        if record is None:
            raise NotFoundError("Order", order_id)

        # Decision context stored in metadata JSONB
        return {
            "order_id": order_id,
            "strategy_id": record.strategy_id,
            "symbol": record.symbol,
            "side": record.side,
        }
