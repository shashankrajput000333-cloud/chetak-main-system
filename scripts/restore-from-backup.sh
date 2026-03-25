#!/bin/bash
# ===========================================================================
# Chetak Platform — Database Restore from Backup
#
# Restores from pg_dump custom-format backup.
# Usage:
#   bash scripts/restore-from-backup.sh                          # Latest backup
#   bash scripts/restore-from-backup.sh /path/to/backup.dump     # Specific file
#   bash scripts/restore-from-backup.sh --ohlcv-only /path.dump  # OHLCV tables only
#   bash scripts/restore-from-backup.sh --verify-only             # Check without restore
#   bash scripts/restore-from-backup.sh --dry-run                 # Show what would run
# ===========================================================================
set -euo pipefail

# ── Configuration ─────────────────────────────────────────────────────────
BACKUP_DIR="${BACKUP_DIR:-/backups/daily}"
CONTAINER="${CONTAINER:-chetak-vault}"
DB_NAME="${DB_NAME:-trading_db}"
DB_USER="${DB_USER:-chetak}"
OHLCV_ONLY=false
VERIFY_ONLY=false
DRY_RUN=false
BACKUP_FILE=""

# ── Parse arguments ───────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
    case "$1" in
        --ohlcv-only)   OHLCV_ONLY=true; shift ;;
        --verify-only)  VERIFY_ONLY=true; shift ;;
        --dry-run)      DRY_RUN=true; shift ;;
        --container)    CONTAINER="$2"; shift 2 ;;
        *)              BACKUP_FILE="$1"; shift ;;
    esac
done

# ── Find backup file ─────────────────────────────────────────────────────
if [[ -z "$BACKUP_FILE" ]]; then
    if $OHLCV_ONLY; then
        BACKUP_FILE=$(ls -t "$BACKUP_DIR"/ohlcv/ohlcv_*.dump 2>/dev/null | head -1)
    else
        BACKUP_FILE=$(ls -t "$BACKUP_DIR"/trading_db_*.dump 2>/dev/null | head -1)
    fi
fi

if [[ -z "$BACKUP_FILE" || ! -f "$BACKUP_FILE" ]]; then
    echo "[ERROR] No backup file found."
    echo "  Looked in: $BACKUP_DIR"
    echo "  Usage: bash scripts/restore-from-backup.sh /path/to/backup.dump"
    exit 1
fi

FILE_SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
echo "[$(date)] Restore source: $BACKUP_FILE ($FILE_SIZE)"

# ── Dry run ───────────────────────────────────────────────────────────────
if $DRY_RUN; then
    echo "DRY RUN — would execute:"
    echo "  pg_restore -U $DB_USER -d $DB_NAME --clean --if-exists $BACKUP_FILE"
    echo "  Then verify row counts"
    exit 0
fi

# ── Verify container is running ───────────────────────────────────────────
if ! docker ps --format '{{.Names}}' | grep -q "^${CONTAINER}$"; then
    echo "[ERROR] Container '$CONTAINER' is not running."
    echo "  Start it with: docker compose -f infrastructure/docker/docker-compose.yml up -d vault"
    exit 1
fi

# ── Verify-only mode ─────────────────────────────────────────────────────
if $VERIFY_ONLY; then
    echo "[$(date)] Verify-only mode — listing backup contents..."
    docker exec -i "$CONTAINER" pg_restore --list < "$BACKUP_FILE" | tail -20
    echo ""
    echo "[$(date)] Backup contains the above objects. Use without --verify-only to restore."
    exit 0
fi

# ── Confirm destructive operation ─────────────────────────────────────────
echo ""
echo "WARNING: This will REPLACE data in $DB_NAME on container $CONTAINER."
echo "  Backup: $BACKUP_FILE ($FILE_SIZE)"
if $OHLCV_ONLY; then
    echo "  Scope: OHLCV tables only (market_data schema)"
else
    echo "  Scope: FULL database (all schemas)"
fi
echo ""
read -p "Type 'RESTORE' to confirm: " CONFIRM
if [[ "$CONFIRM" != "RESTORE" ]]; then
    echo "Aborted."
    exit 1
fi

# ── Pre-restore: record current state ─────────────────────────────────────
echo "[$(date)] Pre-restore state:"
docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -c "
    SELECT schemaname, tablename, n_live_tup as rows
    FROM pg_stat_user_tables
    WHERE n_live_tup > 0
    ORDER BY n_live_tup DESC
    LIMIT 10;
" 2>/dev/null || echo "(could not read pre-restore state)"

# ── Restore ───────────────────────────────────────────────────────────────
echo "[$(date)] Starting restore..."

if $OHLCV_ONLY; then
    # OHLCV-only: drop market_data schema, restore from OHLCV dump
    docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -c "
        DROP SCHEMA IF EXISTS market_data CASCADE;
    " 2>/dev/null
    echo "[$(date)] Dropped market_data schema. Restoring..."
fi

# pg_restore with --clean --if-exists (drops existing objects before restore)
# --no-owner --no-privileges: skip ownership (Docker user may differ)
# Errors from missing objects are non-fatal (--if-exists handles it)
cat "$BACKUP_FILE" | docker exec -i "$CONTAINER" pg_restore \
    -U "$DB_USER" -d "$DB_NAME" \
    --no-owner --no-privileges \
    --clean --if-exists \
    --exit-on-error 2>&1 | tail -5 || true

echo "[$(date)] Restore completed."

# ── Post-restore: verify ──────────────────────────────────────────────────
echo ""
echo "[$(date)] Post-restore verification:"
docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -c "
    SELECT schemaname, tablename, n_live_tup as rows
    FROM pg_stat_user_tables
    WHERE n_live_tup > 0
    ORDER BY n_live_tup DESC
    LIMIT 15;
"

# ── Compare with sync_status if available ─────────────────────────────────
SYNC_FILE="$BACKUP_DIR/sync_status_latest.json"
if [[ -f "$SYNC_FILE" ]]; then
    echo ""
    echo "[$(date)] Comparing with backup metadata:"
    EXPECTED_OHLCV=$(cat "$SYNC_FILE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('ohlcv_daily_rows', 'N/A'))" 2>/dev/null || echo "N/A")
    ACTUAL_OHLCV=$(docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -t -A -c "SELECT COUNT(*) FROM market_data.ohlcv_daily;" 2>/dev/null || echo "0")
    echo "  OHLCV daily rows — expected: $EXPECTED_OHLCV, actual: $ACTUAL_OHLCV"

    EXPECTED_STRAT=$(cat "$SYNC_FILE" | python3 -c "import sys,json; print(json.load(sys.stdin).get('strategies_count', 'N/A'))" 2>/dev/null || echo "N/A")
    ACTUAL_STRAT=$(docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -t -A -c "SELECT COUNT(*) FROM strategies;" 2>/dev/null || echo "0")
    echo "  Strategies — expected: $EXPECTED_STRAT, actual: $ACTUAL_STRAT"
fi

echo ""
echo "=== Restore Complete ==="
echo "  Next: docker compose -f infrastructure/docker/docker-compose.yml up -d"
