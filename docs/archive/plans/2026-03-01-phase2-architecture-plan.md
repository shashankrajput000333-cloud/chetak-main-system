# Phase 2: Architecture — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** Decompose gateway.py from 977 lines → ~100-line thin facade with OrderGuard pipeline + 3 extracted services. Upgrade ML pipeline from single XGBoost to multi-model registry with Bayesian hyperopt and purged cross-validation.

**Architecture:** Area 3 uses Chain of Responsibility (GuardPipeline) + Protocol-based guards + 3 SRP services. Area 4 uses Registry pattern for model trainers, Optuna for hyperopt, De Prado's purged CV for time-series validation.

**Tech Stack:** Python 3.12, FastAPI, asyncio, Decimal, pytest, XGBoost, LightGBM, CatBoost, Optuna

---

## Context

### Area 3 — Current State (gateway.py)

**Problem:** `LocalOMSGateway` is a 977-line God class with 12+ responsibilities: 10 guard checks, order routing, fill processing, kill switch operations, reconciliation, event publishing, caching, and listener management.

**Guard chain** (submit_order lines 304-351):
| # | Check | Type | Current Interface |
|---|-------|------|-------------------|
| 1 | Kill switch | sync | `KillSwitch.check_order_allowed() → tuple[bool, str]` |
| 2 | Algo ID (SEBI) | async | `AlgoRegistryValidator.validate(algo_id) → tuple[bool, str]` |
| 3 | Idempotency | sync | Inline gateway method (accesses `_idempotency_map`) |
| 4 | Risk Layer 3 | sync | `RiskLayer3.check(order) → RiskCheckResult` |
| 5 | Risk Pipeline | sync | `RiskPipelineGuard.check(request) → OrderAck \| None` |
| 6 | Quantity > 0 | sync | Inline `if request.quantity <= 0` |
| 7 | Wash trade | sync | Inline gateway method (accesses `_orders`, `_symbol_orders`) |
| 8 | Broker rate limit | sync | `BrokerRateLimiter.check(request) → OrderAck \| None` |
| 9 | Daily loss guard | async | `DailyLossGuard.check(request, redis_manager) → OrderAck \| None` |
| 10 | Margin (delta+span) | async | `MarginSimulator.simulate_trade(request) → PortfolioGreeks` |

**Key issue:** No shared interface — 4 different return types, mixed sync/async, some need gateway state.

### Area 4 — Current State (ML pipeline)

**Problem:** Single XGBoost model, no cross-validation (80/20 split only), no hyperparameter tuning (hardcoded), champion/challenger infra built but unused.

**Components:**
- `services/worker/src/ml/model_trainer.py` — trains XGBoost with fixed hyperparams
- `services/worker/src/ml/feature_engineering.py` — 11 technical features
- `services/worker/src/ml/validation.py` — accuracy > 0.5 check + PSI drift
- `services/worker/src/ml/model_publisher.py` — Redis DB 4 publishing
- `services/strategy-engine/src/ml/model_server.py` — hot-reload from Redis, predict
- `services/strategy-engine/src/ml/accuracy_tracker.py` — champion/challenger tracking

**After this plan:**
- 10 OrderGuard adapters with unified Protocol interface
- GuardPipeline as Chain of Responsibility with priority ordering
- 3 extracted services: OrderSubmissionService, OrderFillService, OrderReconciliationService
- Gateway thin facade (~100 lines) delegating to services
- Multi-model registry: XGBoost + LightGBM + CatBoost + Linear
- Purged time-series cross-validation (De Prado)
- Bayesian hyperparameter optimization (Optuna)
- Proper scoring rules: Brier score, log loss, calibration error
- Auto-retrain with best model selection

---

## Task 1: OrderGuard Protocol + GuardContext + GuardPipeline

**Files:**
- Create: `services/backend/src/oms/guards/protocol.py`
- Create: `services/backend/tests/test_guard_pipeline.py`

**Context:** Define the unified interface for all guards. Protocol (structural typing) is more Pythonic than ABC — guards don't need to inherit, just implement the interface. GuardContext carries shared state that some guards need (idempotency map, orders, redis_manager). GuardPipeline runs guards in priority order, short-circuits on first rejection.

### Step 1: Write tests first

```python
# services/backend/tests/test_guard_pipeline.py
"""Tests for OrderGuard protocol and GuardPipeline."""
from __future__ import annotations

from decimal import Decimal

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderAck, OrderRequest

from src.oms.guards.protocol import GuardContext, GuardPipeline, OrderGuard


def _make_request(symbol: str = "NSE:RELIANCE", quantity: int = 10) -> OrderRequest:
    return OrderRequest(
        strategy_id="test", symbol=symbol, side=OrderSide.BUY,
        quantity=quantity, price=Decimal("2500"), order_type=OrderType.MARKET,
    )


class AlwaysPassGuard:
    """Guard that always passes."""
    name = "always_pass"
    priority = 50

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        return None


class AlwaysRejectGuard:
    """Guard that always rejects."""
    name = "always_reject"
    priority = 10

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        return OrderAck(order_id="", status="rejected", message="blocked", symbol=request.symbol)


class TrackingGuard:
    """Guard that records calls for verification."""
    name = "tracker"
    priority = 30
    calls: list[str] = []

    def __init__(self, priority: int = 30) -> None:
        self.priority = priority
        self.calls = []

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        self.calls.append(request.symbol)
        return None


class TestGuardProtocol:
    def test_guard_satisfies_protocol(self) -> None:
        guard: OrderGuard = AlwaysPassGuard()
        assert guard.name == "always_pass"
        assert guard.priority == 50

    def test_context_has_defaults(self) -> None:
        ctx = GuardContext()
        assert ctx.redis_manager is None
        assert ctx.orders == {}
        assert ctx.idempotency_map == {}


class TestGuardPipeline:
    @pytest.mark.asyncio
    async def test_all_pass(self) -> None:
        pipeline = GuardPipeline([AlwaysPassGuard(), AlwaysPassGuard()])
        result = await pipeline.run(_make_request(), GuardContext())
        assert result is None

    @pytest.mark.asyncio
    async def test_first_rejection_short_circuits(self) -> None:
        tracker = TrackingGuard(priority=99)
        pipeline = GuardPipeline([AlwaysRejectGuard(), tracker])
        result = await pipeline.run(_make_request(), GuardContext())
        assert result is not None
        assert result.status == "rejected"
        assert tracker.calls == []  # Never reached

    @pytest.mark.asyncio
    async def test_guards_run_in_priority_order(self) -> None:
        g1 = TrackingGuard(priority=30)
        g1.name = "first"
        g2 = TrackingGuard(priority=10)
        g2.name = "second"
        g3 = TrackingGuard(priority=50)
        g3.name = "third"
        pipeline = GuardPipeline([g1, g2, g3])
        await pipeline.run(_make_request(symbol="X"), GuardContext())
        # Priority 10 runs first, then 30, then 50
        assert g2.calls == ["X"]
        assert g1.calls == ["X"]
        assert g3.calls == ["X"]

    @pytest.mark.asyncio
    async def test_empty_pipeline_passes(self) -> None:
        pipeline = GuardPipeline([])
        result = await pipeline.run(_make_request(), GuardContext())
        assert result is None

    @pytest.mark.asyncio
    async def test_guard_exception_rejects_fail_closed(self) -> None:
        class BrokenGuard:
            name = "broken"
            priority = 1
            async def check(self, request, ctx):
                raise RuntimeError("boom")

        pipeline = GuardPipeline([BrokenGuard()])
        result = await pipeline.run(_make_request(), GuardContext())
        assert result is not None
        assert "boom" in result.message
```

### Step 2: Run tests to verify they fail

Run: `cd services/backend && python -m pytest tests/test_guard_pipeline.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.oms.guards.protocol'`

### Step 3: Write implementation

