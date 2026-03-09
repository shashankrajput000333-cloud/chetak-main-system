"""Tests for MicroPositionSizer — half-Kelly sizing for micro accounts."""
from __future__ import annotations

from src.positions.micro_sizer import MicroPositionSizer, SizingInput


class TestMicroPositionSizer:
    """Half-Kelly position sizer tests."""

    def setup_method(self) -> None:
        self.sizer = MicroPositionSizer()

    def test_half_kelly_sizing(self) -> None:
        """Positive edge with Rs 1K capital and 5x leverage produces a trade."""
        inp = SizingInput(
            capital=1000,
            leverage=5,
            win_rate=0.6,
            avg_win=0.02,
            avg_loss=0.01,
            meta_confidence=0.85,
            price=500,
        )
        result = self.sizer.size(inp)
        assert result.quantity >= 1
        assert result.capital_allocated > 0
        assert result.half_kelly > 0

    def test_zero_on_low_edge(self) -> None:
        """Negative edge (bad win rate + worse payoff) produces zero quantity."""
        inp = SizingInput(
            capital=1000,
            leverage=5,
            win_rate=0.3,
            avg_win=0.01,
            avg_loss=0.02,
            meta_confidence=0.85,
            price=500,
        )
        result = self.sizer.size(inp)
        assert result.quantity == 0

    def test_max_risk_cap(self) -> None:
        """Even with high edge, capital allocated respects 25% conservative cap."""
        inp = SizingInput(
            capital=1000,
            leverage=5,
            win_rate=0.8,
            avg_win=0.05,
            avg_loss=0.01,
            price=50,
        )
        result = self.sizer.size(inp)
        # Hard risk cap: 2% of capital = Rs 20 max risk per trade
        # With avg_loss=0.01, price=50 → max_qty_by_risk = 20/(0.01*50) = 40
        # capital_allocated = qty * 50 → capped well under 250 (25% of 1000)
        assert result.capital_allocated <= 250

    def test_leverage_applied(self) -> None:
        """Higher leverage produces >= same quantity as lower leverage."""
        base = dict(
            capital=1000,
            win_rate=0.6,
            avg_win=0.02,
            avg_loss=0.01,
            meta_confidence=0.85,
            price=500,
        )
        low = self.sizer.size(SizingInput(**base, leverage=1))
        high = self.sizer.size(SizingInput(**base, leverage=5))
        assert high.quantity >= low.quantity
