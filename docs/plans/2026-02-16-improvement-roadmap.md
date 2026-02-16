# Chetak Platform Improvement Roadmap — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Improve code quality (DI, encapsulation, DRY, SRP) and add CI/CD infrastructure, following the "Fix Foundation First" approach.

**Architecture:** Six phases — P0 fixes (DI + encapsulation), P1 quick wins (json_col, OrderAckFactory, Protocols, guard extraction, import hoisting), CI/CD pipeline, P2 shared utilities (retry, generic registry), observability, and load testing.

**Tech Stack:** Python 3.12+, FastAPI, asyncpg, pytest, GitHub Actions, ruff, mypy

---

## Task 1: Fix `deps.py` Return Types to ABCs (P0)

**Files:**
- Modify: `services/backend/src/api/deps.py`

**Step 1: Write the failing test**

Create test that verifies the dependency functions return ABC types, not concrete Pg types:

```python
# services/backend/tests/test_deps_return_types.py
"""Verify DI layer returns ABC types, not concrete Pg implementations."""
from __future__ import annotations

import inspect
from typing import get_type_hints

from src.api import deps
from src.repositories import base as repo_base


def test_all_repo_factories_return_abc_types():
    """Every get_*_repo function must have a return type that is an ABC from base.py."""
    abc_classes = {
        name: cls for name, cls in inspect.getmembers(repo_base, inspect.isclass)
        if hasattr(cls, "__abstractmethods__")
    }
    abc_names = set(abc_classes.keys())

    factory_funcs = [
        name for name in dir(deps)
        if name.startswith("get_") and name.endswith("_repo") and callable(getattr(deps, name))
    ]

    for func_name in factory_funcs:
        func = getattr(deps, func_name)
        hints = get_type_hints(func)
        return_type = hints.get("return")
        assert return_type is not None, f"{func_name} has no return type annotation"
        assert return_type.__name__ in abc_names, (
            f"{func_name} returns {return_type.__name__}, expected an ABC from repositories.base"
        )
```

**Step 2: Run test to verify it fails**

Run: `cd services/backend && python -m pytest tests/test_deps_return_types.py -v`
Expected: FAIL — current return types are `PgOrderRepository` etc.

**Step 3: Refactor `deps.py` to return ABC types**

Replace the module with:

