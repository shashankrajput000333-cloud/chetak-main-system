"""Position and order reconciliation -- syncs OMS state with broker state.

Handles two critical scenarios:
1. **Startup reconciliation**: On service restart, fetch positions and open orders
   from all connected brokers, compare with OMS/DB state, emit discrepancy alerts.
2. **Periodic reconciliation**: Every 5 minutes during market hours, detect drift
   between OMS positions and broker positions.

This module is Logic layer -- broker access is injected via the OrderRouter
and execution adapters. DB access is injected via repository callbacks.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "ReconciliationEngine",
    "PositionDiscrepancy",
    "OrderDiscrepancy",
    "ReconciliationReport",
]


class DiscrepancyType(str, Enum):
    POSITION_MISMATCH = "position_mismatch"     # Qty differs between OMS and broker
    POSITION_MISSING_OMS = "position_missing_oms"  # Broker has position, OMS doesn't
    POSITION_MISSING_BROKER = "position_missing_broker"  # OMS has position, broker doesn't
    ORDER_FILLED_WHILE_DOWN = "order_filled_while_down"  # Order filled during downtime
    ORDER_PARTIALLY_FILLED = "order_partially_filled"    # Partial fill missed
    ORDER_UNKNOWN = "order_unknown"              # Broker has order OMS doesn't know about
    ORDER_STATE_MISMATCH = "order_state_mismatch"  # Status differs


class DiscrepancySeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class PositionDiscrepancy:
    """A discrepancy between OMS and broker position state."""
    symbol: str
    broker: str
    discrepancy_type: DiscrepancyType
    severity: DiscrepancySeverity
    oms_qty: int = 0
    broker_qty: int = 0
    oms_avg_price: Decimal = Decimal("0")
    broker_avg_price: float = 0.0
    message: str = ""
    timestamp_ms: int = field(default_factory=lambda: int(time.time() * 1000))


@dataclass
class OrderDiscrepancy:
    """A discrepancy between OMS and broker order state."""
    order_id: str
    broker_order_id: str
    broker: str
    discrepancy_type: DiscrepancyType
    severity: DiscrepancySeverity
    oms_status: str = ""
    broker_status: str = ""
    message: str = ""
    timestamp_ms: int = field(default_factory=lambda: int(time.time() * 1000))


@dataclass
class ReconciliationReport:
    """Summary of a reconciliation run."""
    position_discrepancies: list[PositionDiscrepancy] = field(default_factory=list)
    order_discrepancies: list[OrderDiscrepancy] = field(default_factory=list)
    brokers_checked: list[str] = field(default_factory=list)
    duration_ms: int = 0
    timestamp_ms: int = field(default_factory=lambda: int(time.time() * 1000))

    @property
    def has_critical(self) -> bool:
        return any(
            d.severity == DiscrepancySeverity.CRITICAL
            for d in self.position_discrepancies + self.order_discrepancies  # type: ignore[operator]
        )

    @property
    def total_discrepancies(self) -> int:
        return len(self.position_discrepancies) + len(self.order_discrepancies)


# Type alias for alert callback
AlertCallback = Callable[[str, dict[str, Any]], Coroutine[Any, Any, None]]


class ReconciliationEngine:
    """Reconciles OMS state with broker state.

    Dependencies are injected via ``configure()`` to keep this class testable
    and free of infrastructure imports.
    """

    def __init__(self) -> None:
        self._alert_cb: AlertCallback | None = None
        self._is_running: bool = False
        self._last_report: ReconciliationReport | None = None
        self._periodic_task: asyncio.Task[None] | None = None

    def configure(self, alert_cb: AlertCallback | None = None) -> None:
        """Wire dependencies."""
        self._alert_cb = alert_cb

    @property
    def last_report(self) -> ReconciliationReport | None:
        return self._last_report

    async def reconcile_positions(
        self,
        broker_positions: dict[str, list[dict[str, Any]]],
        oms_positions: dict[str, dict[str, Any]],
    ) -> list[PositionDiscrepancy]:
        """Compare broker positions with OMS positions.

        Args:
            broker_positions: {broker_name: [{symbol, quantity, avg_price, pnl}]}
            oms_positions: {symbol: {quantity, avg_price}} from OMS/DB
        """
        discrepancies: list[PositionDiscrepancy] = []

        # Build a unified view of broker positions per symbol
        broker_by_symbol: dict[str, list[tuple[str, int, float]]] = {}
        for broker_name, positions in broker_positions.items():
            for pos in positions:
                symbol = pos.get("symbol", "")
                qty = int(pos.get("quantity", 0))
                if qty == 0:
                    continue
                broker_by_symbol.setdefault(symbol, []).append(
                    (broker_name, qty, float(pos.get("avg_price", 0)))
                )

        # Check broker positions against OMS
        for symbol, broker_entries in broker_by_symbol.items():
            total_broker_qty = sum(qty for _, qty, _ in broker_entries)
            broker_name = broker_entries[0][0]  # Use first broker for reporting
            broker_avg = broker_entries[0][2]

            oms_pos = oms_positions.get(symbol)
            if oms_pos is None:
                discrepancies.append(PositionDiscrepancy(
                    symbol=symbol,
                    broker=broker_name,
                    discrepancy_type=DiscrepancyType.POSITION_MISSING_OMS,
                    severity=DiscrepancySeverity.CRITICAL,
                    broker_qty=total_broker_qty,
                    broker_avg_price=broker_avg,
                    message=f"Broker has {total_broker_qty} qty, OMS has no record",
                ))
                continue

            oms_qty = int(oms_pos.get("quantity", 0))
            if oms_qty != total_broker_qty:
                severity = (
                    DiscrepancySeverity.CRITICAL
                    if abs(oms_qty - total_broker_qty) > max(abs(oms_qty), 1) * 0.1
                    else DiscrepancySeverity.WARNING
                )
                discrepancies.append(PositionDiscrepancy(
                    symbol=symbol,
                    broker=broker_name,
                    discrepancy_type=DiscrepancyType.POSITION_MISMATCH,
                    severity=severity,
                    oms_qty=oms_qty,
                    broker_qty=total_broker_qty,
                    oms_avg_price=Decimal(str(oms_pos.get("avg_price", 0))),
                    broker_avg_price=broker_avg,
                    message=f"Qty mismatch: OMS={oms_qty}, broker={total_broker_qty}",
                ))

        # Check for OMS positions not on broker
        all_broker_symbols = set(broker_by_symbol.keys())
        for symbol, oms_pos in oms_positions.items():
            oms_qty = int(oms_pos.get("quantity", 0))
            if oms_qty != 0 and symbol not in all_broker_symbols:
                discrepancies.append(PositionDiscrepancy(
                    symbol=symbol,
                    broker="unknown",
                    discrepancy_type=DiscrepancyType.POSITION_MISSING_BROKER,
                    severity=DiscrepancySeverity.WARNING,
                    oms_qty=oms_qty,
                    oms_avg_price=Decimal(str(oms_pos.get("avg_price", 0))),
                    message=f"OMS has {oms_qty} qty, no broker position found",
                ))

        return discrepancies

    async def reconcile_orders(
        self,
        broker_orders: dict[str, list[dict[str, Any]]],
        oms_open_orders: list[dict[str, Any]],
    ) -> list[OrderDiscrepancy]:
        """Compare broker open/recent orders with OMS open orders.

        Args:
            broker_orders: {broker_name: [{broker_order_id, status, symbol, qty}]}
            oms_open_orders: [{order_id, broker_order_id, status, symbol}] from OMS
        """
        discrepancies: list[OrderDiscrepancy] = []

        # Build lookup from broker_order_id -> OMS order
        oms_by_broker_id: dict[str, dict[str, Any]] = {}
        for o in oms_open_orders:
            bid = o.get("broker_order_id", "")
            if bid:
                oms_by_broker_id[bid] = o

        # Check broker orders against OMS
        for broker_name, orders in broker_orders.items():
            for bo in orders:
                broker_order_id = str(bo.get("broker_order_id", bo.get("order_id", "")))
                broker_status = str(bo.get("status", "")).lower()

                oms_order = oms_by_broker_id.get(broker_order_id)
                if oms_order is None:
                    discrepancies.append(OrderDiscrepancy(
                        order_id="",
                        broker_order_id=broker_order_id,
                        broker=broker_name,
                        discrepancy_type=DiscrepancyType.ORDER_UNKNOWN,
                        severity=DiscrepancySeverity.WARNING,
                        broker_status=broker_status,
                        message=f"Broker has order {broker_order_id}, OMS has no record",
                    ))
                    continue

                oms_status = str(oms_order.get("status", "")).lower()

                # Detect filled-while-down
                if broker_status == "filled" and oms_status in ("submitted", "open", "new"):
                    discrepancies.append(OrderDiscrepancy(
                        order_id=oms_order.get("order_id", ""),
                        broker_order_id=broker_order_id,
                        broker=broker_name,
                        discrepancy_type=DiscrepancyType.ORDER_FILLED_WHILE_DOWN,
                        severity=DiscrepancySeverity.CRITICAL,
                        oms_status=oms_status,
                        broker_status=broker_status,
                        message="Order filled at broker while OMS was down",
                    ))
                elif broker_status == "partial" and oms_status in ("submitted", "open", "new"):
                    discrepancies.append(OrderDiscrepancy(
                        order_id=oms_order.get("order_id", ""),
                        broker_order_id=broker_order_id,
                        broker=broker_name,
                        discrepancy_type=DiscrepancyType.ORDER_PARTIALLY_FILLED,
                        severity=DiscrepancySeverity.CRITICAL,
                        oms_status=oms_status,
                        broker_status=broker_status,
                        message="Order partially filled at broker, OMS not updated",
                    ))
                elif broker_status != oms_status and broker_status not in ("open",):
                    discrepancies.append(OrderDiscrepancy(
                        order_id=oms_order.get("order_id", ""),
                        broker_order_id=broker_order_id,
                        broker=broker_name,
                        discrepancy_type=DiscrepancyType.ORDER_STATE_MISMATCH,
                        severity=DiscrepancySeverity.WARNING,
                        oms_status=oms_status,
                        broker_status=broker_status,
                        message=f"State mismatch: OMS={oms_status}, broker={broker_status}",
                    ))

        return discrepancies

    async def run_full_reconciliation(
        self,
        broker_positions: dict[str, list[dict[str, Any]]],
        oms_positions: dict[str, dict[str, Any]],
        broker_orders: dict[str, list[dict[str, Any]]],
        oms_open_orders: list[dict[str, Any]],
    ) -> ReconciliationReport:
        """Run a complete reconciliation cycle."""
        start = time.monotonic()

        pos_discrepancies, order_discrepancies = await asyncio.gather(
            self.reconcile_positions(broker_positions, oms_positions),
            self.reconcile_orders(broker_orders, oms_open_orders),
        )

        duration_ms = int((time.monotonic() - start) * 1000)
        report = ReconciliationReport(
            position_discrepancies=pos_discrepancies,
            order_discrepancies=order_discrepancies,
            brokers_checked=list(broker_positions.keys()),
            duration_ms=duration_ms,
        )
        self._last_report = report

        if report.total_discrepancies > 0:
            logger.warning(
                "Reconciliation found %d discrepancies (critical=%s) in %dms",
                report.total_discrepancies, report.has_critical, duration_ms,
            )
            if self._alert_cb and report.has_critical:
                await self._alert_cb("reconciliation_critical", {
                    "total": report.total_discrepancies,
                    "positions": len(pos_discrepancies),
                    "orders": len(order_discrepancies),
                })
        else:
            logger.info("Reconciliation clean: %d brokers checked in %dms",
                        len(report.brokers_checked), duration_ms)

        return report

    async def start_periodic(
        self,
        fetch_broker_data_cb: Callable[[], Coroutine[Any, Any, tuple[
            dict[str, list[dict[str, Any]]],
            dict[str, dict[str, Any]],
            dict[str, list[dict[str, Any]]],
            list[dict[str, Any]],
        ]]],
        interval_seconds: int = 300,
    ) -> None:
        """Start periodic reconciliation (every interval_seconds during market hours)."""
        self._is_running = True

        async def _loop() -> None:
            while self._is_running:
                try:
                    if _is_market_hours():
                        data = await fetch_broker_data_cb()
                        await self.run_full_reconciliation(*data)
                    else:
                        logger.debug("Skipping reconciliation: outside market hours")
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("Periodic reconciliation failed")
                await asyncio.sleep(interval_seconds)

        self._periodic_task = asyncio.create_task(_loop(), name="reconciliation-periodic")

    async def stop_periodic(self) -> None:
        """Stop the periodic reconciliation task."""
        self._is_running = False
        if self._periodic_task is not None:
            self._periodic_task.cancel()
            try:
                await self._periodic_task
            except asyncio.CancelledError:
                pass
            self._periodic_task = None


def _is_market_hours() -> bool:
    """Check if current IST time is within NSE market hours (9:00 - 15:30)."""
    import datetime
    import zoneinfo

    try:
        ist = zoneinfo.ZoneInfo("Asia/Kolkata")
    except Exception:
        # Fallback: assume UTC+5:30
        ist = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

    now = datetime.datetime.now(ist)
    if now.weekday() >= 5:  # Saturday, Sunday
        return False
    market_open = now.replace(hour=9, minute=0, second=0, microsecond=0)
    market_close = now.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= now <= market_close
