# Docker Full-Stack Verification — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix Docker configuration bugs found by static audit — startup races, dependency version splits, code consistency issues — then rebuild and verify the full stack.

**Architecture:** No new services or features. This is a config-hardening pass: fix docker-compose dependency ordering, align package versions across 5 services, fix 2 code consistency issues.

**Tech Stack:** Docker Compose, Python requirements.txt, YAML

---

## Task 1: Fix Rider/Guru Missing forge-init Dependency (DC-1, DC-2)

**Why:** `rider` (Celery worker) and `guru` (ML worker) can start before `forge-init` completes DB migrations. On cold boot, Celery tasks hit non-existent tables (`market_data.ohlcv_1m`, `analytics.trade_journal`, etc.) and crash. The failure is intermittent — depends on timing between vault healthcheck and Alembic migration speed.

**Files:**
- Modify: `infrastructure/docker/docker-compose.yml:380-388` (rider depends_on)
- Modify: `infrastructure/docker/docker-compose.yml:415-423` (guru depends_on)

**Step 1: Add forge-init dependency to rider**

In `infrastructure/docker/docker-compose.yml`, find the `rider` service `depends_on` block (line 380). After `herald-init: condition: service_completed_successfully` (line 387-388), add:

```yaml
      forge-init:
        condition: service_completed_successfully
```

**Step 2: Add forge-init dependency to guru**

In the same file, find the `guru` service `depends_on` block (line 415). After `herald-init: condition: service_completed_successfully` (line 422-423), add:

```yaml
      forge-init:
        condition: service_completed_successfully
```

**Step 3: Verify YAML syntax**

Run: `python -c "import yaml; yaml.safe_load(open('infrastructure/docker/docker-compose.yml'))" && echo "YAML OK"`

Expected: `YAML OK`

**Step 4: Commit**

```bash
git add infrastructure/docker/docker-compose.yml
git commit -m "fix(infra): add forge-init dependency to rider and guru (DC-1, DC-2)"
```

---

## Task 2: Align prometheus-client Version (R-1)

**Why:** Forge uses `prometheus-client==0.24.1`, all other 4 services use `0.21.0`. The deps-base image pre-installs shared packages that may transitively pull prometheus-client. When a service then pins a different version, pip's resolver may produce inconsistent installs. Standardize on `0.21.0` (the version used by 4/5 services).

**Files:**
- Modify: `services/backend/requirements/base.txt:19`

**Step 1: Downgrade forge prometheus-client**

In `services/backend/requirements/base.txt`, change line 19:

```
# Before:
prometheus-client==0.24.1

# After:
prometheus-client==0.21.0
```

**Step 2: Verify no forge code uses 0.24-only APIs**

Run: `cd services/backend && grep -r "prometheus_client" src/ --include="*.py" | head -20`

Expected: Standard metric usage (`Counter`, `Histogram`, `Gauge`, `generate_latest`) — all available in 0.21.0.

**Step 3: Run forge tests**

Run: `cd services/backend && pytest tests/ -v`

Expected: 235 passed

**Step 4: Commit**

```bash
git add services/backend/requirements/base.txt
git commit -m "fix(deps): align prometheus-client to 0.21.0 across all services (R-1)"
```

---

## Task 3: Align orjson and lz4 Versions (R-2, R-5)

**Why:** `orjson` and `lz4` have minor version splits across services. While not causing wire-format incompatibility, this creates confusion and potential subtle behavioral differences. Align to the newer versions already in use by some services.

**Files:**
- Modify: `services/feed-processor/requirements.txt:8` (orjson 3.10.0 -> 3.11.7)
- Modify: `services/simulation/requirements.txt:18` (orjson 3.10.0 -> 3.11.7)
- Modify: `services/strategy-engine/requirements.txt:18` (orjson 3.10.0 -> 3.11.7)
- Modify: `services/feed-processor/requirements.txt:18` (lz4 4.3.0 -> 4.3.3)

**Step 1: Update orjson in 3 services**

In `services/feed-processor/requirements.txt`, change line 8:
```
orjson==3.11.7
```

In `services/simulation/requirements.txt`, change line 18:
```
orjson==3.11.7
```

In `services/strategy-engine/requirements.txt`, change line 18:
```
orjson==3.11.7
```

**Step 2: Update lz4 in scout**

In `services/feed-processor/requirements.txt`, change line 18:
```
lz4==4.3.3
```

**Step 3: Run affected test suites**

Run: `cd services/feed-processor && pytest tests/ -v`
Expected: 44 passed

Run: `cd services/strategy-engine && pytest tests/ -v`
Expected: 311 passed

Run: `cd services/simulation && pytest tests/ -v`
Expected: 56 passed

**Step 4: Commit**

```bash
git add services/feed-processor/requirements.txt services/simulation/requirements.txt services/strategy-engine/requirements.txt
git commit -m "fix(deps): align orjson to 3.11.7 and lz4 to 4.3.3 across all services (R-2, R-5)"
```

---

## Task 4: Fix Code Consistency Issues (CL-2, CL-5)

**Why:** Two minor code consistency issues found during audit: a duplicate comment number in daily_orchestrator.py and a missing attribute declaration in gateway.py.

**Files:**
- Modify: `services/strategy-engine/src/lifecycle/daily_orchestrator.py:322`
- Modify: `services/backend/src/oms/gateway.py:87`

**Step 1: Fix comment numbering in daily_orchestrator.py**

At line 322, change:
```python
# Before:
        # 10. Refresh fundamental data cache

# After:
        # 12. Refresh fundamental data cache
```

**Step 2: Declare _cancel_listener_task in gateway.py.__init__**

