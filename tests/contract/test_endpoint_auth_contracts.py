"""Contract tests: verify endpoint authentication requirements.

Ensures that security-critical endpoints (kill switch, halt/resume, admin)
require the appropriate auth guards, and that public endpoints (health)
remain unauthenticated. Source-code grep approach -- no running server needed.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPO_ROOT / "services" / "backend"


def _read_backend_file(relative_path: str) -> str:
    """Read a file relative to BACKEND_ROOT."""
    try:
        return (BACKEND_ROOT / relative_path).read_text(errors="ignore")
    except OSError:
        return ""


# ---------------------------------------------------------------------------
# Kill switch auth contracts
# ---------------------------------------------------------------------------


class TestKillSwitchAuth:
    """Kill switch endpoints require admin role + trading PIN."""

    RISK_PY = _read_backend_file("src/api/v1/endpoints/risk.py")

    def test_kill_switch_activate_requires_pin(self) -> None:
        """POST /kill-switch/activate requires verify_trading_pin."""
        assert "verify_trading_pin" in self.RISK_PY, (
            "Kill switch activate must require trading PIN"
        )

    def test_kill_switch_activate_requires_admin(self) -> None:
        """POST /kill-switch/activate requires admin role."""
        assert 'require_roles("admin")' in self.RISK_PY, (
            "Kill switch activate must require admin role"
        )

    def test_strategy_halt_requires_pin(self) -> None:
        """POST /strategies/{id}/halt requires verify_trading_pin."""
        # Both halt and resume have verify_trading_pin
        assert self.RISK_PY.count("verify_trading_pin") >= 3, (
            "halt, resume, and kill switch endpoints must all require PIN"
        )


# ---------------------------------------------------------------------------
# Journal column whitelist contract
# ---------------------------------------------------------------------------


class TestJournalSecurity:
    """Journal PATCH has explicit column whitelist (defense in depth).

    Column allowlist lives in JournalServiceImpl (services/impl/journal_service.py)
    after the 9-layer architecture refactoring.
    """

    # Check both locations — endpoint (legacy) or service (refactored)
    JOURNAL_ENDPOINT = _read_backend_file("src/api/v1/endpoints/journal.py")
    JOURNAL_SERVICE = _read_backend_file("src/services/impl/journal_service.py")

    def test_updatable_cols_whitelist_exists(self) -> None:
        """Journal has column allowlist (frozenset) in endpoint or service."""
        has_in_endpoint = "_JOURNAL_UPDATABLE_COLS" in self.JOURNAL_ENDPOINT
        has_in_service = "_UPDATABLE_COLUMNS" in self.JOURNAL_SERVICE
        assert has_in_endpoint or has_in_service, (
            "No column allowlist found in journal endpoint or service"
        )

    def test_whitelist_is_restrictive(self) -> None:
        """Whitelist should contain only safe columns -- no id, user_id, etc."""
        # Check whichever file has the frozenset
        source = self.JOURNAL_SERVICE if "frozenset" in self.JOURNAL_SERVICE else self.JOURNAL_ENDPOINT
        dangerous_cols = {"id", "user_id", "created_at", "order_id"}
        frozenset_block = source.split("frozenset")[1].split(")")[0] if "frozenset" in source else ""
        for col in dangerous_cols:
            assert f'"{col}"' not in frozenset_block, (
                f"Dangerous column '{col}' must not be in column allowlist"
            )


# ---------------------------------------------------------------------------
# Health endpoint public access contract
# ---------------------------------------------------------------------------


class TestHealthEndpointPublic:
    """Health endpoint should NOT require authentication."""

    MAIN_PY = _read_backend_file("src/main.py")

    def test_health_endpoint_defined_at_app_level(self) -> None:
        """/health is defined at app level, not behind auth-protected api_router."""
        assert "@app.get" in self.MAIN_PY, (
            "main.py must have app-level route decorators"
        )
        assert "/health" in self.MAIN_PY, (
            "/health endpoint must exist in main.py"
        )

    def test_healthz_endpoint_exists(self) -> None:
        """/healthz endpoint exists for k8s-style probes."""
        assert "/healthz" in self.MAIN_PY, (
            "/healthz endpoint must exist in main.py"
        )


# ---------------------------------------------------------------------------
# Auth import contract
# ---------------------------------------------------------------------------


class TestAuthImportConsistency:
    """Verify auth dependencies are imported from the correct module."""

    def test_risk_imports_from_core_auth(self) -> None:
        """Risk endpoints import auth from core.auth, not a local module."""
        risk_py = _read_backend_file("src/api/v1/endpoints/risk.py")
        assert "from ....core.auth import" in risk_py, (
            "Risk endpoints must import auth from core.auth"
        )

    def test_journal_imports_from_core_auth(self) -> None:
        """Journal endpoints import auth from core.auth."""
        journal_py = _read_backend_file("src/api/v1/endpoints/journal.py")
        assert "from ....core.auth import" in journal_py, (
            "Journal endpoints must import auth from core.auth"
        )
