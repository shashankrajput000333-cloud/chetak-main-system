"""Tests for AdaptiveRiskManager -- volatility regime risk limits with hysteresis.

Verifies the 4-state machine:
  RELAXED <-> NORMAL <-> CAUTIOUS <-> DEFENSIVE
  Tightening is immediate; loosening requires 5 consecutive days.
  Kill switch forces DEFENSIVE from any state.
"""
from __future__ import annotations

import json


def _make_manager(**kwargs):
    """Helper: import and build an AdaptiveRiskManager with defaults."""
    from src.autonomous.adaptive_risk_manager import AdaptiveRiskManager

    defaults = {
        "vol_lookback": 20,
        "hysteresis_days": 5,
        "vol_thresholds": (0.12, 0.20, 0.30),
    }
    defaults.update(kwargs)
    return AdaptiveRiskManager(**defaults)


def _feed_low_vol_returns(mgr, n: int = 25, magnitude: float = 0.002) -> None:
    """Feed n small-magnitude returns to produce low annualized vol (< 12%)."""
    for i in range(n):
        sign = 1 if i % 2 == 0 else -1
        mgr.record_daily_return(sign * magnitude)


def _feed_normal_vol_returns(mgr, n: int = 25, magnitude: float = 0.01) -> None:
    """Feed n moderate returns to produce normal annualized vol (~12-20%)."""
    for i in range(n):
        sign = 1 if i % 2 == 0 else -1
        mgr.record_daily_return(sign * magnitude)


def _feed_high_vol_returns(mgr, n: int = 25, magnitude: float = 0.018) -> None:
    """Feed n high-magnitude returns to produce high annualized vol (~20-30%)."""
    for i in range(n):
        sign = 1 if i % 2 == 0 else -1
        mgr.record_daily_return(sign * magnitude)


def _feed_crisis_vol_returns(mgr, n: int = 25, magnitude: float = 0.035) -> None:
    """Feed n extreme returns to produce crisis annualized vol (> 30%)."""
    for i in range(n):
        sign = 1 if i % 2 == 0 else -1
        mgr.record_daily_return(sign * magnitude)


# --- TestAdaptiveRiskInit ---------------------------------------------------


class TestAdaptiveRiskInit:
    def test_starts_normal(self) -> None:
        mgr = _make_manager()
        from src.autonomous.adaptive_risk_manager import RiskRegime

        assert mgr.state == RiskRegime.NORMAL

    def test_initial_multipliers(self) -> None:
        mgr = _make_manager()
        m = mgr.multipliers
        assert m.position_size == 1.0
        assert m.daily_loss_limit == 1.0
        assert m.sector_cap == 0.30
        assert m.kelly_fraction == 1.0


# --- TestMultiplierTable ----------------------------------------------------


class TestMultiplierTable:
    def test_relaxed_multipliers(self) -> None:
        from src.autonomous.adaptive_risk_manager import _MULTIPLIER_TABLE, RiskRegime

        m = _MULTIPLIER_TABLE[RiskRegime.RELAXED]
        assert m.position_size == 1.2
        assert m.daily_loss_limit == 1.2
        assert m.sector_cap == 0.35
        assert m.kelly_fraction == 1.0

    def test_normal_multipliers(self) -> None:
        from src.autonomous.adaptive_risk_manager import _MULTIPLIER_TABLE, RiskRegime

        m = _MULTIPLIER_TABLE[RiskRegime.NORMAL]
        assert m.position_size == 1.0
        assert m.daily_loss_limit == 1.0
        assert m.sector_cap == 0.30
        assert m.kelly_fraction == 1.0

    def test_cautious_multipliers(self) -> None:
        from src.autonomous.adaptive_risk_manager import _MULTIPLIER_TABLE, RiskRegime

        m = _MULTIPLIER_TABLE[RiskRegime.CAUTIOUS]
        assert m.position_size == 0.6
        assert m.daily_loss_limit == 0.7
        assert m.sector_cap == 0.20
        assert m.kelly_fraction == 0.7

    def test_defensive_multipliers(self) -> None:
        from src.autonomous.adaptive_risk_manager import _MULTIPLIER_TABLE, RiskRegime

        m = _MULTIPLIER_TABLE[RiskRegime.DEFENSIVE]
        assert m.position_size == 0.3
        assert m.daily_loss_limit == 0.5
        assert m.sector_cap == 0.10
        assert m.kelly_fraction == 0.4


# --- TestTighteningImmediate ------------------------------------------------


class TestTighteningImmediate:
    def test_high_vol_tightens_to_cautious(self) -> None:
        """Feed high-vol returns -> should transition NORMAL -> CAUTIOUS."""
        mgr = _make_manager()
        from src.autonomous.adaptive_risk_manager import RiskRegime

        _feed_high_vol_returns(mgr, n=25)
        assert mgr.state == RiskRegime.CAUTIOUS

    def test_crisis_vol_tightens_to_defensive(self) -> None:
        """Feed extreme vol returns -> should go to DEFENSIVE."""
        mgr = _make_manager()
        from src.autonomous.adaptive_risk_manager import RiskRegime

        _feed_crisis_vol_returns(mgr, n=25)
        assert mgr.state == RiskRegime.DEFENSIVE

    def test_tightening_skips_levels(self) -> None:
        """Can go from NORMAL -> DEFENSIVE directly with extreme vol."""
        mgr = _make_manager()
        from src.autonomous.adaptive_risk_manager import RiskRegime

        assert mgr.state == RiskRegime.NORMAL
        _feed_crisis_vol_returns(mgr, n=25, magnitude=0.05)
        assert mgr.state == RiskRegime.DEFENSIVE


# --- TestLooseningHysteresis ------------------------------------------------


