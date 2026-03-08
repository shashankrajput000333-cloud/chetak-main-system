"""Tests for GrpcTickConsumer dynamic symbol subscription."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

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


class TestMarketHoursGuard:
    """Heartbeat watchdog suppresses reconnects outside market hours."""

    _IST = timezone(timedelta(hours=5, minutes=30))

    def test_market_hours_weekday_during_session(self) -> None:
        """10:30 IST on Monday = market hours."""
        mon_1030 = datetime(2026, 3, 9, 10, 30, tzinfo=self._IST)
        with patch("src.communication.grpc_tick_consumer.datetime") as mock_dt:
            mock_dt.now.return_value = mon_1030
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)
            assert GrpcTickConsumer._is_market_hours() is True

    def test_outside_market_hours_evening(self) -> None:
        """20:07 IST on Saturday = outside market hours."""
        sat_2007 = datetime(2026, 3, 7, 20, 7, tzinfo=self._IST)
        with patch("src.communication.grpc_tick_consumer.datetime") as mock_dt:
            mock_dt.now.return_value = sat_2007
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)
            assert GrpcTickConsumer._is_market_hours() is False

    def test_outside_market_hours_early_morning(self) -> None:
        """06:00 IST on Monday = outside market hours (before 09:10)."""
        mon_0600 = datetime(2026, 3, 9, 6, 0, tzinfo=self._IST)
        with patch("src.communication.grpc_tick_consumer.datetime") as mock_dt:
            mock_dt.now.return_value = mon_0600
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)
            assert GrpcTickConsumer._is_market_hours() is False

    def test_outside_market_hours_after_close(self) -> None:
        """16:00 IST on Monday = outside market hours (after 15:35)."""
        mon_1600 = datetime(2026, 3, 9, 16, 0, tzinfo=self._IST)
        with patch("src.communication.grpc_tick_consumer.datetime") as mock_dt:
            mock_dt.now.return_value = mon_1600
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)
            assert GrpcTickConsumer._is_market_hours() is False
