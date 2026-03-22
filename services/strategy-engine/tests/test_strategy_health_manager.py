"""Tests for StrategyHealthManager — CUSUM/SPRT degradation + lockout escalation.

Verifies the state machine:
  ACTIVE -> DEGRADED -> DISABLED -> COOLDOWN -> SHADOW_RECOVERY -> ACTIVE
  ACTIVE -> DISABLED (catastrophic)
"""
from __future__ import annotations

from unittest.mock import patch


def _make_manager(**kwargs):
    """Helper: import and build a StrategyHealthManager with defaults."""
    from src.autonomous.strategy_health_manager import StrategyHealthManager

    defaults = {
        "strategy_id": "ema_crossover",
        "cusum_burnin": 5,  # low burnin for fast tests
        "cusum_k": 0.5,
        "cusum_h": 3.0,  # lower threshold for easier triggering
        "max_degraded_days": 5,
        "recovery_positive_streak": 3,
        "catastrophic_loss_multiple": 3.0,
        "min_shadow_trades": 10,  # low for tests
        "min_cooldown_ms": 100,  # 100ms for fast tests
    }
    defaults.update(kwargs)
    return StrategyHealthManager(**defaults)


def _feed_burnin(mgr, n: int = 5, value: float = 0.001) -> None:
    """Feed n burn-in observations (positive returns)."""
    for _ in range(n):
        mgr.record_daily_return(value)


def _degrade(mgr) -> None:
    """Drive manager from ACTIVE to DEGRADED via CUSUM alarm.

    Stops feeding losses as soon as DEGRADED is reached, to prevent
    the prolonged-degradation -> DISABLED transition from firing.
    """
    _feed_burnin(mgr, n=5, value=0.001)
    # Feed persistent losses one at a time; stop as soon as DEGRADED
    for _ in range(100):
        mgr.record_daily_return(-0.05)
        if mgr.state_name == "degraded":
            return
    # Fallback — should not reach here with h=3.0 and k=0.5
    raise AssertionError("Failed to reach DEGRADED state")


def _disable_via_prolonged(mgr) -> None:
    """Drive from ACTIVE -> DEGRADED -> DISABLED via prolonged degradation."""
    _degrade(mgr)
    assert mgr.state_name == "degraded"
    # Feed more days of losses to trigger prolonged disable
    for _ in range(mgr._max_degraded_days + 1):
        if mgr.state_name == "disabled":
            return
        mgr.record_daily_return(-0.02)
    if mgr.state_name != "disabled":
        raise AssertionError(f"Failed to reach DISABLED state, stuck in {mgr.state_name}")


# --- TestStrategyHealthInit --------------------------------------------------

class TestStrategyHealthInit:
    def test_starts_active(self) -> None:
        mgr = _make_manager()
        assert mgr.state_name == "active"

    def test_strategy_id(self) -> None:
        mgr = _make_manager(strategy_id="my_strat")
        assert mgr.strategy_id == "my_strat"

    def test_sizing_multiplier_active(self) -> None:
        mgr = _make_manager()
        assert mgr.get_sizing_multiplier() == 1.0


# --- TestDegradation ---------------------------------------------------------

class TestDegradation:
    def test_cusum_alarm_triggers_degraded(self) -> None:
        mgr = _make_manager()
        _degrade(mgr)
        assert mgr.state_name == "degraded"

    def test_no_degrade_without_cusum_alarm(self) -> None:
        mgr = _make_manager()
        # Feed positive returns — never triggers alarm
        for _ in range(20):
            mgr.record_daily_return(0.002)
        assert mgr.state_name == "active"

    def test_sizing_multiplier_degraded(self) -> None:
        mgr = _make_manager()
        _degrade(mgr)
        assert mgr.state_name == "degraded"
        assert mgr.get_sizing_multiplier() == 0.5

    def test_sprt_status_tracked(self) -> None:
        mgr = _make_manager()
        _feed_burnin(mgr)
        # After some observations, SPRT should have a decision string
        for _ in range(10):
            mgr.record_daily_return(0.001)
        assert mgr.sprt_status in ("continue", "accept_h0", "accept_h1")

    def test_days_in_degraded_tracked(self) -> None:
        mgr = _make_manager(max_degraded_days=100)  # high so we don't auto-disable
        _degrade(mgr)
        assert mgr.state_name == "degraded"
        initial_days = mgr.days_in_degraded
        mgr.record_daily_return(-0.01)  # one more day in degraded
        assert mgr.days_in_degraded == initial_days + 1


