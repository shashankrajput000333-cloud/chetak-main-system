"""Event consumer for driving projections."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from typing import Any

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer
from sqlalchemy.ext.asyncio import AsyncEngine
import redis.asyncio as redis

from chetak_events import (
    EVENT_TYPE_REGISTRY,
    EventSerializer,
)

from .projections.position_view import PositionView
from .projections.order_book_view import OrderBookView
from .projections.pnl_view import PnLView

logger = logging.getLogger(__name__)

# Dead Letter Queue topic for messages that fail processing
DLQ_TOPIC = "trading.events.dlq"
# Maximum retries before routing to DLQ
MAX_PROCESS_RETRIES = 3
# Commit offsets every N successfully processed messages (batch commit)
COMMIT_BATCH_SIZE = 50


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
        on_event_processed: Callable[[str, float], None] | None = None,
        on_event_error: Callable[[str], None] | None = None,
    ):
        self.bootstrap_servers = bootstrap_servers
        self.group_id = group_id
        self.redis = redis_client
        self.db = db_engine

        # Initialize projections
        self.position_view = PositionView(redis_client)
        self.order_book_view = OrderBookView(redis_client)
        self.pnl_view = PnLView(db_engine, redis_client)

        self.consumer: AIOKafkaConsumer | None = None
        self._dlq_producer: AIOKafkaProducer | None = None
        self._running = False
        self._on_event_processed = on_event_processed
        self._on_event_error = on_event_error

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
            isolation_level="read_committed",  # Filter aborted transactions
        )

        # DLQ producer for failed messages
        self._dlq_producer = AIOKafkaProducer(
            bootstrap_servers=self.bootstrap_servers,
        )

        await self.consumer.start()
        await self._dlq_producer.start()
        self._running = True
        logger.info("EventConsumer started", extra={"topics": self.topics})

        # Start processing loop
        asyncio.create_task(self._process_loop())

    async def stop(self) -> None:
        """Stop consuming events."""
        self._running = False
        if self.consumer:
            await self.consumer.stop()
        if self._dlq_producer:
            await self._dlq_producer.stop()
        logger.info("EventConsumer stopped")

    async def _send_to_dlq(self, msg: Any, error: str) -> None:
        """Route a failed message to the Dead Letter Queue topic."""
        if not self._dlq_producer:
            logger.error("DLQ producer not available, dropping message")
            return

        import orjson

        dlq_envelope = orjson.dumps({
            "original_topic": msg.topic,
            "original_partition": msg.partition,
            "original_offset": msg.offset,
            "error": error,
            "payload": msg.value.decode("utf-8") if isinstance(msg.value, bytes) else str(msg.value),
        })

        await self._dlq_producer.send_and_wait(DLQ_TOPIC, dlq_envelope)
        logger.warning(
            "Message sent to DLQ",
            extra={
                "topic": msg.topic,
                "partition": msg.partition,
                "offset": msg.offset,
                "error": error,
            },
        )

    async def _process_loop(self) -> None:
        """Main event processing loop with batched commits."""
        if not self.consumer:
            return

        pending_commits = 0

        try:
            async for msg in self.consumer:
                if not self._running:
                    break

                last_error = ""
                for attempt in range(1, MAX_PROCESS_RETRIES + 1):
                    try:
                        await self._process_message(msg)
                        last_error = ""
                        pending_commits += 1
                        break
                    except Exception as e:
                        last_error = f"{type(e).__name__}: {e}"
                        logger.warning(
                            "Processing attempt %d/%d failed",
                            attempt,
                            MAX_PROCESS_RETRIES,
                            extra={
                                "topic": msg.topic,
                                "partition": msg.partition,
                                "offset": msg.offset,
                                "error": last_error,
                            },
                        )
                        if attempt < MAX_PROCESS_RETRIES:
                            await asyncio.sleep(0.5 * attempt)  # brief backoff

                if last_error:
                    # All retries exhausted → route to DLQ
                    await self._send_to_dlq(msg, last_error)
                    if self._on_event_error:
                        self._on_event_error("retries_exhausted")
                    # Do NOT increment pending_commits for DLQ messages.
                    # This prevents offset commit so Kafka redelivers the message
                    # after consumer restart, giving projections a chance to heal
                    # once the underlying issue (Redis timeout, DB lock) resolves.

                # Batch commit: flush every COMMIT_BATCH_SIZE messages
                if pending_commits >= COMMIT_BATCH_SIZE:
                    await self.consumer.commit()
                    pending_commits = 0

            # Commit any remaining offsets on clean exit
            if pending_commits > 0 and self.consumer:
                await self.consumer.commit()

        except Exception as e:
            logger.error("Fatal error in consumer loop", extra={"error": str(e)}, exc_info=True)
            self._running = False

    async def _process_message(self, msg: Any) -> None:
        """Process a single Kafka message."""
        data = EventSerializer.deserialize_from_json(msg.value)

        event = self._rehydrate_event(data)
        if not event:
            logger.warning("Could not hydrate event", extra={"data": data})
            if self._on_event_error:
                self._on_event_error("unhydratable")
            return

        event_type = type(event).__name__
        logger.debug(
            "Processing event",
            extra={"event_type": event_type, "event_id": event.event_id},
        )

        # Route to projections
        await self.position_view.handle_event(event)
        await self.order_book_view.handle_event(event)
        await self.pnl_view.handle_event(event)

        # Report metrics
        if self._on_event_processed:
            lag = time.time() - (event.timestamp / 1000.0) if event.timestamp else 0.0
            self._on_event_processed(event_type, lag)

    @staticmethod
    def _rehydrate_event(data: dict[str, Any]) -> Any | None:
        """
        Rehydrate event object from dictionary using the event_type discriminator.

        Uses EVENT_TYPE_REGISTRY for O(1) lookup instead of field-sniffing.
        Falls back to legacy field-based detection for backward compatibility
        with messages produced before the event_type field was added.
        """
        event_type_name = data.get("event_type", "")

        if event_type_name and event_type_name in EVENT_TYPE_REGISTRY:
            cls = EVENT_TYPE_REGISTRY[event_type_name]
            return cls.from_dict(data)

        # Legacy fallback: field-based detection for old messages without event_type
        logger.debug("No event_type field, using legacy detection", extra={"data_keys": list(data.keys())})

        if "fill_quantity" in data:
            return EVENT_TYPE_REGISTRY.get("OrderFilledEvent", _noop_cls).from_dict(data)
        if "rejection_reason" in data:
            return EVENT_TYPE_REGISTRY.get("OrderRejectedEvent", _noop_cls).from_dict(data)
        if "reason" in data:
            return EVENT_TYPE_REGISTRY.get("OrderCancelledEvent", _noop_cls).from_dict(data)
        if "algo_id" in data and "order_id" in data:
            return EVENT_TYPE_REGISTRY.get("OrderPlacedEvent", _noop_cls).from_dict(data)
        if "realized_pnl" in data:
            return EVENT_TYPE_REGISTRY.get("PositionClosedEvent", _noop_cls).from_dict(data)
        if "avg_price" in data:
            return EVENT_TYPE_REGISTRY.get("PositionUpdatedEvent", _noop_cls).from_dict(data)

        return None


class _NoopCls:
    """Sentinel for missing registry entries in legacy fallback."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> None:
        return None


_noop_cls = _NoopCls
