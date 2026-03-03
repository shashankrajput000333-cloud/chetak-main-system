"""Tests for per-stock circuit band classification (NSE/SEBI rules)."""
from __future__ import annotations

import math

from chetak_risk_common.circuit_bands import get_circuit_band_pct


class TestFnoNoLimit:
    """F&O stocks have no circuit limit — band should be infinity."""

    def test_fno_returns_inf(self) -> None:
        result = get_circuit_band_pct("RELIANCE", is_fno=True)
        assert result == float("inf")
        assert math.isinf(result)

    def test_fno_overrides_market_cap(self) -> None:
        """F&O flag takes precedence over market_cap_tier."""
        result = get_circuit_band_pct("RELIANCE", is_fno=True, market_cap_tier="small")
        assert math.isinf(result)


class TestAsmGsm:
    """ASM stocks get 2%, GSM stocks get 5%."""

    def test_asm_returns_2(self) -> None:
        result = get_circuit_band_pct("COFFEEDAY", is_asm=True)
        assert result == 2.0

    def test_asm_overrides_market_cap(self) -> None:
        """ASM flag takes precedence over large-cap tier."""
        result = get_circuit_band_pct("COFFEEDAY", is_asm=True, market_cap_tier="large")
        assert result == 2.0


class TestLargeCap:
    """Large-cap stocks (Nifty 50 / Next 50) get 20%."""

    def test_large_cap_returns_20(self) -> None:
        result = get_circuit_band_pct("TCS", market_cap_tier="large")
        assert result == 20.0

    def test_default_is_large_cap(self) -> None:
        """Default market_cap_tier should be 'large'."""
        result = get_circuit_band_pct("INFY")
        assert result == 20.0


class TestSmallMicroCap:
    """Small-cap and micro-cap stocks get 5%."""

    def test_small_cap_returns_5(self) -> None:
        result = get_circuit_band_pct("OBSCURECORP", market_cap_tier="small")
        assert result == 5.0

    def test_micro_cap_returns_5(self) -> None:
        result = get_circuit_band_pct("TINYCORP", market_cap_tier="micro")
        assert result == 5.0

    def test_mid_cap_returns_10(self) -> None:
        result = get_circuit_band_pct("MIDCORP", market_cap_tier="mid")
        assert result == 10.0


class TestPriorityOrder:
    """Flags have priority: F&O > ASM > market_cap_tier."""

    def test_fno_beats_asm(self) -> None:
        result = get_circuit_band_pct("X", is_fno=True, is_asm=True)
        assert math.isinf(result)

    def test_asm_beats_large_cap(self) -> None:
        result = get_circuit_band_pct("X", is_asm=True, market_cap_tier="large")
        assert result == 2.0
