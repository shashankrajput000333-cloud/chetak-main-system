"""Tests for KillSwitchRecoveryManager -- graduated recovery with lockout escalation.

Verifies the state machine:
  IDLE -> TRIGGERED -> LOCKOUT -> VERIFYING -> RAMPING -> RECOVERED -> IDLE
  Any recovery state -> TRIGGERED (re-trigger safety)
  Lockout escalation: trade_count -> next_day -> manual (30-day window)
  Capital ramp: 25% -> 50% -> 75% -> 100% over 4 phases
"""
from __future__ import annotations


def _make_manager(**kwargs):
    """Helper: import and build a KillSwitchRecoveryManager with defaults."""
    from src.autonomous.kill_switch_recovery_manager import KillSwitchRecoveryManager

    defaults = {
        "trade_count_lockout": 20,
        "vol_normalization_factor": 1.5,
        "ramp_phases": 4,
        "ramp_trades_per_phase": 10,
    }
    defaults.update(kwargs)
    return KillSwitchRecoveryManager(**defaults)


def _drive_to_verifying(mgr) -> None:
    """Drive manager from IDLE through TRIGGERED -> LOCKOUT -> VERIFYING."""
    mgr.record_vol(0.15)
    mgr.set_regime("normal")
    mgr.on_kill_switch_triggered(reason="test")
    assert mgr.state_name == "lockout"
    for _ in range(20):
        mgr.record_trade()
    mgr.evaluate()
    assert mgr.state_name == "verifying"


def _drive_to_ramping(mgr) -> None:
    """Drive manager from IDLE through to RAMPING state."""
    _drive_to_verifying(mgr)
    mgr.set_regime("low_vol")
    mgr.record_vol(0.10)
    mgr.evaluate()
    assert mgr.state_name == "ramping"


class TestRecoveryInit:
    def test_starts_idle(self) -> None:
        mgr = _make_manager()
        assert mgr.state_name == "idle"

    def test_capital_multiplier_idle(self) -> None:
        mgr = _make_manager()
        assert mgr.get_capital_multiplier() == 1.0


class TestTriggerFlow:
    def test_trigger_to_lockout(self) -> None:
        mgr = _make_manager()
        mgr.record_vol(0.20)
        mgr.set_regime("high_vol")
        mgr.on_kill_switch_triggered(reason="daily_loss_limit")
        assert mgr.state_name == "lockout"

    def test_trigger_records_regime(self) -> None:
        mgr = _make_manager()
        mgr.set_regime("crisis")
        mgr.on_kill_switch_triggered(reason="test")
        assert mgr.trigger_regime == "crisis"

    def test_trigger_records_vol(self) -> None:
        mgr = _make_manager()
        mgr.record_vol(0.25)
        mgr.on_kill_switch_triggered(reason="test")
        assert mgr.pre_trigger_vol == 0.25


class TestLockoutEscalation:
    def test_first_trigger_trade_count(self) -> None:
        mgr = _make_manager()
        mgr.on_kill_switch_triggered(reason="test")
        assert mgr.lockout_type == "trade_count"

    def test_second_trigger_next_day(self) -> None:
        mgr = _make_manager(trade_count_lockout=5, ramp_trades_per_phase=2)
        mgr.record_vol(0.15)
        mgr.set_regime("normal")
        mgr.on_kill_switch_triggered(reason="first")
        for _ in range(5):
            mgr.record_trade()
        mgr.evaluate()
        mgr.set_regime("low_vol")
        mgr.record_vol(0.10)
        mgr.evaluate()
        for _ in range(4):
            for _ in range(2):
                mgr.record_trade()
            mgr.evaluate()
        assert mgr.state_name == "idle"
        mgr.record_vol(0.20)
        mgr.set_regime("high_vol")
        mgr.on_kill_switch_triggered(reason="second")
        assert mgr.lockout_type == "next_day"

    def test_third_trigger_manual(self) -> None:
        mgr = _make_manager()
        mgr.on_kill_switch_triggered(reason="first")
        from chetak_config_common.autonomous.transition import TransitionRecord
        from chetak_config_common.clock import now_ms
        ts = now_ms()
        for i in range(2):
            record = TransitionRecord(
                from_state="idle",
                to_state="triggered",
                trigger="trigger",
                timestamp_ms=ts - (i * 1000),
                reason="injected",
                actor="test",
                guards_evaluated=(),
                guards_passed=(),
                metrics_snapshot={},
                manager="kill_switch_recovery",
            )
            mgr._history.append(record)
        assert mgr.lockout_type == "manual"

    def test_manual_blocks_auto_recovery(self) -> None:
        mgr = _make_manager()
        mgr.record_vol(0.15)
        mgr.set_regime("normal")
        mgr.on_kill_switch_triggered(reason="first")
        assert mgr.state_name == "lockout"
        from chetak_config_common.autonomous.transition import TransitionRecord
        from chetak_config_common.clock import now_ms
        ts = now_ms()
        for i in range(2):
            record = TransitionRecord(
                from_state="idle",
                to_state="triggered",
                trigger="trigger",
                timestamp_ms=ts - (i * 1000),
                reason="injected",
                actor="test",
                guards_evaluated=(),
                guards_passed=(),
                metrics_snapshot={},
                manager="kill_switch_recovery",
            )
            mgr._history.append(record)
        assert mgr.lockout_type == "manual"
        for _ in range(50):
            mgr.record_trade()
        mgr.evaluate()
        assert mgr.state_name == "lockout"


