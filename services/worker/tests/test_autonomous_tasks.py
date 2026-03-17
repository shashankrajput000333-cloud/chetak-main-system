"""Tests for autonomous pipeline Celery tasks (train, learn, validate, HMM)."""
from __future__ import annotations

import json
from datetime import date, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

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
# TrainingPipeline task tests
# ---------------------------------------------------------------------------


class TestTrainAutonomousPipeline:
    def test_happy_path(self) -> None:
        """Trains each symbol via TrainingPipeline, returns summary."""
        from src.ml.training_pipeline import TrainingResult
        from src.tasks.autonomous_tasks import train_autonomous_pipeline

        fake_result = TrainingResult(
            symbol="NSE:RELIANCE",
            best_model_type="lightgbm",
            cv_accuracy=0.65,
            train_samples=5000,
            model_version="20260310T120000",
        )

        mock_pipeline = AsyncMock(return_value=fake_result)
        mock_redis = MagicMock()
        mock_redis_ml = AsyncMock()
        mock_redis_ml.aclose = AsyncMock()

        with (
            patch(
                "src.tasks.autonomous_tasks._load_nifty200_symbols",
                return_value=["NSE:RELIANCE", "NSE:TCS"],
            ),
            patch(
                "src.tasks.autonomous_tasks._get_redis_client",
                return_value=mock_redis,
            ),
            patch(
                "src.ml.training_pipeline.TrainingPipeline.run",
                mock_pipeline,
            ),
            patch("src.config.WorkerConfig"),
            patch("redis.asyncio.from_url", return_value=mock_redis_ml),
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            result = train_autonomous_pipeline(self_mock, lookback_days=90)

        assert result["status"] == "completed"
        assert result["trained"] == 2
        assert result["failed"] == 0
        assert len(result["symbols"]) == 2
        assert mock_pipeline.call_count == 2

    def test_partial_failure(self) -> None:
        """One symbol fails, others succeed -- no crash."""
        from src.ml.training_pipeline import TrainingResult
        from src.tasks.autonomous_tasks import train_autonomous_pipeline

        good_result = TrainingResult(
            symbol="NSE:RELIANCE",
            best_model_type="xgboost",
            cv_accuracy=0.60,
            train_samples=3000,
            model_version="v1",
        )

        call_count = 0

        async def _side_effect(*args: object, **kwargs: object) -> TrainingResult:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise RuntimeError("DB connection failed")
            return good_result

        mock_redis = MagicMock()
        mock_redis_ml = AsyncMock()
        mock_redis_ml.aclose = AsyncMock()

        with (
            patch(
                "src.tasks.autonomous_tasks._load_nifty200_symbols",
                return_value=["NSE:RELIANCE", "NSE:TCS"],
            ),
            patch(
                "src.tasks.autonomous_tasks._get_redis_client",
                return_value=mock_redis,
            ),
            patch(
                "src.ml.training_pipeline.TrainingPipeline.run",
                side_effect=_side_effect,
            ),
            patch("src.config.WorkerConfig"),
            patch("redis.asyncio.from_url", return_value=mock_redis_ml),
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            result = train_autonomous_pipeline(self_mock, lookback_days=180)

        assert result["status"] == "completed"
        assert result["trained"] == 1
        assert result["failed"] == 1

    def test_no_symbols_returns_failed(self) -> None:
        """Empty symbol list returns failed status."""
        from src.tasks.autonomous_tasks import train_autonomous_pipeline

        with patch(
            "src.tasks.autonomous_tasks._load_nifty200_symbols",
            return_value=[],
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            result = train_autonomous_pipeline(self_mock)

        assert result["status"] == "failed"
        assert "No symbols" in result["error"]


# ---------------------------------------------------------------------------
# DailyLearning task tests
# ---------------------------------------------------------------------------


class TestDailyLearning:
    def test_with_outcomes(self) -> None:
        """DailyLearner.analyze called with today's orders."""
        from src.tasks.autonomous_tasks import daily_learning

        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = [
            {
                "symbol": "NSE:RELIANCE",
                "side": "BUY",
                "status": "FILLED",
                "fill_price": 2500.0,
                "quantity": 1,
                "parameters": json.dumps({"regime": "trending", "strategy_type": "ema_crossover"}),
            },
            {
                "symbol": "NSE:TCS",
                "side": "SELL",
                "status": "FILLED",
                "fill_price": 3200.0,
                "quantity": 1,
                "parameters": json.dumps({"regime": "low_vol", "strategy_type": "macd_momentum"}),
            },
        ]
        mock_conn.execute = AsyncMock()

        with (
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch("src.config.WorkerConfig"),
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            result = daily_learning(self_mock)

        assert result["status"] == "completed"
        assert result["total_trades"] == 2
        # BUY=1 (actual=1, winning), SELL=1 (actual=0, not winning)
        assert result["winning_trades"] == 1
        # DB insert should have been called
        assert mock_conn.execute.call_count >= 1

    def test_no_trades(self) -> None:
        """Empty orders result in accuracy=0."""
        from src.tasks.autonomous_tasks import daily_learning

        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = []
        mock_conn.execute = AsyncMock()

        with (
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch("src.config.WorkerConfig"),
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            result = daily_learning(self_mock)

        assert result["status"] == "completed"
        assert result["total_trades"] == 0
        assert result["accuracy"] == 0.0

    def test_triggers_retrain(self) -> None:
        """Degraded model triggers train_models_batch.delay()."""
        from src.ml.daily_learner import LearningResult
        from src.tasks.autonomous_tasks import daily_learning

        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = [
            {
                "symbol": "NSE:RELIANCE",
                "side": "BUY",
                "status": "FILLED",
                "fill_price": 2500.0,
                "quantity": 1,
                "parameters": "{}",
            },
        ]
        mock_conn.execute = AsyncMock()

        # Patch DailyLearner to report degradation
        mock_learner_result = LearningResult(
            date=date.today(),
            accuracy=0.30,
            total_trades=1,
            winning_trades=0,
            model_degraded=True,
            retrain_triggered=True,
            insights=["all strategies underperform"],
        )

        mock_batch_delay = MagicMock()

        with (
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch("src.config.WorkerConfig"),
            patch(
                "src.ml.daily_learner.DailyLearner.analyze",
                return_value=mock_learner_result,
            ),
            patch(
                "src.tasks.autonomous_tasks.daily_learning.__wrapped__",
                None,
            ) if False else patch(
                "src.tasks.ml_tasks.train_models_batch",
                MagicMock(delay=mock_batch_delay),
            ),
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            result = daily_learning(self_mock)

        assert result["status"] == "completed"
        assert result["retrain_triggered"] is True
        mock_batch_delay.assert_called_once()


# ---------------------------------------------------------------------------
# Walk-forward validation task tests
# ---------------------------------------------------------------------------


class TestWalkForwardValidate:
    def test_happy_path(self) -> None:
        """Walk-forward generates windows, trains per window, checks viability."""
        from src.ml.training_pipeline import TrainingResult
        from src.tasks.autonomous_tasks import walk_forward_validate

        fake_result = TrainingResult(
            symbol="NSE:RELIANCE",
            best_model_type="lightgbm",
            cv_accuracy=0.55,
            train_samples=2000,
            model_version="v1",
        )

        mock_redis = MagicMock()

        with (
            patch(
                "src.tasks.autonomous_tasks._load_nifty200_symbols",
                return_value=["NSE:RELIANCE"],
            ),
            patch(
                "src.tasks.autonomous_tasks._get_redis_client",
                return_value=mock_redis,
            ),
            patch(
                "src.ml.training_pipeline.TrainingPipeline.run",
                new_callable=AsyncMock,
                return_value=fake_result,
            ),
            patch("src.config.WorkerConfig"),
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            result = walk_forward_validate(
                self_mock, symbol="NSE:RELIANCE", lookback_days=180,
            )

        assert result["status"] == "completed"
        assert result["validated"] >= 1
        assert "NSE:RELIANCE" in result["results"]
        sym_result = result["results"]["NSE:RELIANCE"]
        assert "sharpe" in sym_result
        assert "viable" in sym_result
        assert "windows" in sym_result

    def test_insufficient_data_skip(self) -> None:
        """Symbol with no walk-forward windows is skipped."""
        from src.tasks.autonomous_tasks import walk_forward_validate

        mock_redis = MagicMock()

        with (
            patch(
                "src.tasks.autonomous_tasks._load_nifty200_symbols",
                return_value=["NSE:RELIANCE"],
            ),
            patch(
                "src.tasks.autonomous_tasks._get_redis_client",
                return_value=mock_redis,
            ),
            patch(
                "src.ml.walk_forward.generate_windows",
                return_value=[],
            ),
            patch("src.config.WorkerConfig"),
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            result = walk_forward_validate(
                self_mock, symbol="NSE:RELIANCE", lookback_days=30,
            )

        assert result["status"] == "completed"
        assert result["skipped"] == 1
        assert result["validated"] == 0


# ---------------------------------------------------------------------------
# HMM regime task tests
# ---------------------------------------------------------------------------


class TestTrainHMMRegime:
    def test_happy_path(self) -> None:
        """Trains HMM on Nifty candles and saves model + state to Redis."""
        import numpy as np

        from src.ml.hmm_regime import RegimeState
        from src.tasks.autonomous_tasks import train_hmm_regime

        # Generate 200 fake daily candle rows
        base_price = 20000.0
        candle_rows = []
        for i in range(200):
            close = base_price + np.random.randn() * 100
            candle_rows.append({"close": close})

        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = candle_rows

        mock_redis = MagicMock()

        fake_state = RegimeState(
            state_id=1,
            label="trending",
            probability=0.82,
            transition_probs=(0.1, 0.7, 0.15, 0.05),
        )

        with (
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch(
                "src.tasks.autonomous_tasks._get_redis_client",
                return_value=mock_redis,
            ),
            patch("src.config.WorkerConfig"),
            patch("src.ml.hmm_regime.HMMRegimeModel.train"),
            patch(
                "src.ml.hmm_regime.HMMRegimeModel.predict",
                return_value=fake_state,
            ),
            patch(
                "src.ml.hmm_regime.HMMRegimeModel.serialize",
                return_value=b"fake-model-bytes",
            ),
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            result = train_hmm_regime(self_mock, lookback_days=180)

        assert result["status"] == "completed"
        assert result["regime_label"] == "trending"
        assert result["regime_state_id"] == 1
        assert result["samples"] > 0

    def test_no_data_returns_skipped(self) -> None:
        """Insufficient candles return skipped status."""
        from src.tasks.autonomous_tasks import train_hmm_regime

        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = []  # no candles

        with (
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch("src.config.WorkerConfig"),
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            result = train_hmm_regime(self_mock, lookback_days=180)

        assert result["status"] == "skipped"
        assert "insufficient" in result["reason"]

    def test_saves_to_redis(self) -> None:
        """Verify Redis SET called with correct keys and TTL."""
        from src.ml.hmm_regime import RegimeState
        from src.tasks.autonomous_tasks import train_hmm_regime

        candle_rows = [{"close": 20000.0 + i * 10.0} for i in range(200)]

        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = candle_rows

        mock_redis = MagicMock()

        fake_state = RegimeState(
            state_id=0,
            label="low_vol",
            probability=0.95,
            transition_probs=(0.8, 0.1, 0.05, 0.05),
        )

        with (
            patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn),
            patch(
                "src.tasks.autonomous_tasks._get_redis_client",
                return_value=mock_redis,
            ),
            patch("src.config.WorkerConfig"),
            patch("src.ml.hmm_regime.HMMRegimeModel.train"),
            patch(
                "src.ml.hmm_regime.HMMRegimeModel.predict",
                return_value=fake_state,
            ),
            patch(
                "src.ml.hmm_regime.HMMRegimeModel.serialize",
                return_value=b"model-bytes",
            ),
        ):
            self_mock = MagicMock()
            self_mock.request.retries = 0
            self_mock.max_retries = 1

            train_hmm_regime(self_mock, lookback_days=180)

        # Verify model saved with 7-day TTL
        model_call = None
        state_call = None
        for call in mock_redis.set.call_args_list:
            key = call[0][0]
            if key == "ml:hmm:regime:model":
                model_call = call
            elif key == "ml:hmm:regime:state":
                state_call = call

        assert model_call is not None, "ml:hmm:regime:model not saved to Redis"
        assert model_call[0][1] == b"model-bytes"
        assert model_call[1]["ex"] == 7 * 86400  # 7-day TTL

        assert state_call is not None, "ml:hmm:regime:state not saved to Redis"
        state_data = json.loads(state_call[0][1])
        assert state_data["label"] == "low_vol"
        assert state_data["state_id"] == 0


# ---------------------------------------------------------------------------
# Gap-aware download tests
# ---------------------------------------------------------------------------


class TestGapAwareDownload:
    def test_skips_up_to_date_symbols(self) -> None:
        """Symbols with data up to end_date are skipped entirely."""
        import asyncio

        from src.tasks.autonomous_tasks import _async_bulk_download

        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = [
            {"symbol": "NSE:RELIANCE", "latest": date(2026, 3, 10)},
            {"symbol": "NSE:TCS", "latest": date(2026, 3, 10)},
        ]
        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        mock_redis = MagicMock()

        with (
            patch("src.tasks.autonomous_tasks._get_redis_client", return_value=mock_redis),
            patch("src.db.get_shared_pool", new_callable=AsyncMock, return_value=mock_pool),
            patch("src.tasks.autonomous_tasks._get_latest_dates", new_callable=AsyncMock,
                  return_value={"NSE:RELIANCE": date(2026, 3, 10), "NSE:TCS": date(2026, 3, 10)}),
            patch("src.config.WorkerConfig"),
        ):
            result = asyncio.run(
                _async_bulk_download(
                    ["NSE:RELIANCE", "NSE:TCS"],
                    start_date=date(2006, 1, 1),
                    end_date=date(2026, 3, 10),
                )
            )

        assert result["skipped"] == 2
        assert result["total_candles"] == 0

    def test_partial_gap_downloads_missing_range(self) -> None:
        """Symbol with data up to Mar 5 downloads from Mar 6 onwards."""
        import asyncio

        from src.tasks.autonomous_tasks import _async_bulk_download

        mock_conn = AsyncMock()
        mock_conn.fetch.return_value = []  # for _get_latest_dates
        mock_conn.execute = AsyncMock()

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        mock_redis = MagicMock()
        stored_candles = [{"ts": "2026-03-06", "open": 100, "high": 105, "low": 98, "close": 103, "volume": 1000}]

        with (
            patch("src.tasks.autonomous_tasks._get_redis_client", return_value=mock_redis),
            patch("src.db.get_shared_pool", new_callable=AsyncMock, return_value=mock_pool),
            patch("src.tasks.autonomous_tasks._get_latest_dates", new_callable=AsyncMock,
                  return_value={"NSE:RELIANCE": date(2026, 3, 5)}),
            patch("src.data.yahoo_fetcher.fetch_daily_ohlcv",
                  return_value={"NSE:RELIANCE": stored_candles}),
            patch("src.tasks.historical_data._store_daily_candles", new_callable=AsyncMock, return_value=1),
            patch("src.config.WorkerConfig"),
        ):
            result = asyncio.run(
                _async_bulk_download(
                    ["NSE:RELIANCE"],
                    start_date=date(2006, 1, 1),
                    end_date=date(2026, 3, 10),
                )
            )

        assert result["completed"] >= 1
        assert result["total_candles"] >= 1

    def test_full_gap_downloads_from_start(self) -> None:
        """Symbol with no data downloads from start_date."""
        import asyncio

        from src.tasks.autonomous_tasks import _async_bulk_download

        mock_conn = AsyncMock()
        mock_conn.execute = AsyncMock()

        mock_pool = MagicMock()
        mock_pool.acquire.return_value = _make_async_cm(mock_conn)

        mock_redis = MagicMock()

        with (
            patch("src.tasks.autonomous_tasks._get_redis_client", return_value=mock_redis),
            patch("src.db.get_shared_pool", new_callable=AsyncMock, return_value=mock_pool),
            patch("src.tasks.autonomous_tasks._get_latest_dates", new_callable=AsyncMock,
                  return_value={}),
            patch("src.data.yahoo_fetcher.fetch_daily_ohlcv",
                  return_value={"NSE:RELIANCE": [{"ts": "2026-01-01", "open": 100, "high": 105, "low": 98, "close": 103, "volume": 1000}]}),
            patch("src.tasks.historical_data._store_daily_candles", new_callable=AsyncMock, return_value=1),
            patch("src.config.WorkerConfig"),
        ):
            result = asyncio.run(
                _async_bulk_download(
                    ["NSE:RELIANCE"],
                    start_date=date(2016, 1, 1),
                    end_date=date(2026, 3, 10),
                )
            )

        assert result["completed"] >= 1


# ---------------------------------------------------------------------------
# Circuit breaker tests
# ---------------------------------------------------------------------------


class TestDownloadCircuitBreaker:
    def test_opens_after_threshold_failures(self) -> None:
        """Circuit breaker opens after 3 consecutive failures."""
        from src.tasks.autonomous_tasks import _DownloadCircuitBreaker

        cb = _DownloadCircuitBreaker(failure_threshold=3, cooldown_sec=60.0)
        assert cb.allow_request() is True

        cb.record_failure()
        cb.record_failure()
        assert cb.allow_request() is True  # Still closed after 2

        cb.record_failure()
        assert cb.allow_request() is False  # Open after 3

    def test_cooldown_to_half_open(self) -> None:
        """After cooldown, transitions to half-open and allows one request."""
        import time

        from src.tasks.autonomous_tasks import _DownloadCircuitBreaker

        cb = _DownloadCircuitBreaker(failure_threshold=1, cooldown_sec=0.01)
        cb.record_failure()
        # Breaker is open, but cooldown is very short
        time.sleep(0.02)
        # After cooldown elapsed, should transition to half-open and allow one
        assert cb.allow_request() is True  # Half-open allows one
        # Second call in half-open should be rejected
        assert cb.allow_request() is False

    def test_success_closes_breaker(self) -> None:
        """Recording success resets the breaker to closed."""
        from src.tasks.autonomous_tasks import _DownloadCircuitBreaker

        cb = _DownloadCircuitBreaker(failure_threshold=2, cooldown_sec=60.0)
        cb.record_failure()
        cb.record_failure()
        # Breaker is open
        cb.record_success()  # Reset
        assert cb._state == "closed"
        assert cb._consecutive_failures == 0
        assert cb.allow_request() is True
