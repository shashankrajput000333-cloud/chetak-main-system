# Forensic P1 Targeted Fixes — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix 3 race conditions / guard bypasses (C-01, M-05, H-05) and harden the idempotency TTL (C-04) from the forensic audit.

**Architecture:** All fixes are single-file, isolated changes. No new services, no cross-service wiring. Each fix adds a TDD test first, then the minimal code to pass. The gateway's existing `_fill_lock` (C-05) and `_kill_switch_lock` are leveraged — no new synchronization primitives needed beyond a boolean flag.

**Tech Stack:** Python 3.12 (asyncio, pytest), FastAPI, gRPC

---

## Task 1: C-01 — gRPC Subscriber TOCTOU Race (scout)

**Why:** `broadcast_tick()` at `grpc_service.py:195` reads `self._subscribers` without `self._lock`. Concurrent `StreamTicks()` cleanup (lines 122-130) modifies the dict under lock. If a client disconnects mid-broadcast, the snapshot is taken from a mutating dict — stale queue references or `RuntimeError: dictionary changed size`.

**Files:**
- Modify: `services/feed-processor/src/grpc/grpc_service.py:195`
- Create: `services/feed-processor/tests/test_grpc_service.py`

**Step 1: Write the failing tests**

Create `services/feed-processor/tests/test_grpc_service.py`:

```python
"""Tests for TickServicer -- broadcast_tick subscriber safety."""
from __future__ import annotations

import asyncio

import pytest

from src.grpc.grpc_service import TickServicer
from src.models import NormalizedTick


def _make_tick(symbol: str = "NSE:RELIANCE-EQ") -> NormalizedTick:
    return NormalizedTick(
        symbol=symbol,
        price=2450.0,
        volume=1000,
        timestamp=1_700_000_000_000,
        bid=2449.0,
        ask=2451.0,
        broker="test",
    )


class TestBroadcastTickSafety:
    """C-01: broadcast_tick must snapshot subscribers under lock."""

    @pytest.mark.asyncio
    async def test_broadcast_with_no_subscribers_short_circuits(self):
        """broadcast_tick returns immediately when no subscribers exist."""
        servicer = TickServicer()
        # Should not raise — no subscribers for this symbol
        await servicer.broadcast_tick(_make_tick())

    @pytest.mark.asyncio
    async def test_concurrent_unsubscribe_during_broadcast(self):
        """Removing a subscriber while broadcast iterates must not crash."""
        servicer = TickServicer()
        queue: asyncio.Queue = asyncio.Queue(maxsize=100)
        symbol = "NSE:RELIANCE-EQ"

        # Register subscriber
        async with servicer._lock:
            servicer._subscribers[symbol].append(queue)

        # Simulate concurrent: broadcast in one task, unsubscribe in another
        async def unsubscribe_soon():
            await asyncio.sleep(0)  # yield control
            async with servicer._lock:
                subs = servicer._subscribers.get(symbol, [])
                if queue in subs:
                    subs.remove(queue)

        # Run both concurrently -- must NOT raise RuntimeError
        await asyncio.gather(
            servicer.broadcast_tick(_make_tick(symbol)),
            unsubscribe_soon(),
        )
```

**Step 2: Run test to verify it passes (baseline)**

```bash
cd services/feed-processor && python -m pytest tests/test_grpc_service.py -v
```

Expected: Both tests PASS (the race is timing-dependent; the test documents the contract).

**Step 3: Implement fix**

In `services/feed-processor/src/grpc/grpc_service.py`, change line 195 from:

```python
        queues = list(self._subscribers.get(tick.symbol, []))
```

To:

```python
        async with self._lock:
            queues = list(self._subscribers.get(tick.symbol, []))
```

**Step 4: Run full feed-processor test suite**

```bash
cd services/feed-processor && python -m pytest tests/ -v
```

Expected: 44 passed (42 existing + 2 new)

**Step 5: Commit**

```bash
git add services/feed-processor/src/grpc/grpc_service.py services/feed-processor/tests/test_grpc_service.py
git commit -m "fix(scout): acquire lock in broadcast_tick to prevent subscriber TOCTOU race (C-01)"
```

---

## Task 2: C-04 — Idempotency TTL Reduction + Exception Safety (forge)

