"""Tests for platform readiness orchestrator (cold-start self-healing).

Covers: Fyers credential reading, intraday/daily data checks,
ML readiness pipeline (cold/warm/force), and platform status publishing.
"""
from __future__ import annotations

from datetime import timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

IST = timezone(timedelta(hours=5, minutes=30))


def _make_async_cm(return_value: object) -> object:
    """Create an async context manager that yields *return_value*."""

    class _ACM:
        async def __aenter__(self) -> object:
            return return_value

        async def __aexit__(self, *args: object) -> None:
            pass

    return _ACM()


# ---------------------------------------------------------------------------
# _get_fyers_creds tests
# ---------------------------------------------------------------------------


class TestGetFyersCreds:
    @pytest.mark.asyncio
    async def test_found(self) -> None:
        """HGETALL returns token + metadata JSON → parsed correctly."""
        mock_redis = AsyncMock()
        mock_redis.hgetall.return_value = {
            "access_token": "raw_token_abc",
            "metadata": '{"app_id": "FYERS_APP_123", "client_id": "CL_001"}',
        }
        mock_redis.aclose = AsyncMock()

        with patch("redis.asyncio.from_url", return_value=mock_redis):
            from src.tasks.platform_readiness import _get_fyers_creds

            result = await _get_fyers_creds("redis://localhost:6379")

        assert result is not None
        assert result["access_token"] == "raw_token_abc"
        assert result["app_id"] == "FYERS_APP_123"

    @pytest.mark.asyncio
    async def test_missing(self) -> None:
        """Empty HGETALL → returns None."""
        mock_redis = AsyncMock()
        mock_redis.hgetall.return_value = {}
        mock_redis.aclose = AsyncMock()

        with patch("redis.asyncio.from_url", return_value=mock_redis):
            from src.tasks.platform_readiness import _get_fyers_creds

            result = await _get_fyers_creds("redis://localhost:6379")

        assert result is None


# ---------------------------------------------------------------------------
# _ensure_intraday_data tests
# ---------------------------------------------------------------------------


class TestEnsureIntradayData:
    @pytest.mark.asyncio
    async def test_sufficient(self) -> None:
        """All symbols >= min_candles → no Fyers calls made."""
        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = [
            {"symbol": "NSE:RELIANCE", "cnt": 2000},
            {"symbol": "NSE:TCS", "cnt": 1500},
        ]
        mock_conn.close = AsyncMock()

        with (
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch(
                "src.tasks.platform_readiness._get_fyers_creds",
                new_callable=AsyncMock,
            ) as mock_creds,
        ):
            from src.tasks.platform_readiness import _ensure_intraday_data

            result = await _ensure_intraday_data(
                ["NSE:RELIANCE", "NSE:TCS"],
                min_candles=1000,
                db_url="postgresql://test/db",
                redis_url="redis://localhost",
            )

        assert result["status"] == "sufficient"
        assert result["symbols_backfilled"] == 0
        mock_creds.assert_not_called()

    @pytest.mark.asyncio
    async def test_backfills(self) -> None:
        """Symbol has 100 candles → Fyers called with correct args."""
        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = [
            {"symbol": "NSE:RELIANCE", "cnt": 100},
        ]
        mock_conn.close = AsyncMock()

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(AsyncMock())
        mock_pool.close = AsyncMock()

        with (
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch("asyncpg.create_pool", new_callable=AsyncMock, return_value=mock_pool),
            patch(
                "src.tasks.platform_readiness._get_fyers_creds",
                new_callable=AsyncMock,
                return_value={"access_token": "tok", "app_id": "app"},
            ),
            patch(
                "src.tasks.historical_data._fetch_fyers_candles",
                new_callable=AsyncMock,
                return_value=[{"timestamp": 1710000000, "open": 100, "high": 101, "low": 99, "close": 100.5, "volume": 1000}],
            ) as mock_fetch,
            patch(
                "src.tasks.historical_data._store_candles",
                new_callable=AsyncMock,
                return_value=1,
            ),
        ):
            from src.tasks.platform_readiness import _ensure_intraday_data

            result = await _ensure_intraday_data(
                ["NSE:RELIANCE"],
                min_candles=1000,
                db_url="postgresql://test/db",
                redis_url="redis://localhost",
            )

        assert result["status"] == "backfilled"
        assert result["symbols_backfilled"] == 1
        mock_fetch.assert_called_once()
        call_kwargs = mock_fetch.call_args
        assert call_kwargs[1]["app_id"] == "app"
        assert call_kwargs[1]["access_token"] == "tok"

    @pytest.mark.asyncio
    async def test_no_broker_token(self) -> None:
        """No IdentityService session → graceful skip."""
        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = [
            {"symbol": "NSE:RELIANCE", "cnt": 50},
        ]
        mock_conn.close = AsyncMock()

        with (
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch(
                "src.tasks.platform_readiness._get_fyers_creds",
                new_callable=AsyncMock,
                return_value=None,
            ),
        ):
            from src.tasks.platform_readiness import _ensure_intraday_data

            result = await _ensure_intraday_data(
                ["NSE:RELIANCE"],
                min_candles=1000,
                db_url="postgresql://test/db",
                redis_url="redis://localhost",
            )

        assert result["status"] == "no_broker_token"


