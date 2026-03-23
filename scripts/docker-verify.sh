#!/usr/bin/env bash
# =============================================================================
# Chetak Docker Full-Stack Verification
# =============================================================================
# Orchestrates a 7-stage Docker verification: build, boot, health wait,
# Kafka topics, bootstrap, API smoke test, and log check.
#
# Usage:
#   bash scripts/docker-verify.sh                    # Full verification
#   bash scripts/docker-verify.sh --skip-build       # Skip image build
#   bash scripts/docker-verify.sh --skip-bootstrap   # Skip bootstrap seed
#   bash scripts/docker-verify.sh --teardown         # docker compose down after
#   bash scripts/docker-verify.sh --password <pw>    # Admin password (default: admin123)
#   bash scripts/docker-verify.sh --timeout <sec>    # Health wait timeout (default: 180)
#   bash scripts/docker-verify.sh --profile <name>   # Docker Compose profile
#   bash scripts/docker-verify.sh --help             # Show usage
#
# Exit codes: 0 = all passed, 1 = any failed
# =============================================================================
set -euo pipefail

# ---- Colors ----------------------------------------------------------------
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
DIM='\033[2m'
NC='\033[0m'

# ---- Resolve repo root -----------------------------------------------------
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
COMPOSE_FILE="$PROJECT_ROOT/infrastructure/docker/docker-compose.yml"

# ---- Defaults ---------------------------------------------------------------
SKIP_BUILD=false
SKIP_BOOTSTRAP=false
TEARDOWN=false
PASSWORD="admin123"
TIMEOUT=180
PROFILE_FLAGS=""

# ---- Argument parsing -------------------------------------------------------
while [[ $# -gt 0 ]]; do
    case "$1" in
        --skip-build)      SKIP_BUILD=true; shift ;;
        --skip-bootstrap)  SKIP_BOOTSTRAP=true; shift ;;
        --teardown)        TEARDOWN=true; shift ;;
        --password)        PASSWORD="${2:?--password requires a value}"; shift 2 ;;
        --timeout)         TIMEOUT="${2:?--timeout requires a value}"; shift 2 ;;
        --profile)         PROFILE_FLAGS="$PROFILE_FLAGS --profile ${2:?--profile requires a value}"; shift 2 ;;
        --help|-h)
            echo "Usage: bash scripts/docker-verify.sh [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --skip-build       Skip Docker image build (Stage 1)"
            echo "  --skip-bootstrap   Skip bootstrap seed (Stage 5)"
            echo "  --teardown         Run docker compose down after verification"
            echo "  --password <pw>    Admin password (default: admin123)"
            echo "  --timeout <sec>    Health wait timeout in seconds (default: 180)"
            echo "  --profile <name>   Docker Compose profile (repeatable)"
            echo "  --help, -h         Show this help"
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            echo "Run with --help for usage."
            exit 1
            ;;
    esac
done

# ---- Container categories ---------------------------------------------------
HEALTHY_CONTAINERS=(vault pulse herald forge scout brain arena watchtower mirror)
# NOTE: visor (frontend) archived 2026-03-23 — remove from healthcheck list
RUNNING_CONTAINERS=(rider guru scribe sentinel)
ONESHOT_CONTAINERS=(herald-init forge-init)

# Profile additions
if [[ "$PROFILE_FLAGS" == *"monitoring-full"* ]]; then
    HEALTHY_CONTAINERS+=(chronicle tracer flower)
    RUNNING_CONTAINERS+=(tracker celery-exporter)
fi
# Telegram profile archived 2026-03-23
# if [[ "$PROFILE_FLAGS" == *"telegram"* ]]; then
#     RUNNING_CONTAINERS+=(messenger)
# fi

# ---- State ------------------------------------------------------------------
FAILED=0
PASS_COUNT=0
FAIL_COUNT=0
SKIP_COUNT=0
declare -a STAGE_NAMES=()
declare -a STAGE_RESULTS=()
declare -a STAGE_TIMES=()
declare -a WARNINGS=()
START_TIME=$SECONDS

# ---- Helpers ----------------------------------------------------------------
run_stage() {
    local stage_num="$1"
    local stage_name="$2"
    shift 2

    STAGE_NAMES+=("$stage_name")
    echo ""
    echo -e "${CYAN}━━━ Stage $stage_num: $stage_name ━━━${NC}"

    local stage_start=$SECONDS
    if "$@"; then
        local elapsed=$(( SECONDS - stage_start ))
        STAGE_RESULTS+=("PASS")
        STAGE_TIMES+=("${elapsed}s")
        PASS_COUNT=$((PASS_COUNT + 1))
        echo -e "${GREEN}  ✓ $stage_name passed${NC} ${DIM}(${elapsed}s)${NC}"
    else
        local elapsed=$(( SECONDS - stage_start ))
        STAGE_RESULTS+=("FAIL")
        STAGE_TIMES+=("${elapsed}s")
        FAIL_COUNT=$((FAIL_COUNT + 1))
        FAILED=1
        echo -e "${RED}  ✗ $stage_name FAILED${NC} ${DIM}(${elapsed}s)${NC}"
    fi
}

