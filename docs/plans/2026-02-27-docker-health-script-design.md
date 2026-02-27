# Docker Full-Stack Health Script — Design

## Goal

Single-command Docker stack verification: build → boot → health-wait → Kafka topics → bootstrap → smoke test → log check → report. Replaces 5+ manual commands with one idempotent script. CI-ready.

## Context

After platform hardening (PR #24) and static config fixes (DC-1/2, R-1/2/5, CL-2/5), the Docker stack needs a repeatable automated verification workflow. Currently, verifying requires manually running `build.sh`, `docker compose up`, waiting, `bootstrap.sh`, `smoke-test-api.sh`, and inspecting logs — error-prone and not CI-integrated.

## Script: `scripts/docker-verify.sh`

### Interface

```
Usage:
  bash scripts/docker-verify.sh [OPTIONS]

Options:
  --skip-build         Skip image rebuild (assume images exist)
  --skip-bootstrap     Skip bootstrap (assume already seeded)
  --teardown           Bring stack down after verification
  --password <pw>      Admin password (default: admin123)
  --timeout <sec>      Max wait for all containers healthy (default: 180)
  --profile <name>     Docker Compose profile (monitoring-full, telegram)
  --help               Show usage

Exit codes:
  0 = all checks passed
  1 = one or more checks failed
```

### 9-Stage Flow

| Stage | Name | What it does | Skippable? |
|-------|------|-------------|------------|
| 1 | Build | `scripts/build.sh` | `--skip-build` |
| 2 | Boot | `docker compose up -d` (with optional `--profile`) | — |
| 3 | Health Wait | Poll `docker ps` every 5s, timeout configurable | — |
| 4 | Kafka Topics | `kafka-topics --list` inside herald, verify all 11 | — |
| 5 | Bootstrap | `scripts/bootstrap.sh --skip-market-data` | `--skip-bootstrap` |
| 6 | Smoke Test | `scripts/smoke-test-api.sh` | — |
| 7 | Log Check | Scan logs for known error patterns | — |
| 8 | Report | Summary table with pass/fail per stage | — |
| 9 | Teardown | `docker compose down` | Only with `--teardown` |

### Container Categories

**Healthy containers** (must show `(healthy)` in `docker ps`):
- vault, pulse, herald, forge, scout, brain, arena, visor
- watchtower, mirror, bugle

**Running-only containers** (no health check, check `Up` status):
- rider, guru, scribe, sentinel

**One-shot containers** (must show `Exited (0)`):
- herald-init, forge-init

**Profile-dependent additions:**
- `monitoring-full`: +chronicle (healthy), tracker (running), tracer (healthy)
- `telegram`: +messenger (running)

### Health Wait Logic

```
Poll every 5s for up to --timeout seconds:
  1. Check all one-shot containers have Exited (0)
  2. Check all healthy-expected containers show (healthy)
  3. Check all running-only containers show Up
  4. If all satisfied → PASS
  5. If timeout → FAIL, report which containers aren't ready
```

Containers without health checks (rider, guru, scribe, sentinel, tracker, messenger) are checked for `Up` status and noted as "running (no healthcheck)" in the report — not a failure.

### Log Check Patterns

| Pattern | Severity | Containers | Meaning |
|---------|----------|-----------|---------|
| `relation .* does not exist` | FAIL | rider, guru | DB migration incomplete |
| `CRITICAL` | FAIL | all | Critical error |
| `OOM\|Killed` | FAIL | all | Memory limit exceeded |
| `Connection refused` | WARN | forge, brain, scout | Transient boot race |
| `Traceback` | WARN | all | Python exception |

WARN items are reported but don't cause exit code 1. FAIL items do.

Log window: last 50 lines per container (covers boot phase without overwhelming output).

### CI Integration

Add optional `--docker` flag to `ci-local.sh`:

```bash
bash scripts/ci-local.sh --docker   # Existing 8 stages + docker-verify as Stage 9
```

The `--docker` flag:
1. Appends docker-verify as Stage 9 after all unit tests pass
2. Uses `--skip-build` if a `--quick` sub-flag is passed (assume images exist)
3. Always uses `--teardown` in CI mode to clean up
4. Inherits the same exit code (0/1) reporting as other stages

Default CI (`bash scripts/ci-local.sh`) remains unchanged — fast, no Docker needed.

### Report Format

```
=== Chetak Docker Verification Report ===

  Stage 1: Build ............... PASS (45s)
  Stage 2: Boot ................ PASS (3s)
  Stage 3: Health Wait ......... PASS (52s) — 15/15 containers ready
  Stage 4: Kafka Topics ........ PASS — 11/11 topics found
  Stage 5: Bootstrap ........... PASS (8s)
  Stage 6: Smoke Test .......... PASS — 31/31 endpoints
  Stage 7: Log Check ........... PASS — 0 errors, 2 warnings

  RESULT: 7/7 stages passed ✓

  Warnings:
    [WARN] forge: 1x "Connection refused" (line 12) — transient during boot

  Containers without health checks:
    rider, guru, scribe, sentinel — running but not health-checked
```

## Non-Goals

- No E2E pipeline testing (tick → signal → order → fill)
- No broker SDK connection verification
- No new container health checks (rider/guru remain unchecked)
- No data integrity checks beyond bootstrap seed verification
- No performance benchmarking

## Dependencies

- Docker + Docker Compose installed
- Existing scripts: `build.sh`, `bootstrap.sh`, `smoke-test-api.sh`
- `curl`, `grep`, `awk` (standard Unix tools, available in Git Bash)
- Kafka container must expose `kafka-topics` binary

## Estimated Size

- `scripts/docker-verify.sh`: ~200 lines
- `ci-local.sh` modification: ~15 lines (--docker flag + Stage 9)
- Total: ~215 lines new/modified code
