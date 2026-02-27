# Docker Full-Stack Health Script — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Create `scripts/docker-verify.sh` — a single-command Docker stack verification script that orchestrates build, boot, health-wait, Kafka topic check, bootstrap, smoke test, log scan, and summary report, with `--docker` flag in `ci-local.sh` for CI integration.

**Architecture:** Single bash script (~200 lines) that reuses existing `build.sh`, `bootstrap.sh`, and `smoke-test-api.sh` as sub-steps, adding the missing glue: health-wait polling with timeout, Kafka topic verification, container log scanning for known error patterns, and a formatted summary report. Profile support (`--profile monitoring-full`) adjusts expected container counts.

**Tech Stack:** Bash, Docker Compose, existing Chetak scripts

---

## Task 1: Create `docker-verify.sh` — Argument Parsing & Colors

**Files:**
- Create: `scripts/docker-verify.sh`

**Step 1: Write the script skeleton with argument parsing**

Create `scripts/docker-verify.sh`:

```bash
#!/usr/bin/env bash
# =============================================================================
# Chetak Docker Full-Stack Verification
# =============================================================================
# Orchestrates: build → boot → health-wait → Kafka topics → bootstrap →
# smoke test → log check → report → optional teardown.
#
# Usage:
#   bash scripts/docker-verify.sh [OPTIONS]
#
# Options:
#   --skip-build         Skip image rebuild (assume images exist)
#   --skip-bootstrap     Skip bootstrap (assume already seeded)
#   --teardown           Bring stack down after verification
#   --password <pw>      Admin password (default: admin123)
#   --timeout <sec>      Max seconds to wait for healthy containers (default: 180)
#   --profile <name>     Docker Compose profile (monitoring-full, telegram)
#   --help               Show usage
#
# Exit codes:
#   0 = all checks passed
#   1 = one or more checks failed
# =============================================================================
set -euo pipefail

# ── Colors & helpers ─────────────────────────────────────────────
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
DIM='\033[2m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
COMPOSE_FILE="$PROJECT_ROOT/infrastructure/docker/docker-compose.yml"

# ── Defaults ─────────────────────────────────────────────────────
SKIP_BUILD=false
SKIP_BOOTSTRAP=false
TEARDOWN=false
PASSWORD="admin123"
TIMEOUT=180
PROFILE=""
PROFILE_FLAGS=""

# ── Stage tracking ───────────────────────────────────────────────
TOTAL_STAGES=0
PASSED_STAGES=0
FAILED_STAGES=0
WARNINGS=()
declare -a STAGE_NAMES=()
declare -a STAGE_RESULTS=()
declare -a STAGE_TIMES=()

# ── Argument parsing ─────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-build)     SKIP_BUILD=true; shift ;;
    --skip-bootstrap) SKIP_BOOTSTRAP=true; shift ;;
    --teardown)       TEARDOWN=true; shift ;;
    --password)       PASSWORD="$2"; shift 2 ;;
    --timeout)        TIMEOUT="$2"; shift 2 ;;
    --profile)        PROFILE="$2"; PROFILE_FLAGS="--profile $2"; shift 2 ;;
    -h|--help)
      echo "Usage: bash scripts/docker-verify.sh [OPTIONS]"
      echo ""
      echo "Options:"
      echo "  --skip-build         Skip image rebuild"
      echo "  --skip-bootstrap     Skip bootstrap seeding"
      echo "  --teardown           Bring stack down after verification"
      echo "  --password <pw>      Admin password (default: admin123)"
      echo "  --timeout <sec>      Health-wait timeout (default: 180)"
      echo "  --profile <name>     Docker Compose profile (monitoring-full, telegram)"
      echo "  --help               Show this help"
      exit 0
      ;;
    *) echo -e "${RED}Unknown option: $1${NC}"; exit 1 ;;
  esac
done

# ── Stage runner ─────────────────────────────────────────────────
run_stage() {
    local name="$1"
    shift
    TOTAL_STAGES=$((TOTAL_STAGES + 1))
    local num=$TOTAL_STAGES
    STAGE_NAMES+=("$name")
    echo ""
    echo -e "${CYAN}━━━ Stage $num: $name ━━━${NC}"
    local start=$SECONDS
    if "$@"; then
        local elapsed=$(( SECONDS - start ))
        STAGE_RESULTS+=("PASS")
        STAGE_TIMES+=("${elapsed}s")
        PASSED_STAGES=$((PASSED_STAGES + 1))
        echo -e "${GREEN}  Stage $num: $name ... PASS${NC} ${DIM}(${elapsed}s)${NC}"
    else
        local elapsed=$(( SECONDS - start ))
        STAGE_RESULTS+=("FAIL")
        STAGE_TIMES+=("${elapsed}s")
        FAILED_STAGES=$((FAILED_STAGES + 1))
        echo -e "${RED}  Stage $num: $name ... FAIL${NC} ${DIM}(${elapsed}s)${NC}"
    fi
}

skip_stage() {
    local name="$1"
    TOTAL_STAGES=$((TOTAL_STAGES + 1))
    STAGE_NAMES+=("$name")
    STAGE_RESULTS+=("SKIP")
    STAGE_TIMES+=("-")
    echo -e "${YELLOW}  Stage $TOTAL_STAGES: $name ... SKIP${NC}"
}

echo -e "${BOLD}=== Chetak Docker Full-Stack Verification ===${NC}"
echo -e "${DIM}$(date '+%Y-%m-%d %H:%M:%S')${NC}"
```

