"""Contract tests: enforce timestamp conventions across all services.

Grep-based source code scanning -- no running server needed.
"""
from __future__ import annotations

import re
import typing
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from chetak_config_common.clock import (
    IST,
    epoch_ms_to_utc,
    to_ist_date_str,
    trading_day_end_ms,
    trading_day_start_ms,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

# Directories containing production source code
_PROD_DIRS = [
    REPO_ROOT / "packages",
    REPO_ROOT / "services",
]

_EXCLUDED_DIRS = {"__pycache__", ".venv", "node_modules", ".worktrees"}


def _scan_py_files(
    dirs: list[Path],
    *,
    exclude_dirs: set[str] | None = None,
) -> list[Path]:
    """Collect all .py files from *dirs*, excluding specified directories."""
    excl = exclude_dirs or _EXCLUDED_DIRS
    result: list[Path] = []
    for d in dirs:
        if not d.exists():
            continue
        for p in d.rglob("*.py"):
            # Skip excluded dirs (check all parts of the path)
            if any(part in excl for part in p.parts):
                continue
            # Only include files under src/ (production code, not tests)
            if "src" in p.parts:
                result.append(p)
    return result


def _grep_files(
    pattern: re.Pattern[str],
    files: list[Path],
    *,
    exclude_filenames: set[str] | None = None,
) -> list[tuple[Path, int, str]]:
    """Return (path, lineno, line) for every match of *pattern* in *files*."""
    excl = exclude_filenames or set()
    hits: list[tuple[Path, int, str]] = []
    for fp in files:
        if fp.name in excl:
            continue
        try:
            text = fp.read_text(errors="ignore")
        except OSError:
            continue
        for i, line in enumerate(text.splitlines(), 1):
            # Skip comments and docstrings (rough heuristic: line starts with #)
            stripped = line.lstrip()
            if stripped.startswith("#"):
                continue
            if pattern.search(line):
                hits.append((fp, i, line.rstrip()))
    return hits


# ---------------------------------------------------------------------------
# Shared file list (computed once per session)
# ---------------------------------------------------------------------------

_ALL_PY = _scan_py_files(_PROD_DIRS)


# ===========================================================================
# TestEpochMsConvention
# ===========================================================================


class TestEpochMsConvention:
    """Verify canonical models use epoch-ms timestamps."""

    def test_base_event_default_timestamp_is_epoch_ms(self) -> None:
        """BaseEvent.__post_init__ fills timestamp via now_ms() (epoch-ms)."""
        from chetak_events.base import OrderEvent  # concrete subclass

        evt = OrderEvent(
            event_id="",
            timestamp=0,
            order_id="ORD-1",
            symbol="NSE:RELIANCE",
            user_id="u1",
        )
        # now_ms() returns epoch-ms which is > 1.5e12 for any date after 2017
        assert evt.timestamp > 1.5e12, (
            f"BaseEvent.timestamp should be epoch-ms, got {evt.timestamp}"
        )

    def test_kill_switch_msg_timestamp_is_epoch_ms(self) -> None:
        """KillSwitchSyncMessage default timestamp is epoch-ms int."""
        from chetak_models.kill_switch import KillSwitchSource, KillSwitchSyncMessage

        msg = KillSwitchSyncMessage(
            source=KillSwitchSource.OMS,
            triggered=True,
            reason="test",
        )
        assert isinstance(msg.timestamp, int), (
            f"KillSwitchSyncMessage.timestamp type should be int, got {type(msg.timestamp)}"
        )
        assert msg.timestamp > 1e12, (
            f"KillSwitchSyncMessage.timestamp should be epoch-ms, got {msg.timestamp}"
        )

    def test_normalized_tick_timestamp_field_is_int(self) -> None:
        """NormalizedTick.timestamp annotation must be int."""
        from chetak_models.tick import NormalizedTick

        hints = typing.get_type_hints(NormalizedTick)
        assert hints["timestamp"] is int, (
            f"NormalizedTick.timestamp annotation should be int, got {hints['timestamp']}"
        )


# ===========================================================================
# TestNoDeprecatedDatetime
# ===========================================================================


class TestNoDeprecatedDatetime:
    """Ensure deprecated datetime.utcnow() is not used in production source."""

    _UTCNOW_PAT = re.compile(r"datetime\.utcnow\(\)")

    def test_zero_utcnow_in_production_source(self) -> None:
        """Grep all production .py for datetime.utcnow() -- must be zero.

        datetime.utcnow() is deprecated in Python 3.12.  Use
        ``datetime.now(UTC)`` or ``chetak_config_common.clock.now_utc()``
        instead.
        """
        hits = _grep_files(
            self._UTCNOW_PAT,
            _ALL_PY,
            # clock.py mentions it in a docstring/comment only
            exclude_filenames={"clock.py"},
        )
        if hits:
            report = "\n".join(
                f"  {p.relative_to(REPO_ROOT)}:{ln}: {line}"
                for p, ln, line in hits
            )
            pytest.fail(
                f"Found {len(hits)} datetime.utcnow() usage(s) in production source:\n{report}\n"
                "Use datetime.now(UTC) or chetak_config_common.clock.now_utc() instead."
            )


# ===========================================================================
# TestNoInlineIST
# ===========================================================================


class TestNoInlineIST:
    """Inline IST timezone definitions must use chetak_config_common.clock.IST."""

    _IST_PAT = re.compile(r"timezone\(timedelta\(hours=5")

    def test_zero_inline_ist_definitions(self) -> None:
        """No inline ``timezone(timedelta(hours=5, minutes=30))`` outside canonical sources."""
        hits = _grep_files(
            self._IST_PAT,
            _ALL_PY,
            # Canonical IST definition lives in clock.py and market_calendar.py
            exclude_filenames={"clock.py", "market_calendar.py"},
        )
        if hits:
            report = "\n".join(
                f"  {p.relative_to(REPO_ROOT)}:{ln}: {line}"
                for p, ln, line in hits
            )
            pytest.fail(
                f"Found {len(hits)} inline IST definition(s):\n{report}\n"
                "Import IST from chetak_config_common.clock instead."
            )


# ===========================================================================
# TestNoInlineEpochMs
# ===========================================================================


class TestNoInlineEpochMs:
    """Inline epoch-ms computation must use chetak_config_common.clock.now_ms()."""

    _EPOCH_MS_PAT = re.compile(r"int\(time\.time\(\)\s*\*")

    def test_zero_inline_epoch_ms_pattern(self) -> None:
        """No ``int(time.time() * ...)`` outside canonical sources."""
        hits = _grep_files(
            self._EPOCH_MS_PAT,
            _ALL_PY,
            # clock.py defines now_ms(); kill_switch.py and tick.py use it
            # in default_factory for frozen dataclasses (can't call now_ms()
            # because it would create an import cycle or require config-common
            # dep in chetak-models)
            exclude_filenames={"clock.py", "kill_switch.py", "tick.py"},
        )
        if hits:
            report = "\n".join(
                f"  {p.relative_to(REPO_ROOT)}:{ln}: {line}"
                for p, ln, line in hits
            )
            pytest.fail(
                f"Found {len(hits)} inline epoch-ms computation(s):\n{report}\n"
                "Use chetak_config_common.clock.now_ms() instead."
            )


# ===========================================================================
# TestISTConsistency
# ===========================================================================


class TestISTConsistency:
    """IST constant must be consistent across all defining modules."""

    def test_clock_ist_offset(self) -> None:
        """chetak_config_common.clock.IST must be UTC+05:30."""
        assert IST.utcoffset(None) == timedelta(hours=5, minutes=30)

    def test_clock_ist_matches_market_calendar(self) -> None:
        """market_calendar.IST must equal clock.IST (if both exist)."""
        try:
            from chetak_models.market_calendar import IST as MC_IST
        except ImportError:
            pytest.skip("chetak_models.market_calendar.IST not available")
            return

        assert IST.utcoffset(None) == MC_IST.utcoffset(None), (
            f"clock.IST offset {IST.utcoffset(None)} != "
            f"market_calendar.IST offset {MC_IST.utcoffset(None)}"
        )


# ===========================================================================
# TestBoundaryEdgeCases
# ===========================================================================


class TestBoundaryEdgeCases:
    """Verify trading day boundary computations at IST edges."""

    def test_market_open_09_15_ist(self) -> None:
        """trading_day_start_ms for 2026-03-23 should be 09:15 IST."""
        ms = trading_day_start_ms(date(2026, 3, 23))
        dt = epoch_ms_to_utc(ms).astimezone(IST)
        assert dt.hour == 9
        assert dt.minute == 15
        assert dt.second == 0

    def test_market_close_15_30_ist(self) -> None:
        """trading_day_end_ms for 2026-03-23 should be 15:30 IST."""
        ms = trading_day_end_ms(date(2026, 3, 23))
        dt = epoch_ms_to_utc(ms).astimezone(IST)
        assert dt.hour == 15
        assert dt.minute == 30
        assert dt.second == 0

    def test_ist_midnight_rollover(self) -> None:
        """23:30 UTC should map to NEXT day in IST (05:00 IST = next day)."""
        # 2026-03-22 23:30 UTC = 2026-03-23 05:00 IST
        dt_utc = datetime(2026, 3, 22, 23, 30, tzinfo=UTC)
        ms = int(dt_utc.timestamp() * 1_000)
        ist_date_str = to_ist_date_str(ms)
        assert ist_date_str == "2026-03-23", (
            f"23:30 UTC on Mar 22 should be Mar 23 in IST, got {ist_date_str}"
        )


# ===========================================================================
# TestSecondsVsMillisDetection
# ===========================================================================


class TestSecondsVsMillisDetection:
    """Validate that epoch_ms_to_utc rejects epoch-seconds."""

    def test_epoch_seconds_rejected_by_epoch_ms_to_utc(self) -> None:
        """Passing epoch-seconds (not milliseconds) must raise ValueError."""
        import time

        epoch_s = int(time.time())
        with pytest.raises(ValueError, match="outside valid range"):
            epoch_ms_to_utc(epoch_s)


# ===========================================================================
# TestOHLCVColumnNames
# ===========================================================================


class TestOHLCVColumnNames:
    """Verify SQL queries use correct column names for time columns.

    Convention: OHLCV tables use ``ts``, fills/orders use ``timestamp``.
    These tests extract SQL string literals from source and check column
    references within them -- ignoring docstrings, comments, and Python
    variable names.
    """

    @staticmethod
    def _extract_sql_blocks(source: str) -> list[str]:
        """Extract string literals that look like SQL from Python source.

        Requires at least one SQL statement keyword (SELECT/INSERT/UPDATE/
        DELETE/WITH) at the start of a line (after optional whitespace) to
        distinguish real SQL queries from docstrings that merely mention
        SQL terms.
        """
        # A SQL block must have a statement-level keyword at the start of a line
        sql_stmt = re.compile(
            r"^\s*(?:SELECT|INSERT|UPDATE|DELETE|WITH)\b",
            re.IGNORECASE | re.MULTILINE,
        )
        blocks: list[str] = []
        for match in re.finditer(
            r'(?:"""(.*?)"""|\'\'\'(.*?)\'\'\')',
            source,
            re.DOTALL,
        ):
            text = match.group(1) or match.group(2) or ""
            if sql_stmt.search(text):
                blocks.append(text)
        return blocks

    def test_no_timestamp_column_in_ohlcv_queries(self) -> None:
        """OHLCV SQL queries must use ``ts`` column, not ``timestamp``.

        Scans SQL string literals in production code for queries referencing
        ohlcv tables that use ``timestamp`` as a column name.
        """
        ohlcv_pat = re.compile(r"\bohlcv", re.IGNORECASE)
        # Match "timestamp" used as a SQL column -- preceded by comma, SELECT,
        # WHERE, AND, or start-of-line whitespace.  Excludes TIMESTAMPTZ type
        # annotations and cast syntax (timestamp::).
        ts_col_pat = re.compile(
            r"(?:,\s*|SELECT\s+|WHERE\s+|AND\s+|ORDER\s+BY\s+)\btimestamp\b(?!tz|\s*::)",
            re.IGNORECASE,
        )

        hits: list[tuple[Path, str]] = []
        for fp in _ALL_PY:
            try:
                source = fp.read_text(errors="ignore")
            except OSError:
                continue
            for block in self._extract_sql_blocks(source):
                if ohlcv_pat.search(block) and ts_col_pat.search(block):
                    snippet = block.strip()[:120].replace("\n", " ")
                    hits.append((fp, snippet))

        if hits:
            report = "\n".join(
                f"  {p.relative_to(REPO_ROOT)}: {snippet}"
                for p, snippet in hits
            )
            pytest.fail(
                f"Found {len(hits)} OHLCV SQL query(ies) using 'timestamp' instead of 'ts':\n{report}"
            )

    def test_no_ts_column_in_non_ohlcv_queries(self) -> None:
        """fills/orders SQL queries must use ``timestamp`` column, not ``ts``.

        Scans SQL string literals for queries referencing fills/orders tables
        that use ``ts`` as a column name instead of ``timestamp``.
        """
        fills_orders_pat = re.compile(
            r"\b(?:FROM|INTO)\s+(?:public\.)?(?:fills|orders)\b",
            re.IGNORECASE,
        )
        # Match bare "ts" as a SQL column name -- preceded by SELECT/comma/AND/WHERE
        # but NOT part of "ts::" (cast), "ohlcv_*" refs, or "AS ts" alias.
        bare_ts_col_pat = re.compile(
            r"(?:,\s*|SELECT\s+|WHERE\s+|AND\s+|ORDER\s+BY\s+)\bts\b(?!\w|::)",
            re.IGNORECASE,
        )

        hits: list[tuple[Path, str]] = []
        for fp in _ALL_PY:
            try:
                source = fp.read_text(errors="ignore")
            except OSError:
                continue
            for block in self._extract_sql_blocks(source):
                if fills_orders_pat.search(block) and bare_ts_col_pat.search(block):
                    # Exclude "AS ts" aliasing (legitimate SQL alias)
                    if re.search(r"\bAS\s+ts\b", block, re.IGNORECASE):
                        continue
                    snippet = block.strip()[:120].replace("\n", " ")
                    hits.append((fp, snippet))

        if hits:
            report = "\n".join(
                f"  {p.relative_to(REPO_ROOT)}: {snippet}"
                for p, snippet in hits
            )
            pytest.fail(
                f"Found {len(hits)} fills/orders SQL query(ies) using 'ts' instead of 'timestamp':\n{report}"
            )
