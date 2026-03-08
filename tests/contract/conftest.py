"""Shared fixtures for contract tests.

Sets up sys.path so all shared packages are importable without pip install -e.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Repo root
REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# Add all shared package src dirs to sys.path
_PACKAGES = [
    "chetak-models",
    "chetak-events",
    "chetak-config-common",
    "chetak-infra-common",
    "chetak-strategies",
    "chetak-risk-common",
    "chetak-broker-common",
    "chetak-analytics-common",
    "chetak-projections",
    "chetak-features",
    "chetak-stubs",
]

for pkg in _PACKAGES:
    src_dir = REPO_ROOT / "packages" / pkg / "src"
    if src_dir.exists() and str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))

# Add service src dirs for cross-service contract validation
for svc in ["backend", "strategy-engine", "feed-processor", "simulation", "worker"]:
    src_dir = REPO_ROOT / "services" / svc / "src"
    if src_dir.exists() and str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
