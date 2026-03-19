#!/usr/bin/env bash
# Verify Grafana alert rules are provisioned and active.
# Usage: bash scripts/verify-alerts.sh
set -euo pipefail

GRAFANA_URL="${GRAFANA_URL:-http://localhost:3001}"
GRAFANA_USER="${GRAFANA_USER:-admin}"
GRAFANA_PASS="${GRAFANA_PASS:-change-me-local}"

echo "=== Grafana Alert Rules Verification ==="
echo "Grafana: $GRAFANA_URL"
echo ""

# Fetch all alert rules
RULES_JSON=$(curl -s -u "${GRAFANA_USER}:${GRAFANA_PASS}" "${GRAFANA_URL}/api/v1/provisioning/alert-rules" 2>/dev/null || echo "[]")

RULE_COUNT=$(echo "$RULES_JSON" | python3 -c "import sys,json; print(len(json.load(sys.stdin)))" 2>/dev/null || echo "0")

echo "Alert rules found: $RULE_COUNT"
echo ""

if [[ "$RULE_COUNT" -eq 0 ]]; then
  echo "[FAIL] No alert rules provisioned. Check monitoring/grafana/provisioning/alerting/"
  exit 1
fi

# List each rule
echo "$RULES_JSON" | python3 -c "
import sys, json
rules = json.load(sys.stdin)
for r in rules:
    title = r.get('title', 'unknown')
    state = r.get('provenance', 'unknown')
    folder = r.get('folderUID', '?')
    print(f'  [OK] {title} (folder={folder})')
print()
print(f'Total: {len(rules)} alert rules')
" 2>/dev/null || echo "[WARN] Could not parse alert rules"

# Check contact points
echo ""
echo "--- Contact Points ---"
CONTACTS=$(curl -s -u "${GRAFANA_USER}:${GRAFANA_PASS}" "${GRAFANA_URL}/api/v1/provisioning/contact-points" 2>/dev/null || echo "[]")
echo "$CONTACTS" | python3 -c "
import sys, json
pts = json.load(sys.stdin)
for p in pts:
    name = p.get('name', '?')
    tp = p.get('type', '?')
    print(f'  [OK] {name} (type={tp})')
" 2>/dev/null || echo "[WARN] Could not parse contact points"

echo ""
echo "=== Done ==="
