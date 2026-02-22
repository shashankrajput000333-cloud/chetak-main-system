"""Historical P&L view projection using TimescaleDB."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from chetak_events import (
    BaseEvent,
    PositionClosedEvent,
)
from ..base import BaseProjection

logger = logging.getLogger(__name__)


class PnLView(BaseProjection):
    """
    Maintains historical P&L records in TimescaleDB.
    
    Table: historical_pnl
    Columns: time, user_id, symbol, realized_pnl, holding_seconds
    """
    
    def __init__(self, db_engine: AsyncEngine, redis_client: redis.Redis):
        super().__init__("PnLView", redis_client)
        self.db = db_engine
    
    async def handle_event(self, event: BaseEvent) -> None:
        """Dispatch event to specific handlers with idempotency guard."""
        if not event.event_id:
            logger.warning("Event missing event_id, processing without idempotency guard")
        elif await self.is_processed(event.event_id):
            logger.debug("Event %s already processed by PnLView, skipping", event.event_id)
            return

        if isinstance(event, PositionClosedEvent):
            await self._handle_position_closed(event)

        if event.event_id:
            await self.mark_processed(event.event_id)
    
    async def _handle_position_closed(self, event: PositionClosedEvent) -> None:
        """Record realized P&L from closed position."""
        query = text("""
            INSERT INTO historical_pnl (
                time, user_id, symbol, realized_pnl, 
                entry_price, exit_price, holding_seconds
            ) VALUES (
                to_timestamp(:timestamp / 1000.0),
                :user_id,
                :symbol,
                :realized_pnl,
                :entry_price,
                :exit_price,
                :holding_seconds
            )
        """)
        
        async with self.db.begin() as conn:
            await conn.execute(query, {
                "timestamp": event.timestamp,
                "user_id": event.user_id,
                "symbol": event.symbol,
                "realized_pnl": event.realized_pnl,
                "entry_price": event.entry_price,
                "exit_price": event.exit_price,
                "holding_seconds": event.holding_period_ms / 1000.0,
            })

        logger.info(
            "Recorded historical P&L",
            user_id=event.user_id,
            symbol=event.symbol,
            pnl=event.realized_pnl,
        )

    async def get_daily_pnl(self, user_id: str, date: str) -> float:
        """Get total realized P&L for a specific date."""
        query = text("""
            SELECT SUM(realized_pnl)
            FROM historical_pnl
            WHERE user_id = :user_id
            AND time::date = :date::date
        """)
        
        async with self.db.connect() as conn:
            result = await conn.execute(query, {"user_id": user_id, "date": date})
            total = result.scalar()
            return float(total) if total else 0.0