# --- TestCatastrophicDisable --------------------------------------------------

class TestCatastrophicDisable:
    def test_catastrophic_loss_immediate_disable(self) -> None:
        mgr = _make_manager(catastrophic_loss_multiple=3.0)
        _feed_burnin(mgr, n=5, value=0.001)
        # Feed a few normal-ish losses to establish an avg
        for _ in range(5):
            mgr.record_daily_return(-0.001)
        # Now feed a catastrophic loss (> 3x average daily loss magnitude)
        mgr.record_daily_return(-0.05)
        assert mgr.state_name == "disabled"

    def test_catastrophic_from_degraded(self) -> None:
        mgr = _make_manager(catastrophic_loss_multiple=3.0, max_degraded_days=100)
        _degrade(mgr)
        assert mgr.state_name == "degraded"
        # Now fire a catastrophic loss from degraded (much larger than avg loss)
        mgr.record_daily_return(-5.0)
        assert mgr.state_name == "disabled"

    def test_sizing_multiplier_disabled(self) -> None:
        mgr = _make_manager(catastrophic_loss_multiple=3.0)
        _feed_burnin(mgr, n=5, value=0.001)
        for _ in range(5):
            mgr.record_daily_return(-0.001)
        mgr.record_daily_return(-0.05)
        assert mgr.get_sizing_multiplier() == 0.0


# --- TestProlongedDegraded ----------------------------------------------------

class TestProlongedDegraded:
    def test_5_days_degraded_disables(self) -> None:
        mgr = _make_manager(max_degraded_days=5)
        _degrade(mgr)
        assert mgr.state_name == "degraded"
        # Feed more days of losses in degraded until DISABLED
        for _ in range(6):
            if mgr.state_name == "disabled":
                break
            mgr.record_daily_return(-0.02)
        assert mgr.state_name == "disabled"

    def test_recovery_prevents_disable(self) -> None:
        mgr = _make_manager(max_degraded_days=100, recovery_positive_streak=3)
        _degrade(mgr)
        assert mgr.state_name == "degraded"
        # Many positive days -> direct recovery to ACTIVE (resets CUSUM + builds streak)
        for _ in range(30):
            mgr.record_daily_return(0.05)
        assert mgr.state_name == "active"

    def test_less_than_5_days_stays_degraded(self) -> None:
        mgr = _make_manager(max_degraded_days=5)
        _degrade(mgr)
        assert mgr.state_name == "degraded"
        # Only 2 days of loss — not enough to disable (need >= 5)
        for _ in range(2):
            mgr.record_daily_return(-0.01)
        assert mgr.state_name == "degraded"


# --- TestDirectRecovery -------------------------------------------------------

class TestDirectRecovery:
    def test_cusum_reset_plus_streak_recovers(self) -> None:
        mgr = _make_manager(recovery_positive_streak=3, cusum_h=3.0, max_degraded_days=100)
        _degrade(mgr)
        assert mgr.state_name == "degraded"
        # Feed large positive returns to reset CUSUM + build streak
        for _ in range(30):
            mgr.record_daily_return(0.05)
        assert mgr.state_name == "active"

    def test_cusum_reset_without_streak_stays(self) -> None:
        mgr = _make_manager(recovery_positive_streak=3, cusum_h=3.0, max_degraded_days=100)
        _degrade(mgr)
        assert mgr.state_name == "degraded"
        # Alternate positive/negative — CUSUM may reset but no 3-streak
        for _ in range(10):
            mgr.record_daily_return(0.01)
            mgr.record_daily_return(-0.005)
        # Should still be degraded (positive streak never reaches 3 consecutive)
        assert mgr.state_name == "degraded"


# --- TestLockoutEscalation ----------------------------------------------------

