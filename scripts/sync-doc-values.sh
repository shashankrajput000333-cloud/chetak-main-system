#!/usr/bin/env bash
# =============================================================================
# Doc Values Sync — Chetak Trading Platform
# =============================================================================
# Auto-generates CLAUDE.md tables from code/config. Eliminates manual drift.
#
# Usage:
#   bash scripts/sync-doc-values.sh              # Update CLAUDE.md in-place
#   bash scripts/sync-doc-values.sh --check      # Exit 1 if tables are stale (CI mode)
#   bash scripts/sync-doc-values.sh --diff       # Show what would change
#   bash scripts/sync-doc-values.sh --counts-only # Only collect & display test counts
#   bash scripts/sync-doc-values.sh --help
# =============================================================================
set -eu

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
DIM='\033[2m'
RESET='\033[0m'

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

MODE="update"
for arg in "$@"; do
    case "$arg" in
        --check)       MODE="check" ;;
        --diff)        MODE="diff" ;;
        --counts-only) MODE="counts" ;;
        --help|-h)
            echo "Usage: bash scripts/sync-doc-values.sh [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --check       Exit 1 if CLAUDE.md tables are stale (for CI)"
            echo "  --diff        Show differences without updating"
            echo "  --counts-only Only collect and display test counts"
            echo "  --help        Show this help"
            exit 0
            ;;
        *) echo -e "${RED}Unknown option: $arg${RESET}"; exit 1 ;;
    esac
done

FAILED=0

# ==== Stage 1: Collect test counts ====
echo -e "${CYAN}${BOLD}Stage 1: Collecting test counts...${RESET}"
TABLE_OUTPUT=$(python3 "$REPO_ROOT/scripts/helpers/collect_test_counts.py" --table 2>&1) || {
    echo -e "${YELLOW}WARNING: Could not collect test counts (pytest not available?)${RESET}"
    echo -e "${DIM}$TABLE_OUTPUT${RESET}"
    TABLE_OUTPUT=""
}

if [ "$MODE" = "counts" ]; then
    if [ -n "$TABLE_OUTPUT" ]; then
        echo "$TABLE_OUTPUT"
    else
        echo -e "${RED}No test counts collected.${RESET}"
    fi
    exit 0
fi

# ==== Stage 2: Parse docker-compose for services ====
echo -e "${CYAN}${BOLD}Stage 2: Parsing docker-compose.yml...${RESET}"
COMPOSE_OUTPUT=$(python3 "$REPO_ROOT/scripts/helpers/parse_docker_compose.py" --json 2>&1) || {
    echo -e "${YELLOW}WARNING: Could not parse docker-compose.yml${RESET}"
    COMPOSE_OUTPUT=""
}

if [ -n "$COMPOSE_OUTPUT" ]; then
    SERVICE_COUNT=$(echo "$COMPOSE_OUTPUT" | python3 -c "import sys,json; print(len(json.load(sys.stdin)))" 2>/dev/null || echo "?")
    echo -e "  Found ${GREEN}${SERVICE_COUNT}${RESET} services"
fi

# ==== Stage 3: Update CLAUDE.md ====
if [ -n "$TABLE_OUTPUT" ]; then
    echo -e "${CYAN}${BOLD}Stage 3: Updating CLAUDE.md...${RESET}"

    case "$MODE" in
        check)
            echo "$TABLE_OUTPUT" | python3 "$REPO_ROOT/scripts/helpers/update_claude_tables.py" --check
            RESULT=$?
            if [ $RESULT -ne 0 ]; then
                echo -e "${RED}CLAUDE.md is stale. Run: bash scripts/sync-doc-values.sh${RESET}"
                FAILED=1
            else
                echo -e "${GREEN}CLAUDE.md is up to date.${RESET}"
            fi
            ;;
        diff)
            echo "$TABLE_OUTPUT" | python3 "$REPO_ROOT/scripts/helpers/update_claude_tables.py" --diff
            ;;
        update)
            echo "$TABLE_OUTPUT" | python3 "$REPO_ROOT/scripts/helpers/update_claude_tables.py" --update
            echo -e "${GREEN}CLAUDE.md updated.${RESET}"
            ;;
    esac
else
    echo -e "${YELLOW}Skipping CLAUDE.md update (no test count data).${RESET}"
fi

# ==== Summary ====
echo ""
if [ $FAILED -ne 0 ]; then
    echo -e "${RED}${BOLD}Doc sync check FAILED.${RESET}"
    exit 1
else
    echo -e "${GREEN}${BOLD}Doc sync complete.${RESET}"
fi
