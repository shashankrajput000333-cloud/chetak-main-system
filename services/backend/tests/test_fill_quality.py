"""Tests for FillQualityScorer (E2: Fill Quality Scorer)."""
from __future__ import annotations

from decimal import Decimal

import pytest

from src.oms.monitoring.fill_quality import FillQualityScore, FillQualityScorer


class TestFillQualityScorer:
    def test_empty_score_is_perfect(self) -> None:
        scorer = FillQualityScorer()
        score = scorer.get_score("fyers", "RELIANCE")
        assert score.score == 100.0
        assert score.sample_count == 0
        assert score.fill_rate == 1.0

    def test_record_and_score(self) -> None:
        scorer = FillQualityScorer()
        scorer.record_fill("fyers", "RELIANCE", Decimal("5.0"), 100.0, True)
        scorer.record_fill("fyers", "RELIANCE", Decimal("3.0"), 80.0, True)
        score = scorer.get_score("fyers", "RELIANCE")
        assert score.sample_count == 2
        assert score.fill_rate == 1.0
        assert score.avg_slippage_bps == Decimal("4.00")
        assert score.avg_latency_ms == 90.0
        assert 0 < score.score <= 100.0

    def test_fill_rate_decreases_with_rejects(self) -> None:
        scorer = FillQualityScorer()
        scorer.record_fill("fyers", "RELIANCE", Decimal("0"), 0, True)
        scorer.record_fill("fyers", "RELIANCE", Decimal("0"), 0, False)
        score = scorer.get_score("fyers", "RELIANCE")
        assert score.fill_rate == 0.5

    def test_high_slippage_lowers_score(self) -> None:
        scorer = FillQualityScorer()
        # Perfect fills
        for _ in range(10):
            scorer.record_fill("good", "SYM", Decimal("1.0"), 50.0, True)
        good_score = scorer.get_score("good", "SYM")

        # Bad fills (high slippage)
        for _ in range(10):
            scorer.record_fill("bad", "SYM", Decimal("40.0"), 50.0, True)
        bad_score = scorer.get_score("bad", "SYM")

        assert good_score.score > bad_score.score

    def test_high_latency_lowers_score(self) -> None:
        scorer = FillQualityScorer()
        for _ in range(5):
            scorer.record_fill("fast", "SYM", Decimal("2.0"), 10.0, True)
        for _ in range(5):
            scorer.record_fill("slow", "SYM", Decimal("2.0"), 900.0, True)
        fast = scorer.get_score("fast", "SYM")
        slow = scorer.get_score("slow", "SYM")
        assert fast.score > slow.score

    def test_degraded_brokers(self) -> None:
        scorer = FillQualityScorer()
        # Good broker
        for _ in range(10):
            scorer.record_fill("good", "SYM", Decimal("1"), 50, True)
        # Bad broker (all rejects)
        for _ in range(10):
            scorer.record_fill("bad", "SYM", Decimal("0"), 0, False)
        degraded = scorer.get_degraded_brokers(threshold=50.0)
        broker_ids = [d.broker_id for d in degraded]
        assert "bad" in broker_ids
        assert "good" not in broker_ids

    def test_reset_daily(self) -> None:
        scorer = FillQualityScorer()
        scorer.record_fill("fyers", "SYM", Decimal("5"), 100, True)
        assert scorer.get_score("fyers", "SYM").sample_count == 1
        scorer.reset_daily()
        assert scorer.get_score("fyers", "SYM").sample_count == 0

    def test_get_all_scores(self) -> None:
        scorer = FillQualityScorer()
        scorer.record_fill("fyers", "A", Decimal("1"), 50, True)
        scorer.record_fill("zerodha", "B", Decimal("2"), 60, True)
        all_scores = scorer.get_all_scores()
        assert len(all_scores) == 2
        brokers = {s.broker_id for s in all_scores}
        assert brokers == {"fyers", "zerodha"}

    def test_window_size_respects_maxlen(self) -> None:
        scorer = FillQualityScorer(window_size=3)
        for i in range(5):
            scorer.record_fill("b", "s", Decimal(str(i)), 10, True)
        score = scorer.get_score("b", "s")
        assert score.sample_count == 3  # only last 3 retained
