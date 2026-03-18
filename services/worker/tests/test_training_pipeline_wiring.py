"""Tests for TrainingPipeline wiring — ModelPublisher integration + DB persistence.

Verifies:
- Pipeline publishes via ModelPublisher (not direct Redis SET)
- Champion/challenger role selection based on existing model
- DB persistence of model records to ml_features.models
- Failure isolation (publish/persist failures don't crash pipeline)
- SQL uses correct DB column names (ts/o/h/l/c/v not timestamp/open/...)
- ml_tasks.train_model delegates to TrainingPipeline
"""
from __future__ import annotations

import sys
from types import ModuleType
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _generate_candles(n: int = 2000) -> list[dict]:
    """Generate synthetic OHLCV candles with realistic price movement."""
    rng = np.random.RandomState(42)
    price = 1000.0
    candles: list[dict] = []
    for _ in range(n):
        change = rng.normal(0, 2.0)
        o = price
        h = o + abs(rng.normal(0, 1.5))
        l = o - abs(rng.normal(0, 1.5))  # noqa: E741
        c = o + change
        h = max(h, o, c)
        l = min(l, o, c)  # noqa: E741
        v = max(100, int(rng.normal(100000, 30000)))
        candles.append({
            "timestamp": None,
            "open": float(o),
            "high": float(h),
            "low": float(l),
            "close": float(c),
            "volume": float(v),
        })
        price = c
    return candles


def _make_fake_trainer(name: str = "fake") -> MagicMock:
    """Create a fake trainer that returns a model with predict_proba."""
    trainer = MagicMock()
    trainer.name = name
    trainer.default_params.return_value = {"param1": 1}

    def _train(X: np.ndarray, y: np.ndarray, params: dict | None = None, *, eval_set=None) -> MagicMock:
        model = MagicMock()
        n_classes = len(np.unique(y))
        rng = np.random.RandomState(0)

        def _predict_proba(X_test: np.ndarray) -> np.ndarray:
            return rng.dirichlet([1] * n_classes, size=len(X_test))

        model.predict_proba = _predict_proba
        model.feature_importances_ = rng.random(X.shape[1])
        return model

    trainer.train = _train
    return trainer


