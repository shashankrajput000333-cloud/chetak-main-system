"""Real-time order book view projection using Redis."""

from __future__ import annotations

import logging
from typing import Any

import redis.asyncio as redis

from chetak_events import (
    BaseEvent,
    OrderPlacedEvent,
    OrderFilledEvent,
    OrderCancelledEvent,
    OrderRejectedEvent,
)
from ..base import BaseProjection

logger = logging.getLogger(__name__)


class OrderBookView(BaseProjection):
    """
    Maintains real-time open orders in Redis.
    
    Key structure:
    - open_orders:{user_id} -> Set[order_id]
    - order_details:{order_id} -> Hash[details]
    """
    
    def __init__(self, redis_client: redis.Redis):
        super().__init__("OrderBookView", redis_client)
    
    async def handle_event(self, event: BaseEvent) -> None:
        """Dispatch event to specific handlers with idempotency guard."""
        if not event.event_id:
            logger.warning("Event missing event_id, processing without idempotency guard")
        elif await self.is_processed(event.event_id):
            logger.debug("Event %s already processed by OrderBookView, skipping", event.event_id)
            return

        if isinstance(event, OrderPlacedEvent):
            await self._handle_order_placed(event)
        elif isinstance(event, OrderFilledEvent):
            await self._handle_order_filled(event)
        elif isinstance(event, OrderCancelledEvent):
            await self._handle_order_cancelled(event)
        elif isinstance(event, OrderRejectedEvent):
            await self._handle_order_rejected(event)
            
        if event.event_id:
            await self.mark_processed(event.event_id)
    
    async def _handle_order_placed(self, event: OrderPlacedEvent) -> None:
        """Handle new order placement."""
        open_orders_key = f"open_orders:{event.user_id}"
        detail_key = f"order_details:{event.order_id}"
        
        async with self.redis.pipeline(transaction=True) as pipe:
            # Add to open orders set
            pipe.sadd(open_orders_key, event.order_id)
            
            # Store order details
            pipe.hset(detail_key, mapping={
                "order_id": event.order_id,
                "symbol": event.symbol,
                "side": event.side,
                "quantity": str(event.quantity),
                "remaining_quantity": str(event.quantity),
                "price": str(event.price),
                "status": "OPEN",
                "algo_id": event.algo_id,
                "created_at": str(event.timestamp),
                "updated_at": str(event.timestamp)
            })
            await pipe.execute()
        
        logger.info("Order added to book", order_id=event.order_id)
    
    async def _handle_order_filled(self, event: OrderFilledEvent) -> None:
        """Handle order fill."""
        detail_key = f"order_details:{event.order_id}"
        
        # In a real system, we'd need to fetch current remaining qty first
        # to know if it's fully filled.
        # For this projection, we rely on the event details if possible,
        # or we might need to query the current state.
        
        # Assuming event.remaining_quantity is populated by the source
        is_fully_filled = not event.is_partial
        status = "FILLED" if is_fully_filled else "PARTIALLY_FILLED"
        
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.hset(detail_key, mapping={
                "status": status,
                "remaining_quantity": str(event.remaining_quantity),
                "updated_at": str(event.timestamp)
            })
            
            if is_fully_filled:
                # Remove from open orders set? 
                # Depends on read requirements. purely "open" orders book usually removes filled.
                # But we need user_id to find the key. 
                # We would need to fetch user_id from details first if not in event.
                # OrderFilledEvent has order_id but BaseEvent doesn't enforce user_id on all.
                # Luckily OrderFilledEvent has user_id in our schema.
                
                open_orders_key = f"open_orders:{event.user_id}"
                pipe.srem(open_orders_key, event.order_id)
                # Keep details for history lookup? Or expire them?
                # Let's set an expiry for details of closed orders
                pipe.expire(detail_key, 86400)  # 1 day retention in cache
            
            await pipe.execute()

    async def _handle_order_cancelled(self, event: OrderCancelledEvent) -> None:
        """Handle order cancellation."""
        detail_key = f"order_details:{event.order_id}"
        open_orders_key = f"open_orders:{event.user_id}"
        
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.hset(detail_key, mapping={
                "status": "CANCELLED",
                "updated_at": str(event.timestamp),
                "cancellation_reason": event.reason
            })
            pipe.srem(open_orders_key, event.order_id)
            pipe.expire(detail_key, 86400)
            await pipe.execute()

    async def _handle_order_rejected(self, event: OrderRejectedEvent) -> None:
        """Handle order rejection."""
        detail_key = f"order_details:{event.order_id}"
        open_orders_key = f"open_orders:{event.user_id}"
        
        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.hset(detail_key, mapping={
                "status": "REJECTED",
                "updated_at": str(event.timestamp),
                "rejection_reason": event.rejection_reason
            })
            pipe.srem(open_orders_key, event.order_id)
            pipe.expire(detail_key, 86400)
            await pipe.execute()

    async def get_open_orders(self, user_id: str) -> list[dict[str, Any]]:
        """Get all open orders for a user."""
        open_orders_key = f"open_orders:{user_id}"
        order_ids = await self.redis.smembers(open_orders_key)
        
        if not order_ids:
            return []
        
        # Pipeline fetch all details (read-only, no transaction needed)
        async with self.redis.pipeline(transaction=False) as pipe:
            for oid in order_ids:
                pipe.hgetall(f"order_details:{oid.decode('utf-8')}")
            results = await pipe.execute()
        
        orders = []
        for data in results:
            if data:
                orders.append({k.decode("utf-8"): v.decode("utf-8") for k, v in data.items()})
        
        return orders
