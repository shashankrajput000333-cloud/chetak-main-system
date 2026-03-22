"""Tests for UniverseRotationManager -- weekly symbol universe evaluation and rotation.

Verifies the 4-state machine:
  STABLE <-> EVALUATING <-> ROTATING -> COOLDOWN -> STABLE
  6-step filter pipeline: liquidity, spread, momentum, sector cap, alpha decay, universe cap.
  Graduated removal: reduce -> watch -> remove over 3 weeks.
"""
from __future__ import annotations


def _make_manager(**kwargs):
    """Helper: import and build a UniverseRotationManager with defaults."""
    from src.autonomous.universe_rotation_manager import UniverseRotationManager

    defaults = {
        "min_volume_inr": 10_00_00_000,
        "min_volume_remove": 5_00_00_000,
        "max_spread_pct": 0.10,
        "max_spread_remove": 0.15,
        "momentum_add_percentile": 0.50,
        "momentum_remove_percentile": 0.30,
        "sector_cap_pct": 0.35,
        "max_universe_size": 50,
        "ic_remove_percentile": 0.05,
        "ic_remove_days": 20,
        "cooldown_weeks": 1,
    }
    defaults.update(kwargs)
    return UniverseRotationManager(**defaults)


def _make_metric(
    symbol: str,
    *,
    avg_daily_volume_inr: float = 15_00_00_000,
    avg_spread_pct: float = 0.05,
    return_20d: float = 0.05,
    sector: str = "BANKING",
    information_coefficient: float = 0.10,
    weeks_flagged: int = 0,
):
    """Helper: create a SymbolMetrics instance."""
    from src.autonomous.universe_rotation_manager import SymbolMetrics

    return SymbolMetrics(
        symbol=symbol,
        avg_daily_volume_inr=avg_daily_volume_inr,
        avg_spread_pct=avg_spread_pct,
        return_20d=return_20d,
        sector=sector,
        information_coefficient=information_coefficient,
        weeks_flagged=weeks_flagged,
    )


class TestUniverseInit:
    def test_starts_stable(self) -> None:
        """Initial state should be STABLE."""
        from src.autonomous.universe_rotation_manager import UniverseState
        mgr = _make_manager()
        assert mgr.state == UniverseState.STABLE

    def test_start_evaluation(self) -> None:
        """start_evaluation() transitions STABLE -> EVALUATING."""
        from src.autonomous.universe_rotation_manager import UniverseState
        mgr = _make_manager()
        mgr.start_evaluation()
        assert mgr.state == UniverseState.EVALUATING


class TestLiquidityFilter:
    def test_add_high_volume(self) -> None:
        """Symbol with volume >= min_volume_inr should be added."""
        mgr = _make_manager()
        mgr.start_evaluation()
        current = {"NSE:EXISTING"}
        candidates = [
            _make_metric("NSE:EXISTING", avg_daily_volume_inr=20_00_00_000),
            _make_metric("NSE:NEWSTOCK", avg_daily_volume_inr=12_00_00_000),
        ]
        result = mgr.evaluate(current, candidates)
        assert "NSE:NEWSTOCK" in result.symbols_to_add

    def test_remove_low_volume_graduated(self) -> None:
        """weeks_flagged=0 -> reduce, =1 -> watch, =2 -> remove."""
        mgr = _make_manager()
        mgr.start_evaluation()
        current = {"NSE:A", "NSE:B", "NSE:C"}
        candidates = [
            _make_metric("NSE:A", avg_daily_volume_inr=3_00_00_000, weeks_flagged=0),
            _make_metric("NSE:B", avg_daily_volume_inr=3_00_00_000, weeks_flagged=1),
            _make_metric("NSE:C", avg_daily_volume_inr=3_00_00_000, weeks_flagged=2),
        ]
        result = mgr.evaluate(current, candidates)
        assert "NSE:A" in result.symbols_to_reduce
        assert "NSE:B" in result.symbols_watch_only
        assert "NSE:C" in result.symbols_to_remove

    def test_volume_hysteresis(self) -> None:
        """Add threshold (10Cr) is higher than remove threshold (5Cr)."""
        mgr = _make_manager()
        mgr.start_evaluation()
        current = {"NSE:EXISTING"}
        candidates = [
            _make_metric("NSE:EXISTING", avg_daily_volume_inr=7_00_00_000),
            _make_metric("NSE:NEW", avg_daily_volume_inr=7_00_00_000),
        ]
        result = mgr.evaluate(current, candidates)
        assert "NSE:NEW" not in result.symbols_to_add
        assert "NSE:EXISTING" not in result.symbols_to_remove
        assert "NSE:EXISTING" not in result.symbols_to_reduce


