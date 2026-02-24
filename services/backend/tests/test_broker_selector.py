"""Tests for BrokerSelector -- scoring, selection, cooldown, and fallback.

Pure unit tests: no network, no database.
"""
from __future__ import annotations

import time

import pytest

from src.orchestrator.broker_selector import BrokerSelector, ScoringWeights


@pytest.fixture()
def selector():
    sel = BrokerSelector()
    sel.register("fyers")
    sel.register("zerodha")
    sel.register("angel")
    return sel


class TestRegistration:
    def test_register_brokers(self, selector):
        assert set(selector.brokers) == {"fyers", "zerodha", "angel"}

    def test_duplicate_register_is_idempotent(self, selector):
        selector.register("fyers")
        assert selector.brokers.count("fyers") == 1


class TestSelection:
    def test_selects_broker(self, selector):
        result = selector.select()
        assert result in {"fyers", "zerodha", "angel"}

    def test_exclude_removes_candidate(self, selector):
        result = selector.select(exclude={"fyers", "zerodha"})
        assert result == "angel"

    def test_exclude_all_returns_none(self, selector):
        result = selector.select(exclude={"fyers", "zerodha", "angel"})
        assert result is None


class TestScoring:
    def test_better_latency_scores_higher(self):
        sel = BrokerSelector()
        sel.register("fast")
        sel.register("slow")
        # Record fills to push latency metrics
        for _ in range(10):
            sel.record_fill("fast", latency_ms=20, slippage_bps=0)
            sel.record_fill("slow", latency_ms=800, slippage_bps=0)
        scores = {s.broker: s.score for s in sel.get_scores()}
        assert scores["fast"] > scores["slow"]

    def test_errors_lower_score(self):
        sel = BrokerSelector()
        sel.register("good")
        sel.register("bad")
        for _ in range(5):
            sel.record_fill("good", latency_ms=50)
            sel.record_error("bad", "timeout")
        scores = {s.broker: s.score for s in sel.get_scores()}
        assert scores["good"] > scores["bad"]


class TestCooldown:
    def test_consecutive_errors_trigger_cooldown(self, selector):
        selector.record_error("fyers", "timeout")
        selector.record_error("fyers", "timeout")  # 2nd triggers cooldown

        # fyers should be in cooldown
        result = selector.select(exclude={"zerodha", "angel"})
        assert result is None  # only fyers left, but in cooldown

    def test_available_after_cooldown_expires(self, selector):
        selector.record_error("zerodha", "timeout")
        selector.record_error("zerodha", "timeout")
        # Manually expire cooldown
        selector._metrics["zerodha"].cooldown_until = time.time() - 1
        result = selector.select(exclude={"fyers", "angel"})
        assert result == "zerodha"


class TestFallback:
    def test_fallback_excludes_failed(self, selector):
        result = selector.select_fallback("fyers")
        assert result in {"zerodha", "angel"}
        assert result != "fyers"


class TestMargin:
    def test_insufficient_margin_excluded(self, selector):
        selector.update_margin("fyers", 5000)
        selector.update_margin("zerodha", 5000)
        selector.update_margin("angel", 5000)
        result = selector.select(required_margin=10_000)
        assert result is None  # all under required margin

    def test_sufficient_margin_selected(self, selector):
        selector.update_margin("fyers", 50_000)
        selector.update_margin("zerodha", 1_000)
        selector.update_margin("angel", 1_000)
        result = selector.select(required_margin=10_000)
        assert result == "fyers"


class TestPreference:
    def test_strategy_preference_honoured(self, selector):
        selector.set_preference("strat-1", "angel")
        result = selector.select(strategy_id="strat-1")
        assert result == "angel"


class TestInstrumentAffinity:
    def test_fno_affinity_bonus(self, selector):
        selector.set_instrument_affinity("FNO", ["zerodha"])
        # Make all scores equal first
        for b in selector.brokers:
            selector.update_score(b, latency_ms=100, error_rate=0.0, cost_factor=1.0)
        # FNO symbol -> zerodha gets affinity bonus
        result = selector.select(symbol="NSE:NIFTY-FUT")
        assert result == "zerodha"


class TestScoringWeights:
    def test_weights_must_sum_to_one(self):
        with pytest.raises(ValueError, match="must sum to 1.0"):
            ScoringWeights(latency=0.5, fill_rate=0.5, slippage=0.5,
                           error_rate=0.0, cost=0.0, margin=0.0)

    def test_valid_weights(self):
        w = ScoringWeights(latency=0.3, fill_rate=0.2, slippage=0.2,
                           error_rate=0.2, cost=0.05, margin=0.05)
        assert abs(w.latency + w.fill_rate + w.slippage + w.error_rate + w.cost + w.margin - 1.0) < 0.01