```python
"""FastAPI dependency injection for repository instances.

Endpoints use ``Depends(get_order_repo)`` etc. to obtain repository
objects backed by the application's asyncpg pool.  When the pool is
unavailable (tests, degraded mode) the dependencies raise HTTP 503.
"""
from __future__ import annotations

from fastapi import HTTPException, Request, status

from ..repositories.base import (
    BacktestResultRepository,
    FillRepository,
    MarginSnapshotRepository,
    MonteCarloResultRepository,
    OrderRepository,
    PaperTradingSessionRepository,
    PerformanceReportRepository,
    RiskSnapshotRepository,
    StrategyRepository,
    TradeLogRepository,
    UserRepository,
    WalkForwardResultRepository,
)

_SERVICE_UNAVAILABLE = HTTPException(
    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
    detail="Database not available",
)


def _pool(request: Request):
    """Resolve the asyncpg pool from the application-level Database singleton."""
    from .. import main as main_module
    pool_db = getattr(main_module, "db", None)
    if pool_db is None or pool_db._pool is None:
        raise _SERVICE_UNAVAILABLE
    return pool_db.pool


# ── Repository factories (one per domain) ────────────────────────────

def get_order_repo(request: Request) -> OrderRepository:
    from ..repositories.postgres import PgOrderRepository
    return PgOrderRepository(_pool(request))


def get_strategy_repo(request: Request) -> StrategyRepository:
    from ..repositories.postgres import PgStrategyRepository
    return PgStrategyRepository(_pool(request))


def get_user_repo(request: Request) -> UserRepository:
    from ..repositories.postgres import PgUserRepository
    return PgUserRepository(_pool(request))


def get_backtest_repo(request: Request) -> BacktestResultRepository:
    from ..repositories.postgres import PgBacktestResultRepository
    return PgBacktestResultRepository(_pool(request))


def get_walk_forward_repo(request: Request) -> WalkForwardResultRepository:
    from ..repositories.postgres import PgWalkForwardResultRepository
    return PgWalkForwardResultRepository(_pool(request))


def get_paper_trading_repo(request: Request) -> PaperTradingSessionRepository:
    from ..repositories.postgres import PgPaperTradingSessionRepository
    return PgPaperTradingSessionRepository(_pool(request))


def get_monte_carlo_repo(request: Request) -> MonteCarloResultRepository:
    from ..repositories.postgres import PgMonteCarloResultRepository
    return PgMonteCarloResultRepository(_pool(request))


def get_risk_snapshot_repo(request: Request) -> RiskSnapshotRepository:
    from ..repositories.postgres import PgRiskSnapshotRepository
    return PgRiskSnapshotRepository(_pool(request))


def get_performance_report_repo(request: Request) -> PerformanceReportRepository:
    from ..repositories.postgres import PgPerformanceReportRepository
    return PgPerformanceReportRepository(_pool(request))


def get_trade_log_repo(request: Request) -> TradeLogRepository:
    from ..repositories.postgres import PgTradeLogRepository
    return PgTradeLogRepository(_pool(request))


def get_margin_snapshot_repo(request: Request) -> MarginSnapshotRepository:
    from ..repositories.postgres import PgMarginSnapshotRepository
    return PgMarginSnapshotRepository(_pool(request))


def get_fill_repo(request: Request) -> FillRepository:
    from ..repositories.postgres import PgFillRepository
    return PgFillRepository(_pool(request))


def get_db_pool(request: Request):
    """Return the raw asyncpg pool for direct queries (e.g. journal)."""
    return _pool(request)


def get_redis(request: Request):
    """Return the Redis client from app state (for CQRS read models)."""
    redis_client = getattr(request.app.state, "redis_client", None)
    if redis_client is None:
        raise _SERVICE_UNAVAILABLE
    return redis_client


def get_db_engine(request: Request):
    """Return the SQLAlchemy AsyncEngine from app state (for CQRS queries)."""
    engine = getattr(request.app.state, "db_engine", None)
    if engine is None:
        raise _SERVICE_UNAVAILABLE
    return engine
```

**Step 4: Run test to verify it passes**

Run: `cd services/backend && python -m pytest tests/test_deps_return_types.py -v`
Expected: PASS

**Step 5: Run full test suite to verify no regressions**

Run: `cd services/backend && python -m pytest tests/ -v --ignore=tests/integration`
Expected: All existing tests PASS

**Step 6: Commit**

```bash
git add services/backend/src/api/deps.py services/backend/tests/test_deps_return_types.py
git commit -m "refactor(deps): return ABC types from DI factories, not concrete Pg classes"
```

---

## Task 2: Add Public API on `OrderRouter` (P0)

**Files:**
- Modify: `services/backend/src/oms/order_router.py`
- Modify: `services/backend/src/oms/gateway.py`

**Step 1: Write the failing test**

```python
# services/backend/tests/test_order_router_api.py
"""Tests for OrderRouter public API methods."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock

from src.oms.order_router import OrderRouter


@pytest.fixture()
def router():
    r = OrderRouter()
    # Wire a mock adapter
    mock_adapter = AsyncMock()
    mock_adapter.get_positions = AsyncMock(return_value=[])
    mock_adapter.get_order_status = AsyncMock(return_value="filled")
    r._adapters["test_broker"] = mock_adapter
    r._health["test_broker"] = MagicMock(is_connected=True)
    return r


class TestOrderRouterPublicAPI:
    async def test_get_broker_positions_known(self, router):
        result = await router.get_broker_positions("test_broker")
        assert result == []
        router._adapters["test_broker"].get_positions.assert_awaited_once()

    async def test_get_broker_positions_unknown(self, router):
        result = await router.get_broker_positions("unknown")
        assert result == []

    async def test_get_broker_order_status_known(self, router):
        result = await router.get_broker_order_status("test_broker", "BO-123")
        assert result == "filled"
        router._adapters["test_broker"].get_order_status.assert_awaited_once_with("BO-123")

    async def test_get_broker_order_status_unknown(self, router):
        result = await router.get_broker_order_status("unknown", "BO-123")
        assert result is None
```

