"""Test guard pipeline records per-guard results for decision visibility.

Verifies that GuardContext.guard_results captures an audit trail of
each guard's pass/reject decision, enabling post-hoc debugging of
why an order was accepted or rejected.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderAck, OrderRequest

from src.oms.guards.protocol import GuardContext, GuardPipeline

# ---------------------------------------------------------------------------
# Helper guards
# ---------------------------------------------------------------------------


def _make_request(**overrides: Any) -> OrderRequest:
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


class PassGuard:
    """A guard that always passes."""

    def __init__(self, priority: int = 10, name: str = "pass_guard") -> None:
        self._priority = priority
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    @property
    def priority(self) -> int:
        return self._priority

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        return None


class RejectGuard:
    """A guard that always rejects with a reason."""

    def __init__(self, priority: int = 20, name: str = "reject_guard", reason: str = "test rejection") -> None:
        self._priority = priority
        self._name = name
        self._reason = reason

    @property
    def name(self) -> str:
        return self._name

    @property
    def priority(self) -> int:
        return self._priority

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        return OrderAck(
            order_id="",
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key="",
            status="rejected",
            reason=self._reason,
        )


class ExplodingGuard:
    """A guard that raises an exception (for fail-closed testing)."""

    def __init__(self, priority: int = 15, name: str = "exploding_guard") -> None:
        self._priority = priority
        self._name = name

    @property
    def name(self) -> str:
        return self._name

    @property
    def priority(self) -> int:
        return self._priority

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        msg = "kaboom"
        raise RuntimeError(msg)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestGuardResultsRecording:
    """Verify guard_results audit trail in GuardContext."""

    async def test_all_pass_records_all_guards(self) -> None:
        """When all guards pass, each one is recorded as 'passed'."""
        ctx = GuardContext()
        pipeline = GuardPipeline([
            PassGuard(priority=10, name="guard_a"),
            PassGuard(priority=20, name="guard_b"),
        ])

        result = await pipeline.run(_make_request(), ctx)

        assert result is None
        assert len(ctx.guard_results) == 2
        assert ctx.guard_results[0]["guard"] == "guard_a"
        assert ctx.guard_results[0]["result"] == "passed"
        assert ctx.guard_results[0]["reason"] is None
        assert ctx.guard_results[1]["guard"] == "guard_b"
        assert ctx.guard_results[1]["result"] == "passed"

    async def test_rejection_recorded_with_reason(self) -> None:
        """Guard results include the rejection reason for debugging."""
        ctx = GuardContext()
        pipeline = GuardPipeline([
            PassGuard(priority=10, name="pass_first"),
            RejectGuard(priority=20, name="reject_second", reason="margin exceeded"),
        ])

        result = await pipeline.run(_make_request(), ctx)

        assert result is not None
        assert result.status == "rejected"
        assert len(ctx.guard_results) == 2
        assert ctx.guard_results[0]["result"] == "passed"
        assert ctx.guard_results[1]["result"] == "rejected"
        assert ctx.guard_results[1]["reason"] == "margin exceeded"

    async def test_short_circuit_stops_recording(self) -> None:
        """After rejection, subsequent guards are NOT recorded."""
        ctx = GuardContext()
        pipeline = GuardPipeline([
            RejectGuard(priority=10, name="early_reject"),
            PassGuard(priority=20, name="never_reached"),
        ])

        result = await pipeline.run(_make_request(), ctx)

        assert result is not None
        # Only the rejecting guard is recorded
        assert len(ctx.guard_results) == 1
        assert ctx.guard_results[0]["guard"] == "early_reject"
        assert ctx.guard_results[0]["result"] == "rejected"

    async def test_exception_recorded_as_rejection(self) -> None:
        """Guard exception is fail-closed and recorded as rejection."""
        ctx = GuardContext()
        pipeline = GuardPipeline([
            PassGuard(priority=10, name="pass_first"),
            ExplodingGuard(priority=15, name="exploding"),
        ])

        result = await pipeline.run(_make_request(), ctx)

        assert result is not None
        assert result.status == "rejected"
        assert len(ctx.guard_results) == 2
        assert ctx.guard_results[0]["result"] == "passed"
        assert ctx.guard_results[1]["guard"] == "exploding"
        assert ctx.guard_results[1]["result"] == "rejected"

    async def test_single_guard_pass(self) -> None:
        """Single passing guard produces exactly one result entry."""
        ctx = GuardContext()
        pipeline = GuardPipeline([PassGuard()])

        result = await pipeline.run(_make_request(), ctx)

        assert result is None
        assert len(ctx.guard_results) == 1
        assert ctx.guard_results[0]["guard"] == "pass_guard"
        assert ctx.guard_results[0]["result"] == "passed"
        assert ctx.guard_results[0]["reason"] is None

    async def test_empty_pipeline_no_results(self) -> None:
        """Empty pipeline produces no guard results."""
        ctx = GuardContext()
        pipeline = GuardPipeline([])

        result = await pipeline.run(_make_request(), ctx)

        assert result is None
        assert len(ctx.guard_results) == 0

    async def test_guard_results_reset_between_runs(self) -> None:
        """Each pipeline run uses its own context -- results don't accumulate."""
        pipeline = GuardPipeline([PassGuard()])

        ctx1 = GuardContext()
        await pipeline.run(_make_request(), ctx1)

        ctx2 = GuardContext()
        await pipeline.run(_make_request(), ctx2)

        # Each context has exactly 1 result, not 2
        assert len(ctx1.guard_results) == 1
        assert len(ctx2.guard_results) == 1

    async def test_guard_results_priority_ordering(self) -> None:
        """Guard results are recorded in execution (priority) order."""
        ctx = GuardContext()
        pipeline = GuardPipeline([
            PassGuard(priority=30, name="third"),
            PassGuard(priority=10, name="first"),
            PassGuard(priority=20, name="second"),
        ])

        await pipeline.run(_make_request(), ctx)

        names = [r["guard"] for r in ctx.guard_results]
        assert names == ["first", "second", "third"]