At line 87, change:
```python
# Before:
        self._update_listener_task: asyncio.Task | None = None

# After:
        self._update_listener_task: asyncio.Task | None = None
        self._cancel_listener_task: asyncio.Task | None = None
```

**Step 3: Run affected tests**

Run: `cd services/strategy-engine && pytest tests/ -v`
Expected: 311 passed

Run: `cd services/backend && pytest tests/ -v`
Expected: 235 passed

**Step 4: Commit**

```bash
git add services/strategy-engine/src/lifecycle/daily_orchestrator.py services/backend/src/oms/gateway.py
git commit -m "fix: comment numbering in daily_orchestrator + declare _cancel_listener_task (CL-2, CL-5)"
```

---

## Task 5: Update Infrastructure CLAUDE.md (Documentation Sync)

**Why:** The infrastructure CLAUDE.md resource limits table was stale (herald is 2.0 CPU / 4G, not 1.0 / 2G). Now that we've fixed rider/guru deps, verify the boot order docs match reality.

**Files:**
- Modify: `infrastructure/CLAUDE.md` (resource limits table)

**Step 1: Update resource limits table**

In `infrastructure/CLAUDE.md`, update the Resource Limits table to match actual docker-compose.yml values:

```markdown
| Container | CPU | Memory | Why |
|-----------|-----|--------|-----|
| vault | 2.0 | 4G | TimescaleDB needs memory for shared_buffers |
| pulse | 1.0 | 1G | Redis maxmemory 1gb + AOF |
| herald | 2.0 | 4G | Kafka KRaft consensus + log replication |
| brain | 2.0 | 2G | Strategy evaluation + ML inference |
| guru | 2.0 | 4G | ML training (GPU not configured in dev) |
| rider | 2.0 | 2G | Celery worker + HistoricalWriter |
| forge | 2.0 | 2G | OMS + API + WebSocket relay |
| arena | 2.0 | 2G | Simulation + backtesting |
| scribe | 1.0 | 1G | Projection consumer |
| sentinel | 0.5 | 512M | Compliance monitoring |
| visor | 0.5 | 512M | Nginx frontend proxy |
```

**Step 2: Commit**

```bash
git add infrastructure/CLAUDE.md
git commit -m "docs(infra): update resource limits table to match actual docker-compose values"
```

---

## Task 6: Docker Build and Boot Verification (Phase B)

**Why:** With all config fixes committed, rebuild Docker images to verify the hardening PR + config fixes produce a bootable stack.

**Step 1: Rebuild all images**

Run: `./scripts/build.sh`

Expected: All images build successfully. Watch for:
- deps-base: all 11 shared packages install cleanly
- forge: `prometheus-client==0.21.0` installs (not 0.24.1)
- scout: `orjson==3.11.7` and `lz4==4.3.3` install
- brain: `orjson==3.11.7` installs

**Step 2: Boot stack**

Run: `docker compose -f infrastructure/docker/docker-compose.yml up -d`

Expected: 15 containers start. Verify boot order:
1. vault, pulse, herald (Tier 1)
2. herald-init (Tier 2)
3. forge-init (Tier 3)
4. forge, scout, brain, arena (Tier 4)
5. rider, guru, scribe, sentinel (Tier 5 — now correctly gated by forge-init)
6. visor (Tier 6)

**Step 3: Wait for health and verify**

Run: `docker ps --format "table {{.Names}}\t{{.Status}}" | grep -E "(healthy|unhealthy|starting)"`

Expected: 15 containers, all `(healthy)` after ~60s.

**Step 4: Run bootstrap**

Run: `bash scripts/bootstrap.sh --password admin123`

Expected: 7 steps complete (admin user, strategies, instruments, market data, Redis mappings, verification).

**Step 5: Run smoke test**

Run: `bash scripts/smoke-test-api.sh`

Expected: 30/30 endpoints pass.

**Step 6: Check rider/guru logs for migration timing**

Run: `docker logs chetak-rider 2>&1 | head -30`
Run: `docker logs chetak-guru 2>&1 | head -30`

Expected: NO `relation does not exist` errors. Rider should show Celery worker startup AFTER forge-init completes.

**Step 7: Verify Kafka topics exist**

Run: `docker exec chetak-herald kafka-topics --bootstrap-server localhost:9092 --list`

Expected: All 11 topics from CLAUDE.md Kafka Topics Reference.

---

## Summary

| Task | Type | Files Changed | Time |
|------|------|---------------|------|
| 1: rider/guru forge-init dep | Fix (DC-1/DC-2) | 1 | 5m |
| 2: prometheus-client alignment | Fix (R-1) | 1 | 10m |
| 3: orjson + lz4 alignment | Fix (R-2/R-5) | 3 | 15m |
| 4: Code consistency | Fix (CL-2/CL-5) | 2 | 10m |
| 5: Infrastructure docs | Docs | 1 | 5m |
| 6: Docker build + boot | Verify | 0 | 45m |
| **TOTAL** | | **8 files** | **~1.5h** |

---

## Verification

After Tasks 1-5 (code changes):

```bash
# Run lint
ruff check services/ packages/

# Run test suites affected by changes
cd services/backend && pytest tests/ -v        # 235 expected
cd services/strategy-engine && pytest tests/ -v # 311 expected
cd services/feed-processor && pytest tests/ -v  # 44 expected
cd services/simulation && pytest tests/ -v      # 56 expected
```

After Task 6 (Docker verification):

```bash
# Container health
docker ps --format "table {{.Names}}\t{{.Status}}" | grep healthy | wc -l
# Expected: 15

# Smoke test
bash scripts/smoke-test-api.sh
# Expected: 30/30 passed
```
