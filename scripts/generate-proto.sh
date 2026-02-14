#!/usr/bin/env bash
# Generate Python gRPC code from protobuf definitions.
# Requires: buf (https://buf.build/docs/installation)
#
# Usage: cd main-system && bash scripts/generate-proto.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
PROTO_DIR="$PROJECT_ROOT/proto"

echo "Generating protobuf code from $PROTO_DIR..."

if command -v buf &>/dev/null; then
    cd "$PROTO_DIR"
    buf generate
    echo "Protobuf generation complete (buf)."
else
    echo "buf not found. Falling back to grpc_tools.protoc..."
    python -m grpc_tools.protoc \
        -I "$PROTO_DIR" \
        --python_out="$PROJECT_ROOT/services/feed-processor/src" \
        --grpc_python_out="$PROJECT_ROOT/services/feed-processor/src" \
        "$PROTO_DIR/marketdata/v1/tick_service.proto"

    python -m grpc_tools.protoc \
        -I "$PROTO_DIR" \
        --python_out="$PROJECT_ROOT/services/backend/src" \
        --grpc_python_out="$PROJECT_ROOT/services/backend/src" \
        "$PROTO_DIR/orchestrator/v1/orchestrator_service.proto"

    echo "Protobuf generation complete (grpc_tools.protoc)."
fi
