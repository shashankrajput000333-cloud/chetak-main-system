"""Tests for TrainingPipeline — end-to-end ML training orchestration."""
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
        # Ensure h >= max(o, c) and l <= min(o, c)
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


def _make_async_cm(obj: MagicMock) -> MagicMock:
    """Wrap a MagicMock as an async context manager."""
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=obj)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def mock_asyncpg():
    """Patch asyncpg in sys.modules with a MagicMock."""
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


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def _make_fake_trainer(name: str = "fake") -> MagicMock:
    """Create a fake trainer that returns a model with predict_proba."""
    trainer = MagicMock()
    trainer.name = name
    trainer.default_params.return_value = {"param1": 1}

    def _train(X: np.ndarray, y: np.ndarray, params: dict | None = None, *, eval_set=None) -> MagicMock:
        model = MagicMock()
        n_classes = len(np.unique(y))
        # Simple: return random probabilities
        rng = np.random.RandomState(0)

        def _predict_proba(X_test: np.ndarray) -> np.ndarray:
            proba = rng.dirichlet([1] * n_classes, size=len(X_test))
            return proba

        model.predict_proba = _predict_proba
        model.feature_importances_ = rng.random(X.shape[1])
        return model

    trainer.train = _train
    return trainer


@pytest.mark.asyncio()
async def test_full_pipeline(mock_asyncpg: tuple) -> None:
    """Full pipeline: mock DB → features → labels → train → valid result."""
    from src.ml.training_pipeline import TrainingConfig, TrainingPipeline

    config = TrainingConfig(
        symbol="NSE:RELIANCE",
        lookback_days=180,
        model_types=("fake_model",),
        n_folds=3,
        purge_bars=5,
        embargo_bars=3,
        min_samples=500,
    )

    fake_trainer = _make_fake_trainer("fake_model")

    with patch("src.ml.model_registry.get_trainer", return_value=fake_trainer):
        pipeline = TrainingPipeline()
        result = await pipeline.run(config, db_url="postgresql://fake/db")

    assert result.symbol == "NSE:RELIANCE"
    assert result.best_model_type == "fake_model"
    assert result.train_samples > 0
    assert result.test_samples > 0
    assert result.cv_log_loss > 0.0
    assert result.cv_brier_score > 0.0
    assert 0.0 < result.cv_accuracy <= 1.0
    assert result.training_time_sec > 0.0
    assert result.model_version != ""


@pytest.mark.asyncio()
async def test_min_samples_guard(mock_asyncpg_few: tuple) -> None:
    """Too few candles → best_model_type='none', train_samples=0."""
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


def test_hyperopt_integration() -> None:
    """BayesianHyperOptimizer can be instantiated and has optimize()."""
    from src.ml.hyperopt import BayesianHyperOptimizer

    optimizer = BayesianHyperOptimizer(
        model_type="linear",
        n_trials=5,
        n_cv_splits=3,
    )
    assert hasattr(optimizer, "optimize")
    assert callable(optimizer.optimize)


def test_purged_cv_integration() -> None:
    """PurgedTimeSeriesCV with n_splits=3 → 3 splits, no train/test overlap."""
    from src.ml.purged_cv import PurgedTimeSeriesCV

    cv = PurgedTimeSeriesCV(n_splits=3, purge_pct=0.01, embargo_pct=0.01)
    X = np.random.randn(300, 5)

    splits = list(cv.split(X))
    assert len(splits) == 3

    for train_idx, test_idx in splits:
        # No overlap
        overlap = set(train_idx.tolist()) & set(test_idx.tolist())
        assert len(overlap) == 0, f"Train/test overlap: {overlap}"
        # All indices valid
        assert train_idx.max() < 300
        assert test_idx.max() < 300


def test_scoring_integration() -> None:
    """compute_all_scores with binary classification → has required keys."""
    from src.ml.scoring import compute_all_scores

    rng = np.random.RandomState(99)
    y_true = rng.randint(0, 2, size=200).astype(np.int64)
    y_proba = rng.dirichlet([1, 1], size=200)

    scores = compute_all_scores(y_true, y_proba)

    assert "log_loss" in scores
    assert "brier_score" in scores
    assert "accuracy" in scores
    assert "calibration_error" in scores

    assert scores["log_loss"] > 0.0
    assert scores["brier_score"] > 0.0
    assert 0.0 <= scores["accuracy"] <= 1.0


@pytest.mark.asyncio()
async def test_model_published_via_publisher(mock_asyncpg: tuple) -> None:
    """When model trained, ModelPublisher.publish_model() is called."""
    from src.ml.training_pipeline import TrainingConfig, TrainingPipeline

    mock_publisher = MagicMock()
    mock_publisher.connect = AsyncMock()
    mock_publisher.close = AsyncMock()
    mock_publisher.publish_model = AsyncMock(return_value="ml:model:test:champion")

    config = TrainingConfig(
        symbol="NSE:TCS",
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
    mock_publisher.publish_model.assert_awaited_once()
    call_kwargs = mock_publisher.publish_model.call_args
    assert call_kwargs.kwargs["model_type"] == "fake_model_signal_nse:tcs"