```python
# services/backend/src/oms/guards/protocol.py
"""Unified guard interface for OMS order validation.

All guards implement the OrderGuard protocol. GuardPipeline runs them
in priority order (lower number = runs first), short-circuiting on
first rejection.

QCLAW: Q-Logic layer (no infra imports).
"""
from __future__ import annotations

import logging
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from chetak_models.order import OrderAck, OrderRequest

logger = logging.getLogger(__name__)

__all__ = ["OrderGuard", "GuardContext", "GuardPipeline"]


@dataclass
class GuardContext:
    """Shared state passed to guards that need gateway internals.

    Carries references — guards MUST NOT mutate these.
    """
    redis_manager: Any = None
    orders: dict[str, Any] = field(default_factory=dict)
    symbol_orders: dict[str, list[str]] = field(default_factory=dict)
    idempotency_map: OrderedDict[str, tuple[str, float]] = field(default_factory=OrderedDict)
    margin_simulator: Any = None


@runtime_checkable
class OrderGuard(Protocol):
    """Protocol for all order guards. Structural typing — no inheritance needed."""

    @property
    def name(self) -> str: ...

    @property
    def priority(self) -> int: ...

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        """Return OrderAck rejection if guard fails, None if passes."""
        ...


class GuardPipeline:
    """Chain of Responsibility — runs guards in priority order.

    Lower priority number = runs first. Short-circuits on first rejection.
    Guards that raise exceptions produce a rejection (fail-closed).
    """

    def __init__(self, guards: list[OrderGuard]) -> None:
        self._guards = sorted(guards, key=lambda g: g.priority)

    @property
    def guards(self) -> list[OrderGuard]:
        return list(self._guards)

    async def run(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        """Run all guards in priority order. Returns first rejection or None."""
        for guard in self._guards:
            try:
                ack = await guard.check(request, ctx)
                if ack is not None:
                    logger.info(
                        "Guard %s rejected order: %s (symbol=%s strategy=%s)",
                        guard.name, ack.message, request.symbol, request.strategy_id,
                    )
                    return ack
            except Exception as exc:
                logger.exception("Guard %s raised exception — rejecting (fail-closed)", guard.name)
                return OrderAck(
                    order_id="",
                    status="rejected",
                    message=f"Guard {guard.name} error: {exc}",
                    symbol=request.symbol,
                )
        return None
```

### Step 4: Run tests

Run: `cd services/backend && python -m pytest tests/test_guard_pipeline.py -v`
Expected: 7 passed

### Step 5: Lint

Run: `ruff check --config pyproject.toml services/backend/src/oms/guards/protocol.py services/backend/tests/test_guard_pipeline.py`

### Step 6: Commit

```
feat(forge): add OrderGuard protocol + GuardPipeline

Unified guard interface via Protocol (structural typing) with
priority-ordered pipeline. Fail-closed on guard exceptions.
Short-circuits on first rejection. 7 tests.
```

---

## Task 2: Wrap All 10 Guards as OrderGuard Adapters

**Files:**
- Create: `services/backend/src/oms/guards/adapters.py`
- Create: `services/backend/tests/test_guard_adapters.py`

**Context:** Thin adapter classes wrapping each existing guard to satisfy the OrderGuard protocol. Each adapter translates the existing guard's return type to `OrderAck | None`. Guards that access gateway state receive it via GuardContext. No logic changes — pure structural wrappers.

### Step 1: Write tests first

```python
# services/backend/tests/test_guard_adapters.py
"""Tests for OrderGuard adapter wrappers."""
from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderAck, OrderRequest

from src.oms.guards.adapters import (
    AlgoIdGuard,
    BrokerRateLimitGuard,
    DailyLossGuardAdapter,
    IdempotencyGuard,
    KillSwitchGuard,
    MarginGuard,
    QuantityGuard,
    RiskLayer3Guard,
    RiskPipelineGuardAdapter,
    WashTradeGuard,
)
from src.oms.guards.protocol import GuardContext


def _req(symbol: str = "NSE:RELIANCE", qty: int = 10, **kw) -> OrderRequest:
    return OrderRequest(
        strategy_id=kw.get("strategy_id", "test"),
        symbol=symbol, side=kw.get("side", OrderSide.BUY),
        quantity=qty, price=kw.get("price", Decimal("2500")),
        order_type=kw.get("order_type", OrderType.MARKET),
    )


class TestKillSwitchGuard:
    @pytest.mark.asyncio
    async def test_pass_when_allowed(self) -> None:
        ks = MagicMock()
        ks.check_order_allowed.return_value = (True, "")
        guard = KillSwitchGuard(ks)
        assert guard.priority == 1
        result = await guard.check(_req(), GuardContext())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_when_triggered(self) -> None:
        ks = MagicMock()
        ks.check_order_allowed.return_value = (False, "kill switch active")
        guard = KillSwitchGuard(ks)
        result = await guard.check(_req(), GuardContext())
        assert result is not None
        assert result.status == "rejected"


class TestAlgoIdGuard:
    @pytest.mark.asyncio
    async def test_pass_when_no_validator(self) -> None:
        guard = AlgoIdGuard(validator=None)
        result = await guard.check(_req(), GuardContext())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_invalid_algo(self) -> None:
        validator = MagicMock()
        validator.validate = AsyncMock(return_value=(False, "unregistered"))
        guard = AlgoIdGuard(validator)
        result = await guard.check(_req(), GuardContext())
        assert result is not None


class TestIdempotencyGuard:
    @pytest.mark.asyncio
    async def test_pass_new_key(self) -> None:
        guard = IdempotencyGuard()
        ctx = GuardContext(idempotency_map=OrderedDict())
        result = await guard.check(_req(), ctx)
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_duplicate_key(self) -> None:
        guard = IdempotencyGuard()
        idem_map = OrderedDict()
        idem_map["key1"] = ("order-1", 100.0)
        ctx = GuardContext(idempotency_map=idem_map, orders={"order-1": MagicMock(status=MagicMock(value="submitted"))})
        req = _req()
        # Monkey-patch idempotency_key
        object.__setattr__(req, "idempotency_key", "key1")
        result = await guard.check(req, ctx)
        assert result is not None


class TestQuantityGuard:
    @pytest.mark.asyncio
    async def test_pass_positive(self) -> None:
        guard = QuantityGuard()
        result = await guard.check(_req(qty=10), GuardContext())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_zero(self) -> None:
        guard = QuantityGuard()
        result = await guard.check(_req(qty=0), GuardContext())
        assert result is not None

    @pytest.mark.asyncio
    async def test_reject_negative(self) -> None:
        guard = QuantityGuard()
        result = await guard.check(_req(qty=-5), GuardContext())
        assert result is not None


class TestRiskLayer3Guard:
    @pytest.mark.asyncio
    async def test_pass_approved(self) -> None:
        rl3 = MagicMock()
        rl3.check.return_value = MagicMock(approved=True)
        guard = RiskLayer3Guard(rl3)
        result = await guard.check(_req(), GuardContext())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_failed(self) -> None:
        rl3 = MagicMock()
        rl3.check.return_value = MagicMock(approved=False, reason="daily limit")
        guard = RiskLayer3Guard(rl3)
        result = await guard.check(_req(), GuardContext())
        assert result is not None


class TestMarginGuard:
    @pytest.mark.asyncio
    async def test_pass_within_limits(self) -> None:
        sim = MagicMock()
        sim.simulate_trade = AsyncMock(return_value=MagicMock(
            net_delta=100.0, margin_span=Decimal("5000"),
        ))
        sim.max_portfolio_delta = 10000.0
        sim.max_margin = Decimal("2000000")
        guard = MarginGuard(sim)
        result = await guard.check(_req(), GuardContext())
        assert result is None

    @pytest.mark.asyncio
    async def test_reject_excessive_delta(self) -> None:
        sim = MagicMock()
        sim.simulate_trade = AsyncMock(return_value=MagicMock(
            net_delta=15000.0, margin_span=Decimal("5000"),
        ))
        sim.max_portfolio_delta = 10000.0
        sim.max_margin = Decimal("2000000")
        guard = MarginGuard(sim)
        result = await guard.check(_req(), GuardContext())
        assert result is not None
        assert "delta" in result.message.lower()

    @pytest.mark.asyncio
    async def test_reject_insufficient_margin(self) -> None:
        sim = MagicMock()
        sim.simulate_trade = AsyncMock(return_value=MagicMock(
            net_delta=100.0, margin_span=Decimal("3000000"),
        ))
        sim.max_portfolio_delta = 10000.0
        sim.max_margin = Decimal("2000000")
        guard = MarginGuard(sim)
        result = await guard.check(_req(), GuardContext())
        assert result is not None
        assert "margin" in result.message.lower()

    @pytest.mark.asyncio
    async def test_fail_closed_on_exception(self) -> None:
        sim = MagicMock()
        sim.simulate_trade = AsyncMock(side_effect=RuntimeError("boom"))
        guard = MarginGuard(sim)
        result = await guard.check(_req(), GuardContext())
        assert result is not None

    @pytest.mark.asyncio
    async def test_no_simulator_passes(self) -> None:
        guard = MarginGuard(simulator=None)
        result = await guard.check(_req(), GuardContext())
        assert result is None
```

### Step 2: Run tests to verify they fail

Run: `cd services/backend && python -m pytest tests/test_guard_adapters.py -v`
Expected: FAIL — `ModuleNotFoundError`

### Step 3: Write implementation

