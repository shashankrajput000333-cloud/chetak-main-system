"""Tests for ModelLifecycleManager -- ML model champion/challenger lifecycle.

Verifies the 5-state machine:
  TRAINING -> SHADOW -> CHAMPION -> DEMOTED -> ARCHIVED
  DEMOTED -> SHADOW (recovery after cooldown)
  ARCHIVED -> SHADOW (revival via Thompson Sampling)
"""
from __future__ import annotations

from unittest.mock import patch


def _make_manager(**kwargs):
    """Helper: import and build a ModelLifecycleManager with test-friendly defaults."""
    from src.autonomous.model_lifecycle_manager import ModelLifecycleManager

    defaults = {
        "model_type": "xgboost",
        "min_shadow_days": 3,
        "min_shadow_predictions": 5,
        "promotion_accuracy_margin": 0.02,
        "psi_threshold": 0.3,
        "calibration_threshold": 0.1,
        "feature_flip_threshold": 0.5,
        "accuracy_floor": 0.45,
        "accuracy_floor_days": 3,
        "demotion_cooldown_days": 1,
        "max_demotions_before_archive": 2,
    }
    defaults.update(kwargs)
    return ModelLifecycleManager(**defaults)


_CLOCK_TARGETS = (
    "src.autonomous.model_lifecycle_manager.now_ms",
    "chetak_config_common.autonomous.state_machine.now_ms",
)


def _patch_clock(return_value):
    """Patch now_ms in all modules that import it."""
    from contextlib import ExitStack

    stack = ExitStack()
    for target in _CLOCK_TARGETS:
        stack.enter_context(patch(target, return_value=return_value))
    return stack


def _advance_to_shadow(mgr) -> None:
    """Move TRAINING -> SHADOW with acceptable CV."""
    with _patch_clock(1_000_000):
        mgr.record_training_complete(cv_score=0.65, min_cv=0.5)
    assert mgr.state_name == "shadow"


def _advance_to_champion(mgr) -> None:
    """Move TRAINING -> SHADOW -> CHAMPION with test defaults."""
    _advance_to_shadow(mgr)
    for _ in range(mgr._min_shadow_predictions):
        mgr.record_shadow_result(predicted=1.0, actual=1.0, champion_accuracy=0.50)
    day_ms = 86_400_000
    for d in range(mgr._min_shadow_days):
        with _patch_clock(1_000_000 + (d + 1) * day_ms):
            mgr.evaluate_daily()
        if mgr.state_name == "champion":
            return
    with _patch_clock(1_000_000 + (mgr._min_shadow_days + 1) * day_ms):
        mgr.evaluate_daily()
    assert mgr.state_name == "champion", f"Expected champion, got {mgr.state_name}"


class TestModelLifecycleInit:
    def test_starts_training(self) -> None:
        mgr = _make_manager()
        assert mgr.state_name == "training"

    def test_model_type_property(self) -> None:
        mgr = _make_manager(model_type="lightgbm")
        assert mgr.model_type == "lightgbm"


class TestTrainingToShadow:
    def test_training_complete_to_shadow(self) -> None:
        mgr = _make_manager()
        mgr.record_training_complete(cv_score=0.65, min_cv=0.5)
        assert mgr.state_name == "shadow"

    def test_training_fails_stays(self) -> None:
        mgr = _make_manager()
        mgr.record_training_complete(cv_score=0.3, min_cv=0.5)
        assert mgr.state_name == "training"


class TestShadowToChampion:
    def test_promotion_full_criteria(self) -> None:
        mgr = _make_manager()
        _advance_to_champion(mgr)
        assert mgr.state_name == "champion"

    def test_promotion_needs_min_days(self) -> None:
        """Enough predictions but not enough days -> stays SHADOW."""
        mgr = _make_manager(min_shadow_days=20)
        _advance_to_shadow(mgr)
        for _ in range(100):
            mgr.record_shadow_result(predicted=1.0, actual=1.0, champion_accuracy=0.50)
        # Only 1 day elapsed -- not enough for 20-day minimum
        with _patch_clock(1_000_000 + 86_400_000):
            mgr.evaluate_daily()
        assert mgr.state_name == "shadow"

    def test_promotion_needs_min_predictions(self) -> None:
        """Enough days but not enough predictions -> stays SHADOW."""
        mgr = _make_manager(min_shadow_predictions=1000)
        _advance_to_shadow(mgr)
        for _ in range(5):
            mgr.record_shadow_result(predicted=1.0, actual=1.0, champion_accuracy=0.50)
        day_ms = 86_400_000
        with _patch_clock(1_000_000 + 50 * day_ms,
        ):
            mgr.evaluate_daily()
        assert mgr.state_name == "shadow"

    def test_promotion_needs_accuracy_margin(self) -> None:
        """Accuracy not 2% above champion -> stays SHADOW."""
        mgr = _make_manager(min_shadow_predictions=10)
        _advance_to_shadow(mgr)
        # 5 correct, 5 wrong = 50% accuracy, champion at 49% -> only 1% margin (need 2%)
        for i in range(10):
            mgr.record_shadow_result(
                predicted=1.0,
                actual=1.0 if i < 5 else 0.0,
                champion_accuracy=0.49,
            )
        day_ms = 86_400_000
        with _patch_clock(1_000_000 + 10 * day_ms):
            mgr.evaluate_daily()
        assert mgr.state_name == "shadow"


