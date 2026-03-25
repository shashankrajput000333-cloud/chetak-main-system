#!/bin/bash
# ===========================================================================
# Chetak Platform — Daily Database Backup
#
# Creates: full pg_dump + separate OHLCV dump + sync_status.json metadata
# Retention: 30 days (configurable)
# Usage:
#   bash scripts/backup-daily.sh                  # Full backup
#   bash scripts/backup-daily.sh --dry-run        # Show what would run
#   bash scripts/backup-daily.sh --ohlcv-only     # Only OHLCV tables
#   bash scripts/backup-daily.sh --retention 60   # 60-day retention
# ===========================================================================
set -euo pipefail

# ── Configuration ─────────────────────────────────────────────────────────
BACKUP_DIR="${BACKUP_DIR:-/backups/daily}"
OHLCV_DIR="${BACKUP_DIR}/ohlcv"
CONTAINER="${CONTAINER:-chetak-vault}"
DB_NAME="${DB_NAME:-trading_db}"
DB_USER="${DB_USER:-chetak}"
RETENTION_DAYS=30
DRY_RUN=false
OHLCV_ONLY=false
DATE=$(date +%Y%m%d_%H%M%S)
DATE_SHORT=$(date +%Y-%m-%d)

# ── Parse arguments ───────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
    case "$1" in
        --dry-run)      DRY_RUN=true; shift ;;
        --ohlcv-only)   OHLCV_ONLY=true; shift ;;
        --retention)    RETENTION_DAYS="$2"; shift 2 ;;
        --backup-dir)   BACKUP_DIR="$2"; OHLCV_DIR="$BACKUP_DIR/ohlcv"; shift 2 ;;
        --container)    CONTAINER="$2"; shift 2 ;;
        *)              echo "Unknown arg: $1"; exit 1 ;;
    esac
done

# ── Dry run mode ──────────────────────────────────────────────────────────
if $DRY_RUN; then
    echo "DRY RUN — would execute:"
    echo "  mkdir -p $BACKUP_DIR $OHLCV_DIR"
    if ! $OHLCV_ONLY; then
        echo "  pg_dump -U $DB_USER -d $DB_NAME --format=custom --compress=9"
        echo "    > $BACKUP_DIR/trading_db_${DATE}.dump"
    fi
    echo "  pg_dump -U $DB_USER -d $DB_NAME --format=custom --compress=9"
    echo "    --table='market_data.ohlcv_*' --table='market_data.historical_ticks'"
    echo "    --table='market_data.data_sync_metadata'"
    echo "    > $OHLCV_DIR/ohlcv_${DATE}.dump"
    echo "  sync_status.json written to $BACKUP_DIR/"
    echo "  Retention: $RETENTION_DAYS days"
    exit 0
fi

# ── Verify container is running ───────────────────────────────────────────
if ! docker ps --format '{{.Names}}' | grep -q "^${CONTAINER}$"; then
    echo "[ERROR] Container '$CONTAINER' is not running."
    echo "  Start it with: docker compose -f infrastructure/docker/docker-compose.yml up -d vault"
    exit 1
fi

# ── Create directories ────────────────────────────────────────────────────
mkdir -p "$BACKUP_DIR" "$OHLCV_DIR"

echo "[$(date)] Starting backup to $BACKUP_DIR ..."

# ── Full DB dump (skip if --ohlcv-only) ───────────────────────────────────
if ! $OHLCV_ONLY; then
    echo "[$(date)] Full database dump..."
    docker exec "$CONTAINER" pg_dump \
        -U "$DB_USER" -d "$DB_NAME" \
        --format=custom --compress=9 \
        --no-owner --no-privileges \
        > "$BACKUP_DIR/trading_db_${DATE}.dump"

    FULL_SIZE=$(du -h "$BACKUP_DIR/trading_db_${DATE}.dump" | cut -f1)
    echo "[$(date)] Full dump: $FULL_SIZE"
fi

# ── OHLCV-only dump (market data tables — largest, most valuable) ─────────
echo "[$(date)] OHLCV tables dump..."
docker exec "$CONTAINER" pg_dump \
    -U "$DB_USER" -d "$DB_NAME" \
    --format=custom --compress=9 \
    --table='market_data.ohlcv_*' \
    --table='market_data.historical_ticks' \
    --table='market_data.data_sync_metadata' \
    --table='market_data.bhavcopy' \
    --table='market_data.data_quality' \
    > "$OHLCV_DIR/ohlcv_${DATE}.dump"

