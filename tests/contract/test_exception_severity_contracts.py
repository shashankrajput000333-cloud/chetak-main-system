"""Contract tests: verify exception handling severity in critical paths.

The order path (submission → fill → reconciliation) must use proper
error logging (logger.error/exception), not silent swallowing.
Zero bare ``except:`` and zero ``except Exception: pass`` are enforced.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _read_file(relative_path: str) -> str:
    """Read a file relative to REPO_ROOT, returning empty string on failure."""
    try:
        return (REPO_ROOT / relative_path).read_text(errors="ignore")
    except OSError:
        return ""


def _find_python_files(directory: str) -> list[Path]:
    """Find all .py files under a directory."""
    src_dir = REPO_ROOT / directory
    if not src_dir.exists():
        return []
    return list(src_dir.rglob("*.py"))


# ---------------------------------------------------------------------------
# Order-path exception severity
# ---------------------------------------------------------------------------


ORDER_PATH_FILES = [
    "services/backend/src/oms/services/order_submission.py",
    "services/backend/src/oms/lifecycle/fill_tracker.py",
    "services/strategy-engine/src/communication/order_publisher.py",
    "services/backend/src/oms/lifecycle/order_lifecycle.py",
    "services/backend/src/oms/services/order_reconciliation.py",
]


class TestOrderPathExceptionSeverity:
    """Verify order-path files use logger.error/exception for caught exceptions."""

    def test_order_path_files_exist(self) -> None:
        """All order-path files must exist."""
        for rel_path in ORDER_PATH_FILES:
            full = REPO_ROOT / rel_path
            assert full.exists(), f"{rel_path} must exist"

    def test_order_path_uses_error_logging(self) -> None:
        """Order-path exception handlers must use logger.error or logger.exception."""
        for rel_path in ORDER_PATH_FILES:
            content = _read_file(rel_path)
            if not content:
                continue
            # Find except blocks
            if "except" not in content:
                continue
            # At least one logger.error or logger.exception call should exist
            has_error_logging = (
                "logger.error" in content or "logger.exception" in content
            )
            assert has_error_logging, (
                f"{rel_path} has exception handlers but no logger.error/exception calls"
            )


# ---------------------------------------------------------------------------
# No bare except: (without exception type) in services
# ---------------------------------------------------------------------------


class TestNoBareExcept:
    """Verify zero bare 'except:' (no type specified) in service source code."""

    # Regex matches 'except:' but not 'except SomeType:' or 'except (A, B):'
    BARE_EXCEPT_RE = re.compile(r"^\s*except\s*:\s*$", re.MULTILINE)

    def test_no_bare_except_in_backend(self) -> None:
        """Backend service must have zero bare except: blocks."""
        self._check_directory("services/backend/src")

    def test_no_bare_except_in_engine(self) -> None:
        """Strategy engine must have zero bare except: blocks."""
        self._check_directory("services/strategy-engine/src")

    def test_no_bare_except_in_worker(self) -> None:
        """Worker service must have zero bare except: blocks."""
        self._check_directory("services/worker/src")

    def test_no_bare_except_in_feed(self) -> None:
        """Feed processor must have zero bare except: blocks."""
        self._check_directory("services/feed-processor/src")

    def _check_directory(self, directory: str) -> None:
        files = _find_python_files(directory)
        violations: list[str] = []
        for f in files:
            content = f.read_text(errors="ignore")
            if self.BARE_EXCEPT_RE.search(content):
                violations.append(str(f.relative_to(REPO_ROOT)))
        assert not violations, (
            f"Bare 'except:' found in: {violations}"
        )


# ---------------------------------------------------------------------------
# No except Exception: pass (silent swallow) in services
# ---------------------------------------------------------------------------


class TestNoSilentExceptionSwallow:
    """Verify zero 'except Exception: pass' in order-path source code.

    Note: cleanup code (.close() followed by except/pass) is acceptable
    and excluded. This test targets the critical order/fill/signal path
    where silent exception swallowing would lose trading data.
    """

    # Match except Exception: followed by only pass (with optional whitespace)
    SWALLOW_RE = re.compile(
        r"except\s+Exception\s*:\s*\n\s+pass\s*$", re.MULTILINE
    )

    # Critical-path files where silent swallowing would be dangerous
    CRITICAL_FILES = ORDER_PATH_FILES + [
        "services/strategy-engine/src/services/signal_service.py",
        "services/strategy-engine/src/services/fill_processing.py",
        "services/backend/src/oms/gateway.py",
        "services/backend/src/oms/guards/protocol.py",
    ]

    def test_no_silent_swallow_in_order_path(self) -> None:
        """Critical order-path files must not silently swallow exceptions."""
        violations: list[str] = []
        for rel_path in self.CRITICAL_FILES:
            content = _read_file(rel_path)
            if content and self.SWALLOW_RE.search(content):
                violations.append(rel_path)
        assert not violations, (
            f"'except Exception: pass' found in critical path: {violations}"
        )
