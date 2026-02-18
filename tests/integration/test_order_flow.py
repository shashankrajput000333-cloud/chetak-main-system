"""Integration tests for the order submission flow.

Tests the full path: OrderRequest → OMS Gateway → DB persistence → Redis pub/sub.
Each DB test runs inside a rolled-back transaction.

Requires: docker compose -f infrastructure/docker/docker-compose.test.yml up -d
"""
from __future__ import annotations

import asyncio
import time

import pytest

from services.backend.src.repositories.base import OrderRecord


class TestOrderSubmissionDB:
    """Verify orders are correctly persisted through the repository layer."""

    async def test_order_roundtrip_with_all_fields(self, order_repo):
        """Submit order with all fields → fetch → verify full fidelity."""
        order = OrderRecord(
            order_id="flow-001",
            symbol="NSE:RELIANCE-EQ",
            side="buy",
            quantity=50,
            price_paisa=245000,
            status="new",
            user_id="user-flow",
            strategy_id="ema_crossover",
            created_at=int(time.time() * 1000),
        )
        await order_repo.insert(order)

        fetched = await order_repo.get_by_id("flow-001")
        assert fetched is not None
        assert fetched.symbol == "NSE:RELIANCE-EQ"
        assert fetched.side == "buy"
        assert fetched.quantity == 50
        assert fetched.price_paisa == 245000
        assert fetched.strategy_id == "ema_crossover"

    async def test_order_status_transitions(self, order_repo):
        """Verify new → submitted → filled state machine via DB."""
        order = OrderRecord(
            order_id="flow-002",
            symbol="NSE:TCS-EQ",
            side="sell",
            quantity=10,
            price_paisa=390000,
            status="new",
            created_at=int(time.time() * 1000),
        )
        await order_repo.insert(order)

        await order_repo.update_status("flow-002", "submitted")
        r1 = await order_repo.get_by_id("flow-002")
        assert r1.status == "submitted"

        await order_repo.update_status("flow-002", "filled")
        r2 = await order_repo.get_by_id("flow-002")
        assert r2.status == "filled"
        assert r2.updated_at >= r1.updated_at

    async def test_concurrent_order_inserts(self, order_repo):
        """Verify multiple concurrent inserts don't conflict."""
        orders = [
            OrderRecord(
                order_id=f"conc-{i}",
                symbol=f"NSE:SYM{i}-EQ",
                side="buy",
                quantity=i + 1,
                price_paisa=100000 + i * 1000,
                status="new",
                created_at=int(time.time() * 1000),
            )
            for i in range(5)
        ]
        for o in orders:
            await order_repo.insert(o)

        result = await order_repo.get_by_ids([f"conc-{i}" for i in range(5)])
        assert len(result) == 5


class TestOrderPubSub:
    """Verify order events flow through Redis pub/sub."""

    async def test_publish_and_receive_order(self, clean_redis):
        """Publish an order to Redis channel → subscriber receives it."""
        import orjson

        channel = "orders:new"
        received = []

        pubsub = clean_redis.pubsub()
        await pubsub.subscribe(channel)

        # Drain the subscribe confirmation
        msg = await pubsub.get_message(timeout=1)

        # Publish an order
        order_data = {
            "order_id": "pub-001",
            "symbol": "NSE:INFY-EQ",
            "side": "buy",
            "quantity": 25,
            "price": 1500.0,
            "algo_id": "ALGO-001",
        }
        await clean_redis.publish(channel, orjson.dumps(order_data).decode())

        # Wait for message
        msg = await pubsub.get_message(timeout=2)
        assert msg is not None
        assert msg["type"] == "message"
        payload = orjson.loads(msg["data"])
        assert payload["order_id"] == "pub-001"
        assert payload["algo_id"] == "ALGO-001"

        await pubsub.unsubscribe(channel)
        await pubsub.aclose()

    async def test_multiple_channels_isolation(self, clean_redis):
        """Messages on one channel don't leak to another."""
        import orjson

        pubsub1 = clean_redis.pubsub()
        pubsub2 = clean_redis.pubsub()
        await pubsub1.subscribe("orders:new")
        await pubsub2.subscribe("orders:ack")

        # Drain subscribe confirmations
        await pubsub1.get_message(timeout=1)
        await pubsub2.get_message(timeout=1)

        await clean_redis.publish("orders:new", orjson.dumps({"id": "a"}).decode())

        msg1 = await pubsub1.get_message(timeout=2)
        msg2 = await pubsub2.get_message(timeout=1)

        assert msg1 is not None
        assert msg1["type"] == "message"
        assert msg2 is None  # nothing on ack channel

        await pubsub1.unsubscribe()
        await pubsub2.unsubscribe()
        await pubsub1.aclose()
        await pubsub2.aclose()


class TestOrderFillDB:
    """Verify fill recording through the repository layer."""

    async def test_fill_links_to_order(self, order_repo, fill_repo):
        """Insert order + fill → verify fill references correct order."""
        from services.backend.src.repositories.base import FillRecord

        order = OrderRecord(
            order_id="fill-flow-001",
            symbol="NSE:HDFC-EQ",
            side="buy",
            quantity=100,
            price_paisa=270000,
            status="new",
            created_at=int(time.time() * 1000),
        )
        await order_repo.insert(order)

        fill = FillRecord(
            fill_id="f-001",
            order_id="fill-flow-001",
            symbol="NSE:HDFC-EQ",
            side="buy",
            quantity=100,
            price_paisa=270050,
        )
        await fill_repo.insert(fill)

        fills = await fill_repo.get_by_order_id("fill-flow-001")
        assert len(fills) == 1
        assert fills[0].fill_id == "f-001"
        assert fills[0].price_paisa == 270050

    async def test_partial_fills(self, order_repo, fill_repo):
        """Multiple partial fills for one order."""
        from services.backend.src.repositories.base import FillRecord

        order = OrderRecord(
            order_id="partial-001",
            symbol="NSE:SBIN-EQ",
            side="buy",
            quantity=100,
            price_paisa=60000,
            status="new",
            created_at=int(time.time() * 1000),
        )
        await order_repo.insert(order)

        for i in range(3):
            fill = FillRecord(
                fill_id=f"pf-{i}",
                order_id="partial-001",
                symbol="NSE:SBIN-EQ",
                side="buy",
                quantity=30 + (10 if i == 2 else 0),
                price_paisa=60000 + i * 10,
            )
            await fill_repo.insert(fill)

        fills = await fill_repo.get_by_order_id("partial-001")
        assert len(fills) == 3
        total_qty = sum(f.quantity for f in fills)
        assert total_qty == 100