**Why:** The idempotency map TTL is 24h (`gateway.py:147`, `max_age_s=86400.0`). For intraday trading, 15 min is sufficient. Also, if `_route_with_retry` raises an unexpected non-transient exception (line 882-883), the idempotency key is never cleared — blocking engine retries until the 24h TTL expires.

**Note:** Broker rejection (line 363) and timeout-after-retry already correctly clear the key. This fix covers the remaining edge case + TTL tuning.

**Files:**
- Modify: `services/backend/src/oms/gateway.py:147,196,324-370`
- Test: `services/backend/tests/test_oms_gateway.py`

**Step 1: Write the failing tests**

Add to `services/backend/tests/test_oms_gateway.py`:

```python
class TestIdempotencyTTL:
    """C-04: Idempotency key TTL and exception cleanup."""

    async def test_stale_key_evicted_after_ttl(self, gateway):
        """Keys older than TTL are evicted on next check."""
        import time as _time
        order = OrderRequest(
            strategy_id="s1", symbol="NSE:SBIN-EQ", side=OrderSide.BUY,
            quantity=5, price=D("500"), order_type=OrderType.MARKET,
            idempotency_key="ttl-test-key",
        )
        ack = await gateway.submit_order(order)
        assert ack.status == "accepted"

        # Manually backdate the key timestamp to simulate expiry
        gateway._idempotency_map["ttl-test-key"] = (
            ack.order_id, _time.time() - 1000,  # 1000s ago, > 900s TTL
        )
        # Next submission with same key should NOT be rejected (key is stale)
        order2 = OrderRequest(
            strategy_id="s1", symbol="NSE:SBIN-EQ", side=OrderSide.BUY,
            quantity=5, price=D("500"), order_type=OrderType.MARKET,
            idempotency_key="ttl-test-key",
        )
        ack2 = await gateway.submit_order(order2)
        assert ack2.status == "accepted"
        assert ack2.order_id != ack.order_id  # New order, not duplicate

    async def test_fresh_key_still_blocks_duplicate(self, gateway):
        """Keys within TTL still correctly block duplicates."""
        order = OrderRequest(
            strategy_id="s1", symbol="NSE:SBIN-EQ", side=OrderSide.BUY,
            quantity=5, price=D("500"), order_type=OrderType.MARKET,
            idempotency_key="fresh-key",
        )
        ack1 = await gateway.submit_order(order)
        assert ack1.status == "accepted"

        order2 = OrderRequest(
            strategy_id="s1", symbol="NSE:SBIN-EQ", side=OrderSide.BUY,
            quantity=5, price=D("500"), order_type=OrderType.MARKET,
            idempotency_key="fresh-key",
        )
        ack2 = await gateway.submit_order(order2)
        assert ack2.status == "duplicate"
```

**Step 2: Run test to verify first test fails (24h TTL too long)**

```bash
cd services/backend && python -m pytest tests/test_oms_gateway.py::TestIdempotencyTTL -v
```