def _run_pipeline_with_publisher_mock(
    mock_publisher: MagicMock,
    mock_asyncpg_mod: ModuleType,
    config,
    redis=None,
):
    """Helper: patch ModelPublisher at source module + get_trainer."""
    fake_trainer = _make_fake_trainer("fake_model")
    return (
        patch("src.ml.model_registry.get_trainer", return_value=fake_trainer),
        patch("src.ml.model_publisher.ModelPublisher", return_value=mock_publisher),
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def mock_asyncpg():
    """Patch asyncpg with mock returning 2000 candles."""
    fake_asyncpg = ModuleType("asyncpg")
    mock_conn = MagicMock()
    mock_conn.fetch = AsyncMock(return_value=_generate_candles(2000))
    mock_conn.execute = AsyncMock()
    mock_conn.close = AsyncMock()
    fake_asyncpg.connect = AsyncMock(return_value=mock_conn)  # type: ignore[attr-defined]

    old = sys.modules.get("asyncpg")
    sys.modules["asyncpg"] = fake_asyncpg  # type: ignore[assignment]
    yield fake_asyncpg, mock_conn
    if old is not None:
        sys.modules["asyncpg"] = old
    else:
        sys.modules.pop("asyncpg", None)


@pytest.fixture()
def mock_asyncpg_few():
    """Patch asyncpg with only 50 candles (below min_samples)."""
    fake_asyncpg = ModuleType("asyncpg")
    mock_conn = MagicMock()
    mock_conn.fetch = AsyncMock(return_value=_generate_candles(50))
    mock_conn.close = AsyncMock()
    fake_asyncpg.connect = AsyncMock(return_value=mock_conn)  # type: ignore[attr-defined]

    old = sys.modules.get("asyncpg")
    sys.modules["asyncpg"] = fake_asyncpg  # type: ignore[assignment]
    yield fake_asyncpg, mock_conn
    if old is not None:
        sys.modules["asyncpg"] = old
    else:
        sys.modules.pop("asyncpg", None)


@pytest.fixture()
def mock_publisher() -> MagicMock:
    """A mock ModelPublisher instance."""
    pub = MagicMock()
    pub.connect = AsyncMock()
    pub.close = AsyncMock()
    pub.publish_model = AsyncMock(return_value="ml:model:test:champion")
    return pub


# ---------------------------------------------------------------------------
# Tests: ModelPublisher integration
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_pipeline_uses_model_publisher(
    mock_asyncpg: tuple, mock_publisher: MagicMock,
) -> None:
    """Pipeline calls ModelPublisher.publish_model() with correct model_type."""
    from src.ml.training_pipeline import TrainingConfig, TrainingPipeline

    config = TrainingConfig(
        symbol="NSE:RELIANCE",
        model_types=("fake_model",),
        n_folds=3,
        purge_bars=5,
        embargo_bars=3,
        min_samples=500,
    )

    fake_trainer = _make_fake_trainer("fake_model")

    with (
        patch("src.ml.model_registry.get_trainer", return_value=fake_trainer),
        patch("src.ml.model_publisher.ModelPublisher", return_value=mock_publisher),
    ):
        pipeline = TrainingPipeline()
        result = await pipeline.run(config, db_url="postgresql://fake/db")

    assert result.best_model_type == "fake_model"
    mock_publisher.connect.assert_awaited_once()
    mock_publisher.publish_model.assert_awaited_once()

    call_kwargs = mock_publisher.publish_model.call_args
    assert call_kwargs.kwargs["model_type"] == "fake_model_signal_nse:reliance"
    assert call_kwargs.kwargs["role"] == "champion"


@pytest.mark.asyncio()
async def test_pipeline_publishes_champion_when_no_existing(
    mock_asyncpg: tuple, mock_publisher: MagicMock,
) -> None:
    """No existing champion in Redis -> role='champion'."""
    from src.ml.training_pipeline import TrainingConfig, TrainingPipeline

    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=None)  # No existing champion

    config = TrainingConfig(
        symbol="NSE:TCS",
        model_types=("fake_model",),
        n_folds=3,
        min_samples=500,
    )

    fake_trainer = _make_fake_trainer("fake_model")

    with (
        patch("src.ml.model_registry.get_trainer", return_value=fake_trainer),
        patch("src.ml.model_publisher.ModelPublisher", return_value=mock_publisher),
    ):
        pipeline = TrainingPipeline()
        await pipeline.run(config, db_url="postgresql://fake/db", redis=mock_redis)

    call_kwargs = mock_publisher.publish_model.call_args
    assert call_kwargs.kwargs["role"] == "champion"


@pytest.mark.asyncio()
async def test_pipeline_publishes_challenger_when_champion_exists(
    mock_asyncpg: tuple, mock_publisher: MagicMock,
) -> None:
    """Existing champion in Redis -> role='challenger'."""
    from src.ml.training_pipeline import TrainingConfig, TrainingPipeline

    mock_redis = AsyncMock()
    mock_redis.get = AsyncMock(return_value=b"existing_model_bytes")  # Champion exists

    config = TrainingConfig(
        symbol="NSE:TCS",
        model_types=("fake_model",),
        n_folds=3,
        min_samples=500,
    )

    fake_trainer = _make_fake_trainer("fake_model")

    with (
        patch("src.ml.model_registry.get_trainer", return_value=fake_trainer),
        patch("src.ml.model_publisher.ModelPublisher", return_value=mock_publisher),
    ):
        pipeline = TrainingPipeline()
        await pipeline.run(config, db_url="postgresql://fake/db", redis=mock_redis)

    call_kwargs = mock_publisher.publish_model.call_args
    assert call_kwargs.kwargs["role"] == "challenger"