class TestSpreadFilter:
    def test_add_tight_spread(self) -> None:
        """Symbol with spread < max_spread_pct qualifies for addition."""
        mgr = _make_manager()
        mgr.start_evaluation()
        current = set()
        candidates = [_make_metric("NSE:TIGHT", avg_spread_pct=0.05)]
        result = mgr.evaluate(current, candidates)
        assert "NSE:TIGHT" in result.symbols_to_add

    def test_remove_wide_spread(self) -> None:
        """Symbol with spread > max_spread_remove flagged for removal."""
        mgr = _make_manager()
        mgr.start_evaluation()
        current = {"NSE:WIDE"}
        candidates = [_make_metric("NSE:WIDE", avg_spread_pct=0.20, weeks_flagged=2)]
        result = mgr.evaluate(current, candidates)
        assert "NSE:WIDE" in result.symbols_to_remove
        assert "spread_remove" in result.reason_map.get("NSE:WIDE", "")


class TestMomentumFilter:
    def test_momentum_add(self) -> None:
        """Symbol with return rank > 50th percentile should be eligible for addition."""
        mgr = _make_manager()
        mgr.start_evaluation()
        current = set()
        candidates = [
            _make_metric("NSE:HIGH", return_20d=0.15),
            _make_metric("NSE:MID", return_20d=0.05),
            _make_metric("NSE:LOW", return_20d=-0.10),
        ]
        result = mgr.evaluate(current, candidates)
        assert "NSE:HIGH" in result.symbols_to_add
        assert "NSE:LOW" not in result.symbols_to_add

    def test_momentum_remove(self) -> None:
        """Symbol with return rank < 30th percentile flagged for removal."""
        mgr = _make_manager()
        mgr.start_evaluation()
        current = {"NSE:GOOD", "NSE:BAD"}
        candidates = [
            _make_metric("NSE:GOOD", return_20d=0.10),
            _make_metric("NSE:BAD", return_20d=-0.20, weeks_flagged=2),
        ]
        result = mgr.evaluate(current, candidates)
        assert "NSE:BAD" in result.symbols_to_remove


class TestSectorCap:
    def test_sector_cap_enforced(self) -> None:
        """> 35%% of universe in one sector -> lowest ranked removed."""
        mgr = _make_manager(max_universe_size=10, sector_cap_pct=0.35)
        mgr.start_evaluation()
        current = set()
        for i in range(5):
            current.add("NSE:BANK" + str(i))
        for i in range(5):
            current.add("NSE:IT" + str(i))
        candidates = [
            _make_metric("NSE:BANK" + str(i), sector="BANKING", return_20d=0.01 * (i + 1))
            for i in range(5)
        ] + [
            _make_metric("NSE:IT" + str(i), sector="IT", return_20d=0.05 * (i + 1))
            for i in range(5)
        ]
        result = mgr.evaluate(current, candidates)
        banking_removed = [s for s in result.symbols_to_remove if s.startswith("NSE:BANK")]
        assert len(banking_removed) >= 1

    def test_sector_under_cap_ok(self) -> None:
        """30%% in one sector -> no removal needed."""
        mgr = _make_manager(max_universe_size=10, sector_cap_pct=0.35)
        mgr.start_evaluation()
        current = set()
        for i in range(3):
            current.add("NSE:BANK" + str(i))
        for i in range(7):
            current.add("NSE:IT" + str(i))
        candidates = [
            _make_metric("NSE:BANK" + str(i), sector="BANKING", return_20d=0.05)
            for i in range(3)
        ] + [
            _make_metric("NSE:IT" + str(i), sector="IT", return_20d=0.05)
            for i in range(7)
        ]
        result = mgr.evaluate(current, candidates)
        banking_removed = [
            s for s in result.symbols_to_remove
            if s.startswith("NSE:BANK") and "sector_cap" in result.reason_map.get(s, "")
        ]
        assert len(banking_removed) == 0


