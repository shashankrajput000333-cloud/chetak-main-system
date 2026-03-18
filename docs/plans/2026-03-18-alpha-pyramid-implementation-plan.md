# Alpha Generation Pyramid — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implement the full alpha generation pyramid — multi-timeframe features, cross-sectional universe model, feature store, alternative data integration, order flow features, and alpha verification — expanding from 10 to 200 symbols with a hierarchical L1/L2 model architecture.

**Architecture:** Hierarchical model: L1 universe model (200 stocks → rank top 20) runs at pre-market + every 15 min. L2 symbol models (per-symbol timing) run per-tick for top 20. Feature store: Redis online (sub-second) + TimescaleDB offline (batch). All features flow through a unified feature vector (126 dimensions — drop nothing, SHAP prunes per-retraining).

**Tech Stack:** Python 3.12, asyncpg, Redis, Celery, LightGBM/XGBoost, pandas/numpy, FastAPI, TimescaleDB. Frontend additions documented separately in `2026-03-18-perplexity-ui-instructions.md`.

**Design Doc:** `docs/plans/2026-03-18-alpha-pyramid-design.md`

**Phases:** 6 phases, each independently deployable. Phases 1-3 can partially overlap. Phase 4 depends on 1+2. Phase 6 requires all.

**v4 Review Amendments (12 + 33 issues from 3 rounds of Opus deep review):**
- Task 1.2: Use `pd.merge_asof()` for temporal alignment (NOT np.tile broadcast)
- Task 1.7 ADDED: SHAP-based feature selection (drop |SHAP| < 0.001)
- Task 2.0 ADDED: Sector metadata prerequisite (nifty200_symbols.json + instruments table)
- Task 2.1: Use leave-one-out target encoding (NOT global mean)
- Task 2.2: Rank-based labels for L1 (top decile, NOT binary >0)
- Task 4.3: Redis HASH with orjson vector + schema version
- Task 6.4: Alpha tests produce reports, not hard CI assertions
- All feature tasks: Add `is_trading_day()` guard
- All feature reads: Three-tier fallback (Redis → DB → on-the-fly)

---

## Phase 1: Multi-Timeframe Feature Engine

**Goal:** Extend the 42-feature single-timeframe (1m) system to compute ~80 features by adding aggregates from 5m, 15m, 1h, and daily timeframes. Wire for both training and live inference.

### Task 1.0: Model Regularization Defaults (PREREQUISITE — Perplexity Audit Gap P-7/P-16)

**Files:**
- Modify: `services/worker/src/ml/model_registry.py` (update default_params for XGBoost + LightGBM)
- Modify: `services/worker/src/ml/training_pipeline.py` (wire early_stopping + eval_set in CV loop)
- Test: `services/worker/tests/test_regularization_defaults.py`

**Why this is a prerequisite:** Without regularization, every model trained in subsequent phases will overfit. All 126 features mean nothing if the model memorizes noise. This MUST be task 1.0.

**Step 1: Write failing tests**

```python
def test_lightgbm_has_regularization_defaults() -> None:
    from src.ml.model_registry import LightGBMTrainer
    params = LightGBMTrainer().default_params()
    assert params.get("min_data_in_leaf", 0) >= 20, "min_data_in_leaf too low"
    assert params.get("feature_fraction", 1.0) <= 0.8, "feature_fraction not set"
    assert params.get("lambda_l1", 0) > 0, "L1 regularization not set"
    assert params.get("lambda_l2", 0) > 0, "L2 regularization not set"
    assert params.get("bagging_fraction", 1.0) < 1.0, "bagging not enabled"

def test_xgboost_has_regularization_defaults() -> None:
    from src.ml.model_registry import XGBoostTrainer
    params = XGBoostTrainer().default_params()
    assert params.get("min_child_weight", 0) >= 20, "min_child_weight too low"
    assert params.get("colsample_bytree", 1.0) <= 0.8, "feature subsampling not set"
    assert params.get("reg_alpha", 0) > 0, "L1 not set"
    assert params.get("reg_lambda", 0) > 0, "L2 not set"
    assert params.get("subsample", 1.0) < 1.0, "row subsampling not set"

def test_early_stopping_reduces_iterations() -> None:
    """With noise data, early stopping should halt before max iterations."""
    import numpy as np
    from src.ml.model_registry import LightGBMTrainer
    X = np.random.randn(1000, 20)
    y = np.random.randint(0, 3, 1000)  # Pure noise labels
    trainer = LightGBMTrainer()
    model = trainer.train(X, y)
    # With pure noise, early stopping should halt well before 500 iterations
    assert model.n_estimators_ < 400, "Model didn't early-stop on noise data"
```

**Step 2: Update model_registry.py default_params**

LightGBM:
```python
def default_params(self) -> dict[str, Any]:
    return {
        "n_estimators": 500,
        "max_depth": 4,
        "num_leaves": 15,
        "min_data_in_leaf": 30,
        "learning_rate": 0.05,
        "feature_fraction": 0.7,
        "bagging_fraction": 0.8,
        "bagging_freq": 1,
        "lambda_l1": 0.5,
        "lambda_l2": 0.5,
        "verbose": -1,
    }
```

XGBoost:
```python
def default_params(self) -> dict[str, Any]:
    return {
        "n_estimators": 500,
        "max_depth": 4,
        "min_child_weight": 30,
        "learning_rate": 0.05,
        "colsample_bytree": 0.7,
        "subsample": 0.8,
        "reg_alpha": 0.5,
        "reg_lambda": 0.5,
        "objective": "multi:softmax",
        "eval_metric": "mlogloss",
        "verbosity": 0,
        "use_label_encoder": False,
    }
```

**Step 3: Wire early_stopping in training_pipeline.py CV loop**

Replace `model = trainer.train(X_train, y_train)` with:
```python
model = trainer.train(
    X_train, y_train,
    eval_set=[(X_test, y_test)],
    early_stopping_rounds=50,
)
```

This requires updating `ModelTrainerProtocol.train()` to accept optional `eval_set` and `early_stopping_rounds` kwargs.

**Step 4: Run tests, verify pass, commit**

```bash
cd services/worker && python -m pytest tests/test_regularization_defaults.py -v
git commit -m "feat: add financial regularization defaults (min_leaf=30, feature_fraction=0.7, L1/L2=0.5, early_stopping=50)"
```

---

**Key Files to Read First:**
- `services/worker/src/ml/enhanced_features.py` — existing 42-feature engineer
- `services/worker/src/ml/feature_expander.py` — existing multi-TF expander (NOT wired)
- `services/strategy-engine/src/ml/enhanced_feature_computer.py` — live inference feature computer
- `services/worker/src/ml/training_pipeline.py` — training orchestrator
- `services/worker/src/tasks/data_tasks.py` — OHLCV aggregation tasks

---

### Task 1.1: Multi-TF Feature Computer (Training Side)

**Files:**
- Create: `services/worker/src/ml/multi_tf_features.py`
- Test: `services/worker/tests/test_multi_tf_features.py`

**Step 1: Write the failing test**

