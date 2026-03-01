# M3 Hardening Verification Sweep — Design

**Date**: 2026-03-01
**Goal**: Verify the complete order path for live equity trading readiness, close the forensic audit, and produce risk acceptance documentation.

## Context

The forensic audit (2026-02-24) found 41 issues. P0 (5/5) and P1 (13/13) are fixed. Triage of remaining 23 items found:
- 4 silently fixed (C-09, M-01, M-02, M-13)
- 1 reclassified (H-07: dual audit path covers the gap)
- 18 accepted at current risk level for live equity trading

**No true blockers remain for M3.** This sweep verifies the critical path and documents risk acceptance.

## Approach: Bottom-Up Fix Sweep

1. Triage remaining forensic items ✓ (done in brainstorming)
2. E2E order path code review
3. Kill switch + recovery verification tests
4. OrderPlacedEvent outbox wiring (belt-and-suspenders)
5. Forensic audit closeout + risk acceptance matrix
6. Docs/metrics sync

## Risk Acceptance Summary

### ACCEPT (18 items) — rationale

| Category | Items | Why Acceptable |
|----------|-------|---------------|
| Kafka backpressure | C-02, H-03 | Equities: ~100 ticks/sec, well under Kafka capacity. Circuit breaker + backoff handles transient issues. |
| gRPC edge cases | H-01, H-02, L-01 | Per-subscriber isolation prevents cascade. Volume too low to trigger overflow. |
| Shutdown ordering | C-03, L-03, M-04 | 5s graceful window sufficient. Late ticks are non-critical. |
| Config races | H-10 | <100µs window, quantized to 5-tick evaluation. Jitter hidden. |
| Recovery PnL | H-09 | OMS DailyLossGuard (Redis) covers daily loss limits independently. |
| Silent failures | M-11 | Dual-path: heartbeat + kill switch pubsub. One failure acceptable. |
| Type safety | M-10, M-12 | Builtin strategies have hardcoded DI. JSONB has defensive .get() fallbacks. |
| Concurrency | M-14 | Protected by _submit_lock (asyncio.Lock). Redis INCR deferred to M3+. |
| Edge cases | L-02, L-04, L-05, M-03 | Options filter N/A for equities. Holidays don't affect regime. Correlation cold-start defaults to no-restriction. Gap recovery dormant. |

### DEFER (2 items) — architecture changes

| Item | What | Why Deferred |
|------|------|-------------|
| C-02 | Kafka overflow buffer | Design decision: secondary buffer vs backpressure signal. Not urgent at current volume. |
| H-01 | gRPC backpressure | Requires queued dispatch model change. Current drop-per-subscriber is acceptable. |

## What's NOT in Scope

- CQRS activation (scribe read side)
- Kafka-first write pattern (H-07 fundamental architecture)
- Redis Streams migration activation (C-08 wired but opt-in)
- Options strategy testing
- High-frequency / high-volume scenarios
