"""Integration tests for the tick data pipeline.

Tests Redis pub/sub tick flow (same channels used by feed processor → strategy engine).

Requires: docker compose -f infrastructure/docker/docker-compose.test.yml up -d
"""
from __future__ import annotations

import asyncio
import time

import pytest


class TestTickPubSub:
    """Verify tick publishing and subscription through Redis pub/sub."""

    async def test_publish_tick_and_receive(self, clean_redis):
        """Feed processor publishes tick → strategy engine receives it."""
        import orjson

        symbol = "NSE:RELIANCE-EQ"
        channel = f"ticks:{symbol}"

        pubsub = clean_redis.pubsub()
        await pubsub.subscribe(channel)
        await pubsub.get_message(timeout=1)  # drain subscribe confirmation

        tick = {
            "symbol": symbol,
            "price": 2456.75,
            "volume": 1000,
            "bid": 2456.50,
            "ask": 2457.00,
            "timestamp": time.time(),
        }
        await clean_redis.publish(channel, orjson.dumps(tick).decode())

        msg = await pubsub.get_message(timeout=2)
        assert msg is not None
        assert msg["type"] == "message"

        received = orjson.loads(msg["data"])
        assert received["symbol"] == symbol
        assert received["price"] == 2456.75
        assert received["volume"] == 1000
        assert received["bid"] == 2456.50
        assert received["ask"] == 2457.00

        await pubsub.unsubscribe(channel)
        await pubsub.aclose()

    async def test_multi_symbol_subscription(self, clean_redis):
        """Subscribe to multiple symbols and receive ticks independently."""
        import orjson

        symbols = ["NSE:RELIANCE-EQ", "NSE:TCS-EQ", "NSE:INFY-EQ"]
        channels = [f"ticks:{s}" for s in symbols]

        pubsub = clean_redis.pubsub()
        await pubsub.subscribe(*channels)
        # Drain all subscribe confirmations
        for _ in symbols:
            await pubsub.get_message(timeout=1)

        # Publish ticks to each symbol
        for i, symbol in enumerate(symbols):
            tick = {"symbol": symbol, "price": 1000.0 + i * 100, "timestamp": time.time()}
            await clean_redis.publish(f"ticks:{symbol}", orjson.dumps(tick).decode())

        # Collect all messages
        received = {}
        for _ in range(3):
            msg = await pubsub.get_message(timeout=2)
            if msg and msg["type"] == "message":
                data = orjson.loads(msg["data"])
                received[data["symbol"]] = data["price"]

        assert len(received) == 3
        assert received["NSE:RELIANCE-EQ"] == 1000.0
        assert received["NSE:TCS-EQ"] == 1100.0
        assert received["NSE:INFY-EQ"] == 1200.0

        await pubsub.unsubscribe(*channels)
        await pubsub.aclose()

    async def test_tick_throughput(self, clean_redis):
        """Verify Redis can handle rapid tick publishing without drops."""
        import orjson

        channel = "ticks:NSE:BENCHMARK-EQ"
        num_ticks = 100

        pubsub = clean_redis.pubsub()
        await pubsub.subscribe(channel)
        await pubsub.get_message(timeout=1)

        # Publish burst of ticks
        for i in range(num_ticks):
            tick = {"symbol": "NSE:BENCHMARK-EQ", "price": 100.0 + i * 0.05, "seq": i}
            await clean_redis.publish(channel, orjson.dumps(tick).decode())

        # Collect all messages
        received_count = 0
        last_seq = -1
        for _ in range(num_ticks + 10):
            msg = await pubsub.get_message(timeout=1)
            if msg is None:
                break
            if msg["type"] == "message":
                data = orjson.loads(msg["data"])
                assert data["seq"] > last_seq, "Out-of-order tick"
                last_seq = data["seq"]
                received_count += 1

        assert received_count == num_ticks

        await pubsub.unsubscribe(channel)
        await pubsub.aclose()

    async def test_tick_snapshot_cache(self, clean_redis):
        """Verify tick snapshot (latest price) cached in Redis hash."""
        symbol = "NSE:SNAPSHOT-EQ"
        key = f"tick:latest:{symbol}"

        await clean_redis.hset(key, mapping={
            "price": "2500.50",
            "volume": "5000",
            "timestamp": str(time.time()),
        })

        cached = await clean_redis.hgetall(key)
        assert cached["price"] == "2500.50"
        assert cached["volume"] == "5000"


class TestTickKafka:
    """Verify tick events flow through Kafka (durable path)."""

    async def test_publish_tick_to_kafka(self, kafka_producer, kafka_consumer_factory):
        """Publish tick to Kafka topic → consumer receives it."""
        topic = "test.market-data.ticks"
        tick = {
            "symbol": "NSE:RELIANCE-EQ",
            "price": 2456.75,
            "volume": 1000,
            "timestamp": time.time(),
        }
        await kafka_producer.send_and_wait(topic, tick)

        consumer = await kafka_consumer_factory(topic, group_id="test-tick-group")
        messages = []
        async for msg in consumer:
            messages.append(msg.value)
            break  # just need one

        assert len(messages) == 1
        assert messages[0]["symbol"] == "NSE:RELIANCE-EQ"
        assert messages[0]["price"] == 2456.75