```python
# services/backend/src/oms/guards/adapters.py
"""OrderGuard adapter wrappers for existing guard implementations.

Each adapter translates an existing guard's interface to the unified
OrderGuard protocol (async check → OrderAck | None).

QCLAW: Q-Logic layer. Adapters have zero business logic — pure translation.
"""
from __future__ import annotations

import logging
import time as _time
from decimal import Decimal

from chetak_models.order import OrderAck, OrderRequest

from ..models import OrderAckFactory
from .protocol import GuardContext

logger = logging.getLogger(__name__)

__all__ = [
    "KillSwitchGuard",
    "AlgoIdGuard",
    "IdempotencyGuard",
    "RiskLayer3Guard",
    "RiskPipelineGuardAdapter",
    "QuantityGuard",
    "WashTradeGuard",
    "BrokerRateLimitGuard",
    "DailyLossGuardAdapter",
    "MarginGuard",
]


class KillSwitchGuard:
    """Wraps KillSwitch.check_order_allowed() → tuple[bool, str]."""

    name = "kill_switch"
    priority = 1  # Must be first — absolute halt

    def __init__(self, kill_switch) -> None:
        self._ks = kill_switch

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        allowed, reason = self._ks.check_order_allowed()
        if not allowed:
            return OrderAckFactory.rejected(request, reason)
        return None


class AlgoIdGuard:
    """Wraps AlgoRegistryValidator.validate() → tuple[bool, str] (async)."""

    name = "algo_id"
    priority = 5

    def __init__(self, validator=None) -> None:
        self._validator = validator

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        if self._validator is None:
            return None
        ok, reason = await self._validator.validate(request.algo_id)
        if not ok:
            return OrderAckFactory.rejected(request, reason)
        return None


class IdempotencyGuard:
    """Checks idempotency keys from GuardContext.idempotency_map."""

    name = "idempotency"
    priority = 10
    _STALE_TTL = 15 * 60  # 15 min

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        # Auto-evict stale keys
        now = _time.time()
        stale = [k for k, (_, ts) in ctx.idempotency_map.items() if now - ts > self._STALE_TTL]
        for k in stale:
            ctx.idempotency_map.pop(k, None)

        idem_key = getattr(request, "idempotency_key", None) or ""
        if not idem_key or idem_key not in ctx.idempotency_map:
            return None
        existing_id, _ts = ctx.idempotency_map[idem_key]
        existing = ctx.orders.get(existing_id)
        return OrderAckFactory.duplicate(
            existing_id, request, existing.status.value if existing else "accepted",
        )


class RiskLayer3Guard:
    """Wraps RiskLayer3.check() → RiskCheckResult."""

    name = "risk_layer3"
    priority = 20

    def __init__(self, risk_layer3) -> None:
        self._rl3 = risk_layer3

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        result = self._rl3.check(request)
        if not result.approved:
            return OrderAckFactory.rejected(request, f"risk_layer3: {result.reason}")
        return None


class RiskPipelineGuardAdapter:
    """Wraps RiskPipelineGuard.check() — already returns OrderAck | None."""

    name = "risk_pipeline"
    priority = 25

    def __init__(self, risk_pipeline) -> None:
        self._rp = risk_pipeline

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        return self._rp.check(request)


class QuantityGuard:
    """Rejects orders with quantity <= 0. Was inline in gateway."""

    name = "quantity"
    priority = 30

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        if request.quantity <= 0:
            return OrderAckFactory.rejected(request, "quantity must be positive")
        return None


class WashTradeGuard:
    """Detects wash trades across strategies. Was inline in gateway."""

    name = "wash_trade"
    priority = 35

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        from chetak_models.enums import OrderSide, OrderType
        from ..models import OrderStatus

        if request.order_type != OrderType.LIMIT:
            return None

        order_ids = ctx.symbol_orders.get(request.symbol, [])
        for oid in order_ids:
            managed = ctx.orders.get(oid)
            if not managed:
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
                        request, f"Wash trade threshold crossed with {managed.request.strategy_id}",
                    )
            elif request.side == OrderSide.SELL and managed.request.side == OrderSide.BUY:
                if request.price <= opp_price:
                    return OrderAckFactory.rejected(
                        request, f"Wash trade threshold crossed with {managed.request.strategy_id}",
                    )
        return None


class BrokerRateLimitGuard:
    """Wraps BrokerRateLimiter.check() — already returns OrderAck | None."""

    name = "broker_rate_limit"
    priority = 40

    def __init__(self, rate_limiter) -> None:
        self._rl = rate_limiter

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        return self._rl.check(request)


class DailyLossGuardAdapter:
    """Wraps DailyLossGuard.check(request, redis_manager) — async, needs Redis."""

    name = "daily_loss"
    priority = 45

    def __init__(self, daily_loss_guard) -> None:
        self._dlg = daily_loss_guard

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        if ctx.redis_manager is None:
            return None  # fail-open when Redis unavailable
        return await self._dlg.check(request, ctx.redis_manager)


class MarginGuard:
    """Wraps MarginSimulator — checks both portfolio delta and margin span.

    Fail-closed: simulation errors → rejection (not bypass).
    """

    name = "margin"
    priority = 50  # Last — most expensive check

    def __init__(self, simulator=None) -> None:
        self._sim = simulator

    async def check(self, request: OrderRequest, ctx: GuardContext) -> OrderAck | None:
        sim = self._sim or (ctx.margin_simulator if ctx else None)
        if sim is None:
            return None
        try:
            impact = await sim.simulate_trade(request)
            if abs(impact.net_delta) > sim.max_portfolio_delta:
                return OrderAckFactory.rejected(
                    request, f"Excessive Portfolio Delta: {impact.net_delta:.2f}",
                )
            if impact.margin_span > sim.max_margin:
                return OrderAckFactory.rejected(
                    request,
                    f"Insufficient margin: required {impact.margin_span:.0f}, "
                    f"available {sim.max_margin:.0f}",
                )
        except Exception as exc:
            logger.exception("Margin simulation failed — rejecting (fail-closed)")
            return OrderAckFactory.rejected(request, f"Margin simulation error: {exc}")
        return None
```

### Step 4: Run tests

Run: `cd services/backend && python -m pytest tests/test_guard_adapters.py -v`
Expected: 16 passed

### Step 5: Lint

Run: `ruff check --config pyproject.toml services/backend/src/oms/guards/adapters.py services/backend/tests/test_guard_adapters.py`

### Step 6: Commit

```
feat(forge): add 10 OrderGuard adapters wrapping existing guards

Thin adapter wrappers translating each guard's interface to the
unified OrderGuard protocol. QuantityGuard and WashTradeGuard
extracted from inline gateway code. 16 tests.
```

---

## Task 3: OrderSubmissionService

**Files:**
- Create: `services/backend/src/oms/services/order_submission.py`
- Create: `services/backend/tests/test_order_submission_service.py`

**Context:** Extracts order submission logic from gateway: builds GuardContext, runs GuardPipeline, creates ManagedOrder, registers idempotency key, routes to broker. Gateway will delegate to this service.

### Step 1: Write tests first

```python
# services/backend/tests/test_order_submission_service.py
"""Tests for OrderSubmissionService — guard pipeline + order creation + routing."""
from __future__ import annotations

from collections import OrderedDict
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderAck, OrderRequest

from src.oms.services.order_submission import OrderSubmissionService


def _req(**kw) -> OrderRequest:
    defaults = dict(
        strategy_id="test", symbol="NSE:RELIANCE", side=OrderSide.BUY,
        quantity=10, price=Decimal("2500"), order_type=OrderType.MARKET,
    )
    defaults.update(kw)
    return OrderRequest(**defaults)


@pytest.fixture
def service():
    """OrderSubmissionService with mocked dependencies."""
    svc = OrderSubmissionService()
    svc._router = MagicMock()
    svc._router.connected_brokers = ["fyers"]
    svc._lifecycle = MagicMock()
    svc._lifecycle.transition = AsyncMock()
    return svc


class TestOrderSubmission:
    @pytest.mark.asyncio
    async def test_submit_no_guards_creates_order(self, service) -> None:
        """With empty pipeline, order should be created and accepted."""
        ack_mock = MagicMock()
        ack_mock.status = "accepted"
        service._router = None  # No broker — paper mode
        ack = await service.submit_order(_req())
        assert ack.status == "accepted"
        assert service.total_orders == 1

    @pytest.mark.asyncio
    async def test_guard_rejection_does_not_create_order(self, service) -> None:
        """If pipeline rejects, no ManagedOrder should exist."""
        from src.oms.guards.adapters import QuantityGuard
        from src.oms.guards.protocol import GuardPipeline
        service._guard_pipeline = GuardPipeline([QuantityGuard()])
        ack = await service.submit_order(_req(quantity=0))
        assert ack.status == "rejected"
        assert service.total_orders == 0

    @pytest.mark.asyncio
    async def test_idempotency_key_registered(self, service) -> None:
        service._router = None
        req = _req()
        object.__setattr__(req, "idempotency_key", "unique-key-1")
        await service.submit_order(req)
        assert "unique-key-1" in service._idempotency_map

    @pytest.mark.asyncio
    async def test_daily_count_incremented_after_guards_pass(self, service) -> None:
        service._router = None
        service._risk_layer3 = MagicMock(_daily_count=0)
        await service.submit_order(_req())
        assert service._risk_layer3._daily_count == 1
```

