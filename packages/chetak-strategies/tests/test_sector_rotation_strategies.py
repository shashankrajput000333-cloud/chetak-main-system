"""Tests for sector-phase confidence adjustment in momentum strategies.

Verifies that strategies reduce confidence by 15% when the current sector
phase is 'lagging' or 'weakening', and leave it unchanged otherwise.
"""
from __future__ import annotations

from unittest.mock import MagicMock

from chetak_models.tick import NormalizedTick

from chetak_strategies.base import Signal
from chetak_strategies.builtin.momentum_intraday import MomentumIntradayStrategy
from chetak_strategies.builtin.mtf_confluence import MTFConfluenceStrategy
from chetak_strategies.builtin.vwap_momentum import VWAPMomentumStrategy


def _make_tick(symbol: str = "NSE:RELIANCE", price: float = 100.0, ts: int = 0) -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        price=price,
        timestamp=ts,
        volume=1000,
        bid=price - 0.1,
        ask=price + 0.1,
    )


# ── MomentumIntradayStrategy ──────────────────────────────────────────────


class TestMomentumIntradaySectorPhase:

    def test_lagging_sector_reduces_confidence(self) -> None:
        """phase='lagging' -> confidence * 0.85."""
        strat = MomentumIntradayStrategy()
        strat._current_sector_phase = "lagging"

        sig = Signal(
            strategy_id="m1", symbol="NSE:RELIANCE",
            signal_type=MagicMock(), price=100.0, confidence=0.8,
        )
        result = strat._apply_sector_adjustment(sig)
        assert abs(result.confidence - 0.8 * 0.85) < 1e-9

    def test_leading_sector_no_change(self) -> None:
        """phase='leading' -> confidence unchanged."""
        strat = MomentumIntradayStrategy()
        strat._current_sector_phase = "leading"

        sig = Signal(
            strategy_id="m1", symbol="NSE:RELIANCE",
            signal_type=MagicMock(), price=100.0, confidence=0.8,
        )
        result = strat._apply_sector_adjustment(sig)
        assert result.confidence == 0.8

    def test_weakening_sector_reduces_confidence(self) -> None:
        """phase='weakening' -> confidence * 0.85."""
        strat = MomentumIntradayStrategy()
        strat._current_sector_phase = "weakening"

        sig = Signal(
            strategy_id="m1", symbol="NSE:RELIANCE",
            signal_type=MagicMock(), price=100.0, confidence=1.0,
        )
        result = strat._apply_sector_adjustment(sig)
        assert result.confidence == 0.85


# ── MTFConfluenceStrategy ────────────────────────────────────────────────


class TestMTFConfluenceSectorPhase:

    def test_weakening_sector_reduces_confidence(self) -> None:
        """phase='weakening' -> confidence * 0.85."""
        strat = MTFConfluenceStrategy()
        strat._current_sector_phase = "weakening"

        sig = Signal(
            strategy_id="mtf1", symbol="NSE:TCS",
            signal_type=MagicMock(), price=3500.0, confidence=0.9,
        )
        result = strat._apply_sector_adjustment(sig)
        assert abs(result.confidence - 0.9 * 0.85) < 1e-9

    def test_improving_sector_no_change(self) -> None:
        """phase='improving' -> confidence unchanged."""
        strat = MTFConfluenceStrategy()
        strat._current_sector_phase = "improving"

        sig = Signal(
            strategy_id="mtf1", symbol="NSE:TCS",
            signal_type=MagicMock(), price=3500.0, confidence=0.7,
        )
        result = strat._apply_sector_adjustment(sig)
        assert result.confidence == 0.7


# ── VWAPMomentumStrategy ─────────────────────────────────────────────────


class TestVWAPMomentumSectorPhase:

    def test_no_sector_phase_no_change(self) -> None:
        """sector_phase=None (attribute not set) -> confidence unchanged."""
        strat = VWAPMomentumStrategy()
        # Do NOT set _current_sector_phase — getattr returns None

        sig = Signal(
            strategy_id="vwap1", symbol="NSE:INFY",
            signal_type=MagicMock(), price=1800.0, confidence=0.75,
        )
        result = strat._apply_sector_adjustment(sig)
        assert result.confidence == 0.75

    def test_lagging_sector_reduces_confidence(self) -> None:
        """phase='lagging' -> confidence * 0.85."""
        strat = VWAPMomentumStrategy()
        strat._current_sector_phase = "lagging"

        sig = Signal(
            strategy_id="vwap1", symbol="NSE:INFY",
            signal_type=MagicMock(), price=1800.0, confidence=0.6,
        )
        result = strat._apply_sector_adjustment(sig)
        assert abs(result.confidence - 0.6 * 0.85) < 1e-9

    def test_leading_sector_no_change(self) -> None:
        """phase='leading' -> confidence unchanged."""
        strat = VWAPMomentumStrategy()
        strat._current_sector_phase = "leading"

        sig = Signal(
            strategy_id="vwap1", symbol="NSE:INFY",
            signal_type=MagicMock(), price=1800.0, confidence=0.9,
        )
        result = strat._apply_sector_adjustment(sig)
        assert result.confidence == 0.9
