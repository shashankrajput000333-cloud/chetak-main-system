#!/usr/bin/env bash
# =============================================================================
# Chetak Local CI Pipeline
# =============================================================================
# Replicates GitHub CI jobs 1-5 locally. Runs in ~35s using installed deps.
#
# Usage:
#   bash scripts/ci-local.sh              # Full pipeline (all 8 stages)
#   bash scripts/ci-local.sh --lint-only  # Lint + QCLAW only (stages 1-2)
#   bash scripts/ci-local.sh --skip-frontend  # Python-only (stages 1-7)
#   bash scripts/ci-local.sh --docker     # All 8 stages + Docker verification (Stage 9)
#   bash scripts/ci-local.sh --help       # Show usage
# =============================================================================
set -euo pipefail

# ---- Colors ----------------------------------------------------------------
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
DIM='\033[2m'
RESET='\033[0m'

# ---- Resolve repo root (works from any subdirectory) -----------------------
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# ---- Flags -----------------------------------------------------------------
LINT_ONLY=false
SKIP_FRONTEND=true  # Frontend archived 2026-03-23 — new UI pending integration
RUN_DOCKER=false

for arg in "$@"; do
    case "$arg" in
        --lint-only)    LINT_ONLY=true ;;
        --skip-frontend) SKIP_FRONTEND=true ;;
        --docker)       RUN_DOCKER=true ;;
        --help|-h)
            echo "Usage: bash scripts/ci-local.sh [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --lint-only       Run lint + QCLAW audit only (stages 1-2)"
            echo "  --skip-frontend   Skip frontend tests (Python-only, stages 1-7)"
            echo "  --docker          Run Docker full-stack verification as Stage 9"
            echo "  --help, -h        Show this help"
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $arg${RESET}"
            echo "Run with --help for usage."
            exit 1
            ;;
    esac
done

# ---- State -----------------------------------------------------------------
FAILED=0
PASS_COUNT=0
FAIL_COUNT=0
SKIP_COUNT=0
TOTAL_TESTS=0
declare -a STAGE_NAMES=()
declare -a STAGE_RESULTS=()
declare -a STAGE_TIMES=()
START_TIME=$SECONDS

# ---- Helpers ---------------------------------------------------------------
run_stage() {
    local stage_num="$1"
    local stage_name="$2"
    shift 2

    STAGE_NAMES+=("$stage_name")
    echo ""
    echo -e "${CYAN}━━━ Stage $stage_num: $stage_name ━━━${RESET}"

    local stage_start=$SECONDS
    if "$@"; then
        local elapsed=$(( SECONDS - stage_start ))
        STAGE_RESULTS+=("PASS")
        STAGE_TIMES+=("${elapsed}s")
        PASS_COUNT=$((PASS_COUNT + 1))
        echo -e "${GREEN}  ✓ $stage_name passed${RESET} ${DIM}(${elapsed}s)${RESET}"
    else
        local elapsed=$(( SECONDS - stage_start ))
        STAGE_RESULTS+=("FAIL")
        STAGE_TIMES+=("${elapsed}s")
        FAIL_COUNT=$((FAIL_COUNT + 1))
        FAILED=1
        echo -e "${RED}  ✗ $stage_name FAILED${RESET} ${DIM}(${elapsed}s)${RESET}"
    fi
}

skip_stage() {
    local stage_name="$1"
    STAGE_NAMES+=("$stage_name")
    STAGE_RESULTS+=("SKIP")
    STAGE_TIMES+=("-")
    SKIP_COUNT=$((SKIP_COUNT + 1))
    echo -e "${YELLOW}  ⊘ $stage_name skipped${RESET}"
}

count_tests() {
    # Extract test count from pytest output (last line: "N passed" or "N passed, M warnings")
    local output
    output=$("$@" 2>&1) || true
    local count
    count=$(echo "$output" | grep -oE '[0-9]+ passed' | grep -oE '[0-9]+' | tail -1)
    if [[ -n "$count" ]]; then
        TOTAL_TESTS=$((TOTAL_TESTS + count))
    fi
}

# ---- Stage 1: Lint ---------------------------------------------------------
stage_lint() {
    ruff check --config pyproject.toml services/ packages/
}

# ---- Stage 2: QCLAW Audit --------------------------------------------------
stage_qclaw() {
    python scripts/ci_audit.py
}

