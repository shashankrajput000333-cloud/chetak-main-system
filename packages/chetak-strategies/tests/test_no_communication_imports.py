"""CRITICAL: Verify chetak-strategies has NO communication imports.

This package must not import Redis, gRPC, Kafka, or Prometheus.
All infrastructure wiring belongs in Pod 6 service code.
"""

import ast
import importlib
import sys
from pathlib import Path


FORBIDDEN_MODULES = {
    "redis",
    "aioredis",
    "grpc",
    "grpcio",
    "kafka",
    "confluent_kafka",
    "prometheus_client",
    "prometheus_api_client",
}


def test_no_forbidden_imports() -> None:
    """Scan all .py files in chetak_strategies for forbidden imports."""
    pkg_dir = Path(__file__).parent.parent / "src" / "chetak_strategies"
    violations: list[str] = []

    for py_file in pkg_dir.rglob("*.py"):
        source = py_file.read_text(encoding="utf-8")
        try:
            tree = ast.parse(source, filename=str(py_file))
        except SyntaxError:
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in FORBIDDEN_MODULES:
                        violations.append(f"{py_file.name}:{node.lineno} imports {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root = node.module.split(".")[0]
                    if root in FORBIDDEN_MODULES:
                        violations.append(f"{py_file.name}:{node.lineno} imports from {node.module}")

    assert not violations, f"Forbidden imports found:\n" + "\n".join(violations)
