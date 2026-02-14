"""Tests for position management."""

from __future__ import annotations

import pytest

from src.models import NormalizedTick, OrderFill, OrderSide
from src.positions.position_manager import PositionManager
from src.positions.trailing_stop import StopConfig, TrailingStopManager


class TestPositionManager:
    def setup_method(self) -> None:
        self.pm = PositionManager(
            strategy_id="test", max_position_size=100, risk_budget=50_000.0
        )

    def test_on_fill_creates_position(self, sample_fill: OrderFill) -> None:
        self.pm.on_fill(sample_fill)
        pos = self.pm.get_position("NSE:RELIANCE-EQ")
        assert pos is not None
        assert pos.current_qty == 10
        assert pos.avg_entry_price == 2456.75

    def test_multiple_fills_average_price(self) -> None:
        self.pm.on_fill(
            OrderFill("1", "test", "NSE:A", OrderSide.BUY, 10, 100.0, 1000)
        )
        self.pm.on_fill(
            OrderFill("2", "test", "NSE:A", OrderSide.BUY, 10, 200.0, 2000)
        )
        pos = self.pm.get_position("NSE:A")
        assert pos is not None
        assert pos.current_qty == 20
        assert pos.avg_entry_price == 150.0  # (10*100 + 10*200) / 20

    def test_closing_fill_realises_pnl(self) -> None:
        self.pm.on_fill(
            OrderFill("1", "test", "NSE:A", OrderSide.BUY, 10, 100.0, 1000)
        )
        self.pm.on_fill(
            OrderFill("2", "test", "NSE:A", OrderSide.SELL, 10, 120.0, 2000)
        )
        # Position should be closed
        pos = self.pm.get_position("NSE:A")
        assert pos is None  # qty=0 -> None
        assert self.pm.daily_realized_pnl == 200.0  # (120-100)*10

    def test_mark_to_market(self) -> None:
        self.pm.on_fill(
            OrderFill("1", "test", "NSE:A", OrderSide.BUY, 10, 100.0, 1000)
        )
        tick = NormalizedTick(symbol="NSE:A", timestamp=2000, price=110.0, volume=0)
        self.pm.mark_to_market(tick)
        pos = self.pm.get_position("NSE:A")
        assert pos is not None
        assert pos.unrealized_pnl == 100.0  # (110-100)*10

    def test_calculate_quantity(self) -> None:
        qty = self.pm.calculate_quantity("NSE:A", 500.0)
        # min(100, 50_000/500) = min(100, 100) = 100
        assert qty == 100

    def test_calculate_quantity_with_existing_position(self) -> None:
        self.pm.on_fill(
            OrderFill("1", "test", "NSE:A", OrderSide.BUY, 80, 100.0, 1000)
        )
        qty = self.pm.calculate_quantity("NSE:A", 100.0)
        # max_position=100, current=80, available=20
        assert qty == 20


class TestTrailingStopManager:
    def test_trailing_stop_hit_long(self) -> None:
        from src.models import Position

        tsm = TrailingStopManager(StopConfig(trail_pct=2.0, initial_stop_pct=3.0))

        pos = Position(strategy_id="test", symbol="NSE:A", side=OrderSide.BUY)
        pos.current_qty = 10
        pos.avg_entry_price = 100.0
        tsm.initialize_stop(pos)
        assert pos.trailing_stop == 97.0  # 100 * 0.97

        # Price goes up -> stop moves up
        tick_up = NormalizedTick(symbol="NSE:A", timestamp=1, price=110.0, volume=0)
        result = tsm.update(pos, tick_up)
        assert result is None
        assert pos.trailing_stop > 97.0  # moved up

        # Price drops below trailing stop
        tick_down = NormalizedTick(symbol="NSE:A", timestamp=2, price=105.0, volume=0)
        result = tsm.update(pos, tick_down)
        # If price is above trailing stop, no signal
        # If below, we get a SELL signal

    def test_trailing_stop_never_moves_down_for_long(self) -> None:
        from src.models import Position

        tsm = TrailingStopManager(StopConfig(trail_pct=2.0))
        pos = Position(strategy_id="test", symbol="NSE:A", side=OrderSide.BUY)
        pos.current_qty = 10
        pos.avg_entry_price = 100.0
        pos.trailing_stop = 95.0

        # Price at 110 -> stop should be 110 - 2% = 107.8
        tick1 = NormalizedTick(symbol="NSE:A", timestamp=1, price=110.0, volume=0)
        tsm.update(pos, tick1)
        stop_after_up = pos.trailing_stop

        # Price dips to 108 -> stop should NOT decrease
        tick2 = NormalizedTick(symbol="NSE:A", timestamp=2, price=108.0, volume=0)
        tsm.update(pos, tick2)
        assert pos.trailing_stop >= stop_after_up