class TestLooseningHysteresis:
    def test_loosening_requires_sustained_low_vol(self) -> None:
        """3 days of low vol should NOT loosen from CAUTIOUS."""
        mgr = _make_manager()
        from src.autonomous.adaptive_risk_manager import RiskRegime

        # First drive to CAUTIOUS
        _feed_high_vol_returns(mgr, n=25)
        assert mgr.state == RiskRegime.CAUTIOUS

        # Feed only 3 days of low vol (hysteresis requires 5)
        for i in range(3):
            mgr.record_daily_return(0.001 * (1 if i % 2 == 0 else -1))

        # Should still be CAUTIOUS (hysteresis not satisfied)
        assert mgr.state == RiskRegime.CAUTIOUS

    def test_loosening_after_hysteresis(self) -> None:
        """After 5+ days of sustained lower vol, should loosen one level."""
        mgr = _make_manager()
        from src.autonomous.adaptive_risk_manager import RiskRegime

        # Drive to CAUTIOUS
        _feed_high_vol_returns(mgr, n=25)
        assert mgr.state == RiskRegime.CAUTIOUS

        # Feed many days of normal-range vol to allow loosening
        _feed_normal_vol_returns(mgr, n=30)

        # After enough sustained normal vol, should have loosened
        assert mgr.state in (RiskRegime.NORMAL, RiskRegime.RELAXED)

    def test_no_whipsaw(self) -> None:
        """Alternating high/low vol should NOT flip regime back and forth."""
        mgr = _make_manager()
        from src.autonomous.adaptive_risk_manager import RiskRegime

        # Drive to CAUTIOUS
        _feed_high_vol_returns(mgr, n=25)
        assert mgr.state == RiskRegime.CAUTIOUS

        # Alternate: 2 calm days, 1 volatile day (never sustained calm)
        for _cycle in range(5):
            mgr.record_daily_return(0.002)
            mgr.record_daily_return(-0.002)
            mgr.record_daily_return(0.025)

        # Should still be CAUTIOUS due to interrupted hysteresis
        assert mgr.state == RiskRegime.CAUTIOUS


# --- TestKillSwitchEmergency ------------------------------------------------


class TestKillSwitchEmergency:
    def test_kill_switch_to_defensive(self) -> None:
        """on_kill_switch() forces DEFENSIVE from NORMAL."""
        mgr = _make_manager()
        from src.autonomous.adaptive_risk_manager import RiskRegime

        assert mgr.state == RiskRegime.NORMAL
        mgr.on_kill_switch()
        assert mgr.state == RiskRegime.DEFENSIVE

    def test_kill_switch_from_relaxed(self) -> None:
        """on_kill_switch() forces DEFENSIVE from any state."""
        mgr = _make_manager()
        from src.autonomous.adaptive_risk_manager import RiskRegime

        _feed_low_vol_returns(mgr, n=30)
        mgr.on_kill_switch()
        assert mgr.state == RiskRegime.DEFENSIVE

    def test_kill_switch_noop_if_already_defensive(self) -> None:
        """on_kill_switch() when already DEFENSIVE stays DEFENSIVE."""
        mgr = _make_manager()
        from src.autonomous.adaptive_risk_manager import RiskRegime

        _feed_crisis_vol_returns(mgr, n=25)
        assert mgr.state == RiskRegime.DEFENSIVE

        history_len_before = len(mgr.history)
        mgr.on_kill_switch()
        assert mgr.state == RiskRegime.DEFENSIVE
        assert len(mgr.history) == history_len_before


# --- TestEventEmission ------------------------------------------------------


class TestEventEmission:
    def test_tighten_emits_event(self) -> None:
        """Tightening transition should emit event via event bus."""
        from chetak_config_common.autonomous.event_bus import LifecycleEventBus

        bus = LifecycleEventBus()
        events: list = []
        bus.subscribe("*", lambda e: events.append(e))

        mgr = _make_manager(event_bus=bus)
        _feed_high_vol_returns(mgr, n=25)

        tighten_events = [e for e in events if "tighten" in e.event_type]
        assert len(tighten_events) >= 1

    def test_loosen_emits_event(self) -> None:
        """Loosening transition should emit event via event bus."""
        from chetak_config_common.autonomous.event_bus import LifecycleEventBus

        bus = LifecycleEventBus()
        events: list = []
        bus.subscribe("*", lambda e: events.append(e))

        mgr = _make_manager(event_bus=bus)
        _feed_high_vol_returns(mgr, n=25)
        _feed_normal_vol_returns(mgr, n=30)

        loosen_events = [e for e in events if "loosen" in e.event_type]
        assert len(loosen_events) >= 1


# --- TestGetMultipliersDict -------------------------------------------------


class TestGetMultipliersDict:
    def test_dict_format(self) -> None:
        """Dict should have all expected keys."""
        mgr = _make_manager()
        d = mgr.get_multipliers_dict()

        assert "regime" in d
        assert "position_size" in d
        assert "daily_loss_limit" in d
        assert "sector_cap" in d
        assert "kelly_fraction" in d
        assert "updated_ms" in d

    def test_dict_json_serializable(self) -> None:
        """json.dumps() must succeed on the dict."""
        mgr = _make_manager()
        d = mgr.get_multipliers_dict()
        serialized = json.dumps(d)
        assert isinstance(serialized, str)
        assert len(serialized) > 0


# --- TestRecordDailyReturn --------------------------------------------------


class TestRecordDailyReturn:
    def test_record_updates_vol(self) -> None:
        """annualized_vol should change after feeding returns."""
        mgr = _make_manager()
        assert mgr.annualized_vol == 0.0

        for i in range(25):
            mgr.record_daily_return(0.01 * (1 if i % 2 == 0 else -1))

        assert mgr.annualized_vol > 0.0