# ---------------------------------------------------------------------------
# _ensure_daily_data tests
# ---------------------------------------------------------------------------


class TestEnsureDailyData:
    @pytest.mark.asyncio
    async def test_sufficient(self) -> None:
        """247 daily candles → no Yahoo calls."""
        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = [
            {"symbol": "NSE:NIFTY50", "cnt": 247},
        ]
        mock_conn.close = AsyncMock()

        with (
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch(
                "src.data.yahoo_fetcher.fetch_daily_ohlcv",
            ) as mock_yahoo,
        ):
            from src.tasks.platform_readiness import _ensure_daily_data

            result = await _ensure_daily_data(
                ["NSE:NIFTY50"], min_candles=60, db_url="postgresql://test/db",
            )

        assert result["status"] == "sufficient"
        mock_yahoo.assert_not_called()


# ---------------------------------------------------------------------------
# ensure_ml_ready tests
# ---------------------------------------------------------------------------


class TestEnsureMlReady:
    @pytest.mark.asyncio
    async def test_cold_start(self) -> None:
        """Redis empty, data sufficient → HMM trained + models trained + drift seeded."""
        from src.ml.training_pipeline import TrainingResult

        fake_result = TrainingResult(
            symbol="NSE:RELIANCE",
            best_model_type="lightgbm",
            cv_accuracy=0.62,
            train_samples=3000,
            model_version="20260317T080000",
        )

        # Mock async redis for model checks (returns no existing keys)
        mock_redis_check = AsyncMock()
        mock_redis_check.scan_iter = MagicMock(return_value=AsyncIterMock([]))
        mock_redis_check.aclose = AsyncMock()

        # Mock async redis for ML publishing
        mock_redis_ml = AsyncMock()
        mock_redis_ml.aclose = AsyncMock()

        # Mock async redis for drift verification
        mock_redis_drift = AsyncMock()
        mock_redis_drift.scan_iter = MagicMock(
            return_value=AsyncIterMock(["ml:drift_reference:NSE:RELIANCE"]),
        )
        mock_redis_drift.aclose = AsyncMock()

        # Sync redis for HMM check
        mock_sync_redis = MagicMock()
        mock_sync_redis.exists.return_value = 0  # HMM not present
        mock_sync_redis.close = MagicMock()

        def _aioredis_factory(*args, **kwargs):
            db = kwargs.get("db", 0)
            decode = kwargs.get("decode_responses", False)
            # First call per symbol: check (decode=True), second: train (decode=False)
            if db == 4 and decode is True:
                return mock_redis_check
            if db == 4 and decode is False:
                return mock_redis_ml
            return mock_redis_drift

        with (
            patch(
                "src.tasks.platform_readiness._ensure_daily_data",
                new_callable=AsyncMock,
                return_value={"status": "sufficient", "symbols_checked": 1, "symbols_backfilled": 0},
            ),
            patch(
                "src.tasks.platform_readiness._ensure_intraday_data",
                new_callable=AsyncMock,
                return_value={"status": "sufficient", "symbols_checked": 10, "symbols_backfilled": 0},
            ),
            patch(
                "src.tasks.platform_readiness._get_sync_redis",
                return_value=mock_sync_redis,
            ),
            patch(
                "src.tasks.autonomous_tasks._async_train_hmm",
                new_callable=AsyncMock,
                return_value={"status": "completed", "regime_label": "trending"},
            ) as mock_hmm,
            patch(
                "redis.asyncio.from_url",
                side_effect=_aioredis_factory,
            ),
            patch(
                "src.ml.training_pipeline.TrainingPipeline.run",
                new_callable=AsyncMock,
                return_value=fake_result,
            ) as mock_pipeline,
            patch("src.config.WorkerConfig"),
        ):
            from src.tasks.platform_readiness import _async_ensure_ml_ready

            result = await _async_ensure_ml_ready(force=False)

        assert result["status"] == "completed"
        assert result["hmm"]["action"] == "trained"
        mock_hmm.assert_called_once_with(180)
        # Pipeline called with redis= parameter (the critical fix)
        assert mock_pipeline.call_count == len(
            [d for d in result["models"]["details"] if d["action"] == "trained"],
        )

    @pytest.mark.asyncio
    async def test_all_present(self) -> None:
        """HMM + models + drift all exist → all skipped."""
        # Sync redis: HMM exists
        mock_sync_redis = MagicMock()
        mock_sync_redis.exists.return_value = 1
        mock_sync_redis.close = MagicMock()

        # Async redis: champions exist for every symbol
        # scan_iter is called once per symbol — must return fresh iterator each time
        def _make_check_redis():
            r = AsyncMock()
            r.scan_iter = MagicMock(
                side_effect=lambda **kw: AsyncIterMock(["ml:model:lgb:champion"]),
            )
            r.aclose = AsyncMock()
            return r

        # Drift check
        mock_redis_drift = AsyncMock()
        mock_redis_drift.scan_iter = MagicMock(
            side_effect=lambda **kw: AsyncIterMock(["ml:drift_reference:x"]),
        )
        mock_redis_drift.aclose = AsyncMock()

        def _aioredis_factory(*args, **kwargs):
            db = kwargs.get("db", 0)
            decode = kwargs.get("decode_responses", False)
            if db == 4 and decode is True:
                return _make_check_redis()
            return mock_redis_drift

        with (
            patch(
                "src.tasks.platform_readiness._ensure_daily_data",
                new_callable=AsyncMock,
                return_value={"status": "sufficient", "symbols_checked": 1, "symbols_backfilled": 0},
            ),
            patch(
                "src.tasks.platform_readiness._ensure_intraday_data",
                new_callable=AsyncMock,
                return_value={"status": "sufficient", "symbols_checked": 10, "symbols_backfilled": 0},
            ),
            patch(
                "src.tasks.platform_readiness._get_sync_redis",
                return_value=mock_sync_redis,
            ),
            patch("redis.asyncio.from_url", side_effect=_aioredis_factory),
            patch(
                "src.ml.training_pipeline.TrainingPipeline.run",
                new_callable=AsyncMock,
            ) as mock_pipeline,
            patch("src.config.WorkerConfig"),
        ):
            from src.tasks.platform_readiness import _async_ensure_ml_ready

            result = await _async_ensure_ml_ready(force=False)

        assert result["status"] == "completed"
        assert result["hmm"]["action"] == "skipped"
        assert result["models"]["skipped"] == 10
        mock_pipeline.assert_not_called()

    @pytest.mark.asyncio
    async def test_force_retrains(self) -> None:
        """force=True → retrains everything regardless of existence."""
        from src.ml.training_pipeline import TrainingResult

        fake_result = TrainingResult(
            symbol="NSE:RELIANCE",
            best_model_type="xgboost",
            cv_accuracy=0.60,
            train_samples=2000,
            model_version="20260317T080000",
        )

        # Sync redis: HMM exists (but force should retrain)
        mock_sync_redis = MagicMock()
        mock_sync_redis.exists.return_value = 1
        mock_sync_redis.close = MagicMock()

        mock_redis_check = AsyncMock()
        mock_redis_check.scan_iter = MagicMock(
            return_value=AsyncIterMock(["ml:model:lightgbm_signal_nse_reliance:champion"]),
        )
        mock_redis_check.aclose = AsyncMock()

        mock_redis_ml = AsyncMock()
        mock_redis_ml.aclose = AsyncMock()

        mock_redis_drift = AsyncMock()
        mock_redis_drift.scan_iter = MagicMock(
            return_value=AsyncIterMock(["ml:drift_reference:x"]),
        )
        mock_redis_drift.aclose = AsyncMock()

        def _aioredis_factory(*args, **kwargs):
            db = kwargs.get("db", 0)
            decode = kwargs.get("decode_responses", False)
            if db == 4 and decode is True:
                return mock_redis_check
            if db == 4 and decode is False:
                return mock_redis_ml
            return mock_redis_drift

        with (
            patch(
                "src.tasks.platform_readiness._ensure_daily_data",
                new_callable=AsyncMock,
                return_value={"status": "sufficient", "symbols_checked": 1, "symbols_backfilled": 0},
            ),
            patch(
                "src.tasks.platform_readiness._ensure_intraday_data",
                new_callable=AsyncMock,
                return_value={"status": "sufficient", "symbols_checked": 10, "symbols_backfilled": 0},
            ),
            patch(
                "src.tasks.platform_readiness._get_sync_redis",
                return_value=mock_sync_redis,
            ),
            patch(
                "src.tasks.autonomous_tasks._async_train_hmm",
                new_callable=AsyncMock,
                return_value={"status": "completed", "regime_label": "volatile"},
            ) as mock_hmm,
            patch("redis.asyncio.from_url", side_effect=_aioredis_factory),
            patch(
                "src.ml.training_pipeline.TrainingPipeline.run",
                new_callable=AsyncMock,
                return_value=fake_result,
            ) as mock_pipeline,
            patch("src.config.WorkerConfig"),
        ):
            from src.tasks.platform_readiness import _async_ensure_ml_ready

            result = await _async_ensure_ml_ready(force=True)

        assert result["status"] == "completed"
        assert result["hmm"]["action"] == "trained"
        mock_hmm.assert_called_once()
        # force=True should train all 10 symbols even though champions exist
        assert mock_pipeline.call_count == 10


