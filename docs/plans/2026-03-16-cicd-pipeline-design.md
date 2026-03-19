# Chetak CI/CD Pipeline - Design Document

> Status: DESIGN (not implemented yet)
> Author: Claude session 2026-03-16
> Research: 2 rounds of Perplexity deep research on production trading CI/CD

## Summary

GitHub Actions CI (lint + 3200 tests) -> Build images -> Push to GHCR -> SSH deploy to VPS (sequential restart) -> Smoke test -> Telegram alert.

Deploy window: 16:05-17:00 IST only (post-settlement). Forbidden: 09:15-16:05 IST.

## Key Decisions

- CI: GitHub Actions (free tier, ~900 min/month of 2000 limit)
- CD: SSH deploy script Phase 1, Kamal Phase 2
- Registry: GHCR private (not DockerHub)
- Secrets: GitHub Secrets -> .env on VPS
- Rollback: Docker image tags + graceful pause + compose down/up

## Critical Risks (from Research)

1. PostgreSQL connection exhaustion on restart (8 services x 5 conn = 40, max 100)
2. Container health check false positives (returns 200 but pool not ready)
3. Kafka consumer rebalance stalls orders 30s on brain restart
4. Disk full during Docker build (/var/lib/docker)
5. Rollback corrupts state (new Redis keys, old code reads stale)
6. Database migration locks table during trading

## Deployment Windows (NSE)

- BEST: 16:05-17:00 IST (post-settlement)
- ACCEPTABLE: 22:00-06:00 IST (overnight)
- WEEKEND: Sat-Sun anytime (major changes)
- FORBIDDEN: 09:15-16:05 IST (trading + settlement)

## Implementation Sequence

1. Create .github/workflows/ci.yml (2h)
2. Create scripts/deploy-to-vps.sh (2h)
3. Create scripts/deploy-guard.py - market hours block (30min)
4. Create scripts/rollback.sh (1h)
5. Set up GHCR image push (1h)
6. Clone repo to VPS /opt/chetak (30min)
7. First deploy + smoke test (2h)
8. Document in SERVER.md (30min)
Total: ~10 hours

## Full design details

See Perplexity research saved in session memory. Key documents:
- infrastructure/vps/SERVER.md (server state)
- scripts/ci-local.sh (existing local CI)
- scripts/pre-live-check.sh (existing readiness checks)
- scripts/smoke-test-api.sh (existing smoke tests)


---

## REVISED PLAN (Round 2 Research)

> Critical correction: CI runs on every push. CD is MANUAL with approval gates.

### CI vs CD Separation

```
Every Push:     lint -> tests -> build (no deploy, no image push)
Tagged Release: lint -> tests -> build -> push to GHCR -> WAIT for manual approval
Manual Deploy:  workflow_dispatch -> market-hours guard -> pre-deploy gates -> deploy -> smoke test
```

### Deploy Trigger: Manual workflow_dispatch + GitHub Environments

```yaml
# .github/workflows/deploy.yml
name: Deploy to Production
on:
  workflow_dispatch:
    inputs:
      version:
        description: "Version tag (e.g., v2.4.1)"
        required: true
      services:
        description: "Services to deploy (all / brain / forge / visor)"
        default: "all"
      confirm:
        description: "Type DEPLOY to confirm"
        required: true

jobs:
  deploy:
    runs-on: ubuntu-latest
    environment: production  # Requires manual approval in GitHub UI
    if: github.event.inputs.confirm == 'DEPLOY'
    steps:
      - name: Market hours guard
        run: python scripts/deploy-guard.py
      - name: Deploy
        run: bash scripts/deploy-to-vps.sh ${{ github.event.inputs.version }}
```

### Versioning: SemVer for releases, git SHA for CI images

| Tag | When | Purpose |
|-----|------|---------|
| `chetak/brain:abc123f` | Every CI build | Track exact commit |
| `chetak/brain:v2.4.1` | Manual release tag | Production deployment |
| `chetak/brain:latest` | NEVER for production | Development only |

### Pre-Deploy Validation Gates

1. All 3200+ tests pass (CI)
2. Backtest regression check (Sharpe not degraded > 5%)
3. Risk config verification (loss limits, position limits sane)
4. Database migration dry-run (Alembic upgrade --sql)
5. Market-hours guard (block 09:00-16:05 IST)
6. Manual approval click in GitHub UI

### Stateful Service Deploy Strategy