**Step 2: Make it executable and verify it parses args**

Run:
```bash
chmod +x scripts/docker-verify.sh
bash scripts/docker-verify.sh --help
```

Expected: Usage text prints and exits 0.

Run:
```bash
bash scripts/docker-verify.sh --skip-build --password test123 --timeout 60
```

Expected: Prints header "Chetak Docker Full-Stack Verification" with timestamp. No errors.

**Step 3: Commit**

```bash
git add scripts/docker-verify.sh
git commit -m "feat(scripts): docker-verify.sh skeleton with arg parsing and stage runner"
```

---

## Task 2: Add Stages 1-3 (Build, Boot, Health Wait)

**Files:**
- Modify: `scripts/docker-verify.sh`

**Step 1: Add the build, boot, and health-wait stage functions**

Append after the `echo` header line at the bottom of the file, replacing it:

```bash
# =============================================================================
# Container expectations by profile
# =============================================================================

# Containers that MUST report (healthy)
HEALTHY_CONTAINERS=(chetak-vault chetak-pulse chetak-herald chetak-forge chetak-scout chetak-brain chetak-arena chetak-visor chetak-watchtower chetak-mirror chetak-bugle)

# Containers that have no healthcheck — just need "Up" status
RUNNING_CONTAINERS=(chetak-rider chetak-guru chetak-scribe chetak-sentinel)

# One-shot init containers — must show "Exited (0)"
ONESHOT_CONTAINERS=(chetak-herald-init chetak-forge-init)

# Profile additions
if [[ "$PROFILE" == *"monitoring-full"* ]]; then
    HEALTHY_CONTAINERS+=(chetak-chronicle chetak-tracer)
    RUNNING_CONTAINERS+=(chetak-tracker)
fi
if [[ "$PROFILE" == *"telegram"* ]]; then
    RUNNING_CONTAINERS+=(chetak-messenger)
fi

EXPECTED_TOTAL=$(( ${#HEALTHY_CONTAINERS[@]} + ${#RUNNING_CONTAINERS[@]} + ${#ONESHOT_CONTAINERS[@]} ))

# =============================================================================
# Stage functions
# =============================================================================

stage_build() {
    bash "$PROJECT_ROOT/scripts/build.sh"
}

stage_boot() {
    docker compose -f "$COMPOSE_FILE" $PROFILE_FLAGS up -d
}

stage_health_wait() {
    local deadline=$(( SECONDS + TIMEOUT ))
    local all_ready=false

    echo "  Waiting up to ${TIMEOUT}s for $EXPECTED_TOTAL containers..."
    echo ""

    while [[ $SECONDS -lt $deadline ]]; do
        local healthy_ok=0
        local running_ok=0
        local oneshot_ok=0
        local not_ready=()

        # Check healthy containers
        for c in "${HEALTHY_CONTAINERS[@]}"; do
            local status
            status=$(docker inspect --format='{{.State.Health.Status}}' "$c" 2>/dev/null || echo "missing")
            if [[ "$status" == "healthy" ]]; then
                healthy_ok=$((healthy_ok + 1))
            else
                not_ready+=("$c ($status)")
            fi
        done

        # Check running-only containers (no healthcheck)
        for c in "${RUNNING_CONTAINERS[@]}"; do
            local state
            state=$(docker inspect --format='{{.State.Status}}' "$c" 2>/dev/null || echo "missing")
            if [[ "$state" == "running" ]]; then
                running_ok=$((running_ok + 1))
            else
                not_ready+=("$c ($state)")
            fi
        done

        # Check one-shot containers
        for c in "${ONESHOT_CONTAINERS[@]}"; do
            local state exit_code
            state=$(docker inspect --format='{{.State.Status}}' "$c" 2>/dev/null || echo "missing")
            exit_code=$(docker inspect --format='{{.State.ExitCode}}' "$c" 2>/dev/null || echo "-1")
            if [[ "$state" == "exited" && "$exit_code" == "0" ]]; then
                oneshot_ok=$((oneshot_ok + 1))
            else
                not_ready+=("$c ($state, exit=$exit_code)")
            fi
        done

        local total_ok=$((healthy_ok + running_ok + oneshot_ok))

        if [[ $total_ok -eq $EXPECTED_TOTAL ]]; then
            all_ready=true
            echo -e "  ${GREEN}All $EXPECTED_TOTAL containers ready.${NC}"
            echo "    Healthy: $healthy_ok  |  Running (no HC): $running_ok  |  Completed: $oneshot_ok"
            break
        fi

        local remaining=$(( deadline - SECONDS ))
        echo -e "  ${DIM}$total_ok/$EXPECTED_TOTAL ready (${remaining}s left)${NC}"
        sleep 5
    done

    if ! $all_ready; then
        echo -e "${RED}  TIMEOUT: Not all containers ready after ${TIMEOUT}s${NC}"
        echo "  Still not ready:"
        for item in "${not_ready[@]}"; do
            echo "    - $item"
        done
        return 1
    fi

    # Warn about containers without healthchecks
    if [[ ${#RUNNING_CONTAINERS[@]} -gt 0 ]]; then
        local names=""
        for c in "${RUNNING_CONTAINERS[@]}"; do
            names+="${c#chetak-}, "
        done
        WARNINGS+=("[INFO] Containers without health checks: ${names%, }")
    fi

    return 0
}

# =============================================================================
# Run stages
# =============================================================================
OVERALL_START=$SECONDS

if $SKIP_BUILD; then
    skip_stage "Build"
else
    run_stage "Build" stage_build
fi

run_stage "Boot" stage_boot
run_stage "Health Wait" stage_health_wait
```

