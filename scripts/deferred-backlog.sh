#!/usr/bin/env bash
# =============================================================================
# Deferred Work Backlog Scanner — Chetak Trading Platform
# =============================================================================
# Scans docs and source code for DEFERRED, TODO, FIXME, PENDING items.
# Reports with age (days since documented) and color-coded urgency.
#
# Usage:
#   bash scripts/deferred-backlog.sh                  # Print to stdout
#   bash scripts/deferred-backlog.sh --age 14         # Flag items >14d (default 30d)
#   bash scripts/deferred-backlog.sh --output FILE    # Save to file
#   bash scripts/deferred-backlog.sh --code-only      # Only scan source code
#   bash scripts/deferred-backlog.sh --docs-only      # Only scan docs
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

AGE_THRESHOLD=30
OUTPUT_FILE=""
SCAN_DOCS=true
SCAN_CODE=true
TODAY_EPOCH=$(date +%s)

for arg in "$@"; do
    case "$arg" in
        --age)       shift_next=age ;;
        --output)    shift_next=output ;;
        --code-only) SCAN_DOCS=false ;;
        --docs-only) SCAN_CODE=false ;;
        --help|-h)
            echo "Usage: bash scripts/deferred-backlog.sh [OPTIONS]"
            echo "  --age N        Flag items older than N days (default: 30)"
            echo "  --output FILE  Write markdown report to file"
            echo "  --code-only    Only scan source code (skip docs)"
            echo "  --docs-only    Only scan docs (skip source code)"
            exit 0
            ;;
        *)
            if [ "${shift_next:-}" = "age" ]; then
                AGE_THRESHOLD="$arg"; shift_next=""
            elif [ "${shift_next:-}" = "output" ]; then
                OUTPUT_FILE="$arg"; shift_next=""
            fi
            ;;
    esac
done

# Temp file for collecting items
ITEMS_FILE=$(mktemp)
trap 'rm -f "$ITEMS_FILE"' EXIT

# Format: FILE|LINE|CATEGORY|DATE|TEXT
# ---- Scan docs for deferred items ----
scan_doc_file() {
    local file="$1"
    local date_str=""

    # Extract date from filename (e.g., 2026-02-23-01.md)
    local basename
    basename=$(basename "$file")
    if echo "$basename" | grep -qE '^[0-9]{4}-[0-9]{2}-[0-9]{2}'; then
        date_str=$(echo "$basename" | grep -oE '^[0-9]{4}-[0-9]{2}-[0-9]{2}')
    fi

    # Extract date from content header (Date: YYYY-MM-DD)
    if [ -z "$date_str" ]; then
        date_str=$(grep -m1 -oE '[Dd]ate:?\s*[0-9]{4}-[0-9]{2}-[0-9]{2}' "$file" 2>/dev/null | grep -oE '[0-9]{4}-[0-9]{2}-[0-9]{2}' || true)
    fi

    # Fallback: use file modification date
    if [ -z "$date_str" ]; then
        date_str=$(stat -c '%Y' "$file" 2>/dev/null | xargs -I{} date -d @{} +%Y-%m-%d 2>/dev/null || date +%Y-%m-%d)
    fi

    # Search for keywords
    grep -inE '(DEFERRED|TODO|FIXME|PENDING|not yet implemented|not yet activated|not yet wired)' "$file" 2>/dev/null | while IFS=: read -r line_num text; do
        # Classify category
        local category="TODO"
        case "$text" in
            *DEFERRED*|*[Dd]eferred*) category="DEFERRED" ;;
            *FIXME*)                  category="FIXME" ;;
            *PENDING*|*[Pp]ending*)   category="PENDING" ;;
            *"not yet"*)              category="NOT_YET" ;;
        esac

        # Clean text (trim, truncate to 120 chars)
        local clean_text
        clean_text=$(echo "$text" | sed 's/^[[:space:]]*//' | head -c 120)

        echo "${file#"$REPO_ROOT/"}|${line_num}|${category}|${date_str}|${clean_text}" >> "$ITEMS_FILE"
    done
}

if [ "$SCAN_DOCS" = true ]; then
    echo -e "${CYAN}Scanning docs...${RESET}"
    for dir in docs/progress docs/adr docs/enhancements docs/design docs/plans; do
        if [ -d "$dir" ]; then
            find "$dir" -name "*.md" -type f | while read -r f; do
                scan_doc_file "$f"
            done
        fi
    done
fi

