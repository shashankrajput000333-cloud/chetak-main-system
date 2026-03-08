# M3 Housekeeping Sweep

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Sync all project status docs with the M3 hardening merge, verify CI + Docker, commit clean.

**Architecture:** Pure documentation + verification. No code changes.

**Tech Stack:** Markdown, bash (ci-local.sh, docker-verify.sh)

---

## Task 1: Update ROADMAP.md

**Files:**
- Modify: `.specs/project/ROADMAP.md`

### Step 1: Update M2 status

Change line 4:
```diff
-**Status:** ~95% COMPLETE (pending live market-day observation)
+**Status:** COMPLETE (2026-02-24)
```

### Step 2: Update M2 Remaining section

Replace "Remaining" section (lines 128-143) — mark "Live Market-Day Observation" as the only remaining M2 item (passive observation, not code). Mark "Known Gaps" items that are now fixed:
- ~~9 frontend integration endpoints lack tests~~ FIXED (2026-02-27): 12 tests added
- ~~smoke-test-api.sh stale~~ FIXED (2026-02-27): Updated to 31 endpoints
- ~~DriftMonitor inactive~~ FIXED (2026-02-27): DriftReferenceLoader loads from Redis
- ~~Funds → MarginSimulator not wired~~ FIXED (2026-02-27): FundsCache wired into RiskContextBuilder
- Keep: EOD handler fires twice (harmless)
- Keep: 3 P2 forensic items deferred

### Step 3: Update M3 status and features

Change M3 status from `PLANNED` to `IN PROGRESS (~60%)`.

Mark completed features:
- **Broker Auth Flow** → COMPLETE: IdentityService proactive refresh wired in scout, async refreshers registered per broker
- **Risk Hardening** → PARTIAL COMPLETE: FundsCache periodic update (every 15 min), DailyLossGuard in OMS (reads engine:daily_pnl), per-strategy halt/resume API. Still TODO: verify margin simulator with real Fyers margins, stress-test kill switch, verify OTR calculator
- **Broker Adapter Resilience** → PARTIAL COMPLETE: retry/backoff done (2026-02-27). Still TODO: GrpcOMSGateway stubs

Add new "M3 Completed" subsection:
```markdown
**M3 Live Trading Hardening** - COMPLETE (2026-02-28)

5 tasks, 16 new tests, 13 files across 3 services:
1. FundsCache periodic update — `_periodic_funds_fetch()` every 15 min
2. Engine daily P&L publisher — `engine:daily_pnl` Redis key (5s throttle, 30s TTL)
3. OMS DailyLossGuard — fail-open on missing data, fail-closed on confirmed loss > limit
4. Proactive token refresh — IdentityService.start() in scout, async refreshers per broker
5. Per-strategy halt/resume API — POST endpoints on killswitch:strategy Redis channel
```

### Step 4: Verify the file reads correctly

Read the file top to bottom and confirm no broken formatting.

### Step 5: No commit yet — batch with other docs

---

## Task 2: Update STATE.md

**Files:**
- Modify: `.specs/project/STATE.md`

### Step 1: Update header

```diff
-**Last Updated:** 2026-02-23
-**Current Work:** M1 COMPLETE — All 15 containers healthy, 25 DB tables, 27/27 API endpoints passing. Next: M2 Paper Trading
+**Last Updated:** 2026-02-28
+**Current Work:** M3 IN PROGRESS — Live trading hardening merged (5 tasks, 16 tests). Next: Docker verify + first real Fyers order
```

### Step 2: Add AD-004

After AD-003 block, add:

```markdown
### AD-004: Defense-in-depth daily loss guard (2026-02-28)

**Decision:** OMS reads `engine:daily_pnl` from Redis as independent daily loss check; fail-open on missing data
**Reason:** Engine monitors P&L but if engine is down, OMS had no loss awareness — could accept unlimited orders
**Trade-off:** Fail-open means if engine hasn't started publishing yet, guard is inactive. 30s TTL means stale data auto-expires.
**Impact:** `services/backend/src/oms/guards/daily_loss_guard.py` (new), `gateway.py` guard chain, `tick_evaluation.py` publisher
```

### Step 3: Add AD-005

```markdown
### AD-005: Proactive token refresh via IdentityService (2026-02-28)

**Decision:** IdentityService.start() called in scout processor; async refreshers registered per broker in connection_manager
**Reason:** Tokens expired mid-session causing silent failures — auto-login only ran on WebSocket reconnect, not proactively
**Trade-off:** Adds 5-min background loop; refresher runs _load_credentials in executor (blocking TOTP auto-login)
**Impact:** `services/feed-processor/src/processing/processor.py`, `broker_adapters/connection_manager.py`
```

### Step 4: Add L-008

After L-007 block, add:

```markdown
### L-008: Windows worktree cleanup needs git worktree prune (2026-02-28)

**Context:** `git worktree remove .worktrees/m3-hardening` after M3 merge
**Problem:** "Permission denied" on Windows — file locks prevent directory removal
**Solution:** Use `git worktree prune` to clear stale references, then `git branch -d` to delete branch. Physical dir may need manual removal after IDE restarts.
**Prevents:** Blocked branch cleanup on Windows when using worktree-based workflows
```

### Step 5: No commit yet — batch with other docs

---

## Task 3: Update IMPLEMENTATION_STATUS.md

**Files:**
- Modify: `docs/design/IMPLEMENTATION_STATUS.md`

### Step 1: Update header

```diff
-> **Last Updated:** 2026-02-26 | **Version:** QCLAW v2.2 Cavalry Edition | **M2 Paper Trading Ready + Frontend v2 + ML + AI Chat + Local CI**
+> **Last Updated:** 2026-02-28 | **Version:** QCLAW v2.3 Cavalry Edition | **M3 Live Trading Hardening + Frontend v2 + ML + AI Chat + Local CI**
```

### Step 2: Update test count rows

```diff
-| **Service Tests** | 569 (unit) + 69 (integration) = 638 (services only) |
+| **Service Tests** | 606 (unit) + 69 (integration) = 675 (services only) |
...
-| **Total Unit Tests** | 1,100 (verified by `scripts/ci-local.sh` in ~60s) |
+| **Total Unit Tests** | 1,402 (verified by `scripts/ci-local.sh` in ~35s) |
```

### Step 3: Add M3 section

After the "Local CI Pipeline" section (before "M2 Paper Trading Readiness"), add:

```markdown
### M3 Live Trading Hardening (2026-02-28)

Defense-in-depth hardening across 3 services for first real Fyers order. 5 tasks, 16 new tests, 13 files changed.

| Task | Service | What | Tests |
|------|---------|------|-------|
| FundsCache periodic update | forge | `_periodic_funds_fetch()` calls `adapter.get_funds()` every 15 min, falls through brokers | 3 |
| Engine daily P&L publisher | brain | `_publish_daily_pnl()` writes `engine:daily_pnl` to Redis DB 2 (5s throttle, 30s TTL) | 3 |
| OMS DailyLossGuard | forge | Reads `engine:daily_pnl`, fail-open on missing/error, fail-closed on confirmed loss > ₹50K limit | 6 |
| Proactive token refresh | scout | `IdentityService.start()` in processor, async refreshers registered per broker | 2 |
| Per-strategy halt/resume | forge | `POST /risk/strategies/{id}/halt\|resume` publishes to `killswitch:strategy` Redis channel | 2 |

**New Redis key**: `engine:daily_pnl` (DB 2, 30s TTL) — brain writes, forge reads
**New Redis channel**: `killswitch:strategy` — forge publishes halt/resume (brain listener pending M3+)
**Guard chain**: Now 11 steps (added `daily_loss_guard` after `broker_rate_limit`)
```

### Step 4: No commit yet — batch with other docs

---

## Task 4: Run CI Verification

### Step 1: Run ci-local.sh

```bash
cd /c/Users/shash/Documents/Algo/shashank-active-algo-24feb/shashank-algo-3-cursor/chetak-main-system
bash scripts/ci-local.sh --skip-frontend
```

Expected: ~935 Python tests pass (backend 246 + engine 314 + feed-proc 46 + simulation 56 + 10 packages 282 = ~944)

### Step 2: If CI fails, fix before proceeding

### Step 3: Record actual test count for the commit message

---

## Task 5: Run Docker Verification (if Docker is available)

### Step 1: Check if Docker stack is running

```bash
docker ps --format "table {{.Names}}\t{{.Status}}" 2>/dev/null | head -20
```

### Step 2: If running, run verify

```bash
bash scripts/docker-verify.sh --skip-build
```

### Step 3: If not running, skip Docker (note in commit message)

---

## Task 6: Commit All Doc Updates

### Step 1: Stage files

```bash
git add .specs/project/ROADMAP.md \
       .specs/project/STATE.md \
       docs/design/IMPLEMENTATION_STATUS.md \
       docs/plans/2026-02-28-m3-housekeeping-sweep.md
```

### Step 2: Commit

```bash
git commit -m "docs: sync ROADMAP, STATE, IMPLEMENTATION_STATUS with M3 hardening

M3 hardening merged (5 tasks, 16 tests). Updated:
- ROADMAP: M2→COMPLETE, M3→IN PROGRESS (~60%)
- STATE: AD-004 (daily loss guard), AD-005 (proactive refresh), L-008 (Windows worktree)
- IMPLEMENTATION_STATUS: v2.3, test counts 1100→1402, M3 section added

Co-Authored-By: Claude Opus 4.6 <noreply@anthropic.com>"
```

### Step 3: Verify clean status

```bash
git status
```