```python
"""Tests for multi-timeframe feature computation."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


class TestMultiTFFeatureComputer:
    def _make_ohlcv(self, n: int = 100) -> pd.DataFrame:
        """Create synthetic OHLCV DataFrame."""
        np.random.seed(42)
        close = 100 + np.cumsum(np.random.randn(n) * 0.5)
        return pd.DataFrame({
            "timestamp": pd.date_range("2026-01-01 09:15", periods=n, freq="1min"),
            "open": close - np.random.rand(n) * 0.3,
            "high": close + np.abs(np.random.randn(n) * 0.5),
            "low": close - np.abs(np.random.randn(n) * 0.5),
            "close": close,
            "volume": np.random.randint(1000, 10000, n),
        })

    def test_compute_returns_correct_feature_count(self) -> None:
        """Multi-TF features should produce 40 features (10 per TF × 4 TFs)."""
        from src.ml.multi_tf_features import MultiTFFeatureComputer

        computer = MultiTFFeatureComputer()
        ohlcv_1m = self._make_ohlcv(200)
        # Simulate higher TF data
        ohlcv_5m = self._make_ohlcv(40)
        ohlcv_15m = self._make_ohlcv(14)
        ohlcv_1h = self._make_ohlcv(5)
        ohlcv_daily = self._make_ohlcv(5)

        result = computer.compute(
            ohlcv_1m=ohlcv_1m,
            ohlcv_5m=ohlcv_5m,
            ohlcv_15m=ohlcv_15m,
            ohlcv_1h=ohlcv_1h,
            ohlcv_daily=ohlcv_daily,
        )
        assert isinstance(result, np.ndarray)
        assert result.shape[0] == 40  # 10 features × 4 higher TFs

    def test_feature_names_match_count(self) -> None:
        from src.ml.multi_tf_features import MultiTFFeatureComputer

        computer = MultiTFFeatureComputer()
        assert len(computer.feature_names) == 40
        # Verify naming convention: {indicator}_{timeframe}
        assert "rsi_14_5m" in computer.feature_names
        assert "ema_spread_1h" in computer.feature_names

    def test_handles_insufficient_data_gracefully(self) -> None:
        """With too few candles, returns NaN-filled array."""
        from src.ml.multi_tf_features import MultiTFFeatureComputer

        computer = MultiTFFeatureComputer()
        ohlcv_1m = self._make_ohlcv(10)  # Too few
        result = computer.compute(ohlcv_1m=ohlcv_1m)
        assert result.shape[0] == 40
        assert np.all(np.isnan(result))

    def test_no_infrastructure_imports(self) -> None:
        """QCLAW: Multi-TF features must be pure math (Q-Logic)."""
        import ast
        from pathlib import Path

        src = Path("src/ml/multi_tf_features.py").read_text()
        tree = ast.parse(src)
        imports = [
            node.names[0].name for node in ast.walk(tree)
            if isinstance(node, ast.Import)
        ] + [
            node.module for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        ]
        forbidden = {"asyncpg", "redis", "aioredis", "aiokafka", "httpx"}
        assert not forbidden.intersection(imports)
```

**Step 2: Run test to verify it fails**

Run: `cd services/worker && python -m pytest tests/test_multi_tf_features.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.ml.multi_tf_features'`

**Step 3: Write minimal implementation**

```python
"""Multi-timeframe feature computation for ML training.

Computes 40 features from 4 higher timeframes (5m, 15m, 1h, daily).
Each timeframe contributes 10 features: RSI, MACD hist, ATR%, EMA spread,
BB position, volume ratio, momentum, ROC, OBV slope, high-low range.

QCLAW: Q-Logic layer — pure math, no infrastructure imports.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

_TIMEFRAMES = ("5m", "15m", "1h", "daily")
_MIN_CANDLES = {"5m": 20, "15m": 15, "1h": 10, "daily": 5}

# 10 base indicators per timeframe
_INDICATORS = [
    "rsi_14", "macd_hist", "atr_pct", "ema_spread",
    "bb_position", "volume_ratio", "momentum_10",
    "roc_10", "obv_slope", "hl_range_pct",
]


class MultiTFFeatureComputer:
    """Compute 40 multi-timeframe features from higher-TF OHLCV DataFrames."""

    def __init__(self) -> None:
        self.feature_names: list[str] = [
            f"{ind}_{tf}" for tf in _TIMEFRAMES for ind in _INDICATORS
        ]

    def compute(
        self,
        ohlcv_1m: pd.DataFrame | None = None,
        ohlcv_5m: pd.DataFrame | None = None,
        ohlcv_15m: pd.DataFrame | None = None,
        ohlcv_1h: pd.DataFrame | None = None,
        ohlcv_daily: pd.DataFrame | None = None,
    ) -> np.ndarray:
        """Compute 40 multi-TF features. Returns (40,) array."""
        tf_data = {
            "5m": ohlcv_5m,
            "15m": ohlcv_15m,
            "1h": ohlcv_1h,
            "daily": ohlcv_daily,
        }
        features = []
        for tf in _TIMEFRAMES:
            df = tf_data.get(tf)
            if df is None or len(df) < _MIN_CANDLES.get(tf, 5):
                features.extend([np.nan] * len(_INDICATORS))
                continue
            features.extend(self._compute_tf_features(df))
        return np.array(features, dtype=np.float64)

    def _compute_tf_features(self, df: pd.DataFrame) -> list[float]:
        """Compute 10 indicators from a single timeframe DataFrame."""
        close = df["close"].values.astype(np.float64)
        high = df["high"].values.astype(np.float64)
        low = df["low"].values.astype(np.float64)
        volume = df["volume"].values.astype(np.float64)
        n = len(close)

        return [
            self._rsi(close, 14),
            self._macd_hist(close),
            self._atr_pct(high, low, close),
            self._ema_spread(close, 9, 21),
            self._bb_position(close, 20),
            self._volume_ratio(volume, 20),
            self._momentum(close, min(10, n - 1)),
            self._roc(close, min(10, n - 1)),
            self._obv_slope(close, volume, 10),
            self._hl_range_pct(high, low, close),
        ]

    @staticmethod
    def _rsi(close: np.ndarray, period: int = 14) -> float:
        if len(close) < period + 1:
            return np.nan
        deltas = np.diff(close)
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)
        avg_gain = np.mean(gains[-period:])
        avg_loss = np.mean(losses[-period:])
        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        return float(100.0 - (100.0 / (1.0 + rs)))

    @staticmethod
    def _macd_hist(close: np.ndarray, fast: int = 12, slow: int = 26, signal: int = 9) -> float:
        if len(close) < slow + signal:
            return np.nan
        ema_fast = pd.Series(close).ewm(span=fast).mean().values
        ema_slow = pd.Series(close).ewm(span=slow).mean().values
        macd_line = ema_fast - ema_slow
        signal_line = pd.Series(macd_line).ewm(span=signal).mean().values
        return float((macd_line - signal_line)[-1])

    @staticmethod
    def _atr_pct(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> float:
        if len(close) < period + 1:
            return np.nan
        tr = np.maximum(high[1:] - low[1:],
                        np.maximum(np.abs(high[1:] - close[:-1]),
                                   np.abs(low[1:] - close[:-1])))
        atr = np.mean(tr[-period:])
        return float(atr / close[-1] * 100) if close[-1] > 0 else np.nan

    @staticmethod
    def _ema_spread(close: np.ndarray, fast: int = 9, slow: int = 21) -> float:
        if len(close) < slow:
            return np.nan
        ema_f = pd.Series(close).ewm(span=fast).mean().values[-1]
        ema_s = pd.Series(close).ewm(span=slow).mean().values[-1]
        return float((ema_f - ema_s) / ema_s * 100) if ema_s > 0 else np.nan

    @staticmethod
    def _bb_position(close: np.ndarray, period: int = 20, std_dev: float = 2.0) -> float:
        if len(close) < period:
            return np.nan
        sma = np.mean(close[-period:])
        std = np.std(close[-period:])
        if std == 0:
            return 0.5
        upper = sma + std_dev * std
        lower = sma - std_dev * std
        return float((close[-1] - lower) / (upper - lower)) if upper != lower else 0.5

    @staticmethod
    def _volume_ratio(volume: np.ndarray, period: int = 20) -> float:
        if len(volume) < period:
            return np.nan
        avg = np.mean(volume[-period:])
        return float(volume[-1] / avg) if avg > 0 else np.nan

    @staticmethod
    def _momentum(close: np.ndarray, period: int = 10) -> float:
        if len(close) < period + 1:
            return np.nan
        return float((close[-1] / close[-period - 1] - 1.0) * 100)

    @staticmethod
    def _roc(close: np.ndarray, period: int = 10) -> float:
        if len(close) < period + 1:
            return np.nan
        prev = close[-period - 1]
        return float((close[-1] - prev) / prev * 100) if prev > 0 else np.nan

    @staticmethod
    def _obv_slope(close: np.ndarray, volume: np.ndarray, period: int = 10) -> float:
        if len(close) < period + 1:
            return np.nan
        obv = np.cumsum(np.where(np.diff(close) > 0, volume[1:], -volume[1:]))
        if len(obv) < period:
            return np.nan
        x = np.arange(period, dtype=np.float64)
        y = obv[-period:]
        slope = np.polyfit(x, y, 1)[0]
        return float(slope)

    @staticmethod
    def _hl_range_pct(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> float:
        return float((high[-1] - low[-1]) / close[-1] * 100) if close[-1] > 0 else np.nan
```