class TestLockoutEscalation:
    def test_first_disable_trade_count_lockout(self) -> None:
        mgr = _make_manager()
        _disable_via_prolonged(mgr)
        assert mgr.state_name == "disabled"
        assert mgr.get_lockout_type() == "trade_count"

    def test_second_disable_next_day_lockout(self) -> None:
        """After 2 disables in 30d, lockout escalates to next_day."""
        mgr = _make_manager(min_cooldown_ms=0, min_shadow_trades=1)
        # First disable cycle
        _disable_via_prolonged(mgr)
        assert mgr.state_name == "disabled"
        # Recover through cooldown -> shadow -> active
        mgr._trades_since_disable = 20  # satisfy trade_count lockout
        mgr.evaluate()  # -> cooldown
        assert mgr.state_name == "cooldown"
        with patch("chetak_config_common.clock.now_ms", return_value=mgr._state_entered_ms + 1000):
            mgr.evaluate()  # -> shadow_recovery
        assert mgr.state_name == "shadow_recovery"
        mgr.record_trade(100.0)  # profitable trade
        mgr.evaluate()  # -> active
        assert mgr.state_name == "active"

        # Second disable cycle (CUSUM/SPRT were reset on entering ACTIVE)
        _feed_burnin(mgr, n=5, value=0.001)
        for _ in range(100):
            mgr.record_daily_return(-0.05)
            if mgr.state_name == "degraded":
                break
        assert mgr.state_name == "degraded"
        for _ in range(mgr._max_degraded_days + 1):
            if mgr.state_name == "disabled":
                break
            mgr.record_daily_return(-0.02)
        assert mgr.state_name == "disabled"
        assert mgr.get_lockout_type() == "next_day"

    def test_third_disable_manual_lockout(self) -> None:
        """After 3+ disables in 30d (injected via history), lockout is manual."""
        mgr = _make_manager(min_cooldown_ms=0, min_shadow_trades=1)
        # Force into disabled state first
        _disable_via_prolonged(mgr)
        assert mgr.state_name == "disabled"
        # Inject 2 MORE disable records (the prolonged already created 1)
        from chetak_config_common.autonomous.transition import TransitionRecord
        from chetak_config_common.clock import now_ms

        ts = now_ms()
        for i in range(2):
            record = TransitionRecord(
                from_state="degraded",
                to_state="disabled",
                trigger="disable_prolonged",
                timestamp_ms=ts - (i * 1000),
                reason="test",
                actor="test",
                guards_evaluated=(),
                guards_passed=(),
                metrics_snapshot={},
                manager="strategy_health",
            )
            mgr._history.append(record)
        # Now there are 3+ disable records total
        assert mgr.get_lockout_type() == "manual"

    def test_manual_lockout_blocks_auto_recovery(self) -> None:
        mgr = _make_manager(min_cooldown_ms=0)
        _disable_via_prolonged(mgr)
        # Inject 2 more disable records for 3+ total
        from chetak_config_common.autonomous.transition import TransitionRecord
        from chetak_config_common.clock import now_ms

        ts = now_ms()
        for i in range(2):
            record = TransitionRecord(
                from_state="degraded",
                to_state="disabled",
                trigger="disable_prolonged",
                timestamp_ms=ts - (i * 1000),
                reason="test",
                actor="test",
                guards_evaluated=(),
                guards_passed=(),
                metrics_snapshot={},
                manager="strategy_health",
            )
            mgr._history.append(record)
        assert mgr.get_lockout_type() == "manual"
        # Try to recover — should be blocked
        mgr._trades_since_disable = 100
        mgr.evaluate()
        assert mgr.state_name == "disabled"

    def test_manual_reset_allows_recovery(self) -> None:
        mgr = _make_manager(min_cooldown_ms=0, min_shadow_trades=1)
        _disable_via_prolonged(mgr)
        # Inject 2 more disable records for manual lockout
        from chetak_config_common.autonomous.transition import TransitionRecord
        from chetak_config_common.clock import now_ms

        ts = now_ms()
        for i in range(2):
            record = TransitionRecord(
                from_state="degraded",
                to_state="disabled",
                trigger="disable_prolonged",
                timestamp_ms=ts - (i * 1000),
                reason="test",
                actor="test",
                guards_evaluated=(),
                guards_passed=(),
                metrics_snapshot={},
                manager="strategy_health",
            )
            mgr._history.append(record)
        assert mgr.get_lockout_type() == "manual"
        # Manual reset should allow recovery
        result = mgr.acknowledge_manual_reset()
        assert result is True
        # Now evaluate should be able to transition
        mgr.evaluate()
        assert mgr.state_name in ("cooldown", "shadow_recovery")


# --- TestShadowRecovery ------------------------------------------------------

