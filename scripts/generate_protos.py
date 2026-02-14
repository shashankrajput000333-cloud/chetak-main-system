#!/usr/bin/env python3
"""Generate gRPC Python stubs from .proto definitions.

Usage:
    python scripts/generate_protos.py

Generates stubs into:
    services/feed-processor/src/generated/
    services/strategy-engine/src/generated/
    services/backend/src/generated/

Requires: grpcio-tools (pip install grpcio-tools)
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

MAIN_SYSTEM = Path(__file__).resolve().parent.parent
PROTO_ROOT = MAIN_SYSTEM / "proto"
SERVICES_ROOT = MAIN_SYSTEM / "services"

PROTO_FILES = [
    "marketdata/v1/tick_service.proto",
    "orchestrator/v1/orchestrator_service.proto",
]

TARGET_SERVICES = [
    "feed-processor",
    "strategy-engine",
    "backend",
]


def generate() -> None:
    """Generate Python stubs for all proto files into all target services."""
    errors = 0

    for service in TARGET_SERVICES:
        out_dir = SERVICES_ROOT / service / "src" / "generated"
        out_dir.mkdir(parents=True, exist_ok=True)

        for proto in PROTO_FILES:
            # Ensure sub-directories and __init__.py exist
            proto_path = Path(proto)
            pkg_dir = out_dir / proto_path.parent
            pkg_dir.mkdir(parents=True, exist_ok=True)

            for parent in [out_dir] + list(pkg_dir.relative_to(out_dir).parents)[:-1]:
                init_file = out_dir / parent / "__init__.py"
                init_file.touch(exist_ok=True)
            (pkg_dir / "__init__.py").touch(exist_ok=True)

            cmd = [
                sys.executable,
                "-m",
                "grpc_tools.protoc",
                f"--proto_path={PROTO_ROOT}",
                f"--python_out={out_dir}",
                f"--grpc_python_out={out_dir}",
                proto,
            ]
            print(f"  {service}: {proto}")
            result = subprocess.run(cmd, capture_output=True, text=True)

            if result.returncode != 0:
                print(f"    ERROR: {result.stderr.strip()}")
                errors += 1

    if errors:
        print(f"\n{errors} error(s) during generation")
        sys.exit(1)
    else:
        print("\nAll stubs generated successfully")


if __name__ == "__main__":
    print(f"Proto root: {PROTO_ROOT}")
    print(f"Target services: {', '.join(TARGET_SERVICES)}")
    print()
    generate()