Infrastructure (vault, pulse, herald) - NEVER restart during deploy unless forced.
Code services only: brain, forge, scout, rider, guru, visor, arena.

```bash
# deploy-to-vps.sh (revised)
# 1. NEVER restart: vault, pulse, herald (stateful infra)
# 2. Restart workers first (no external traffic): rider, guru, scribe, sentinel
# 3. Restart services in reverse dependency order: scout -> forge -> brain -> visor
# 4. Wait for health check between each service
```

### Disaster Recovery

| Data | Backup Method | Frequency | RTO |
|------|--------------|-----------|-----|
| TimescaleDB | pg_dump + WAL archiving | Daily full + continuous WAL | 15 min |
| Redis | AOF + BGSAVE | Continuous + hourly snapshot | 5 min |
| Kafka | Topic retention (7 days) | Built-in | 0 (replay) |
| .env + configs | Git (encrypted) + VPS /root/.env | On change | 5 min |
| Docker volumes | rsync to backup location | Daily | 30 min |

### Paper Trading as Staging

Instead of a separate staging environment:
1. Deploy to production with ENGINE_PAPER_MODE=true
2. Run for 24 hours minimum
3. Verify: signals generated, orders published, fills processed, PnL tracking
4. Only then: switch to ENGINE_PAPER_MODE=false (live)

This is what small quant firms actually do - paper trading IS the staging environment.

### Observability During Deploy

Watch for 5 minutes after deploy:
- Order fill rate (must stay > 95%)
- Tick latency (must stay < 5ms)
- Error rate (must stay < 0.1%)
- Memory usage (no container > 80% limit)
- Connection count (DB pool not exhausted)

Auto-rollback trigger: any metric breaches threshold for > 2 minutes.

### Implementation Priority (Revised)

| Priority | Task | Effort |
|----------|------|--------|
| P0 | .github/workflows/ci.yml (tests on every push) | 2h |
| P0 | .github/workflows/deploy.yml (manual dispatch + approval) | 2h |
| P0 | scripts/deploy-guard.py (market hours block) | 30min |
| P0 | scripts/deploy-to-vps.sh (sequential restart) | 2h |
| P1 | scripts/rollback.sh (graceful pause + revert) | 1h |
| P1 | Daily DB backup cron on VPS | 1h |
| P2 | Backtest regression gate in CI | 3h |
| P2 | GHCR image push on tagged release | 1h |
| P3 | Telegram deploy notifications | 1h |

---

## ROUND 3: Opus 4.6 Deep Self-Review (12 Gaps Found)

### Architecture (Corrected)

```
EVERY PUSH to any branch (GitHub Actions CI, automatic):
  Run scripts/ci-local.sh (reuse existing — single source of truth)
  NO Docker builds, NO image push, NO deploy
  Notify on FAILURE only (Telegram)

TAGGED RELEASE (git tag v2.4.1, manual):
  Full CI + build deps-base + 8 service images + push to GHCR
  Images tagged: ghcr.io/user/chetak-brain:v2.4.1 + :sha

DEPLOY (workflow_dispatch, deliberate human action):
  Input form: version dropdown + service selector + type DEPLOY
  GitHub Environment approval gate (forced second look)
  Market-hours guard (block 09:00-16:05 IST, emergency override with --force)
  Pre-deploy: DB backup, Alembic check (upgrade + downgrade roundtrip)
  SSH to VPS: docker compose pull (images from GHCR, no build on server)
  Sequential restart: workers -> visor -> brain (drain 30s) -> forge (drain 30s) -> scout
  Health check gate between each service (service_healthy condition)
  Post-deploy: smoke-test-api.sh + 5-min metrics watch
  Notify: Telegram success/failure
  NEVER auto-rollback during trading — alert only, human decides
```

### Corrections from Self-Review

| # | Gap | Fix |
|---|-----|-----|
| 1 | CI cant pip install shared packages | CI runs `scripts/ci-local.sh` which handles package deps |
| 2 | Duplicated CI logic | Single source: `ci-local.sh` for both local and GitHub Actions |
| 3 | Docker build on every push wastes CI time | Build images ONLY on tagged releases (v*) |
| 4 | Restart order wrong | Reverse startup: workers -> visor -> brain -> forge -> scout |
| 5 | No graceful drain | `docker compose stop -t 30` (30s grace for in-flight work) |
| 6 | .env management undefined | .env lives on VPS only, deploy script never touches it |
| 7 | No branch strategy | master=production, develop=integration, feature=PRs |
| 8 | No migration rollback | CI tests `alembic downgrade -1 && upgrade head` roundtrip |
| 9 | Auto-rollback dangerous for trading | Alert only, no auto-rollback during market hours |
| 10 | No emergency hot-fix path | --force flag with EMERGENCY confirmation, audit logged |
| 11 | Build location ambiguous | Build in CI (GHCR), VPS only pulls — no build on server |
| 12 | No CI failure notification | Telegram alert on test failure, not just deploy failure |

