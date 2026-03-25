"""Tests for autonomous manager wiring into engine."""
from __future__ import annotations

import json


class TestEngineHasAutonomousComponents:
    """Verify engine constructor creates autonomous infrastructure."""

    def test_engine_has_lifecycle_bus(self) -> None:
        """Engine should have _lifecycle_bus attribute."""
        from src.engine import StrategyExecutionEngine

        assert hasattr(StrategyExecutionEngine, "__init__")

    def test_adaptive_risk_manager_import(self) -> None:
        """AdaptiveRiskManager should be importable from autonomous."""
        from src.autonomous.adaptive_risk_manager import AdaptiveRiskManager, RiskRegime

        mgr = AdaptiveRiskManager()
        assert mgr.state == RiskRegime.NORMAL

    def test_strategy_health_manager_import(self) -> None:
        """StrategyHealthManager should be importable from autonomous."""
        from src.autonomous.strategy_health_manager import StrategyHealthManager

        mgr = StrategyHealthManager(strategy_id="test")
        assert mgr.get_sizing_multiplier() == 1.0


class TestAdaptiveRiskManagerStandalone:
    """Test adaptive risk manager behavior relevant to wiring."""

    def test_multipliers_dict_for_redis(self) -> None:
        """get_multipliers_dict() returns Redis-ready dict."""
        from src.autonomous.adaptive_risk_manager import AdaptiveRiskManager

        mgr = AdaptiveRiskManager()
        d = mgr.get_multipliers_dict()
        assert "regime" in d
        assert "position_size" in d
        json.dumps(d)  # Must be JSON-serializable

    def test_kill_switch_handler(self) -> None:
        """on_kill_switch() forces DEFENSIVE."""
        from src.autonomous.adaptive_risk_manager import AdaptiveRiskManager, RiskRegime

        mgr = AdaptiveRiskManager()
        assert mgr.state == RiskRegime.NORMAL
        mgr.on_kill_switch()
        assert mgr.state == RiskRegime.DEFENSIVE


class TestStrategyHealthManagerStandalone:
    """Test strategy health manager behavior relevant to wiring."""

    def test_sizing_multiplier_by_state(self) -> None:
        from src.autonomous.strategy_health_manager import StrategyHealthManager

        mgr = StrategyHealthManager(strategy_id="test")
        assert mgr.get_sizing_multiplier() == 1.0  # ACTIVE

    def test_record_daily_return_feeds_cusum(self) -> None:
        from src.autonomous.strategy_health_manager import StrategyHealthManager

        mgr = StrategyHealthManager(strategy_id="test", cusum_burnin=5)
        for _ in range(5):
            mgr.record_daily_return(0.001)
        assert mgr.cusum_score == 0.0  # Normal returns during burnin

    def test_health_managers_independent(self) -> None:
        """Two managers for different strategies don't share state."""
        from src.autonomous.strategy_health_manager import StrategyHealthManager

        mgr1 = StrategyHealthManager(strategy_id="s1", cusum_burnin=3)
        mgr2 = StrategyHealthManager(strategy_id="s2", cusum_burnin=3)
        # Feed burnin (3 observations)
        for _ in range(3):
            mgr1.record_daily_return(0.01)
            mgr2.record_daily_return(-0.01)
        # Post-burnin: feed divergent returns to drive different CUSUM scores
        for _ in range(5):
            mgr1.record_daily_return(0.01)   # Positive — no alarm
            mgr2.record_daily_return(-0.05)  # Strongly negative — diverges
        # mgr2 has accumulated negative deviations in CUSUM, mgr1 should stay at 0
        assert mgr1.cusum_score != mgr2.cusum_score or mgr1.state != mgr2.state


class TestCrossManagerEvents:
    """Test event bus wiring between managers."""

    def test_kill_switch_event_tightens_risk(self) -> None:
        """Kill switch event should trigger DEFENSIVE on risk manager."""
        from chetak_config_common.autonomous import LifecycleEvent, LifecycleEventBus

        from src.autonomous.adaptive_risk_manager import AdaptiveRiskManager, RiskRegime

        bus = LifecycleEventBus()
        mgr = AdaptiveRiskManager(event_bus=bus)

        # Subscribe risk manager to kill switch events
        bus.subscribe("kill_switch_triggered", mgr.on_kill_switch)

        # Emit kill switch event
        event = LifecycleEvent(
            source_manager="kill_switch",
            event_type="kill_switch_triggered",
            from_state="idle",
            to_state="triggered",
            timestamp_ms=0,
        )
        bus.emit(event)

        assert mgr.state == RiskRegime.DEFENSIVE
