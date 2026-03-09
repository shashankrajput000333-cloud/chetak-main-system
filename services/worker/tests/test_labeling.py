"""Tests for TripleBarrierLabeler (Lopez de Prado triple barrier method)."""
from __future__ import annotations

import math

import pytest

from src.ml.labeling import BarrierConfig, Label, TripleBarrierLabeler


class TestTripleBarrierLabeler:
    """Triple barrier labeling tests."""

    def test_upper_barrier_hit(self) -> None:
        """Price rises sharply -> label=1, barrier_hit='upper'."""
        config = BarrierConfig(profit_take_atr=2.0, stop_loss_atr=1.0, max_holding_bars=10)
        labeler = TripleBarrierLabeler(config)

        # Entry at 100, ATR=1 -> upper barrier at 102, lower at 99
        # Price rises to 103 on bar 2
        closes = [100.0, 101.0, 103.0, 103.0, 103.0]
        highs = [100.5, 101.5, 103.5, 103.5, 103.5]
        lows = [99.5, 100.5, 102.5, 102.5, 102.5]
        atr = [1.0, 1.0, 1.0, 1.0, 1.0]

        labels = labeler.label(closes, highs, lows, atr)

        # First entry (i=0): upper barrier = 102, high[1]=101.5 < 102, high[2]=103.5 >= 102 -> upper
        entry_label = labels[0]
        assert entry_label.label == 1
        assert entry_label.barrier_hit == "upper"
        assert entry_label.holding_bars == 2
        assert entry_label.return_pct > 0

    def test_lower_barrier_hit(self) -> None:
        """Price drops sharply -> label=0, barrier_hit='lower'."""
        config = BarrierConfig(profit_take_atr=2.0, stop_loss_atr=1.0, max_holding_bars=10)
        labeler = TripleBarrierLabeler(config)

        # Entry at 100, ATR=1 -> upper barrier at 102, lower at 99
        # Price drops to 98 on bar 1
        closes = [100.0, 98.0, 97.0, 97.0, 97.0]
        highs = [100.5, 98.5, 97.5, 97.5, 97.5]
        lows = [99.5, 97.5, 96.5, 96.5, 96.5]
        atr = [1.0, 1.0, 1.0, 1.0, 1.0]

        labels = labeler.label(closes, highs, lows, atr)

        entry_label = labels[0]
        assert entry_label.label == 0
        assert entry_label.barrier_hit == "lower"
        assert entry_label.holding_bars == 1
        assert entry_label.return_pct < 0

    def test_time_barrier_hit(self) -> None:
        """Flat price within barriers -> barrier_hit='time'."""
        config = BarrierConfig(profit_take_atr=2.0, stop_loss_atr=1.0, max_holding_bars=3)
        labeler = TripleBarrierLabeler(config)

        # Entry at 100, ATR=1 -> upper=102, lower=99
        # Price stays flat within barriers for all bars
        closes = [100.0, 100.1, 100.0, 99.9, 100.0]
        highs = [100.2, 100.3, 100.2, 100.1, 100.2]
        lows = [99.8, 99.9, 99.8, 99.7, 99.8]
        atr = [1.0, 1.0, 1.0, 1.0, 1.0]

        labels = labeler.label(closes, highs, lows, atr)

        entry_label = labels[0]
        assert entry_label.barrier_hit == "time"
        assert entry_label.holding_bars == 3
        # Return is near zero for flat price
        assert abs(entry_label.return_pct) < 0.01

    def test_volatility_adaptive(self) -> None:
        """ATR=1 -> upper barrier hit; ATR=5 (wider barriers) -> time barrier hit."""
        # Same price series, different ATR
        closes = [100.0, 101.0, 102.5, 102.0, 101.5]
        highs = [100.5, 101.5, 103.0, 102.5, 102.0]
        lows = [99.5, 100.5, 102.0, 101.5, 101.0]

        config = BarrierConfig(profit_take_atr=2.0, stop_loss_atr=1.0, max_holding_bars=3)
        labeler = TripleBarrierLabeler(config)

        # ATR=1: upper barrier at 102, high[2]=103 >= 102 -> upper hit
        atr_narrow = [1.0, 1.0, 1.0, 1.0, 1.0]
        labels_narrow = labeler.label(closes, highs, lows, atr_narrow)
        assert labels_narrow[0].barrier_hit == "upper"
        assert labels_narrow[0].label == 1

        # ATR=5: upper barrier at 110, lower at 95 -> neither hit in 3 bars -> time
        atr_wide = [5.0, 5.0, 5.0, 5.0, 5.0]
        labels_wide = labeler.label(closes, highs, lows, atr_wide)
        assert labels_wide[0].barrier_hit == "time"
