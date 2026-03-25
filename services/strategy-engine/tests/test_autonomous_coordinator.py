"""Tests for autonomous coordinator -- cross-manager event wiring."""
from __future__ import annotations


class TestCrossManagerKillSwitch:
    """Kill switch events should cascade to risk manager."""

    def test_kill_switch_trigger_tightens_risk(self) -> None:
        """KillSwitchRecovery trigger -> AdaptiveRisk goes DEFENSIVE."""
        from chetak_config_common.autonomous import LifecycleEventBus

        from src.autonomous.adaptive_risk_manager import AdaptiveRiskManager, RiskRegime
        from src.autonomous.kill_switch_recovery_manager import KillSwitchRecoveryManager

        bus = LifecycleEventBus()
        risk_mgr = AdaptiveRiskManager(event_bus=bus)
        ks_mgr = KillSwitchRecoveryManager(event_bus=bus)

        # Wire: KS trigger event -> risk manager's on_kill_switch handler
        # AutonomousStateMachine emits f"{name}_{trigger}" on fire()
        # KS manager name is "kill_switch_recovery" (set in __init__)
        # The first fire() is "trigger" -> event_type = "kill_switch_recovery_trigger"
        bus.subscribe(f"{ks_mgr.name}_trigger", risk_mgr.on_kill_switch)

        assert risk_mgr.state == RiskRegime.NORMAL
        ks_mgr.on_kill_switch_triggered(reason="test")
        assert risk_mgr.state == RiskRegime.DEFENSIVE

    def test_kill_switch_trigger_emits_event(self) -> None:
        """KillSwitchRecovery should emit event on trigger."""
        from chetak_config_common.autonomous import LifecycleEvent, LifecycleEventBus

        from src.autonomous.kill_switch_recovery_manager import KillSwitchRecoveryManager

        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        ks_mgr = KillSwitchRecoveryManager(event_bus=bus)
        bus.subscribe("*", received.append)

        ks_mgr.on_kill_switch_triggered(reason="test cascade")
        # Should have at least 1 event (trigger and/or begin_lockout)
        assert len(received) >= 1

    def test_kill_switch_name_is_kill_switch_recovery(self) -> None:
        """Verify the KS manager name used for event_type construction."""
        from src.autonomous.kill_switch_recovery_manager import KillSwitchRecoveryManager

        ks_mgr = KillSwitchRecoveryManager()
        assert ks_mgr.name == "kill_switch_recovery"


class TestCrossManagerModelDemotion:
    """Model demotion could cascade to strategy health."""

    def test_model_demotion_emits_event(self) -> None:
        from chetak_config_common.autonomous import LifecycleEvent, LifecycleEventBus

        from src.autonomous.model_lifecycle_manager import ModelLifecycleManager

        bus = LifecycleEventBus()
        received: list[LifecycleEvent] = []
        mlm = ModelLifecycleManager("xgboost", event_bus=bus)
        bus.subscribe("*", received.append)

        # Move to champion first
        mlm.record_training_complete(cv_score=0.7, min_cv=0.5)  # -> SHADOW
        # Force promote to CHAMPION for testing demotion
        mlm.fire("promote", force=True, reason="test setup")

        # Now trigger PSI demotion
        mlm.record_champion_metrics(psi=0.5)  # Above 0.3 threshold
        mlm.evaluate_daily()

        # Should have events (training->shadow, shadow->champion, champion->demoted)
        demote_events = [e for e in received if "demoted" in e.to_state]
        assert len(demote_events) >= 1


class TestManagerImports:
    """All managers importable from autonomous package."""

    def test_all_managers_importable(self) -> None:
        from src.autonomous.adaptive_risk_manager import AdaptiveRiskManager
        from src.autonomous.kill_switch_recovery_manager import KillSwitchRecoveryManager
        from src.autonomous.model_lifecycle_manager import ModelLifecycleManager
        from src.autonomous.strategy_health_manager import StrategyHealthManager
        assert StrategyHealthManager is not None
        assert AdaptiveRiskManager is not None
        assert ModelLifecycleManager is not None
        assert KillSwitchRecoveryManager is not None

    def test_all_states_importable(self) -> None:
        from src.autonomous.adaptive_risk_manager import RiskRegime
        from src.autonomous.kill_switch_recovery_manager import RecoveryState
        from src.autonomous.model_lifecycle_manager import ModelState
        from src.autonomous.strategy_health_manager import StrategyHealthState
        assert len(StrategyHealthState) == 5
        assert len(RiskRegime) == 4
        assert len(ModelState) == 5
        assert len(RecoveryState) == 6

    def test_package_exports_kill_switch_recovery(self) -> None:
        """KillSwitchRecoveryManager should be importable from autonomous package."""
        from src.autonomous import KillSwitchRecoveryManager, RecoveryState
        assert KillSwitchRecoveryManager is not None
        assert RecoveryState is not None


class TestCapitalMultiplierIntegration:
    """Verify capital multipliers work independently."""

    def test_risk_and_health_multipliers_compose(self) -> None:
        """In production, total multiplier = risk x health x recovery."""
        from src.autonomous.adaptive_risk_manager import AdaptiveRiskManager
        from src.autonomous.kill_switch_recovery_manager import KillSwitchRecoveryManager
        from src.autonomous.strategy_health_manager import StrategyHealthManager

        risk = AdaptiveRiskManager()
        health = StrategyHealthManager(strategy_id="test")
        recovery = KillSwitchRecoveryManager()

        # All normal: 1.0 x 1.0 x 1.0 = 1.0
        total = (
            risk.multipliers.position_size
            * health.get_sizing_multiplier()
            * recovery.get_capital_multiplier()
        )
        assert total == 1.0

    def test_defensive_risk_reduces_total(self) -> None:
        from src.autonomous.adaptive_risk_manager import AdaptiveRiskManager

        risk = AdaptiveRiskManager()
        risk.on_kill_switch()  # -> DEFENSIVE
        assert risk.multipliers.position_size == 0.3
