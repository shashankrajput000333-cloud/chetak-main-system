"""OrderGuard Protocol, GuardContext, and GuardPipeline.

Defines the structural interface for pre-trade guards (Chain of Responsibility).
Guards are sorted by priority (lower runs first) and short-circuit on first
rejection.  Exceptions in any guard produce a fail-closed rejection.

This module is pure Q-Logic layer -- no infrastructure imports.
"""

from __future__ import annotations

import logging
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from chetak_models.order import OrderAck, OrderRequest

logger = logging.getLogger(__name__)

__all__ = ["GuardContext", "GuardPipeline", "OrderGuard"]


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------
@runtime_checkable
class OrderGuard(Protocol):
    """Structural interface every pre-trade guard must satisfy.

    Implementations return ``None`` to pass the order through, or an
    ``OrderAck`` with ``status="rejected"`` to block it.
    """

    @property
    def name(self) -> str: ...

    @property
    def priority(self) -> int: ...

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None: ...


# ---------------------------------------------------------------------------
# Context bag passed through the pipeline
# ---------------------------------------------------------------------------
@dataclass
class GuardContext:
    """Shared mutable context threaded through every guard in the pipeline.

    Each field defaults to a safe empty/None value so callers can construct
    a minimal context for testing.
    """

    redis_manager: Any = None
    orders: dict[str, Any] = field(default_factory=dict)
    symbol_orders: dict[str, list[str]] = field(default_factory=dict)
    idempotency_map: OrderedDict[str, tuple[str, float]] = field(default_factory=OrderedDict)
    margin_simulator: Any = None
    guard_results: list[dict[str, Any]] = field(default_factory=list)  # Per-guard pass/reject audit trail


# ---------------------------------------------------------------------------
# Pipeline (Chain of Responsibility)
# ---------------------------------------------------------------------------
class GuardPipeline:
    """Runs guards in priority order, short-circuiting on first rejection.

    Args:
        guards: Unordered list of ``OrderGuard`` implementations.
            Sorted internally by ``priority`` (ascending -- lower runs first).
    """

    def __init__(self, guards: list[OrderGuard]) -> None:
        self._guards: list[OrderGuard] = sorted(guards, key=lambda g: g.priority)

    @property
    def guards(self) -> list[OrderGuard]:
        """Return a defensive copy of the internal guard list."""
        return list(self._guards)

    async def run(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        """Execute guards in priority order.

        Returns:
            ``None`` if all guards pass, or the first ``OrderAck`` rejection.
            Guard exceptions are caught and converted to a fail-closed rejection.
        """
        for guard in self._guards:
            try:
                ack = await guard.check(request, ctx)
            except Exception:
                logger.exception("Guard '%s' raised — fail-closed rejection", guard.name)
                ack = OrderAck(
                    order_id="",
                    strategy_id=request.strategy_id,
                    symbol=request.symbol,
                    idempotency_key=getattr(request, "idempotency_key", ""),
                    status="rejected",
                    reason=f"Guard '{guard.name}' internal error",
                )
            # Record guard result for decision transparency
            ctx.guard_results.append({
                "guard": guard.name,
                "result": "rejected" if ack else "passed",
                "reason": getattr(ack, "reason", None) if ack else None,
            })
            if ack is not None:
                return ack
        return None