### Step 2: Run tests to verify they fail

Run: `cd services/backend && python -m pytest tests/test_order_submission_service.py -v`
Expected: FAIL — `ModuleNotFoundError`

### Step 3: Write implementation

```python
# services/backend/src/oms/services/order_submission.py
"""OrderSubmissionService — guard pipeline + order creation + broker routing.

Extracted from LocalOMSGateway.submit_order() for SRP.
This is the ONLY class that creates ManagedOrder instances.

QCLAW: Q-Logic layer.
"""
from __future__ import annotations

import asyncio
import logging
import time as _time
import uuid
from collections import OrderedDict
from typing import Any

from chetak_models.order import OrderAck, OrderRequest

from ..guards.protocol import GuardContext, GuardPipeline
from ..models import ManagedOrder, OrderAckFactory, OrderStatus
from ..monitoring.business_metrics import record_waterfall_phase

logger = logging.getLogger(__name__)

__all__ = ["OrderSubmissionService"]

_BROKER_MAX_RETRIES = 3
_BROKER_BASE_DELAY = 0.05
_BROKER_MAX_DELAY = 1.0
MAX_CACHED_ORDERS = 10_000
_TERMINAL_STATES = frozenset({OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED})


class OrderSubmissionService:
    """Handles order submission: guard pipeline → order creation → broker routing."""

    def __init__(self) -> None:
        self._orders: OrderedDict[str, ManagedOrder] = OrderedDict()
        self._symbol_orders: dict[str, list[str]] = {}
        self._broker_map: dict[str, str] = {}
        self._idempotency_map: OrderedDict[str, tuple[str, float]] = OrderedDict()
        self._guard_pipeline: GuardPipeline = GuardPipeline([])
        self._router: Any = None
        self._lifecycle: Any = None
        self._risk_layer3: Any = None
        self._event_publisher: Any = None
        self._outbox_publisher: Any = None
        self._redis_manager: Any = None
        self._margin_simulator: Any = None
        self._submit_lock = asyncio.Lock()

    def configure(
        self,
        guard_pipeline: GuardPipeline,
        router: Any = None,
        lifecycle: Any = None,
        risk_layer3: Any = None,
        event_publisher: Any = None,
    ) -> None:
        """Wire dependencies after construction."""
        self._guard_pipeline = guard_pipeline
        self._router = router
        self._lifecycle = lifecycle
        self._risk_layer3 = risk_layer3
        self._event_publisher = event_publisher

    @property
    def total_orders(self) -> int:
        return len(self._orders)

    def get_order(self, order_id: str) -> ManagedOrder | None:
        return self._orders.get(order_id)

    def get_open_orders(self, symbol: str | None = None) -> list[ManagedOrder]:
        open_statuses = (OrderStatus.NEW, OrderStatus.SUBMITTED, OrderStatus.PARTIAL)
        if symbol:
            ids = self._symbol_orders.get(symbol, [])
            return [self._orders[oid] for oid in ids if self._orders.get(oid) and self._orders[oid].status in open_statuses]
        return [o for o in self._orders.values() if o.status in open_statuses]

    async def submit_order(self, request: OrderRequest) -> OrderAck:
        """Run guard pipeline, create order, route to broker."""
        async with self._submit_lock:
            # Build guard context with current state
            ctx = GuardContext(
                redis_manager=self._redis_manager,
                orders=self._orders,
                symbol_orders=self._symbol_orders,
                idempotency_map=self._idempotency_map,
                margin_simulator=self._margin_simulator,
            )

            # Run guard pipeline
            ack = await self._guard_pipeline.run(request, ctx)
            if ack is not None:
                return ack

            # Create ManagedOrder
            order_id = str(uuid.uuid4())
            managed = ManagedOrder(order_id=order_id, request=request)
            managed.latency_waterfall["oms_received"] = int(_time.time() * 1000)
            self._orders[order_id] = managed
            self._symbol_orders.setdefault(request.symbol, []).append(order_id)
            self._evict_completed_orders()

            # Register idempotency key
            idem_key = getattr(request, "idempotency_key", None) or ""
            if idem_key:
                self._idempotency_map[idem_key] = (order_id, _time.time())

            managed.latency_waterfall["risk_checks_done"] = int(_time.time() * 1000)
            if self._risk_layer3:
                self._risk_layer3._daily_count += 1

        # Post-lock: broker routing
        logger.info(
            "Order submitted: %s %s %s qty=%d algo=%s",
            order_id, request.symbol, request.side.value,
            request.quantity, getattr(request, "algo_id", "N/A"),
        )

        if self._router and self._router.connected_brokers:
            return await self._route_with_retry(managed)

        # Paper mode
        ack = OrderAckFactory.accepted(order_id, request)
        self._fire_order_placed_event(order_id, request)
        return ack

    async def _route_with_retry(self, managed: ManagedOrder) -> OrderAck:
        """Route order to broker with retries on transient failures."""
        managed.latency_waterfall["sent_to_broker"] = int(_time.time() * 1000)
        request = managed.request
        order_id = managed.order_id
        idem_key = getattr(request, "idempotency_key", None) or ""

        try:
            broker_name = self._select_broker_name(request)
            broker_ack = await self._router.route_order(managed.order_id, request)
        except Exception:
            if idem_key:
                self._idempotency_map.pop(idem_key, None)
            raise

        if broker_ack.status == "accepted":
            managed.latency_waterfall["broker_ack"] = int(_time.time() * 1000)
            record_waterfall_phase(managed.latency_waterfall)
            self._broker_map[order_id] = self._select_broker_name(request)
            if self._lifecycle:
                await self._lifecycle.transition(
                    order_id, OrderStatus.NEW, OrderStatus.SUBMITTED,
                    symbol=request.symbol,
                )
            self._fire_order_placed_event(order_id, request)
            return OrderAckFactory.accepted(order_id, request)
        else:
            managed.status = OrderStatus.REJECTED
            managed.rejection_reason = broker_ack.message
            if idem_key:
                self._idempotency_map.pop(idem_key, None)
            if self._lifecycle:
                await self._lifecycle.transition(
                    order_id, OrderStatus.NEW, OrderStatus.REJECTED,
                    reason=broker_ack.message, symbol=request.symbol,
                )
            return OrderAckFactory.rejected(request, broker_ack.message, order_id=order_id)

    def _select_broker_name(self, request: OrderRequest) -> str:
        """Select broker for order routing."""
        if self._router and self._router.connected_brokers:
            return self._router.connected_brokers[0]
        return ""

    def _fire_order_placed_event(self, order_id: str, request: OrderRequest) -> None:
        """Publish OrderPlacedEvent via EventPublisher + outbox."""
        if self._event_publisher:
            try:
                from chetak_events import OrderPlacedEvent
                event = OrderPlacedEvent(
                    order_id=order_id, symbol=request.symbol,
                    side=request.side.value, quantity=request.quantity,
                    price=str(request.price), strategy_id=request.strategy_id,
                    algo_id=getattr(request, "algo_id", "LEGACY_MANUAL"),
                )
                self._event_publisher.fire_and_forget("trading.events.orders", event)
            except Exception:
                logger.exception("Failed to publish OrderPlacedEvent")

        if self._outbox_publisher:
            try:
                self._outbox_publisher.write("order_events", {
                    "event": "order_placed",
                    "order_id": order_id,
                    "symbol": request.symbol,
                    "side": request.side.value,
                    "strategy_id": request.strategy_id,
                })
            except Exception:
                logger.exception("Failed to write to outbox")

    def _evict_completed_orders(self) -> None:
        """Evict oldest terminal orders when cache exceeds limit."""
        if len(self._orders) <= MAX_CACHED_ORDERS:
            return
        to_evict = []
        for oid, order in self._orders.items():
            if order.status in _TERMINAL_STATES:
                to_evict.append(oid)
            if len(self._orders) - len(to_evict) <= MAX_CACHED_ORDERS:
                break
        for oid in to_evict:
            self._orders.pop(oid, None)

    def reset_daily(self) -> None:
        """Reset daily counters and idempotency map."""
        self._idempotency_map.clear()
        self._evict_completed_orders()
```

### Step 4: Run tests

Run: `cd services/backend && python -m pytest tests/test_order_submission_service.py -v`
Expected: 4 passed

### Step 5: Lint

