"""Tests for FillQualityScorer."""
from __future__ import annotations

import pytest

from src.analytics.fill_quality_scorer import FillQuality, FillQualityScorer


def test_slippage_bps_buy():
    scorer = FillQualityScorer()
    bps = scorer.compute_slippage_bps(signal_price=100.0, fill_price=100.05, side="BUY")
    assert bps == pytest.approx(5.0, abs=0.1)


def test_slippage_bps_sell():
    scorer = FillQualityScorer()
    bps = scorer.compute_slippage_bps(signal_price=100.0, fill_price=99.95, side="SELL")
    assert bps == pytest.approx(5.0, abs=0.1)


def test_slippage_zero_price():
    scorer = FillQualityScorer()
    assert scorer.compute_slippage_bps(0.0, 100.0, "BUY") == 0.0


def test_time_to_fill():
    scorer = FillQualityScorer()
    assert scorer.compute_time_to_fill(1000, 1250) == 250


def test_record_and_avg():
    scorer = FillQualityScorer()
    scorer.record(FillQuality("s1", "SYM", 5.0, 100, "BUY"))
    scorer.record(FillQuality("s1", "SYM", 3.0, 200, "BUY"))
    assert scorer.get_avg_slippage("s1") == pytest.approx(4.0)
    assert scorer.get_avg_time_to_fill("s1") == pytest.approx(150.0)


def test_avg_no_data():
    scorer = FillQualityScorer()
    assert scorer.get_avg_slippage("unknown") == 0.0


def test_reset_daily():
    scorer = FillQualityScorer()
    scorer.record(FillQuality("s1", "SYM", 5.0, 100, "BUY"))
    scorer.reset_daily()
    assert scorer.get_avg_slippage("s1") == 0.0
