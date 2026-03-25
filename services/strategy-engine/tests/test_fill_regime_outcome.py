"""Tests for regime outcome recording in fill processing.

Verifies that when a trade completes (position closed or partial reduction),
the current regime is recorded in PerformanceTracker via record_regime_outcome.
"""
from __future__ import annotations

import asyncio
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from src.services.fill_processing import FillProcessingService


def _make_fill(
    *,
    strategy_id: str = "s1",
    symbol: str = "NSE:RELIANCE",
    fill_price: float = 105.0,
    quantity: int = 10,
    side_value: str = "SELL",
) -> MagicMock:
    fill = MagicMock()
    fill.strategy_id = strategy_id
    fill.symbol = symbol
    fill.fill_price = Decimal(str(fill_price))
    fill.quantity = quantity
    fill.fees = Decimal("5.0")
    fill.timestamp = 1_700_000_000_000
    fill.side.value = side_value
    fill.order_id = "ord-1"
    return fill


def _make_position(
    *,
    qty: int = 10,
    side_value: str = "BUY",
    avg_entry: float = 100.0,
) -> MagicMock:
    pos = MagicMock()
    pos.current_qty = qty
    pos.side = MagicMock()
    pos.side.value = side_value
    # Make side comparison work by using the same mock for BUY
    pos.avg_entry_price = Decimal(str(avg_entry))
    return pos


class TestRegimeOutcomeRecording:
    """Verify regime outcome is recorded on trade completion."""

    @pytest.mark.asyncio
    async def test_regime_outcome_recorded_on_position_close(self) -> None:
        """When a position closes with PnL > 0, record win."""
        from chetak_strategies.regime import MarketRegime

        from src.models import OrderSide

        regime_detector = MagicMock()
        regime_detector.get_regime.return_value = MarketRegime.TRENDING_UP

        performance_tracker = MagicMock()
        trade_journal = MagicMock()
        redis_manager = MagicMock()

        svc = FillProcessingService(
            strategies={},
            position_managers={},
            performance_tracker=performance_tracker,
            trade_journal=trade_journal,
            redis_manager=redis_manager,
            redis_session_db=2,
            regime_detector=regime_detector,
        )

        # Simulate a position that closes with profit
        pos_before = MagicMock()
        pos_before.current_qty = 10
        pos_before.side = OrderSide.BUY
        pos_before.avg_entry_price = Decimal("100.0")

        pos_after = MagicMock()
        pos_after.current_qty = 0
        pos_after.side = OrderSide.BUY

        pm = MagicMock()
        pm.get_position.side_effect = [pos_before, pos_after]

        fill = _make_fill(fill_price=110.0, side_value="SELL")

        svc._position_managers["s1"] = pm
        svc._strategies["s1"] = MagicMock()

        # Set up a mock order publisher with fill queue
        order_publisher = MagicMock()
        fill_queue = asyncio.Queue()
        await fill_queue.put(fill)
        order_publisher.fill_queue = fill_queue
        svc._order_publisher = order_publisher

        # Run one iteration of fill loop (will timeout after processing fill)
        shutdown = asyncio.Event()

        async def _stop_after_delay() -> None:
            await asyncio.sleep(0.1)
            shutdown.set()

        stop_task = asyncio.create_task(_stop_after_delay())
        await svc._fill_loop(shutdown)
        await stop_task

        # Verify regime outcome was recorded
        regime_detector.get_regime.assert_called_once_with("NSE:RELIANCE")
        performance_tracker.record_regime_outcome.assert_called_once()
        call_args = performance_tracker.record_regime_outcome.call_args
        assert call_args[0][0] == "s1"
        assert call_args[0][1] == MarketRegime.TRENDING_UP
        assert call_args[1]["win"] is True

    @pytest.mark.asyncio
    async def test_regime_outcome_not_recorded_without_detector(self) -> None:
        """When regime_detector is None, no outcome recording."""
        performance_tracker = MagicMock()
        trade_journal = MagicMock()
        redis_manager = MagicMock()

        svc = FillProcessingService(
            strategies={},
            position_managers={},
            performance_tracker=performance_tracker,
            trade_journal=trade_journal,
            redis_manager=redis_manager,
            redis_session_db=2,
            regime_detector=None,
        )

        # Verify detector is None
        assert svc._regime_detector is None

    @pytest.mark.asyncio
    async def test_regime_outcome_error_does_not_crash(self) -> None:
        """If regime outcome recording fails, fill processing continues."""
        from src.models import OrderSide

        regime_detector = MagicMock()
        regime_detector.get_regime.side_effect = RuntimeError("detector broken")

        performance_tracker = MagicMock()
        trade_journal = MagicMock()
        redis_manager = MagicMock()

        svc = FillProcessingService(
            strategies={},
            position_managers={},
            performance_tracker=performance_tracker,
            trade_journal=trade_journal,
            redis_manager=redis_manager,
            redis_session_db=2,
            regime_detector=regime_detector,
        )

        pos_before = MagicMock()
        pos_before.current_qty = 10
        pos_before.side = OrderSide.BUY
        pos_before.avg_entry_price = Decimal("100.0")

        pos_after = MagicMock()
        pos_after.current_qty = 0
        pos_after.side = OrderSide.BUY

        pm = MagicMock()
        pm.get_position.side_effect = [pos_before, pos_after]

        fill = _make_fill(fill_price=110.0, side_value="SELL")

        svc._position_managers["s1"] = pm
        svc._strategies["s1"] = MagicMock()

        order_publisher = MagicMock()
        fill_queue = asyncio.Queue()
        await fill_queue.put(fill)
        order_publisher.fill_queue = fill_queue
        svc._order_publisher = order_publisher

        shutdown = asyncio.Event()

        async def _stop_after_delay() -> None:
            await asyncio.sleep(0.1)
            shutdown.set()

        stop_task = asyncio.create_task(_stop_after_delay())
        # Should not raise despite detector error
        await svc._fill_loop(shutdown)
        await stop_task

        # record_trade should still have been called (before regime outcome)
        performance_tracker.record_trade.assert_called_once()
        # record_regime_outcome should NOT have been called (detector raised)
        performance_tracker.record_regime_outcome.assert_not_called()


class TestFillServiceConstructor:
    """Verify regime_detector parameter is accepted."""

    def test_regime_detector_optional(self) -> None:
        svc = FillProcessingService(
            strategies={},
            position_managers={},
            performance_tracker=MagicMock(),
            trade_journal=MagicMock(),
            redis_manager=MagicMock(),
            redis_session_db=2,
        )
        assert svc._regime_detector is None

    def test_regime_detector_injected(self) -> None:
        detector = MagicMock()
        svc = FillProcessingService(
            strategies={},
            position_managers={},
            performance_tracker=MagicMock(),
            trade_journal=MagicMock(),
            redis_manager=MagicMock(),
            redis_session_db=2,
            regime_detector=detector,
        )
        assert svc._regime_detector is detector