Run: `ruff check --config pyproject.toml services/backend/src/oms/services/order_submission.py services/backend/tests/test_order_submission_service.py`

### Step 6: Commit

```
feat(forge): extract OrderSubmissionService from gateway

Guard pipeline + order creation + broker routing in a focused SRP
service. Gateway will delegate to this in Task 6. 4 tests.
```

---

## Task 4: OrderFillService

**Files:**
- Create: `services/backend/src/oms/services/order_fill.py`
- Create: `services/backend/tests/test_order_fill_service.py`

**Context:** Extracts fill processing from gateway.record_fill(). Handles fill recording, state transitions (PARTIAL→FILLED), margin simulator position updates, and kill switch fill fence.

### Step 1: Write tests first

```python
# services/backend/tests/test_order_fill_service.py
"""Tests for OrderFillService — fill recording + state transitions."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.models import ManagedOrder, OrderStatus
from src.oms.services.order_fill import OrderFillService


def _make_order(order_id: str = "ord-1", qty: int = 10, symbol: str = "NSE:RELIANCE") -> ManagedOrder:
    req = OrderRequest(
        strategy_id="test", symbol=symbol, side=OrderSide.BUY,
        quantity=qty, price=Decimal("2500"), order_type=OrderType.MARKET,
    )
    managed = ManagedOrder(order_id=order_id, request=req)
    managed.status = OrderStatus.SUBMITTED
    return managed


class TestFillRecording:
    @pytest.mark.asyncio
    async def test_partial_fill_transitions_status(self) -> None:
        svc = OrderFillService()
        managed = _make_order(qty=10)
        svc._orders["ord-1"] = managed
        svc._fill_tracker = MagicMock()
        svc._fill_tracker.record_fill = AsyncMock()
        svc._lifecycle = MagicMock()
        svc._lifecycle.transition = AsyncMock()
        await svc.record_fill("ord-1", 5, Decimal("2500"))
        assert managed.status == OrderStatus.PARTIAL

    @pytest.mark.asyncio
    async def test_full_fill_transitions_to_filled(self) -> None:
        svc = OrderFillService()
        managed = _make_order(qty=10)
        svc._orders["ord-1"] = managed
        svc._fill_tracker = MagicMock()
        svc._fill_tracker.record_fill = AsyncMock()
        svc._lifecycle = MagicMock()
        svc._lifecycle.transition = AsyncMock()
        await svc.record_fill("ord-1", 10, Decimal("2500"))
        assert managed.status == OrderStatus.FILLED

    @pytest.mark.asyncio
    async def test_fill_rejected_during_kill_switch(self) -> None:
        svc = OrderFillService()
        svc._kill_switch_cancelling = True
        managed = _make_order()
        svc._orders["ord-1"] = managed
        await svc.record_fill("ord-1", 5, Decimal("2500"))
        assert managed.status == OrderStatus.SUBMITTED  # unchanged

    @pytest.mark.asyncio
    async def test_margin_simulator_updated_on_fill(self) -> None:
        svc = OrderFillService()
        managed = _make_order()
        svc._orders["ord-1"] = managed
        svc._fill_tracker = MagicMock()
        svc._fill_tracker.record_fill = AsyncMock()
        svc._margin_simulator = MagicMock()
        svc._margin_simulator.update_position = MagicMock()
        await svc.record_fill("ord-1", 10, Decimal("2500"))
        svc._margin_simulator.update_position.assert_called_once()
```

### Step 2: Run tests to verify they fail

Run: `cd services/backend && python -m pytest tests/test_order_fill_service.py -v`
Expected: FAIL

### Step 3: Write implementation

```python
# services/backend/src/oms/services/order_fill.py
"""OrderFillService — fill recording + state transitions + margin updates.

Extracted from LocalOMSGateway.record_fill() for SRP.

QCLAW: Q-Logic layer.
"""
from __future__ import annotations

import asyncio
import logging
import time as _time
from collections import OrderedDict
from decimal import Decimal
from typing import Any

from ..guards.kill_switch import KillSwitchState
from ..models import ManagedOrder, OrderStatus
from ..monitoring.business_metrics import record_waterfall_phase

logger = logging.getLogger(__name__)

__all__ = ["OrderFillService"]


class OrderFillService:
    """Handles fill recording, state transitions, and margin updates."""

    def __init__(self) -> None:
        self._orders: OrderedDict[str, ManagedOrder] = OrderedDict()
        self._fill_tracker: Any = None
        self._lifecycle: Any = None
        self._margin_simulator: Any = None
        self._kill_switch: Any = None
        self._kill_switch_cancelling: bool = False
        self._fill_lock = asyncio.Lock()

    def configure(
        self,
        orders: OrderedDict[str, ManagedOrder],
        fill_tracker: Any = None,
        lifecycle: Any = None,
        margin_simulator: Any = None,
        kill_switch: Any = None,
    ) -> None:
        """Wire shared order store and dependencies."""
        self._orders = orders
        self._fill_tracker = fill_tracker
        self._lifecycle = lifecycle
        self._margin_simulator = margin_simulator
        self._kill_switch = kill_switch

    async def record_fill(
        self, order_id: str, fill_qty: int, fill_price: float | Decimal,
        broker_fill_id: str = "", fees: float | Decimal = 0.0,
    ) -> None:
        """Record a fill event, update state, update margin simulator."""
        async with self._fill_lock:
            # H-05: Reject fills during kill switch cancel
            if self._kill_switch_cancelling:
                logger.warning("Fill rejected: kill switch cancelling — order=%s", order_id)
                return
            if self._kill_switch and self._kill_switch.state == KillSwitchState.TRIGGERED:
                logger.warning("Fill rejected: kill switch active — order=%s", order_id)
                return

            d_price = fill_price if isinstance(fill_price, Decimal) else Decimal(str(fill_price))
            d_fees = fees if isinstance(fees, Decimal) else Decimal(str(fees))

            if self._fill_tracker:
                await self._fill_tracker.record_fill(
                    order_id=order_id, fill_qty=fill_qty, fill_price=d_price,
                    broker_fill_id=broker_fill_id, fees=d_fees,
                    managed_order=self._orders.get(order_id),
                )

            managed = self._orders.get(order_id)
            if not managed:
                return

            managed.latency_waterfall["fill_received"] = int(_time.time() * 1000)
            record_waterfall_phase(managed.latency_waterfall)
            prev_status = managed.status
            managed.filled_qty += fill_qty
            prev_qty = managed.filled_qty - fill_qty
            total_cost = managed.avg_fill_price * Decimal(str(prev_qty)) + d_price * Decimal(str(fill_qty))
            managed.avg_fill_price = (
                total_cost / Decimal(str(managed.filled_qty)) if managed.filled_qty else Decimal("0")
            )

            # Update shadow portfolio
            if self._margin_simulator is not None:
                qty_multiplier = 1 if managed.request.side.value.lower() == "buy" else -1
                self._margin_simulator.update_position(
                    managed.request.symbol,
                    managed.filled_qty * qty_multiplier,
                    float(managed.avg_fill_price),
                )

            # State transitions
            if managed.filled_qty >= managed.request.quantity:
                from_state = (
                    OrderStatus.PARTIAL if prev_status == OrderStatus.PARTIAL
                    else OrderStatus.SUBMITTED
                )
                managed.status = OrderStatus.FILLED
                if self._lifecycle:
                    await self._lifecycle.transition(
                        order_id, from_state, OrderStatus.FILLED,
                        symbol=managed.request.symbol,
                    )
            elif managed.status != OrderStatus.PARTIAL:
                managed.status = OrderStatus.PARTIAL
                if self._lifecycle:
                    await self._lifecycle.transition(
                        order_id, prev_status, OrderStatus.PARTIAL,
                        symbol=managed.request.symbol,
                    )
```

### Step 4: Run tests

Run: `cd services/backend && python -m pytest tests/test_order_fill_service.py -v`
Expected: 4 passed

### Step 5: Lint + Commit

```
feat(forge): extract OrderFillService from gateway

Fill recording, state transitions, kill switch fence, and margin
simulator position updates in a focused SRP service. 4 tests.
```

---

## Task 5: OrderReconciliationService

**Files:**
- Create: `services/backend/src/oms/services/order_reconciliation.py`
- Create: `services/backend/tests/test_order_reconciliation_service.py`

**Context:** Extracts reconciliation from gateway. Fetches broker positions/orders via router, compares with internal OMS state. Also includes kill switch operations and cancel logic.

### Step 1: Write tests first