# ---------------------------------------------------------------------------
# Tests: DB persistence
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_pipeline_persists_model_record(
    mock_asyncpg: tuple, mock_publisher: MagicMock,
) -> None:
    """Pipeline INSERT into ml_features.models after training."""
    from src.ml.training_pipeline import TrainingConfig, TrainingPipeline

    fake_asyncpg_mod, mock_conn = mock_asyncpg

    # For persistence: need a second connection
    persist_conn = MagicMock()
    persist_conn.execute = AsyncMock()
    persist_conn.close = AsyncMock()

    # First connect() call is for loading candles, second is for persist
    call_count = 0
    original_connect = fake_asyncpg_mod.connect

    async def _multi_connect(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return await original_connect(*args, **kwargs)
        return persist_conn

    fake_asyncpg_mod.connect = AsyncMock(side_effect=_multi_connect)

    config = TrainingConfig(
        symbol="NSE:SBIN",
        model_types=("fake_model",),
        n_folds=3,
        min_samples=500,
    )

    fake_trainer = _make_fake_trainer("fake_model")

    with (
        patch("src.ml.model_registry.get_trainer", return_value=fake_trainer),
        patch("src.ml.model_publisher.ModelPublisher", return_value=mock_publisher),
    ):
        pipeline = TrainingPipeline()
        result = await pipeline.run(config, db_url="postgresql://fake/db")

    assert result.best_model_type == "fake_model"
    # The persist call should have used the second connection
    persist_conn.execute.assert_awaited_once()
    sql_arg = persist_conn.execute.call_args[0][0]
    assert "ml_features.models" in sql_arg
    assert "ON CONFLICT (model_version) DO NOTHING" in sql_arg


# ---------------------------------------------------------------------------
# Tests: failure isolation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_pipeline_handles_publish_failure(mock_asyncpg: tuple) -> None:
    """ModelPublisher.connect() raises -> result still returned (no crash)."""
    from src.ml.training_pipeline import TrainingConfig, TrainingPipeline

    failing_publisher = MagicMock()
    failing_publisher.connect = AsyncMock(side_effect=ConnectionError("Redis down"))
    failing_publisher.close = AsyncMock()

    config = TrainingConfig(
        symbol="NSE:RELIANCE",
        model_types=("fake_model",),
        n_folds=3,
        min_samples=500,
    )

    fake_trainer = _make_fake_trainer("fake_model")

    with (
        patch("src.ml.model_registry.get_trainer", return_value=fake_trainer),
        patch("src.ml.model_publisher.ModelPublisher", return_value=failing_publisher),
    ):
        pipeline = TrainingPipeline()
        result = await pipeline.run(config, db_url="postgresql://fake/db")

    # Pipeline should still return a valid result despite publish failure
    assert result.best_model_type == "fake_model"
    assert result.train_samples > 0


# ---------------------------------------------------------------------------
# Tests: SQL column correctness
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_pipeline_sql_uses_correct_columns(
    mock_asyncpg: tuple, mock_publisher: MagicMock,
) -> None:
    """SQL must use ts/o/h/l/c/v (actual DB columns), not timestamp/open/...."""
    from src.ml.training_pipeline import TrainingConfig, TrainingPipeline

    fake_asyncpg_mod, mock_conn = mock_asyncpg

    config = TrainingConfig(
        symbol="NSE:RELIANCE",
        model_types=("fake_model",),
        n_folds=3,
        min_samples=500,
    )

    fake_trainer = _make_fake_trainer("fake_model")

    with (
        patch("src.ml.model_registry.get_trainer", return_value=fake_trainer),
        patch("src.ml.model_publisher.ModelPublisher", return_value=mock_publisher),
    ):
        pipeline = TrainingPipeline()
        await pipeline.run(config, db_url="postgresql://fake/db")

    # Verify the SQL passed to conn.fetch (first call is the 1m candle query;
    # subsequent calls are multi-TF queries from _load_multi_tf_candles)
    fetch_call = mock_conn.fetch.call_args_list[0]
    sql = fetch_call[0][0]

    # Must reference actual DB columns
    assert "ts AS timestamp" in sql
    assert "o AS open" in sql
    assert "h AS high" in sql
    assert "l AS low" in sql
    assert "c AS close" in sql
    assert "v AS volume" in sql
    assert "ohlcv_1m" in sql


@pytest.mark.asyncio()
async def test_pipeline_load_candles_daily(mock_asyncpg: tuple) -> None:
    """use_daily=True should query ohlcv_daily table."""
    from src.ml.training_pipeline import TrainingPipeline

    fake_asyncpg_mod, mock_conn = mock_asyncpg

    pipeline = TrainingPipeline()
    await pipeline._load_candles(
        db_url="postgresql://fake/db",
        symbol="NSE:RELIANCE",
        lookback_days=365,
        use_daily=True,
    )

    sql = mock_conn.fetch.call_args[0][0]
    assert "ohlcv_daily" in sql
    assert "ohlcv_1m" not in sql


# ---------------------------------------------------------------------------
# Tests: insufficient samples
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_pipeline_insufficient_samples(mock_asyncpg_few: tuple) -> None:
    """Below min_samples -> result with best_model_type='none', no publish."""
    from src.ml.training_pipeline import TrainingConfig, TrainingPipeline

    config = TrainingConfig(
        symbol="NSE:RELIANCE",
        min_samples=1000,
    )

    pipeline = TrainingPipeline()
    result = await pipeline.run(config, db_url="postgresql://fake/db")

    assert result.best_model_type == "none"
    assert result.train_samples == 0
    assert result.test_samples == 0


# ---------------------------------------------------------------------------
# Tests: ml_tasks integration
# ---------------------------------------------------------------------------


@pytest.mark.asyncio()
async def test_train_model_task_uses_pipeline() -> None:
    """ml_tasks._async_train_model delegates to TrainingPipeline.run()."""
    from src.ml.training_pipeline import TrainingResult

    mock_result = TrainingResult(
        symbol="NSE:RELIANCE",
        best_model_type="lightgbm",
        cv_log_loss=0.68,
        cv_accuracy=0.55,
        train_samples=1500,
        model_version="20260310T120000",
    )

    mock_pipeline_instance = MagicMock()
    mock_pipeline_instance.run = AsyncMock(return_value=mock_result)

    mock_config_instance = MagicMock()
    mock_config_instance.database_url = "postgresql+asyncpg://chetak:pass@vault:5432/trading_db"
    mock_config_instance.redis_url = "redis://pulse:6379"

    mock_redis_client = AsyncMock()
    mock_redis_client.aclose = AsyncMock()

    with (
        patch("src.config.WorkerConfig", return_value=mock_config_instance),
        patch("src.ml.training_pipeline.TrainingPipeline", return_value=mock_pipeline_instance),
        patch("redis.asyncio.from_url", return_value=mock_redis_client),
    ):
        from src.tasks.ml_tasks import _async_train_model

        result = await _async_train_model("NSE:RELIANCE", 180)

    assert result["symbol"] == "NSE:RELIANCE"
    assert result["status"] == "published"
    assert result["model_type"] == "lightgbm"
    assert result["cv_log_loss"] == 0.68
    assert result["cv_accuracy"] == 0.55
    assert result["train_samples"] == 1500
    assert result["version"] == "20260310T120000"

    # Verify pipeline.run() was called with redis= parameter
    mock_pipeline_instance.run.assert_awaited_once()
    call_kwargs = mock_pipeline_instance.run.call_args[1]
    assert "redis" in call_kwargs
    assert call_kwargs["redis"] is mock_redis_client