OHLCV_SIZE=$(du -h "$OHLCV_DIR/ohlcv_${DATE}.dump" | cut -f1)
echo "[$(date)] OHLCV dump: $OHLCV_SIZE"

# ── Generate sync metadata JSON ──────────────────────────────────────────
echo "[$(date)] Generating sync metadata..."
docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -t -A -c "
SELECT json_build_object(
    'backup_date', '${DATE_SHORT}',
    'backup_timestamp', '${DATE}',
    'schema_version', 'v1.0',
    'retention_days', ${RETENTION_DAYS},
    'tables', (
        SELECT json_agg(json_build_object(
            'schema', schemaname,
            'table', tablename,
            'rows', n_live_tup
        ) ORDER BY n_live_tup DESC)
        FROM pg_stat_user_tables
        WHERE n_live_tup > 0
    ),
    'ohlcv_daily_rows', COALESCE((SELECT COUNT(*) FROM market_data.ohlcv_daily), 0),
    'ohlcv_daily_symbols', COALESCE((SELECT COUNT(DISTINCT symbol) FROM market_data.ohlcv_daily), 0),
    'ohlcv_daily_earliest', (SELECT MIN(ts)::date FROM market_data.ohlcv_daily),
    'ohlcv_daily_latest', (SELECT MAX(ts)::date FROM market_data.ohlcv_daily),
    'ohlcv_1m_rows', COALESCE((SELECT COUNT(*) FROM market_data.ohlcv_1m), 0),
    'ticks_rows', COALESCE((SELECT COUNT(*) FROM market_data.historical_ticks), 0),
    'strategies_count', (SELECT COUNT(*) FROM strategies),
    'active_strategies', (SELECT COUNT(*) FROM strategies WHERE is_active = TRUE),
    'instruments_count', (SELECT COUNT(*) FROM instruments),
    'orders_count', (SELECT COUNT(*) FROM orders),
    'fills_count', (SELECT COUNT(*) FROM fills),
    'sync_metadata_count', COALESCE((
        SELECT COUNT(*) FROM market_data.data_sync_metadata
    ), 0)
);" > "$BACKUP_DIR/sync_status_${DATE}.json" 2>/dev/null || echo '{"error": "sync_status query failed"}' > "$BACKUP_DIR/sync_status_${DATE}.json"

# Also keep a symlink to latest
ln -sf "sync_status_${DATE}.json" "$BACKUP_DIR/sync_status_latest.json"

echo "[$(date)] Sync metadata: $BACKUP_DIR/sync_status_${DATE}.json"

# ── Cleanup old backups ───────────────────────────────────────────────────
DELETED_FULL=$(find "$BACKUP_DIR" -maxdepth 1 -name "trading_db_*.dump" -mtime +${RETENTION_DAYS} -delete -print | wc -l)
DELETED_OHLCV=$(find "$OHLCV_DIR" -maxdepth 1 -name "ohlcv_*.dump" -mtime +${RETENTION_DAYS} -delete -print | wc -l)
DELETED_META=$(find "$BACKUP_DIR" -maxdepth 1 -name "sync_status_*.json" ! -name "sync_status_latest.json" -mtime +${RETENTION_DAYS} -delete -print | wc -l)

if [[ $((DELETED_FULL + DELETED_OHLCV + DELETED_META)) -gt 0 ]]; then
    echo "[$(date)] Cleaned up: ${DELETED_FULL} full + ${DELETED_OHLCV} ohlcv + ${DELETED_META} metadata (>${RETENTION_DAYS} days)"
fi

# ── Summary ───────────────────────────────────────────────────────────────
echo ""
echo "=== Backup Complete ==="
if ! $OHLCV_ONLY; then
    echo "  Full DB:    $BACKUP_DIR/trading_db_${DATE}.dump ($FULL_SIZE)"
fi
echo "  OHLCV:      $OHLCV_DIR/ohlcv_${DATE}.dump ($OHLCV_SIZE)"
echo "  Metadata:   $BACKUP_DIR/sync_status_${DATE}.json"
echo "  Retention:  ${RETENTION_DAYS} days"
echo ""
echo "To restore: bash scripts/restore-from-backup.sh $BACKUP_DIR/trading_db_${DATE}.dump"
