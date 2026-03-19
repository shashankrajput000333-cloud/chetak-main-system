"""Contract tests: verify Decimal/float boundaries don't crash at runtime.

Documents the Decimal * float TypeError that caused 3 crashes in the
Mar 6 live session, and codifies the approved conversion patterns.
Also covers str roundtrips across the Redis serialization boundary.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

# ---------------------------------------------------------------------------
# Decimal x float TypeError (the root cause of Mar 6 crashes)
# ---------------------------------------------------------------------------


class TestDecimalFloatBoundary:
    """Decimal and float cannot be mixed in arithmetic -- code must convert."""

    def test_decimal_times_float_raises(self) -> None:
        """Decimal * float raises TypeError -- this is Python's design."""
        with pytest.raises(TypeError):
            Decimal("2450.50") * 0.05  # type: ignore[operator]

    def test_decimal_plus_float_raises(self) -> None:
        """Decimal + float also raises TypeError."""
        with pytest.raises(TypeError):
            Decimal("2450.50") + 0.05  # type: ignore[operator]

    def test_decimal_comparison_with_float_raises(self) -> None:
        """Decimal > float raises TypeError in older Python, works in 3.12+.

        In Python 3.12 comparison is allowed but arithmetic is not.
        This test documents the boundary.
        """
        # Comparison is allowed in Python 3.12+
        assert Decimal("100") > 50.0
        # But arithmetic is NOT
        with pytest.raises(TypeError):
            Decimal("100") * 0.5  # type: ignore[operator]


# ---------------------------------------------------------------------------
# Approved conversion patterns
# ---------------------------------------------------------------------------


class TestApprovedConversions:
    """Codify the two approved patterns for crossing the Decimal/float boundary."""

    def test_float_conversion_safe_for_comparison(self) -> None:
        """float(Decimal) is safe for price comparisons (15+ sig digits)."""
        price = Decimal("2450.50")
        threshold_pct = 0.05
        result = float(price) * threshold_pct
        assert abs(result - 122.525) < 0.001

    def test_decimal_str_conversion_for_precise_math(self) -> None:
        """Decimal(str(float)) preserves precision for Decimal arithmetic."""
        price = Decimal("2450.50")
        slippage = 0.001
        result = price * Decimal(str(slippage))
        assert result == Decimal("2.45050")

    def test_nse_tick_size_within_float_precision(self) -> None:
        """NSE tick size is 0.05 -- float has 15+ sig digits, safe for comparisons."""
        price = Decimal("2450.05")
        float_price = float(price)
        assert float_price == 2450.05  # Exact representation for .05


# ---------------------------------------------------------------------------
# Redis serialization boundary (str roundtrip)
# ---------------------------------------------------------------------------


class TestRedisDecimalBoundary:
    """Decimal values cross Redis as strings -- verify lossless roundtrip."""

    def test_decimal_str_roundtrip(self) -> None:
        """Decimal -> str -> Decimal preserves precision across Redis boundary."""
        original = Decimal("2450.50")
        wire = str(original)
        restored = Decimal(wire)
        assert original == restored

    def test_decimal_str_preserves_trailing_zeros(self) -> None:
        """str(Decimal) keeps trailing zeros -- important for price display."""
        val = Decimal("100.10")
        assert str(val) == "100.10"
        assert Decimal(str(val)) == val

    def test_decimal_from_float_str_safe(self) -> None:
        """Decimal(str(float)) is the safe way to convert float -> Decimal."""
        tick_price = 2450.75  # float from broker tick
        decimal_price = Decimal(str(tick_price))
        assert decimal_price == Decimal("2450.75")

    def test_decimal_from_float_direct_is_imprecise(self) -> None:
        """Decimal(float) captures float representation noise."""
        val = Decimal(0.1)  # noqa: PLW1508
        # This is NOT equal to Decimal("0.1") due to float representation
        assert val != Decimal("0.1")
        # The safe pattern avoids this
        assert Decimal(str(0.1)) == Decimal("0.1")


# ---------------------------------------------------------------------------
# Integer quantity boundary
# ---------------------------------------------------------------------------


class TestQuantityBoundary:
    """Order quantities must be integers (no fractional shares on NSE)."""

    def test_int_quantity_survives_json(self) -> None:
        """Integer quantity does not become float in JSON roundtrip."""
        import orjson
        payload = {"quantity": 10}
        deserialized = orjson.loads(orjson.dumps(payload))
        assert isinstance(deserialized["quantity"], int)
        assert deserialized["quantity"] == 10

    def test_zero_quantity_is_int(self) -> None:
        """Zero quantity is still int, not falsy float."""
        qty = 0
        assert isinstance(qty, int)
        assert qty == 0
