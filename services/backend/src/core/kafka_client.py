"""Kafka producer for Backend (Pod 5).

Publishes order events to order.events topic for audit trail.
"""
from __future__ import annotations

import logging

import orjson

logger = logging.getLogger(__name__)


class KafkaClient:
    def __init__(self, bootstrap_servers: str = "herald:9092"):
        self._bootstrap = bootstrap_servers
        self._producer = None

    async def start(self) -> None:
        from aiokafka import AIOKafkaProducer

        self._producer = AIOKafkaProducer(
            bootstrap_servers=self._bootstrap,
            value_serializer=lambda v: orjson.dumps(v),
            compression_type="lz4",
            acks="all",
        )
        await self._producer.start()
        logger.info("Kafka producer started: %s", self._bootstrap)

    async def stop(self) -> None:
        if self._producer:
            await self._producer.stop()
            logger.info("Kafka producer stopped")

    async def publish(self, topic: str, value: dict, key: str | None = None) -> None:
        assert self._producer is not None
        k = key.encode() if key else None
        await self._producer.send(topic, value=value, key=k)
