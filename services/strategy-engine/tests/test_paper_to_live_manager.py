"""Tests for PaperToLiveManager gate conditions.

Verifies all state transitions (PAPER -> SHADOW_LIVE -> GRADUATED -> LIVE),
gate blocking on insufficient metrics, demotion, and configurable thresholds.
"""
from __future__ import annotations


class TestPaperToLiveEvaluate:
    """Gate-based evaluate() promotion logic."""

    def _make_manager(self, **kwargs):
        from src.autonomous.paper_to_live_manager import PaperToLiveManager

        return PaperToLiveManager(strategy_id="test-strat", **kwargs)

    # -- PAPER -> SHADOW_LIVE gate --

    def test_paper_stays_when_insufficient_trades(self):
        mgr = self._make_manager()
        result = mgr.evaluate(metrics={"total_trades": 10, "sharpe_ratio": 1.0})
        assert result == "paper"

    def test_paper_stays_when_sharpe_too_low(self):
        mgr = self._make_manager()
        result = mgr.evaluate(metrics={"total_trades": 100, "sharpe_ratio": 0.3})
        assert result == "paper"

    def test_paper_promotes_to_shadow_when_gates_pass(self):
        mgr = self._make_manager()
        result = mgr.evaluate(metrics={"total_trades": 50, "sharpe_ratio": 0.6})
        assert result == "shadow_live"
        assert mgr.state_name == "shadow_live"

    def test_paper_promotes_at_exact_threshold(self):
        """Boundary: exactly 50 trades and exactly 0.5 Sharpe should NOT pass
        (Sharpe gate is strictly > 0.5)."""
        mgr = self._make_manager()
        result = mgr.evaluate(metrics={"total_trades": 50, "sharpe_ratio": 0.5})
        assert result == "paper"

    def test_paper_promotes_at_sharpe_just_above_threshold(self):
        mgr = self._make_manager()
        result = mgr.evaluate(metrics={"total_trades": 50, "sharpe_ratio": 0.51})
        assert result == "shadow_live"

    # -- SHADOW_LIVE -> GRADUATED gate --

    def test_shadow_stays_when_parity_too_high(self):
        mgr = self._make_manager()
        # First promote to SHADOW_LIVE
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        assert mgr.state_name == "shadow_live"
        # Now evaluate with high parity drift
        result = mgr.evaluate(metrics={
            "parity_drift_pct": 50.0,
            "sharpe_ratio": 0.8,
            "days_in_state": 15,
        })
        assert result == "shadow_live"

    def test_shadow_stays_when_not_enough_days(self):
        mgr = self._make_manager()
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        result = mgr.evaluate(metrics={
            "parity_drift_pct": 10.0,
            "sharpe_ratio": 0.8,
            "days_in_state": 5,
        })
        assert result == "shadow_live"

    def test_shadow_stays_when_sharpe_drops(self):
        mgr = self._make_manager()
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        result = mgr.evaluate(metrics={
            "parity_drift_pct": 10.0,
            "sharpe_ratio": 0.3,
            "days_in_state": 15,
        })
        assert result == "shadow_live"

    def test_shadow_promotes_to_graduated_when_all_gates_pass(self):
        mgr = self._make_manager()
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        result = mgr.evaluate(metrics={
            "parity_drift_pct": 10.0,
            "sharpe_ratio": 0.8,
            "days_in_state": 10,
        })
        assert result == "graduated"
        assert mgr.state_name == "graduated"

    # -- GRADUATED -> LIVE (manual gate) --

    def test_graduated_stays_without_user_confirmation(self):
        mgr = self._make_manager()
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        mgr.evaluate(metrics={"parity_drift_pct": 5.0, "sharpe_ratio": 0.8, "days_in_state": 15})
        assert mgr.state_name == "graduated"
        result = mgr.evaluate(metrics={"user_confirmed": False})
        assert result == "graduated"

    def test_graduated_promotes_to_live_on_user_confirmation(self):
        mgr = self._make_manager()
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        mgr.evaluate(metrics={"parity_drift_pct": 5.0, "sharpe_ratio": 0.8, "days_in_state": 15})
        assert mgr.state_name == "graduated"
        result = mgr.evaluate(metrics={"user_confirmed": True})
        assert result == "live"
        assert mgr.state_name == "live"

    # -- Full lifecycle --

    def test_full_lifecycle_paper_to_live(self):
        mgr = self._make_manager()
        assert mgr.state_name == "paper"

        mgr.evaluate(metrics={"total_trades": 100, "sharpe_ratio": 1.2})
        assert mgr.state_name == "shadow_live"

        mgr.evaluate(metrics={"parity_drift_pct": 5.0, "sharpe_ratio": 1.0, "days_in_state": 12})
        assert mgr.state_name == "graduated"

        mgr.evaluate(metrics={"user_confirmed": True})
        assert mgr.state_name == "live"

    # -- Demotion --

    def test_demote_from_shadow_live(self):
        mgr = self._make_manager()
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        assert mgr.state_name == "shadow_live"
        mgr.demote(reason="strategy degradation detected")
        assert mgr.state_name == "paper"

    def test_demote_from_graduated(self):
        mgr = self._make_manager()
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        mgr.evaluate(metrics={"parity_drift_pct": 5.0, "sharpe_ratio": 0.8, "days_in_state": 15})
        assert mgr.state_name == "graduated"
        mgr.demote(reason="risk breach")
        assert mgr.state_name == "paper"

    def test_demote_from_live(self):
        mgr = self._make_manager()
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        mgr.evaluate(metrics={"parity_drift_pct": 5.0, "sharpe_ratio": 0.8, "days_in_state": 15})
        mgr.evaluate(metrics={"user_confirmed": True})
        assert mgr.state_name == "live"
        mgr.demote(reason="loss limit hit")
        assert mgr.state_name == "paper"

    # -- Configurable thresholds --

    def test_custom_min_trades_threshold(self):
        mgr = self._make_manager(min_trades=100)
        result = mgr.evaluate(metrics={"total_trades": 50, "sharpe_ratio": 1.0})
        assert result == "paper"
        result = mgr.evaluate(metrics={"total_trades": 100, "sharpe_ratio": 1.0})
        assert result == "shadow_live"

    def test_custom_min_sharpe_threshold(self):
        mgr = self._make_manager(min_sharpe=1.0)
        result = mgr.evaluate(metrics={"total_trades": 50, "sharpe_ratio": 0.8})
        assert result == "paper"
        result = mgr.evaluate(metrics={"total_trades": 50, "sharpe_ratio": 1.1})
        assert result == "shadow_live"

    def test_custom_max_parity_drift(self):
        mgr = self._make_manager(max_parity_drift=10.0)
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        result = mgr.evaluate(metrics={
            "parity_drift_pct": 15.0,
            "sharpe_ratio": 0.8,
            "days_in_state": 15,
        })
        assert result == "shadow_live"  # blocked by drift

    # -- Serialization --

    def test_to_dict_includes_strategy_id_and_thresholds(self):
        mgr = self._make_manager()
        d = mgr.to_dict()
        assert d["strategy_id"] == "test-strat"
        assert "thresholds" in d
        assert d["thresholds"]["min_trades"] == 50
        assert d["thresholds"]["min_sharpe"] == 0.5
        assert d["thresholds"]["max_parity_drift"] == 30.0

    # -- LIVE state stays --

    def test_live_state_stays_without_demotion(self):
        mgr = self._make_manager()
        mgr.evaluate(metrics={"total_trades": 60, "sharpe_ratio": 0.8})
        mgr.evaluate(metrics={"parity_drift_pct": 5.0, "sharpe_ratio": 0.8, "days_in_state": 15})
        mgr.evaluate(metrics={"user_confirmed": True})
        assert mgr.state_name == "live"
        # Evaluating again should stay in LIVE
        result = mgr.evaluate(metrics={})
        assert result == "live"

    # -- Missing metrics defaults --

    def test_missing_metrics_default_to_blocking(self):
        """When metrics are empty, gates should not pass."""
        mgr = self._make_manager()
        result = mgr.evaluate(metrics={})
        assert result == "paper"
