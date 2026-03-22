"""Tests for autonomous pyramid mode promotion/demotion.

Verifies the state machine: disabled→shadow→active→shadow cycle.
"""
from __future__ import annotations


class TestDisabledToShadow:
    def test_starts_disabled(self) -> None:
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager()
        assert mgr.mode == "disabled"

    def test_on_model_trained_promotes_to_shadow(self) -> None:
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager(initial_mode="disabled")
        result = mgr.on_model_trained()
        assert result == "shadow"
        assert mgr.mode == "shadow"

    def test_on_model_trained_noop_if_already_shadow(self) -> None:
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager(initial_mode="shadow")
        result = mgr.on_model_trained()
        assert result is None
        assert mgr.mode == "shadow"

    def test_evaluate_transition_noop_when_disabled(self) -> None:
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager(initial_mode="disabled")
        assert mgr.evaluate_transition() == "disabled"


class TestShadowToActive:
    def test_shadow_needs_min_days(self) -> None:
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager(initial_mode="shadow")
        # 3 days, 300 predictions, 60% hit rate — not enough days
        for _ in range(3):
            mgr.record_daily_pnl(100.0)
        for _ in range(300):
            mgr.record_shadow_prediction(0.7, 0.01)  # correct
        assert mgr.evaluate_transition() == "shadow"  # Still shadow

    def test_shadow_needs_min_predictions(self) -> None:
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager(initial_mode="shadow")
        # 10 days, 50 predictions — not enough predictions
        for _ in range(10):
            mgr.record_daily_pnl(100.0)
        for _ in range(50):
            mgr.record_shadow_prediction(0.7, 0.01)
        assert mgr.evaluate_transition() == "shadow"

    def test_shadow_promotes_when_all_gates_pass(self) -> None:
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager(initial_mode="shadow")
        # 5 days, 200+ predictions, >45% hit rate
        for _ in range(5):
            mgr.record_daily_pnl(100.0)
        for _ in range(200):
            mgr.record_shadow_prediction(0.7, 0.01)  # all correct
        result = mgr.evaluate_transition()
        assert result == "active"
        assert mgr.mode == "active"

    def test_shadow_does_not_promote_with_low_hit_rate(self) -> None:
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager(initial_mode="shadow")
        for _ in range(5):
            mgr.record_daily_pnl(100.0)
        # 200 predictions but only 30% correct (below 45% threshold)
        for i in range(200):
            if i < 60:
                mgr.record_shadow_prediction(0.7, 0.01)  # correct
            else:
                mgr.record_shadow_prediction(0.7, -0.01)  # wrong
        assert mgr.evaluate_transition() == "shadow"


class TestActiveRegression:
    def _promote_to_active(self):
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager(initial_mode="shadow")
        for _ in range(5):
            mgr.record_daily_pnl(100.0)
        for _ in range(200):
            mgr.record_shadow_prediction(0.7, 0.01)
        mgr.evaluate_transition()
        assert mgr.mode == "active"
        return mgr

    def test_active_stays_active_with_good_performance(self) -> None:
        mgr = self._promote_to_active()
        # Active PnL >= baseline (100) — no regression
        for _ in range(10):
            mgr.record_daily_pnl(120.0)
        assert mgr.evaluate_transition() == "active"

    def test_active_demotes_on_sustained_loss(self) -> None:
        mgr = self._promote_to_active()
        # 5 days of heavy losses (way below baseline avg of 100)
        for _ in range(5):
            mgr.record_daily_pnl(-500.0)
        result = mgr.evaluate_transition()
        assert result == "shadow"
        assert mgr.mode == "shadow"
        assert "regression" in mgr.state.transition_reason or "max_loss" in mgr.state.transition_reason

    def test_demotion_resets_shadow_counters(self) -> None:
        mgr = self._promote_to_active()
        for _ in range(5):
            mgr.record_daily_pnl(-500.0)
        mgr.evaluate_transition()
        # Shadow counters should be reset for re-observation
        assert mgr.state.shadow_days == 0
        assert mgr.state.shadow_predictions == 0


class TestStateTracking:
    def test_state_records_transition_reason(self) -> None:
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager(initial_mode="disabled")
        mgr.on_model_trained()
        assert mgr.state.transition_reason == "first_model_trained"
        assert mgr.state.last_transition != ""

    def test_full_lifecycle_disabled_shadow_active_shadow(self) -> None:
        """Complete cycle: disabled → shadow → active → shadow (regression)."""
        from src.ml.pyramid_mode_manager import PyramidModeManager
        mgr = PyramidModeManager(initial_mode="disabled")

        # 1. disabled → shadow (model trained)
        mgr.on_model_trained()
        assert mgr.mode == "shadow"

        # 2. shadow → active (good shadow period)
        for _ in range(5):
            mgr.record_daily_pnl(100.0)
        for _ in range(200):
            mgr.record_shadow_prediction(0.7, 0.01)
        mgr.evaluate_transition()
        assert mgr.mode == "active"

        # 3. active → shadow (regression)
        for _ in range(5):
            mgr.record_daily_pnl(-500.0)
        mgr.evaluate_transition()
        assert mgr.mode == "shadow"
