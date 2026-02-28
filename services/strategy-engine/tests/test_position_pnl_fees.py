"""Tests that PositionManager passes fill.fees to realized_pnl."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from chetak_models.enums import OrderSide


def _make_fill(symbol, side, qty, price, fees=Decimal("0")):
    fill = MagicMock()
    fill.symbol = symbol
    fill.side = side
    fill.quantity = qty
    fill.fill_price = price
    fill.timestamp = 1000
    fill.order_id = "test-order-1"
    fill.fees = fees
    return fill


class TestPositionManagerFees:
    def test_fees_subtracted_from_realized_pnl(self) -> None:
        from src.positions.position_manager import PositionManager

        pm = PositionManager(strategy_id="test")

        # Open long position
        buy_fill = _make_fill("NSE:RELIANCE", OrderSide.BUY, 10, Decimal("2500"))
        pm.on_fill(buy_fill)
        assert pm.daily_realized_pnl == Decimal("0")

        # Close with profit but fees
        sell_fill = _make_fill(
            "NSE:RELIANCE", OrderSide.SELL, 10, Decimal("2550"),
            fees=Decimal("75"),
        )
        pm.on_fill(sell_fill)

        # Gross PnL: (2550-2500)*10 = 500. Net: 500 - 75 = 425
        assert pm.daily_realized_pnl == Decimal("425")

    def test_zero_fees_backward_compat(self) -> None:
        from src.positions.position_manager import PositionManager

        pm = PositionManager(strategy_id="test")

        buy_fill = _make_fill("NSE:RELIANCE", OrderSide.BUY, 10, Decimal("2500"))
        pm.on_fill(buy_fill)

        sell_fill = _make_fill("NSE:RELIANCE", OrderSide.SELL, 10, Decimal("2550"))
        pm.on_fill(sell_fill)

        # No fees -> pure gross PnL
        assert pm.daily_realized_pnl == Decimal("500")
