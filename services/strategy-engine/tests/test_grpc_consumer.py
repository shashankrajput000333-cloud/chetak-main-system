"""Tests for GrpcTickConsumer dynamic symbol subscription."""
from __future__ import annotations

import asyncio

import pytest

from src.communication.grpc_tick_consumer import GrpcTickConsumer


class TestGrpcTickConsumerSymbols:
    def test_initial_symbols(self) -> None:
        consumer = GrpcTickConsumer("localhost:50051", ["NSE:REL", "NSE:TCS"])
        assert set(consumer.symbols) == {"NSE:REL", "NSE:TCS"}

    def test_symbols_are_sorted(self) -> None:
        consumer = GrpcTickConsumer("localhost:50051", ["NSE:TCS", "NSE:REL"])
        assert consumer.symbols == ["NSE:REL", "NSE:TCS"]


class TestDynamicSubscription:
    @pytest.mark.asyncio
    async def test_subscribe_adds_symbols(self) -> None:
        consumer = GrpcTickConsumer("localhost:50051", ["NSE:REL"])
        await consumer.subscribe(["NSE:TCS", "NSE:INFY"])
        assert "NSE:TCS" in consumer.symbols
        assert "NSE:INFY" in consumer.symbols
        assert "NSE:REL" in consumer.symbols

    @pytest.mark.asyncio
    async def test_subscribe_no_duplicates(self) -> None:
        consumer = GrpcTickConsumer("localhost:50051", ["NSE:REL"])
        await consumer.subscribe(["NSE:REL"])
        assert consumer.symbols == ["NSE:REL"]
        # No reconnect triggered for no-op
        assert not consumer._reconnect_event.is_set()

    @pytest.mark.asyncio
    async def test_unsubscribe_removes_symbols(self) -> None:
        consumer = GrpcTickConsumer(
            "localhost:50051", ["NSE:REL", "NSE:TCS", "NSE:INFY"]
        )
        await consumer.unsubscribe(["NSE:TCS"])
        assert "NSE:TCS" not in consumer.symbols
        assert "NSE:REL" in consumer.symbols
        assert "NSE:INFY" in consumer.symbols

    @pytest.mark.asyncio
    async def test_unsubscribe_nonexistent_noop(self) -> None:
        consumer = GrpcTickConsumer("localhost:50051", ["NSE:REL"])
        await consumer.unsubscribe(["NSE:UNKNOWN"])
        assert consumer.symbols == ["NSE:REL"]
        assert not consumer._reconnect_event.is_set()

    def test_update_symbols_replaces(self) -> None:
        consumer = GrpcTickConsumer(
            "localhost:50051", ["NSE:REL", "NSE:TCS"]
        )
        consumer.update_symbols(["NSE:INFY", "NSE:HDFC"])
        assert set(consumer.symbols) == {"NSE:INFY", "NSE:HDFC"}

    def test_update_symbols_same_noop(self) -> None:
        consumer = GrpcTickConsumer(
            "localhost:50051", ["NSE:REL", "NSE:TCS"]
        )
        consumer.update_symbols(["NSE:REL", "NSE:TCS"])
        assert not consumer._reconnect_event.is_set()


class TestReconnectEvent:
    @pytest.mark.asyncio
    async def test_subscribe_triggers_reconnect(self) -> None:
        consumer = GrpcTickConsumer("localhost:50051", ["NSE:REL"])
        await consumer.subscribe(["NSE:TCS"])
        assert consumer._reconnect_event.is_set()

    @pytest.mark.asyncio
    async def test_unsubscribe_triggers_reconnect(self) -> None:
        consumer = GrpcTickConsumer(
            "localhost:50051", ["NSE:REL", "NSE:TCS"]
        )
        await consumer.unsubscribe(["NSE:TCS"])
        assert consumer._reconnect_event.is_set()

    def test_update_triggers_reconnect(self) -> None:
        consumer = GrpcTickConsumer("localhost:50051", ["NSE:REL"])
        consumer.update_symbols(["NSE:TCS"])
        assert consumer._reconnect_event.is_set()

    @pytest.mark.asyncio
    async def test_stop_sets_shutdown(self) -> None:
        consumer = GrpcTickConsumer("localhost:50051", ["NSE:REL"])
        await consumer.stop()
        assert consumer._shutdown.is_set()
