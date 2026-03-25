"""Tests for OrderGuard Protocol, GuardContext, and GuardPipeline."""

from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal
from typing import Any

import pytest
from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderAck, OrderRequest

from src.oms.guards.protocol import GuardContext, GuardPipeline, OrderGuard


def _make_request(**overrides: Any) -> OrderRequest:
    """Build a minimal OrderRequest for testing."""
    defaults = {
        "strategy_id": "test-strat-1",
        "symbol": "NSE:RELIANCE",
        "side": OrderSide.BUY,
        "quantity": 10,
        "price": Decimal("2500.00"),
        "order_type": OrderType.MARKET,
    }
    defaults.update(overrides)
    return OrderRequest(**defaults)


class PassingGuard:
    """A guard that always passes (returns None)."""

    def __init__(self, priority: int = 50, name: str = "passing") -> None:
        self._priority = priority
        self._name = name
        self.called = False

    @property
    def name(self) -> str:
        return self._name

    @property
    def priority(self) -> int:
        return self._priority

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        self.called = True
        return None


class RejectingGuard:
    """A guard that always rejects."""

    def __init__(self, priority: int = 50, name: str = "rejecting") -> None:
        self._priority = priority
        self._name = name
        self.called = False

    @property
    def name(self) -> str:
        return self._name

    @property
    def priority(self) -> int:
        return self._priority

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        self.called = True
        return OrderAck(
            order_id="",
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key="",
            status="rejected",
            reason=f"Rejected by {self._name}",
        )


class ExplodingGuard:
    """A guard that raises an exception."""

    def __init__(self, priority: int = 50, name: str = "exploding") -> None:
        self._priority = priority
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    @property
    def priority(self) -> int:
        return self._priority

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        msg = "something went wrong"
        raise RuntimeError(msg)


class RecordingGuard:
    """A guard that records when it was called (for ordering tests)."""

    call_order: list[str] = []

    def __init__(self, priority: int, name: str) -> None:
        self._priority = priority
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    @property
    def priority(self) -> int:
        return self._priority

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        RecordingGuard.call_order.append(self._name)
        return None


# ---------------------------------------------------------------------------
# Test 1: Protocol structural typing
# ---------------------------------------------------------------------------
class TestProtocol:
    def test_guard_satisfies_protocol(self) -> None:
        """Verify that a class with name/priority/check satisfies OrderGuard Protocol."""
        guard = PassingGuard(priority=10, name="test")
        assert isinstance(guard, OrderGuard)

    def test_plain_object_not_guard(self) -> None:
        """An object missing the check method is NOT an OrderGuard."""

        class NotAGuard:
            name = "nope"
            priority = 1

        assert not isinstance(NotAGuard(), OrderGuard)


# ---------------------------------------------------------------------------
# Test 2: GuardContext defaults
# ---------------------------------------------------------------------------
class TestGuardContext:
    def test_context_has_defaults(self) -> None:
        """GuardContext fields have sensible defaults."""
        ctx = GuardContext()
        assert ctx.redis_manager is None
        assert ctx.orders == {}
        assert ctx.symbol_orders == {}
        assert isinstance(ctx.idempotency_map, OrderedDict)
        assert len(ctx.idempotency_map) == 0
        assert ctx.margin_simulator is None


# ---------------------------------------------------------------------------
# Tests 3-7: GuardPipeline
# ---------------------------------------------------------------------------
class TestGuardPipeline:
    @pytest.mark.asyncio
    async def test_all_pass(self) -> None:
        """Pipeline with all-passing guards returns None (order allowed)."""
        g1 = PassingGuard(priority=10, name="g1")
        g2 = PassingGuard(priority=20, name="g2")
        pipeline = GuardPipeline([g1, g2])

        result = await pipeline.run(_make_request(), GuardContext())
        assert result is None
        assert g1.called
        assert g2.called

    @pytest.mark.asyncio
    async def test_first_rejection_short_circuits(self) -> None:
        """Once a guard rejects, later guards are never called."""
        g1 = PassingGuard(priority=10, name="g1")
        g2 = RejectingGuard(priority=20, name="g2")
        g3 = PassingGuard(priority=30, name="g3")
        pipeline = GuardPipeline([g1, g2, g3])

        result = await pipeline.run(_make_request(), GuardContext())
        assert result is not None
        assert result.status == "rejected"
        assert "g2" in (result.reason or "")
        assert g1.called
        assert g2.called
        assert not g3.called

    @pytest.mark.asyncio
    async def test_guards_run_in_priority_order(self) -> None:
        """Guards execute in ascending priority order regardless of insertion order."""
        RecordingGuard.call_order = []
        g_high = RecordingGuard(priority=30, name="high")
        g_low = RecordingGuard(priority=10, name="low")
        g_mid = RecordingGuard(priority=20, name="mid")
        # Insert out of order
        pipeline = GuardPipeline([g_high, g_low, g_mid])

        await pipeline.run(_make_request(), GuardContext())
        assert RecordingGuard.call_order == ["low", "mid", "high"]

    @pytest.mark.asyncio
    async def test_empty_pipeline_passes(self) -> None:
        """An empty guard list returns None (no guards = no rejection)."""
        pipeline = GuardPipeline([])
        result = await pipeline.run(_make_request(), GuardContext())
        assert result is None

    @pytest.mark.asyncio
    async def test_guard_exception_rejects_fail_closed(self) -> None:
        """An exception inside a guard produces a rejection (fail-closed)."""
        g1 = PassingGuard(priority=10, name="g1")
        g2 = ExplodingGuard(priority=20, name="exploding")
        g3 = PassingGuard(priority=30, name="g3")
        pipeline = GuardPipeline([g1, g2, g3])

        result = await pipeline.run(_make_request(), GuardContext())
        assert result is not None
        assert result.status == "rejected"
        assert "exploding" in (result.reason or "")
        assert not g3.called

    def test_guards_property_returns_copy(self) -> None:
        """The guards property returns a list copy, not a mutable reference."""
        g1 = PassingGuard(priority=10, name="g1")
        pipeline = GuardPipeline([g1])
        guards = pipeline.guards
        guards.clear()
        # Original pipeline still has its guard
        assert len(pipeline.guards) == 1
