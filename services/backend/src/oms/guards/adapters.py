"""OrderGuard adapter wrappers for existing guard implementations.

Each adapter wraps an existing guard class -- whose interface varies (sync/async,
different signatures, different return types) -- behind the unified OrderGuard
protocol: ``async check(request, ctx) -> OrderAck | None``.

QCLAW: Q-Logic layer (no infrastructure imports).
"""
from __future__ import annotations

import logging
import time

from chetak_models.order import OrderAck, OrderRequest, OrderSide, OrderType

from ..models import ManagedOrder, OrderAckFactory, OrderStatus
from .protocol import GuardContext

logger = logging.getLogger(__name__)

__all__ = [
    "KillSwitchAdapter",
    "AlgoIdAdapter",
    "IdempotencyAdapter",
    "RiskLayer3Adapter",
    "RiskPipelineAdapter",
    "QuantityAdapter",
    "WashTradeAdapter",
    "BrokerRateLimitAdapter",
    "DailyLossAdapter",
    "MarginAdapter",
]

# ---------------------------------------------------------------------------
# 1. KillSwitch  (priority 1)
# ---------------------------------------------------------------------------
class KillSwitchAdapter:
    """Wraps KillSwitch.check_order_allowed() -> (bool, str)."""

    def __init__(self, kill_switch: object) -> None:
        self._ks = kill_switch

    @property
    def name(self) -> str:
        return "kill_switch"

    @property
    def priority(self) -> int:
        return 1

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        allowed, reason = self._ks.check_order_allowed()
        if not allowed:
            return OrderAckFactory.rejected(request, reason)
        return None


# ---------------------------------------------------------------------------
# 2. AlgoId  (priority 5)
# ---------------------------------------------------------------------------
class AlgoIdAdapter:
    """Wraps AlgoRegistryValidator.validate(algo_id) -> (bool, str)."""

    def __init__(self, validator: object | None) -> None:
        self._validator = validator

    @property
    def name(self) -> str:
        return "algo_id"

    @property
    def priority(self) -> int:
        return 5

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        if self._validator is None:
            return None
        valid, reason = await self._validator.validate(request.algo_id)
        if not valid:
            return OrderAckFactory.rejected(request, reason)
        return None


# ---------------------------------------------------------------------------
# 3. Idempotency  (priority 10)
# ---------------------------------------------------------------------------
_IDEM_MAX_AGE_S = 900.0  # 15 minutes


class IdempotencyAdapter:
    """Checks idempotency_key against ctx.idempotency_map."""

    @property
    def name(self) -> str:
        return "idempotency"

    @property
    def priority(self) -> int:
        return 10

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        now = time.time()
        while ctx.idempotency_map:
            key, (_oid, ts) = next(iter(ctx.idempotency_map.items()))
            if now - ts > _IDEM_MAX_AGE_S:
                del ctx.idempotency_map[key]
            else:
                break

        idem_key = getattr(request, "idempotency_key", None) or ""
        if not idem_key or idem_key not in ctx.idempotency_map:
            return None

        existing_id, _ts = ctx.idempotency_map[idem_key]
        existing = ctx.orders.get(existing_id)
        return OrderAckFactory.duplicate(
            existing_id,
            request,
            existing.status.value if isinstance(existing, ManagedOrder) and hasattr(existing, "status") else "accepted",
        )

# ---------------------------------------------------------------------------
# 4. RiskLayer3  (priority 20)
# ---------------------------------------------------------------------------
class RiskLayer3Adapter:
    """Wraps RiskLayer3.check(order) -> RiskCheckResult."""

    def __init__(self, risk_layer3: object) -> None:
        self._rl3 = risk_layer3

    @property
    def name(self) -> str:
        return "risk_layer3"

    @property
    def priority(self) -> int:
        return 20

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        result = self._rl3.check(request)
        if not result.approved:
            return OrderAckFactory.rejected(request, f"risk_layer3: {result.reason}")
        return None


# ---------------------------------------------------------------------------
# 5. RiskPipeline  (priority 25)
# ---------------------------------------------------------------------------
class RiskPipelineAdapter:
    """Wraps RiskPipelineGuard.check(request) -> OrderAck | None."""

    def __init__(self, risk_pipeline: object) -> None:
        self._rp = risk_pipeline

    @property
    def name(self) -> str:
        return "risk_pipeline"

    @property
    def priority(self) -> int:
        return 25

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        return self._rp.check(request)


