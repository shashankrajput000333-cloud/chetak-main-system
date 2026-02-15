"""Shared fixtures for simulation (Pod 8) tests.

Ensures that shared packages (chetak-strategies, chetak-models) are
importable when running pytest locally without a full ``pip install -e``.
"""
from __future__ import annotations

import sys
from pathlib import Path

# ── Make shared packages importable ───────────────────────────────────
_repo_root = Path(__file__).resolve().parents[3]  # chetak-main-system/

_PACKAGE_SRC_DIRS = [
    _repo_root / "packages" / "chetak-strategies" / "src",
    _repo_root / "packages" / "chetak-models" / "src",
]

for pkg_dir in _PACKAGE_SRC_DIRS:
    _dir_str = str(pkg_dir)
    if pkg_dir.exists() and _dir_str not in sys.path:
        sys.path.insert(0, _dir_str)
