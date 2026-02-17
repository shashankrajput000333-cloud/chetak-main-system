#!/usr/bin/env bash
# ── Chetak Build Script ──────────────────────────────────────────
# Builds the shared deps base image first, then all services.
#
# Usage:
#   ./scripts/build.sh              # Full build (deps-base + all services)
#   ./scripts/build.sh --deps-only  # Only rebuild deps-base
#   ./scripts/build.sh --no-deps    # Skip deps-base, only services
set -euo pipefail

COMPOSE_FILE="infrastructure/docker/docker-compose.yml"
DEPS_DOCKERFILE="infrastructure/docker/Dockerfile.deps-base"
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

cd "$PROJECT_ROOT"

# Parse args
BUILD_DEPS=true
BUILD_SERVICES=true
for arg in "$@"; do
  case "$arg" in
    --deps-only)  BUILD_SERVICES=false ;;
    --no-deps)    BUILD_DEPS=false ;;
  esac
done

# Enable BuildKit
export DOCKER_BUILDKIT=1
export COMPOSE_DOCKER_CLI_BUILD=1

if [ "$BUILD_DEPS" = true ]; then
  echo "=== Building chetak/deps-base:dev ==="
  docker build \
    -f "$DEPS_DOCKERFILE" \
    -t chetak/deps-base:dev \
    .
  echo "=== deps-base built successfully ==="
fi

if [ "$BUILD_SERVICES" = true ]; then
  echo "=== Building all service images ==="
  docker compose -f "$COMPOSE_FILE" build --parallel
  echo "=== All services built successfully ==="
fi

echo ""
echo "=== Build complete ==="
docker images --filter "reference=chetak/*" --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}\t{{.CreatedSince}}"