class TestManualReset:
    def test_manual_reset_enables_recovery(self) -> None:
        mgr = _make_manager(trade_count_lockout=5)
        mgr.record_vol(0.15)
        mgr.set_regime("normal")
        mgr.on_kill_switch_triggered(reason="first")
        from chetak_config_common.autonomous.transition import TransitionRecord
        from chetak_config_common.clock import now_ms
        ts = now_ms()
        for i in range(2):
            record = TransitionRecord(
                from_state="idle",
                to_state="triggered",
                trigger="trigger",
                timestamp_ms=ts - (i * 1000),
                reason="injected",
                actor="test",
                guards_evaluated=(),
                guards_passed=(),
                metrics_snapshot={},
                manager="kill_switch_recovery",
            )
            mgr._history.append(record)
        assert mgr.lockout_type == "manual"
        result = mgr.acknowledge_manual_reset()
        assert result is True
        for _ in range(5):
            mgr.record_trade()
        mgr.evaluate()
        assert mgr.state_name == "verifying"

    def test_manual_reset_noop_if_not_needed(self) -> None:
        mgr = _make_manager()
        mgr.on_kill_switch_triggered(reason="first")
        assert mgr.lockout_type == "trade_count"
        result = mgr.acknowledge_manual_reset()
        assert result is False


class TestVerification:
    def test_regime_different_allows_verify(self) -> None:
        mgr = _make_manager(trade_count_lockout=5)
        mgr.record_vol(0.15)
        mgr.set_regime("crisis")
        mgr.on_kill_switch_triggered(reason="test")
        for _ in range(5):
            mgr.record_trade()
        mgr.evaluate()
        assert mgr.state_name == "verifying"
        mgr.set_regime("normal")
        mgr.record_vol(0.10)
        mgr.evaluate()
        assert mgr.state_name == "ramping"

    def test_vol_normalized_allows_verify(self) -> None:
        mgr = _make_manager(trade_count_lockout=5, vol_normalization_factor=1.5)
        mgr.record_vol(0.20)
        mgr.set_regime("high_vol")
        mgr.on_kill_switch_triggered(reason="test")
        for _ in range(5):
            mgr.record_trade()
        mgr.evaluate()
        assert mgr.state_name == "verifying"
        mgr.record_vol(0.25)
        mgr.set_regime("normal")
        mgr.evaluate()
        assert mgr.state_name == "ramping"


class TestCapitalRamp:
    def test_ramp_phase_1_multiplier(self) -> None:
        mgr = _make_manager(trade_count_lockout=5, ramp_trades_per_phase=10)
        _drive_to_ramping(mgr)
        assert mgr.ramp_phase == 1
        assert mgr.get_capital_multiplier() == 0.25

    def test_ramp_phase_2_multiplier(self) -> None:
        mgr = _make_manager(trade_count_lockout=5, ramp_trades_per_phase=10)
        _drive_to_ramping(mgr)
        for _ in range(10):
            mgr.record_trade()
        mgr.evaluate()
        assert mgr.ramp_phase == 2
        assert mgr.get_capital_multiplier() == 0.50

    def test_ramp_phase_3_multiplier(self) -> None:
        mgr = _make_manager(trade_count_lockout=5, ramp_trades_per_phase=10)
        _drive_to_ramping(mgr)
        for _ in range(20):
            mgr.record_trade()
        mgr.evaluate()
        assert mgr.ramp_phase == 3
        assert mgr.get_capital_multiplier() == 0.75

    def test_ramp_complete(self) -> None:
        mgr = _make_manager(trade_count_lockout=5, ramp_trades_per_phase=10)
        _drive_to_ramping(mgr)
        for phase in range(4):
            for _ in range(10):
                mgr.record_trade()
            mgr.evaluate()
        assert mgr.state_name == "idle"
        assert mgr.get_capital_multiplier() == 1.0


class TestRetrigger:
    def test_retrigger_during_lockout(self) -> None:
        mgr = _make_manager()
        mgr.record_vol(0.15)
        mgr.set_regime("normal")
        mgr.on_kill_switch_triggered(reason="first")
        assert mgr.state_name == "lockout"
        mgr.record_vol(0.30)
        mgr.on_kill_switch_triggered(reason="second")
        assert mgr.state_name == "lockout"
        assert mgr.pre_trigger_vol == 0.30

    def test_retrigger_during_ramp(self) -> None:
        mgr = _make_manager(trade_count_lockout=5, ramp_trades_per_phase=10)
        _drive_to_ramping(mgr)
        assert mgr.state_name == "ramping"
        assert mgr.ramp_phase == 1
        mgr.record_vol(0.40)
        mgr.on_kill_switch_triggered(reason="market_crash")
        assert mgr.state_name == "lockout"
        assert mgr.ramp_phase == 0
        assert mgr.pre_trigger_vol == 0.40


class TestEventEmission:
    def test_trigger_emits_event(self) -> None:
        from chetak_config_common.autonomous.event_bus import LifecycleEventBus

        bus = LifecycleEventBus()
        events: list = []
        bus.subscribe("*", lambda e: events.append(e))

        mgr = _make_manager(event_bus=bus)
        mgr.on_kill_switch_triggered(reason="test")
        triggered_events = [e for e in events if e.to_state == "triggered"]
        lockout_events = [e for e in events if e.to_state == "lockout"]
        assert len(triggered_events) >= 1
        assert len(lockout_events) >= 1
        assert triggered_events[0].source_manager == "kill_switch_recovery"