**Step 2: Run test to verify it fails**

Run: `cd services/backend && python -m pytest tests/test_order_router_api.py -v`
Expected: FAIL — `OrderRouter` has no `get_broker_positions` or `get_broker_order_status`

**Step 3: Add public methods to `OrderRouter`**

Add to `services/backend/src/oms/order_router.py`, after the `all_health` method (~line 251):

```python
    async def get_broker_positions(self, broker_name: str) -> list:
        """Fetch positions from a specific broker adapter."""
        adapter = self._adapters.get(broker_name)
        if not adapter:
            return []
        try:
            return await adapter.get_positions()
        except Exception:
            logger.exception("Failed to fetch positions from %s", broker_name)
            return []

    async def get_broker_order_status(self, broker_name: str, broker_order_id: str) -> str | None:
        """Fetch order status from a specific broker adapter."""
        adapter = self._adapters.get(broker_name)
        if not adapter:
            return None
        try:
            return await adapter.get_order_status(broker_order_id)
        except Exception:
            logger.exception("Failed to fetch order status from %s", broker_name)
            return None
```

**Step 4: Run test to verify it passes**

Run: `cd services/backend && python -m pytest tests/test_order_router_api.py -v`
Expected: PASS

**Step 5: Update `gateway.py` to use new public methods**

In `services/backend/src/oms/gateway.py`, replace `run_reconciliation` method's private access pattern.

Replace lines 374-405 (the `for broker_name` loop body accessing `self._router._adapters.get(broker_name)`):

```python
            for broker_name in self._router.connected_brokers:
                try:
                    positions = await self._router.get_broker_positions(broker_name)
                    broker_positions[broker_name] = [
                        {"symbol": p.symbol, "quantity": p.quantity,
                         "avg_price": p.avg_price, "pnl": p.pnl}
                        for p in positions
                    ]
                except Exception:
                    logger.exception("Failed to fetch positions from %s", broker_name)

                try:
                    orders_for_broker = [
                        (oid, self._orders[oid])
                        for oid, bn in self._broker_map.items()
                        if bn == broker_name and oid in self._orders
                    ]
                    broker_order_list = []
                    for oid, managed in orders_for_broker:
                        if managed.broker_order_id:
                            status = await self._router.get_broker_order_status(
                                broker_name, managed.broker_order_id
                            )
                            broker_order_list.append({
                                "broker_order_id": managed.broker_order_id,
                                "status": status,
                                "symbol": managed.request.symbol,
                            })
                    broker_orders[broker_name] = broker_order_list
                except Exception:
                    logger.exception("Failed to fetch orders from %s", broker_name)
```

**Step 6: Run full test suite**

Run: `cd services/backend && python -m pytest tests/ -v --ignore=tests/integration`
Expected: All PASS

**Step 7: Commit**

```bash
git add services/backend/src/oms/order_router.py services/backend/src/oms/gateway.py services/backend/tests/test_order_router_api.py
git commit -m "refactor(oms): add public API on OrderRouter, eliminate private member access"
```

---

## Task 3: Add `OrderAckFactory` (P1)

**Files:**
- Modify: `services/backend/src/oms/models.py`
- Modify: `services/backend/src/oms/gateway.py`

**Step 1: Write the failing test**

