"""Order lifecycle state machine.

States: NEW -> SUBMITTED -> PARTIAL -> FILLED / CANCELLED / REJECTED
Tracks order state transitions, persists to DB, and publishes events to Kafka.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Protocol, runtime_checkable

from chetak_config_common.clock import now_ms
from chetak_events import EventPublisher

from ..models import OrderStatus

logger = logging.getLogger(__name__)


# Valid state transitions (from -> {to, ...})
_VALID_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.NEW: {
        OrderStatus.SUBMITTED,
        OrderStatus.REJECTED,
        OrderStatus.PARTIAL,  # Fast fill before SUBMITTED ack
        OrderStatus.FILLED,   # Instant fill before SUBMITTED ack
    },
    OrderStatus.SUBMITTED: {
        OrderStatus.PARTIAL,
        OrderStatus.FILLED,
        OrderStatus.CANCELLED,
        OrderStatus.REJECTED,
    },
    OrderStatus.PARTIAL: {OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED},
}


@runtime_checkable
class DBPool(Protocol):
    """Protocol for database connection pool."""
    def acquire(self) -> Any: ...


@runtime_checkable
class EventBus(Protocol):
    """Protocol for event publishing (Kafka-like)."""
    async def publish(self, topic: str, event: dict, *, key: str = "") -> None: ...


@runtime_checkable
class PubSubChannel(Protocol):
    """Protocol for pub/sub messaging (Redis-like)."""
    async def publish(self, channel: str, message: bytes) -> None: ...


class OrderLifecycle:
    """Manages order state transitions with persistence and event publishing.

    Dependencies (db_pool, kafka_client) are injected via ``configure()``.
    When running without infrastructure (unit tests, paper mode) the lifecycle
    still works -- it just skips DB writes and Kafka publishes.
    """

    def __init__(self) -> None:
        self._db_pool: DBPool | None = None
        self._kafka: EventBus | None = None
        self._redis: PubSubChannel | None = None
        self._event_publisher: EventPublisher | None = None

    def configure(
        self,
        db_pool: DBPool | None = None,
        kafka_client: EventBus | None = None,
        redis_client: PubSubChannel | None = None,
        event_publisher: EventPublisher | None = None,
    ) -> None:
        """Inject infrastructure dependencies."""
        self._db_pool = db_pool
        self._kafka = kafka_client
        self._redis = redis_client
        self._event_publisher = event_publisher

    async def transition(
        self,
        order_id: str,
        from_state: OrderStatus,
        to_state: OrderStatus,
        reason: str = "",
        user_id: int | None = None,
        symbol: str = "",
    ) -> bool:
        """Transition order to new state.

        1. Validate transition
        2. Write to ``order_state_log`` table
        3. Update ``orders.status`` column
        4. Publish to Kafka ``order-events``
        5. Publish to Redis ``orders:state`` channel

        Returns True if transition was valid and applied.
        """
        valid = _VALID_TRANSITIONS.get(from_state, set())
        if to_state not in valid:
            logger.warning(
                "Invalid transition: %s -> %s for order %s",
                from_state.value,
                to_state.value,
                order_id,
            )
            return False

        ts = now_ms()

        # ── DB persistence ────────────────────────────────────────────
        if self._db_pool is not None:
            try:
                async with self._db_pool.acquire() as conn:
                    # Log the transition
                    await conn.execute(
                        """
                        INSERT INTO order_state_log (order_id, from_state, to_state, reason, user_id, created_at)
                        VALUES ($1, $2, $3, $4, $5, NOW())
                        """,
                        order_id,
                        from_state.value,
                        to_state.value,
                        reason,
                        user_id,
                    )
                    # Update order status
                    await conn.execute(
                        "UPDATE orders SET status = $1, updated_at = NOW() WHERE id = $2::uuid",
                        to_state.value,
                        order_id,
                    )
            except Exception:
                logger.exception("DB error recording transition for order %s", order_id)
                # Non-fatal: proceed with in-memory transition

        # ── Kafka event ───────────────────────────────────────────────
        event = {
            "event": "order_state_change",
            "order_id": order_id,
            "from_state": from_state.value,
            "to_state": to_state.value,
            "reason": reason,
            "timestamp": ts,
        }
        if self._kafka is not None:
            try:
                await self._kafka.publish("order-events", event, key=order_id)
            except Exception:
                logger.exception("Kafka publish error for order %s", order_id)

        # ── Redis pub/sub ─────────────────────────────────────────────
        if self._redis is not None:
            try:
                import orjson
                await self._redis.publish("orders:state", orjson.dumps(event))
            except Exception:
                logger.exception("Redis publish error for order %s", order_id)

        logger.info(
            "Order %s: %s -> %s%s",
            order_id,
            from_state.value,
            to_state.value,
            f" ({reason})" if reason else "",
        )

        # ── Event sourcing (fire-and-forget) ─────────────────────────
        self._fire_state_change_event(order_id, to_state, reason, symbol, user_id)

        return True

    # ── Event sourcing helpers ───────────────────────────────────────

    def _fire_state_change_event(
        self,
        order_id: str,
        to_state: OrderStatus,
        reason: str,
        symbol: str,
        user_id: int | None,
    ) -> None:
        """Fire OrderCancelledEvent/OrderRejectedEvent. Never blocks the order path."""
        if self._event_publisher is None or not symbol:
            return

        uid = str(user_id) if user_id is not None else ""

        if to_state == OrderStatus.CANCELLED:
            from chetak_events import OrderCancelledEvent

            event = OrderCancelledEvent(
                event_id="",
                timestamp=0,
                order_id=order_id,
                symbol=symbol,
                user_id=uid,
                reason=reason,
                cancelled_by="SYSTEM" if "kill_switch" in reason else "USER",
            )
        elif to_state == OrderStatus.REJECTED:
            from chetak_events import OrderRejectedEvent

            event = OrderRejectedEvent(
                event_id="",
                timestamp=0,
                order_id=order_id,
                symbol=symbol,
                user_id=uid,
                rejection_reason=reason,
                rejected_by="SYSTEM",
            )
        else:
            return

        asyncio.create_task(
            self._safe_publish_event(event),
            name=f"event-publish-{order_id}-{to_state.value}",
        )

    async def _safe_publish_event(self, event: Any) -> None:
        """Publish event to Kafka, swallowing exceptions (graceful degradation)."""
        try:
            assert self._event_publisher is not None
            await self._event_publisher.publish(event)
        except Exception:
            logger.warning(
                "Event publish failed (graceful degradation)",
                extra={"event_type": type(event).__name__},
                exc_info=True,
            )
