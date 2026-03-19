#!/usr/bin/env bash
# Verify Prometheus metrics are being scraped from all services.
# Usage: bash scripts/verify-metrics.sh
set -euo pipefail

PROM_URL="${PROM_URL:-http://localhost:9090}"

echo "=== Prometheus Metrics Verification ==="
echo "Prometheus: $PROM_URL"
echo ""

PASS=0
FAIL=0

check_metric() {
  local name=$1 desc=$2
  local result
  result=$(curl -s "${PROM_URL}/api/v1/query?query=${name}" 2>/dev/null || echo "")
  count=$(echo "$result" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    print(len(d.get('data', {}).get('result', [])))
except: print(0)
" 2>/dev/null || echo "0")

  if [[ "$count" -gt 0 ]]; then
    echo "  [OK] $name ($desc) — $count series"
    ((PASS++)) || true
  else
    echo "  [--] $name ($desc) — no data yet"
    ((FAIL++)) || true
  fi
}

echo "--- OMS Metrics (forge) ---"
check_metric "oms_orders_total" "Total orders processed"
check_metric "oms_fills_total" "Total fills recorded"
check_metric "oms_guard_rejections_total" "Guard pipeline rejections"

echo ""
echo "--- Engine Metrics (brain) ---"
check_metric "engine_signals_generated_total" "Signals generated"
check_metric "engine_signals_rejected_total" "Signals rejected"
check_metric "engine_orders_published_total" "Orders published"
check_metric "engine_ticks_processed_total" "Ticks processed"

echo ""
echo "--- Feed Metrics (scout) ---"
check_metric "feed_ticks_received_total" "Ticks received from broker"
check_metric "feed_ticks_normalized_total" "Ticks normalized"

echo ""
echo "--- Worker Metrics (rider) ---"
check_metric "celery_tasks_total" "Celery tasks executed"

echo ""
echo "--- Targets ---"
TARGETS=$(curl -s "${PROM_URL}/api/v1/targets" 2>/dev/null || echo "{}")
UP_COUNT=$(echo "$TARGETS" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    targets = d.get('data', {}).get('activeTargets', [])
    up = [t for t in targets if t.get('health') == 'up']
    print(f'{len(up)}/{len(targets)}')
except: print('?/?')
" 2>/dev/null || echo "?/?")
echo "  Targets up: $UP_COUNT"

echo ""
echo "=== Summary: $PASS metrics found, $FAIL missing ==="