```python
# services/backend/tests/test_order_ack_factory.py
"""Tests for OrderAckFactory."""
from __future__ import annotations

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest

from src.oms.models import OrderAckFactory


def _sample_request() -> OrderRequest:
    return OrderRequest(
        strategy_id="strat-1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        price=2456.75,
        order_type=OrderType.MARKET,
    )


class TestOrderAckFactory:
    def test_accepted(self):
        req = _sample_request()
        ack = OrderAckFactory.accepted("order-123", req)
        assert ack.order_id == "order-123"
        assert ack.status == "accepted"
        assert ack.strategy_id == "strat-1"
        assert ack.symbol == "NSE:RELIANCE-EQ"

    def test_rejected(self):
        req = _sample_request()
        ack = OrderAckFactory.rejected(req, "kill switch active")
        assert ack.order_id == ""
        assert ack.status == "rejected"
        assert ack.reason == "kill switch active"

    def test_rejected_with_order_id(self):
        req = _sample_request()
        ack = OrderAckFactory.rejected(req, "broker timeout", order_id="order-456")
        assert ack.order_id == "order-456"

    def test_cancelled(self):
        req = _sample_request()
        ack = OrderAckFactory.cancelled("order-789", req, "user_cancel")
        assert ack.status == "cancelled"
        assert ack.reason == "user_cancel"

    def test_duplicate(self):
        req = _sample_request()
        ack = OrderAckFactory.duplicate("order-existing", req, "submitted")
        assert ack.order_id == "order-existing"
        assert ack.status == "submitted"
```

**Step 2: Run test to verify it fails**

Run: `cd services/backend && python -m pytest tests/test_order_ack_factory.py -v`
Expected: FAIL — `OrderAckFactory` does not exist

**Step 3: Add `OrderAckFactory` to `oms/models.py`**

Add at the end of `services/backend/src/oms/models.py`:

```python
class OrderAckFactory:
    """Factory for consistent OrderAck construction."""

    @staticmethod
    def accepted(order_id: str, request: OrderRequest) -> OrderAck:
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=getattr(request, "idempotency_key", "") or "",
            status="accepted",
        )

    @staticmethod
    def rejected(request: OrderRequest, reason: str, order_id: str = "") -> OrderAck:
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=getattr(request, "idempotency_key", "") or "",
            status="rejected",
            reason=reason,
        )

    @staticmethod
    def cancelled(order_id: str, request: OrderRequest, reason: str) -> OrderAck:
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=getattr(request, "idempotency_key", "") or "",
            status="cancelled",
            reason=reason,
        )

    @staticmethod
    def duplicate(order_id: str, request: OrderRequest, current_status: str) -> OrderAck:
        return OrderAck(
            order_id=order_id,
            strategy_id=request.strategy_id,
            symbol=request.symbol,
            idempotency_key=getattr(request, "idempotency_key", "") or "",
            status=current_status,
        )
```

Also add import at top of `models.py`: `from chetak_models.order import OrderAck, OrderFill, OrderRequest`
And add `OrderAckFactory` to the `__all__` list.

**Step 4: Run test to verify it passes**

Run: `cd services/backend && python -m pytest tests/test_order_ack_factory.py -v`
Expected: PASS

**Step 5: Replace inline `OrderAck(...)` calls in `gateway.py`**

Import `OrderAckFactory` from `.models` and replace all 8+ inline `OrderAck(...)` constructions in `gateway.py` with factory calls:

- Kill switch rejection → `OrderAckFactory.rejected(request, ks_reason)`
- Algo validation rejection → `OrderAckFactory.rejected(request, algo_reason)`
- Idempotency duplicate → `OrderAckFactory.duplicate(existing_id, request, existing.status.value if existing else "accepted")`
- Broker accepted → `OrderAckFactory.accepted(order_id, request)`
- Broker rejected → `OrderAckFactory.rejected(request, ack.message, order_id=order_id)`
- Paper/sim accepted → `OrderAckFactory.accepted(order_id, request)`
- Cancel not found → `OrderAckFactory.rejected(...)` (with minimal request)
- Cancel success → `OrderAckFactory.cancelled(order_id, managed.request, reason)`
- Retry exhausted → `OrderAckFactory.rejected(managed.request, reason_str, order_id=managed.order_id)`

**Step 6: Run full test suite**