# ---------------------------------------------------------------------------
# ensure_platform_ready tests
# ---------------------------------------------------------------------------


class TestEnsurePlatformReady:
    def test_publishes_status(self) -> None:
        """Writes platform:readiness:status to Redis DB 3."""
        mock_sync_redis = MagicMock()
        mock_sync_redis.close = MagicMock()

        fake_self = MagicMock()
        fake_self.request = MagicMock()
        fake_self.request.retries = 0

        with (
            patch(
                "src.tasks.platform_readiness._async_ensure_ml_ready",
                new_callable=AsyncMock,
                return_value={"status": "completed", "hmm": {"action": "skipped"}},
            ),
            patch(
                "src.tasks.platform_readiness._get_sync_redis",
                return_value=mock_sync_redis,
            ),
            patch("src.config.WorkerConfig"),
        ):
            from src.tasks.platform_readiness import ensure_platform_ready

            # bind=True tasks expect self as first arg
            result = ensure_platform_ready(fake_self)

        assert result["status"] == "completed"
        # Verify Redis set was called with platform:readiness:status
        mock_sync_redis.set.assert_called_once()
        call_args = mock_sync_redis.set.call_args
        assert call_args[0][0] == "platform:readiness:status"
        assert call_args[1]["ex"] == 86400  # 24h TTL


# ---------------------------------------------------------------------------
# Async iterator mock helper
# ---------------------------------------------------------------------------


class AsyncIterMock:
    """Async iterator that yields items from a list."""

    def __init__(self, items: list) -> None:
        self._items = list(items)
        self._index = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._index >= len(self._items):
            raise StopAsyncIteration
        item = self._items[self._index]
        self._index += 1
        return item
