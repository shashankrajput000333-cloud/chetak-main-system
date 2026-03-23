"""Tests for future manager stubs — PaperToLive + BrokerResilience.

Verifies state enums, instantiation, evaluate() returns current state,
and Protocol contracts.
"""
from __future__ import annotations

from src.autonomous.broker_resilience_manager import (
    BrokerFailoverStrategy,
    BrokerResilienceManager,
    BrokerResilienceState,
)
from src.autonomous.paper_to_live_manager import (
    PaperToLiveManager,
    PaperToLiveState,
)

# ── PaperToLiveManager ────────────────────────────────────────────


class TestPaperToLiveState:
    def test_state_enum_has_four_members(self) -> None:
        assert len(PaperToLiveState) == 4

    def test_state_values(self) -> None:
        assert PaperToLiveState.PAPER.value == "paper"
        assert PaperToLiveState.SHADOW_LIVE.value == "shadow_live"
        assert PaperToLiveState.GRADUATED.value == "graduated"
        assert PaperToLiveState.LIVE.value == "live"


class TestPaperToLiveManager:
    def test_instantiation(self) -> None:
        mgr = PaperToLiveManager(strategy_id="test_strat")
        assert mgr.state_name == "paper"

    def test_evaluate_returns_current_state(self) -> None:
        mgr = PaperToLiveManager(strategy_id="test_strat")
        assert mgr.evaluate() == "paper"

    def test_to_dict_includes_strategy_id(self) -> None:
        mgr = PaperToLiveManager(strategy_id="ema_1")
        d = mgr.to_dict()
        assert d["strategy_id"] == "ema_1"
        assert d["state"] == "paper"

    def test_transitions_defined(self) -> None:
        """Can fire promote_shadow transition."""
        mgr = PaperToLiveManager(strategy_id="test_strat")
        result = mgr.fire("promote_shadow", reason="test")
        assert result is not None
        assert mgr.state_name == "shadow_live"

    def test_demote_from_any_state(self) -> None:
        """Can demote back to PAPER from any non-PAPER state."""
        mgr = PaperToLiveManager(strategy_id="test_strat")
        mgr.fire("promote_shadow", reason="test")
        assert mgr.state_name == "shadow_live"
        mgr.fire("demote", reason="degradation")
        assert mgr.state_name == "paper"


# ── BrokerResilienceManager ───────────────────────────────────────


class TestBrokerResilienceState:
    def test_state_enum_has_four_members(self) -> None:
        assert len(BrokerResilienceState) == 4

    def test_state_values(self) -> None:
        assert BrokerResilienceState.HEALTHY.value == "healthy"
        assert BrokerResilienceState.DEGRADED.value == "degraded"
        assert BrokerResilienceState.FAILOVER.value == "failover"
        assert BrokerResilienceState.RECOVERY.value == "recovery"


class TestBrokerResilienceManager:
    def test_instantiation(self) -> None:
        mgr = BrokerResilienceManager(broker_name="fyers")
        assert mgr.state_name == "healthy"

    def test_evaluate_returns_current_state(self) -> None:
        mgr = BrokerResilienceManager(broker_name="fyers")
        assert mgr.evaluate() == "healthy"

    def test_to_dict_includes_broker_name(self) -> None:
        mgr = BrokerResilienceManager(broker_name="fyers")
        d = mgr.to_dict()
        assert d["broker_name"] == "fyers"
        assert d["state"] == "healthy"

    def test_degrade_transition(self) -> None:
        mgr = BrokerResilienceManager(broker_name="fyers")
        result = mgr.fire("degrade", reason="error rate high")
        assert result is not None
        assert mgr.state_name == "degraded"

    def test_full_failover_cycle(self) -> None:
        """HEALTHY → DEGRADED → FAILOVER → RECOVERY → HEALTHY."""
        mgr = BrokerResilienceManager(broker_name="fyers")
        mgr.fire("degrade", reason="errors")
        assert mgr.state_name == "degraded"
        mgr.fire("failover", reason="timeout")
        assert mgr.state_name == "failover"
        mgr.fire("failover_complete", reason="switched")
        assert mgr.state_name == "recovery"
        mgr.fire("health_check_passed", reason="healthy")
        assert mgr.state_name == "healthy"


# ── BrokerFailoverStrategy Protocol ───────────────────────────────


class TestBrokerFailoverProtocol:
    def test_protocol_is_runtime_checkable(self) -> None:
        """Protocol should be runtime checkable."""

        class FakeStrategy:
            def select_fallback(self, primary: str, available: list[str]) -> str | None:
                return available[0] if available else None

            def can_failover(self, primary: str) -> bool:
                return True

        assert isinstance(FakeStrategy(), BrokerFailoverStrategy)

    def test_non_conforming_is_not_instance(self) -> None:
        """Object missing methods should not match protocol."""

        class Incomplete:
            def select_fallback(self, primary: str, available: list[str]) -> str | None:
                return None

        assert not isinstance(Incomplete(), BrokerFailoverStrategy)
