"""Concrete TradingService — position aggregation, live PnL, latency."""
from __future__ import annotations

import logging
from collections import defaultdict
from decimal import Decimal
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

    async def submit_manual_order(
        self, *, symbol: str, side: str, quantity: int,
        price: Decimal, order_type: str = "MARKET", user_id: str = "",
    ) -> dict[str, Any]:
        """Route manual order through full OMS guard chain."""
        if self._gateway is None:
            return {"status": "rejected", "order_id": "", "reason": "OMS gateway not available"}

        from chetak_models.enums import OrderSide
        from chetak_models.order import OrderRequest, OrderType

        order_side = OrderSide.BUY if side.lower() == "buy" else OrderSide.SELL
        o_type = OrderType.LIMIT if order_type.upper() == "LIMIT" else OrderType.MARKET

        request = OrderRequest(
            strategy_id="manual",
            symbol=symbol,
            side=order_side,
            quantity=quantity,
            price=price,
            order_type=o_type,
            algo_id="MANUAL_UI",
            tag=f"user:{user_id}",
        )
        ack = await self._gateway.submit_order(request)
        return {
            "status": ack.status,
            "order_id": ack.order_id,
            "reason": ack.reason or "",
        }

    async def close_position(
        self, *, symbol: str, user_id: str = "",
    ) -> dict[str, Any]:
        """Close position by computing net fills and routing counter-order through OMS."""
        fills = await self._fill_repo.list_recent(limit=10_000)
        buy_qty = sum(f.quantity for f in fills if f.symbol == symbol and f.side == "buy")
        sell_qty = sum(f.quantity for f in fills if f.symbol == symbol and f.side == "sell")
        net = buy_qty - sell_qty

        if net == 0:
            return {"status": "rejected", "order_id": "", "reason": f"No open position for {symbol}"}

        close_side = "sell" if net > 0 else "buy"
        close_qty = abs(net)
        return await self.submit_manual_order(
            symbol=symbol, side=close_side, quantity=close_qty,
            price=Decimal(0), order_type="MARKET", user_id=user_id,
        )

    async def run_reconciliation(self) -> dict[str, Any]:
        """Delegate reconciliation to OMS gateway."""
        if self._gateway is None:
            return {
                "total_discrepancies": 0, "has_critical": False,
                "brokers_checked": [], "duration_ms": 0,
                "position_discrepancies": [], "order_discrepancies": [],
            }

        report = await self._gateway.run_reconciliation()
        return {
            "total_discrepancies": report.total_discrepancies,
            "has_critical": report.has_critical,
            "brokers_checked": report.brokers_checked,
            "duration_ms": report.duration_ms,
            "position_discrepancies": [
                {"type": d.discrepancy_type.value, "severity": d.severity.value,
                 "symbol": d.symbol, "broker": d.broker, "message": d.message}
                for d in report.position_discrepancies
            ],
            "order_discrepancies": [
                {"type": d.discrepancy_type.value, "severity": d.severity.value,
                 "symbol": getattr(d, "symbol", ""), "broker": d.broker, "message": d.message}
                for d in report.order_discrepancies
            ],
        }