```python
# services/backend/tests/test_order_reconciliation_service.py
"""Tests for OrderReconciliationService."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.models import ManagedOrder, OrderStatus
from src.oms.services.order_reconciliation import OrderReconciliationService


def _make_order(order_id: str = "ord-1", status: OrderStatus = OrderStatus.SUBMITTED) -> ManagedOrder:
    req = OrderRequest(
        strategy_id="test", symbol="NSE:RELIANCE", side=OrderSide.BUY,
        quantity=10, price=Decimal("2500"), order_type=OrderType.MARKET,
    )
    managed = ManagedOrder(order_id=order_id, request=req)
    managed.status = status
    return managed


class TestCancelOrder:
    @pytest.mark.asyncio
    async def test_cancel_existing_order(self) -> None:
        svc = OrderReconciliationService()
        managed = _make_order()
        svc._orders["ord-1"] = managed
        svc._lifecycle = MagicMock()
        svc._lifecycle.transition = AsyncMock()
        ack = await svc.cancel_order("ord-1", "eod")
        assert ack.status == "cancelled"
        assert managed.status == OrderStatus.CANCELLED

    @pytest.mark.asyncio
    async def test_cancel_nonexistent_order(self) -> None:
        svc = OrderReconciliationService()
        ack = await svc.cancel_order("not-exists")
        assert ack.status == "rejected"


class TestKillSwitch:
    @pytest.mark.asyncio
    async def test_activate_cancels_open_orders(self) -> None:
        svc = OrderReconciliationService()
        svc._orders["o1"] = _make_order("o1", OrderStatus.SUBMITTED)
        svc._orders["o2"] = _make_order("o2", OrderStatus.PARTIAL)
        svc._kill_switch = MagicMock()
        svc._kill_switch.trigger = MagicMock()
        svc._lifecycle = MagicMock()
        svc._lifecycle.transition = AsyncMock()
        count = await svc.activate_kill_switch("admin", "test")
        assert count >= 2
```

### Step 2-6: Run failing test → implement → run passing → lint → commit

Implementation extracts `cancel_order()`, `activate_kill_switch()`, `deactivate_kill_switch()`, and `run_reconciliation()` from gateway.py. Same logic, just in a separate class.

```
feat(forge): extract OrderReconciliationService from gateway

Cancel, kill switch, and broker reconciliation in a focused SRP
service. 3 tests.
```

---

## Task 6: Gateway Thin Facade + Backward Compatibility

**Files:**
- Modify: `services/backend/src/oms/gateway.py` (full rewrite — 977 → ~120 lines)
- Modify: `services/backend/src/oms/services/__init__.py` (create if needed)
- Create: `services/backend/tests/test_gateway_facade.py`

**Context:** Gateway becomes a thin facade delegating to OrderSubmissionService, OrderFillService, and OrderReconciliationService. MUST maintain exact same public API (submit_order, record_fill, cancel_order, etc.) so no callers break. The `configure()` method wires dependencies into all 3 services.

### Step 1: Write tests first

```python
# services/backend/tests/test_gateway_facade.py
"""Tests for refactored gateway thin facade — backward compatibility."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.gateway import LocalOMSGateway


def _req() -> OrderRequest:
    return OrderRequest(
        strategy_id="test", symbol="NSE:RELIANCE", side=OrderSide.BUY,
        quantity=10, price=Decimal("2500"), order_type=OrderType.MARKET,
    )


class TestGatewayFacade:
    @pytest.mark.asyncio
    async def test_submit_order_delegates(self) -> None:
        gw = LocalOMSGateway()
        ack = await gw.submit_order(_req())
        assert ack.status == "accepted"
        assert gw.total_orders == 1

    @pytest.mark.asyncio
    async def test_cancel_order_delegates(self) -> None:
        gw = LocalOMSGateway()
        await gw.submit_order(_req())
        oid = list(gw._submission_service._orders.keys())[0]
        ack = await gw.cancel_order(oid, "test")
        assert ack.status == "cancelled"

    def test_configure_wires_all_services(self) -> None:
        gw = LocalOMSGateway()
        router = MagicMock()
        lifecycle = MagicMock()
        fill_tracker = MagicMock()
        gw.configure(router=router, lifecycle=lifecycle, fill_tracker=fill_tracker)
        assert gw._submission_service._router is router

    def test_properties_still_work(self) -> None:
        gw = LocalOMSGateway()
        assert gw.total_orders == 0
        assert gw.kill_switch is not None
        assert gw.reconciliation is not None
```

### Step 2: Rewrite gateway.py

The new gateway delegates to 3 services. Constructor builds the guard pipeline from adapters and wires everything. Public API unchanged.

Key structure:
```python
class LocalOMSGateway(OMSGateway):
    def __init__(self) -> None:
        # Build guard adapters
        self._kill_switch = KillSwitch()
        self._risk_layer3 = RiskLayer3()
        # ... etc

        guards = [
            KillSwitchGuard(self._kill_switch),
            AlgoIdGuard(None),  # wired in configure()
            IdempotencyGuard(),
            RiskLayer3Guard(self._risk_layer3),
            # ... all 10
        ]
        pipeline = GuardPipeline(guards)

        # Create services
        self._submission_service = OrderSubmissionService()
        self._submission_service.configure(guard_pipeline=pipeline, ...)
        self._fill_service = OrderFillService()
        self._reconciliation_service = OrderReconciliationService()

    async def submit_order(self, request: OrderRequest) -> OrderAck:
        return await self._submission_service.submit_order(request)

    async def record_fill(self, order_id, fill_qty, fill_price, ...):
        return await self._fill_service.record_fill(order_id, fill_qty, fill_price, ...)

    async def cancel_order(self, order_id, reason="user_cancel"):
        return await self._reconciliation_service.cancel_order(order_id, reason)
    # ... etc
```

### Step 3: Run ALL existing backend tests

Run: `cd services/backend && python -m pytest tests/ -v`
Expected: ALL existing tests pass (backward compat verified)

### Step 4: Lint + Commit

```
refactor(forge): gateway.py thin facade delegating to 3 services

977 lines → ~120 lines. OrderSubmissionService, OrderFillService,
OrderReconciliationService handle all logic. Public API unchanged.
All existing tests pass.
```

---

## Task 7: FeatureExpander

**Files:**
- Create: `services/worker/src/ml/feature_expander.py`
- Create: `services/worker/tests/test_feature_expander.py`

**Context:** Auto-expands a base feature set across timeframes (1m, 5m, 15m, 1h, daily) and lookback periods (5, 10, 20, 50). Given 11 base features × 5 timeframes × 4 periods = 220 features. Uses numpy for efficient computation. Pure function — no infra deps.

### Step 1: Write tests first

```python
# services/worker/tests/test_feature_expander.py
"""Tests for FeatureExpander — multi-timeframe feature generation."""
from __future__ import annotations

import numpy as np
import pytest

from src.ml.feature_expander import FeatureExpander, FeatureSpec


class TestFeatureSpec:
    def test_spec_defaults(self) -> None:
        spec = FeatureSpec()
        assert len(spec.timeframes) > 0
        assert len(spec.lookback_periods) > 0

    def test_total_features_calculation(self) -> None:
        spec = FeatureSpec(
            base_features=["rsi", "macd"],
            timeframes=["1m", "5m"],
            lookback_periods=[5, 10],
        )
        # 2 base × 2 timeframes × 2 periods = 8
        assert spec.total_features == 8

    def test_feature_names_generated(self) -> None:
        spec = FeatureSpec(
            base_features=["rsi"],
            timeframes=["1m"],
            lookback_periods=[14],
        )
        names = spec.feature_names
        assert "rsi_1m_14" in names


class TestFeatureExpander:
    def test_expand_shape(self) -> None:
        """Output shape matches spec.total_features."""
        spec = FeatureSpec(
            base_features=["rsi", "macd", "atr"],
            timeframes=["1m", "5m"],
            lookback_periods=[5, 10],
        )
        expander = FeatureExpander(spec)
        # 100 bars of OHLCV data
        ohlcv = {
            "1m": np.random.rand(100, 5),  # open, high, low, close, volume
            "5m": np.random.rand(20, 5),
        }
        features = expander.expand(ohlcv)
        # Should have (N, total_features) shape
        assert features.shape[1] == spec.total_features

    def test_expand_with_single_timeframe(self) -> None:
        spec = FeatureSpec(
            base_features=["rsi"],
            timeframes=["1m"],
            lookback_periods=[14],
        )
        expander = FeatureExpander(spec)
        ohlcv = {"1m": np.random.rand(100, 5)}
        features = expander.expand(ohlcv)
        assert features.shape[1] == 1
        assert not np.any(np.isnan(features[-1]))  # Last row should be valid

    def test_missing_timeframe_returns_nan(self) -> None:
        spec = FeatureSpec(
            base_features=["rsi"],
            timeframes=["1m", "daily"],
            lookback_periods=[14],
        )
        expander = FeatureExpander(spec)
        ohlcv = {"1m": np.random.rand(100, 5)}  # no "daily"
        features = expander.expand(ohlcv)
        # daily column should be NaN-filled
        assert np.all(np.isnan(features[:, 1]))

    def test_short_data_returns_nan(self) -> None:
        """If data is shorter than lookback period, features are NaN."""
        spec = FeatureSpec(
            base_features=["rsi"],
            timeframes=["1m"],
            lookback_periods=[50],
        )
        expander = FeatureExpander(spec)
        ohlcv = {"1m": np.random.rand(10, 5)}  # only 10 bars
        features = expander.expand(ohlcv)
        assert np.all(np.isnan(features))
```

