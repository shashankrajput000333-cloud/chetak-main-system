# Forensic P1 Targeted Fixes — Design

## Goal

Fix 3 CRITICAL/HIGH race conditions and guard bypasses from the forensic audit (2026-02-24), plus harden the idempotency TTL. All fixes are isolated, single-file changes with no cross-service wiring.

## Context

The forensic audit (`docs/design/FORENSIC_AUDIT_2026-02-24.md`) identified 41 issues. P0 (5/5) and most P1 items are fixed. These are the 4 remaining P1 items:

| ID | Severity | Issue | Service |
|----|----------|-------|---------|
| C-01 | CRITICAL | gRPC `broadcast_tick()` reads subscribers without lock (TOCTOU) | scout |
| C-04 | CRITICAL (downgraded to LOW) | Idempotency key 24h TTL too long; exception path missing cleanup | forge |
| M-05 | MEDIUM | Overfill guard logs but does not reject — fill recorded anyway | forge |
| H-05 | HIGH | Kill switch cancel window allows fills to slip through | forge |

## Fix 1: C-01 — gRPC Subscriber TOCTOU Race

**File:** `services/feed-processor/src/grpc/grpc_service.py`

**Problem:** `broadcast_tick()` (line 195) reads `self._subscribers` dict without `self._lock`. Concurrent `StreamTicks()` cleanup (line 122-130) modifies under lock. Dict mutation during iteration raises `RuntimeError` or broadcasts to stale queues.

**Fix:** Snapshot `_subscribers` under lock before iterating:
```python
async with self._lock:
    queues = list(self._subscribers.get(tick.symbol, []))
```

**Risk:** Minimal. Holding lock briefly for a `list()` copy. Broadcast loop itself runs outside the lock.

## Fix 2: C-04 — Idempotency TTL Reduction + Exception Safety

**File:** `services/backend/src/oms/gateway.py`

**Actual status:** Broker rejection (line 363) and timeout-after-retry (returns rejected ack → same path) both correctly clear the idempotency key. The audit's original assessment was partially incorrect.

**Remaining gaps:**
1. Default TTL is 24h (`max_age_s=86400.0` at line 153) — too long for intraday trading
2. Non-transient exceptions from broker routing don't clear the key

**Fix:**
1. Reduce default TTL from 86400.0 to 900.0 (15 min)
2. Wrap broker routing in try/except that clears idempotency key on unexpected exceptions

## Fix 3: M-05 — Overfill Guard Must Reject

**File:** `services/backend/src/oms/lifecycle/fill_tracker.py`

**Problem:** Lines 121-129 detect overfill (`existing_filled + fill_qty > ordered_qty`), log ERROR, but execution continues to line 131+. The overfill is recorded, corrupting position state.

**Fix:** After logging the OVERFILL error, return early with a stub `FillRecord` (zero values). The overfilled quantity is NOT recorded. Optionally clamp `fill_qty` to remaining instead of full rejection.

**Decision:** Full rejection (return early) preferred over clamping. If a broker sends fill_qty > remaining, it's a broker desync — recording partial fill would mask the problem. The caller gets a zero-fill record and can investigate.

## Fix 4: H-05 — Kill Switch Fill Fence

**File:** `services/backend/src/oms/gateway.py`

**Problem:** `activate_kill_switch()` (lines 508-530) triggers the switch, then cancels orders in two passes. But `record_fill()` and `_listen_for_order_updates()` run independently — fills arriving during the cancel window are still recorded, creating phantom positions.

**Fix:** Add a `_kill_switch_cancelling` flag:
1. Set flag before cancel passes
2. `record_fill()` checks flag — if active, reject fill with log warning
3. Clear flag after cancel sweep completes
4. Final verification: re-check for any orders that slipped to non-terminal state

**Interaction with C-05 fill lock:** The `_fill_lock` (added in prior hardening) serializes fill recording. The `_kill_switch_cancelling` flag is checked inside the lock, so no additional synchronization needed.

## Test Plan

| Fix | Tests | Description |
|-----|-------|-------------|
| C-01 | 2 | Concurrent subscribe/broadcast, unsubscribe during broadcast |
| C-04 | 2 | TTL expiry, exception cleanup |
| M-05 | 3 | Overfill rejected, exact-fill accepted, boundary case |
| H-05 | 3 | Fill rejected during cancel, fence cleared after, verification sweep |
| **Total** | **10** | |

## Non-Goals

- C-08 (Redis Streams migration) — architectural change, separate plan
- Per-order fill lock granularity — YAGNI for single-instance paper trading
- Metrics counters for guard rejections — nice-to-have, not P1
