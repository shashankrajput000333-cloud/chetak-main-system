"""OutboxPublisher — at-least-once delivery for fill events.

QCLAW: Q-Adapter layer. Reads pending outbox rows from DB, dispatches
to registered channel handlers (Redis, Kafka, EventPublisher), marks
published on success. OCP: new channels via register_channel().
"""
from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

# Type for channel publish handlers
ChannelHandler = Callable[[str], Awaitable[None]]


class OutboxPublisher:
    """Sweep pending outbox rows and publish to registered channels.

    Channel handlers are registered via ``register_channel(name, handler)``.
    Unknown channels are skipped (logged). Failed publishes leave the row
    unpublished for retry on next sweep.
    """

    def __init__(self) -> None:
        self._channels: dict[str, ChannelHandler] = {}
        self._db_pool = None

    def register_channel(self, name: str, handler: ChannelHandler) -> None:
        """Register a publish handler for a channel name."""
        self._channels[name] = handler

    def set_db_pool(self, pool) -> None:
        """Inject database pool."""
        self._db_pool = pool

    async def write(self, channel: str, payload: str) -> bool:
        """Insert a single outbox row for at-least-once delivery.

        Returns True on success, False on failure (caller decides fallback).
        """
        if self._db_pool is None:
            return False
        try:
            async with self._db_pool.acquire() as conn:
                await conn.execute(
                    "INSERT INTO fills_outbox (channel, payload) VALUES ($1, $2)",
                    channel,
                    payload,
                )
            return True
        except Exception:
            logger.warning("Outbox write failed for channel=%s", channel, exc_info=True)
            return False

    async def sweep(self, batch_size: int = 100) -> int:
        """Process pending outbox rows. Returns count of successfully published."""
        if self._db_pool is None:
            return 0

        published = 0
        async with self._db_pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT id, channel, payload
                FROM fills_outbox
                WHERE published_at IS NULL
                ORDER BY created_at
                LIMIT $1
                """,
                batch_size,
            )

            for row in rows:
                channel = row["channel"]
                handler = self._channels.get(channel)
                if handler is None:
                    logger.warning("Outbox: unknown channel %r, skipping row %d", channel, row["id"])
                    continue

                try:
                    await handler(row["payload"])
                    await conn.execute(
                        "UPDATE fills_outbox SET published_at = NOW() WHERE id = $1",
                        row["id"],
                    )
                    published += 1
                except Exception:
                    logger.warning(
                        "Outbox publish failed for channel=%s row=%d — will retry",
                        channel, row["id"], exc_info=True,
                    )

        return published