skip_stage() {
    local stage_name="$1"
    STAGE_NAMES+=("$stage_name")
    STAGE_RESULTS+=("SKIP")
    STAGE_TIMES+=("-")
    SKIP_COUNT=$((SKIP_COUNT + 1))
    echo -e "${YELLOW}  ⊘ $stage_name skipped${NC}"
}

# ---- Stage functions --------------------------------------------------------

stage_build() {
    bash "$PROJECT_ROOT/scripts/build.sh"
}

stage_boot() {
    docker compose -f "$COMPOSE_FILE" $PROFILE_FLAGS up -d
}

stage_health_wait() {
    local elapsed=0
    local poll_interval=5

    echo "  Waiting for containers (timeout: ${TIMEOUT}s)..."

    while [[ $elapsed -lt $TIMEOUT ]]; do
        local all_ready=true
        declare -a not_ready=()

        # Check healthy containers
        for name in "${HEALTHY_CONTAINERS[@]}"; do
            local status
            status=$(docker inspect --format='{{.State.Health.Status}}' "chetak-$name" 2>/dev/null || echo "missing")
            if [[ "$status" != "healthy" ]]; then
                all_ready=false
                not_ready+=("$name($status)")
            fi
        done

        # Check running-only containers
        for name in "${RUNNING_CONTAINERS[@]}"; do
            local status
            status=$(docker inspect --format='{{.State.Status}}' "chetak-$name" 2>/dev/null || echo "missing")
            if [[ "$status" != "running" ]]; then
                all_ready=false
                not_ready+=("$name($status)")
            fi
        done

        # Check one-shot containers
        for name in "${ONESHOT_CONTAINERS[@]}"; do
            local status exit_code
            status=$(docker inspect --format='{{.State.Status}}' "chetak-$name" 2>/dev/null || echo "missing")
            exit_code=$(docker inspect --format='{{.State.ExitCode}}' "chetak-$name" 2>/dev/null || echo "1")
            if [[ "$status" != "exited" || "$exit_code" != "0" ]]; then
                all_ready=false
                not_ready+=("$name($status,exit=$exit_code)")
            fi
        done

        if $all_ready; then
            echo -e "  ${GREEN}All containers ready after ${elapsed}s${NC}"
            # Warn about running-only containers (no healthcheck)
            for name in "${RUNNING_CONTAINERS[@]}"; do
                WARNINGS+=("$name has no healthcheck (running-only)")
            done
            return 0
        fi

        echo -e "  ${DIM}[${elapsed}s] Waiting: ${not_ready[*]}${NC}"
        sleep "$poll_interval"
        elapsed=$((elapsed + poll_interval))
    done

    echo -e "  ${RED}Timeout after ${TIMEOUT}s. Not ready:${NC}"
    # Final check to report what's still not ready
    for name in "${HEALTHY_CONTAINERS[@]}"; do
        local status
        status=$(docker inspect --format='{{.State.Health.Status}}' "chetak-$name" 2>/dev/null || echo "missing")
        if [[ "$status" != "healthy" ]]; then
            echo -e "    ${RED}$name: $status${NC}"
        fi
    done
    for name in "${RUNNING_CONTAINERS[@]}"; do
        local status
        status=$(docker inspect --format='{{.State.Status}}' "chetak-$name" 2>/dev/null || echo "missing")
        if [[ "$status" != "running" ]]; then
            echo -e "    ${RED}$name: $status${NC}"
        fi
    done
    for name in "${ONESHOT_CONTAINERS[@]}"; do
        local status exit_code
        status=$(docker inspect --format='{{.State.Status}}' "chetak-$name" 2>/dev/null || echo "missing")
        exit_code=$(docker inspect --format='{{.State.ExitCode}}' "chetak-$name" 2>/dev/null || echo "1")
        if [[ "$status" != "exited" || "$exit_code" != "0" ]]; then
            echo -e "    ${RED}$name: $status (exit=$exit_code)${NC}"
        fi
    done
    return 1
}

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

    local actual
    actual=$(docker exec chetak-herald kafka-topics --bootstrap-server localhost:9092 --list 2>/dev/null)

    local missing=()
    for topic in "${expected_topics[@]}"; do
        if ! echo "$actual" | grep -qx "$topic"; then
            missing+=("$topic")
        fi
    done

    if [[ ${#missing[@]} -eq 0 ]]; then
        echo "  All ${#expected_topics[@]} Kafka topics present."
        return 0
    else
        echo -e "  ${RED}Missing ${#missing[@]} topics:${NC}"
        for t in "${missing[@]}"; do
            echo "    - $t"
        done
        return 1
    fi
}

stage_bootstrap() {
    bash "$PROJECT_ROOT/scripts/bootstrap.sh" --password "$PASSWORD" --skip-market-data
}

stage_smoke_test() {
    bash "$PROJECT_ROOT/scripts/smoke-test-api.sh" --password "$PASSWORD"
}

stage_log_check() {
    local services=(forge brain scout rider guru scribe sentinel arena)
    local fail_patterns='relation .* does not exist|CRITICAL|OOM|Killed'
    local warn_patterns='Connection refused|Traceback'
    local stage_failed=false

    for svc in "${services[@]}"; do
        local logs
        logs=$(docker logs --tail 50 "chetak-$svc" 2>&1 || true)

        # Check FAIL patterns
        local fail_match
        fail_match=$(echo "$logs" | grep -E "$fail_patterns" || true)
        if [[ -n "$fail_match" ]]; then
            echo -e "  ${RED}FAIL pattern in $svc:${NC}"
            echo "$fail_match" | head -3 | sed 's/^/    /'
            stage_failed=true
        fi

        # Check WARN patterns
        local warn_match
        warn_match=$(echo "$logs" | grep -E "$warn_patterns" || true)
        if [[ -n "$warn_match" ]]; then
            local count
            count=$(echo "$warn_match" | wc -l | tr -d ' ')
            WARNINGS+=("$svc: $count warning-level log line(s)")
        fi
    done

    if $stage_failed; then
        return 1
    fi
    echo "  No critical log patterns found."
    return 0
}

# =============================================================================
# Run Pipeline
# =============================================================================
echo -e "${BOLD}Chetak Docker Full-Stack Verification${NC}"
echo -e "${DIM}$(date '+%Y-%m-%d %H:%M:%S')${NC}"

# Stage 1: Build
if $SKIP_BUILD; then
    skip_stage "Build"
else
    run_stage 1 "Build" stage_build
fi

# Stage 2: Boot
run_stage 2 "Boot" stage_boot

# Stage 3: Health Wait
run_stage 3 "Health Wait" stage_health_wait

# Stage 4: Kafka Topics
run_stage 4 "Kafka Topics" stage_kafka_topics

# Stage 5: Bootstrap
if $SKIP_BOOTSTRAP; then
    skip_stage "Bootstrap"
else
    run_stage 5 "Bootstrap" stage_bootstrap
fi

# Stage 6: Smoke Test
run_stage 6 "Smoke Test" stage_smoke_test

# Stage 7: Log Check
run_stage 7 "Log Check" stage_log_check

# =============================================================================
# Report
# =============================================================================
ELAPSED=$(( SECONDS - START_TIME ))

echo ""
echo -e "${BOLD}━━━ Summary ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo ""

for i in "${!STAGE_NAMES[@]}"; do
    name="${STAGE_NAMES[$i]}"
    result="${STAGE_RESULTS[$i]}"
    time="${STAGE_TIMES[$i]}"

    case "$result" in
        PASS) echo -e "  ${GREEN}✓${NC} $name ${DIM}($time)${NC}" ;;
        FAIL) echo -e "  ${RED}✗${NC} $name ${DIM}($time)${NC}" ;;
        SKIP) echo -e "  ${YELLOW}⊘${NC} $name ${DIM}(skipped)${NC}" ;;
    esac
done

echo ""
echo -e "  Stages: ${GREEN}$PASS_COUNT passed${NC}, ${RED}$FAIL_COUNT failed${NC}, ${YELLOW}$SKIP_COUNT skipped${NC}"
echo -e "  Total elapsed: ${BOLD}${ELAPSED}s${NC}"

# Warnings
if [[ ${#WARNINGS[@]} -gt 0 ]]; then
    echo ""
    echo -e "  ${YELLOW}Warnings:${NC}"
    for w in "${WARNINGS[@]}"; do
        echo -e "    ${YELLOW}-${NC} $w"
    done
fi

# =============================================================================
# Teardown (optional)
# =============================================================================
if $TEARDOWN; then
    echo ""
    echo -e "${CYAN}━━━ Teardown ━━━${NC}"
    docker compose -f "$COMPOSE_FILE" $PROFILE_FLAGS down
    echo -e "${GREEN}  Stack torn down.${NC}"
fi

# =============================================================================
# Exit
# =============================================================================
echo ""
if [[ $FAILED -eq 0 ]]; then
    echo -e "  ${GREEN}${BOLD}All stages passed.${NC}"
    exit 0
else
    echo -e "  ${RED}${BOLD}Verification failed — check stages above.${NC}"
    exit 1
fi
