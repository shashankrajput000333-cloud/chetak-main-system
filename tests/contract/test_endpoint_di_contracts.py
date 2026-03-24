"""Contract tests: endpoint DI compliance after architectural consistency overhaul.

Verifies:
- Zero request.app.state in endpoint files (except auth.py)
- No leftover helper functions that bypass DI
- Startup validation exists
- /risk/metrics endpoint exists
- orders:state WS relay wired
- Advanced orders broadcast wired
"""
from __future__ import annotations

import pathlib

ENDPOINT_DIR = pathlib.Path(__file__).parent.parent.parent / "services" / "backend" / "src" / "api" / "v1" / "endpoints"
MAIN_PY = ENDPOINT_DIR.parent.parent.parent / "main.py"

# auth.py deferred — CSRF/session config reads are auth infrastructure
DEFERRED = {"auth.py"}


def test_no_app_state_in_endpoints():
    """Zero request.app.state access in endpoint files (except deferred)."""
    violations = []
    for f in sorted(ENDPOINT_DIR.glob("*.py")):
        if f.name in DEFERRED or f.name == "__init__.py":
            continue
        source = f.read_text(encoding="utf-8")
        for i, line in enumerate(source.splitlines(), 1):
            stripped = line.strip()
            if "app.state" in stripped and not stripped.startswith("#") and not stripped.startswith("NOTE:"):
                violations.append(f"{f.name}:{i}: {stripped}")
    assert violations == [], "app.state violations:\n" + "\n".join(violations)


def test_no_raw_helper_functions_in_endpoints():
    """No _get_pool, _get_redis, _get_arena_client, _get_oms_gateway, _get_redis_manager, _get_engine helper functions."""
    banned_patterns = [
        "def _get_pool", "def _get_redis(", "def _get_arena_client",
        "def _get_oms_gateway", "def _get_redis_manager", "def _get_engine(",
    ]
    violations = []
    for f in sorted(ENDPOINT_DIR.glob("*.py")):
        if f.name == "__init__.py":
            continue
        source = f.read_text(encoding="utf-8")
        for pattern in banned_patterns:
            if pattern in source:
                violations.append(f"{f.name}: has {pattern}")
    assert violations == [], "Helper function violations:\n" + "\n".join(violations)


def test_startup_validation_exists():
    """main.py must have _validate_startup function."""
    source = MAIN_PY.read_text()
    assert "_validate_startup" in source, "main.py missing _validate_startup"


def test_risk_metrics_endpoint_exists():
    """GET /risk/metrics must exist."""
    risk_path = ENDPOINT_DIR / "risk.py"
    source = risk_path.read_text()
    assert "get_risk_metrics" in source, "risk.py missing get_risk_metrics endpoint"


def test_orders_state_relay_subscribed():
    """main.py must subscribe to orders:state for WS relay."""
    source = MAIN_PY.read_text()
    assert "_relay_orders_state_to_ws" in source, "main.py missing orders:state relay"


def test_advanced_orders_broadcast():
    """advanced_orders.py must broadcast to WS after placement."""
    ao_path = ENDPOINT_DIR / "advanced_orders.py"
    source = ao_path.read_text()
    assert "broadcast_channel" in source, "advanced_orders.py missing WS broadcast"