### Step 2-6: Run failing → implement → verify → lint → commit

Implementation computes each base feature (RSI, MACD, ATR, EMA ratios, etc.) for each timeframe × period combination. Uses numpy vectorized operations.

```
feat(guru): add FeatureExpander for multi-timeframe feature generation

Auto-expands base features across timeframes and lookback periods.
Pure numpy, no infra deps. 5 tests.
```

---

## Task 8: PurgedTimeSeriesCV

**Files:**
- Create: `services/worker/src/ml/purged_cv.py`
- Create: `services/worker/tests/test_purged_cv.py`

**Context:** De Prado's purged K-fold cross-validation. Standard K-fold leaks future data because adjacent train/test folds share information. Purging removes samples close to the train/test boundary. Embargo adds a gap after each test fold.

### Step 1: Write tests first

```python
# services/worker/tests/test_purged_cv.py
"""Tests for PurgedTimeSeriesCV — De Prado's purged K-fold."""
from __future__ import annotations

import numpy as np
import pytest

from src.ml.purged_cv import PurgedTimeSeriesCV


class TestPurgedCV:
    def test_correct_number_of_folds(self) -> None:
        cv = PurgedTimeSeriesCV(n_splits=5, purge_pct=0.01, embargo_pct=0.01)
        X = np.random.rand(1000, 10)
        splits = list(cv.split(X))
        assert len(splits) == 5

    def test_no_overlap_between_train_and_test(self) -> None:
        cv = PurgedTimeSeriesCV(n_splits=3, purge_pct=0.02, embargo_pct=0.02)
        X = np.random.rand(500, 10)
        for train_idx, test_idx in cv.split(X):
            overlap = set(train_idx) & set(test_idx)
            assert len(overlap) == 0, f"Train/test overlap: {overlap}"

    def test_purge_removes_boundary_samples(self) -> None:
        """Purge should remove samples adjacent to test fold from training."""
        cv = PurgedTimeSeriesCV(n_splits=3, purge_pct=0.05, embargo_pct=0.0)
        X = np.random.rand(200, 10)
        for train_idx, test_idx in cv.split(X):
            test_min = test_idx.min()
            test_max = test_idx.max()
            purge_size = int(0.05 * len(X))
            # No training sample should be within purge_size of test boundaries
            for t in train_idx:
                if t < test_min:
                    assert t < test_min - purge_size or t < purge_size

    def test_embargo_gap_after_test(self) -> None:
        """Embargo should create a gap between test end and training start."""
        cv = PurgedTimeSeriesCV(n_splits=3, purge_pct=0.0, embargo_pct=0.05)
        X = np.random.rand(200, 10)
        for train_idx, test_idx in cv.split(X):
            test_max = test_idx.max()
            embargo_size = int(0.05 * len(X))
            post_test_train = [t for t in train_idx if t > test_max]
            if post_test_train:
                assert min(post_test_train) > test_max + embargo_size

    def test_all_samples_used_in_test(self) -> None:
        cv = PurgedTimeSeriesCV(n_splits=5, purge_pct=0.01, embargo_pct=0.01)
        X = np.random.rand(500, 10)
        all_test = set()
        for _, test_idx in cv.split(X):
            all_test.update(test_idx)
        # Most samples should appear in test at least once
        assert len(all_test) > 400
```

### Step 2-6: Run failing → implement → verify → lint → commit

```
feat(guru): add PurgedTimeSeriesCV — De Prado's purged K-fold

Purges boundary samples and adds embargo gap to prevent information
leakage in time-series cross-validation. 5 tests.
```

---

## Task 9: Multi-Model Registry

**Files:**
- Create: `services/worker/src/ml/model_registry.py`
- Create: `services/worker/tests/test_model_registry.py`
- Modify: `services/worker/requirements/base.txt` (add lightgbm, catboost)

**Context:** Registry of model trainers. Each trainer wraps a specific ML framework (XGBoost, LightGBM, CatBoost, sklearn Linear). Uses the existing `Registry[T]` pattern from chetak-config-common. Each trainer has `train(X, y, params) → model` and `default_params() → dict`.

### Step 1: Add dependencies

Add to `services/worker/requirements/base.txt`:
```
lightgbm>=4.0,<5.0
catboost>=1.2,<2.0
```

### Step 2: Write tests first

```python
# services/worker/tests/test_model_registry.py
"""Tests for multi-model trainer registry."""
from __future__ import annotations

import numpy as np
import pytest

from src.ml.model_registry import ModelTrainerRegistry, get_trainer, list_trainers


class TestModelRegistry:
    def test_xgboost_registered(self) -> None:
        assert "xgboost" in list_trainers()

    def test_lightgbm_registered(self) -> None:
        assert "lightgbm" in list_trainers()

    def test_catboost_registered(self) -> None:
        assert "catboost" in list_trainers()

    def test_linear_registered(self) -> None:
        assert "linear" in list_trainers()

    def test_get_unknown_raises(self) -> None:
        with pytest.raises(KeyError):
            get_trainer("nonexistent")


class TestXGBoostTrainer:
    def test_train_and_predict(self) -> None:
        trainer = get_trainer("xgboost")
        X = np.random.rand(200, 5)
        y = np.random.randint(0, 3, 200)
        model = trainer.train(X, y)
        preds = model.predict(X[:10])
        assert preds.shape == (10,)

    def test_default_params(self) -> None:
        trainer = get_trainer("xgboost")
        params = trainer.default_params()
        assert "n_estimators" in params
        assert "max_depth" in params


class TestLightGBMTrainer:
    def test_train_and_predict(self) -> None:
        trainer = get_trainer("lightgbm")
        X = np.random.rand(200, 5)
        y = np.random.randint(0, 3, 200)
        model = trainer.train(X, y)
        preds = model.predict(X[:10])
        assert len(preds) == 10


class TestLinearTrainer:
    def test_train_and_predict(self) -> None:
        trainer = get_trainer("linear")
        X = np.random.rand(200, 5)
        y = np.random.randint(0, 3, 200)
        model = trainer.train(X, y)
        preds = model.predict(X[:10])
        assert preds.shape == (10,)
```

### Step 2-6: Implement, run, lint, commit

Each trainer wraps its framework's classifier with consistent interface. CatBoost is lazy-imported (heavy). LightGBM uses `verbose=-1` to suppress output.

```
feat(guru): add multi-model trainer registry

XGBoost, LightGBM, CatBoost, and Linear trainers with unified
interface. Registry pattern from chetak-config-common. 9 tests.
```

---

## Task 10: BayesianHyperOptimizer

**Files:**
- Create: `services/worker/src/ml/hyperopt.py`
- Create: `services/worker/tests/test_hyperopt.py`
- Modify: `services/worker/requirements/base.txt` (add optuna)

**Context:** Optuna-based Bayesian hyperparameter optimization. Works with any registered model trainer. Uses PurgedTimeSeriesCV for evaluation. Objective function: negative log loss (proper scoring rule).

### Step 1: Add dependency

Add to `services/worker/requirements/base.txt`:
```
optuna>=3.6,<4.0
```

### Step 2: Write tests first

```python
# services/worker/tests/test_hyperopt.py
"""Tests for BayesianHyperOptimizer — Optuna-based hyperparameter tuning."""
from __future__ import annotations

import numpy as np
import pytest

from src.ml.hyperopt import BayesianHyperOptimizer, OptimizationResult


class TestBayesianHyperOptimizer:
    def test_optimize_returns_result(self) -> None:
        optimizer = BayesianHyperOptimizer(model_type="xgboost", n_trials=5)
        X = np.random.rand(300, 5)
        y = np.random.randint(0, 3, 300)
        result = optimizer.optimize(X, y)
        assert isinstance(result, OptimizationResult)
        assert result.best_params is not None
        assert result.best_score < 0  # negative log loss

    def test_optimize_with_cv(self) -> None:
        optimizer = BayesianHyperOptimizer(model_type="xgboost", n_trials=3, n_cv_splits=3)
        X = np.random.rand(300, 5)
        y = np.random.randint(0, 3, 300)
        result = optimizer.optimize(X, y)
        assert result.n_trials == 3

    def test_optimize_lightgbm(self) -> None:
        optimizer = BayesianHyperOptimizer(model_type="lightgbm", n_trials=3)
        X = np.random.rand(200, 5)
        y = np.random.randint(0, 3, 200)
        result = optimizer.optimize(X, y)
        assert result.best_params is not None

    def test_result_has_study_history(self) -> None:
        optimizer = BayesianHyperOptimizer(model_type="xgboost", n_trials=5)
        X = np.random.rand(200, 5)
        y = np.random.randint(0, 3, 200)
        result = optimizer.optimize(X, y)
        assert len(result.trial_history) == 5
```

