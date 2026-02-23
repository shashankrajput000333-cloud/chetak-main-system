#!/bin/bash
# scripts/doc-lint.sh — Documentation consistency checker
# Run before major commits or as part of PR review.
#
# Usage: bash scripts/doc-lint.sh

set -euo pipefail

ERRORS=0
WARNINGS=0

echo "=== Doc Lint ==="
echo ""

# 1. Check service naming consistency
echo "Checking service naming..."
# arena should only mean simulation (Pod 8), never frontend
ARENA_FRONTEND=$(grep -rl "arena.*[Ff]rontend\|arena.*[Dd]ashboard\|arena.*[Rr]eact\|arena.*:3000" docs/ --include="*.md" 2>/dev/null | grep -v archive/ | grep -v DOCS_REFACTOR_PLAN | grep -v AGENT_WORKFLOWS || true)
if [ -n "$ARENA_FRONTEND" ]; then
  echo "  ERROR: 'arena' used for frontend (should be 'visor') in:"
  echo "$ARENA_FRONTEND" | sed 's/^/    /'
  echo "  Fix: Frontend = visor (Pod 9), Simulation = arena (Pod 8)"
  ERRORS=$((ERRORS + 1))
else
  echo "  OK: Service naming consistent"
fi

# 2. Check for absolute Windows paths
echo "Checking for absolute paths..."
ABS_PATHS=$(grep -rl "file:///C:" docs/ --include="*.md" 2>/dev/null | grep -v archive/ | grep -v DOCS_REFACTOR_PLAN || true)
if [ -n "$ABS_PATHS" ]; then
  echo "  WARNING: Absolute Windows paths found in:"
  echo "$ABS_PATHS" | sed 's/^/    /'
  WARNINGS=$((WARNINGS + 1))
else
  echo "  OK: No absolute paths"
fi

# 3. Check Mermaid syntax (basic — verify blocks are closed)
echo "Checking Mermaid blocks..."
python3 -c "
import pathlib, re, sys
issues = 0
for f in pathlib.Path('docs').rglob('*.md'):
    if 'archive' in str(f):
        continue
    text = f.read_text(errors='ignore')
    opens = len(re.findall(r'\`\`\`mermaid', text))
    closes = text.count('\`\`\`')
    # Each mermaid block needs an opening + closing = 2 backtick-fences per block
    # Plus any other code blocks. Simple heuristic: total closes >= opens
    if opens > 0 and closes < opens * 2:
        print(f'  WARNING: Possible unclosed Mermaid block in {f}')
        issues += 1
if issues == 0:
    print('  OK: Mermaid blocks look balanced')
sys.exit(0)
" 2>/dev/null || echo "  SKIP: Python3 not available for Mermaid check"

# 4. Check that CLAUDE.md test counts haven't drifted (just warn)
echo "Checking CLAUDE.md exists for all services..."
for svc in backend strategy-engine feed-processor simulation worker; do
  if [ ! -f "services/$svc/CLAUDE.md" ]; then
    echo "  WARNING: Missing services/$svc/CLAUDE.md"
    WARNINGS=$((WARNINGS + 1))
  fi
done
for pkg in chetak-strategies chetak-events chetak-projections chetak-risk-common chetak-models chetak-config-common chetak-infra-common chetak-analytics-common chetak-features chetak-broker-common chetak-stubs; do
  if [ ! -f "packages/$pkg/CLAUDE.md" ]; then
    echo "  WARNING: Missing packages/$pkg/CLAUDE.md"
    WARNINGS=$((WARNINGS + 1))
  fi
done
echo "  OK: CLAUDE.md files checked"

# 5. Check for deprecated docs without archive markers
echo "Checking archive markers on stale docs..."
for f in docs/design/ARCHITECTURE_REVIEW.md docs/design/IMPLEMENTATION_BLUEPRINT.md docs/design/CONTAINERIZATION_AUDIT.md; do
  if [ -f "$f" ]; then
    if ! grep -q "ARCHIVED\|DEPRECATED" "$f" 2>/dev/null; then
      echo "  WARNING: $f has no ARCHIVED/DEPRECATED marker"
      WARNINGS=$((WARNINGS + 1))
    fi
  fi
done
echo "  OK: Archive markers checked"

echo ""
echo "=== Results ==="
echo "  Errors:   $ERRORS"
echo "  Warnings: $WARNINGS"
echo ""

if [ "$ERRORS" -gt 0 ]; then
  echo "FAIL: Fix errors before committing"
  exit 1
else
  echo "PASS"
  exit 0
fi
