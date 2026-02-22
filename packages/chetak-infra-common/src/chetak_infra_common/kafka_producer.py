"""KafkaProducerManager -- async Kafka producer with production defaults.

Defaults enforce Chetak's production standards:
  * ``lz4`` compression (matches QCLAW spec)
  * ``acks="all"`` for durability
  * ``linger_ms=5`` for batching efficiency
  * ``orjson`` value serializer
"""
from __future__ import annotations

import logging

import orjson

logger = logging.getLogger(__name__)


class KafkaProducerManager:
    """Managed AIOKafkaProducer with consistent config across services.

    Usage::

        mgr = KafkaProducerManager(bootstrap_servers="herald:9092")
        await mgr.start()
        await mgr.publish("topic", {"key": "value"})
        await mgr.stop()

    Or as an async context manager::

        async with KafkaProducerManager() as mgr:
            await mgr.publish("topic", {"data": 1})
    """

    def __init__(
        self,
        bootstrap_servers: str = "herald:9092",
        compression_type: str = "lz4",
        acks: str | int = "all",
        linger_ms: int = 5,
        **extra_kwargs,
    ) -> None:
        self._bootstrap = bootstrap_servers
        self._compression_type = compression_type
        self._acks = acks
        self._linger_ms = linger_ms
        self._extra_kwargs = extra_kwargs
        self._producer = None

    async def start(self) -> None:
        """Create and start the AIOKafkaProducer."""
        from aiokafka import AIOKafkaProducer

        self._producer = AIOKafkaProducer(
            bootstrap_servers=self._bootstrap,
            value_serializer=lambda v: orjson.dumps(v) if isinstance(v, dict) else v,
            compression_type=self._compression_type,
            acks=self._acks,
            linger_ms=self._linger_ms,
            **self._extra_kwargs,
        )
        await self._producer.start()
        logger.info("Kafka producer started: %s", self._bootstrap)

    async def stop(self) -> None:
        """Flush and stop the producer."""
        if self._producer:
            await self._producer.stop()
            self._producer = None
            logger.info("Kafka producer stopped")

    async def publish(self, topic: str, value: dict, key: str | None = None) -> None:
        """Send a message and wait for broker acknowledgement (durable)."""
        if self._producer is None:
            raise RuntimeError("KafkaProducerManager not started")
        k = key.encode() if key else None
        await self._producer.send_and_wait(topic, value=value, key=k)

    async def fire_and_forget(self, topic: str, value: dict | bytes, key: str | None = None) -> None:
        """Send a message without waiting (low-latency tick paths)."""
        if self._producer is None:
            raise RuntimeError("KafkaProducerManager not started")
        k = key.encode() if key else None
        await self._producer.send(topic, value=value, key=k)

    # ── Context manager ───────────────────────────────────────────────

    async def __aenter__(self) -> KafkaProducerManager:
        await self.start()
        return self

    async def __aexit__(self, *exc) -> None:
        await self.stop()
