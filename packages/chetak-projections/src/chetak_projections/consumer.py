"""Event consumer for driving projections."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from aiokafka import AIOKafkaConsumer
from sqlalchemy.ext.asyncio import AsyncEngine
import redis.asyncio as redis

from chetak_events import (
    EventSerializer,
    OrderPlacedEvent,
    OrderFilledEvent,
    OrderCancelledEvent,
    OrderRejectedEvent,
    PositionUpdatedEvent,
    PositionClosedEvent,
)

from .projections.position_view import PositionView
from .projections.order_book_view import OrderBookView
from .projections.pnl_view import PnLView

logger = logging.getLogger(__name__)


class EventConsumer:
    """
    Consumes events from Kafka and updates projections.
    
    Q-Worker layer component.
    """
    
    def __init__(
        self,
        bootstrap_servers: str,
        group_id: str,
        redis_client: redis.Redis,
        db_engine: AsyncEngine,
    ):
        self.bootstrap_servers = bootstrap_servers
        self.group_id = group_id
        self.redis = redis_client
        self.db = db_engine
        
        # Initialize projections
        self.position_view = PositionView(redis_client)
        self.order_book_view = OrderBookView(redis_client)
        self.pnl_view = PnLView(db_engine)
        
        self.consumer: AIOKafkaConsumer | None = None
        self._running = False
        
        # Topic subscription list
        self.topics = [
            "trading.events.orders",
            "trading.events.positions",
        ]
    
    async def start(self) -> None:
        """Start consuming events."""
        self.consumer = AIOKafkaConsumer(
            *self.topics,
            bootstrap_servers=self.bootstrap_servers,
            group_id=self.group_id,
            auto_offset_reset="earliest",
            enable_auto_commit=False,  # Manual commit after processing
        )
        
        await self.consumer.start()
        self._running = True
        logger.info("EventConsumer started", topics=self.topics)
        
        # Start processing loop
        asyncio.create_task(self._process_loop())
    
    async def stop(self) -> None:
        """Stop consuming events."""
        self._running = False
        if self.consumer:
            await self.consumer.stop()
        logger.info("EventConsumer stopped")
    
    async def _process_loop(self) -> None:
        """Main event processing loop."""
        if not self.consumer:
            return
            
        try:
            async for msg in self.consumer:
                if not self._running:
                    break
                
                try:
                    await self._process_message(msg)
                    # Commit offset after successful processing
                    await self.consumer.commit()
                except Exception as e:
                    logger.error(
                        "Error processing message",
                        topic=msg.topic,
                        partition=msg.partition,
                        offset=msg.offset,
                        error=str(e),
                        exc_info=True
                    )
                    # TODO: Send to DLQ?
                    
        except Exception as e:
            logger.error("Fatal error in consumer loop", error=str(e), exc_info=True)
            self._running = False
    
    async def _process_message(self, msg: Any) -> None:
        """Process a single Kafka message."""
        # Deserialize event
        # NOTE: This assumes JSON serialization for now as per Phase 1
        data = EventSerializer.deserialize_from_json(msg.value)
        
        # Determine event type and create object
        # In a generic system, we'd include type metadata in the message header
        # For now, we can infer distinct types or use schemas
        
        # Simple/naive type mapping based on topic + content hints
        # Ideally, we should check a "type" field in the JSON wrapper
        
        event = self._rehydrate_event(data, msg.topic)
        if not event:
            logger.warning("Could not hydrate event", data=data)
            return
            
        logger.debug("Processing event", event_type=type(event).__name__, event_id=event.event_id)
        
        # Route to projections
        await self.position_view.handle_event(event)
        await self.order_book_view.handle_event(event)
        await self.pnl_view.handle_event(event)

    def _rehydrate_event(self, data: dict[str, Any], topic: str) -> Any | None:
        """
        Rehydrate event object from dictionary.
        
        TODO: Proper type registry/discrimination
        """
        # Retrieve event type hint if available, otherwise guess
        
        if topic == "trading.events.orders":
            # Check fields unique to specific order events
            if "fill_quantity" in data:
                return OrderFilledEvent.from_dict(data)
            elif "rejection_reason" in data:
                return OrderRejectedEvent.from_dict(data)
            elif "reason" in data:
                return OrderCancelledEvent.from_dict(data)
            else:
                return OrderPlacedEvent.from_dict(data)
                
        elif topic == "trading.events.positions":
            if "final_pnl" in data:
                return PositionClosedEvent.from_dict(data)
            else:
                return PositionUpdatedEvent.from_dict(data)
                
        return None