### Branch Strategy

```
feature/* ──PR──> develop ──PR──> master ──tag v2.4.1──> deploy
    │                │                │
    CI (tests)       CI (tests)       CI (tests) + build images
    NO deploy        NO deploy        GHCR push, await manual deploy
```

### Service Restart Order (Corrected)

```bash
# Phase 1: Auxiliary (no trading impact)
docker compose stop -t 10 rider guru scribe sentinel arena
docker compose up -d rider guru scribe sentinel arena

# Phase 2: Frontend (users see brief blip)
docker compose stop -t 10 visor
docker compose up -d visor

# Phase 3: Strategy Engine (drain signals + orders first)
docker compose stop -t 30 brain   # 30s grace: flush fills, save positions
# Wait for brain health check
docker compose up -d brain
sleep 30  # Wait for warmup + health

# Phase 4: OMS (drain pending orders first)
docker compose stop -t 30 forge   # 30s grace: complete in-flight orders
docker compose up -d forge
sleep 15  # Wait for guard chain init

# Phase 5: Feed Processor (last — tick stream is most critical)
docker compose stop -t 15 scout   # 15s grace: flush Kafka writes
docker compose up -d scout

# NEVER restart during deploy: vault, pulse, herald
```

### Emergency Hot-Fix Path

```bash
# scripts/deploy-to-vps.sh --force
if [[ "$1" == "--force" ]]; then
  echo "EMERGENCY DEPLOY — market hours override"
  echo "Type EMERGENCY to confirm:"
  read confirm
  [[ "$confirm" != "EMERGENCY" ]] && exit 1
  echo "$(date) EMERGENCY deploy by $(whoami)" >> /opt/chetak/deploy-audit.log
  # Skip market-hours guard, proceed with deploy
fi
```

### .env Policy

```
LOCAL DEVELOPMENT: .env in repo root (git-ignored)
VPS PRODUCTION:    /opt/chetak/.env (manually managed, never in Git)
CI:                GitHub Secrets (for build-time secrets only)

Deploy script NEVER writes .env. If env vars need updating:
1. SSH to VPS manually
2. Edit /opt/chetak/.env
3. docker compose up -d (picks up new env)
```

### Rollback Policy (Corrected)

```
DURING MARKET HOURS (09:15-15:30):
  - Auto-rollback: DISABLED (too dangerous)
  - Alert via Telegram if metrics breach
  - Human decides: rollback vs fix-forward vs kill-switch

OUTSIDE MARKET HOURS:
  - Auto-rollback: ENABLED if ALL health checks fail for 3 minutes
  - Rollback = docker compose pull previous-tag && docker compose up -d

ALWAYS before rollback:
  1. Pause brain (docker compose pause brain) — stop new signals
  2. Wait 30s for in-flight orders to complete
  3. Snapshot Redis (BGSAVE) + note current positions
  4. Then rollback
```

### Implementation Priority (Final)

| Priority | Task | Effort | Notes |
|----------|------|--------|-------|
| P0 | `.github/workflows/ci.yml` | 1h | Runs `ci-local.sh`, notify on failure |
| P0 | `.github/workflows/release.yml` | 2h | On tag v*, build + push to GHCR |
| P0 | `.github/workflows/deploy.yml` | 2h | workflow_dispatch + Environment approval |
| P0 | `scripts/deploy-to-vps.sh` | 3h | Sequential restart, drain, health checks, --force |
| P0 | `scripts/deploy-guard.py` | 30min | Market hours + emergency override |
| P1 | `scripts/rollback.sh` | 1h | Pause brain, snapshot, revert |
| P1 | VPS: daily DB backup cron | 1h | pg_dump + retention policy |
| P1 | Branch protection rules | 30min | master requires PR, develop is default |
| P2 | Backtest regression gate | 3h | Sharpe comparison in CI |
| P2 | Alembic roundtrip test in CI | 1h | downgrade -1 && upgrade head |
| P3 | Telegram CI failure alerts | 30min | Webhook on test failure |
| **Total** | | **~17h** | |
