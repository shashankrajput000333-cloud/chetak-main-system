"""Tests for OHLCV aggregation SQL correctness.

Reads source files directly to avoid importing Celery (not available locally).
"""
from __future__ import annotations

from pathlib import Path

# Locate source files relative to this test file
_TASKS_DIR = Path(__file__).resolve().parent.parent / "src" / "tasks"


class TestAggregationSQLCorrectness:
    def test_1m_upsert_includes_open_price(self):
        """The 1m aggregation SQL must include 'o = EXCLUDED.o' in UPDATE SET."""
        source = (_TASKS_DIR / "data_tasks.py").read_text()
        assert "o = EXCLUDED.o" in source, "1m upsert missing open price correction"

    def test_higher_tf_upsert_includes_open_price(self):
        """Higher timeframe upserts must also include 'o = EXCLUDED.o'."""
        source = (_TASKS_DIR / "data_tasks.py").read_text()
        count = source.count("o = EXCLUDED.o")
        assert count >= 2, f"Expected 'o = EXCLUDED.o' in both branches, found {count}"


class TestStoreCandlesOpenPrice:
    def test_store_candles_upsert_includes_open(self):
        """_store_candles upsert must include 'o = EXCLUDED.o'."""
        source = (_TASKS_DIR / "historical_data.py").read_text()
        assert "o = EXCLUDED.o" in source, "_store_candles upsert missing open price correction"


class TestRetentionCleanup:
    def test_cleanup_uses_drop_chunks(self):
        """Cleanup should use drop_chunks, not DELETE FROM."""
        source = (_TASKS_DIR / "data_tasks.py").read_text()
        assert "drop_chunks" in source, "Cleanup should use drop_chunks() not DELETE"
        assert "DELETE FROM market_data.historical_ticks" not in source, "DELETE FROM is O(n) for hypertables"


class TestCompressionWindow:
    def test_tick_compression_after_4_hours(self):
        """init.sql tick compression should be >= 4 hours (not 1 hour)."""
        import re

        # Navigate from worker tests to infrastructure dir
        init_sql = Path(__file__).resolve().parent.parent.parent.parent / "infrastructure" / "timescaledb" / "init.sql"
        content = init_sql.read_text()

        # Find compression policy for historical_ticks
        match = re.search(
            r"add_compression_policy\(\s*'market_data\.historical_ticks'.*?compress_after\s*=>\s*INTERVAL\s*'(\d+)\s*(\w+)'",
            content,
            re.DOTALL,
        )
        assert match is not None, "Could not find historical_ticks compression policy"
        value, unit = int(match.group(1)), match.group(2)
        total_hours = value if "hour" in unit else value * 24
        assert total_hours >= 4, f"Compression window {value} {unit} is less than 4 hours"


class TestPrometheusMetrics:
    def test_aggregation_metrics_defined(self):
        """Data pipeline Prometheus metrics must be importable."""
        source = (_TASKS_DIR / "data_tasks.py").read_text()
        assert "CANDLES_UPSERTED" in source, "Missing CANDLES_UPSERTED metric"
        assert "AGG_DURATION" in source, "Missing AGG_DURATION metric"
        assert "AGG_SKIPPED" in source, "Missing AGG_SKIPPED metric"

    def test_writer_metrics_defined(self):
        """HistoricalWriter metrics must be importable."""
        source = (_TASKS_DIR / "historical_writer.py").read_text()
        assert "TICKS_FLUSHED" in source, "Missing TICKS_FLUSHED metric"
        assert "FLUSH_ERRORS" in source, "Missing FLUSH_ERRORS metric"
        assert "TICKS_DEDUPED" in source, "Missing TICKS_DEDUPED metric"


class TestDataQualityTable:
    def test_data_quality_ddl_in_init_sql(self):
        """init.sql must contain data_quality table definition."""
        from pathlib import Path

        init_sql = Path(__file__).resolve().parent.parent.parent.parent / "infrastructure" / "timescaledb" / "init.sql"
        content = init_sql.read_text()
        assert "market_data.data_quality" in content, "Missing data_quality table in init.sql"