class TestUniverseCap:
    def test_max_50_symbols(self) -> None:
        """If adds push universe > max_universe_size, lowest scores dropped."""
        mgr = _make_manager(max_universe_size=5)
        mgr.start_evaluation()
        current = set()
        for i in range(4):
            current.add("NSE:STOCK" + str(i))
        candidates = [
            _make_metric("NSE:STOCK" + str(i), return_20d=0.01 * (i + 1))
            for i in range(4)
        ] + [
            _make_metric("NSE:NEW" + str(i), return_20d=0.01 * (i + 5))
            for i in range(3)
        ]
        result = mgr.evaluate(current, candidates)
        total_after = (
            len(result.unchanged)
            + len(result.symbols_to_add)
            + len(result.symbols_to_reduce)
            + len(result.symbols_watch_only)
        )
        assert total_after <= 5


class TestRotationLifecycle:
    def test_full_lifecycle(self) -> None:
        """STABLE -> EVALUATING -> ROTATING -> COOLDOWN -> STABLE."""
        from src.autonomous.universe_rotation_manager import UniverseState
        mgr = _make_manager()
        assert mgr.state == UniverseState.STABLE
        mgr.start_evaluation()
        assert mgr.state == UniverseState.EVALUATING
        current = {"NSE:EXISTING"}
        candidates = [
            _make_metric("NSE:EXISTING", avg_daily_volume_inr=20_00_00_000),
            _make_metric("NSE:NEWSTOCK", avg_daily_volume_inr=15_00_00_000),
        ]
        result = mgr.evaluate(current, candidates)
        assert len(result.symbols_to_add) > 0
        assert mgr.state == UniverseState.ROTATING
        mgr.apply_rotation()
        assert mgr.state == UniverseState.COOLDOWN
        mgr.complete_cooldown()
        assert mgr.state == UniverseState.STABLE

    def test_no_changes_returns_stable(self) -> None:
        """If evaluate finds no changes, state goes back to STABLE."""
        from src.autonomous.universe_rotation_manager import UniverseState
        mgr = _make_manager()
        mgr.start_evaluation()
        assert mgr.state == UniverseState.EVALUATING
        current = {"NSE:A"}
        candidates = [_make_metric("NSE:A", avg_daily_volume_inr=20_00_00_000)]
        result = mgr.evaluate(current, candidates)
        assert len(result.symbols_to_add) == 0
        assert len(result.symbols_to_remove) == 0
        assert mgr.state == UniverseState.STABLE


class TestEventEmission:
    def test_rotation_emits_event(self) -> None:
        """universe_rotation event should be emitted on rotation."""
        from chetak_config_common.autonomous.event_bus import LifecycleEventBus
        bus = LifecycleEventBus()
        events: list = []
        bus.subscribe("*", lambda e: events.append(e))
        mgr = _make_manager(event_bus=bus)
        mgr.start_evaluation()
        current = {"NSE:EXISTING"}
        candidates = [
            _make_metric("NSE:EXISTING", avg_daily_volume_inr=20_00_00_000),
            _make_metric("NSE:NEWSTOCK", avg_daily_volume_inr=15_00_00_000),
        ]
        mgr.evaluate(current, candidates)
        event_types = [e.event_type for e in events]
        assert any("start_evaluation" in et for et in event_types)
        assert any("changes_found" in et for et in event_types)
