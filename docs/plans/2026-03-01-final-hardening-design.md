# Final Hardening — 4 Code Tasks Design

**Goal:** Close remaining code gaps before first real Fyers order: PnL fee accuracy, ML outcome tracking, worker observability, Kafka startup reliability.

**Architecture:** Minimal changes across 3 services — no new modules, no new dependencies. Each task is independent.

**Tech Stack:** Python 3.12, asyncio, Redis DB 4 (ML), Docker Compose healthchecks

---

## Task 1: Fix PnL Fee Passthrough

**Problem:** `fill_processing.py:153` calls `realized_pnl()` without `fees` parameter. PnL recorded to PerformanceTracker is gross, not net. `position_manager.py` already passes fees correctly.

**Fix:** Add `fees=fill.fees` to the `_realized_pnl()` call in `fill_processing.py`.

**Files:** `services/strategy-engine/src/services/fill_processing.py` (1 line change)

---

## Task 2: Wire ML record_outcome()

**Problem:** `AccuracyTracker.record_outcome()` is fully implemented with Redis persistence, but never called. No code path evaluates whether ML predictions were correct.

**Approach — tick-level deferred evaluation:**
- After `model_server.predict()` returns scores, store `{symbol: (model_type, score, price)}` in a per-symbol dict
- On NEXT tick for that symbol, compute `actual = tick.price - stored_price`
- Call `model_server.record_outcome(model_type, predicted, actual)`
- Clean, simple, no buffering infrastructure needed

**Files:** `services/strategy-engine/src/services/tick_evaluation.py` (~15 lines)

---

## Task 3: Worker Docker Healthchecks

**Problem:** `rider` and `guru` containers show "no healthcheck" in Docker. The Dockerfile HEALTHCHECK uses `celery inspect ping` but docker-compose command override can break inheritance.

**Fix:** Add explicit `healthcheck` in docker-compose.yml for rider and guru using HTTP `/health` on port 9100 (already exposed by `metrics_server.py`).

**Files:** `infrastructure/docker/docker-compose.yml` (2 healthcheck blocks)

---

## Task 4: Forge Kafka Startup Timing

**Problem:** Forge retries Kafka connection 3 times with 2s+4s backoff (6s total). On `docker restart`, herald needs more time. Event sourcing gets permanently disabled until next full restart.

**Fix:** Increase retries from 3→5, add 3s initial delay. Total backoff: 3s initial + 2+4+6+8=20s sleep = 23s window.

**Files:** `services/backend/src/main.py` (~3 lines)