# ---------------------------------------------------------------------------
# 6. Quantity  (priority 30)
# ---------------------------------------------------------------------------
class QuantityAdapter:
    """Rejects orders with quantity <= 0."""

    @property
    def name(self) -> str:
        return "quantity"

    @property
    def priority(self) -> int:
        return 30

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        if request.quantity <= 0:
            return OrderAckFactory.rejected(request, "quantity must be positive")
        return None

# ---------------------------------------------------------------------------
# 7. WashTrade  (priority 35)
# ---------------------------------------------------------------------------
class WashTradeAdapter:
    """Detects wash-trade price crossings between strategies on the same symbol."""

    @property
    def name(self) -> str:
        return "wash_trade"

    @property
    def priority(self) -> int:
        return 35

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        if request.order_type != OrderType.LIMIT:
            return None

        order_ids = ctx.symbol_orders.get(request.symbol, [])
        for oid in order_ids:
            managed = ctx.orders.get(oid)
            if not managed:
                continue
            if not isinstance(managed, ManagedOrder):
                continue
            if managed.status in (OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED):
                continue
            if managed.request.strategy_id == request.strategy_id:
                continue
            if managed.request.order_type != OrderType.LIMIT:
                continue

            opp_price = managed.request.price
            if request.side == OrderSide.BUY and managed.request.side == OrderSide.SELL:
                if request.price >= opp_price:
                    return OrderAckFactory.rejected(
                        request,
                        f"Wash trade threshold crossed with {managed.request.strategy_id}",
                    )
            elif request.side == OrderSide.SELL and managed.request.side == OrderSide.BUY:
                if request.price <= opp_price:
                    return OrderAckFactory.rejected(
                        request,
                        f"Wash trade threshold crossed with {managed.request.strategy_id}",
                    )
        return None

# ---------------------------------------------------------------------------
# 8. BrokerRateLimit  (priority 40)
# ---------------------------------------------------------------------------
class BrokerRateLimitAdapter:
    """Wraps BrokerRateLimiter.check(request) -> OrderAck | None."""

    def __init__(self, rate_limiter: object) -> None:
        self._limiter = rate_limiter

    @property
    def name(self) -> str:
        return "broker_rate_limit"

    @property
    def priority(self) -> int:
        return 40

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        return self._limiter.check(request)


# ---------------------------------------------------------------------------
# 9. DailyLoss  (priority 45)
# ---------------------------------------------------------------------------
class DailyLossAdapter:
    """Wraps DailyLossGuard.check(request, redis_manager) -> OrderAck | None."""

    def __init__(self, daily_loss_guard: object) -> None:
        self._guard = daily_loss_guard

    @property
    def name(self) -> str:
        return "daily_loss"

    @property
    def priority(self) -> int:
        return 45

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        if ctx.redis_manager is None:
            return None
        result = await self._guard.check(request, ctx.redis_manager)
        if result is not None:
            if isinstance(result, OrderAck):
                return result
            return OrderAckFactory.rejected(request, str(result))
        return None


# ---------------------------------------------------------------------------
# 10. Margin  (priority 50)
# ---------------------------------------------------------------------------
class MarginAdapter:
    """Wraps MarginSimulator.simulate_trade() with delta + margin limit checks."""

    def __init__(self, margin_simulator: object | None = None) -> None:
        self._sim = margin_simulator

    @property
    def name(self) -> str:
        return "margin"

    @property
    def priority(self) -> int:
        return 50

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        sim = self._sim or ctx.margin_simulator
        if sim is None:
            return None
        try:
            impact = await sim.simulate_trade(request)
            if abs(impact.net_delta) > sim.max_portfolio_delta:
                return OrderAckFactory.rejected(
                    request,
                    f"Excessive Portfolio Delta: {impact.net_delta:.2f}",
                )
            if impact.margin_span > sim.max_margin:
                return OrderAckFactory.rejected(
                    request,
                    f"Insufficient margin: required {impact.margin_span:.0f}, "
                    f"available {sim.max_margin:.0f}",
                )
        except Exception:
            logger.exception("Margin simulation failed -- rejecting order (fail-closed)")
            return OrderAckFactory.rejected(request, "Margin simulation error")
        return None