Run: `cd services/backend && python -m pytest tests/ -v --ignore=tests/integration`
Expected: All PASS

**Step 7: Commit**

```bash
git add services/backend/src/oms/models.py services/backend/src/oms/gateway.py services/backend/tests/test_order_ack_factory.py
git commit -m "refactor(oms): add OrderAckFactory, replace 8 inline OrderAck constructions"
```

---

## Task 4: Protocol Types for `OrderLifecycle` Dependencies (P1)

**Files:**
- Modify: `services/backend/src/oms/order_lifecycle.py`

**Step 1: Write the failing test**

```python
# services/backend/tests/test_lifecycle_protocols.py
"""Verify OrderLifecycle uses Protocol types, not Any."""
from __future__ import annotations

import inspect
from typing import get_type_hints

from src.oms.order_lifecycle import OrderLifecycle


def test_configure_uses_protocol_types():
    """configure() parameter types must NOT be Any."""
    hints = get_type_hints(OrderLifecycle.configure)
    for param_name in ("db_pool", "kafka_client", "redis_client"):
        hint = hints.get(param_name)
        assert hint is not None, f"{param_name} has no type hint"
        # Unwrap Optional (X | None)
        origin = getattr(hint, "__origin__", None)
        if origin is not None:
            args = hint.__args__
            non_none = [a for a in args if a is not type(None)]
            assert len(non_none) == 1
            inner = non_none[0]
        else:
            inner = hint
        assert inner.__name__ != "Any", f"{param_name} is typed as Any, should be a Protocol"
```

**Step 2: Run test to verify it fails**

Run: `cd services/backend && python -m pytest tests/test_lifecycle_protocols.py -v`
Expected: FAIL — current types are `Any | None`

**Step 3: Add Protocol types and update `configure()`**

At the top of `services/backend/src/oms/order_lifecycle.py`, after the existing imports, add:

```python
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class DBPool(Protocol):
    """Protocol for database connection pool."""
    def acquire(self) -> Any: ...


@runtime_checkable
class EventBus(Protocol):
    """Protocol for event publishing (Kafka-like)."""
    async def publish(self, topic: str, event: dict, *, key: str = "") -> None: ...


@runtime_checkable
class PubSubChannel(Protocol):
    """Protocol for pub/sub messaging (Redis-like)."""
    async def publish(self, channel: str, message: bytes) -> None: ...
```

Update `__init__` and `configure` to use these types instead of `Any`:

```python
def __init__(self) -> None:
    self._db_pool: DBPool | None = None
    self._kafka: EventBus | None = None
    self._redis: PubSubChannel | None = None

def configure(
    self,
    db_pool: DBPool | None = None,
    kafka_client: EventBus | None = None,
    redis_client: PubSubChannel | None = None,
) -> None:
    """Inject infrastructure dependencies."""
    self._db_pool = db_pool
    self._kafka = kafka_client
    self._redis = redis_client
```

**Step 4: Run test to verify it passes**

Run: `cd services/backend && python -m pytest tests/test_lifecycle_protocols.py -v`
Expected: PASS

**Step 5: Run full test suite**

Run: `cd services/backend && python -m pytest tests/ -v --ignore=tests/integration`
Expected: All PASS

**Step 6: Commit**

```bash
git add services/backend/src/oms/order_lifecycle.py services/backend/tests/test_lifecycle_protocols.py
git commit -m "refactor(oms): replace Any types with Protocols in OrderLifecycle"
```

---

## Task 5: Extract Guards from `submit_order` + Hoist Imports (P1)

**Files:**
- Modify: `services/backend/src/oms/gateway.py`

**Step 1: Run existing test suite as baseline**

Run: `cd services/backend && python -m pytest tests/test_oms_gateway.py -v`
Expected: All PASS (establishes baseline)

**Step 2: Hoist inline imports to module level**

In `services/backend/src/oms/gateway.py`, add at module-level imports (after existing imports):

```python
import time as _time

from .business_metrics import record_waterfall_phase
```