class TestShadowRecovery:
    def test_cooldown_to_shadow(self) -> None:
        mgr = _make_manager(min_cooldown_ms=0)
        _disable_via_prolonged(mgr)
        assert mgr.state_name == "disabled"
        mgr._trades_since_disable = 20
        mgr.evaluate()  # -> cooldown
        assert mgr.state_name == "cooldown"
        with patch("chetak_config_common.clock.now_ms", return_value=mgr._state_entered_ms + 1000):
            mgr.evaluate()
        assert mgr.state_name == "shadow_recovery"

    def test_shadow_profitable_reactivates(self) -> None:
        mgr = _make_manager(min_cooldown_ms=0, min_shadow_trades=5)
        _disable_via_prolonged(mgr)
        mgr._trades_since_disable = 20
        mgr.evaluate()  # -> cooldown
        with patch("chetak_config_common.clock.now_ms", return_value=mgr._state_entered_ms + 1000):
            mgr.evaluate()  # -> shadow_recovery
        assert mgr.state_name == "shadow_recovery"
        # Record profitable shadow trades
        for _ in range(5):
            mgr.record_trade(10.0)
        mgr.evaluate()
        assert mgr.state_name == "active"

    def test_shadow_unprofitable_stays(self) -> None:
        mgr = _make_manager(min_cooldown_ms=0, min_shadow_trades=5)
        _disable_via_prolonged(mgr)
        mgr._trades_since_disable = 20
        mgr.evaluate()
        with patch("chetak_config_common.clock.now_ms", return_value=mgr._state_entered_ms + 1000):
            mgr.evaluate()
        assert mgr.state_name == "shadow_recovery"
        # Record losing shadow trades (>= min trades but negative PnL)
        for _ in range(5):
            mgr.record_trade(-10.0)
        mgr.evaluate()
        assert mgr.state_name == "shadow_recovery"

    def test_shadow_insufficient_trades_stays(self) -> None:
        mgr = _make_manager(min_cooldown_ms=0, min_shadow_trades=10)
        _disable_via_prolonged(mgr)
        mgr._trades_since_disable = 20
        mgr.evaluate()
        with patch("chetak_config_common.clock.now_ms", return_value=mgr._state_entered_ms + 1000):
            mgr.evaluate()
        assert mgr.state_name == "shadow_recovery"
        # Only 3 trades — below min_shadow_trades of 10
        for _ in range(3):
            mgr.record_trade(10.0)
        mgr.evaluate()
        assert mgr.state_name == "shadow_recovery"


# --- TestEventEmission --------------------------------------------------------

class TestEventEmission:
    def test_disable_emits_event(self) -> None:
        from chetak_config_common.autonomous.event_bus import LifecycleEventBus

        bus = LifecycleEventBus()
        events: list = []
        bus.subscribe("*", lambda e: events.append(e))

        mgr = _make_manager(event_bus=bus)
        _feed_burnin(mgr, n=5, value=0.001)
        for _ in range(5):
            mgr.record_daily_return(-0.001)
        mgr.record_daily_return(-0.05)  # catastrophic
        disabled_events = [e for e in events if e.to_state == "disabled"]
        assert len(disabled_events) >= 1
        assert disabled_events[0].source_manager == "strategy_health"

    def test_recover_emits_event(self) -> None:
        from chetak_config_common.autonomous.event_bus import LifecycleEventBus

        bus = LifecycleEventBus()
        events: list = []
        bus.subscribe("*", lambda e: events.append(e))

        mgr = _make_manager(
            event_bus=bus,
            min_cooldown_ms=0,
            min_shadow_trades=1,
        )
        _disable_via_prolonged(mgr)
        # Recover through full cycle
        mgr._trades_since_disable = 20
        mgr.evaluate()
        with patch("chetak_config_common.clock.now_ms", return_value=mgr._state_entered_ms + 1000):
            mgr.evaluate()
        if mgr.state_name == "shadow_recovery":
            mgr.record_trade(100.0)
            mgr.evaluate()
        active_events = [e for e in events if e.to_state == "active"]
        assert len(active_events) >= 1


# --- TestSerialization --------------------------------------------------------

class TestSerialization:
    def test_to_dict_includes_health_fields(self) -> None:
        mgr = _make_manager()
        _feed_burnin(mgr)
        d = mgr.to_dict()
        assert "cusum_score" in d
        assert "sprt_status" in d
        assert "shadow_trades" in d
        assert "shadow_pnl" in d
        assert "strategy_id" in d

    def test_lockout_count_in_dict(self) -> None:
        mgr = _make_manager()
        d = mgr.to_dict()
        assert "disable_count_30d" in d
        assert isinstance(d["disable_count_30d"], int)
