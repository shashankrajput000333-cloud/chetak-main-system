"""Real-time position view projection using Redis."""

from __future__ import annotations

from decimal import Decimal
import logging
from typing import Any

import redis.asyncio as redis

from chetak_events import (
    BaseEvent,
    OrderFilledEvent,
    PositionUpdatedEvent,
    PositionClosedEvent,
)
from ..base import BaseProjection

logger = logging.getLogger(__name__)


class PositionView(BaseProjection):
    """
    Maintains real-time position state in Redis.
    
    Key structure:
    - positions:{user_id} -> Hash[symbol, quantity]
    - position_details:{user_id}:{symbol} -> Hash[details]
    """
    
    def __init__(self, redis_client: redis.Redis):
        super().__init__("PositionView", redis_client)
    
    async def handle_event(self, event: BaseEvent) -> None:
        """Dispatch event to specific handlers with idempotency guard."""
        if not event.event_id:
            logger.warning("Event missing event_id, processing without idempotency guard")
        elif await self.is_processed(event.event_id):
            logger.debug("Event %s already processed by PositionView, skipping", event.event_id)
            return

        if isinstance(event, OrderFilledEvent):
            await self._handle_order_filled(event)
        elif isinstance(event, PositionUpdatedEvent):
            await self._handle_position_updated(event)
        elif isinstance(event, PositionClosedEvent):
            await self._handle_position_closed(event)
        
        if event.event_id:
            await self.mark_processed(event.event_id)
    
    async def _handle_order_filled(self, event: OrderFilledEvent) -> None:
        """Update position based on order fill."""
        # Note: In a pure event sourcing system, we might rely solely on 
        # PositionUpdatedEvents emitted by a Logic component. 
        # However, for redundancy/speed, we can purely project fills if needed.
        # This implementation assumes we are calculating net position from fills
        # as a 'simple' view.
        
        key = f"positions:{event.user_id}"
        detail_key = f"position_details:{event.user_id}:{event.symbol}"
        
        # Get current quantity
        current_qty_str = await self.redis.hget(key, event.symbol)
        current_qty = Decimal(current_qty_str.decode("utf-8")) if current_qty_str else Decimal("0")
        
        # Calculate fill quantity
        fill_qty = Decimal(str(event.fill_quantity))
        if event.side == "SELL":
            fill_qty = -fill_qty
            
        new_qty = current_qty + fill_qty
        
        async with self.redis.pipeline(transaction=True) as pipe:
            # Update simple symbol -> quantity map
            if new_qty == 0:
                pipe.hdel(key, event.symbol)
                pipe.delete(detail_key)
            else:
                pipe.hset(key, event.symbol, str(new_qty))
                # Update details (simplified for now)
                pipe.hset(detail_key, mapping={
                    "quantity": str(new_qty),
                    "last_update": str(event.timestamp),
                    "symbol": event.symbol
                })

            await pipe.execute()
            
        logger.info(
            "Updated position view",
            user_id=event.user_id,
            symbol=event.symbol,
            new_qty=str(new_qty)
        )

    async def _handle_position_updated(self, event: PositionUpdatedEvent) -> None:
        """Handle explicit position update event."""
        key = f"positions:{event.user_id}"
        detail_key = f"position_details:{event.user_id}:{event.symbol}"
        
        async with self.redis.pipeline(transaction=True) as pipe:
            if event.quantity == 0:
                pipe.hdel(key, event.symbol)
                pipe.delete(detail_key)
            else:
                pipe.hset(key, event.symbol, str(event.quantity))
                pipe.hset(detail_key, mapping={
                    "quantity": str(event.quantity),
                    "avg_price": str(event.avg_price),
                    "unrealized_pnl": str(event.unrealized_pnl),
                    "realized_pnl": str(event.realized_pnl),
                    "last_update": str(event.timestamp)
                })
            await pipe.execute()

    async def _handle_position_closed(self, event: PositionClosedEvent) -> None:
        """Handle position closed event."""
        key = f"positions:{event.user_id}"
        detail_key = f"position_details:{event.user_id}:{event.symbol}"
        
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.hdel(key, event.symbol)
            pipe.delete(detail_key)
            await pipe.execute()

    async def get_position(self, user_id: str, symbol: str) -> dict[str, Any] | None:
        """Read method: Get position details."""
        detail_key = f"position_details:{user_id}:{symbol}"
        data = await self.redis.hgetall(detail_key)
        if not data:
            return None
        
        # Decode bytes to strings
        return {k.decode("utf-8"): v.decode("utf-8") for k, v in data.items()}

    async def get_all_positions(self, user_id: str) -> dict[str, Decimal]:
        """Read method: Get all symbol -> quantity mappings."""
        key = f"positions:{user_id}"
        data = await self.redis.hgetall(key)
        return {k.decode("utf-8"): Decimal(v.decode("utf-8")) for k, v in data.items()}
