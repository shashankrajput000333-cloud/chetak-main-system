#!/usr/bin/env bash
# =============================================================================
# Archive Deprecation Header — Chetak Trading Platform
# =============================================================================
# Adds a deprecation banner to all AI-generated archive docs (194 files).
# Idempotent: skips files that already have the header.
#
# Usage:
#   bash scripts/archive-deprecation.sh          # Add headers (idempotent)
#   bash scripts/archive-deprecation.sh --verify  # Check only, don't modify
#   bash scripts/archive-deprecation.sh --help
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
ARCHIVE_DIR="$REPO_ROOT/docs/archive/ai-generated"

HEADER='> **ARCHIVED** — This document reflects early exploration (2024–2025), not current implementation. For current state, see `CLAUDE.md` and `docs/TECHNICAL_SPEC.md`.'

VERIFY_ONLY=false
for arg in "$@"; do
    case "$arg" in
        --verify)  VERIFY_ONLY=true ;;
        --help|-h)
            echo "Usage: bash scripts/archive-deprecation.sh [OPTIONS]"
            echo ""
            echo "Options:"
            echo "  --verify   Check which files need headers (don't modify)"
            echo "  --help     Show this help"
            exit 0
            ;;
        *) echo -e "${RED}Unknown option: $arg${RESET}"; exit 1 ;;
    esac
done

if [ ! -d "$ARCHIVE_DIR" ]; then
    echo -e "${RED}ERROR: Archive directory not found: $ARCHIVE_DIR${RESET}"
    exit 1
fi

TOTAL=0
UPDATED=0
SKIPPED=0
MISSING=0

while IFS= read -r file; do
    TOTAL=$((TOTAL + 1))
    if head -1 "$file" | grep -q "ARCHIVED"; then
        SKIPPED=$((SKIPPED + 1))
    elif [ "$VERIFY_ONLY" = true ]; then
        MISSING=$((MISSING + 1))
        echo -e "  ${YELLOW}NEEDS HEADER${RESET}: ${file#"$REPO_ROOT/"}"
    else
        {
            echo "$HEADER"
            echo ""
            cat "$file"
        } > "$file.tmp"
        mv "$file.tmp" "$file"
        UPDATED=$((UPDATED + 1))
        echo -e "  ${GREEN}✓${RESET} ${file#"$REPO_ROOT/"}"
    fi
done < <(find "$ARCHIVE_DIR" -name "*.md" -type f | sort)

echo ""
echo -e "${BOLD}Archive Deprecation Summary${RESET}"
echo -e "  Total files:   $TOTAL"
if [ "$VERIFY_ONLY" = true ]; then
    echo -e "  Already done:  ${GREEN}$SKIPPED${RESET}"
    echo -e "  Need header:   ${YELLOW}$MISSING${RESET}"
    [ "$MISSING" -gt 0 ] && exit 1
else
    echo -e "  Updated:       ${GREEN}$UPDATED${RESET}"
    echo -e "  Skipped:       ${DIM}$SKIPPED (already had header)${RESET}"
fi
echo -e "${GREEN}Done.${RESET}"
