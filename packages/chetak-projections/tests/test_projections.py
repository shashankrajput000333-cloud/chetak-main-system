"""Unit tests for projection views."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from chetak_events import (
    OrderPlacedEvent,
    OrderFilledEvent,
    OrderCancelledEvent,
    OrderRejectedEvent,
    PositionUpdatedEvent,
    PositionClosedEvent,
)


# ── Helpers ──────────────────────────────────────────────────────────────


def _order_placed() -> OrderPlacedEvent:
    return OrderPlacedEvent(
        event_id="evt_001",
        timestamp=1700000000000,
        order_id="ord_001",
        symbol="NSE:RELIANCE-EQ",
        user_id="user_001",
        algo_id="ALGO_001",
        side="BUY",
        quantity=10.0,
        price=2500.0,
        order_type="LIMIT",
    )


def _order_filled(is_partial: bool = False) -> OrderFilledEvent:
    return OrderFilledEvent(
        event_id="evt_002",
        timestamp=1700000001000,
        order_id="ord_001",
        symbol="NSE:RELIANCE-EQ",
        user_id="user_001",
        side="BUY",
        fill_quantity=5.0 if is_partial else 10.0,
        fill_price=2500.0,
        fill_id="fill_001",
        is_partial=is_partial,
        remaining_quantity=5.0 if is_partial else 0.0,
    )


def _order_cancelled() -> OrderCancelledEvent:
    return OrderCancelledEvent(
        event_id="evt_003",
        timestamp=1700000002000,
        order_id="ord_001",
        symbol="NSE:RELIANCE-EQ",
        user_id="user_001",
        reason="user_cancel",
        cancelled_by="USER",
    )


def _order_rejected() -> OrderRejectedEvent:
    return OrderRejectedEvent(
        event_id="evt_004",
        timestamp=1700000003000,
        order_id="ord_001",
        symbol="NSE:RELIANCE-EQ",
        user_id="user_001",
        rejection_reason="insufficient_margin",
        rejected_by="RISK_MANAGER",
    )


def _position_closed() -> PositionClosedEvent:
    return PositionClosedEvent(
        event_id="evt_005",
        timestamp=1700000010000,
        symbol="NSE:RELIANCE-EQ",
        user_id="user_001",
        realized_pnl=5000.0,
        exit_price=2750.0,
        entry_price=2500.0,
        holding_period_ms=3600000,
    )


# ── OrderBookView Tests ─────────────────────────────────────────────────


class TestOrderBookView:
    """Test OrderBookView projection."""

    @pytest.fixture
    def mock_redis(self):
        r = AsyncMock()
        r.exists = AsyncMock(return_value=0)  # idempotency guard: not yet processed
        r.setex = AsyncMock()  # mark_processed
        pipe = MagicMock()
        pipe.__aenter__ = AsyncMock(return_value=pipe)
        pipe.__aexit__ = AsyncMock(return_value=False)
        pipe.execute = AsyncMock(return_value=[])
        r.pipeline = MagicMock(return_value=pipe)
        return r, pipe

    @pytest.mark.asyncio
    async def test_order_placed_adds_to_book(self, mock_redis):
        r, pipe = mock_redis
        from chetak_projections import OrderBookView

        view = OrderBookView(r)
        await view.handle_event(_order_placed())

        pipe.sadd.assert_called_once_with("open_orders:user_001", "ord_001")
        pipe.hset.assert_called()
        # Verify detail key includes order_id
        detail_call = pipe.hset.call_args_list[0]
        assert detail_call.args[0] == "order_details:ord_001"

    @pytest.mark.asyncio
    async def test_order_cancelled_removes_from_book(self, mock_redis):
        r, pipe = mock_redis
        from chetak_projections import OrderBookView

        view = OrderBookView(r)
        await view.handle_event(_order_cancelled())

        pipe.srem.assert_called_once_with("open_orders:user_001", "ord_001")
        # Status set to CANCELLED
        detail_call = pipe.hset.call_args
        assert detail_call.args[0] == "order_details:ord_001"
        assert detail_call.kwargs["mapping"]["status"] == "CANCELLED"

    @pytest.mark.asyncio
    async def test_order_rejected_removes_from_book(self, mock_redis):
        r, pipe = mock_redis
        from chetak_projections import OrderBookView

        view = OrderBookView(r)
        await view.handle_event(_order_rejected())

        pipe.srem.assert_called_once_with("open_orders:user_001", "ord_001")
        detail_call = pipe.hset.call_args
        assert detail_call.kwargs["mapping"]["status"] == "REJECTED"

    @pytest.mark.asyncio
    async def test_full_fill_removes_from_open_orders(self, mock_redis):
        r, pipe = mock_redis
        from chetak_projections import OrderBookView

        view = OrderBookView(r)
        event = _order_filled(is_partial=False)
        await view.handle_event(event)

        pipe.srem.assert_called_once_with("open_orders:user_001", "ord_001")

    @pytest.mark.asyncio
    async def test_partial_fill_keeps_in_open_orders(self, mock_redis):
        r, pipe = mock_redis
        from chetak_projections import OrderBookView

        view = OrderBookView(r)
        event = _order_filled(is_partial=True)
        await view.handle_event(event)

        pipe.srem.assert_not_called()


# ── PositionView Tests ───────────────────────────────────────────────────


class TestPositionView:
    """Test PositionView projection."""

    @pytest.fixture
    def mock_redis(self):
        r = AsyncMock()
        r.exists = AsyncMock(return_value=0)  # idempotency guard: not yet processed
        r.setex = AsyncMock()  # mark_processed
        r.hget = AsyncMock(return_value=None)
        pipe = MagicMock()
        pipe.__aenter__ = AsyncMock(return_value=pipe)
        pipe.__aexit__ = AsyncMock(return_value=False)
        pipe.execute = AsyncMock(return_value=[])
        r.pipeline = MagicMock(return_value=pipe)
        return r, pipe

    @pytest.mark.asyncio
    async def test_buy_fill_creates_position(self, mock_redis):
        r, pipe = mock_redis
        from chetak_projections import PositionView

        view = PositionView(r)
        event = _order_filled(is_partial=False)
        await view.handle_event(event)

        pipe.hset.assert_called()
        # Should set positions:user_001 -> NSE:RELIANCE-EQ = 10
        calls = pipe.hset.call_args_list
        assert any(c.args[0] == "positions:user_001" for c in calls)

    @pytest.mark.asyncio
    async def test_sell_fill_reduces_position(self, mock_redis):
        r, pipe = mock_redis
        # Simulate existing position of 10
        r.hget.return_value = b"10"
        from chetak_projections import PositionView

        view = PositionView(r)
        event = OrderFilledEvent(
            event_id="evt_sell",
            timestamp=1700000005000,
            order_id="ord_002",
            symbol="NSE:RELIANCE-EQ",
            user_id="user_001",
            side="SELL",
            fill_quantity=10.0,
            fill_price=2600.0,
            fill_id="fill_002",
        )
        await view.handle_event(event)

        # Net quantity should be 0, so position is deleted
        pipe.hdel.assert_called_with("positions:user_001", "NSE:RELIANCE-EQ")

    @pytest.mark.asyncio
    async def test_position_closed_removes(self, mock_redis):
        r, pipe = mock_redis
        from chetak_projections import PositionView

        view = PositionView(r)
        await view.handle_event(_position_closed())

        pipe.hdel.assert_called_with("positions:user_001", "NSE:RELIANCE-EQ")


# ── Consumer Rehydration Tests ───────────────────────────────────────────


class TestEventRehydration:
    """Test EventConsumer._rehydrate_event."""

    def test_rehydrate_order_placed(self):
        from chetak_projections.consumer import EventConsumer

        event = _order_placed()
        data = event.to_dict()
        result = EventConsumer._rehydrate_event(data)
        assert result is not None
        assert isinstance(result, OrderPlacedEvent)
        assert result.order_id == "ord_001"

    def test_rehydrate_order_filled(self):
        from chetak_projections.consumer import EventConsumer

        event = _order_filled()
        data = event.to_dict()
        result = EventConsumer._rehydrate_event(data)
        assert result is not None
        assert isinstance(result, OrderFilledEvent)
        assert result.fill_quantity == 10.0

    def test_rehydrate_order_cancelled(self):
        from chetak_projections.consumer import EventConsumer

        event = _order_cancelled()
        data = event.to_dict()
        result = EventConsumer._rehydrate_event(data)
        assert result is not None
        assert isinstance(result, OrderCancelledEvent)
        assert result.reason == "user_cancel"

    def test_rehydrate_order_rejected(self):
        from chetak_projections.consumer import EventConsumer

        event = _order_rejected()
        data = event.to_dict()
        result = EventConsumer._rehydrate_event(data)
        assert result is not None
        assert isinstance(result, OrderRejectedEvent)
        assert result.rejection_reason == "insufficient_margin"

    def test_rehydrate_position_closed(self):
        from chetak_projections.consumer import EventConsumer

        event = _position_closed()
        data = event.to_dict()
        result = EventConsumer._rehydrate_event(data)
        assert result is not None
        assert isinstance(result, PositionClosedEvent)
        assert result.realized_pnl == 5000.0

    def test_rehydrate_unknown_returns_none(self):
        from chetak_projections.consumer import EventConsumer

        result = EventConsumer._rehydrate_event({"foo": "bar"})
        assert result is None

    def test_rehydrate_legacy_fallback(self):
        """Legacy messages without event_type still deserialize."""
        from chetak_projections.consumer import EventConsumer

        data = _order_filled().to_dict()
        del data["event_type"]  # simulate legacy message
        result = EventConsumer._rehydrate_event(data)
        assert result is not None
        assert isinstance(result, OrderFilledEvent)
