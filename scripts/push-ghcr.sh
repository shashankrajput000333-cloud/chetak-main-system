#!/usr/bin/env bash
# ── Push Chetak images to GitHub Container Registry ──────────────
#
# Prerequisites (one-time):
#   1. Create a GitHub PAT (classic) with `write:packages` scope:
#      https://github.com/settings/tokens/new?scopes=write:packages
#   2. Login:
#      echo "YOUR_PAT" | docker login ghcr.io -u shashankrajput000333-cloud --password-stdin
#
# Usage:
#   ./scripts/push-ghcr.sh              # Build + push all with :latest tag
#   ./scripts/push-ghcr.sh --tag v2.3   # Build + push all with custom tag
#   ./scripts/push-ghcr.sh --push-only  # Skip build, just push existing images
#   ./scripts/push-ghcr.sh --list       # List images in registry
set -euo pipefail

REGISTRY="ghcr.io/shashankrajput000333-cloud"
SERVICES=("backend" "strategy-engine" "feed-processor" "worker" "simulation" "frontend")
TAG="latest"
DO_BUILD=true

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJECT_ROOT"

# Parse args
for arg in "$@"; do
  case "$arg" in
    --tag)       shift; TAG="${1:-latest}" ;;
    --tag=*)     TAG="${arg#*=}" ;;
    --push-only) DO_BUILD=false ;;
    --list)
      echo "=== Images in $REGISTRY ==="
      for svc in "deps-base" "${SERVICES[@]}"; do
        echo "  $REGISTRY/$svc"
      done
      echo ""
      echo "To inspect versions, run:"
      echo "  gh api user/packages/container/deps-base/versions --jq '.[].metadata.container.tags'"
      exit 0
      ;;
    --help|-h)
      head -14 "$0" | tail -12
      exit 0
      ;;
  esac
done

# Verify docker login
if ! docker pull "$REGISTRY/deps-base:$TAG" > /dev/null 2>&1; then
  # Pull may fail because image doesn't exist yet — that's fine.
  # But check if we can authenticate at all.
  if ! docker login ghcr.io --get-login > /dev/null 2>&1; then
    echo "ERROR: Not logged into ghcr.io"
    echo ""
    echo "Create a PAT at: https://github.com/settings/tokens/new?scopes=write:packages"
    echo "Then run: echo 'YOUR_PAT' | docker login ghcr.io -u shashankrajput000333-cloud --password-stdin"
    exit 1
  fi
fi

GIT_SHA=$(git rev-parse --short HEAD 2>/dev/null || echo "unknown")

# Build if needed
if [ "$DO_BUILD" = true ]; then
  echo "=== Building images ==="
  bash scripts/build.sh
fi

# Tag + push deps-base
echo ""
echo "=== Pushing deps-base:$TAG (sha: $GIT_SHA) ==="
docker tag chetak/deps-base:dev "$REGISTRY/deps-base:$TAG"
docker tag chetak/deps-base:dev "$REGISTRY/deps-base:$GIT_SHA"
docker push "$REGISTRY/deps-base:$TAG"
docker push "$REGISTRY/deps-base:$GIT_SHA"

# Tag + push each service
for svc in "${SERVICES[@]}"; do
  LOCAL="chetak-${svc}:latest"
  # docker compose builds use project name prefix
  if ! docker image inspect "$LOCAL" > /dev/null 2>&1; then
    LOCAL="chetak-$svc:latest"
  fi
  if ! docker image inspect "$LOCAL" > /dev/null 2>&1; then
    echo "WARN: Image $LOCAL not found, skipping $svc"
    continue
  fi

  echo "=== Pushing $svc:$TAG ==="
  docker tag "$LOCAL" "$REGISTRY/$svc:$TAG"
  docker tag "$LOCAL" "$REGISTRY/$svc:$GIT_SHA"
  docker push "$REGISTRY/$svc:$TAG"
  docker push "$REGISTRY/$svc:$GIT_SHA"
done

echo ""
echo "=== Push complete ==="
echo "Registry: $REGISTRY"
echo "Tag:      $TAG + $GIT_SHA"
echo ""
echo "Images pushed:"
echo "  $REGISTRY/deps-base:$TAG"
for svc in "${SERVICES[@]}"; do
  echo "  $REGISTRY/$svc:$TAG"
done
