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

# 5. Check that archived docs are not back in docs/design/
echo "Checking no archived docs leaked back..."
LEAKED=0
for f in ARCHITECTURE_REVIEW.md IMPLEMENTATION_BLUEPRINT.md CONTAINERIZATION_AUDIT.md ARCHITECTURE_HLD_LLD.md MARKET_DATA_FEED_RESEARCH.md KILL_SWITCH_V2.md GAP_RECOVERY.md; do
  if [ -f "docs/design/$f" ]; then
    echo "  WARNING: docs/design/$f should be in docs/archive/design/"
    WARNINGS=$((WARNINGS + 1))
    LEAKED=1
  fi
done
if [ "$LEAKED" -eq 0 ]; then
  echo "  OK: No archived docs leaked back"
fi

# 6. Check design doc count hasn't grown (sprawl detection)
echo "Checking design doc count..."
DESIGN_COUNT=$(find docs/design/ -maxdepth 1 -name "*.md" | wc -l | tr -d ' ')
MAX_DESIGN_DOCS=20
if [ "$DESIGN_COUNT" -gt "$MAX_DESIGN_DOCS" ]; then
  echo "  WARNING: docs/design/ has $DESIGN_COUNT files (max $MAX_DESIGN_DOCS)"
  echo "  Docs sprawl detected. Update TECHNICAL_SPEC.md or DATA_FLOWS.md instead of creating new files."
  WARNINGS=$((WARNINGS + 1))
else
  echo "  OK: docs/design/ has $DESIGN_COUNT files (max $MAX_DESIGN_DOCS)"
fi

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