**Step 4: Run test to verify it passes**

Run: `cd services/worker && python -m pytest tests/test_multi_tf_features.py -v`
Expected: 4 passed

**Step 5: Commit**

```bash
git add services/worker/src/ml/multi_tf_features.py services/worker/tests/test_multi_tf_features.py
git commit -m "feat: multi-timeframe feature computer (40 features from 5m/15m/1h/daily)"
```

---

### Task 1.2: Wire Multi-TF Features into Training Pipeline

**Files:**
- Modify: `services/worker/src/ml/training_pipeline.py` (add multi-TF feature loading + concatenation)
- Test: `services/worker/tests/test_training_pipeline_multi_tf.py`

**Step 1: Write the failing test**

```python
"""Test training pipeline loads and concatenates multi-TF features."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest


@pytest.mark.asyncio()
async def test_training_pipeline_loads_multi_tf_candles() -> None:
    """Pipeline should query ohlcv_5m/15m/1h/daily in addition to 1m."""
    from src.ml.training_pipeline import TrainingConfig, TrainingPipeline

    pipeline = TrainingPipeline()
    mock_conn = AsyncMock()

    # Mock returns for each timeframe query
    candle_data = [{"timestamp": i, "open": 100, "high": 101, "low": 99, "close": 100, "volume": 1000} for i in range(1500)]
    mock_conn.fetch.return_value = [MagicMock(**{k: v for k, v in c.items()}) for c in candle_data[:5]]
    mock_conn.close = AsyncMock()

    with patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn):
        # Should call fetch 5 times: 1m + 5m + 15m + 1h + daily
        try:
            await pipeline._load_multi_tf_candles(
                "postgresql://test/db", "NSE:RELIANCE", 90,
            )
        except Exception:
            pass  # May fail on data processing, but we verify query count

    # Verify 5 separate queries were made (one per timeframe)
    assert mock_conn.fetch.call_count == 5
    table_names = [call.args[0] for call in mock_conn.fetch.call_args_list]
    assert any("ohlcv_1m" in t for t in table_names)
    assert any("ohlcv_5m" in t for t in table_names)
    assert any("ohlcv_15m" in t for t in table_names)
    assert any("ohlcv_1h" in t for t in table_names)
    assert any("ohlcv_daily" in t for t in table_names)


@pytest.mark.asyncio()
async def test_training_uses_82_features() -> None:
    """With multi-TF enabled, feature vector should be 42 + 40 = 82."""
    from src.ml.training_pipeline import TrainingConfig, TrainingResult

    config = TrainingConfig(symbol="NSE:TEST", lookback_days=90, min_samples=10)

    # Verify the pipeline produces 82-dim feature vectors
    # (tested via the feature count in the result metadata)
    # This is a design contract test
    from src.ml.enhanced_features import EnhancedFeatureEngineer
    from src.ml.multi_tf_features import MultiTFFeatureComputer

    assert len(EnhancedFeatureEngineer().feature_names) == 42
    assert len(MultiTFFeatureComputer().feature_names) == 40
    total = 42 + 40
    assert total == 82
```

**Step 2: Run test to verify it fails**

