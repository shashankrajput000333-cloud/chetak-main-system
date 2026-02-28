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