**Step 2: Test the first 3 stages work (dry run without Docker)**

Run:
```bash
bash scripts/docker-verify.sh --skip-build --timeout 10 2>&1 | head -30
```

Expected: Stage 1 skipped, Stage 2 runs `docker compose up -d` (may fail if Docker not running — that's fine, confirms wiring works). If Docker IS running, it boots the stack and polls health.

**Step 3: Commit**

```bash
git add scripts/docker-verify.sh
git commit -m "feat(scripts): docker-verify stages 1-3 — build, boot, health-wait with timeout"
```

---

## Task 3: Add Stages 4-6 (Kafka Topics, Bootstrap, Smoke Test)

**Files:**
- Modify: `scripts/docker-verify.sh`

**Step 1: Add Kafka topic check, bootstrap, and smoke test stage functions**

Insert these functions BEFORE the "Run stages" section:

```bash
stage_kafka_topics() {
    local expected_topics=(
        "market-data.ticks"
        "market-data.dlq"
        "strategy.signals"
        "order-events"
        "audit-events"
        "risk.events"
        "trading.events.orders"
        "trading.events.positions"
        "trading.events.signals"
        "trading.events.risk"
        "trading.events.dlq"
    )
    local expected_count=${#expected_topics[@]}

    local actual
    actual=$(docker exec chetak-herald kafka-topics --bootstrap-server localhost:9092 --list 2>/dev/null) || {
        echo -e "${RED}  Could not list Kafka topics (herald not responding)${NC}"
        return 1
    }

    local found=0
    local missing=()
    for topic in "${expected_topics[@]}"; do
        if echo "$actual" | grep -qx "$topic"; then
            found=$((found + 1))
        else
            missing+=("$topic")
        fi
    done

    echo "  Kafka topics: $found/$expected_count found"

    if [[ ${#missing[@]} -gt 0 ]]; then
        echo -e "${RED}  Missing topics:${NC}"
        for t in "${missing[@]}"; do
            echo "    - $t"
        done
        return 1
    fi

    return 0
}

stage_bootstrap() {
    bash "$PROJECT_ROOT/scripts/bootstrap.sh" --password "$PASSWORD" --skip-market-data
}

stage_smoke_test() {
    bash "$PROJECT_ROOT/scripts/smoke-test-api.sh" --password "$PASSWORD"
}
```

**Step 2: Wire these into the "Run stages" section**

Append after the `run_stage "Health Wait" stage_health_wait` line:

```bash
run_stage "Kafka Topics" stage_kafka_topics

if $SKIP_BOOTSTRAP; then
    skip_stage "Bootstrap"
else
    run_stage "Bootstrap" stage_bootstrap
fi

run_stage "Smoke Test" stage_smoke_test
```

**Step 3: Commit**

```bash
git add scripts/docker-verify.sh
git commit -m "feat(scripts): docker-verify stages 4-6 — Kafka topics, bootstrap, smoke test"
```

---

## Task 4: Add Stage 7 (Log Check) + Stage 8 (Report) + Stage 9 (Teardown)

**Files:**
- Modify: `scripts/docker-verify.sh`

**Step 1: Add log check, report, and teardown**

Insert the log check function BEFORE the "Run stages" section:

```bash
stage_log_check() {
    # Check recent logs of key containers for known error patterns
    local fail_patterns='relation .* does not exist|CRITICAL|OOM|Killed'
    local warn_patterns='Connection refused|Traceback'
    local check_containers=(chetak-forge chetak-brain chetak-scout chetak-rider chetak-guru chetak-scribe chetak-sentinel chetak-arena)

    local errors_found=0

    for c in "${check_containers[@]}"; do
        local logs
        logs=$(docker logs --tail 50 "$c" 2>&1) || continue
        local short="${c#chetak-}"

        # Check FAIL patterns
        local fail_matches
        fail_matches=$(echo "$logs" | grep -cE "$fail_patterns" 2>/dev/null || true)
        if [[ "$fail_matches" -gt 0 ]]; then
            echo -e "  ${RED}[FAIL] $short: $fail_matches critical error(s)${NC}"
            echo "$logs" | grep -E "$fail_patterns" | head -3 | while read -r line; do
                echo "         $line"
            done
            errors_found=$((errors_found + fail_matches))
        fi

        # Check WARN patterns (informational only)
        local warn_matches
        warn_matches=$(echo "$logs" | grep -cE "$warn_patterns" 2>/dev/null || true)
        if [[ "$warn_matches" -gt 0 ]]; then
            WARNINGS+=("[WARN] $short: ${warn_matches}x warning pattern(s) in logs")
        fi
    done

    if [[ $errors_found -gt 0 ]]; then
        echo -e "  ${RED}$errors_found critical error(s) found in container logs${NC}"
        return 1
    fi

    echo -e "  ${GREEN}No critical errors in container logs${NC}"
    return 0
}
```

**Step 2: Wire log check into stages and add the report + teardown**

Append after `run_stage "Smoke Test" stage_smoke_test`:

```bash
run_stage "Log Check" stage_log_check

# =============================================================================
# Report
# =============================================================================
ELAPSED=$(( SECONDS - OVERALL_START ))

echo ""
echo -e "${BOLD}=== Chetak Docker Verification Report ===${NC}"
echo ""

for i in "${!STAGE_NAMES[@]}"; do
    local name="${STAGE_NAMES[$i]}"
    local result="${STAGE_RESULTS[$i]}"
    local time="${STAGE_TIMES[$i]}"
    case "$result" in
        PASS) echo -e "  ${GREEN}PASS${NC}  $name ${DIM}($time)${NC}" ;;
        FAIL) echo -e "  ${RED}FAIL${NC}  $name ${DIM}($time)${NC}" ;;
        SKIP) echo -e "  ${YELLOW}SKIP${NC}  $name" ;;
    esac
done

echo ""
echo -e "  Stages: ${GREEN}$PASSED_STAGES passed${NC}, ${RED}$FAILED_STAGES failed${NC}  |  Time: ${BOLD}${ELAPSED}s${NC}"

if [[ ${#WARNINGS[@]} -gt 0 ]]; then
    echo ""
    echo -e "  ${YELLOW}Warnings:${NC}"
    for w in "${WARNINGS[@]}"; do
        echo "    $w"
    done
fi

# =============================================================================
# Teardown (optional)
# =============================================================================
if $TEARDOWN; then
    echo ""
    echo -e "${CYAN}━━━ Teardown ━━━${NC}"
    docker compose -f "$COMPOSE_FILE" $PROFILE_FLAGS down
    echo -e "${DIM}  Stack brought down.${NC}"
fi

# =============================================================================
# Exit
# =============================================================================
echo ""
if [[ $FAILED_STAGES -eq 0 ]]; then
    echo -e "  ${GREEN}${BOLD}All stages passed.${NC}"
    exit 0
else
    echo -e "  ${RED}${BOLD}Verification failed — $FAILED_STAGES stage(s) need attention.${NC}"
    exit 1
fi
```

**Step 3: Test the complete script help and dry run**

Run:
```bash
bash scripts/docker-verify.sh --help
```

Expected: Full usage text with all 7 options.

Run (if Docker is available):
```bash
bash scripts/docker-verify.sh --skip-build --skip-bootstrap --timeout 30
```

Expected: Boots stack (or reuses running), waits for health, checks Kafka, skips bootstrap, runs smoke test, checks logs, prints report.

**Step 4: Commit**

```bash
git add scripts/docker-verify.sh
git commit -m "feat(scripts): docker-verify stages 7-9 — log check, report, teardown"
```

---

## Task 5: Add `--docker` Flag to `ci-local.sh`

**Files:**
- Modify: `scripts/ci-local.sh:28-51` (flags section)
- Modify: `scripts/ci-local.sh:234-267` (after frontend tests)

**Step 1: Add the `--docker` flag to argument parsing**

In `scripts/ci-local.sh`, at line 30, after `SKIP_FRONTEND=false`, add:

```bash
RUN_DOCKER=false
```

In the `for arg` loop (line 32-51), add a case before the `*` catch-all:

```bash
        --docker)       RUN_DOCKER=true ;;
```

In the `--help` output (lines 37-42), add:

```
      echo "  --docker          Run Docker full-stack verification as Stage 9"
```

**Step 2: Add Stage 9 after frontend tests**

After line 266 (the `fi` closing the frontend skip check), add:

```bash

    # Stage 9: Docker verification (optional)
    if $RUN_DOCKER; then
        stage_docker() {
            bash "$REPO_ROOT/scripts/docker-verify.sh" --skip-build --teardown --password "${CHETAK_ADMIN_PASSWORD:-admin123}" --timeout 180
        }
        run_stage 9 "Docker Verification" stage_docker
    fi
```

**Step 3: Update the header comment**

At line 8, change:
```bash
#   bash scripts/ci-local.sh              # Full pipeline (all 8 stages)
```
To:
```bash
#   bash scripts/ci-local.sh              # Full pipeline (all 8 stages)
#   bash scripts/ci-local.sh --docker     # All 8 stages + Docker verification (Stage 9)
```

**Step 4: Verify the flag is recognized**

Run:
```bash
bash scripts/ci-local.sh --help
```

Expected: Shows `--docker` option in usage.

**Step 5: Commit**

```bash
git add scripts/ci-local.sh
git commit -m "feat(scripts): add --docker flag to ci-local.sh for Docker verification stage"
```

---

## Task 6: Update deploy-check Skill to Reference docker-verify.sh

**Files:**
- Modify: `.claude/skills/deploy-check/SKILL.md`

**Step 1: Update the skill to use the new script**

Replace the contents of `.claude/skills/deploy-check/SKILL.md` with:

```markdown
---
name: deploy-check
description: Verify Docker stack health after rebuild — runs docker-verify.sh which checks containers (15 default, 18 monitoring-full, 16 telegram), Kafka topics, bootstrap, API smoke tests, and container logs
user-invocable: true
---

# Deploy Check

Run the automated Docker full-stack verification script.

## Quick Start

```bash
# Full verification (build + boot + verify + report)
bash scripts/docker-verify.sh

# Skip rebuild (faster — assume images exist)
bash scripts/docker-verify.sh --skip-build

# Skip rebuild + skip bootstrap (already seeded)
bash scripts/docker-verify.sh --skip-build --skip-bootstrap

# With monitoring stack
bash scripts/docker-verify.sh --profile monitoring-full

# Clean up after verification
bash scripts/docker-verify.sh --teardown

# Custom password + timeout
bash scripts/docker-verify.sh --password mypass --timeout 300
```

## What It Checks

| Stage | Check | Pass Criteria |
|-------|-------|---------------|
| 1 | Build images | `build.sh` exits 0 |
| 2 | Boot stack | `docker compose up -d` exits 0 |
| 3 | Health wait | All expected containers healthy/running within timeout |
| 4 | Kafka topics | All 11 topics exist in herald |
| 5 | Bootstrap | `bootstrap.sh --skip-market-data` exits 0 |
| 6 | Smoke test | All 31 API endpoints return HTTP 200 |
| 7 | Log check | No CRITICAL/OOM/relation-not-found in container logs |

## Expected Container Counts

- Default profile: 15 containers (11 healthy + 4 running-only) + 2 one-shot
- `--profile monitoring-full`: +3 (chronicle, tracker, tracer) = 18 + 2
- `--profile telegram`: +1 (messenger) = 16 + 2

## CI Integration

```bash
# Run full CI + Docker verification
bash scripts/ci-local.sh --docker
```

## Manual Checks (not automated)

These require human judgment and are not in the script:

- **gRPC health** (requires grpcurl): `grpcurl -plaintext localhost:50051 grpc.health.v1.Health/Check`
- **Broker SDK connections**: Require valid tokens in `.env`
- **E2E pipeline test**: tick → signal → order → fill flow
```

**Step 2: Commit**

```bash
git add .claude/skills/deploy-check/SKILL.md
git commit -m "docs: update deploy-check skill to reference docker-verify.sh"
```

---

## Task 7: Update CLAUDE.md Commands Section

**Files:**
- Modify: Root `CLAUDE.md` (Key Commands section)

**Step 1: Add docker-verify to Key Commands**

In the root `CLAUDE.md`, find the `## Key Commands` section. After the `# Docker full stack` block (after the `docker compose` line), add:

```bash
# Docker verification (full lifecycle)
bash scripts/docker-verify.sh                  # Build + boot + verify + report
bash scripts/docker-verify.sh --skip-build     # Verify running stack
bash scripts/docker-verify.sh --teardown       # Verify then bring down
bash scripts/ci-local.sh --docker              # CI + Docker verification
```

**Step 2: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: add docker-verify.sh to CLAUDE.md Key Commands"
```

---

## Summary

| Task | Type | Files | Time |
|------|------|-------|------|
| 1: Script skeleton + args | Create | 1 new | 15m |
| 2: Build + Boot + Health Wait | Feature | 1 modify | 25m |
| 3: Kafka + Bootstrap + Smoke | Feature | 1 modify | 15m |
| 4: Log Check + Report + Teardown | Feature | 1 modify | 20m |
| 5: CI integration (`--docker`) | Feature | 1 modify | 10m |
| 6: Deploy-check skill update | Docs | 1 modify | 5m |
| 7: CLAUDE.md update | Docs | 1 modify | 5m |
| **TOTAL** | | **2 new/modified** | **~1.5h** |

---

## Verification

After all tasks complete:

```bash
# Verify script parses correctly
bash scripts/docker-verify.sh --help

# Verify CI flag works
bash scripts/ci-local.sh --help | grep docker

# If Docker is available — full verification:
bash scripts/docker-verify.sh --skip-build --password admin123

# If Docker is NOT available — lint check only:
bash -n scripts/docker-verify.sh && echo "Syntax OK"
```