class TestChampionDemotion:
    def test_psi_demotion(self) -> None:
        mgr = _make_manager()
        _advance_to_champion(mgr)
        mgr.record_champion_metrics(psi=0.5)
        mgr.evaluate_daily()
        assert mgr.state_name == "demoted"

    def test_calibration_demotion(self) -> None:
        mgr = _make_manager()
        _advance_to_champion(mgr)
        mgr.record_champion_metrics(calibration_mae=0.2)
        mgr.evaluate_daily()
        assert mgr.state_name == "demoted"

    def test_feature_flip_demotion(self) -> None:
        mgr = _make_manager()
        _advance_to_champion(mgr)
        mgr.record_champion_metrics(feature_kendall_tau=0.3)
        mgr.evaluate_daily()
        assert mgr.state_name == "demoted"

    def test_accuracy_floor_demotion(self) -> None:
        mgr = _make_manager(accuracy_floor_days=3)
        _advance_to_champion(mgr)
        for _ in range(3):
            mgr.record_champion_metrics(daily_accuracy=0.40)
            mgr.evaluate_daily()
        assert mgr.state_name == "demoted"

    def test_immediate_demotion_3_loss_days(self) -> None:
        mgr = _make_manager()
        _advance_to_champion(mgr)
        for _ in range(3):
            mgr.record_champion_metrics(daily_pnl=-100.0)
            mgr.evaluate_daily()
        assert mgr.state_name == "demoted"

    def test_no_demotion_healthy_model(self) -> None:
        mgr = _make_manager()
        _advance_to_champion(mgr)
        mgr.record_champion_metrics(
            psi=0.1,
            calibration_mae=0.05,
            feature_kendall_tau=0.9,
            daily_accuracy=0.70,
            daily_pnl=100.0,
        )
        mgr.evaluate_daily()
        assert mgr.state_name == "champion"


class TestDemotionRecovery:
    def test_demoted_to_shadow_after_cooldown(self) -> None:
        mgr = _make_manager(demotion_cooldown_days=1)
        _advance_to_champion(mgr)
        mgr.record_champion_metrics(psi=0.5)
        day_ms = 86_400_000
        # Demote at a known time
        with _patch_clock(1_000_000 + 50 * day_ms):
            mgr.evaluate_daily()
        assert mgr.state_name == "demoted"
        # Wait out cooldown (1 day = 86_400_000ms after demotion)
        with _patch_clock(1_000_000 + 52 * day_ms):
            mgr.evaluate_daily()
        assert mgr.state_name == "shadow"

    def test_demoted_to_archived(self) -> None:
        mgr = _make_manager(max_demotions_before_archive=2, demotion_cooldown_days=0)
        _advance_to_champion(mgr)
        mgr.record_champion_metrics(psi=0.5)
        mgr.evaluate_daily()
        assert mgr.state_name == "demoted"
        assert mgr.demotion_count == 1
        day_ms = 86_400_000
        with _patch_clock(1_000_000 + 100 * day_ms,
        ):
            mgr.evaluate_daily()
        assert mgr.state_name == "shadow"
        for _ in range(mgr._min_shadow_predictions):
            mgr.record_shadow_result(predicted=1.0, actual=1.0, champion_accuracy=0.50)
        with _patch_clock(1_000_000 + 200 * day_ms,
        ):
            mgr.evaluate_daily()
        assert mgr.state_name == "champion"
        mgr.record_champion_metrics(psi=0.5)
        mgr.evaluate_daily()
        assert mgr.state_name == "demoted"
        assert mgr.demotion_count == 2
        mgr.evaluate_daily()
        assert mgr.state_name == "archived"

    def test_demotion_count_persists(self) -> None:
        mgr = _make_manager(demotion_cooldown_days=0)
        _advance_to_champion(mgr)
        mgr.record_champion_metrics(psi=0.5)
        mgr.evaluate_daily()
        assert mgr.demotion_count == 1
        day_ms = 86_400_000
        with _patch_clock(1_000_000 + 100 * day_ms,
        ):
            mgr.evaluate_daily()
        assert mgr.state_name == "shadow"
        assert mgr.demotion_count == 1