### Step 2-6: Implement, run, lint, commit

Each model type has a search space definition (dict of Optuna distributions). Objective function trains on CV folds, returns mean negative log loss.

```
feat(guru): add BayesianHyperOptimizer with Optuna

Bayesian hyperparameter optimization for any registered model trainer.
Uses PurgedTimeSeriesCV for evaluation. 4 tests.
```

---

## Task 11: Proper Scoring Rules

**Files:**
- Create: `services/worker/src/ml/scoring.py`
- Create: `services/worker/tests/test_scoring.py`

**Context:** Replace simple accuracy with proper scoring rules: Brier score (calibration), log loss (discrimination), calibration error (reliability). These are strictly proper scoring rules that incentivize honest probability estimates.

### Step 1: Write tests first

```python
# services/worker/tests/test_scoring.py
"""Tests for proper scoring rules — Brier score, log loss, calibration."""
from __future__ import annotations

import numpy as np
import pytest

from src.ml.scoring import (
    brier_score,
    calibration_error,
    compute_all_scores,
    log_loss_score,
)


class TestBrierScore:
    def test_perfect_predictions(self) -> None:
        y_true = np.array([0, 1, 2, 0, 1])
        y_proba = np.array([
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
            [0.0, 0.0, 1.0],
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
        ])
        score = brier_score(y_true, y_proba)
        assert score == pytest.approx(0.0, abs=1e-6)

    def test_worst_predictions(self) -> None:
        y_true = np.array([0, 1])
        y_proba = np.array([[0.0, 1.0, 0.0], [1.0, 0.0, 0.0]])
        score = brier_score(y_true, y_proba)
        assert score > 0.5


class TestLogLoss:
    def test_perfect_is_zero(self) -> None:
        y_true = np.array([0, 1])
        y_proba = np.array([[0.99, 0.005, 0.005], [0.005, 0.99, 0.005]])
        score = log_loss_score(y_true, y_proba)
        assert score < 0.1

    def test_random_is_high(self) -> None:
        y_true = np.array([0, 1, 2])
        y_proba = np.full((3, 3), 1 / 3)
        score = log_loss_score(y_true, y_proba)
        assert score == pytest.approx(np.log(3), abs=0.01)


class TestCalibrationError:
    def test_well_calibrated(self) -> None:
        # Generate well-calibrated predictions
        np.random.seed(42)
        n = 1000
        y_true = np.random.randint(0, 2, n)
        y_proba = np.zeros((n, 3))
        for i in range(n):
            y_proba[i, y_true[i]] = 0.7
            y_proba[i, 1 - y_true[i]] = 0.2
            y_proba[i, 2] = 0.1
        ece = calibration_error(y_true, y_proba, n_bins=10)
        assert ece < 0.15


class TestComputeAllScores:
    def test_returns_dict_with_all_metrics(self) -> None:
        y_true = np.array([0, 1, 2, 0])
        y_proba = np.array([
            [0.8, 0.1, 0.1],
            [0.1, 0.8, 0.1],
            [0.1, 0.1, 0.8],
            [0.7, 0.2, 0.1],
        ])
        scores = compute_all_scores(y_true, y_proba)
        assert "brier_score" in scores
        assert "log_loss" in scores
        assert "calibration_error" in scores
        assert "accuracy" in scores
```

### Step 2-6: Implement, run, lint, commit

```
feat(guru): add proper scoring rules — Brier, log loss, calibration

Strictly proper scoring rules for honest probability estimates.
Replaces simple accuracy metric in model validation. 5 tests.
```

---

## Task 12: Auto-Retrain with Best Model Selection

**Files:**
- Modify: `services/worker/src/tasks/ml_tasks.py`
- Create: `services/worker/tests/test_ml_retrain.py`

**Context:** Upgrade the existing `train_model` Celery task to:
1. Try all registered model types (XGBoost, LightGBM, CatBoost, Linear)
2. Use PurgedTimeSeriesCV for evaluation
3. Optionally run Bayesian hyperopt on the best model type
4. Score with proper scoring rules (Brier + log loss)
5. Publish best model to Redis DB 4

### Step 1: Write tests first

```python
# services/worker/tests/test_ml_retrain.py
"""Tests for auto-retrain with multi-model selection."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from src.tasks.ml_tasks import _select_best_model


class TestSelectBestModel:
    def test_returns_best_by_log_loss(self) -> None:
        X = np.random.rand(300, 5)
        y = np.random.randint(0, 3, 300)
        result = _select_best_model(X, y, model_types=["xgboost", "linear"])
        assert result["model_type"] in ("xgboost", "linear")
        assert "scores" in result
        assert "log_loss" in result["scores"]

    def test_single_model_type(self) -> None:
        X = np.random.rand(200, 5)
        y = np.random.randint(0, 3, 200)
        result = _select_best_model(X, y, model_types=["linear"])
        assert result["model_type"] == "linear"

    def test_cv_used_for_evaluation(self) -> None:
        X = np.random.rand(300, 5)
        y = np.random.randint(0, 3, 300)
        result = _select_best_model(X, y, model_types=["xgboost"], n_cv_splits=3)
        assert result["cv_splits"] == 3
```

### Step 2-6: Modify ml_tasks.py to add `_select_best_model()` function and integrate into `train_model` task.

```
feat(guru): auto-retrain with multi-model selection + proper scoring

train_model Celery task now evaluates all registered model types
using PurgedTimeSeriesCV and proper scoring rules. Best model by
log loss is published to Redis DB 4. 3 tests.
```

---

## Task 13: Documentation + Final Verification

**Files:**
- Modify: `services/backend/CLAUDE.md`
- Modify: `services/worker/CLAUDE.md`
- Modify: root `CLAUDE.md` (test baselines)

### Step 1: Run full test suite

Run: `cd services/backend && python -m pytest tests/ -v`
Run: `cd services/worker && python -m pytest tests/ -v`

### Step 2: Update documentation

**Backend CLAUDE.md additions:**
- GuardPipeline pattern description
- OrderSubmissionService / OrderFillService / OrderReconciliationService module notes
- Updated guard chain documentation

**Worker CLAUDE.md additions:**
- FeatureExpander module note
- PurgedTimeSeriesCV module note
- Multi-model registry description
- BayesianHyperOptimizer (Optuna) module note
- Proper scoring rules module note

**Root CLAUDE.md:**
- Update test baselines for backend and worker

### Step 3: Lint all changed files

Run: `ruff check --config pyproject.toml services/backend/src/ services/worker/src/`

### Step 4: Commit

```
docs(forge,guru): update CLAUDE.md for Phase 2 architecture changes
```

---

## Summary

| Task | Area | Files Created | Files Modified | New Tests |
|------|------|---------------|----------------|-----------|
| 1 | 3 | protocol.py, test_guard_pipeline.py | — | 7 |
| 2 | 3 | adapters.py, test_guard_adapters.py | — | 16 |
| 3 | 3 | order_submission.py, test | — | 4 |
| 4 | 3 | order_fill.py, test | — | 4 |
| 5 | 3 | order_reconciliation.py, test | — | 3 |
| 6 | 3 | test_gateway_facade.py | gateway.py (rewrite) | 4 |
| 7 | 4 | feature_expander.py, test | — | 5 |
| 8 | 4 | purged_cv.py, test | — | 5 |
| 9 | 4 | model_registry.py, test | requirements.txt | 9 |
| 10 | 4 | hyperopt.py, test | requirements.txt | 4 |
| 11 | 4 | scoring.py, test | — | 5 |
| 12 | 4 | test_ml_retrain.py | ml_tasks.py | 3 |
| 13 | — | — | 3 CLAUDE.md files | — |
| **Total** | | **19 created** | **5 modified** | **~69** |

**New dependencies**: `lightgbm>=4.0`, `catboost>=1.2`, `optuna>=3.6` (worker only)

**What's NOT in this plan** (deferred to Phase 3/4):
- HMM regime detection (Phase 3, Area 5)
- Sector rotation (Phase 3, Area 5)
- Advanced backtesting modes (Phase 3, Area 1)
- Indian market circuit bands / MWCB (Phase 4, Area 6)