Then remove the 4 inline occurrences:
- Line 164: `import time as _time` (inside `submit_order`)
- Line 193: `from .business_metrics import record_waterfall_phase` (inside `submit_order`)
- Line 301: `import time as _time` (inside `record_fill`)
- Line 303: `from .business_metrics import record_waterfall_phase` (inside `record_fill`)

**Step 3: Extract guard methods**

Add these private methods to `LocalOMSGateway` (before `submit_order`):

```python
    def _check_kill_switch(self, request: OrderRequest) -> OrderAck | None:
        """Return rejection OrderAck if kill switch is active, else None."""
        allowed, reason = self._kill_switch.check_order_allowed()
        if not allowed:
            return OrderAckFactory.rejected(request, reason)
        return None

    async def _check_algo_id(self, request: OrderRequest) -> OrderAck | None:
        """Return rejection OrderAck if algo_id fails SEBI validation, else None."""
        if self._algo_validator is None:
            return None
        algo_ok, algo_reason = await self._algo_validator.validate(request.algo_id)
        if not algo_ok:
            logger.warning(
                "Order rejected -- %s (strategy=%s symbol=%s)",
                algo_reason, request.strategy_id, request.symbol,
            )
            return OrderAckFactory.rejected(request, algo_reason)
        return None

    def _check_idempotency(self, request: OrderRequest) -> OrderAck | None:
        """Return duplicate OrderAck if idempotency key already processed, else None."""
        idem_key = getattr(request, "idempotency_key", None) or ""
        if not idem_key or idem_key not in self._idempotency_map:
            return None
        existing_id = self._idempotency_map[idem_key]
        existing = self._orders.get(existing_id)
        logger.info("Idempotent duplicate detected: key=%s -> order=%s", idem_key, existing_id)
        return OrderAckFactory.duplicate(
            existing_id, request, existing.status.value if existing else "accepted"
        )
```

**Step 4: Simplify `submit_order` to use guards**

Replace the first ~50 lines of `submit_order` with:

```python
    async def submit_order(self, request: OrderRequest) -> OrderAck:
        if ack := self._check_kill_switch(request):
            return ack
        if ack := await self._check_algo_id(request):
            return ack
        if ack := self._check_idempotency(request):
            return ack

        order_id = str(uuid.uuid4())
        managed = ManagedOrder(order_id=order_id, request=request)
        managed.latency_waterfall["oms_received"] = int(_time.time() * 1000)
        # ... rest continues as before with OrderAckFactory calls ...
```

**Step 5: Run existing gateway tests**

Run: `cd services/backend && python -m pytest tests/test_oms_gateway.py -v`
Expected: All PASS (behavior identical)

**Step 6: Run full test suite**

Run: `cd services/backend && python -m pytest tests/ -v --ignore=tests/integration`
Expected: All PASS

**Step 7: Commit**

```bash
git add services/backend/src/oms/gateway.py
git commit -m "refactor(oms): extract guard methods from submit_order, hoist inline imports"
```

---

## Task 6: Add `json_col()` Utility for Repositories (P1)

**Files:**
- Create: `services/backend/src/repositories/mapper.py`
- Modify: `services/backend/src/repositories/postgres.py`

**Step 1: Write the failing test**

```python
# services/backend/tests/test_repo_mapper.py
"""Tests for repository JSON column mapper utility."""
from __future__ import annotations

from src.repositories.mapper import json_col


class TestJsonCol:
    def test_string_json(self):
        row = {"config": '{"key": "value"}'}
        assert json_col(row, "config") == {"key": "value"}

    def test_already_parsed(self):
        row = {"config": {"key": "value"}}
        assert json_col(row, "config") == {"key": "value"}

    def test_none_returns_default_dict(self):
        row = {"config": None}
        assert json_col(row, "config") == {}

    def test_none_returns_custom_default(self):
        row = {"config": None}
        assert json_col(row, "config", default=[]) == []

    def test_missing_key_returns_default(self):
        row = {}
        assert json_col(row, "config") == {}

    def test_empty_string(self):
        row = {"config": '""'}
        assert json_col(row, "config") == ""

    def test_list_json(self):
        row = {"symbols": '["NIFTY", "BANKNIFTY"]'}
        assert json_col(row, "symbols", default=[]) == ["NIFTY", "BANKNIFTY"]
```

