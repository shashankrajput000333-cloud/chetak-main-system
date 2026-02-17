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

import re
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


def _fix_grpc_imports(grpc_file: Path) -> None:
    """Fix absolute imports to relative imports in generated gRPC stubs.

    ``grpc_tools.protoc`` generates ``from marketdata.v1 import tick_service_pb2``
    but when embedded inside ``src/generated/marketdata/v1/`` the import must
    be relative: ``from . import tick_service_pb2``.
    """
    if not grpc_file.exists():
        return
    content = grpc_file.read_text(encoding="utf-8")
    original = content

    # Replace: from <package>.<version> import <module>_pb2 ...
    # With:    from . import <module>_pb2 ...
    # Handles: marketdata.v1, orchestrator.v1, etc.
    # Excludes google.protobuf (real package, not generated).
    content = re.sub(
        r"^(from )(?!google\.)\w+\.\w+( import \w+_pb2\b.*)",
        r"\1.\2",
        content,
        flags=re.MULTILINE,
    )

    if content != original:
        grpc_file.write_text(content, encoding="utf-8")
        print(f"    Fixed imports in {grpc_file.name}")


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
            else:
                # Post-process: fix absolute imports in _pb2_grpc.py
                grpc_stub = pkg_dir / f"{proto_path.stem}_pb2_grpc.py"
                _fix_grpc_imports(grpc_stub)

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
