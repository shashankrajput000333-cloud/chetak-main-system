"""Tests for HistoricalWriter retry, DLQ, and helper functions."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Load historical_writer directly to avoid src.tasks.__init__ pulling in Celery
_MODULE_PATH = Path(__file__).resolve().parent.parent / "src" / "tasks" / "historical_writer.py"
_spec = importlib.util.spec_from_file_location("src.tasks.historical_writer", _MODULE_PATH)
_mod = importlib.util.module_from_spec(_spec)
sys.modules["src.tasks.historical_writer"] = _mod
_spec.loader.exec_module(_mod)

HistoricalWriter = _mod.HistoricalWriter
_normalize_symbol = _mod._normalize_symbol
_epoch_ms_to_dt = _mod._epoch_ms_to_dt


class TestNormalizeSymbol:
    """Test _normalize_symbol strips broker suffixes."""

    def test_strips_eq_suffix(self):
        assert _normalize_symbol("NSE:RELIANCE-EQ") == "NSE:RELIANCE"

    def test_strips_index_suffix(self):
        assert _normalize_symbol("NSE:NIFTY50-INDEX") == "NSE:NIFTY50"

    def test_no_suffix_unchanged(self):
        assert _normalize_symbol("NSE:RELIANCE") == "NSE:RELIANCE"


class TestEpochConversion:
    """Test _epoch_ms_to_dt converts epoch-ms to UTC datetime."""

    def test_epoch_ms_to_utc_datetime(self):
        # 2024-01-15 10:30:00 UTC in epoch-ms
        epoch_ms = 1705311000000
        result = _epoch_ms_to_dt(epoch_ms)
        assert isinstance(result, datetime)
        assert result.tzinfo is not None
        assert result.tzinfo == UTC
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15


class TestHistoricalWriterRetry:
    """Test _flush_with_retry and DLQ logic."""

    def _make_writer(self) -> HistoricalWriter:
        return HistoricalWriter(
            dsn="postgresql://test:test@localhost/test",
            bootstrap_servers="localhost:9092",
        )

    def _make_batch(self) -> list[tuple]:
        ts = datetime(2024, 1, 15, 10, 30, 0, tzinfo=UTC)
        return [
            ("NSE:RELIANCE", ts, 2500.0, 100, 2499.5, 2500.5, "fyers", 1),
            ("NSE:INFY", ts, 1800.0, 200, 1799.5, 1800.5, "fyers", 2),
        ]

    def _wire_pool(self, writer: HistoricalWriter, mock_copy_fn) -> None:
        mock_conn = AsyncMock()
        mock_conn.copy_records_to_table = mock_copy_fn
        mock_cm = AsyncMock()
        mock_cm.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_cm.__aexit__ = AsyncMock(return_value=False)
        writer._pool = MagicMock()
        writer._pool.acquire = MagicMock(return_value=mock_cm)

    @pytest.mark.asyncio
    async def test_flush_retries_on_failure(self):
        writer = self._make_writer()
        batch = self._make_batch()

        call_count = 0

        async def always_fail(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            raise ConnectionError("DB down")

        self._wire_pool(writer, always_fail)

        with tempfile.TemporaryDirectory() as tmpdir, patch.object(
            _mod, "_DLQ_DIR", tmpdir
        ), patch.object(_mod, "asyncio") as mock_asyncio:
            mock_asyncio.sleep = AsyncMock()
            result = await writer._flush_with_retry(batch)

        assert result is False
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_flush_succeeds_on_second_attempt(self):
        writer = self._make_writer()
        batch = self._make_batch()

        call_count = 0

        async def fail_then_succeed(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ConnectionError("DB down")
            # Second call succeeds (returns None like real copy_records_to_table)

        self._wire_pool(writer, fail_then_succeed)

        with patch.object(_mod, "asyncio") as mock_asyncio:
            mock_asyncio.sleep = AsyncMock()
            result = await writer._flush_with_retry(batch)

        assert result is True
        assert call_count == 2

    @pytest.mark.asyncio
    async def test_dlq_written_on_final_failure(self):
        writer = self._make_writer()
        batch = self._make_batch()

        async def always_fail(*args, **kwargs):
            raise ConnectionError("DB down")

        self._wire_pool(writer, always_fail)

        with tempfile.TemporaryDirectory() as tmpdir, patch.object(
            _mod, "_DLQ_DIR", tmpdir
        ), patch.object(_mod, "asyncio") as mock_asyncio:
            mock_asyncio.sleep = AsyncMock()
            result = await writer._flush_with_retry(batch)

            assert result is False

            # Verify DLQ file was created
            dlq_files = [f for f in os.listdir(tmpdir) if f.startswith("dlq_ticks_")]
            assert len(dlq_files) == 1

            dlq_path = os.path.join(tmpdir, dlq_files[0])
            with open(dlq_path) as f:
                lines = f.readlines()

            assert len(lines) == 2  # 2 rows in batch

            row0 = json.loads(lines[0])
            assert row0["symbol"] == "NSE:RELIANCE"
            assert row0["price"] == 2500.0
            assert row0["volume"] == 100

            row1 = json.loads(lines[1])
            assert row1["symbol"] == "NSE:INFY"
            assert row1["price"] == 1800.0


class TestHistoricalWriterDedup:
    """Test _dedup_batch removes duplicate ticks by (symbol, timestamp)."""

    def _make_writer(self) -> HistoricalWriter:
        """Create a HistoricalWriter via __new__ to skip __init__ side effects."""
        writer = HistoricalWriter.__new__(HistoricalWriter)
        return writer

    def test_dedup_removes_exact_duplicates(self):
        """Exact duplicate (same symbol+timestamp) keeps last occurrence."""
        writer = self._make_writer()
        ts = datetime(2026, 2, 28, 10, 0, 0, tzinfo=UTC)
        batch = [
            ("NSE:RELIANCE", ts, 2500.0, 100, 2499.5, 2500.5, "fyers", 1),
            ("NSE:RELIANCE", ts, 2500.5, 150, 2500.0, 2501.0, "fyers", 2),
            ("NSE:TCS", ts, 3500.0, 200, 3499.5, 3500.5, "fyers", 3),
        ]
        result = writer._dedup_batch(batch)
        assert len(result) == 2
        # Last-write-wins: RELIANCE should have the second row's price
        symbols = {row[0]: row for row in result}
        assert symbols["NSE:RELIANCE"][2] == 2500.5  # price from last occurrence
        assert symbols["NSE:TCS"][2] == 3500.0

    def test_dedup_preserves_different_timestamps(self):
        """Different timestamps for same symbol are NOT deduped."""
        writer = self._make_writer()
        ts1 = datetime(2026, 2, 28, 10, 0, 0, tzinfo=UTC)
        ts2 = datetime(2026, 2, 28, 10, 0, 1, tzinfo=UTC)
        batch = [
            ("NSE:RELIANCE", ts1, 2500.0, 100, 2499.5, 2500.5, "fyers", 1),
            ("NSE:RELIANCE", ts2, 2501.0, 110, 2500.5, 2501.5, "fyers", 2),
        ]
        result = writer._dedup_batch(batch)
        assert len(result) == 2

    def test_dedup_empty_batch(self):
        """Empty batch returns empty list."""
        writer = self._make_writer()
        result = writer._dedup_batch([])
        assert result == []