**Step 2: Run test to verify it fails**

Run: `cd services/backend && python -m pytest tests/test_repo_mapper.py -v`
Expected: FAIL — `mapper` module does not exist

**Step 3: Create `mapper.py`**

```python
# services/backend/src/repositories/mapper.py
"""Utilities for mapping asyncpg rows to domain records."""
from __future__ import annotations

import json
from typing import Any

__all__ = ["json_col"]


def json_col(row: Any, key: str, default: Any = None) -> Any:
    """Safely deserialize a JSON column value from an asyncpg row.

    Handles: str (parses), dict/list (pass-through), None (returns default).
    """
    val = row.get(key) if hasattr(row, "get") else None
    if val is None:
        return default if default is not None else {}
    if isinstance(val, str):
        return json.loads(val)
    return val
```

**Step 4: Run test to verify it passes**

Run: `cd services/backend && python -m pytest tests/test_repo_mapper.py -v`
Expected: PASS

**Step 5: Replace repetitive `json.loads(...)` patterns in `postgres.py`**

Add `from .mapper import json_col` to the imports in `postgres.py`.

Then replace all instances of the pattern:
```python
json.loads(row["field"]) if isinstance(row.get("field"), str) else (row.get("field") or {})
```
with:
```python
json_col(row, "field")
```

And for list defaults:
```python
json_col(row, "field", default=[])
```

**Step 6: Run full test suite**

Run: `cd services/backend && python -m pytest tests/ -v --ignore=tests/integration`
Expected: All PASS

**Step 7: Commit**

```bash
git add services/backend/src/repositories/mapper.py services/backend/src/repositories/postgres.py services/backend/tests/test_repo_mapper.py
git commit -m "refactor(repos): add json_col utility, replace ~50 duplicated JSON patterns"
```

---

## Task 7: CI/CD Pipeline (GitHub Actions)

**Files:**
- Create: `.github/workflows/ci.yml`

**Step 1: Create the workflow file**

```yaml
# .github/workflows/ci.yml
name: CI

on:
  push:
    branches: [master]
  pull_request:
    branches: [master]

jobs:
  lint-python:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install ruff
      - run: ruff check services/ packages/

  test-backend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install shared packages
        run: |
          for pkg in packages/chetak-*/; do
            pip install -e "$pkg" 2>/dev/null || true
          done
      - name: Install backend deps
        run: pip install -r services/backend/requirements.txt
      - name: Run backend tests
        run: cd services/backend && python -m pytest tests/ -v --ignore=tests/integration

  test-frontend:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          node-version: "20"
      - run: cd services/frontend && npm ci
      - run: cd services/frontend && npm test -- --run
```

**Step 2: Validate YAML syntax**

Run: `python -c "import yaml; yaml.safe_load(open('.github/workflows/ci.yml'))"`
Expected: No error

**Step 3: Commit**

```bash
git add .github/workflows/ci.yml
git commit -m "ci: add GitHub Actions workflow for lint, test-backend, test-frontend"
```

---

## Task 8: Push All Changes

**Step 1: Push to master**

```bash
git push -u origin master
```

---

## Review Checkpoint

After completing Tasks 1-8, run the **superpowers:requesting-code-review** skill to verify:
- All 569+ tests still pass
- No QCLAW layer violations introduced
- DI layer returns ABCs
- No private member access across class boundaries
- `submit_order` is under 80 lines

---

## Future Tasks (Phase 4-6, separate plan)

- **Task 9**: Shared `async_retry` utility in `packages/chetak-common/`
- **Task 10**: Generic `Registry[T]` base class in `packages/chetak-common/`
- **Task 11**: structlog integration across all services
- **Task 12**: OpenTelemetry traces for order hot path
- **Task 13**: k6 load test scripts
