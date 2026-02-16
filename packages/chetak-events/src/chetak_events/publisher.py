"""Event publisher for Kafka event store."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from aiokafka import AIOKafkaProducer
from aiokafka.errors import KafkaError

from .base import BaseEvent
from .serializer import EventSerializer

logger = logging.getLogger(__name__)


class EventPublisher:
    """
    Kafka event publisher (Q-Adapter layer).
    
    Publishes events to Kafka topics with retry logic and error handling.
    """
    
    def __init__(
        self,
        bootstrap_servers: str,
        max_retries: int = 3,
        retry_backoff_ms: int = 100,
    ):
        """
        Initialize event publisher.
        
        Args:
            bootstrap_servers: Kafka bootstrap servers (e.g., "localhost:9092")
            max_retries: Maximum number of retry attempts
            retry_backoff_ms: Base backoff time in milliseconds for retries
        """
        self.bootstrap_servers = bootstrap_servers
        self.max_retries = max_retries
        self.retry_backoff_ms = retry_backoff_ms
        self.producer: AIOKafkaProducer | None = None
        self._started = False
    
    async def start(self) -> None:
        """Start the Kafka producer."""
        if self._started:
            return
        
        self.producer = AIOKafkaProducer(
            bootstrap_servers=self.bootstrap_servers,
            # Use optimized serializer (returns bytes)
            value_serializer=EventSerializer.serialize_to_json,
            # Performance settings
            compression_type="lz4",
            acks="all",             # Wait for all replicas (durability) for safety
            # Latency vs Throughput tuning
            linger_ms=5,            # Wait up to 5ms for batching (better throughput)
            batch_size=16384,       # 16KB batch size
            max_in_flight_requests_per_connection=5,
            # Retry settings
            retries=self.max_retries,
            retry_backoff_ms=self.retry_backoff_ms,
        )
        
        await self.producer.start()
        self._started = True
        logger.info(
            "EventPublisher started",
            bootstrap_servers=self.bootstrap_servers,
        )
    
    async def stop(self) -> None:
        """Stop the Kafka producer."""
        if not self._started or not self.producer:
            return
        
        await self.producer.stop()
        self._started = False
        logger.info("EventPublisher stopped")
    
    async def publish(
        self,
        event: BaseEvent,
        topic: str | None = None,
        key: str | None = None,
    ) -> None:
        """
        Publish event to Kafka.
        
        Args:
            event: Event to publish
            topic: Kafka topic (if None, uses event.get_topic())
            key: Partition key (if None, uses event.event_id)
        
        Raises:
            RuntimeError: If publisher not started
            KafkaError: If publishing fails after retries
        """
        if not self._started or not self.producer:
            raise RuntimeError("EventPublisher not started. Call start() first.")
        
        # Determine topic and key
        topic = topic or event.get_topic()
        key = key or event.event_id
        
        # NOTE: value_serializer in producer handles serialization now.
        # We pass the event object directly.
        # However, AIOKafkaProducer expects the value to be passed to the serializer.
        # Our serializer expects BaseEvent.
        
        # Publish with retry logic
        for attempt in range(self.max_retries + 1):
            try:
                await self.producer.send_and_wait(
                    topic=topic,
                    value=event,  # Serializer will convert this to bytes
                    key=key.encode("utf-8") if key else None,
                )
                
                logger.info(
                    "Event published",
                    event_id=event.event_id,
                    event_type=event.__class__.__name__,
                    topic=topic,
                    attempt=attempt + 1,
                )
                return
            
            except KafkaError as e:
                if attempt < self.max_retries:
                    backoff = self.retry_backoff_ms * (2 ** attempt) / 1000
                    logger.warning(
                        "Event publish failed, retrying",
                        event_id=event.event_id,
                        attempt=attempt + 1,
                        backoff_seconds=backoff,
                        error=str(e),
                    )
                    await asyncio.sleep(backoff)
                else:
                    logger.error(
                        "Event publish failed after retries",
                        event_id=event.event_id,
                        event_type=event.__class__.__name__,
                        topic=topic,
                        error=str(e),
                    )
                    raise
    
    async def __aenter__(self) -> EventPublisher:
        """Async context manager entry."""
        await self.start()
        return self
    
    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Async context manager exit."""
        await self.stop()