# ---- Stage 2.5: Contract Tests ---------------------------------------------
stage_contracts() {
    cd "$REPO_ROOT"
    local output
    output=$(python -m pytest tests/contract/ -v --tb=short 2>&1) || { echo "$output"; return 1; }
    local count=$(echo "$output" | grep -oE '[0-9]+ passed' | grep -oE '[0-9]+' | tail -1)
    [[ -n "$count" ]] && TOTAL_TESTS=$((TOTAL_TESTS + count))
    echo "$output" | tail -3
}

# ---- Stage 3: Backend Tests (forge) ----------------------------------------
stage_backend() {
    cd "$REPO_ROOT/services/backend"
    local output
    output=$(python -m pytest tests/ -v --ignore=tests/integration --tb=short 2>&1) || { echo "$output"; cd "$REPO_ROOT"; return 1; }
    local count=$(echo "$output" | grep -oE '[0-9]+ passed' | grep -oE '[0-9]+' | tail -1)
    [[ -n "$count" ]] && TOTAL_TESTS=$((TOTAL_TESTS + count))
    echo "$output" | tail -3
    cd "$REPO_ROOT"
}

# ---- Stage 4: Strategy Engine Tests (brain) --------------------------------
stage_engine() {
    cd "$REPO_ROOT/services/strategy-engine"
    local output
    output=$(python -m pytest tests/ -v --tb=short 2>&1) || { echo "$output"; cd "$REPO_ROOT"; return 1; }
    local count=$(echo "$output" | grep -oE '[0-9]+ passed' | grep -oE '[0-9]+' | tail -1)
    [[ -n "$count" ]] && TOTAL_TESTS=$((TOTAL_TESTS + count))
    echo "$output" | tail -3
    cd "$REPO_ROOT"
}

# ---- Stage 5: Package Tests ------------------------------------------------
stage_packages() {
    local pkg_failed=0
    local packages=(
        chetak-models
        chetak-config-common
        chetak-features
        chetak-strategies
        chetak-broker-common
        chetak-risk-common
        chetak-analytics-common
        chetak-events
        chetak-infra-common
        chetak-projections
    )

    for pkg in "${packages[@]}"; do
        local pkg_dir="$REPO_ROOT/packages/$pkg"
        if [[ -d "$pkg_dir/tests" ]]; then
            echo -e "  ${DIM}Testing $pkg...${RESET}"
            local output
            output=$(cd "$pkg_dir" && python -m pytest tests/ -v --tb=short 2>&1)
            local exit_code=$?
            local count=$(echo "$output" | grep -oE '[0-9]+ passed' | grep -oE '[0-9]+' | tail -1)
            [[ -n "$count" ]] && TOTAL_TESTS=$((TOTAL_TESTS + count))
            if [[ $exit_code -ne 0 ]]; then
                echo -e "    ${RED}FAIL: $pkg${RESET}"
                echo "$output" | tail -5
                pkg_failed=1
            else
                echo -e "    ${GREEN}ok${RESET} ($count passed)"
            fi
        fi
    done

    return $pkg_failed
}

# ---- Stage 6: Feed Processor Tests (scout) ---------------------------------
stage_feed() {
    cd "$REPO_ROOT/services/feed-processor"
    local output
    output=$(python -m pytest tests/ -v --tb=short 2>&1) || { echo "$output"; cd "$REPO_ROOT"; return 1; }
    local count=$(echo "$output" | grep -oE '[0-9]+ passed' | grep -oE '[0-9]+' | tail -1)
    [[ -n "$count" ]] && TOTAL_TESTS=$((TOTAL_TESTS + count))
    echo "$output" | tail -3
    cd "$REPO_ROOT"
}

# ---- Stage 7: Simulation Tests (arena) -------------------------------------
stage_simulation() {
    cd "$REPO_ROOT/services/simulation"
    local output
    output=$(python -m pytest tests/ -v --tb=short 2>&1) || { echo "$output"; cd "$REPO_ROOT"; return 1; }
    local count=$(echo "$output" | grep -oE '[0-9]+ passed' | grep -oE '[0-9]+' | tail -1)
    [[ -n "$count" ]] && TOTAL_TESTS=$((TOTAL_TESTS + count))
    echo "$output" | tail -3
    cd "$REPO_ROOT"
}

