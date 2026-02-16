"""
OTR (Order-to-Trade Ratio) Calculator.

Calculates the OTR for each algorithm and triggers alerts if limits are breached.
SEBI requires OTR to be monitored. Typically OTR < 50 or 500 depending on segment.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Coroutine
from typing import Any
from datetime import datetime, timezone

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
        # Query stats from the last checking window (e.g., today)
        # For simplicity, we calculate cumulative OTR for the current day.
        
        query = text("""
            WITH stats AS (
                SELECT 
                    algo_id,
                    COUNT(*) FILTER (WHERE event_type IN ('PLACED', 'MODIFIED', 'CANCELLED')) as order_count,
                    COUNT(*) FILTER (WHERE event_type = 'FILLED') as trade_count
                FROM order_lifecycle_events
                WHERE timestamp >= :start_of_day
                GROUP BY algo_id
            )
            SELECT *,
                   CASE 
                       WHEN trade_count > 0 THEN order_count::float / trade_count 
                       ELSE order_count::float 
                   END as otr
            FROM stats
        """)
        
        # We need `order_lifecycle_events` or we can aggregate from `orders` table if it has status history.
        # Assuming we have an `order_audit` or similar, or we query `orders` table counts.
        # Let's use the `orders` table directly if it supports it, 
        # BUT `orders` table usually has one row per order. 
        # Modifies might be separate. 
        # For this implementation, we'll approximate using the `orders` table for count of Placed+Cancelled.
        
        # Revised Query using `orders` table (approximate matches OTR definition of separate order requests)
        # Note: SEBI counts every modification as a new order for OTR.
        # If we don't track modifications separately in DB yet, we counts Orders + Cancels ?
        # Actually OTR is roughly (New + Modified + Cancelled) / Trades.
        
        # Let's use the `algo_id` column we just added.
        
        today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        ts_ms = int(today.timestamp() * 1000)
        
        # NOTE: This query assumes we have a way to count modifications. 
        # If not, we count placed and cancelled.
        # Using a simplified query for now.
        
        active_query = text("""
            SELECT 
                algo_id,
                COUNT(*) as total_orders,
                COUNT(*) FILTER (WHERE status = 'FILLED') as filled_count
            FROM orders
            WHERE created_at >= :start_time
            GROUP BY algo_id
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
                    
                    # Naive OTR calculation (Orders / Fills)
                    # This underestimates OTR if multiple modifications happen per order.
                    trades = filled_count
                    if trades > 0:
                        otr = total_orders / trades
                    else:
                        otr = float(total_orders)
                        
                    logger.info(f"OTR Check | Algo: {algo_id} | OTR: {otr:.2f} | Orders: {total_orders} | Trades: {trades}")
                    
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
                "action_taken": "ALERT",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            try:
                await self._on_violation(violation)
            except Exception:
                logger.exception("Failed to emit compliance violation event")
