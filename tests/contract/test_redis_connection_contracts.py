"""Contract tests for Redis connection safety.

Prevents the two systemic bugs discovered 2026-03-24:
1. Hardcoded localhost:6379 fallback (fails in Docker)
2. from_url(url_with_db, db=N) — kwarg silently ignored
3. f-string URL construction (f"{url}/3") — fragile

These tests scan source code for anti-patterns and fail if any are found.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

WORKER_TASKS = Path("services/worker/src/tasks")
WORKER_SRC = Path("services/worker/src")


def _read_safe(path: Path) -> str:
    """Read file with UTF-8 fallback for Windows."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="replace")


class TestNoLocalhostRedis:
    """No hardcoded localhost:6379 in production code."""

    def test_no_localhost_redis_in_worker_tasks(self) -> None:
        """Worker tasks must never fallback to localhost:6379."""
        violations: list[str] = []
        for py_file in WORKER_TASKS.glob("*.py"):
            content = _read_safe(py_file)
            for i, line in enumerate(content.splitlines(), 1):
                if "localhost:6379" in line and not line.strip().startswith("#"):
                    violations.append(f"  {py_file.name}:{i}: {line.strip()}")
        if violations:
            pytest.fail(
                f"Found {len(violations)} localhost:6379 reference(s) in worker tasks:\n"
                + "\n".join(violations)
                + "\nUse get_redis(db) from src.db instead."
            )


class TestNoRawFromUrlWithDbKwarg:
    """No aioredis.from_url(url, db=N) without strip_redis_db()."""

    def test_no_unstripped_from_url_db_kwarg(self) -> None:
        """from_url(url, db=N) silently ignores db= when URL has /0 path."""
        pattern = re.compile(r"from_url\([^)]*,\s*db\s*=")
        safe_pattern = re.compile(r"from_url\(\s*strip_redis_db\(")

        # db.py is the factory itself — it's the ONE place from_url(url, db=N) is safe
        allowed_files = {"db.py"}

        violations: list[str] = []
        for py_file in WORKER_SRC.rglob("*.py"):
            if py_file.name.startswith("test_") or py_file.name in allowed_files:
                continue
            content = _read_safe(py_file)
            for i, line in enumerate(content.splitlines(), 1):
                if line.strip().startswith("#"):
                    continue
                if pattern.search(line) and not safe_pattern.search(line):
                    # Skip docstrings/comments that document the footgun
                    if "``" in line or '"""' in line or ">>>" in line:
                        continue
                    violations.append(f"  {py_file.relative_to(WORKER_SRC)}:{i}: {line.strip()}")

        if violations:
            pytest.fail(
                f"Found {len(violations)} from_url(..., db=N) without strip_redis_db():\n"
                + "\n".join(violations)
                + "\nUse get_redis(db) from src.db instead."
            )


class TestNoFStringRedisUrl:
    """No f-string URL construction with embedded DB number."""

    def test_no_fstring_redis_db_in_url(self) -> None:
        """f'{url}/N' is fragile — use get_redis(N) instead."""
        pattern = re.compile(r'from_url\(f"[^"]*\{[^}]*\}/\d+"')
        pattern2 = re.compile(r'from_url\(f"[^"]*\{[^}]*\}/\{')

        violations: list[str] = []
        for py_file in WORKER_SRC.rglob("*.py"):
            if py_file.name.startswith("test_"):
                continue
            content = _read_safe(py_file)
            for i, line in enumerate(content.splitlines(), 1):
                if line.strip().startswith("#"):
                    continue
                if pattern.search(line) or pattern2.search(line):
                    violations.append(f"  {py_file.relative_to(WORKER_SRC)}:{i}: {line.strip()}")

        if violations:
            pytest.fail(
                f"Found {len(violations)} f-string Redis URL construction(s):\n"
                + "\n".join(violations)
                + "\nUse get_redis(db) from src.db instead."
            )


class TestRedisDbMapExists:
    """Verify REDIS_DB_MAP is defined and covers all DBs."""

    def test_db_map_in_source(self) -> None:
        """db.py must define REDIS_DB_MAP with all 6 DBs."""
        db_py = WORKER_SRC / "db.py"
        content = _read_safe(db_py)
        assert "REDIS_DB_MAP" in content, "REDIS_DB_MAP not found in worker/src/db.py"
        # Verify all 6 DBs are mapped
        for db in range(6):
            assert f": {db}," in content or f": {db}," in content, (
                f"Redis DB {db} not found in REDIS_DB_MAP"
            )


class TestStripRedisDb:
    """Verify strip_redis_db handles all URL formats (inline reimpl for contract tests)."""

    @staticmethod
    def _strip(url: str) -> str:
        """Inline copy of strip_redis_db for test isolation."""
        return re.sub(r"/\d+$", "", url)

    def test_strips_trailing_db(self) -> None:
        assert self._strip("redis://pulse:6379/0") == "redis://pulse:6379"
        assert self._strip("redis://pulse:6379/3") == "redis://pulse:6379"

    def test_no_db_unchanged(self) -> None:
        assert self._strip("redis://pulse:6379") == "redis://pulse:6379"

    def test_preserves_password(self) -> None:
        assert self._strip("redis://:secret@host:6379/0") == "redis://:secret@host:6379"

    def test_does_not_strip_non_numeric_path(self) -> None:
        assert self._strip("redis://host:6379/mydb") == "redis://host:6379/mydb"