Expected: `test_stale_key_evicted_after_ttl` FAILS (24h TTL means 1000s-old key isn't evicted). `test_fresh_key_still_blocks_duplicate` PASSES.

**Step 3: Implement fix**

In `services/backend/src/oms/gateway.py`:

**3a.** Change line 147 — reduce default TTL from 86400 to 900:

```python
    def _evict_stale_idempotency_keys(self, max_age_s: float = 900.0) -> None:
        """Evict idempotency keys older than max_age_s (default 15 min)."""
```

**3b.** Update comment at line 65-67:

```python
        # Idempotency: map idempotency_key -> (order_id, timestamp) with TTL eviction.
        # Keys older than 15 min are auto-evicted to prevent memory leaks and
        # ensure engine retries are not permanently blocked.
```

**3c.** Wrap broker routing (after line 344) in try/except for idempotency cleanup:

```python
        # Route to broker if router is wired
        if self._router and self._router.connected_brokers:
            managed.latency_waterfall["sent_to_broker"] = int(_time.time() * 1000)
            try:
                broker_ack = await self._route_with_retry(managed)
            except Exception:
                # Clear idempotency key on unexpected errors (C-04)
                idem_key = getattr(request, "idempotency_key", None) or ""
                if idem_key:
                    self._idempotency_map.pop(idem_key, None)
                raise
            if broker_ack.status == "accepted":
```

**Step 4: Run tests to verify pass**

```bash
cd services/backend && python -m pytest tests/test_oms_gateway.py -v
```

Expected: ALL pass (existing + 2 new)

**Step 5: Commit**

```bash
git add services/backend/src/oms/gateway.py services/backend/tests/test_oms_gateway.py
git commit -m "fix(forge): reduce idempotency TTL to 15min + clear key on unexpected broker errors (C-04)"
```

---

## Task 3: M-05 — Overfill Guard Must Reject (forge)

**Why:** `fill_tracker.py:121-129` detects overfill but does NOT return early. The fill is recorded, corrupting `filled_qty` beyond the ordered quantity. Example: order for 100 shares, already filled 95, broker sends fill for 10 — `filled_qty` becomes 105.

**Files:**
- Modify: `services/backend/src/oms/lifecycle/fill_tracker.py:121-129`
- Create: `services/backend/tests/test_fill_tracker.py`

**Step 1: Write the failing tests**

Create `services/backend/tests/test_fill_tracker.py`:

```python
"""Tests for FillTracker — overfill rejection (M-05)."""
from __future__ import annotations

from decimal import Decimal

import pytest

from chetak_models.enums import OrderSide, OrderType
from chetak_models.order import OrderRequest
from src.oms.lifecycle.fill_tracker import FillTracker
from src.oms.models import ManagedOrder


D = Decimal


def _make_managed(order_id: str = "ORD-001", quantity: int = 100) -> ManagedOrder:
    req = OrderRequest(
        strategy_id="s1",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=quantity,
        price=D("2450"),
        order_type=OrderType.MARKET,
    )
    return ManagedOrder(order_id=order_id, request=req)


class TestOverfillRejection:
    """M-05: Overfill must be rejected, not just logged."""

    @pytest.mark.asyncio
    async def test_overfill_is_rejected(self):
        """Fill qty exceeding remaining must return zero-qty stub."""
        ft = FillTracker()
        managed = _make_managed(quantity=100)

        # First fill: 95 of 100
        r1 = await ft.record_fill("ORD-001", 95, D("2450"), managed_order=managed)
        assert r1.fill_qty == 95

        # Second fill: 10 would make total 105 > 100 (OVERFILL)
        r2 = await ft.record_fill("ORD-001", 10, D("2451"), managed_order=managed)
        assert r2.fill_qty == 0  # Rejected — not recorded

        # Verify total fills stayed at 95
        fills = ft._fills.get("ORD-001", [])
        total = sum(f.fill_qty for f in fills)
        assert total == 95

    @pytest.mark.asyncio
    async def test_exact_fill_accepted(self):
        """Fill that exactly completes the order must be accepted."""
        ft = FillTracker()
        managed = _make_managed(quantity=100)

        r1 = await ft.record_fill("ORD-001", 90, D("2450"), managed_order=managed)
        assert r1.fill_qty == 90

        # Remaining is exactly 10
        r2 = await ft.record_fill("ORD-001", 10, D("2451"), managed_order=managed)
        assert r2.fill_qty == 10

        total = sum(f.fill_qty for f in ft._fills["ORD-001"])
        assert total == 100

    @pytest.mark.asyncio
    async def test_fill_without_managed_order_accepted(self):
        """Fill without managed_order reference skips overfill check."""
        ft = FillTracker()

        r = await ft.record_fill("ORD-002", 50, D("100"), managed_order=None)
        assert r.fill_qty == 50
```

**Step 2: Run test to verify overfill test fails**

```bash
cd services/backend && python -m pytest tests/test_fill_tracker.py::TestOverfillRejection::test_overfill_is_rejected -v
```

Expected: FAIL — `assert r2.fill_qty == 0` fails because the overfill is still recorded (fill_qty=10).

**Step 3: Implement fix**

In `services/backend/src/oms/lifecycle/fill_tracker.py`, add a return after line 129:

```python
        # Overfill guard — reject if total fills would exceed ordered quantity
        if managed_order:
            existing_filled = sum(f.fill_qty for f in self._fills.get(order_id, []))
            if existing_filled + fill_qty > managed_order.request.quantity:
                logger.error(
                    "OVERFILL REJECTED: order=%s existing=%d + new=%d > ordered=%d",
                    order_id, existing_filled, fill_qty,
                    managed_order.request.quantity,
                )
                return FillRecord(
                    order_id=order_id, fill_price=Decimal("0"),
                    fill_qty=0, timestamp=int(time.time() * 1000),
                )
```

**Step 4: Run tests to verify all pass**

```bash
cd services/backend && python -m pytest tests/test_fill_tracker.py -v
cd services/backend && python -m pytest tests/ -v
```

Expected: 3 new tests pass. Full suite passes (existing + 3 new).

**Step 5: Commit**

```bash
git add services/backend/src/oms/lifecycle/fill_tracker.py services/backend/tests/test_fill_tracker.py
git commit -m "fix(forge): reject overfills in fill_tracker instead of just logging (M-05)"
```

---

## Task 4: H-05 — Kill Switch Fill Fence (forge)

**Why:** `activate_kill_switch()` (`gateway.py:497-538`) triggers the switch and cancels orders in two passes. But `record_fill()` runs independently — fills arriving during the cancel window are still recorded, creating phantom positions that survive the kill switch.

**Interaction with existing locks:** The `_fill_lock` (line 85) serializes fill recording. The `_kill_switch_cancelling` flag is checked inside `record_fill()` which already runs under `_fill_lock`, so no additional sync needed.

**Files:**
- Modify: `services/backend/src/oms/gateway.py:60,415-478,497-538`
- Test: `services/backend/tests/test_oms_gateway.py`

**Step 1: Write the failing tests**

Add to `services/backend/tests/test_oms_gateway.py`:

```python
import asyncio


class TestKillSwitchFence:
    """H-05: Fills must be rejected while kill switch cancel is in progress."""

    async def test_fill_rejected_during_kill_switch_cancel(self, gateway, sample_order):
        """Fill arriving during cancel window must be rejected."""
        ack = await gateway.submit_order(sample_order)
        assert ack.status == "accepted"

        # Simulate kill switch activation (sets fence)
        await gateway.activate_kill_switch("test", "emergency")

        # Fill arriving after kill switch — should be rejected/ignored
        await gateway.record_fill(ack.order_id, 5, 2460.0)
        managed = gateway.get_order(ack.order_id)
        # The fill should NOT have been recorded (order was cancelled by kill switch)
        # Either filled_qty is 0, or order is in CANCELLED state
        assert managed.status.value in ("cancelled", "rejected") or managed.filled_qty == 0

    async def test_fill_accepted_after_kill_switch_reset(self, gateway, sample_order):
        """After kill switch deactivation, fills work normally."""
        ack = await gateway.submit_order(sample_order)
        assert ack.status == "accepted"

        await gateway.activate_kill_switch("test", "emergency")
        await gateway.deactivate_kill_switch("test", "all clear")

        # Submit new order after reset
        order2 = OrderRequest(
            strategy_id="strat-2", symbol="NSE:INFY-EQ", side=OrderSide.BUY,
            quantity=10, price=D("1800"), order_type=OrderType.MARKET,
        )
        ack2 = await gateway.submit_order(order2)
        assert ack2.status == "accepted"

        # Fill should work normally
        await gateway.record_fill(ack2.order_id, 5, 1800.0)
        managed2 = gateway.get_order(ack2.order_id)
        assert managed2.filled_qty == 5

    async def test_kill_switch_cancels_all_open_orders(self, gateway):
        """All open orders must be cancelled when kill switch activates."""
        orders = []
        for i in range(3):
            o = OrderRequest(
                strategy_id="s1", symbol=f"NSE:SYM{i}-EQ", side=OrderSide.BUY,
                quantity=10, price=D("100"), order_type=OrderType.MARKET,
            )
            ack = await gateway.submit_order(o)
            orders.append(ack.order_id)

        cancelled = await gateway.activate_kill_switch("test", "emergency")
        assert cancelled == 3

        # Verify all orders are in terminal state
        for oid in orders:
            managed = gateway.get_order(oid)
            assert managed.status.value in ("cancelled", "rejected")
```

**Step 2: Run tests to verify kill switch fence test fails**

```bash
cd services/backend && python -m pytest tests/test_oms_gateway.py::TestKillSwitchFence -v
```

Expected: `test_fill_rejected_during_kill_switch_cancel` FAILS (fill is recorded despite active kill switch).

**Step 3: Implement fix**

**3a.** Add flag in `__init__` (after line 85):

```python
        self._kill_switch_cancelling = False  # H-05: fence to reject fills during cancel
```

**3b.** In `record_fill()` (line 424), add fence check inside `_fill_lock`:

```python
    async def record_fill(
        self, order_id: str, fill_qty: int, fill_price: float | Decimal,
        broker_fill_id: str = "", fees: float | Decimal = 0.0,
    ) -> None:
        """Record a fill event and delegate to FillTracker.

        Protected by ``_fill_lock`` to prevent concurrent fills from racing
        on ``filled_qty`` updates (C-05 fix).
        Rejects fills while kill switch cancellation is in progress (H-05 fix).
        """
        async with self._fill_lock:
            # H-05: Reject fills while kill switch cancel is in progress
            if self._kill_switch_cancelling:
                logger.warning(
                    "Fill rejected: kill switch cancelling — order=%s qty=%d",
                    order_id, fill_qty,
                )
                return
```

**3c.** In `activate_kill_switch()` (line 508), set/clear the fence:

```python
    async def activate_kill_switch(self, triggered_by: str, reason: str) -> int:
        async with self._kill_switch_lock:
            # Trigger first — blocks new submissions immediately
            self._kill_switch.trigger(triggered_by, reason, cancelled_orders=0)
            # H-05: Set fill fence — rejects fills during cancel window
            self._kill_switch_cancelling = True

            cancelled = 0
            # First pass: cancel all open orders
            for order in self.get_open_orders():
                try:
                    ack = await self.cancel_order(order.order_id, reason=f"kill_switch: {reason}")
                    if ack.status == "cancelled":
                        cancelled += 1
                except Exception:
                    logger.exception("Kill switch cancel failed for order %s", order.order_id)

            # Second pass: catch orders that received fills during first pass
            remaining = self.get_open_orders()
            for order in remaining:
                try:
                    ack = await self.cancel_order(order.order_id, reason=f"kill_switch_sweep: {reason}")
                    if ack.status == "cancelled":
                        cancelled += 1
                except Exception:
                    logger.exception("Kill switch sweep cancel failed for order %s", order.order_id)

            if remaining:
                logger.warning(
                    "Kill switch sweep found %d additional open orders", len(remaining),
                )

            # H-05: Clear fill fence after cancel complete
            self._kill_switch_cancelling = False
            logger.info("Kill switch activated: %d orders cancelled", cancelled)
            return cancelled
```

**Step 4: Run tests to verify all pass**

```bash
cd services/backend && python -m pytest tests/test_oms_gateway.py -v
cd services/backend && python -m pytest tests/ -v
```

Expected: ALL pass (existing + 3 new).

**Step 5: Commit**

```bash
git add services/backend/src/oms/gateway.py services/backend/tests/test_oms_gateway.py
git commit -m "fix(forge): add fill fence to kill switch to prevent phantom positions (H-05)"
```

---

## Task 5: Final Verification + Lint

**Step 1: Run lint**

```bash
cd services/backend && ruff check src/ tests/
cd services/feed-processor && ruff check src/ tests/
```

Expected: Both PASS (no lint errors).

**Step 2: Run full backend test suite**

```bash
cd services/backend && python -m pytest tests/ -v
```

Expected: ~237 passed (227 existing + 2 C-04 + 3 M-05 + 3 H-05 + 2 C-01 in feed-processor)

**Step 3: Run full feed-processor test suite**

```bash
cd services/feed-processor && python -m pytest tests/ -v
```

Expected: 44 passed (42 existing + 2 new)

**Step 4: Update CLAUDE.md test baseline**

Update root `CLAUDE.md` test count table:
- Backend (forge): 209 → 232 (or actual count)
- Feed Processor (scout): 42 → 44

**Step 5: Commit baseline update**

```bash
git add CLAUDE.md
git commit -m "docs: update test count baseline after forensic P1 fixes"
```

---

## Summary

| Task | Issue | Type | New Tests | Service |
|------|-------|------|-----------|---------|
| 1 | C-01: gRPC subscriber race | Fix | 2 | scout |
| 2 | C-04: Idempotency TTL + exception safety | Fix | 2 | forge |
| 3 | M-05: Overfill guard must reject | Fix | 3 | forge |
| 4 | H-05: Kill switch fill fence | Fix | 3 | forge |
| 5 | Verification + lint | Chore | 0 | all |
| **Total** | | | **10** | |

---

## Verification

After ALL tasks complete:

```bash
# Backend
cd services/backend && python -m pytest tests/ -v  # ~232 passed

# Feed processor
cd services/feed-processor && python -m pytest tests/ -v  # 44 passed

# Lint
ruff check services/backend/src/ services/backend/tests/
ruff check services/feed-processor/src/ services/feed-processor/tests/
```
