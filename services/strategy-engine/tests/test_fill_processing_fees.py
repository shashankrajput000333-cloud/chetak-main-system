"""Test that fill processing passes fees to realized_pnl calculation."""
from __future__ import annotations

import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from chetak_models.enums import OrderSide
from chetak_models.order import OrderFill


def _make_fill(
    strategy_id: str = "test_strat",
    symbol: str = "NSE:RELIANCE",
    side: OrderSide = OrderSide.SELL,
    quantity: int = 10,
    fill_price: Decimal = Decimal("110.00"),
    fees: Decimal = Decimal("15.00"),
) -> OrderFill:
    return OrderFill(
        order_id="ORD-001",
        strategy_id=strategy_id,
        symbol=symbol,
        side=side,
        quantity=quantity,
        fill_price=fill_price,
        timestamp=1000,
        fees=fees,
    )


def _make_service():
    """Create FillProcessingService with mocked deps matching real constructor."""
    from src.services.fill_processing import FillProcessingService

    mock_publisher = MagicMock()
    mock_publisher.fill_queue = asyncio.Queue()

    svc = FillProcessingService(
        strategies={},
        position_managers={},
        performance_tracker=MagicMock(),
        trade_journal=MagicMock(),
        redis_manager=AsyncMock(),
        redis_session_db=2,
    )
    svc.set_order_publisher(mock_publisher)
    return svc


class TestFillProcessingFees:
    """Verify fill_processing passes fees to realized_pnl."""

    @pytest.mark.asyncio
    async def test_fees_subtracted_from_pnl(self) -> None:
        """Closing fill should include fees in PnL calculation."""
        from src.services.fill_processing import FillProcessingService

        # Before fill: long 10 shares at 100
        pos_before = MagicMock()
        pos_before.current_qty = 10
        pos_before.side = OrderSide.BUY
        pos_before.avg_entry_price = Decimal("100.00")

        # After fill: position closed (qty=0)
        pos_after = MagicMock()
        pos_after.current_qty = 0
        pos_after.side = OrderSide.BUY

        mock_pm = MagicMock()
        mock_pm.get_position = MagicMock(side_effect=[pos_before, pos_after])
        mock_pm.on_fill = MagicMock()

        mock_tracker = MagicMock()
        mock_journal = MagicMock()

        svc = FillProcessingService(
            strategies={},
            position_managers={"test_strat": mock_pm},
            performance_tracker=mock_tracker,
            trade_journal=mock_journal,
            redis_manager=AsyncMock(),
            redis_session_db=2,
        )
        mock_publisher = MagicMock()
        mock_publisher.fill_queue = asyncio.Queue()
        svc.set_order_publisher(mock_publisher)

        fill = _make_fill(fees=Decimal("15.00"))

        # Put fill in queue and run one iteration of the fill loop
        await mock_publisher.fill_queue.put(fill)
        shutdown = asyncio.Event()

        # Run _fill_loop in background, let it process one fill, then stop
        async def _stop_after_delay():
            await asyncio.sleep(0.1)
            shutdown.set()

        await asyncio.gather(
            svc._fill_loop(shutdown),
            _stop_after_delay(),
        )

        # Check that PnL recorded includes fees
        # Gross PnL: (110-100)*10 = 100. Net: 100-15 = 85
        mock_tracker.record_trade.assert_called_once()
        trade_record = mock_tracker.record_trade.call_args[0][0]
        assert trade_record.pnl == pytest.approx(85.0)
        assert trade_record.fees == pytest.approx(15.0)

    @pytest.mark.asyncio
    async def test_zero_fees_backward_compat(self) -> None:
        """Fill with fees=0 should produce gross PnL (backward compatible)."""
        from src.services.fill_processing import FillProcessingService

        pos_before = MagicMock()
        pos_before.current_qty = 10
        pos_before.side = OrderSide.BUY
        pos_before.avg_entry_price = Decimal("100.00")

        pos_after = MagicMock()
        pos_after.current_qty = 0
        pos_after.side = OrderSide.BUY

        mock_pm = MagicMock()
        mock_pm.get_position = MagicMock(side_effect=[pos_before, pos_after])
        mock_pm.on_fill = MagicMock()

        mock_tracker = MagicMock()
        mock_journal = MagicMock()

        svc = FillProcessingService(
            strategies={},
            position_managers={"test_strat": mock_pm},
            performance_tracker=mock_tracker,
            trade_journal=mock_journal,
            redis_manager=AsyncMock(),
            redis_session_db=2,
        )
        mock_publisher = MagicMock()
        mock_publisher.fill_queue = asyncio.Queue()
        svc.set_order_publisher(mock_publisher)

        fill = _make_fill(fees=Decimal("0"))
        await mock_publisher.fill_queue.put(fill)
        shutdown = asyncio.Event()

        async def _stop_after_delay():
            await asyncio.sleep(0.1)
            shutdown.set()

        await asyncio.gather(
            svc._fill_loop(shutdown),
            _stop_after_delay(),
        )

        trade_record = mock_tracker.record_trade.call_args[0][0]
        # Gross PnL: (110-100)*10 = 100, no fees
        assert trade_record.pnl == pytest.approx(100.0)
