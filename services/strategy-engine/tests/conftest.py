"""Shared fixtures for strategy-engine tests.

Ensures that shared packages (chetak-strategies, chetak-models, chetak-risk-common)
are importable when running pytest locally without a full ``pip install -e``.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# ── Make shared packages importable ───────────────────────────────────
_repo_root = Path(__file__).resolve().parents[3]  # chetak-main-system/

_PACKAGE_SRC_DIRS = [
    _repo_root / "packages" / "chetak-strategies" / "src",
    _repo_root / "packages" / "chetak-models" / "src",
    _repo_root / "packages" / "chetak-risk-common" / "src",
    _repo_root / "packages" / "chetak-broker-common" / "src",
    _repo_root / "packages" / "chetak-config-common" / "src",
]

for pkg_dir in _PACKAGE_SRC_DIRS:
    _dir_str = str(pkg_dir)
    if pkg_dir.exists() and _dir_str not in sys.path:
        sys.path.insert(0, _dir_str)


# ── Fixtures ──────────────────────────────────────────────────────────

@pytest.fixture
def sample_fill():
    """Provide a sample OrderFill for position management tests."""
    from decimal import Decimal

    from src.models import OrderFill, OrderSide

    return OrderFill(
        order_id="test-order-1",
        strategy_id="test",
        symbol="NSE:RELIANCE-EQ",
        side=OrderSide.BUY,
        quantity=10,
        fill_price=Decimal("2456.75"),
        timestamp=1700000000000,
    )
