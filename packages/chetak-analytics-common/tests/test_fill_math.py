"""Tests for chetak_analytics_common.fill_math."""
from __future__ import annotations

from decimal import Decimal

import pytest

from chetak_analytics_common.fill_math import (
    realized_pnl,
    slippage_bps,
    unrealized_pnl,
    update_avg_price,
    weighted_avg_price,
)

# ── weighted_avg_price ───────────────────────────────────────────────


class TestWeightedAvgPrice:
    def test_empty(self) -> None:
        assert weighted_avg_price([]) == Decimal("0")

    def test_single_fill(self) -> None:
        result = weighted_avg_price([(Decimal("100.50"), 10)])
        assert result == Decimal("100.50")

    def test_two_fills_same_qty(self) -> None:
        result = weighted_avg_price([
            (Decimal("100"), 10),
            (Decimal("200"), 10),
        ])
        assert result == Decimal("150")

    def test_two_fills_different_qty(self) -> None:
        # (100*30 + 200*10) / 40 = 5000/40 = 125
        result = weighted_avg_price([
            (Decimal("100"), 30),
            (Decimal("200"), 10),
        ])
        assert result == Decimal("125")

    def test_zero_total_qty(self) -> None:
        assert weighted_avg_price([(Decimal("100"), 0)]) == Decimal("0")


# ── update_avg_price ─────────────────────────────────────────────────


class TestUpdateAvgPrice:
    def test_from_zero(self) -> None:
        result = update_avg_price(Decimal("0"), 0, Decimal("100"), 10)
        assert result == Decimal("100")

    def test_add_to_existing(self) -> None:
        # (100*10 + 200*10) / 20 = 150
        result = update_avg_price(Decimal("100"), 10, Decimal("200"), 10)
        assert result == Decimal("150")

    def test_consistency_with_weighted(self) -> None:
        """Incremental form must match batch form."""
        fills = [
            (Decimal("2450.50"), 100),
            (Decimal("2455.00"), 50),
            (Decimal("2448.25"), 75),
        ]
        batch = weighted_avg_price(fills)

        # Incremental
        avg = Decimal("0")
        qty = 0
        for price, q in fills:
            avg = update_avg_price(avg, qty, price, q)
            qty += q

        assert avg == pytest.approx(batch, abs=Decimal("0.0001"))

    def test_zero_qty_result(self) -> None:
        assert update_avg_price(Decimal("100"), 0, Decimal("0"), 0) == Decimal("0")


# ── slippage_bps ─────────────────────────────────────────────────────


class TestSlippageBps:
    def test_no_slippage(self) -> None:
        result = slippage_bps(Decimal("100"), Decimal("100"))
        assert result == Decimal("0")

    def test_positive_slippage_buy(self) -> None:
        # Fill at 101, expected 100 -> 100 bps
        result = slippage_bps(Decimal("101"), Decimal("100"), is_buy=True)
        assert result == Decimal("100")

    def test_negative_slippage_buy(self) -> None:
        # Fill at 99, expected 100 -> -100 bps (better than expected)
        result = slippage_bps(Decimal("99"), Decimal("100"), is_buy=True)
        assert result == Decimal("-100")

    def test_positive_slippage_sell(self) -> None:
        # Fill at 99, expected 100 -> 100 bps (worse than expected for sell)
        result = slippage_bps(Decimal("99"), Decimal("100"), is_buy=False)
        assert result == Decimal("100")

    def test_negative_slippage_sell(self) -> None:
        # Fill at 101, expected 100 -> -100 bps (better than expected for sell)
        result = slippage_bps(Decimal("101"), Decimal("100"), is_buy=False)
        assert result == Decimal("-100")

    def test_zero_expected(self) -> None:
        assert slippage_bps(Decimal("100"), Decimal("0")) == Decimal("0")

    def test_negative_expected(self) -> None:
        assert slippage_bps(Decimal("100"), Decimal("-1")) == Decimal("0")


# ── realized_pnl ─────────────────────────────────────────────────────


class TestRealizedPnl:
    def test_long_profit(self) -> None:
        result = realized_pnl(Decimal("100"), Decimal("110"), 10, is_long=True)
        assert result == Decimal("100")  # (110-100)*10

    def test_long_loss(self) -> None:
        result = realized_pnl(Decimal("100"), Decimal("90"), 10, is_long=True)
        assert result == Decimal("-100")

    def test_short_profit(self) -> None:
        result = realized_pnl(Decimal("100"), Decimal("90"), 10, is_long=False)
        assert result == Decimal("100")  # (100-90)*10

    def test_short_loss(self) -> None:
        result = realized_pnl(Decimal("100"), Decimal("110"), 10, is_long=False)
        assert result == Decimal("-100")

    def test_zero_qty(self) -> None:
        result = realized_pnl(Decimal("100"), Decimal("110"), 0, is_long=True)
        assert result == Decimal("0")

    def test_long_profit_with_fees(self) -> None:
        """Fees reduce realized PnL."""
        result = realized_pnl(
            Decimal("100"), Decimal("110"), 10, is_long=True,
            fees=Decimal("15"),
        )
        assert result == Decimal("85")  # (110-100)*10 - 15

    def test_short_profit_with_fees(self) -> None:
        result = realized_pnl(
            Decimal("100"), Decimal("90"), 10, is_long=False,
            fees=Decimal("10"),
        )
        assert result == Decimal("90")  # (100-90)*10 - 10

    def test_fees_default_zero_backward_compat(self) -> None:
        """Existing callers without fees arg still work."""
        result = realized_pnl(Decimal("100"), Decimal("110"), 10, is_long=True)
        assert result == Decimal("100")  # no change

    def test_fees_can_exceed_gross_pnl(self) -> None:
        """Fees can turn a gross profit into a net loss."""
        result = realized_pnl(
            Decimal("100"), Decimal("101"), 10, is_long=True,
            fees=Decimal("20"),
        )
        assert result == Decimal("-10")  # (101-100)*10 - 20


# ── unrealized_pnl ───────────────────────────────────────────────────


class TestUnrealizedPnl:
    def test_long_profit(self) -> None:
        result = unrealized_pnl(Decimal("100"), Decimal("105"), 20, is_long=True)
        assert result == Decimal("100")  # (105-100)*20

    def test_long_loss(self) -> None:
        result = unrealized_pnl(Decimal("100"), Decimal("95"), 20, is_long=True)
        assert result == Decimal("-100")

    def test_short_profit(self) -> None:
        result = unrealized_pnl(Decimal("100"), Decimal("95"), 20, is_long=False)
        assert result == Decimal("100")

    def test_short_loss(self) -> None:
        result = unrealized_pnl(Decimal("100"), Decimal("105"), 20, is_long=False)
        assert result == Decimal("-100")
