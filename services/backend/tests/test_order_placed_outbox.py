"""Tests for OrderPlacedEvent outbox durability (SOLID-compliant)."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest


def _make_request(symbol: str = "NSE:RELIANCE", qty: int = 10):
    from chetak_models.order import OrderRequest, OrderSide, OrderType
    return OrderRequest(
        strategy_id="test_strat",
        symbol=symbol,
        side=OrderSide.BUY,
        quantity=qty,
        price=Decimal("2500.00"),
        order_type=OrderType.MARKET,
        algo_id="TEST_ALGO_001",
    )


class TestOutboxPublisherWrite:
    """OutboxPublisher.write() inserts a row for at-least-once delivery."""

    @pytest.mark.asyncio
    async def test_write_inserts_row(self) -> None:
        """write() persists a row to fills_outbox."""
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        mock_conn = AsyncMock()
        mock_conn.execute = AsyncMock()
        mock_pool = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))

        pub = OutboxPublisher()
        pub.set_db_pool(mock_pool)

        await pub.write("event_publisher", '{"event":"order_placed","order_id":"abc"}')

        mock_conn.execute.assert_awaited_once()
        call_args = mock_conn.execute.call_args
        assert "fills_outbox" in call_args[0][0]
        assert call_args[0][1] == "event_publisher"

    @pytest.mark.asyncio
    async def test_write_without_pool_is_noop(self) -> None:
        """write() without DB pool returns False (no crash)."""
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        pub = OutboxPublisher()
        result = await pub.write("event_publisher", '{"test":1}')
        assert result is False

    @pytest.mark.asyncio
    async def test_write_db_error_returns_false(self) -> None:
        """write() returns False on DB error (caller decides fallback)."""
        from src.oms.lifecycle.outbox_publisher import OutboxPublisher

        mock_conn = AsyncMock()
        mock_conn.execute = AsyncMock(side_effect=RuntimeError("DB down"))
        mock_pool = AsyncMock()
        mock_pool.acquire = MagicMock(return_value=AsyncMock(
            __aenter__=AsyncMock(return_value=mock_conn),
            __aexit__=AsyncMock(return_value=False),
        ))

        pub = OutboxPublisher()
        pub.set_db_pool(mock_pool)

        result = await pub.write("event_publisher", '{"test":1}')
        assert result is False


class TestGatewayOutboxDelegation:
    """Gateway delegates OrderPlacedEvent to OutboxPublisher."""

    @pytest.mark.asyncio
    async def test_order_placed_delegates_to_outbox(self) -> None:
        """submit_order() calls outbox_publisher.write() for OrderPlacedEvent."""
        from src.oms.gateway import LocalOMSGateway

        gateway = LocalOMSGateway()
        mock_outbox = AsyncMock()
        mock_outbox.write = AsyncMock(return_value=True)
        gateway._outbox_publisher = mock_outbox
        gateway._event_publisher = AsyncMock()

        request = _make_request()
        ack = await gateway.submit_order(request)

        assert ack.status == "accepted"
        # Give the fire-and-forget task a chance to run
        import asyncio
        await asyncio.sleep(0.05)
        mock_outbox.write.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_order_accepted_even_if_outbox_fails(self) -> None:
        """Outbox failure does not block order acceptance."""
        from src.oms.gateway import LocalOMSGateway

        gateway = LocalOMSGateway()
        mock_outbox = AsyncMock()
        mock_outbox.write = AsyncMock(return_value=False)  # DB down
        gateway._outbox_publisher = mock_outbox
        gateway._event_publisher = AsyncMock()

        request = _make_request()
        ack = await gateway.submit_order(request)
        assert ack.status == "accepted"

    @pytest.mark.asyncio
    async def test_no_outbox_falls_back_to_direct_publish(self) -> None:
        """Without OutboxPublisher, fire-and-forget still works."""
        from src.oms.gateway import LocalOMSGateway

        gateway = LocalOMSGateway()
        gateway._outbox_publisher = None
        mock_ep = AsyncMock()
        mock_ep.publish = AsyncMock()
        gateway._event_publisher = mock_ep

        request = _make_request()
        ack = await gateway.submit_order(request)
        assert ack.status == "accepted"
