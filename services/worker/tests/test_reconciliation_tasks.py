"""Tests for intra-day OHLCV reconciliation task."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

IST = timezone(timedelta(hours=5, minutes=30))


def _make_async_cm(obj):
    """Create async context manager mock for pool.acquire()."""
    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=obj)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


class TestTierSelection:
    def test_tier1_every_cycle(self):
        """Tier 1 symbols (positions) fetched every cycle."""
        from src.tasks.reconciliation_tasks import _select_tier_symbols

        result = _select_tier_symbols(
            cycle=0,
            position_symbols=["NSE:RELIANCE", "NSE:TCS"],
            strategy_symbols=["NSE:HDFCBANK", "NSE:INFY"],
        )
        assert set(result) == {"NSE:RELIANCE", "NSE:TCS"}

    def test_tier2_every_3rd_cycle(self):
        """Tier 2 symbols added every 3rd cycle (0-indexed: cycle 2, 5, 8...)."""
        from src.tasks.reconciliation_tasks import _select_tier_symbols

        result = _select_tier_symbols(
            cycle=2,
            position_symbols=["NSE:RELIANCE"],
            strategy_symbols=["NSE:HDFCBANK", "NSE:INFY"],
        )
        assert set(result) == {"NSE:RELIANCE", "NSE:HDFCBANK", "NSE:INFY"}

    def test_tier2_deduplicates(self):
        """Symbols in both tiers appear only once."""
        from src.tasks.reconciliation_tasks import _select_tier_symbols

        result = _select_tier_symbols(
            cycle=2,
            position_symbols=["NSE:RELIANCE"],
            strategy_symbols=["NSE:RELIANCE", "NSE:INFY"],
        )
        assert len(result) == 2
        assert set(result) == {"NSE:RELIANCE", "NSE:INFY"}


class TestCandleComparison:
    def test_broker_overwrite_corrects_candle(self):
        """Discrepant candle fully overwritten (not GREATEST/LEAST)."""
        from src.tasks.reconciliation_tasks import _compare_candles

        live = {"o": 100, "h": 104, "l": 100, "c": 103, "v": 45000}
        broker = {"o": 100, "h": 105, "l": 99, "c": 103, "v": 50000}
        corrections = _compare_candles("NSE:RELIANCE", live, broker, threshold_pct=0.1)
        fields = {c["field"] for c in corrections}
        assert "h" in fields  # 104 vs 105
        assert "l" in fields  # 100 vs 99
        assert "v" in fields  # 48000 vs 50000

    def test_no_correction_within_threshold(self):
        """Candles within threshold -> no correction."""
        from src.tasks.reconciliation_tasks import _compare_candles

        live = {"o": 100.0, "h": 105.0, "l": 99.0, "c": 103.0, "v": 50000}
        broker = {"o": 100.0, "h": 105.05, "l": 99.0, "c": 103.0, "v": 50100}
        corrections = _compare_candles("NSE:RELIANCE", live, broker, threshold_pct=0.1)
        assert len(corrections) == 0


class TestCorrectionLogging:
    @pytest.mark.asyncio
    async def test_correction_logged_to_data_quality(self):
        """Correction record written to data_quality table."""
        from src.tasks.reconciliation_tasks import _log_correction

        conn = AsyncMock()
        correction = {
            "symbol": "NSE:RELIANCE", "field": "h",
            "old": 104.0, "new": 105.0, "deviation_pct": 0.96,
            "candle_ts": datetime.now(IST),
        }
        await _log_correction(conn, correction)
        conn.execute.assert_called_once()
        sql = conn.execute.call_args[0][0]
        assert "data_quality" in sql


class TestPublish:
    @pytest.mark.asyncio
    async def test_publishes_recon_corrections(self):
        """Correction published to recon:corrections Redis channel."""
        from src.tasks.reconciliation_tasks import _publish_correction

        redis = AsyncMock()
        correction = {
            "symbol": "NSE:RELIANCE", "field": "h",
            "old": 104.0, "new": 105.0, "candle_ts": "2026-03-09T10:15:00+05:30",
        }
        await _publish_correction(redis, correction)
        redis.publish.assert_called_once()
        channel = redis.publish.call_args[0][0]
        assert channel == "recon:corrections"


class TestSkipConditions:
    @pytest.mark.asyncio
    async def test_skip_outside_market_hours(self):
        """Task returns early outside market hours."""
        from src.tasks.reconciliation_tasks import _reconcile_intraday_async

        with patch("src.tasks.reconciliation_tasks._is_trading_time", return_value=False):
            result = await _reconcile_intraday_async(
                dsn="postgresql://test", redis_url="redis://test", cycle=0,
            )
        assert result["skipped"] is True

    @pytest.mark.asyncio
    async def test_rate_limit_gap(self):
        """Verify RATE_LIMIT_GAP_S is >= 0.15s."""
        from src.tasks.reconciliation_tasks import RATE_LIMIT_GAP_S

        assert RATE_LIMIT_GAP_S >= 0.15
