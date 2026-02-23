"""Event publisher for Kafka event store."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

from .base import BaseEvent
from .serializer import EventSerializer

if TYPE_CHECKING:
    from chetak_infra_common import KafkaProducerManager

logger = logging.getLogger(__name__)


class EventPublisher:
    """
    Kafka event publisher (Q-Adapter layer).

    Publishes events to Kafka topics. Supports two modes:
    1. Shared KafkaProducerManager (preferred in services using chetak-infra-common)
    2. Standalone AIOKafkaProducer (fallback for tests or standalone use)
    """

    def __init__(
        self,
        bootstrap_servers: str = "",
        *,
        kafka_manager: KafkaProducerManager | None = None,
        max_retries: int = 3,
        retry_backoff_ms: int = 100,
    ):
        """
        Initialize event publisher.

        Args:
            bootstrap_servers: Kafka bootstrap servers (used only in standalone mode)
            kafka_manager: Shared KafkaProducerManager (preferred)
            max_retries: Maximum number of retry attempts
            retry_backoff_ms: Base backoff time in milliseconds for retries
        """
        self._kafka_manager = kafka_manager
        self.bootstrap_servers = bootstrap_servers
        self.max_retries = max_retries
        self.retry_backoff_ms = retry_backoff_ms
        self._standalone_producer: Any = None
        self._started = False

    async def start(self) -> None:
        """Start the publisher. No-op if using shared KafkaProducerManager."""
        if self._started:
            return

        if self._kafka_manager is not None:
            # Shared mode: manager is already started by the service
            self._started = True
            logger.info("EventPublisher started (shared KafkaProducerManager)")
            return

        # Standalone mode: create own producer
        from aiokafka import AIOKafkaProducer

        self._standalone_producer = AIOKafkaProducer(
            bootstrap_servers=self.bootstrap_servers,
            value_serializer=EventSerializer.serialize_to_json,
            compression_type="lz4",
            acks="all",
            linger_ms=5,
            batch_size=16384,
            max_in_flight_requests_per_connection=5,
            retries=self.max_retries,
            retry_backoff_ms=self.retry_backoff_ms,
        )
        await self._standalone_producer.start()
        self._started = True
        logger.info(
            "EventPublisher started (standalone)",
            extra={"bootstrap_servers": self.bootstrap_servers},
        )

    async def stop(self) -> None:
        """Stop the publisher. Only stops standalone producer."""
        if not self._started:
            return

        if self._standalone_producer is not None:
            await self._standalone_producer.stop()
            self._standalone_producer = None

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
        """
        if not self._started:
            raise RuntimeError("EventPublisher not started. Call start() first.")

        topic = topic or event.get_topic()
        key = key or event.event_id
        key_bytes = key.encode("utf-8") if key else None

        if self._kafka_manager is not None:
            await self._publish_via_manager(event, topic, key_bytes)
        else:
            await self._publish_standalone(event, topic, key_bytes)

    async def _publish_via_manager(
        self, event: BaseEvent, topic: str, key_bytes: bytes | None
    ) -> None:
        """Publish using shared KafkaProducerManager (durable with retries)."""
        assert self._kafka_manager is not None
        event_dict = event.to_dict()
        try:
            await self._kafka_manager.publish(
                topic, value=event_dict, key=key_bytes.decode() if key_bytes else None
            )
            logger.debug(
                "Event published via manager",
                extra={
                    "event_id": event.event_id,
                    "event_type": event.__class__.__name__,
                    "topic": topic,
                },
            )
        except Exception:
            logger.warning(
                "Event publish failed via manager",
                extra={
                    "event_id": event.event_id,
                    "event_type": event.__class__.__name__,
                    "topic": topic,
                },
                exc_info=True,
            )

    async def _publish_standalone(
        self, event: BaseEvent, topic: str, key_bytes: bytes | None
    ) -> None:
        """Publish using standalone AIOKafkaProducer with retries."""
        from aiokafka.errors import KafkaError

        for attempt in range(self.max_retries + 1):
            try:
                await self._standalone_producer.send_and_wait(
                    topic=topic,
                    value=event,
                    key=key_bytes,
                )
                logger.debug(
                    "Event published (standalone)",
                    extra={
                        "event_id": event.event_id,
                        "event_type": event.__class__.__name__,
                        "topic": topic,
                    },
                )
                return
            except KafkaError as e:
                if attempt < self.max_retries:
                    backoff = self.retry_backoff_ms * (2**attempt) / 1000
                    logger.warning(
                        "Event publish failed, retrying",
                        extra={
                            "event_id": event.event_id,
                            "attempt": attempt + 1,
                            "backoff_seconds": backoff,
                            "error": str(e),
                        },
                    )
                    await asyncio.sleep(backoff)
                else:
                    logger.error(
                        "Event publish failed after retries",
                        extra={
                            "event_id": event.event_id,
                            "event_type": event.__class__.__name__,
                            "topic": topic,
                            "error": str(e),
                        },
                    )
                    raise

    async def __aenter__(self) -> EventPublisher:
        """Async context manager entry."""
        await self.start()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        """Async context manager exit."""
        await self.stop()