# ---- Scan source code for TODO/FIXME ----
if [ "$SCAN_CODE" = true ]; then
    echo -e "${CYAN}Scanning source code...${RESET}"
    grep -rnE '(TODO|FIXME|HACK|XXX):?\s' \
        --include="*.py" --include="*.ts" --include="*.tsx" \
        services/ packages/ 2>/dev/null | while IFS=: read -r file line_num text; do
        local_date=$(stat -c '%Y' "$file" 2>/dev/null | xargs -I{} date -d @{} +%Y-%m-%d 2>/dev/null || date +%Y-%m-%d)
        category="TODO"
        case "$text" in
            *FIXME*) category="FIXME" ;;
            *HACK*)  category="HACK" ;;
            *XXX*)   category="XXX" ;;
        esac
        clean_text=$(echo "$text" | sed 's/^[[:space:]]*//' | head -c 120)
        echo "${file}|${line_num}|${category}|${local_date}|${clean_text}" >> "$ITEMS_FILE"
    done
fi

# ---- Calculate ages and format output ----
ITEM_COUNT=$(wc -l < "$ITEMS_FILE" 2>/dev/null || echo 0)
ITEM_COUNT=$(echo "$ITEM_COUNT" | tr -d ' ')

if [ "$ITEM_COUNT" -eq 0 ]; then
    echo -e "${GREEN}No deferred/TODO items found.${RESET}"
    exit 0
fi

echo ""
echo -e "${BOLD}Deferred Work Backlog${RESET} (threshold: ${AGE_THRESHOLD}d)"
echo -e "${DIM}$(date +%Y-%m-%d) | $ITEM_COUNT items found${RESET}"
echo ""

# Header
printf "%-8s %-10s %-50s %-6s %s\n" "AGE" "CATEGORY" "FILE" "LINE" "TEXT"
printf "%-8s %-10s %-50s %-6s %s\n" "--------" "----------" "--------------------------------------------------" "------" "----"

OLD_COUNT=0

# Sort by date (oldest first) and output
sort -t'|' -k4 "$ITEMS_FILE" | while IFS='|' read -r file line_num category date_str text; do
    # Calculate age in days
    if date_epoch=$(date -d "$date_str" +%s 2>/dev/null); then
        age_days=$(( (TODAY_EPOCH - date_epoch) / 86400 ))
    else
        age_days=0
    fi

    # Color code
    if [ "$age_days" -gt "$AGE_THRESHOLD" ]; then
        color="$RED"
    elif [ "$age_days" -gt 14 ]; then
        color="$YELLOW"
    else
        color="$GREEN"
    fi

    # Truncate fields for display
    short_file=$(echo "$file" | tail -c 50)
    short_text=$(echo "$text" | head -c 60)

    printf "${color}%-8s${RESET} %-10s %-50s %-6s %s\n" "${age_days}d" "$category" "$short_file" "$line_num" "$short_text"
done

# Summary
echo ""
OLD_COUNT=$(sort -t'|' -k4 "$ITEMS_FILE" | while IFS='|' read -r _ _ _ date_str _; do
    if date_epoch=$(date -d "$date_str" +%s 2>/dev/null); then
        age=$(( (TODAY_EPOCH - date_epoch) / 86400 ))
        [ "$age" -gt "$AGE_THRESHOLD" ] && echo "old"
    fi
done | wc -l)
OLD_COUNT=$(echo "$OLD_COUNT" | tr -d ' ')

echo -e "${BOLD}Summary${RESET}"
echo -e "  Total items:     $ITEM_COUNT"
echo -e "  Over ${AGE_THRESHOLD}d old:    ${RED}${OLD_COUNT}${RESET}"

# Write markdown output if requested
if [ -n "$OUTPUT_FILE" ]; then
    {
        echo "# Deferred Work Backlog"
        echo ""
        echo "> Generated $(date +%Y-%m-%d) | Threshold: ${AGE_THRESHOLD} days"
        echo ""
        echo "| Age | Category | File | Line | Description |"
        echo "|-----|----------|------|------|-------------|"
        sort -t'|' -k4 "$ITEMS_FILE" | while IFS='|' read -r file line_num category date_str text; do
            if date_epoch=$(date -d "$date_str" +%s 2>/dev/null); then
                age_days=$(( (TODAY_EPOCH - date_epoch) / 86400 ))
            else
                age_days=0
            fi
            short_text=$(echo "$text" | head -c 80 | sed 's/|/\\|/g')
            echo "| ${age_days}d | ${category} | \`${file}\` | ${line_num} | ${short_text} |"
        done
        echo ""
        echo "**Total: ${ITEM_COUNT} items, ${OLD_COUNT} over ${AGE_THRESHOLD}d threshold**"
    } > "$OUTPUT_FILE"
    echo -e "  Report saved:    ${GREEN}${OUTPUT_FILE}${RESET}"
fi
