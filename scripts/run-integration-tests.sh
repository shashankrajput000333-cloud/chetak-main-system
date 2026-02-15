#!/usr/bin/env bash
# ── Chetak Integration Test Runner (Linux/CI) ─────────────────────
#
# Usage:
#   ./scripts/run-integration-tests.sh
#   ./scripts/run-integration-tests.sh --keep    # skip teardown
#   ./scripts/run-integration-tests.sh -k "test_order"  # filter
set -euo pipefail

COMPOSE_FILE="infrastructure/docker/docker-compose.test.yml"
KEEP_CONTAINERS=false
PYTEST_FILTER=""

# Parse args
for arg in "$@"; do
    case "$arg" in
        --keep) KEEP_CONTAINERS=true ;;
        -k)     shift; PYTEST_FILTER="$1" ;;
    esac
done

echo ""
echo "=== Chetak Integration Test Runner ==="

# ── 1. Start test infrastructure ─────────────────────────────────
echo ""
echo "[1/4] Starting test containers..."
docker compose -f "$COMPOSE_FILE" up -d --wait
echo "      Containers healthy."

# ── 2. Set environment variables ─────────────────────────────────
export TEST_DATABASE_URL="postgresql://chetak_test:chetak_test_pw@localhost:15432/chetak_test"
export TEST_REDIS_URL="redis://localhost:16379/15"
export PYTHONPATH="${PWD}:${PWD}/services/backend"

echo ""
echo "[2/4] Environment configured:"
echo "      DB:    $TEST_DATABASE_URL"
echo "      Redis: $TEST_REDIS_URL"

# ── 3. Run tests ─────────────────────────────────────────────────
echo ""
echo "[3/4] Running integration tests..."

PYTEST_ARGS=(
    tests/integration/
    -v
    -m integration
    --tb=short
    --no-header
)

if [ -n "$PYTEST_FILTER" ]; then
    PYTEST_ARGS+=(-k "$PYTEST_FILTER")
fi

set +e
python -m pytest "${PYTEST_ARGS[@]}"
TEST_EXIT=$?
set -e

# ── 4. Teardown ──────────────────────────────────────────────────
if [ "$KEEP_CONTAINERS" = false ]; then
    echo ""
    echo "[4/4] Tearing down test containers..."
    docker compose -f "$COMPOSE_FILE" down -v --remove-orphans 2>/dev/null
    echo "      Containers removed."
else
    echo ""
    echo "[4/4] Skipping teardown (--keep specified)."
    echo "      To stop:  docker compose -f $COMPOSE_FILE down -v"
fi

# ── Summary ──────────────────────────────────────────────────────
if [ "$TEST_EXIT" -eq 0 ]; then
    echo ""
    echo "All integration tests passed."
else
    echo ""
    echo "Some tests failed (exit code: $TEST_EXIT)."
fi

exit "$TEST_EXIT"
