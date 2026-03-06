"""
OTR (Order-to-Trade Ratio) Calculator.

Calculates the OTR for each algorithm and triggers alerts if limits are breached.
SEBI requires OTR to be monitored. Typically OTR < 50 or 500 depending on segment.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

logger = logging.getLogger(__name__)

# Type alias for the violation callback.
# Accepts a dict payload and returns an awaitable.
OnViolationCallback = Callable[[dict[str, Any]], Coroutine[Any, Any, None]]


class OTRCalculator:
    """
    Calculates Order-to-Trade Ratio (OTR) for different algorithms.

    Formula: OTR = (Orders + Modifications + Cancellations) / Trades

    If Trades == 0:
        OTR = Orders (if Orders > limit)

    Alerts are triggered if OTR exceeds defined thresholds.
    """

    def __init__(
        self,
        db_engine: AsyncEngine,
        on_violation: OnViolationCallback | None = None,
    ):
        self.db_engine = db_engine
        self._on_violation = on_violation

        # OTR Limits (Example default)
        self.otr_limit = 50.0
        self.check_interval_seconds = 60  # Check every minute

    async def run_loop(self) -> None:
        """Run the monitoring loop."""
        logger.info("Starting OTR Calculator loop...")
        try:
            while True:
                await self.calculate_all()
                await asyncio.sleep(self.check_interval_seconds)
        except asyncio.CancelledError:
            logger.info("OTR Calculator loop cancelled")

    async def calculate_all(self) -> None:
        """Calculate OTR for all active algos."""
        # Calculate cumulative OTR for the current day using the orders table.
        # SEBI formula: OTR = (Orders + Modifications + Cancellations) / Trades
        # We count all orders as numerator (includes cancelled) and add
        # modification events from order_state_log if available.
        today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)

        active_query = text("""
            SELECT
                o.strategy_id as algo_id,
                COUNT(*) as total_orders,
                COUNT(*) FILTER (WHERE o.status = 'cancelled') as cancel_count,
                COUNT(*) FILTER (WHERE o.status = 'filled') as filled_count,
                COALESCE(m.mod_count, 0) as modification_count
            FROM orders o
            LEFT JOIN LATERAL (
                SELECT COUNT(*) as mod_count
                FROM order_state_log sl
                WHERE sl.order_id = o.order_id
                  AND sl.to_state = 'modified'
                  AND sl.created_at >= :start_time
            ) m ON true
            WHERE o.created_at >= :start_time
              AND o.strategy_id IS NOT NULL
            GROUP BY o.strategy_id, m.mod_count
        """)

        try:
            async with self.db_engine.connect() as conn:
                # Timestamptz comparison
                result = await conn.execute(active_query, {"start_time": today})

                rows = result.fetchall()
                for row in rows:
                    algo_id = row.algo_id
                    total_orders = row.total_orders
                    filled_count = row.filled_count
                    modification_count = row.modification_count

                    # SEBI OTR = (Orders + Modifications + Cancellations) / Trades
                    # total_orders already includes cancelled; add modifications
                    numerator = total_orders + modification_count
                    trades = filled_count
                    if trades > 0:
                        otr = numerator / trades
                    else:
                        otr = float(numerator)

                    logger.info(
                        f"OTR Check | Algo: {algo_id} | OTR: {otr:.2f} | "
                        f"Orders: {total_orders} | Mods: {modification_count} | Trades: {trades}"
                    )

                    if otr > self.otr_limit and total_orders > 10: # Minimum sample size
                        await self._alert_violation(algo_id, otr, total_orders, trades)

        except Exception as e:
            logger.error(f"Error calculating OTR: {e}")

    async def _alert_violation(self, algo_id: str, otr: float, orders: int, trades: int) -> None:
        """Trigger an alert for OTR violation.

        Logs the violation and, if a callback is configured, emits a
        ``ComplianceViolationEvent``-style dict so the caller can publish
        it to Kafka (or any other transport) without coupling this Logic
        layer to infrastructure.
        """
        logger.warning(
            "OTR VIOLATION DETECTED",
            extra={
                "algo_id": algo_id,
                "otr": otr,
                "limit": self.otr_limit,
                "orders": orders,
                "trades": trades,
            },
        )

        # Emit compliance violation event via callback (QCLAW: no direct
        # Kafka imports in the Logic layer).
        if self._on_violation:
            violation: dict[str, Any] = {
                "event_type": "ComplianceViolation",
                "violation_type": "OTR_BREACH",
                "severity": "HIGH",
                "algo_id": algo_id,
                "otr_value": otr,
                "otr_limit": self.otr_limit,
                "order_count": orders,
                "trade_count": trades,
                "action_taken": "HALT_ALGO",
                "timestamp": datetime.now(UTC).isoformat(),
            }
            try:
                await self._on_violation(violation)
            except Exception:
                logger.exception("Failed to emit compliance violation event")
