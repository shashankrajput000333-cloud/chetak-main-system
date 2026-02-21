"""Centralized Kafka configuration factory.

Provides topic-class-aware producer/consumer configs enforcing
best practices from the QCLAW v2.0 hardening spec:
- ``acks=all`` for order topics, ``acks=1`` for ticks
- LZ4 compression for tick topics
- Idempotent producer enabled by default
- Symbol-based partitioning for per-instrument ordering

Usage::

    from chetak_infra_common.kafka_config import make_producer_config, make_consumer_config

    producer_cfg = make_producer_config("orders")
    consumer_cfg = make_consumer_config("projection-worker")
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)

__all__ = [
    "TopicClass",
    "make_producer_config",
    "make_consumer_config",
    "TOPIC_ROUTING",
]


class TopicClass(str, Enum):
    """Classification of Kafka topics by durability requirements."""
    TICKS = "ticks"           # High-throughput, latency-sensitive
    ORDERS = "orders"         # Must-not-lose, durability-critical
    EVENTS = "events"        # Internal events (fills, positions)
    LIFECYCLE = "lifecycle"  # System lifecycle (phase changes)


# Default topic routing: topic name -> TopicClass
TOPIC_ROUTING: dict[str, TopicClass] = {
    "market.ticks": TopicClass.TICKS,
    "market.ticks.raw": TopicClass.TICKS,
    "order.placed": TopicClass.ORDERS,
    "order.filled": TopicClass.ORDERS,
    "order.cancelled": TopicClass.ORDERS,
    "order.rejected": TopicClass.ORDERS,
    "position.updated": TopicClass.EVENTS,
    "position.closed": TopicClass.EVENTS,
    "pnl.updated": TopicClass.EVENTS,
    "lifecycle.phase": TopicClass.LIFECYCLE,
    "engine.signal": TopicClass.EVENTS,
}


def make_producer_config(
    topic_class: str | TopicClass = TopicClass.EVENTS,
    bootstrap_servers: str = "localhost:9092",
    **overrides: Any,
) -> dict[str, Any]:
    """Build aiokafka producer config optimized for the topic class.

    Args:
        topic_class: "ticks", "orders", "events", or "lifecycle"
        bootstrap_servers: Kafka broker addresses
        **overrides: Additional kwargs passed to AIOKafkaProducer

    Returns:
        Config dict suitable for ``AIOKafkaProducer(**config)``
    """
    tc = TopicClass(topic_class) if isinstance(topic_class, str) else topic_class

    # Base config (shared across all topic classes)
    config: dict[str, Any] = {
        "bootstrap_servers": bootstrap_servers,
        "enable_idempotence": True,
        "max_request_size": 1_048_576,  # 1MB
        "request_timeout_ms": 30_000,
        "retry_backoff_ms": 100,
    }

    if tc == TopicClass.TICKS:
        # Optimize for low latency, accept minor data loss
        config.update({
            "acks": 1,
            "compression_type": "lz4",
            "linger_ms": 5,         # Small batch window for latency
            "batch_size": 32_768,   # 32KB batches
            "max_in_flight_requests_per_connection": 5,
        })
    elif tc == TopicClass.ORDERS:
        # Maximum durability — every order must be persisted
        config.update({
            "acks": "all",
            "compression_type": None,  # No compression for small order msgs
            "linger_ms": 0,            # Send immediately
            "batch_size": 16_384,
            "max_in_flight_requests_per_connection": 1,  # Strict ordering
            "retries": 10,
        })
    elif tc == TopicClass.EVENTS:
        # Balanced: durable but not latency-critical
        config.update({
            "acks": "all",
            "compression_type": "lz4",
            "linger_ms": 10,
            "batch_size": 65_536,
            "max_in_flight_requests_per_connection": 3,
        })
    elif tc == TopicClass.LIFECYCLE:
        # Low-volume control plane messages
        config.update({
            "acks": "all",
            "compression_type": None,
            "linger_ms": 0,
            "batch_size": 16_384,
        })

    config.update(overrides)
    return config


def make_consumer_config(
    group_id: str,
    topic_class: str | TopicClass = TopicClass.EVENTS,
    bootstrap_servers: str = "localhost:9092",
    **overrides: Any,
) -> dict[str, Any]:
    """Build aiokafka consumer config optimized for the topic class.

    Args:
        group_id: Consumer group ID
        topic_class: Topic class for tuning
        bootstrap_servers: Kafka broker addresses
        **overrides: Additional kwargs passed to AIOKafkaConsumer

    Returns:
        Config dict suitable for ``AIOKafkaConsumer(**config)``
    """
    tc = TopicClass(topic_class) if isinstance(topic_class, str) else topic_class

    config: dict[str, Any] = {
        "bootstrap_servers": bootstrap_servers,
        "group_id": group_id,
        "enable_auto_commit": False,  # Always manual commit
        "auto_offset_reset": "latest",
        "session_timeout_ms": 30_000,
        "heartbeat_interval_ms": 10_000,
        "max_poll_interval_ms": 300_000,
    }

    if tc == TopicClass.TICKS:
        config.update({
            "max_poll_records": 500,      # Drain fast
            "fetch_max_wait_ms": 50,      # Low latency
            "fetch_max_bytes": 1_048_576,  # 1MB max fetch
            "auto_offset_reset": "latest",  # Skip old ticks
        })
    elif tc == TopicClass.ORDERS:
        config.update({
            "max_poll_records": 50,       # Smaller batches for reliability
            "fetch_max_wait_ms": 100,
            "auto_offset_reset": "earliest",  # Never lose orders
        })
    elif tc == TopicClass.EVENTS:
        config.update({
            "max_poll_records": 100,
            "fetch_max_wait_ms": 200,
            "auto_offset_reset": "earliest",
        })

    config.update(overrides)
    return config


def classify_topic(topic_name: str) -> TopicClass:
    """Classify a topic name to its TopicClass."""
    return TOPIC_ROUTING.get(topic_name, TopicClass.EVENTS)
