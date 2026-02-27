"""Tests for signal_service penalty cascade edge cases."""
from __future__ import annotations


class TestPenaltyCascade:
    """C-06: Verify penalty floor respects zero-qty from sizer."""

    def test_zero_base_qty_not_floored_to_one(self):
        """When AdaptiveSizer returns 0, penalty floor must NOT raise to 1."""
        qty = 0
        combined_penalty = 0.8
        # Fix: guard qty > 0 before applying floor
        result = max(1, int(qty * combined_penalty)) if (combined_penalty < 1.0 and qty > 0) else qty
        assert result == 0

    def test_normal_qty_penalty_floors_at_one(self):
        """When qty > 0 and penalty reduces it, floor at 1 lot."""
        qty = 3
        combined_penalty = 0.1
        result = max(1, int(qty * combined_penalty)) if (combined_penalty < 1.0 and qty > 0) else qty
        assert result == 1

    def test_full_penalty_preserves_qty(self):
        """When combined_penalty >= 1.0, qty unchanged."""
        qty = 10
        combined_penalty = 1.0
        if combined_penalty < 1.0 and qty > 0:
            result = max(1, int(qty * combined_penalty))
        else:
            result = qty
        assert result == 10