# ---- Stage 8: Frontend Tests (visor) ---------------------------------------
stage_frontend() {
    cd "$REPO_ROOT/services/frontend"
    local output exit_code=0
    output=$(npx vitest run 2>&1) || exit_code=$?
    # Extract test count even if vitest exits non-zero (e.g., unhandled rejection warnings)
    local count
    count=$(echo "$output" | grep -oE 'Tests[[:space:]]+[0-9]+ passed' | grep -oE '[0-9]+' | head -1)
    if [[ -z "$count" ]]; then
        count=$(echo "$output" | grep -oE '[0-9]+ passed' | grep -oE '[0-9]+' | tail -1)
    fi
    [[ -n "$count" ]] && TOTAL_TESTS=$((TOTAL_TESTS + count))
    # If all tests passed but vitest exits non-zero (e.g., unhandled rejection from MSW teardown),
    # check individual "Tests" line for failures (NOT "Test Files" — teardown errors mark files
    # as failed even when all individual test cases pass)
    if [[ $exit_code -ne 0 ]]; then
        local tests_line failed_count
        tests_line=$(echo "$output" | grep 'Tests ' | grep -v 'Test Files' | head -1)
        failed_count=$(echo "$tests_line" | grep -oE '[0-9]+ failed' | grep -oE '[0-9]+' | head -1)
        if [[ -z "$failed_count" || "$failed_count" == "0" ]] && [[ -n "$count" && "$count" -gt 0 ]]; then
            echo "$output" | tail -5
            echo -e "  ${YELLOW}(vitest exit=$exit_code — unhandled rejection warning, all $count tests passed)${RESET}"
            cd "$REPO_ROOT"
            return 0
        fi
        echo "$output" | tail -10
        cd "$REPO_ROOT"
        return 1
    fi
    echo "$output" | tail -5
    cd "$REPO_ROOT"
}

# =============================================================================
# Run Pipeline
# =============================================================================
echo -e "${BOLD}Chetak Local CI Pipeline${RESET}"
echo -e "${DIM}$(date '+%Y-%m-%d %H:%M:%S')${RESET}"
echo ""

# Stages 1-2: Always run
run_stage 1 "Lint (ruff)" stage_lint
run_stage 2 "QCLAW Audit" stage_qclaw

run_stage "2.5" "Contract Tests" stage_contracts

if $LINT_ONLY; then
    # Skip all test stages
    skip_stage "Backend Tests"
    skip_stage "Engine Tests"
    skip_stage "Package Tests"
    skip_stage "Feed Tests"
    skip_stage "Simulation Tests"
    skip_stage "Frontend Tests"
else
    # Stages 3-7: Python tests
    run_stage 3 "Backend Tests" stage_backend
    run_stage 4 "Engine Tests" stage_engine
    run_stage 5 "Package Tests" stage_packages
    run_stage 6 "Feed Tests" stage_feed
    run_stage 7 "Simulation Tests" stage_simulation

    # Stage 8: Frontend
    if $SKIP_FRONTEND; then
        skip_stage "Frontend Tests"
    else
        run_stage 8 "Frontend Tests" stage_frontend
    fi

    # Stage 9: Docker verification (optional)
    if $RUN_DOCKER; then
        stage_docker() {
            bash "$REPO_ROOT/scripts/docker-verify.sh" --skip-build --teardown --password "${CHETAK_ADMIN_PASSWORD:-admin123}" --timeout 180
        }
        run_stage 9 "Docker Verification" stage_docker
    fi
fi

# =============================================================================
# Summary
# =============================================================================
ELAPSED=$(( SECONDS - START_TIME ))

echo ""
echo -e "${BOLD}━━━ Summary ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${RESET}"
echo ""

# Print each stage result
for i in "${!STAGE_NAMES[@]}"; do
    local_name="${STAGE_NAMES[$i]}"
    local_result="${STAGE_RESULTS[$i]}"
    local_time="${STAGE_TIMES[$i]}"

    case "$local_result" in
        PASS) echo -e "  ${GREEN}✓${RESET} $local_name ${DIM}($local_time)${RESET}" ;;
        FAIL) echo -e "  ${RED}✗${RESET} $local_name ${DIM}($local_time)${RESET}" ;;
        SKIP) echo -e "  ${YELLOW}⊘${RESET} $local_name ${DIM}(skipped)${RESET}" ;;
    esac
done

echo ""
echo -e "  Tests run: ${BOLD}$TOTAL_TESTS${RESET}  |  Time: ${BOLD}${ELAPSED}s${RESET}"
echo -e "  Stages: ${GREEN}$PASS_COUNT passed${RESET}, ${RED}$FAIL_COUNT failed${RESET}, ${YELLOW}$SKIP_COUNT skipped${RESET}"

if [[ $FAILED -eq 0 ]]; then
    echo ""
    echo -e "  ${GREEN}${BOLD}All checks passed.${RESET}"
    exit 0
else
    echo ""
    echo -e "  ${RED}${BOLD}CI failed — fix issues above before pushing.${RESET}"
    exit 1
fi