class TestArchivalAndRevival:
    def _make_archived_manager(self):
        """Helper to create a manager in ARCHIVED state."""
        mgr = _make_manager(max_demotions_before_archive=1, demotion_cooldown_days=0)
        _advance_to_champion(mgr)
        mgr.record_champion_metrics(psi=0.5)
        mgr.evaluate_daily()
        assert mgr.state_name == "demoted"
        assert mgr.demotion_count >= 1
        mgr.evaluate_daily()
        assert mgr.state_name == "archived"
        return mgr

    def test_archived_model_created(self) -> None:
        mgr = self._make_archived_manager()
        archived = mgr.archived_model
        assert archived is not None
        assert archived.model_type == "xgboost"
        assert archived.demotion_count >= 1
        assert archived.peak_accuracy > 0.0

    def test_revival_eligible(self) -> None:
        """demotion_count < 3 -> can revive."""
        mgr = self._make_archived_manager()
        archived = mgr.archived_model
        assert archived is not None
        assert archived.revival_eligible is True
        result = mgr.fire("revive", reason="regime_match")
        assert result is not None
        assert mgr.state_name == "shadow"

    def test_revival_blocked_after_3(self) -> None:
        """demotion_count >= 3 -> no revival."""
        mgr = _make_manager(max_demotions_before_archive=1, demotion_cooldown_days=0)
        mgr._total_demotions = 3
        _advance_to_champion(mgr)
        mgr.record_champion_metrics(psi=0.5)
        mgr.evaluate_daily()
        assert mgr.state_name == "demoted"
        mgr._total_demotions = 3
        mgr.evaluate_daily()
        assert mgr.state_name == "archived"
        result = mgr.fire("revive", reason="regime_match")
        assert result is None
        assert mgr.state_name == "archived"


class TestThompsonSampling:
    def test_thompson_selects_from_candidates(self) -> None:
        from src.autonomous.model_lifecycle_manager import ArchivedModel, ModelLifecycleManager

        candidates = [
            ArchivedModel(
                model_type="xgboost",
                model_version="v1",
                archived_at_ms=1000,
                regime_at_demotion="normal",
                demotion_count=1,
                peak_accuracy=0.65,
                revival_eligible=True,
            ),
            ArchivedModel(
                model_type="lightgbm",
                model_version="v2",
                archived_at_ms=2000,
                regime_at_demotion="trending",
                demotion_count=1,
                peak_accuracy=0.72,
                revival_eligible=True,
            ),
        ]
        results = set()
        for _ in range(20):
            chosen = ModelLifecycleManager.select_challenger_thompson(candidates)
            assert chosen is not None
            results.add(chosen.model_type)
        assert len(results) >= 1

    def test_thompson_returns_none_empty(self) -> None:
        from src.autonomous.model_lifecycle_manager import ModelLifecycleManager

        result = ModelLifecycleManager.select_challenger_thompson([])
        assert result is None


class TestEventEmission:
    def test_promote_emits_event(self) -> None:
        from chetak_config_common.autonomous.event_bus import LifecycleEventBus

        from src.autonomous.model_lifecycle_manager import ModelLifecycleManager

        bus = LifecycleEventBus()
        events = []
        bus.subscribe("*", lambda e: events.append(e))

        mgr = ModelLifecycleManager(
            model_type="xgboost",
            event_bus=bus,
            min_shadow_days=1,
            min_shadow_predictions=3,
            promotion_accuracy_margin=0.02,
            demotion_cooldown_days=1,
        )
        _advance_to_shadow(mgr)
        for _ in range(3):
            mgr.record_shadow_result(predicted=1.0, actual=1.0, champion_accuracy=0.50)
        day_ms = 86_400_000
        with _patch_clock(1_000_000 + 5 * day_ms,
        ):
            mgr.evaluate_daily()
        promote_events = [e for e in events if "promote" in e.event_type]
        assert len(promote_events) >= 1
        assert promote_events[0].to_state == "champion"

    def test_demote_emits_event(self) -> None:
        from chetak_config_common.autonomous.event_bus import LifecycleEventBus

        from src.autonomous.model_lifecycle_manager import ModelLifecycleManager

        bus = LifecycleEventBus()
        events = []
        bus.subscribe("*", lambda e: events.append(e))

        mgr = ModelLifecycleManager(
            model_type="xgboost",
            event_bus=bus,
            min_shadow_days=3,
            min_shadow_predictions=5,
            promotion_accuracy_margin=0.02,
            demotion_cooldown_days=1,
        )
        _advance_to_champion(mgr)
        mgr.record_champion_metrics(psi=0.5)
        mgr.evaluate_daily()
        demote_events = [e for e in events if "demote" in e.event_type]
        assert len(demote_events) >= 1
        assert demote_events[0].to_state == "demoted"


class TestSerialization:
    def test_to_dict_includes_model_fields(self) -> None:
        mgr = _make_manager()
        _advance_to_shadow(mgr)
        for _ in range(3):
            mgr.record_shadow_result(predicted=1.0, actual=1.0, champion_accuracy=0.50)
        d = mgr.to_dict()
        assert d["model_type"] == "xgboost"
        assert d["demotion_count"] == 0
        assert d["shadow_accuracy"] > 0.0
        assert d["shadow_predictions"] == 3
        assert "state" in d