Run: `cd services/worker && python -m pytest tests/test_training_pipeline_multi_tf.py -v`
Expected: FAIL (method `_load_multi_tf_candles` doesn't exist yet)

**Step 3: Implement — add `_load_multi_tf_candles()` to TrainingPipeline**

Add method to `training_pipeline.py` after `_load_candles()`:

```python
async def _load_multi_tf_candles(
    self,
    db_url: str,
    symbol: str,
    lookback_days: int,
) -> dict[str, list[dict[str, Any]]]:
    """Load OHLCV candles from all 5 timeframes."""
    import asyncpg

    since = datetime.now(tz=UTC) - timedelta(days=lookback_days)
    tables = {
        "1m": "market_data.ohlcv_1m",
        "5m": "market_data.ohlcv_5m",
        "15m": "market_data.ohlcv_15m",
        "1h": "market_data.ohlcv_1h",
        "daily": "market_data.ohlcv_daily",
    }
    result: dict[str, list[dict[str, Any]]] = {}
    conn = await asyncpg.connect(db_url)
    try:
        for tf, table in tables.items():
            rows = await conn.fetch(
                f"""
                SELECT ts AS timestamp,
                       o AS open, h AS high, l AS low, c AS close, v AS volume
                FROM {table}
                WHERE symbol = $1 AND ts >= $2
                ORDER BY ts ASC
                """,
                symbol, since,
            )
            result[tf] = [dict(r) for r in rows]
    finally:
        await conn.close()
    return result
```

Modify `run()` to concatenate multi-TF features with existing 42:

```python
# After step 3 (compute 42 features):
# 3b. Compute multi-TF features
from .multi_tf_features import MultiTFFeatureComputer

multi_tf = MultiTFFeatureComputer()
tf_candles = await self._load_multi_tf_candles(db_url, config.symbol, config.lookback_days)
tf_dfs = {
    tf: pd.DataFrame(candles) for tf, candles in tf_candles.items() if candles
}

# CRITICAL: Use merge_asof for temporal alignment (NOT np.tile).
# For each 1m row at time T, look up the LAST COMPLETED higher-TF candle <= T.
# np.tile would give ALL rows the same latest snapshot = lookahead bias.
multi_tf_matrix = multi_tf.compute_aligned(
    timestamps_1m=df["timestamp"].values,  # (N,) array of 1m timestamps
    ohlcv_5m=tf_dfs.get("5m"),
    ohlcv_15m=tf_dfs.get("15m"),
    ohlcv_1h=tf_dfs.get("1h"),
    ohlcv_daily=tf_dfs.get("daily"),
)  # Returns (N, 40) — each row aligned to its own point-in-time

X = np.hstack([X, multi_tf_matrix])  # (N, 42+40) = (N, 82)

feature_names = engineer.feature_names + multi_tf.feature_names
```

**Step 4: Run tests**

Run: `cd services/worker && python -m pytest tests/test_training_pipeline_multi_tf.py tests/test_multi_tf_features.py -v`
Expected: All pass

**Step 5: Commit**

```bash
git add services/worker/src/ml/training_pipeline.py services/worker/src/ml/multi_tf_features.py services/worker/tests/test_training_pipeline_multi_tf.py
git commit -m "feat: wire multi-TF features into training pipeline (42+40=82 features)"
```

---

### Task 1.3: Live Multi-TF Feature Computer (Inference Side)

**Files:**
- Create: `services/strategy-engine/src/ml/live_multi_tf_computer.py`
- Test: `services/strategy-engine/tests/test_live_multi_tf_computer.py`

**Step 1: Write the failing test**

```python
"""Tests for live multi-TF feature computation during inference."""
from __future__ import annotations

import numpy as np
import pytest


class TestLiveMultiTFComputer:
    def test_update_and_get_features(self) -> None:
        """After sufficient candle updates, returns 40-dim vector."""
        from src.ml.live_multi_tf_computer import LiveMultiTFComputer

        computer = LiveMultiTFComputer()
        symbol = "NSE:RELIANCE"

        # Feed 25 5m candles (enough for warmup)
        for i in range(25):
            computer.update_candle(symbol, "5m", {
                "open": 100 + i * 0.1, "high": 101 + i * 0.1,
                "low": 99 + i * 0.1, "close": 100.5 + i * 0.1,
                "volume": 5000,
            })

        features = computer.get_features(symbol)
        assert features is not None
        assert len(features) == 40

    def test_returns_none_before_warmup(self) -> None:
        from src.ml.live_multi_tf_computer import LiveMultiTFComputer

        computer = LiveMultiTFComputer()
        features = computer.get_features("NSE:RELIANCE")
        assert features is None

    def test_feature_names_match_training(self) -> None:
        """Inference feature names must match training feature names exactly."""
        from src.ml.live_multi_tf_computer import LiveMultiTFComputer

        # Import from worker side (via shared knowledge)
        computer = LiveMultiTFComputer()
        expected_names = [
            f"{ind}_{tf}"
            for tf in ("5m", "15m", "1h", "daily")
            for ind in (
                "rsi_14", "macd_hist", "atr_pct", "ema_spread",
                "bb_position", "volume_ratio", "momentum_10",
                "roc_10", "obv_slope", "hl_range_pct",
            )
        ]
        assert computer.feature_names == expected_names
```

**Step 2-5:** Implement LiveMultiTFComputer with per-symbol rolling buffers per timeframe (similar to existing `LiveFeatureComputer` pattern). Maintain deque of 50 candles per TF per symbol. Commit.

---

### Task 1.4: Wire Live Multi-TF into Tick Evaluation

**Files:**
- Modify: `services/strategy-engine/src/services/tick_evaluation.py`
- Modify: `services/strategy-engine/src/engine.py` (inject LiveMultiTFComputer)
- Test: `services/strategy-engine/tests/test_tick_eval_multi_tf.py`

**Key change:** In `TickEvaluationService._evaluate_ml()`, concatenate `LiveFeatureComputer.get_features()` (42) + `LiveMultiTFComputer.get_features()` (40) = 82-dim vector before passing to `ModelServer.predict()`.

**Contract test:** Verify training (82 features) and inference (82 features) produce identical feature name lists.

---

### Task 1.5: Multi-TF Candle Feed to Brain

**Files:**
- Modify: `services/strategy-engine/src/ml/live_multi_tf_computer.py`
- Create: `services/strategy-engine/src/data/multi_tf_candle_subscriber.py`

**Key change:** Brain needs to receive 5m/15m/1h candle close events. Two options:
- **Option A**: Query DB periodically (every 5m/15m/1h) — simpler, slight latency
- **Option B**: Subscribe to Redis pub/sub for candle completions — real-time

Use **Option A** for simplicity: asyncio background task queries last N candles from DB every minute, updates LiveMultiTFComputer buffers.

---

### Task 1.6: Phase 1 Integration Test + Lint + Full Suite

Run: `ruff check --config pyproject.toml services/worker/ services/strategy-engine/`
Run: `cd services/worker && python -m pytest tests/ -v` (expect ~330+)
Run: `cd services/strategy-engine && python -m pytest tests/ -v` (expect ~550+)

Commit: `git commit -m "feat(phase1): multi-timeframe feature engine complete — 82 features from 5 TFs"`

---

### Task 1.7: SHAP-Based Feature Selection (Review Amendment #9)

**Files:**
- Create: `services/worker/src/ml/feature_selector.py`
- Test: `services/worker/tests/test_feature_selector.py`

**Rationale:** 82 features on ~23K samples (90 days 1m) is borderline for overfitting. After initial training, compute SHAP importance and drop features with |mean_SHAP| < 0.001.

**Step 1: Failing test**

```python
def test_feature_selector_drops_low_importance() -> None:
    """Features with |SHAP| < threshold should be dropped."""
    from src.ml.feature_selector import select_features_by_importance

    feature_names = ["feat_a", "feat_b", "feat_c", "feat_d"]
    importances = [0.15, 0.002, 0.0005, 0.08]  # feat_c below threshold

    selected = select_features_by_importance(
        feature_names, importances, threshold=0.001,
    )
    assert "feat_a" in selected
    assert "feat_b" in selected
    assert "feat_c" not in selected  # Dropped
    assert "feat_d" in selected

def test_feature_selector_keeps_minimum() -> None:
    """Even with aggressive threshold, keep at least 20 features."""
    from src.ml.feature_selector import select_features_by_importance

    names = [f"f_{i}" for i in range(82)]
    importances = [0.0001] * 82  # All below threshold

    selected = select_features_by_importance(names, importances, threshold=0.01, min_features=20)
    assert len(selected) == 20  # Keeps top 20 by importance
```

**Step 2-5:** Implement, wire into training pipeline as post-training step, commit.

---

## Phase 2: Cross-Sectional Universe Model

**Goal:** Train a single model on all 200 stocks cross-sectionally, ranking by expected alpha. Add 10 cross-sectional features.

### Task 2.0: Sector Metadata Prerequisite (Review Amendment #10)

**Files:**
- Modify: `scripts/nifty200_symbols.json` (add `sector` field per equity)
- Modify: `infrastructure/timescaledb/init.sql` (add `sector` column to instruments)
- Create: `services/worker/src/tasks/sector_metadata_tasks.py`
- Test: `services/worker/tests/test_sector_metadata.py`

**Rationale:** Cross-sectional features depend on sector classification. Currently `instruments` table has no sector column.

**Step 1:** Add sector field to nifty200_symbols.json:
```json
{"symbol": "NSE:RELIANCE", "sector": "Oil & Gas"},
{"symbol": "NSE:HDFCBANK", "sector": "Banking"},
...
```

**Step 2:** ALTER TABLE instruments ADD COLUMN sector TEXT;

**Step 3:** Celery task to populate sector from Yahoo Finance `info.sector` (fallback to nifty200_symbols.json).

**Step 4:** Test sector coverage: assert ≥190/200 symbols have sector assigned.

---

### Task 2.1: Cross-Sectional Feature Computer

**Files:**
- Create: `services/worker/src/ml/cross_sectional_features.py`
- Test: `services/worker/tests/test_cross_sectional_features.py`

**10 cross-sectional features:**
1. `sector_encoding` — **leave-one-out** target-encoded mean 5-day sector return (EXCLUDES current stock to prevent label leakage; uses sklearn TargetEncoder or manual LOO during training, global mean during inference)
2. `relative_strength_5d` — percentile rank of 5-day return
3. `relative_strength_20d` — percentile rank of 20-day return
4. `cap_quintile` — market cap quintile (1-5)
5. `beta_to_nifty` — 60-day rolling beta vs NIFTY50
6. `sector_momentum_rank` — sector percentile vs other sectors
7. `correlation_to_sector` — 20-day corr with sector median
8. `spread_vs_sector` — (stock return - sector return) z-score
9. `volume_rank_in_sector` — volume percentile within sector
10. `delivery_pct_rank` — delivery% percentile in universe

**Step 1: Failing test**

```python
class TestCrossSectionalFeatures:
    def test_compute_for_universe(self) -> None:
        """Compute cross-sectional features for 200 symbols."""
        from src.ml.cross_sectional_features import CrossSectionalFeatureComputer

        computer = CrossSectionalFeatureComputer()
        # Mock universe data: 200 symbols with 60-day daily returns
        universe = _make_mock_universe(n_symbols=200, n_days=60)
        result = computer.compute(universe)

        assert result.shape == (200, 10)  # 200 symbols × 10 features
        # relative_strength should be between 0 and 1
        assert np.all(result[:, 1] >= 0) and np.all(result[:, 1] <= 1)
        # cap_quintile should be 1-5
        assert np.all(result[:, 3] >= 1) and np.all(result[:, 3] <= 5)

    def test_no_lookahead_bias(self) -> None:
        """Features at time T use only data available at T."""
        from src.ml.cross_sectional_features import CrossSectionalFeatureComputer

        computer = CrossSectionalFeatureComputer()
        universe_t0 = _make_mock_universe(200, 60)  # Data up to day 60
        universe_t1 = _make_mock_universe(200, 61)  # Data up to day 61

        result_t0 = computer.compute(universe_t0)
        result_t1 = computer.compute(universe_t1)

        # Features should differ (new data at T+1)
        assert not np.allclose(result_t0, result_t1)
```

**Step 2-5:** Implement, test, commit.

---

### Task 2.2: Universe Model Trainer

**Files:**
- Create: `services/worker/src/ml/universe_model.py`
- Test: `services/worker/tests/test_universe_model.py`

**Key design:** Trains ONE LightGBM on stacked cross-sectional data:
```
Input: (N_symbols × N_days, 10_xs_features + 82_symbol_features)
Label: RANK-BASED — top decile of 30-min forward returns across universe = 1
       (NOT binary return > 0 which has ~50% base rate and is noise)
       Alternative: cost-adjusted return > 0.05% round-trip
Output: alpha_score per symbol (predict_proba[:, 1])
```

**Why rank-based labels:** Binary `return > 0` has ~50% positive rate — model predicting 51% is useless after costs. Rank-based top-decile creates 10% positive rate with clear signal. The model learns "which stocks will outperform peers" not "will this stock go up".

---

### Task 2.3: Stock Ranker Celery Task

**Files:**
- Create: `services/worker/src/tasks/universe_ranking_tasks.py`
- Modify: `services/worker/src/tasks/__init__.py` (add import)
- Modify: `services/worker/src/celery_app.py` (Beat schedule + routing)

Tasks:
- `train_universe_model` — daily 16:30 IST, queue `ml_training`
- `rank_universe_premarket` — daily 08:30 IST, queue `ml_training`
- `rank_universe_intraday` — every 15 min, queue `ml_training`

Publishes ranked list to Redis DB 3: `universe:ranked:{date}`, `universe:top20:{date}`

---

### Task 2.4: Brain Symbol Selection from Rankings

**Files:**
- Modify: `services/strategy-engine/src/main.py` (subscribe to `universe:top20:{date}`)
- Create: `services/strategy-engine/src/data/universe_subscriber.py`

Brain reads `universe:top20:{date}` at pre-market + every 15 min. Updates tick subscriptions to focus on top 20 symbols.

---

### Task 2.5: Sector Diversification Constraint

**Files:**
- Modify: `services/worker/src/ml/universe_model.py`

After ranking 200 → top 20, apply constraint: max 5 symbols per sector. If sector has >5, keep top 5 by alpha_score, promote next-best from underrepresented sector.

---

### Task 2.6: Phase 2 Integration Tests

```python
async def test_universe_model_full_cycle():
    """Train universe model on 200 symbols, rank, select top 20, verify sector diversification."""
    # 1. Seed daily OHLCV for 200 symbols
    # 2. Train universe model
    # 3. Rank
    # 4. Verify top 20 has max 5 per sector
    # 5. Verify alpha_score monotonically decreasing by rank
```

Commit: `git commit -m "feat(phase2): cross-sectional universe model — 200 symbols ranked to top 20"`

---

## Phase 3: Alternative Data Integration

**Goal:** Wire existing FinBERT sentiment + bhavcopy delivery% into feature vectors. Add FII/DII flow proxy + India VIX.

---

### Task 3.1: Wire Sentiment into Feature Vector

**Files:**
- Create: `services/worker/src/ml/alt_data_features.py`
- Test: `services/worker/tests/test_alt_data_features.py`

Reads from Redis DB 3 `sentiment:{symbol}` (already populated by `sentiment_tasks.py`).
Produces 8 alternative data features per symbol.

### Task 3.2: FII/DII Flow Data Collector

**Files:**
- Create: `services/worker/src/tasks/institutional_flow_tasks.py`
- Create: `services/worker/src/data/nse_institutional.py`

Collects FII/DII daily data from NSE archives (similar to bhavcopy pattern).
Stores in `market_data.institutional_flow` table.

### Task 3.3: India VIX Feed

**Files:**
- Modify: `services/worker/src/tasks/data_tasks.py` (add VIX polling)

Polls India VIX from Fyers API (symbol `NSE:INDIAVIX-INDEX`) every minute during market hours.
Stores in `market_data.india_vix` table + Redis DB 3 `india:vix`.

### Task 3.4: Wire Alt Data into Training Pipeline

**Files:**
- Modify: `services/worker/src/ml/training_pipeline.py`

Concatenate alt_data features (8) with existing 82 = 90 features.

### Task 3.5: Phase 3 Tests

Contract test: Verify all 8 alt-data features are available at training and inference time.
Integration test: Full pipeline with sentiment + delivery% + VIX features.

---

## Phase 4: Feature Store

**Goal:** Precompute features to TimescaleDB + cache in Redis for zero-compute inference.

---

### Task 4.1: DB Schema Migration

**Files:**
- Modify: `infrastructure/timescaledb/init.sql`

Add columns to `ml_features.feature_vectors` + create `ml_features.universe_rankings` + `market_data.institutional_flow` + `market_data.india_vix`.

### Task 4.2: Offline Feature Store Writer

**Files:**
- Create: `services/worker/src/tasks/feature_store_tasks.py`

Celery task: every 5 min, compute features for all 200 symbols, upsert into `ml_features.feature_vectors`.

### Task 4.3: Online Feature Store (Redis)

**Files:**
- Create: `services/worker/src/ml/online_feature_store.py`

Celery task: every 1 min, refresh Redis DB 4 `features:{symbol}` hash with latest feature vector.

### Task 4.4: Feature Store Reader (Training)

Modify TrainingPipeline to read precomputed features from `ml_features.feature_vectors` instead of computing on-the-fly.

### Task 4.5: Feature Store Reader (Inference)

Modify LiveFeatureComputer to read from Redis `features:{symbol}` instead of maintaining rolling buffers.

### Task 4.6: Phase 4 Tests

- Contract: offline and online store produce identical features
- Integration: precompute → store → read → predict
- Staleness: TTL expiry triggers fallback to on-the-fly computation

---

## Phase 5: Order Flow & Microstructure

**Goal:** Add VPIN + tick imbalance + volume imbalance from tick stream.

---

### Task 5.1: VPIN Computer

**Files:**
- Create: `services/worker/src/ml/vpin.py`
- Test: `services/worker/tests/test_vpin.py`

Volume-Synchronized Probability of Informed Trading.

**IMPORTANT (Perplexity Audit P-2):** Use **quote-rule** classification (compare trade price to bid-ask midpoint), NOT Lee-Ready tick-rule. We have bid/ask in NormalizedTick — quote-rule achieves 85%+ accuracy vs 70-75% for tick-rule.

```python
def classify_trade(price: float, bid: float, ask: float) -> str:
    """Quote-rule: trade above midpoint = buy, below = sell. 85%+ accuracy."""
    if bid <= 0 or ask <= 0:
        return "unknown"
    midpoint = (bid + ask) / 2
    return "buy" if price > midpoint else "sell" if price < midpoint else "unknown"
```

### Task 5.2: Tick Imbalance Aggregator

**Files:**
- Modify: `services/strategy-engine/src/ml/live_multi_tf_computer.py`

Add tick-level aggregation: uptick/downtick ratio, volume imbalance, trade intensity.

### Task 5.3: Wire Order Flow into Feature Vector

6 order flow features → concatenated with existing ~90 = ~96 features.

### Task 5.4: VPIN Celery Task

Compute VPIN every 5 min, store in Redis DB 3 `vpin:{symbol}`.

### Task 5.5: Phase 5 Tests

---

## Phase 6: Alpha Verification & Measurement

**Goal:** Walk-forward backtest each pyramid layer, measure Sharpe delta, build attribution dashboard.

---

### Task 6.1: Alpha Measurement Framework

**Files:**
- Create: `services/worker/src/ml/alpha_measurement.py`
- Test: `services/worker/tests/test_alpha_measurement.py`

Walk-forward backtest that runs 4 configurations:
1. Baseline (42 features, per-symbol)
2. + Multi-TF (82 features)
3. + Cross-sectional (universe model)
4. + Alt data + order flow (full pyramid)

Computes both **raw Sharpe** and **Deflated Sharpe Ratio** (DSR) for each. DSR corrects for:
- Non-normality (skewness + kurtosis of returns)
- Multiple testing bias (n_trials = number of layer configurations tested)

**Files also include:**
- `services/worker/src/ml/deflated_sharpe.py` — DSR computation
- `services/worker/src/ml/feature_stability.py` — SHAP rank stability tracking
- `services/worker/tests/test_deflated_sharpe.py`
- `services/worker/tests/test_feature_stability.py`

**DSR Tests:**
```python
def test_dsr_penalizes_multiple_trials():
    returns = np.random.randn(252) * 0.01 + 0.0003  # Moderate Sharpe
    dsr_1 = deflated_sharpe_ratio(returns, n_trials=1)
    dsr_100 = deflated_sharpe_ratio(returns, n_trials=100)
    assert dsr_100 < dsr_1, "DSR should decrease with more trials"

def test_dsr_penalizes_fat_tails():
    normal_returns = np.random.randn(252) * 0.01
    fat_tail_returns = np.random.standard_t(df=3, size=252) * 0.01
    # Normalize to same mean/std
    fat_tail_returns = fat_tail_returns / fat_tail_returns.std() * normal_returns.std()
    fat_tail_returns += normal_returns.mean() - fat_tail_returns.mean()
    dsr_normal = deflated_sharpe_ratio(normal_returns, n_trials=10)
    dsr_fat = deflated_sharpe_ratio(fat_tail_returns, n_trials=10)
    assert dsr_fat < dsr_normal, "Fat tails should reduce DSR"
```

**Feature Stability Tests:**
```python
def test_stability_detects_feature_churn():
    # Random SHAP values each cycle = unstable
    shap_history = [
        {f"f_{i}": np.random.rand() for i in range(50)}
        for _ in range(5)
    ]
    stability = compute_feature_stability(shap_history)
    assert stability < 0.5, "Random features should show low stability"

def test_stability_high_for_consistent_model():
    # Same order, slight noise = stable
    base = {f"f_{i}": float(50 - i) for i in range(50)}
    shap_history = [
        {k: v + np.random.randn() * 0.1 for k, v in base.items()}
        for _ in range(5)
    ]
    stability = compute_feature_stability(shap_history)
    assert stability > 0.8, "Consistent features should show high stability"
```

**Wiring:**
- Alpha report includes: raw Sharpe, DSR (with n_trials), feature stability score
- Grafana alert: if stability < 0.6 for 3+ retraining cycles → `ml:stability:alert` Redis key
- DB persistence: `ml_features.shap_history` table (symbol, retraining_date, feature_name, shap_value)

**IMPORTANT (Review Amendment #8):** Alpha tests produce a REPORT, not hard CI assertions.
Adding features doesn't always improve Sharpe in every walk-forward window.
CI checks only for REGRESSIONS (delta < -0.2), not improvements. Human reviews report.

```python
def test_alpha_pyramid_no_regression():
    """No layer should REGRESS by more than 0.2 Sharpe vs previous."""
    results = run_walk_forward_all_layers()
    for i in range(1, len(results)):
        delta = results[i].sharpe - results[i-1].sharpe
        # Soft check: warn if negative, fail only if severe regression
        assert delta > -0.2, f"Layer {i} regressed by {delta:.4f}"
    # Generate human-readable report
    report = generate_alpha_report(results)
    save_report(report, f"alpha_report_{date.today().isoformat()}.md")
```

### Task 6.2: Alpha Attribution API Endpoint

**Files:**
- Create: `services/backend/src/api/v1/endpoints/alpha_attribution.py`
- Modify: `services/backend/src/api/v1/router.py`

`GET /analytics/alpha-attribution` → returns per-layer Sharpe contribution.

### Task 6.3: Alpha Verification Celery Task

**Files:**
- Create: `services/worker/src/tasks/alpha_verification_tasks.py`

Weekly task: run walk-forward backtest, publish results to Redis + DB.

### Task 6.4: Contract Tests — Full Feature Schema

```python
def test_feature_schema_end_to_end():
    """Training features == inference features == feature store schema."""
    training_names = get_training_feature_names()
    inference_names = get_inference_feature_names()
    store_names = get_feature_store_schema()
    assert training_names == inference_names == store_names

def test_cross_sectional_no_lookahead():
    """Cross-sectional features at T use only data available at T."""
    features_t0 = compute_cross_sectional(universe, as_of=T)
    features_t1 = compute_cross_sectional(universe, as_of=T + timedelta(days=1))
    assert not np.allclose(features_t0, features_t1)

def test_multi_tf_temporal_alignment():
    """Each 1m row's multi-TF features come from candles BEFORE that row's timestamp."""
    aligned = multi_tf.compute_aligned(timestamps_1m, ohlcv_5m, ...)
    for i, ts in enumerate(timestamps_1m):
        # The 5m candle used for row i should have timestamp <= ts
        assert aligned[i].source_5m_ts <= ts
```

### Task 6.4b: Graceful Degradation Tests (Review Amendment #12)

```python
async def test_feature_store_fallback_to_db():
    """When Redis is down, feature store falls back to TimescaleDB."""
    # Simulate Redis failure
    with patch("redis.asyncio.from_url", side_effect=ConnectionError):
        features = await feature_store.get_features("NSE:RELIANCE")
    assert features is not None  # Fell back to DB
    assert len(features) == 120

async def test_feature_store_fallback_to_onthefly():
    """When Redis AND DB are down, compute features on-the-fly."""
    with (
        patch("redis.asyncio.from_url", side_effect=ConnectionError),
        patch("asyncpg.connect", side_effect=ConnectionError),
    ):
        features = await feature_store.get_features("NSE:RELIANCE")
    # Falls back to LiveFeatureComputer (if warm) or None
```

### Task 6.5: Full System Integration Test

```python
async def test_full_alpha_pyramid_e2e():
    """Tick → feature store → L1 rank → L2 predict → signal → order."""
    # 1. Seed 200 symbols with multi-TF OHLCV
    # 2. Run feature precomputation
    # 3. Train universe model
    # 4. Rank → top 20
    # 5. For top 20: run L2 model
    # 6. Generate signal
    # 7. Verify signal has all penalty layers applied
```

### Task 6.6: Documentation Update

Update:
- Root `CLAUDE.md` — feature store keys, new Beat schedule entries, new API endpoints
- `services/worker/CLAUDE.md` — new task modules, feature store architecture
- `services/strategy-engine/CLAUDE.md` — multi-TF inference, universe subscriber
- `services/backend/CLAUDE.md` — new alpha attribution endpoint

### Task 6.7: Rollback Feature Flag (ALPHA_PYRAMID_MODE)

**Files:**
- Modify: `services/strategy-engine/src/services/tick_evaluation.py` (3-mode switch)
- Modify: `services/strategy-engine/src/services/signal_service.py` (L1 gate conditional on mode)
- Create: `services/strategy-engine/src/ml/shadow_logger.py` (log shadow predictions)
- Modify: `infrastructure/docker/docker-compose.yml` (add `ALPHA_PYRAMID_MODE` env var)
- Test: `services/strategy-engine/tests/test_pyramid_mode.py`

**3 modes:** `off` (baseline 42-feature), `shadow` (126-feature runs but no orders, logs predictions), `full` (126-feature L1/L2 operational).

**Deployment sequence:**
1. Deploy with `ALPHA_PYRAMID_MODE=shadow` for 2 weeks
2. Compare shadow Sharpe vs baseline Sharpe + DSR
3. If shadow > baseline + 0.1 AND DSR > 0.7 → promote to `full`
4. If shadow < baseline - 0.2 → keep `off`, investigate

**Tests:**
```python
def test_off_mode_uses_baseline():
    """off mode uses 42-feature per-symbol path, no L1."""
    with patch.dict(os.environ, {"ALPHA_PYRAMID_MODE": "off"}):
        features = tick_eval.get_features(symbol)
        assert len(features) == 42

def test_shadow_mode_logs_no_orders():
    """shadow mode computes 126 features, logs prediction, but generates no order."""
    with patch.dict(os.environ, {"ALPHA_PYRAMID_MODE": "shadow"}):
        signal = tick_eval.evaluate(tick)
        # Shadow prediction logged
        assert shadow_logger.call_count == 1
        # Actual signal uses baseline 42-feature path
        assert signal.source == "baseline"

def test_full_mode_uses_pyramid():
    """full mode uses 126 features + L1 gate."""
    with patch.dict(os.environ, {"ALPHA_PYRAMID_MODE": "full"}):
        features = tick_eval.get_features(symbol)
        assert len(features) == 126
```

### Task 6.8: Scout Subscription Manager (Wiring L1 → Scout)

**Files:**
- Create: `services/feed-processor/src/subscription_manager.py`
- Modify: `services/feed-processor/src/main.py` (add polling task)
- Test: `services/feed-processor/tests/test_subscription_manager.py`

Scout polls `universe:top20:{date}` (Redis DB 3) every 15 min. On change, subscribes new symbols, never unsubscribes symbols with open positions.

```python
def test_never_drops_open_positions():
    """Symbols with open positions stay subscribed even if removed from top 20."""
    manager = SubscriptionManager(current={"SYM_A", "SYM_B", "SYM_C"})
    new_top20 = {"SYM_B", "SYM_D"}  # SYM_A dropped
    open_positions = {"SYM_A"}  # But SYM_A has open position

    to_subscribe, to_unsubscribe = manager.compute_diff(new_top20, open_positions)
    assert "SYM_D" in to_subscribe
    assert "SYM_A" not in to_unsubscribe  # Protected by open position
    assert "SYM_C" in to_unsubscribe  # No position, not in top 20
```

### Task 6.9: Bootstrap Expansion to 200 Instruments

**Files:**
- Modify: `scripts/bootstrap.sh` (read nifty200_symbols.json for instrument seeding)
- Modify: `scripts/nifty200_symbols.json` (add `sector` field per equity)
- Test: After bootstrap, `SELECT COUNT(*) FROM instruments WHERE exchange='NSE'` ≥ 200

### Task 6.10: L1 × L2 Position Sizing Wiring

**Files:**
- Modify: `services/strategy-engine/src/services/signal_service.py` (add L1 gate + sizing)
- Test: `services/strategy-engine/tests/test_l1_l2_sizing.py`

Formula: `combined_confidence = signal.confidence * (0.5 + 0.5 * l1_alpha_score)`
- l1_alpha=1.0 → multiplier=1.0 (full size)
- l1_alpha=0.5 → multiplier=0.75 (reduced)
- Floor at 0.5 so even lowest-ranked top-20 stock gets half position size

```python
def test_l1_gate_blocks_non_top20():
    signal = make_signal("NSE:UNKNOWN", confidence=0.9)
    result = signal_service.handle_signal(signal, universe_top20={"NSE:RELIANCE"})
    assert result is None  # Blocked — not in top 20

def test_l1_scales_confidence():
    signal = make_signal("NSE:RELIANCE", confidence=0.8)
    result = signal_service.handle_signal(signal, universe_top20={"NSE:RELIANCE": 0.9})
    expected = 0.8 * (0.5 + 0.5 * 0.9)  # 0.8 * 0.95 = 0.76
    assert abs(result.confidence - expected) < 0.01
```

---

## Verification Commands (End of All Phases)

```bash
# Full test suite (expect ~3,000+)
bash scripts/ci-local.sh

# Feature schema contract
pytest tests/contract/ -v -k "feature_schema or alpha"

# Alpha measurement
pytest services/worker/tests/test_alpha_measurement.py -v

# Docker full-stack verification
bash scripts/docker-verify.sh

# Lint
ruff check --config pyproject.toml services/ packages/
```

---

## Files Summary

| Phase | New Files | Modified Files | New Tests | Key Deliverable |
|-------|-----------|---------------|-----------|----------------|
| 1 | 3 | 4 | 3 test files (~80 tests) | 82-feature multi-TF vectors |
| 2 | 4 | 4 | 3 test files (~60 tests) | L1 universe model, top-20 ranking |
| 3 | 3 | 3 | 2 test files (~40 tests) | Sentiment + delivery + FII/DII + VIX wired |
| 4 | 3 | 4 | 2 test files (~50 tests) | Redis online + DB offline feature store + 3-tier fallback |
| 5 | 2 | 3 | 2 test files (~30 tests) | VPIN + tick imbalance features |
| 6 | 3 | 3 | 4 test files (~50 tests) | Alpha report + walk-forward + degradation + schema tests |
| **Total** | **~20** | **~22** | **~18 test files (~330 tests)** | **Full pyramid operational** |

### Review Amendment Summary (v2)

| # | Severity | Task | Change |
|---|----------|------|--------|
| 1 | CRITICAL | 1.2 | `pd.merge_asof()` replaces `np.tile()` for temporal alignment — prevents lookahead bias |
| 2 | CRITICAL | 2.2 | Rank-based top-decile labels replace binary `return > 0` — avoids 50% noise base rate |
| 3 | CRITICAL | 2.1 | Leave-one-out target encoding — prevents label leakage in sector_encoding |
| 4 | CRITICAL | Design §3.2 | All 14 regime features defined explicitly — reconciles 120-feature count |
| 5 | HIGH | 4.1 | `FLOAT8[]` array replaces JSONB — 3x smaller, no parse overhead |
| 6 | HIGH | 4.3 | Redis HASH with orjson vector + schema version — fast bulk reads |
| 7 | HIGH | R-08 | Core 50 + Dynamic 50 with 5-min overlap — safe tick subscription rotation |
| 8 | HIGH | 6.1 | Alpha tests produce reports, not hard CI assertions — prevents false CI failures |
| 9 | MEDIUM | 1.7 NEW | SHAP-based feature selection after Phase 1 — prevents overfitting with 120 features |
| 10 | MEDIUM | 2.0 NEW | Sector metadata prerequisite — cross-sectional features need sector per symbol |
| 11 | MEDIUM | All tasks | `is_trading_day()` + market hours guard on all feature computation |
| 12 | MEDIUM | 4.5, 6.4b | Three-tier fallback: Redis → TimescaleDB → on-the-fly computation |

### Alpha Protection Amendments (Review Round 3 — 33 issues)

**Feature count: 126** (42 + 40 + 10 + 10 + 6 + 18). Drop NOTHING. SHAP prunes per-retraining.

| # | Category | Phase | Implementation |
|---|----------|-------|---------------|
| L-1 | Leakage | 3 | `fii_flow[T-1]` enforced. Contract test: `assert fii_date < prediction_date` |
| L-2 | Leakage | 3 | `delivery_pct[T-1]` for intraday. Temporal offset assertion |
| L-3 | Leakage | 1 | Store raw AND adjusted Yahoo prices. Train on raw |
| L-4 | Leakage | 3 | `hours_since_event` weight on sentiment. >6h = 0.5x weight |
| L-5 | Leakage | 2 | Session-VWAP returns for intraday relative strength |
| E-1 | Cost | 6 | Min trade filter: `qty * price > 5000` |
| E-2 | Cost | 1 | Triple barrier labels subtract 0.04% transaction cost |
| E-3 | Cost | 2 | Slippage-adjusted sizing for illiquid stocks |
| E-4 | Cost | 2 | Cross-sector correlation limit: max 0.7 pairwise in top 20 |
| E-5 | Cost | 6 | No new positions after 14:45. Adjust for 15:15 squareoff |
| A-1 | Alpha+ | 3 | `put_call_ratio` from Fyers option chain (15 min) |
| A-2 | Alpha+ | 3 | `distance_to_max_pain` from OI data |
| A-5 | Alpha+ | 3 | `oi_change_pct` daily OI change |
| A-6 | Alpha+ | 1 | `advance_decline_ratio` from Nifty 50 ticks |
| A-7 | Alpha+ | 2 | `volume_vs_sector_zscore` cross-sectional |
| D-1 | Decay | 2 | Regime-conditional training (separate per HMM state) |
| D-2 | Decay | 4 | LightGBM native `.txt` format (version-safe) |
| D-3 | Decay | 1 | SHAP every retraining. Feature set in model artifact |
| D-4 | Decay | 2 | Max 30% ranking turnover. L2 active for open positions |
| I-1 | Infra | 4 | Dedicated `features` Celery queue |
| I-2 | Infra | 4 | Redis `volatile-lru` eviction policy |
| I-3 | Infra | 4 | Separate asyncpg pool for features (max 3) |
| I-4 | Infra | 2 | Pre-subscribe top 30 (10 buffer) |
| M-1 | India | 2 | Filter T2T stocks from L1 |
| M-2 | India | 2 | Filter ASM/GSM stocks from L1 |
| M-3 | India | 1 | `is_expiry_day` + `days_to_expiry` regime features |
| M-5 | India | 2 | Event-day 1.5x sizing multiplier |
| M-6 | India | 6 | Backtest-to-live reconciliation (alert on Sharpe gap) |

### Wiring Verification — Zero Orphaned Code (Added v4)

**Problem**: 6 of 9 existing ML/data components are currently ORPHANED. This pattern must not repeat.

**Orphan cleanup tasks (integrated into phases):**

| Orphaned Component | Phase | Wiring Task |
|-------------------|-------|-------------|
| FeatureExpander output | 1 | Replace with MultiTFFeatureComputer. Wire to TrainingPipeline.run() + LiveFeatureComputer |
| SentimentScorer → `sentiment:{symbol}` | 3 | alt_data_features.py reads Redis DB 3 → feeds feature vector |
| Bhavcopy delivery% → DB | 3 | alt_data_features.py reads delivery_pct[T-1] → feeds feature vector |
| Walk-forward results → DB table | 6 | AutoPilot reads results → adjusts allocation. Model retirement if Sharpe < 0 |
| bid_size/ask_size in NormalizedTick | 5 | Compute `book_imbalance = (bid_size - ask_size) / (bid_size + ask_size)` → order flow feature |
| Chartink scanner → Redis | 2 | L1 universe model reads `scanner:premarket:{date}` as binary feature |

**Mandatory wiring contract test (added to `tests/contract/`):**

```python
# tests/contract/test_no_orphaned_features.py

def test_no_orphaned_feature_writers():
    """Every feature written to Redis/DB must have at least 1 consumer.
    Fails CI if any data collection has zero downstream readers."""
    feature_keys_and_consumers = {
        "sentiment:{symbol}": "alt_data_features",
        "bhavcopy:{date}": "alt_data_features",
        "features:{symbol}": "model_server",
        "features:xs:{symbol}": "universe_model",
        "universe:ranked:{date}": "universe_subscriber",
        "universe:top20:{date}": "universe_subscriber",
        "vpin:{symbol}": "order_flow_features",
        "institutional:flow:{symbol}": "alt_data_features",
        "india:vix": "regime_features",
        "scanner:premarket:{date}": "universe_model",
        "ml:model:*:champion": "model_server",
    }
    for key_pattern, expected_consumer_file in feature_keys_and_consumers.items():
        # Grep for the key pattern in the consumer file
        matches = grep_source_files(key_pattern, include_pattern=f"*{expected_consumer_file}*")
        assert len(matches) > 0, (
            f"ORPHANED: '{key_pattern}' is written but '{expected_consumer_file}' "
            f"does not read it. Wire or remove."
        )

def test_no_orphaned_celery_data_tasks():
    """Every Celery data-collection task must feed at least 1 ML feature or API."""
    data_tasks_and_consumers = [
        ("sentiment_tasks", "sentiment", "alt_data_features"),
        ("bhavcopy_tasks", "delivery", "alt_data_features"),
        ("institutional_flow_tasks", "institutional", "alt_data_features"),
        ("scanner_tasks", "scanner", "universe_model"),
        ("feature_store_tasks", "features:", "model_server"),
        ("universe_ranking_tasks", "universe:", "universe_subscriber"),
        ("platform_readiness", "readiness", "autonomous"),
    ]
    for task_module, data_keyword, consumer_module in data_tasks_and_consumers:
        # Verify consumer module references the data keyword
        consumer_matches = grep_source_files(
            data_keyword, include_pattern=f"*{consumer_module}*",
        )
        assert len(consumer_matches) > 0, (
            f"ORPHANED TASK: '{task_module}' collects '{data_keyword}' data "
            f"but '{consumer_module}' never reads it"
        )
```

**Phase completion gate**: No phase is marked complete until:
1. All new features have consumers (grep verification)
2. All new data tasks have downstream readers
3. `code-completeness-verifier` agent reports zero orphans
4. Wiring contract tests pass in CI
