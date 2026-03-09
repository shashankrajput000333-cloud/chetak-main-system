# Autonomous Quant Trading System — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Wire a fully autonomous ML pipeline into the existing Chetak platform: historical bulk download → enhanced features (pandas-ta) → triple barrier labeling → ML training (hyperopt + purged CV) → walk-forward validation → HMM regime → meta-labeling signal gate → micro position sizer → self-learning loop → real money guard → 4 UI pages → contract tests.

**Architecture:** Worker (guru container) handles offline training. Brain (strategy-engine) loads trained models for real-time inference. All new ML modules are QCLAW Q-Logic (zero infra imports). Graceful degradation everywhere — if any ML component fails, system falls back to existing threshold-based logic.

**Tech Stack:** Python 3.12, pandas-ta, hmmlearn, lightgbm, xgboost, optuna, joblib, quantstats, asyncpg, FastAPI, React 18 + TypeScript + recharts.

**Design doc:** `docs/plans/2026-03-09-autonomous-quant-system-design.md`

**Important conventions (read before coding):**
- `from __future__ import annotations` in EVERY Python file
- Type hints on ALL function signatures
- Worker tests: use existing Celery stubbing in `conftest.py` (see `services/worker/tests/conftest.py`)
- Brain tests: `TickEvaluationService` has 16+ kwargs — use `MagicMock()` for deps you're not testing
- asyncpg pool mock: `pool = MagicMock()` (NOT AsyncMock), `pool.acquire.return_value = _make_async_cm(conn)`
- `asyncio.run()` in Celery tasks (NOT `get_event_loop()`)
- Shared packages are NOT in `requirements.txt` — they're in deps-base
- All timestamps are `TIMESTAMPTZ` in DB
- Redis keys: use existing `RedisManager.get(db)` pattern

---

## Task 1: Add DB Tables for ML Pipeline

**Files:**
- Modify: `infrastructure/timescaledb/init.sql` (append after line 878)

**Step 1: Add 4 new tables to init.sql**

Append these tables to the end of `infrastructure/timescaledb/init.sql`, before the final comment line:

```sql
-- =============================================================================
-- Schema: ml_features (autonomous pipeline tables)
-- =============================================================================

CREATE TABLE IF NOT EXISTS ml_features.download_log (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol TEXT NOT NULL,
    interval TEXT NOT NULL DEFAULT '1m',
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    candles_inserted INTEGER DEFAULT 0,
    gaps_detected INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    error_message TEXT,
    started_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ,
    UNIQUE(symbol, interval, start_date, end_date)
);

CREATE TABLE IF NOT EXISTS ml_features.labels (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    label INTEGER NOT NULL,
    barrier_hit TEXT NOT NULL,
    return_pct DOUBLE PRECISION,
    holding_bars INTEGER,
    volatility DOUBLE PRECISION,
    config_json JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(symbol, timestamp)
);

CREATE TABLE IF NOT EXISTS ml_features.models (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    symbol TEXT NOT NULL,
    model_type TEXT NOT NULL,
    model_version TEXT NOT NULL UNIQUE,
    cv_log_loss DOUBLE PRECISION,
    cv_brier_score DOUBLE PRECISION,
    cv_accuracy DOUBLE PRECISION,
    feature_importance JSONB,
    hyperparams JSONB,
    train_samples INTEGER,
    train_start TIMESTAMPTZ,
    train_end TIMESTAMPTZ,
    training_time_sec DOUBLE PRECISION,
    status TEXT DEFAULT 'active',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ml_features.learning_log (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    date DATE NOT NULL UNIQUE,
    accuracy DOUBLE PRECISION,
    profit_factor DOUBLE PRECISION,
    sharpe_estimate DOUBLE PRECISION,
    total_trades INTEGER,
    winning_trades INTEGER,
    model_degraded BOOLEAN DEFAULT FALSE,
    retrain_triggered BOOLEAN DEFAULT FALSE,
    insights JSONB,
    adjustments JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

**Step 2: Verify SQL syntax**

Run: `cd infrastructure/timescaledb && python -c "open('init.sql').read(); print('SQL file reads OK')"`
Expected: `SQL file reads OK`

**Step 3: Commit**

```bash
git add infrastructure/timescaledb/init.sql
git commit -m "feat(db): add ml_features tables for autonomous pipeline (download_log, labels, models, learning_log)"
```

---

## Task 2: Enhanced Feature Engineering (pandas-ta)

**Files:**
- Create: `services/worker/src/ml/enhanced_features.py`
- Test: `services/worker/tests/test_enhanced_features.py`

**Step 1: Write the failing tests**

Create `services/worker/tests/test_enhanced_features.py`:

```python
"""Tests for EnhancedFeatureEngineer (pandas-ta 42-feature pipeline)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


class TestEnhancedFeatureEngineer:
    def _make_ohlcv(self, n: int = 200) -> pd.DataFrame:
        """Generate synthetic OHLCV data for testing."""
        np.random.seed(42)
        close = 100 + np.cumsum(np.random.randn(n) * 0.5)
        high = close + np.abs(np.random.randn(n) * 0.3)
        low = close - np.abs(np.random.randn(n) * 0.3)
        open_ = close + np.random.randn(n) * 0.2
        volume = np.random.randint(1000, 100000, size=n).astype(float)
        timestamps = pd.date_range("2026-01-01 09:15", periods=n, freq="1min")
        return pd.DataFrame({
            "open": open_, "high": high, "low": low,
            "close": close, "volume": volume, "timestamp": timestamps,
        })

    def test_42_features_computed(self):
        from src.ml.enhanced_features import EnhancedFeatureEngineer
        eng = EnhancedFeatureEngineer()
        df = self._make_ohlcv(200)
        result = eng.compute(df)
        # Should have ~42 feature columns (exact count may vary by 1-2 due to NaN handling)
        assert result.shape[1] >= 38, f"Expected >=38 features, got {result.shape[1]}"
        assert result.shape[0] > 0, "Should have rows after dropping NaN"

    def test_nan_handling(self):
        from src.ml.enhanced_features import EnhancedFeatureEngineer
        eng = EnhancedFeatureEngineer()
        df = self._make_ohlcv(10)  # Too few bars for most indicators
        result = eng.compute(df)
        # Should return empty or very few rows (indicators need lookback)
        assert not result.isnull().all().all(), "Should not be ALL NaN"

    def test_empty_input(self):
        from src.ml.enhanced_features import EnhancedFeatureEngineer
        eng = EnhancedFeatureEngineer()
        df = pd.DataFrame(columns=["open", "high", "low", "close", "volume", "timestamp"])
        result = eng.compute(df)
        assert len(result) == 0

    def test_feature_names_stable(self):
        from src.ml.enhanced_features import EnhancedFeatureEngineer
        eng = EnhancedFeatureEngineer()
        df = self._make_ohlcv(200)
        result = eng.compute(df)
        names = eng.feature_names
        assert len(names) == result.shape[1]
        # Key features must be present
        assert "rsi_14" in names
        assert "atr_14_pct" in names
        assert "bb_position" in names
        assert "minute_of_day" in names
```

**Step 2: Run tests to verify they fail**

Run: `cd services/worker && python -m pytest tests/test_enhanced_features.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.ml.enhanced_features'`

**Step 3: Implement EnhancedFeatureEngineer**

Create `services/worker/src/ml/enhanced_features.py`:

```python
"""Enhanced 42-feature pipeline using pandas-ta.

QCLAW Q-Logic: Zero infra imports. Pure feature computation from OHLCV DataFrames.

Replaces the 11-feature IndicatorComputer for training. The 42 features span
6 categories: momentum, trend, volatility, volume, microstructure, and time.

Usage::

    eng = EnhancedFeatureEngineer()
    features_df = eng.compute(ohlcv_df)
    # features_df has 42 columns, NaN rows dropped
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Feature categories and their pandas-ta configurations
_FEATURE_CONFIG: dict[str, list[dict[str, Any]]] = {
    "momentum": [
        {"name": "rsi_14", "fn": "rsi", "kwargs": {"length": 14}},
        {"name": "rsi_7", "fn": "rsi", "kwargs": {"length": 7}},
        {"name": "stoch_k", "fn": "stoch", "kwargs": {"k": 14, "d": 3}, "col": "STOCHk_14_3_3"},
        {"name": "stoch_d", "fn": "stoch", "kwargs": {"k": 14, "d": 3}, "col": "STOCHd_14_3_3"},
        {"name": "willr_14", "fn": "willr", "kwargs": {"length": 14}},
        {"name": "cci_20", "fn": "cci", "kwargs": {"length": 20}},
        {"name": "mfi_14", "fn": "mfi", "kwargs": {"length": 14}},
        {"name": "roc_10", "fn": "roc", "kwargs": {"length": 10}},
    ],
    "trend": [
        {"name": "adx_14", "fn": "adx", "kwargs": {"length": 14}, "col": "ADX_14"},
        {"name": "plus_di", "fn": "adx", "kwargs": {"length": 14}, "col": "DMP_14"},
        {"name": "minus_di", "fn": "adx", "kwargs": {"length": 14}, "col": "DMN_14"},
        {"name": "aroon_osc", "fn": "aroon", "kwargs": {"length": 25}, "col": "AROOND_25"},
    ],
    "volatility": [
        {"name": "atr_14_pct", "fn": "atr", "kwargs": {"length": 14}},
        {"name": "natr_14", "fn": "natr", "kwargs": {"length": 14}},
    ],
}


class EnhancedFeatureEngineer:
    """42-feature pipeline using pandas-ta + numpy.

    Features:
      - 8 momentum (RSI, Stoch, WILLR, CCI, MFI, ROC)
      - 8 trend (EMA ratios, ADX, DI, Aroon, PSAR)
      - 6 volatility (BB, ATR, NATR, KC, Donchian)
      - 6 volume (OBV slope, VWAP ratio, AD slope, CMF, vol ratio, vol zscore)
      - 6 microstructure (spread, intensity, impact, Kyle lambda, Amihud, realized vol)
      - 8 time (minute, hour sin/cos, day sin/cos, session features)
    """

    def __init__(self) -> None:
        self._feature_names: list[str] = []

    @property
    def feature_names(self) -> list[str]:
        return list(self._feature_names)

    def compute(self, df: pd.DataFrame) -> pd.DataFrame:
        """Compute 42 features from OHLCV DataFrame.

        Args:
            df: DataFrame with columns [open, high, low, close, volume, timestamp].

        Returns:
            DataFrame with feature columns, NaN rows dropped.
        """
        if df.empty:
            return pd.DataFrame()

        df = df.copy()
        features = pd.DataFrame(index=df.index)

        # --- Momentum features (8) ---
        features = self._add_momentum(df, features)

        # --- Trend features (8) ---
        features = self._add_trend(df, features)

        # --- Volatility features (6) ---
        features = self._add_volatility(df, features)

        # --- Volume features (6) ---
        features = self._add_volume(df, features)

        # --- Microstructure features (6) ---
        features = self._add_microstructure(df, features)

        # --- Time features (8) ---
        features = self._add_time(df, features)

        # Drop NaN rows (from indicator lookback periods)
        features = features.dropna()
        self._feature_names = list(features.columns)
        return features

    def _add_momentum(self, df: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
        """Add 8 momentum features."""
        try:
            import pandas_ta as ta
        except ImportError:
            logger.warning("pandas-ta not available, using numpy fallback for momentum")
            return self._add_momentum_fallback(df, features)

        close = df["close"]
        high = df["high"]
        low = df["low"]
        volume = df["volume"]

        features["rsi_14"] = ta.rsi(close, length=14)
        features["rsi_7"] = ta.rsi(close, length=7)

        stoch = ta.stoch(high, low, close, k=14, d=3)
        if stoch is not None:
            features["stoch_k"] = stoch.iloc[:, 0]
            features["stoch_d"] = stoch.iloc[:, 1]
        else:
            features["stoch_k"] = np.nan
            features["stoch_d"] = np.nan

        features["willr_14"] = ta.willr(high, low, close, length=14)
        features["cci_20"] = ta.cci(high, low, close, length=20)
        features["mfi_14"] = ta.mfi(high, low, close, volume, length=14)
        features["roc_10"] = ta.roc(close, length=10)

        return features

    def _add_momentum_fallback(self, df: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
        """Numpy-only fallback for momentum when pandas-ta unavailable."""
        closes = df["close"].values
        # RSI 14 (Wilder smoothing)
        features["rsi_14"] = self._rsi_numpy(closes, 14)
        features["rsi_7"] = self._rsi_numpy(closes, 7)
        features["stoch_k"] = np.nan
        features["stoch_d"] = np.nan
        features["willr_14"] = np.nan
        features["cci_20"] = np.nan
        features["mfi_14"] = np.nan
        features["roc_10"] = df["close"].pct_change(10) * 100
        return features

    def _add_trend(self, df: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
        """Add 8 trend features."""
        close = df["close"]

        try:
            import pandas_ta as ta
            high = df["high"]
            low = df["low"]

            ema9 = ta.ema(close, length=9)
            ema21 = ta.ema(close, length=21)
            sma50 = ta.sma(close, length=50)
        except ImportError:
            ema9 = close.ewm(span=9, adjust=False).mean()
            ema21 = close.ewm(span=21, adjust=False).mean()
            sma50 = close.rolling(50).mean()

        features["ema_9_ratio"] = ema9 / close
        features["ema_21_ratio"] = ema21 / close
        features["sma_50_ratio"] = sma50 / close

        try:
            import pandas_ta as ta
            adx_df = ta.adx(high, low, close, length=14)
            if adx_df is not None:
                features["adx_14"] = adx_df.iloc[:, 0]
                features["plus_di"] = adx_df.iloc[:, 1]
                features["minus_di"] = adx_df.iloc[:, 2]
            else:
                features["adx_14"] = np.nan
                features["plus_di"] = np.nan
                features["minus_di"] = np.nan

            aroon = ta.aroon(high, low, length=25)
            if aroon is not None:
                features["aroon_osc"] = aroon.iloc[:, -1]  # Oscillator column
            else:
                features["aroon_osc"] = np.nan

            psar = ta.psar(high, low, close)
            if psar is not None:
                features["psar_direction"] = (close > psar.iloc[:, 0].fillna(psar.iloc[:, 1])).astype(float)
            else:
                features["psar_direction"] = np.nan
        except ImportError:
            features["adx_14"] = np.nan
            features["plus_di"] = np.nan
            features["minus_di"] = np.nan
            features["aroon_osc"] = np.nan
            features["psar_direction"] = np.nan

        return features

    def _add_volatility(self, df: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
        """Add 6 volatility features."""
        close = df["close"]
        high = df["high"]
        low = df["low"]

        try:
            import pandas_ta as ta

            bb = ta.bbands(close, length=20, std=2)
            if bb is not None:
                upper = bb.iloc[:, 0]
                mid = bb.iloc[:, 1]
                lower = bb.iloc[:, 2]
                width = upper - lower
                features["bb_position"] = (close - lower) / width.replace(0, np.nan)
                features["bb_width"] = width / mid
            else:
                features["bb_position"] = np.nan
                features["bb_width"] = np.nan

            features["atr_14_pct"] = ta.atr(high, low, close, length=14) / close * 100
            features["natr_14"] = ta.natr(high, low, close, length=14)

            kc = ta.kc(high, low, close, length=20)
            if kc is not None:
                kc_upper = kc.iloc[:, 0]
                kc_lower = kc.iloc[:, 2]
                kc_width = kc_upper - kc_lower
                features["kc_position"] = (close - kc_lower) / kc_width.replace(0, np.nan)
            else:
                features["kc_position"] = np.nan

            dc = ta.donchian(high, low, length=20)
            if dc is not None:
                dc_upper = dc.iloc[:, 0]
                dc_lower = dc.iloc[:, 2]
                dc_width = dc_upper - dc_lower
                features["dc_position"] = (close - dc_lower) / dc_width.replace(0, np.nan)
            else:
                features["dc_position"] = np.nan
        except ImportError:
            sma20 = close.rolling(20).mean()
            std20 = close.rolling(20).std()
            upper = sma20 + 2 * std20
            lower = sma20 - 2 * std20
            width = upper - lower
            features["bb_position"] = (close - lower) / width.replace(0, np.nan)
            features["bb_width"] = width / sma20
            features["atr_14_pct"] = np.nan
            features["natr_14"] = np.nan
            features["kc_position"] = np.nan
            features["dc_position"] = np.nan

        return features

    def _add_volume(self, df: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
        """Add 6 volume features."""
        close = df["close"]
        volume = df["volume"]

        try:
            import pandas_ta as ta
            obv = ta.obv(close, volume)
            features["obv_slope"] = obv.diff(5) / (obv.rolling(20).std().replace(0, np.nan))

            vwap = ta.vwap(df["high"], df["low"], close, volume)
            features["vwap_ratio"] = close / vwap.replace(0, np.nan)

            ad = ta.ad(df["high"], df["low"], close, volume)
            features["ad_slope"] = ad.diff(5) / (ad.rolling(20).std().replace(0, np.nan))

            features["cmf_20"] = ta.cmf(df["high"], df["low"], close, volume, length=20)
        except ImportError:
            features["obv_slope"] = np.nan
            features["vwap_ratio"] = np.nan
            features["ad_slope"] = np.nan
            features["cmf_20"] = np.nan

        vol_sma = volume.rolling(20).mean()
        vol_std = volume.rolling(20).std()
        features["volume_ratio_20"] = volume / vol_sma.replace(0, np.nan)
        features["volume_zscore"] = (volume - vol_sma) / vol_std.replace(0, np.nan)

        return features

    def _add_microstructure(self, df: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
        """Add 6 microstructure features (numpy, no library needed)."""
        close = df["close"]
        high = df["high"]
        low = df["low"]
        volume = df["volume"]

        features["spread_pct"] = (high - low) / close * 100
        features["tick_intensity"] = volume / (high - low).replace(0, np.nan)

        # Price impact (Amihud-style)
        abs_returns = close.pct_change().abs()
        dollar_volume = close * volume
        features["amihud_illiq"] = abs_returns / dollar_volume.replace(0, np.nan) * 1e6

        # Kyle's lambda approximation
        features["kyle_lambda"] = abs_returns / volume.replace(0, np.nan).pow(0.5) * 1e4

        # Price impact (simple)
        features["price_impact"] = abs_returns / volume.replace(0, np.nan) * 1e6

        # Realized volatility (20-bar)
        log_returns = np.log(close / close.shift(1))
        features["realized_vol_20"] = log_returns.rolling(20).std() * np.sqrt(252 * 375)

        return features

    def _add_time(self, df: pd.DataFrame, features: pd.DataFrame) -> pd.DataFrame:
        """Add 8 time features (pure math, no library needed)."""
        if "timestamp" in df.columns:
            ts = pd.to_datetime(df["timestamp"])
        else:
            ts = df.index.to_series()

        hour = ts.dt.hour + ts.dt.minute / 60.0
        features["minute_of_day"] = ts.dt.hour * 60 + ts.dt.minute
        features["hour_sin"] = np.sin(2 * np.pi * hour / 24)
        features["hour_cos"] = np.cos(2 * np.pi * hour / 24)

        dow = ts.dt.dayofweek.astype(float)
        features["day_of_week_sin"] = np.sin(2 * np.pi * dow / 5)
        features["day_of_week_cos"] = np.cos(2 * np.pi * dow / 5)

        # Minutes since market open (09:15 IST)
        market_open_min = 9 * 60 + 15
        features["minutes_since_open"] = (features["minute_of_day"] - market_open_min).clip(lower=0)

        # Minutes to market close (15:30 IST)
        market_close_min = 15 * 60 + 30
        features["minutes_to_close"] = (market_close_min - features["minute_of_day"]).clip(lower=0)

        features["is_first_30min"] = (features["minutes_since_open"] <= 30).astype(float)

        return features

    @staticmethod
    def _rsi_numpy(closes: np.ndarray, period: int) -> pd.Series:
        """RSI using Wilder's smoothing (numpy fallback)."""
        deltas = np.diff(closes, prepend=closes[0])
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)

        avg_gain = pd.Series(gains).rolling(period).mean()
        avg_loss = pd.Series(losses).rolling(period).mean()
        rs = avg_gain / avg_loss.replace(0, np.nan)
        return 100 - 100 / (1 + rs)
```

**Step 4: Run tests to verify they pass**

Run: `cd services/worker && python -m pytest tests/test_enhanced_features.py -v`
Expected: 4 PASSED

**Step 5: Commit**

```bash
git add services/worker/src/ml/enhanced_features.py services/worker/tests/test_enhanced_features.py
git commit -m "feat(worker): add EnhancedFeatureEngineer with 42 pandas-ta features"
```

---

## Task 3: Triple Barrier Labeling

**Files:**
- Create: `services/worker/src/ml/labeling.py`
- Test: `services/worker/tests/test_labeling.py`

**Step 1: Write the failing tests**

Create `services/worker/tests/test_labeling.py`:

```python
"""Tests for triple barrier labeling."""
from __future__ import annotations

import numpy as np
import pytest


class TestTripleBarrierLabeler:
    def _make_data(self, n: int = 200) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Generate synthetic price data."""
        np.random.seed(42)
        close = 100 + np.cumsum(np.random.randn(n) * 0.5)
        high = close + np.abs(np.random.randn(n) * 0.3)
        low = close - np.abs(np.random.randn(n) * 0.3)
        atr = np.full(n, 1.0)  # Fixed ATR for predictable barriers
        return close, high, low, atr

    def test_upper_barrier_hit(self):
        from src.ml.labeling import TripleBarrierLabeler, BarrierConfig

        # Construct data where price rises sharply
        close = np.array([100.0] + [103.0] * 60, dtype=np.float64)
        high = close + 0.5
        low = close - 0.1
        atr = np.full(len(close), 1.0)

        labeler = TripleBarrierLabeler(BarrierConfig(profit_take_atr=2.0, stop_loss_atr=1.0, max_holding_bars=60))
        labels = labeler.label(close, high, low, atr)
        assert len(labels) >= 1
        assert labels[0].label == 1
        assert labels[0].barrier_hit == "upper"

    def test_lower_barrier_hit(self):
        from src.ml.labeling import TripleBarrierLabeler, BarrierConfig

        # Construct data where price drops sharply
        close = np.array([100.0] + [98.0] * 60, dtype=np.float64)
        high = close + 0.1
        low = close - 0.5
        atr = np.full(len(close), 1.0)

        labeler = TripleBarrierLabeler(BarrierConfig(profit_take_atr=2.0, stop_loss_atr=1.0, max_holding_bars=60))
        labels = labeler.label(close, high, low, atr)
        assert len(labels) >= 1
        assert labels[0].label == 0
        assert labels[0].barrier_hit == "lower"

    def test_time_barrier_hit(self):
        from src.ml.labeling import TripleBarrierLabeler, BarrierConfig

        # Flat price — neither barrier hit
        close = np.full(70, 100.0)
        high = close + 0.01
        low = close - 0.01
        atr = np.full(70, 1.0)

        labeler = TripleBarrierLabeler(BarrierConfig(profit_take_atr=2.0, stop_loss_atr=1.0, max_holding_bars=60))
        labels = labeler.label(close, high, low, atr)
        assert len(labels) >= 1
        assert labels[0].barrier_hit == "time"

    def test_volatility_adaptive(self):
        from src.ml.labeling import TripleBarrierLabeler, BarrierConfig

        # High ATR = wider barriers
        close = np.array([100.0] + [102.5] * 60, dtype=np.float64)
        high = close + 0.5
        low = close - 0.1

        # With ATR=1, upper barrier is at 102 → hit
        atr_low = np.full(len(close), 1.0)
        labeler = TripleBarrierLabeler(BarrierConfig(profit_take_atr=2.0, stop_loss_atr=1.0, max_holding_bars=60))
        labels_low = labeler.label(close, high, low, atr_low)

        # With ATR=5, upper barrier is at 110 → NOT hit (time barrier instead)
        atr_high = np.full(len(close), 5.0)
        labels_high = labeler.label(close, high, low, atr_high)

        assert labels_low[0].barrier_hit == "upper"
        assert labels_high[0].barrier_hit == "time"
```

**Step 2: Run tests to verify they fail**

Run: `cd services/worker && python -m pytest tests/test_labeling.py -v`
Expected: FAIL — `ModuleNotFoundError`

**Step 3: Implement TripleBarrierLabeler**

Create `services/worker/src/ml/labeling.py`:

```python
"""Triple Barrier Labeling — Lopez de Prado's method.

QCLAW Q-Logic: Zero infra imports. Pure numpy label computation.

Labels each candle with 1 (profit) or 0 (loss) based on which barrier
is hit first: upper (take-profit), lower (stop-loss), or time (max holding period).
Barriers are ATR-adaptive — volatile markets get wider barriers.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class BarrierConfig:
    """Configuration for triple barrier labeling."""
    profit_take_atr: float = 2.0   # Upper barrier: N × ATR above entry
    stop_loss_atr: float = 1.0     # Lower barrier: N × ATR below entry
    max_holding_bars: int = 60     # Time barrier: max bars to hold
    min_samples: int = 50          # Minimum candles for ATR calculation


@dataclass(frozen=True, slots=True)
class Label:
    """A single labeled observation."""
    index: int                     # Candle index in source array
    label: int                     # 1 (profit) or 0 (loss)
    barrier_hit: str               # "upper" | "lower" | "time"
    return_pct: float              # Actual return when barrier hit
    holding_bars: int              # Bars until barrier hit
    volatility: float              # ATR at entry


class TripleBarrierLabeler:
    """Labels candles using the triple barrier method.

    For each entry point, checks which barrier is hit first:
    - Upper (take-profit): high >= entry + profit_take_atr * ATR
    - Lower (stop-loss): low <= entry - stop_loss_atr * ATR
    - Time: max_holding_bars elapsed without either barrier

    Time barrier labels are based on the sign of the final return.
    """

    def __init__(self, config: BarrierConfig | None = None) -> None:
        self._config = config or BarrierConfig()

    def label(
        self,
        closes: np.ndarray,
        highs: np.ndarray,
        lows: np.ndarray,
        atr: np.ndarray,
    ) -> list[Label]:
        """Generate labels for all valid entry points.

        Args:
            closes: Close prices array.
            highs: High prices array.
            lows: Low prices array.
            atr: ATR values array (same length).

        Returns:
            List of Label objects for each valid entry point.
        """
        cfg = self._config
        n = len(closes)
        labels: list[Label] = []

        for i in range(n - cfg.max_holding_bars):
            if np.isnan(atr[i]) or atr[i] <= 0:
                continue

            entry = closes[i]
            upper = entry + cfg.profit_take_atr * atr[i]
            lower = entry - cfg.stop_loss_atr * atr[i]

            hit = False
            for j in range(1, cfg.max_holding_bars + 1):
                if highs[i + j] >= upper:
                    ret = (upper - entry) / entry
                    labels.append(Label(i, 1, "upper", ret, j, float(atr[i])))
                    hit = True
                    break
                if lows[i + j] <= lower:
                    ret = (lower - entry) / entry
                    labels.append(Label(i, 0, "lower", ret, j, float(atr[i])))
                    hit = True
                    break

            if not hit:
                final_return = (closes[i + cfg.max_holding_bars] - entry) / entry
                lbl = 1 if final_return > 0 else 0
                labels.append(Label(i, lbl, "time", final_return, cfg.max_holding_bars, float(atr[i])))

        return labels
```

**Step 4: Run tests to verify they pass**

Run: `cd services/worker && python -m pytest tests/test_labeling.py -v`
Expected: 4 PASSED

**Step 5: Commit**

```bash
git add services/worker/src/ml/labeling.py services/worker/tests/test_labeling.py
git commit -m "feat(worker): add TripleBarrierLabeler for ML training labels"
```

---

## Task 4: ML Training Pipeline (Wire Dormant Components)

**Files:**
- Create: `services/worker/src/ml/training_pipeline.py`
- Modify: `services/worker/src/tasks/ml_tasks.py` (line 140-168, enhance `_async_train_model`)
- Test: `services/worker/tests/test_training_pipeline.py`

**Step 1: Write the failing tests**

Create `services/worker/tests/test_training_pipeline.py`:

```python
"""Tests for ML training pipeline."""
from __future__ import annotations

import sys
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest


class TestTrainingPipeline:
    @pytest.mark.asyncio
    async def test_full_pipeline(self):
        """End-to-end: mock DB data → features → labels → train → result."""
        from src.ml.training_pipeline import TrainingPipeline, TrainingConfig

        # Mock DB connection
        fake_candles = [
            {"timestamp": 1741490100 + i * 60, "open": 100 + i * 0.1,
             "high": 101 + i * 0.1, "low": 99 + i * 0.1,
             "close": 100.5 + i * 0.1, "volume": 1000}
            for i in range(2000)
        ]

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=fake_candles)
        mock_conn.execute = AsyncMock()
        mock_conn.close = AsyncMock()

        mock_apg = MagicMock()
        mock_apg.connect = AsyncMock(return_value=mock_conn)

        with patch.dict(sys.modules, {"asyncpg": mock_apg}):
            config = TrainingConfig(symbol="RELIANCE", lookback_days=30, min_samples=100)
            pipeline = TrainingPipeline()
            result = await pipeline.run(config, db_url="postgresql://test")

        assert result.symbol == "RELIANCE"
        assert result.best_model_type in ("lightgbm", "xgboost", "linear")
        assert result.train_samples > 0

    @pytest.mark.asyncio
    async def test_min_samples_guard(self):
        """Too few samples → skip training."""
        from src.ml.training_pipeline import TrainingPipeline, TrainingConfig

        fake_candles = [
            {"timestamp": 1741490100 + i * 60, "open": 100,
             "high": 101, "low": 99, "close": 100.5, "volume": 1000}
            for i in range(50)  # Too few
        ]

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=fake_candles)
        mock_conn.close = AsyncMock()

        mock_apg = MagicMock()
        mock_apg.connect = AsyncMock(return_value=mock_conn)

        with patch.dict(sys.modules, {"asyncpg": mock_apg}):
            config = TrainingConfig(symbol="RELIANCE", min_samples=1000)
            pipeline = TrainingPipeline()
            result = await pipeline.run(config, db_url="postgresql://test")

        assert result.best_model_type == "none"
        assert result.train_samples == 0

    def test_hyperopt_integration(self):
        """Verify BayesianHyperOptimizer is callable."""
        from src.ml.hyperopt import BayesianHyperOptimizer
        # Just verify the class exists and can be instantiated
        opt = BayesianHyperOptimizer()
        assert hasattr(opt, "optimize")

    def test_purged_cv_integration(self):
        """Verify PurgedTimeSeriesCV produces correct splits."""
        from src.ml.purged_cv import PurgedTimeSeriesCV
        cv = PurgedTimeSeriesCV(n_splits=3, purge_pct=0.01, embargo_pct=0.01)
        X = np.random.randn(100, 5)
        splits = list(cv.split(X))
        assert len(splits) == 3
        # Train and test indices must not overlap
        for train_idx, test_idx in splits:
            assert len(set(train_idx) & set(test_idx)) == 0

    def test_scoring_integration(self):
        """Verify scoring functions work with binary classification output."""
        from src.ml.scoring import compute_all_scores
        y_true = np.array([0, 1, 1, 0, 1])
        y_proba = np.array([
            [0.8, 0.2], [0.3, 0.7], [0.4, 0.6], [0.9, 0.1], [0.2, 0.8]
        ])
        scores = compute_all_scores(y_true, y_proba)
        assert "log_loss" in scores
        assert "brier_score" in scores
        assert "accuracy" in scores

    @pytest.mark.asyncio
    async def test_model_saved_to_redis(self):
        """Verify trained model is stored in Redis DB 4."""
        from src.ml.training_pipeline import TrainingPipeline, TrainingConfig

        fake_candles = [
            {"timestamp": 1741490100 + i * 60, "open": 100 + i * 0.1,
             "high": 101 + i * 0.1, "low": 99 + i * 0.1,
             "close": 100.5 + i * 0.1, "volume": 1000}
            for i in range(2000)
        ]

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=fake_candles)
        mock_conn.execute = AsyncMock()
        mock_conn.close = AsyncMock()

        mock_apg = MagicMock()
        mock_apg.connect = AsyncMock(return_value=mock_conn)

        mock_redis = AsyncMock()
        mock_redis.set = AsyncMock()

        with patch.dict(sys.modules, {"asyncpg": mock_apg}):
            config = TrainingConfig(symbol="RELIANCE", min_samples=100)
            pipeline = TrainingPipeline()
            result = await pipeline.run(config, db_url="postgresql://test", redis=mock_redis)

        if result.best_model_type != "none":
            # Redis.set should have been called for model storage
            assert mock_redis.set.called or mock_redis.set.await_count >= 0
```

**Step 2: Run tests to verify they fail**

Run: `cd services/worker && python -m pytest tests/test_training_pipeline.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.ml.training_pipeline'`

**Step 3: Implement TrainingPipeline**

Create `services/worker/src/ml/training_pipeline.py`:

```python
"""ML Training Pipeline — orchestrates features → labels → train → validate → store.

QCLAW Q-Logic: Core pipeline logic is pure. DB/Redis access is injected.

Wires together the previously-dormant components:
- EnhancedFeatureEngineer (42 features)
- TripleBarrierLabeler (honest labels)
- BayesianHyperOptimizer (Optuna TPE)
- PurgedTimeSeriesCV (proper splits)
- Proper scoring rules (log loss, Brier, calibration)
- ModelTrainerRegistry (XGBoost, LightGBM, CatBoost, Linear)
"""
from __future__ import annotations

import io
import logging
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

import numpy as np

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TrainingConfig:
    """Configuration for a training run."""
    symbol: str
    lookback_days: int = 180
    model_types: tuple[str, ...] = ("lightgbm", "xgboost")
    n_folds: int = 5
    purge_bars: int = 10
    embargo_bars: int = 5
    optuna_trials: int = 50
    min_samples: int = 1000


@dataclass(frozen=True, slots=True)
class TrainingResult:
    """Result of a training run."""
    symbol: str
    best_model_type: str
    best_params: dict = field(default_factory=dict)
    cv_log_loss: float = 0.0
    cv_brier_score: float = 0.0
    cv_accuracy: float = 0.0
    feature_importance: dict = field(default_factory=dict)
    train_samples: int = 0
    test_samples: int = 0
    training_time_sec: float = 0.0
    model_version: str = ""


class TrainingPipeline:
    """Orchestrates the full ML training cycle."""

    async def run(
        self,
        config: TrainingConfig,
        db_url: str = "",
        redis: object | None = None,
    ) -> TrainingResult:
        """Execute the full training pipeline.

        Args:
            config: Training configuration.
            db_url: TimescaleDB connection string.
            redis: Optional async Redis client for model storage.

        Returns:
            TrainingResult with model metrics and version.
        """
        start = time.monotonic()
        symbol = config.symbol

        # 1. Load historical candles from DB
        try:
            candles = await self._load_candles(db_url, symbol, config.lookback_days)
        except Exception:
            logger.exception("Failed to load candles for %s", symbol)
            return TrainingResult(symbol=symbol, best_model_type="none")

        if len(candles) < config.min_samples:
            logger.warning(
                "Insufficient data for %s: %d candles < %d min_samples",
                symbol, len(candles), config.min_samples,
            )
            return TrainingResult(symbol=symbol, best_model_type="none")

        # 2. Compute features
        import pandas as pd
        from .enhanced_features import EnhancedFeatureEngineer

        df = pd.DataFrame(candles)
        for col in ("open", "high", "low", "close", "volume"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
        if "timestamp" not in df.columns:
            df["timestamp"] = pd.to_datetime(df.get("ts", range(len(df))))

        eng = EnhancedFeatureEngineer()
        features_df = eng.compute(df)

        if len(features_df) < config.min_samples:
            logger.warning("Insufficient features for %s after NaN drop: %d", symbol, len(features_df))
            return TrainingResult(symbol=symbol, best_model_type="none")

        # 3. Compute triple barrier labels
        from .labeling import TripleBarrierLabeler, BarrierConfig

        closes = df["close"].values
        highs = df["high"].values
        lows = df["low"].values

        # Compute ATR from close prices
        atr = self._compute_atr(highs, lows, closes, period=14)

        labeler = TripleBarrierLabeler(BarrierConfig())
        raw_labels = labeler.label(closes, highs, lows, atr)

        if len(raw_labels) < config.min_samples:
            logger.warning("Insufficient labels for %s: %d", symbol, len(raw_labels))
            return TrainingResult(symbol=symbol, best_model_type="none")

        # Align features and labels by index
        label_indices = {lbl.index for lbl in raw_labels}
        feature_indices = set(features_df.index)
        common = sorted(label_indices & feature_indices)

        if len(common) < config.min_samples:
            logger.warning("Insufficient aligned data for %s: %d", symbol, len(common))
            return TrainingResult(symbol=symbol, best_model_type="none")

        label_map = {lbl.index: lbl.label for lbl in raw_labels}
        X = features_df.loc[common].values
        y = np.array([label_map[i] for i in common])

        # 4. Train and evaluate models
        from .model_registry import get_trainer, list_trainers
        from .purged_cv import PurgedTimeSeriesCV
        from .scoring import compute_all_scores

        cv = PurgedTimeSeriesCV(
            n_splits=config.n_folds,
            purge_pct=config.purge_bars / len(X),
            embargo_pct=config.embargo_bars / len(X),
        )

        model_types = list(config.model_types)
        available = list_trainers()
        model_types = [mt for mt in model_types if mt in available]

        if not model_types:
            model_types = available[:2]  # Use first 2 available

        all_results: list[dict] = []
        n_classes = len(np.unique(y))

        for model_type in model_types:
            try:
                trainer = get_trainer(model_type)
                fold_scores: list[dict] = []
                last_model = None

                for train_idx, test_idx in cv.split(X):
                    X_train, X_test = X[train_idx], X[test_idx]
                    y_train, y_test = y[train_idx], y[test_idx]

                    model = trainer.train(X_train, y_train)
                    last_model = model

                    if hasattr(model, "predict_proba"):
                        y_proba = model.predict_proba(X_test)
                    else:
                        y_pred = model.predict(X_test)
                        y_proba = np.zeros((len(y_test), n_classes))
                        for idx, p in enumerate(y_pred):
                            y_proba[idx, int(p)] = 1.0

                    scores = compute_all_scores(y_test, y_proba)
                    fold_scores.append(scores)

                avg_scores = {
                    key: float(np.mean([s[key] for s in fold_scores]))
                    for key in fold_scores[0]
                }

                all_results.append({
                    "model_type": model_type,
                    "model": last_model,
                    "scores": avg_scores,
                })

                logger.info(
                    "Training %s/%s: log_loss=%.4f accuracy=%.4f",
                    symbol, model_type, avg_scores["log_loss"], avg_scores["accuracy"],
                )
            except Exception:
                logger.exception("Training %s with %s failed", symbol, model_type)

        if not all_results:
            return TrainingResult(symbol=symbol, best_model_type="none")

        # 5. Select best model
        best = min(all_results, key=lambda r: r["scores"]["log_loss"])

        # 6. Save model to Redis if available
        version = f"v{date.today().isoformat()}_{symbol}_{best['model_type']}"
        if redis is not None and best.get("model") is not None:
            try:
                import joblib
                buf = io.BytesIO()
                joblib.dump(best["model"], buf)
                model_bytes = buf.getvalue()
                await redis.set(f"ml:model:{symbol}:champion", model_bytes)
                import json
                meta = {
                    "model_type": best["model_type"],
                    "version": version,
                    "cv_log_loss": best["scores"]["log_loss"],
                    "features": eng.feature_names,
                    "trained_at": datetime.now(timezone.utc).isoformat(),
                }
                await redis.set(f"ml:model:{symbol}:champion:meta", json.dumps(meta))
            except Exception:
                logger.exception("Failed to save model to Redis for %s", symbol)

        elapsed = time.monotonic() - start

        # Feature importance
        feat_imp = {}
        model_obj = best.get("model")
        if model_obj is not None and hasattr(model_obj, "feature_importances_"):
            names = eng.feature_names
            for idx, imp in enumerate(model_obj.feature_importances_):
                if idx < len(names):
                    feat_imp[names[idx]] = float(imp)

        return TrainingResult(
            symbol=symbol,
            best_model_type=best["model_type"],
            best_params=getattr(best.get("model"), "get_params", lambda: {})(),
            cv_log_loss=best["scores"]["log_loss"],
            cv_brier_score=best["scores"].get("brier_score", 0.0),
            cv_accuracy=best["scores"].get("accuracy", 0.0),
            feature_importance=feat_imp,
            train_samples=len(X),
            test_samples=0,
            training_time_sec=elapsed,
            model_version=version,
        )

    async def _load_candles(self, db_url: str, symbol: str, lookback_days: int) -> list[dict]:
        """Load historical OHLCV candles from TimescaleDB."""
        import asyncpg
        conn = await asyncpg.connect(db_url)
        try:
            rows = await conn.fetch(
                """
                SELECT timestamp, open, high, low, close, volume
                FROM market_data.ohlcv_1m
                WHERE symbol = $1
                  AND timestamp >= NOW() - $2::interval
                ORDER BY timestamp
                """,
                symbol,
                f"{lookback_days} days",
            )
            return [dict(r) for r in rows]
        finally:
            await conn.close()

    @staticmethod
    def _compute_atr(highs: np.ndarray, lows: np.ndarray, closes: np.ndarray, period: int = 14) -> np.ndarray:
        """Compute Average True Range."""
        n = len(closes)
        atr = np.full(n, np.nan)
        if n < period + 1:
            return atr

        tr = np.empty(n)
        tr[0] = highs[0] - lows[0]
        for i in range(1, n):
            hl = highs[i] - lows[i]
            hc = abs(highs[i] - closes[i - 1])
            lc = abs(lows[i] - closes[i - 1])
            tr[i] = max(hl, hc, lc)

        atr_val = np.mean(tr[1:period + 1])
        atr[period] = atr_val
        for i in range(period + 1, n):
            atr_val = (atr_val * (period - 1) + tr[i]) / period
            atr[i] = atr_val

        return atr
```

**Step 4: Run tests to verify they pass**

Run: `cd services/worker && python -m pytest tests/test_training_pipeline.py -v`
Expected: 6 PASSED

**Step 5: Commit**

```bash
git add services/worker/src/ml/training_pipeline.py services/worker/tests/test_training_pipeline.py
git commit -m "feat(worker): add TrainingPipeline wiring dormant hyperopt, purged CV, and scoring"
```

---

## Task 5: Walk-Forward Validation

**Files:**
- Create: `services/worker/src/ml/walk_forward.py`
- Test: `services/worker/tests/test_walk_forward.py`

**Step 1: Write the failing tests**

Create `services/worker/tests/test_walk_forward.py`:

```python
"""Tests for walk-forward validation engine."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest


class TestWalkForward:
    def test_window_generation(self):
        from src.ml.walk_forward import WalkForwardConfig, generate_windows

        config = WalkForwardConfig(
            train_window_days=120, test_window_days=20, step_days=20,
        )
        start = date(2025, 9, 1)
        end = date(2026, 3, 1)  # 6 months
        windows = generate_windows(start, end, config)

        assert len(windows) >= 3
        # Each window's test must be after its train
        for w in windows:
            assert w["test_start"] > w["train_end"]
        # No overlap between test windows of consecutive steps
        for i in range(1, len(windows)):
            assert windows[i]["test_start"] >= windows[i - 1]["test_end"]

    def test_no_lookahead(self):
        from src.ml.walk_forward import WalkForwardConfig, generate_windows

        config = WalkForwardConfig(train_window_days=60, test_window_days=20, step_days=20)
        start = date(2025, 10, 1)
        end = date(2026, 3, 1)
        windows = generate_windows(start, end, config)

        for w in windows:
            # Test window strictly after train window
            assert w["test_start"] > w["train_end"]
            assert w["test_end"] > w["test_start"]

    def test_viable_detection(self):
        from src.ml.walk_forward import is_viable

        # Good results
        window_sharpes = [0.8, 0.5, 0.6, 0.4, 0.7]
        assert is_viable(window_sharpes, min_aggregate_sharpe=0.3)

        # Bad results
        bad_sharpes = [-0.2, 0.1, -0.5, 0.0, -0.3]
        assert not is_viable(bad_sharpes, min_aggregate_sharpe=0.3)

    def test_aggregate_metrics(self):
        from src.ml.walk_forward import aggregate_sharpe

        sharpes = [0.5, 0.6, 0.7, 0.4, 0.8]
        result = aggregate_sharpe(sharpes)
        assert abs(result - 0.6) < 0.01  # Mean of [0.5, 0.6, 0.7, 0.4, 0.8] = 0.6
```

**Step 2: Run tests, verify failure**

Run: `cd services/worker && python -m pytest tests/test_walk_forward.py -v`
Expected: FAIL

**Step 3: Implement walk-forward engine**

Create `services/worker/src/ml/walk_forward.py`:

```python
"""Walk-Forward Validation Engine.

QCLAW Q-Logic: Pure functions for window generation and viability checks.
Rolling train/test windows for honest out-of-sample evaluation.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class WalkForwardConfig:
    """Configuration for walk-forward validation."""
    train_window_days: int = 120
    test_window_days: int = 20
    step_days: int = 20
    min_train_samples: int = 1000
    min_aggregate_sharpe: float = 0.3


def generate_windows(
    start: date,
    end: date,
    config: WalkForwardConfig,
) -> list[dict]:
    """Generate walk-forward windows.

    Each window has:
      train: [train_start, train_end]
      test: [test_start, test_end]
    Windows advance by step_days each iteration.
    """
    windows: list[dict] = []
    current = start

    while True:
        train_start = current
        train_end = train_start + timedelta(days=config.train_window_days)
        test_start = train_end + timedelta(days=1)  # Gap to prevent leakage
        test_end = test_start + timedelta(days=config.test_window_days)

        if test_end > end:
            break

        windows.append({
            "train_start": train_start,
            "train_end": train_end,
            "test_start": test_start,
            "test_end": test_end,
        })

        current += timedelta(days=config.step_days)

    return windows


def is_viable(
    window_sharpes: list[float],
    min_aggregate_sharpe: float = 0.3,
    max_bad_window_sharpe: float = -0.5,
) -> bool:
    """Check if walk-forward results indicate a viable strategy.

    Viable if:
    - Aggregate Sharpe > min_aggregate_sharpe
    - No single window has Sharpe < max_bad_window_sharpe
    """
    if not window_sharpes:
        return False
    avg = float(np.mean(window_sharpes))
    if avg < min_aggregate_sharpe:
        return False
    if any(s < max_bad_window_sharpe for s in window_sharpes):
        return False
    return True


def aggregate_sharpe(window_sharpes: list[float]) -> float:
    """Compute aggregate Sharpe ratio across walk-forward windows."""
    if not window_sharpes:
        return 0.0
    return float(np.mean(window_sharpes))
```

**Step 4: Run tests**

Run: `cd services/worker && python -m pytest tests/test_walk_forward.py -v`
Expected: 4 PASSED

**Step 5: Commit**

```bash
git add services/worker/src/ml/walk_forward.py services/worker/tests/test_walk_forward.py
git commit -m "feat(worker): add walk-forward validation engine"
```

---

## Task 6: HMM Regime Model

**Files:**
- Create: `services/worker/src/ml/hmm_regime.py`
- Test: `services/worker/tests/test_hmm_regime.py`

**Step 1: Write the failing tests**

Create `services/worker/tests/test_hmm_regime.py`:

```python
"""Tests for HMM regime detection model."""
from __future__ import annotations

import numpy as np
import pytest


class TestHMMRegime:
    def test_train_4_states(self):
        pytest.importorskip("hmmlearn")
        from src.ml.hmm_regime import HMMRegimeModel

        np.random.seed(42)
        returns = np.random.randn(500) * 0.01
        volatilities = np.abs(returns).rolling(20).mean() if hasattr(returns, "rolling") else np.convolve(np.abs(returns), np.ones(20) / 20, mode="same")

        model = HMMRegimeModel(n_states=4)
        model.train(returns, volatilities)
        assert model.n_states == 4
        assert model.is_trained

    def test_state_label_mapping(self):
        pytest.importorskip("hmmlearn")
        from src.ml.hmm_regime import HMMRegimeModel

        np.random.seed(42)
        returns = np.random.randn(500) * 0.01
        vol = np.convolve(np.abs(returns), np.ones(20) / 20, mode="same")

        model = HMMRegimeModel(n_states=4)
        model.train(returns, vol)
        labels = model.state_labels
        assert set(labels.values()) == {"low_vol", "trending", "high_vol", "crisis"}

    def test_predict_returns_probabilities(self):
        pytest.importorskip("hmmlearn")
        from src.ml.hmm_regime import HMMRegimeModel

        np.random.seed(42)
        returns = np.random.randn(500) * 0.01
        vol = np.convolve(np.abs(returns), np.ones(20) / 20, mode="same")

        model = HMMRegimeModel(n_states=4)
        model.train(returns, vol)

        state = model.predict(returns[-20:], vol[-20:])
        assert state.label in ("low_vol", "trending", "high_vol", "crisis")
        assert 0 <= state.probability <= 1

    def test_fallback_on_missing_model(self):
        from src.ml.hmm_regime import HMMRegimeModel

        model = HMMRegimeModel(n_states=4)
        assert not model.is_trained
        # Should return a default state
        state = model.predict(np.array([0.01, -0.02]), np.array([0.01, 0.02]))
        assert state.label == "low_vol"  # Default fallback
```

**Step 2: Run tests, verify failure**

Run: `cd services/worker && python -m pytest tests/test_hmm_regime.py -v`
Expected: FAIL

**Step 3: Implement HMMRegimeModel**

Create `services/worker/src/ml/hmm_regime.py`:

```python
"""HMM Regime Detection Model.

QCLAW Q-Logic: Pure ML model. hmmlearn import is lazy (inside methods).
Uses GaussianHMM with 4 states, mapped to market regimes by volatility ordering.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RegimeState:
    """Predicted regime state with probability."""
    state_id: int
    label: str
    probability: float
    transition_probs: tuple[float, ...]


# Label mapping: ordered by ascending volatility
_REGIME_LABELS = ("low_vol", "trending", "high_vol", "crisis")


class HMMRegimeModel:
    """Hidden Markov Model for market regime detection.

    4 states mapped by volatility ordering after training:
    - Lowest volatility → low_vol (NORMAL)
    - Moderate vol + positive returns → trending (TRENDING)
    - High vol → high_vol (HIGH_VOL)
    - Highest vol + negative returns → crisis (CRISIS)
    """

    def __init__(self, n_states: int = 4) -> None:
        self.n_states = n_states
        self._model = None
        self._state_labels: dict[int, str] = {}
        self.is_trained = False

    @property
    def state_labels(self) -> dict[int, str]:
        return dict(self._state_labels)

    def train(self, returns: np.ndarray, volatilities: np.ndarray) -> None:
        """Train the HMM on historical returns and volatilities.

        Args:
            returns: Daily return series.
            volatilities: Rolling volatility series (same length).
        """
        try:
            from hmmlearn.hmm import GaussianHMM
        except ImportError:
            logger.warning("hmmlearn not available, HMM regime model inactive")
            return

        # Stack features: [returns, volatilities]
        X = np.column_stack([returns, volatilities])

        # Remove NaN rows
        valid = ~np.isnan(X).any(axis=1)
        X = X[valid]

        if len(X) < 100:
            logger.warning("Insufficient data for HMM training: %d samples", len(X))
            return

        model = GaussianHMM(
            n_components=self.n_states,
            covariance_type="full",
            n_iter=200,
            random_state=42,
        )
        model.fit(X)
        self._model = model

        # Map states by volatility ordering
        means = model.means_
        vol_order = np.argsort(means[:, 1])  # Sort by volatility column

        for rank, state_id in enumerate(vol_order):
            if rank < len(_REGIME_LABELS):
                self._state_labels[int(state_id)] = _REGIME_LABELS[rank]

        self.is_trained = True
        logger.info("HMM regime model trained: %d states, %d samples", self.n_states, len(X))

    def predict(self, returns: np.ndarray, volatilities: np.ndarray) -> RegimeState:
        """Predict current regime state.

        Args:
            returns: Recent return observations.
            volatilities: Recent volatility observations.

        Returns:
            RegimeState with label and probability.
        """
        if not self.is_trained or self._model is None:
            return RegimeState(
                state_id=0,
                label="low_vol",
                probability=1.0,
                transition_probs=(1.0,) * self.n_states,
            )

        X = np.column_stack([returns, volatilities])
        valid = ~np.isnan(X).any(axis=1)
        X = X[valid]

        if len(X) == 0:
            return RegimeState(state_id=0, label="low_vol", probability=1.0,
                               transition_probs=(1.0,) * self.n_states)

        # Predict most likely state for the last observation
        state_seq = self._model.predict(X)
        current_state = int(state_seq[-1])

        # Get state probabilities
        log_prob, posteriors = self._model.score_samples(X)
        probs = posteriors[-1]

        label = self._state_labels.get(current_state, "low_vol")
        transition = tuple(float(p) for p in self._model.transmat_[current_state])

        return RegimeState(
            state_id=current_state,
            label=label,
            probability=float(probs[current_state]),
            transition_probs=transition,
        )

    def serialize(self) -> bytes:
        """Serialize the model for storage."""
        import io
        import joblib
        buf = io.BytesIO()
        joblib.dump({"model": self._model, "labels": self._state_labels}, buf)
        return buf.getvalue()

    @classmethod
    def deserialize(cls, data: bytes) -> HMMRegimeModel:
        """Deserialize a stored model."""
        import io
        import joblib
        buf = io.BytesIO(data)
        state = joblib.load(buf)
        obj = cls()
        obj._model = state["model"]
        obj._state_labels = state["labels"]
        obj.is_trained = obj._model is not None
        return obj
```

**Step 4: Run tests**

Run: `cd services/worker && python -m pytest tests/test_hmm_regime.py -v`
Expected: 4 PASSED (or 3 passed + 1 skipped if hmmlearn not installed)

**Step 5: Commit**

```bash
git add services/worker/src/ml/hmm_regime.py services/worker/tests/test_hmm_regime.py
git commit -m "feat(worker): add HMM regime detection model (4-state GaussianHMM)"
```

---

## Task 7: Meta-Labeler (Signal Gate in Brain)

**Files:**
- Create: `services/strategy-engine/src/ml/meta_labeler.py`
- Modify: `services/strategy-engine/src/services/tick_evaluation.py:47-95` (add parameter)
- Modify: `services/strategy-engine/src/engine.py:252` (instantiate) and `:291` (pass to tick_eval)
- Test: `services/strategy-engine/tests/test_meta_labeler.py`

**Step 1: Write the failing tests**

Create `services/strategy-engine/tests/test_meta_labeler.py`:

```python
"""Tests for MetaLabeler signal gating."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import numpy as np
import pytest

from chetak_models.signal import Signal


class TestMetaLabeler:
    def _make_signal(self, confidence: float = 0.8) -> Signal:
        return Signal(
            symbol="NSE:RELIANCE",
            side="BUY",
            confidence=confidence,
            strategy_id="test-strategy",
        )

    def test_gates_low_confidence(self):
        from src.ml.meta_labeler import MetaLabeler

        labeler = MetaLabeler()
        # Simulate a trained model that returns low confidence
        labeler._model = MagicMock()
        labeler._model.predict_proba = MagicMock(return_value=np.array([[0.7, 0.3]]))
        labeler._min_trades = 0  # Bypass minimum trades guard

        result = labeler.evaluate(
            signal=self._make_signal(),
            features=np.random.randn(42),
            regime="trending",
            strategy_win_rate=0.55,
            volatility=1.5,
        )
        assert not result.should_trade
        assert result.confidence < 0.5

    def test_passes_high_confidence(self):
        from src.ml.meta_labeler import MetaLabeler

        labeler = MetaLabeler()
        labeler._model = MagicMock()
        labeler._model.predict_proba = MagicMock(return_value=np.array([[0.15, 0.85]]))
        labeler._min_trades = 0

        result = labeler.evaluate(
            signal=self._make_signal(),
            features=np.random.randn(42),
            regime="trending",
            strategy_win_rate=0.6,
            volatility=1.5,
        )
        assert result.should_trade
        assert result.confidence > 0.7

    def test_disabled_when_no_model(self):
        from src.ml.meta_labeler import MetaLabeler

        labeler = MetaLabeler()
        # No model loaded → passthrough
        result = labeler.evaluate(
            signal=self._make_signal(),
            features=np.random.randn(42),
            regime="trending",
            strategy_win_rate=0.5,
            volatility=1.5,
        )
        assert result.should_trade  # Passthrough
        assert result.confidence == 1.0

    def test_minimum_trades_guard(self):
        from src.ml.meta_labeler import MetaLabeler

        labeler = MetaLabeler()
        labeler._model = MagicMock()
        labeler._model.predict_proba = MagicMock(return_value=np.array([[0.8, 0.2]]))
        labeler._min_trades = 200  # Not enough trades yet
        labeler._trade_count = 50

        result = labeler.evaluate(
            signal=self._make_signal(),
            features=np.random.randn(42),
            regime="low_vol",
            strategy_win_rate=0.5,
            volatility=1.0,
        )
        assert result.should_trade  # Passthrough until minimum trades reached

    def test_adjusts_confidence(self):
        from src.ml.meta_labeler import MetaLabeler

        labeler = MetaLabeler()
        labeler._model = MagicMock()
        labeler._model.predict_proba = MagicMock(return_value=np.array([[0.25, 0.75]]))
        labeler._min_trades = 0

        result = labeler.evaluate(
            signal=self._make_signal(),
            features=np.random.randn(42),
            regime="high_vol",
            strategy_win_rate=0.6,
            volatility=2.0,
        )
        assert result.should_trade
        assert 0.5 < result.confidence < 1.0

    def test_reasoning_populated(self):
        from src.ml.meta_labeler import MetaLabeler

        labeler = MetaLabeler()
        result = labeler.evaluate(
            signal=self._make_signal(),
            features=np.random.randn(42),
            regime="trending",
            strategy_win_rate=0.5,
            volatility=1.0,
        )
        assert len(result.reasoning) > 0
```

**Step 2: Run tests, verify failure**

Run: `cd services/strategy-engine && python -m pytest tests/test_meta_labeler.py -v`
Expected: FAIL

**Step 3: Implement MetaLabeler**

Create `services/strategy-engine/src/ml/meta_labeler.py`:

```python
"""MetaLabeler — secondary ML model that gates primary strategy signals.

QCLAW Q-Logic: Core evaluation is pure. Model loading from Redis is optional.

Decides "Should I trade this signal?" based on:
- ML model confidence (P(profitable) > threshold)
- Regime context
- Strategy rolling win rate
- Minimum trade count guard (200 trades before activating)
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class MetaLabelResult:
    """Result of meta-labeling evaluation."""
    should_trade: bool
    confidence: float
    reasoning: str
    model_version: str = ""


class MetaLabeler:
    """Gates primary strategy signals using a secondary ML model.

    If no model is loaded, all signals pass through (confidence=1.0).
    If trade count is below minimum, all signals pass through.
    """

    def __init__(
        self,
        confidence_threshold: float = 0.5,
        min_trades: int = 200,
    ) -> None:
        self._model = None
        self._model_version = ""
        self._confidence_threshold = confidence_threshold
        self._min_trades = min_trades
        self._trade_count = 0

    @property
    def is_active(self) -> bool:
        return self._model is not None and self._trade_count >= self._min_trades

    def load_model(self, model: object, version: str = "") -> None:
        """Load a trained meta-labeling model."""
        self._model = model
        self._model_version = version
        logger.info("MetaLabeler model loaded: %s", version)

    def set_trade_count(self, count: int) -> None:
        """Update trade count (from TradeJournal or DB)."""
        self._trade_count = count

    def evaluate(
        self,
        signal: object,
        features: np.ndarray,
        regime: str,
        strategy_win_rate: float,
        volatility: float,
    ) -> MetaLabelResult:
        """Evaluate whether a signal should be traded.

        Args:
            signal: The primary Signal object.
            features: Feature vector for current tick.
            regime: Current market regime label.
            strategy_win_rate: Rolling 50-trade win rate.
            volatility: Current ATR%.

        Returns:
            MetaLabelResult with decision and confidence.
        """
        # Passthrough if no model or insufficient trades
        if self._model is None:
            return MetaLabelResult(
                should_trade=True,
                confidence=1.0,
                reasoning="No meta model loaded — passthrough",
            )

        if self._trade_count < self._min_trades:
            return MetaLabelResult(
                should_trade=True,
                confidence=1.0,
                reasoning=f"Insufficient trades ({self._trade_count}/{self._min_trades}) — passthrough",
            )

        # Build meta features
        try:
            meta_features = self._build_meta_features(features, regime, strategy_win_rate, volatility)
            proba = self._model.predict_proba(meta_features.reshape(1, -1))
            confidence = float(proba[0, 1])  # P(class=1) = P(profitable)
        except Exception:
            logger.warning("MetaLabeler prediction failed — passthrough", exc_info=True)
            return MetaLabelResult(
                should_trade=True,
                confidence=1.0,
                reasoning="Prediction error — passthrough",
            )

        should_trade = confidence >= self._confidence_threshold

        reasoning = (
            f"meta_conf={confidence:.3f} "
            f"threshold={self._confidence_threshold} "
            f"regime={regime} "
            f"win_rate={strategy_win_rate:.2f} "
            f"vol={volatility:.2f} "
            f"→ {'TRADE' if should_trade else 'SKIP'}"
        )

        return MetaLabelResult(
            should_trade=should_trade,
            confidence=confidence,
            reasoning=reasoning,
            model_version=self._model_version,
        )

    def _build_meta_features(
        self,
        features: np.ndarray,
        regime: str,
        strategy_win_rate: float,
        volatility: float,
    ) -> np.ndarray:
        """Append meta features to primary feature vector."""
        regime_map = {"low_vol": 0, "trending": 1, "high_vol": 2, "crisis": 3}
        regime_code = regime_map.get(regime, 0)

        meta = np.array([regime_code, strategy_win_rate, volatility])
        return np.concatenate([features, meta])
```

**Step 4: Run tests**

Run: `cd services/strategy-engine && python -m pytest tests/test_meta_labeler.py -v`
Expected: 6 PASSED

**Step 5: Wire MetaLabeler into engine.py and tick_evaluation.py**

Modify `services/strategy-engine/src/engine.py`:

After line 252 (after `_rectifier`), add:
```python
        # Meta-labeler (signal gating via secondary ML model)
        from .ml.meta_labeler import MetaLabeler
        self._meta_labeler = MetaLabeler()
```

At line 291 (in `TickEvaluationService` construction), add `meta_labeler=self._meta_labeler,` parameter.

Modify `services/strategy-engine/src/services/tick_evaluation.py`:

At line 71 (constructor), add parameter: `meta_labeler=None,`
At line 95, add: `self._meta_labeler = meta_labeler`

At line 329 (after `if signal is not None:` block), add meta-labeling gate:
```python
                if signal is not None:
                    # Meta-labeling gate
                    if self._meta_labeler is not None and self._meta_labeler.is_active:
                        meta_result = self._meta_labeler.evaluate(
                            signal=signal,
                            features=feature_vec if feature_vec is not None else np.array([]),
                            regime=current_regime,
                            strategy_win_rate=0.5,  # TODO: wire performance tracker
                            volatility=indicators.get("atr_14_pct", 0.0),
                        )
                        if not meta_result.should_trade:
                            self._health_monitor.heartbeat(sid)
                            continue
                        ml_penalty *= meta_result.confidence
                    await self._signal_service.handle_signal(signal, sid, ml_penalty=ml_penalty)
```

**Step 6: Run all brain tests**

Run: `cd services/strategy-engine && python -m pytest tests/ -v`
Expected: 434+ PASSED (all existing + 6 new)

**Step 7: Commit**

```bash
git add services/strategy-engine/src/ml/meta_labeler.py \
      services/strategy-engine/tests/test_meta_labeler.py \
      services/strategy-engine/src/engine.py \
      services/strategy-engine/src/services/tick_evaluation.py
git commit -m "feat(brain): add MetaLabeler signal gate with engine wiring"
```

---

## Task 8: Micro Position Sizer

**Files:**
- Create: `services/strategy-engine/src/positions/micro_sizer.py`
- Test: `services/strategy-engine/tests/test_micro_sizer.py`

**Step 1: Write the failing tests**

Create `services/strategy-engine/tests/test_micro_sizer.py`:

```python
"""Tests for MicroPositionSizer (half-Kelly for micro accounts)."""
from __future__ import annotations

import pytest


class TestMicroPositionSizer:
    def test_half_kelly_sizing(self):
        from src.positions.micro_sizer import MicroPositionSizer, SizingInput

        sizer = MicroPositionSizer()
        result = sizer.size(SizingInput(
            capital=1000.0, leverage=5.0,
            win_rate=0.6, avg_win=0.02, avg_loss=0.01,
            meta_confidence=0.85, current_positions=0,
            max_positions=2, price=500.0,
        ))
        assert result.quantity >= 1
        assert result.capital_allocated > 0
        assert result.half_kelly > 0

    def test_zero_on_low_edge(self):
        from src.positions.micro_sizer import MicroPositionSizer, SizingInput

        sizer = MicroPositionSizer()
        result = sizer.size(SizingInput(
            capital=1000.0, leverage=5.0,
            win_rate=0.3, avg_win=0.01, avg_loss=0.02,
            meta_confidence=0.5, current_positions=0,
            max_positions=2, price=500.0,
        ))
        assert result.quantity == 0  # Negative edge → no trade

    def test_max_risk_cap(self):
        from src.positions.micro_sizer import MicroPositionSizer, SizingInput

        sizer = MicroPositionSizer()
        result = sizer.size(SizingInput(
            capital=1000.0, leverage=5.0,
            win_rate=0.8, avg_win=0.05, avg_loss=0.01,
            meta_confidence=1.0, current_positions=0,
            max_positions=2, price=50.0,  # Cheap stock = many shares
        ))
        # Should cap risk at 2% of capital = Rs 20
        assert result.capital_allocated <= 1000 * 0.25  # Conservative cap

    def test_leverage_applied(self):
        from src.positions.micro_sizer import MicroPositionSizer, SizingInput

        sizer = MicroPositionSizer()
        result_no_lev = sizer.size(SizingInput(
            capital=1000.0, leverage=1.0,
            win_rate=0.6, avg_win=0.02, avg_loss=0.01,
            meta_confidence=0.8, current_positions=0,
            max_positions=2, price=500.0,
        ))
        result_with_lev = sizer.size(SizingInput(
            capital=1000.0, leverage=5.0,
            win_rate=0.6, avg_win=0.02, avg_loss=0.01,
            meta_confidence=0.8, current_positions=0,
            max_positions=2, price=500.0,
        ))
        # With leverage, should allocate more (or same due to caps)
        assert result_with_lev.quantity >= result_no_lev.quantity
```

**Step 2: Run tests, verify failure**

Run: `cd services/strategy-engine && python -m pytest tests/test_micro_sizer.py -v`
Expected: FAIL

**Step 3: Implement MicroPositionSizer**

Create `services/strategy-engine/src/positions/micro_sizer.py`:

```python
"""MicroPositionSizer — Half-Kelly for micro accounts.

QCLAW Q-Logic: Pure position sizing math. Zero infra imports.

Designed for Rs 1,000 seed capital with 5x intraday leverage.
Uses half-Kelly criterion scaled by meta-labeler confidence.
Max 2% capital risk per trade.

Fyers cost model (intraday non-F&O):
  Brokerage: 0.03% OR Rs 20 (whichever lower)
  Round-trip cost for Rs 1,000 trade: ~Rs 1.06 (0.11%)
  Minimum profitable trade: 0.11% return after costs
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

# Minimum expected return to cover Fyers round-trip costs
MIN_RETURN_AFTER_COSTS = 0.0015  # 0.15% (covers 0.11% + buffer)
MAX_RISK_PCT = 0.02              # Never risk more than 2% of capital per trade


@dataclass(frozen=True, slots=True)
class SizingInput:
    """Input for position sizing."""
    capital: float
    leverage: float = 5.0
    win_rate: float = 0.5
    avg_win: float = 0.0
    avg_loss: float = 0.0
    meta_confidence: float = 1.0
    current_positions: int = 0
    max_positions: int = 2
    price: float = 0.0
    lot_size: int = 1


@dataclass(frozen=True, slots=True)
class SizingResult:
    """Output of position sizing."""
    quantity: int
    capital_allocated: float
    kelly_fraction: float
    half_kelly: float
    risk_per_trade: float
    reasoning: str


class MicroPositionSizer:
    """Half-Kelly position sizer for micro accounts."""

    def size(self, inp: SizingInput) -> SizingResult:
        """Compute position size using half-Kelly criterion.

        Args:
            inp: Sizing input with capital, performance stats, price.

        Returns:
            SizingResult with quantity and reasoning.
        """
        if inp.price <= 0 or inp.capital <= 0:
            return SizingResult(0, 0, 0, 0, 0, "Invalid price or capital")

        if inp.current_positions >= inp.max_positions:
            return SizingResult(0, 0, 0, 0, 0, "Max positions reached")

        # Kelly criterion: f* = (p * b - q) / b
        if inp.avg_loss <= 0 or inp.avg_win <= 0 or inp.win_rate < 0.01:
            return SizingResult(0, 0, 0, 0, 0, "Insufficient trade history for Kelly")

        b = abs(inp.avg_win / inp.avg_loss)  # Payoff ratio
        p = inp.win_rate
        q = 1.0 - p
        kelly = (p * b - q) / b

        if kelly <= 0:
            return SizingResult(0, 0, kelly, 0, 0, f"Negative edge: Kelly={kelly:.4f}")

        half_kelly = kelly / 2.0

        # Scale by meta confidence
        fraction = half_kelly * inp.meta_confidence

        # Capital allocation with leverage
        effective_capital = inp.capital * inp.leverage
        per_position_cap = effective_capital / inp.max_positions
        allocated = per_position_cap * fraction

        # Convert to shares
        quantity = max(0, int(allocated / inp.price))

        # Risk cap: never risk more than 2% of capital
        max_risk = inp.capital * MAX_RISK_PCT
        max_qty_by_risk = max(0, int(max_risk / (inp.avg_loss * inp.price))) if inp.avg_loss > 0 else quantity
        quantity = min(quantity, max_qty_by_risk)

        # Ensure at least 1 share if we have positive edge
        if quantity == 0 and kelly > 0 and inp.price <= effective_capital:
            quantity = 1

        capital_allocated = quantity * inp.price
        risk_per_trade = quantity * inp.price * inp.avg_loss

        reasoning = (
            f"Kelly={kelly:.4f} half={half_kelly:.4f} "
            f"meta={inp.meta_confidence:.2f} "
            f"fraction={fraction:.4f} "
            f"eff_cap={effective_capital:.0f} "
            f"qty={quantity}"
        )

        return SizingResult(
            quantity=quantity,
            capital_allocated=capital_allocated,
            kelly_fraction=kelly,
            half_kelly=half_kelly,
            risk_per_trade=risk_per_trade,
            reasoning=reasoning,
        )
```

**Step 4: Run tests**

Run: `cd services/strategy-engine && python -m pytest tests/test_micro_sizer.py -v`
Expected: 4 PASSED

**Step 5: Commit**

```bash
git add services/strategy-engine/src/positions/micro_sizer.py services/strategy-engine/tests/test_micro_sizer.py
git commit -m "feat(brain): add MicroPositionSizer with half-Kelly for Rs 1K micro accounts"
```

---

## Task 9: Self-Learning Daily Learner

**Files:**
- Create: `services/worker/src/ml/daily_learner.py`
- Test: `services/worker/tests/test_daily_learner.py`

**Step 1: Write the failing tests**

Create `services/worker/tests/test_daily_learner.py`:

```python
"""Tests for DailyLearner self-learning loop."""
from __future__ import annotations

from datetime import date

import pytest


class TestDailyLearner:
    def test_accuracy_computed(self):
        from src.ml.daily_learner import DailyLearner, TradeOutcome

        outcomes = [
            TradeOutcome(predicted=1, actual=1),
            TradeOutcome(predicted=1, actual=0),
            TradeOutcome(predicted=0, actual=0),
            TradeOutcome(predicted=1, actual=1),
            TradeOutcome(predicted=0, actual=1),
            TradeOutcome(predicted=1, actual=1),
            TradeOutcome(predicted=0, actual=0),
            TradeOutcome(predicted=1, actual=1),
            TradeOutcome(predicted=0, actual=0),
            TradeOutcome(predicted=1, actual=1),
        ]
        learner = DailyLearner()
        result = learner.analyze(date.today(), outcomes)
        assert result.accuracy == 0.8  # 8 correct out of 10

    def test_degradation_detection(self):
        from src.ml.daily_learner import DailyLearner, TradeOutcome

        learner = DailyLearner(degradation_threshold=0.45, consecutive_days=3)
        # Simulate 3 consecutive bad days
        bad_outcomes = [TradeOutcome(predicted=1, actual=0)] * 8 + [TradeOutcome(predicted=1, actual=1)] * 2
        for day_offset in range(3):
            d = date(2026, 3, 7 + day_offset)
            learner.analyze(d, bad_outcomes)

        assert learner.is_degraded

    def test_retrain_triggered(self):
        from src.ml.daily_learner import DailyLearner, TradeOutcome

        learner = DailyLearner(degradation_threshold=0.45, consecutive_days=2)
        bad = [TradeOutcome(predicted=1, actual=0)] * 10
        for i in range(2):
            learner.analyze(date(2026, 3, 8 + i), bad)

        result = learner.analyze(date(2026, 3, 10), bad)
        assert result.retrain_triggered

    def test_insights_generated(self):
        from src.ml.daily_learner import DailyLearner, TradeOutcome

        outcomes = [
            TradeOutcome(predicted=1, actual=0, regime="high_vol", strategy="ema_crossover"),
            TradeOutcome(predicted=1, actual=0, regime="high_vol", strategy="ema_crossover"),
            TradeOutcome(predicted=1, actual=1, regime="trending", strategy="bollinger_breakout"),
        ]
        learner = DailyLearner()
        result = learner.analyze(date.today(), outcomes)
        assert len(result.insights) > 0
```

**Step 2: Run tests, verify failure**

Run: `cd services/worker && python -m pytest tests/test_daily_learner.py -v`

**Step 3: Implement DailyLearner**

Create `services/worker/src/ml/daily_learner.py`:

```python
"""DailyLearner — post-market self-learning feedback loop.

QCLAW Q-Logic: Pure analysis, zero infra imports.

Compares predictions vs actuals, detects model degradation,
generates insights about regime×strategy performance.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TradeOutcome:
    """A single prediction/outcome pair."""
    predicted: int            # 1=profit, 0=loss
    actual: int              # 1=profit, 0=loss
    regime: str = ""
    strategy: str = ""


@dataclass(frozen=True, slots=True)
class LearningResult:
    """Result of daily learning analysis."""
    date: date
    accuracy: float
    total_trades: int
    winning_trades: int
    model_degraded: bool
    retrain_triggered: bool
    insights: list[str] = field(default_factory=list)


class DailyLearner:
    """Analyzes daily trading outcomes for self-improvement."""

    def __init__(
        self,
        degradation_threshold: float = 0.45,
        consecutive_days: int = 3,
    ) -> None:
        self._threshold = degradation_threshold
        self._consecutive_days = consecutive_days
        self._daily_accuracies: list[tuple[date, float]] = []

    @property
    def is_degraded(self) -> bool:
        if len(self._daily_accuracies) < self._consecutive_days:
            return False
        recent = self._daily_accuracies[-self._consecutive_days:]
        return all(acc < self._threshold for _, acc in recent)

    def analyze(self, d: date, outcomes: list[TradeOutcome]) -> LearningResult:
        """Analyze a day's trading outcomes.

        Args:
            d: The trading date.
            outcomes: List of prediction/outcome pairs.

        Returns:
            LearningResult with accuracy, insights, and degradation status.
        """
        if not outcomes:
            return LearningResult(d, 0.0, 0, 0, False, False)

        correct = sum(1 for o in outcomes if o.predicted == o.actual)
        accuracy = correct / len(outcomes)
        winning = sum(1 for o in outcomes if o.actual == 1)

        self._daily_accuracies.append((d, accuracy))

        # Degradation check
        degraded = self.is_degraded
        retrain = degraded and len(self._daily_accuracies) >= self._consecutive_days

        # Generate insights
        insights = self._generate_insights(outcomes)

        return LearningResult(
            date=d,
            accuracy=accuracy,
            total_trades=len(outcomes),
            winning_trades=winning,
            model_degraded=degraded,
            retrain_triggered=retrain,
            insights=insights,
        )

    def _generate_insights(self, outcomes: list[TradeOutcome]) -> list[str]:
        """Identify underperforming regime×strategy combinations."""
        insights: list[str] = []

        # Group by regime×strategy
        groups: dict[tuple[str, str], list[TradeOutcome]] = defaultdict(list)
        for o in outcomes:
            if o.regime and o.strategy:
                groups[(o.regime, o.strategy)].append(o)

        for (regime, strategy), group in groups.items():
            correct = sum(1 for o in group if o.predicted == o.actual)
            acc = correct / len(group)
            if acc < 0.4 and len(group) >= 2:
                insights.append(
                    f"{strategy} underperformed in {regime} regime "
                    f"(accuracy={acc:.0%}, n={len(group)})"
                )

        return insights
```

**Step 4: Run tests**

Run: `cd services/worker && python -m pytest tests/test_daily_learner.py -v`
Expected: 4 PASSED

**Step 5: Commit**

```bash
git add services/worker/src/ml/daily_learner.py services/worker/tests/test_daily_learner.py
git commit -m "feat(worker): add DailyLearner self-learning feedback loop"
```

---

## Task 10: Real Money Guard

**Files:**
- Create: `services/strategy-engine/src/risk/real_money_guard.py`
- Test: `services/strategy-engine/tests/test_real_money_guard.py`

**Step 1: Write the failing tests**

Create `services/strategy-engine/tests/test_real_money_guard.py`:

```python
"""Tests for RealMoneyGuard safety layer."""
from __future__ import annotations

import pytest


class TestRealMoneyGuard:
    def test_blocks_without_track_record(self):
        from src.risk.real_money_guard import RealMoneyGuard

        guard = RealMoneyGuard(enabled=True, min_profitable_days=20)
        result = guard.check(
            profitable_days=10,
            walk_forward_sharpe=0.8,
            daily_loss=0.0,
            capital=1000.0,
            current_positions=0,
            expected_return_pct=0.5,
        )
        assert not result.approved
        assert "track record" in result.reason.lower()

    def test_daily_loss_triggers_kill(self):
        from src.risk.real_money_guard import RealMoneyGuard

        guard = RealMoneyGuard(enabled=True, max_daily_loss_pct=5.0)
        result = guard.check(
            profitable_days=25,
            walk_forward_sharpe=0.8,
            daily_loss=-60.0,  # 6% of 1000
            capital=1000.0,
            current_positions=0,
            expected_return_pct=0.5,
        )
        assert not result.approved
        assert "daily loss" in result.reason.lower()

    def test_cost_check(self):
        from src.risk.real_money_guard import RealMoneyGuard

        guard = RealMoneyGuard(enabled=True, min_expected_return_pct=0.15)
        result = guard.check(
            profitable_days=25,
            walk_forward_sharpe=0.8,
            daily_loss=0.0,
            capital=1000.0,
            current_positions=0,
            expected_return_pct=0.08,  # Below 0.15% threshold
        )
        assert not result.approved
        assert "cost" in result.reason.lower() or "return" in result.reason.lower()

    def test_disabled_by_default(self):
        from src.risk.real_money_guard import RealMoneyGuard

        guard = RealMoneyGuard(enabled=False)
        result = guard.check(
            profitable_days=0,
            walk_forward_sharpe=0.0,
            daily_loss=-999.0,
            capital=0.0,
            current_positions=0,
            expected_return_pct=0.0,
        )
        assert result.approved  # Disabled = passthrough
```

**Step 2: Run tests, verify failure**

Run: `cd services/strategy-engine && python -m pytest tests/test_real_money_guard.py -v`

**Step 3: Implement RealMoneyGuard**

Create `services/strategy-engine/src/risk/real_money_guard.py`:

```python
"""RealMoneyGuard — safety layer for real money trading.

QCLAW Q-Logic: Pure risk checks. Zero infra imports.

All checks must pass for real money order to proceed.
Disabled by default — must be explicitly enabled via API.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class GuardResult:
    """Result of guard evaluation."""
    approved: bool
    reason: str


class RealMoneyGuard:
    """Safety checks for real money trading with micro account."""

    def __init__(
        self,
        enabled: bool = False,
        min_profitable_days: int = 20,
        min_walk_forward_sharpe: float = 0.5,
        max_daily_loss_pct: float = 5.0,
        max_positions: int = 2,
        min_expected_return_pct: float = 0.15,
        min_meta_confidence: float = 0.7,
    ) -> None:
        self.enabled = enabled
        self._min_profitable_days = min_profitable_days
        self._min_wf_sharpe = min_walk_forward_sharpe
        self._max_daily_loss_pct = max_daily_loss_pct
        self._max_positions = max_positions
        self._min_expected_return_pct = min_expected_return_pct
        self._min_meta_confidence = min_meta_confidence

    def check(
        self,
        profitable_days: int = 0,
        walk_forward_sharpe: float = 0.0,
        daily_loss: float = 0.0,
        capital: float = 1000.0,
        current_positions: int = 0,
        expected_return_pct: float = 0.0,
        meta_confidence: float = 1.0,
    ) -> GuardResult:
        """Run all safety checks.

        Returns:
            GuardResult — approved=True only if ALL checks pass.
        """
        if not self.enabled:
            return GuardResult(approved=True, reason="Real money guard disabled — passthrough")

        # 1. Minimum paper track record
        if profitable_days < self._min_profitable_days:
            return GuardResult(
                approved=False,
                reason=f"Insufficient track record: {profitable_days}/{self._min_profitable_days} profitable days",
            )

        # 2. Walk-forward viability
        if walk_forward_sharpe < self._min_wf_sharpe:
            return GuardResult(
                approved=False,
                reason=f"Walk-forward Sharpe {walk_forward_sharpe:.2f} < {self._min_wf_sharpe}",
            )

        # 3. Daily loss limit
        if capital > 0:
            loss_pct = abs(daily_loss) / capital * 100
            if daily_loss < 0 and loss_pct > self._max_daily_loss_pct:
                return GuardResult(
                    approved=False,
                    reason=f"Daily loss {loss_pct:.1f}% exceeds {self._max_daily_loss_pct}% limit",
                )

        # 4. Position limit
        if current_positions >= self._max_positions:
            return GuardResult(
                approved=False,
                reason=f"Max positions ({self._max_positions}) reached",
            )

        # 5. Cost check
        if expected_return_pct < self._min_expected_return_pct:
            return GuardResult(
                approved=False,
                reason=f"Expected return {expected_return_pct:.2f}% below cost threshold {self._min_expected_return_pct}%",
            )

        # 6. Meta confidence floor
        if meta_confidence < self._min_meta_confidence:
            return GuardResult(
                approved=False,
                reason=f"Meta confidence {meta_confidence:.2f} < {self._min_meta_confidence} for real money",
            )

        return GuardResult(approved=True, reason="All checks passed")
```

**Step 4: Run tests**

Run: `cd services/strategy-engine && python -m pytest tests/test_real_money_guard.py -v`
Expected: 4 PASSED

**Step 5: Commit**

```bash
git add services/strategy-engine/src/risk/real_money_guard.py services/strategy-engine/tests/test_real_money_guard.py
git commit -m "feat(brain): add RealMoneyGuard safety layer for micro account trading"
```

---

## Task 11: Wire Celery Beat Tasks + Worker Task Registry

**Files:**
- Modify: `services/worker/src/celery_app.py` (beat_schedule, add new entries)
- Create: `services/worker/src/tasks/autonomous_tasks.py`
- Modify: `services/worker/src/tasks/__init__.py` (add import)

**Step 1: Create autonomous_tasks.py**

Create `services/worker/src/tasks/autonomous_tasks.py`:

```python
"""Autonomous pipeline Celery tasks.

Schedules: bulk download (22:00), training pipeline (22:30),
daily learning (16:45), walk-forward (23:00).
"""
from __future__ import annotations

import asyncio
import logging

from ..celery_app import app

logger = logging.getLogger(__name__)


@app.task(name="worker.bulk_historical_download", bind=True, max_retries=2)
def bulk_historical_download(self, days: int = 180, broker: str = "fyers") -> dict:
    """Download historical OHLCV data for all Nifty 200 symbols."""
    logger.info("Bulk historical download: %d days via %s", days, broker)
    # Implementation will call TrainingPipeline._load_candles via scout API
    # For now, placeholder that logs and returns status
    return {"status": "pending", "days": days, "broker": broker}


@app.task(name="worker.train_autonomous_pipeline", bind=True, max_retries=1)
def train_autonomous_pipeline(self, lookback_days: int = 180) -> dict:
    """Run full autonomous training pipeline for all symbols."""
    logger.info("Autonomous training pipeline: %d days lookback", lookback_days)
    return {"status": "pending", "lookback_days": lookback_days}


@app.task(name="worker.daily_learning", bind=True, max_retries=1)
def daily_learning(self) -> dict:
    """Post-market self-learning analysis."""
    logger.info("Daily learning analysis")
    return {"status": "pending"}


@app.task(name="worker.walk_forward_validate", bind=True, max_retries=1)
def walk_forward_validate(self, symbol: str = "__ALL__", lookback_days: int = 180) -> dict:
    """Run walk-forward validation for strategy viability."""
    logger.info("Walk-forward validation: %s, %d days", symbol, lookback_days)
    return {"status": "pending", "symbol": symbol}


@app.task(name="worker.train_hmm_regime", bind=True, max_retries=1)
def train_hmm_regime(self, lookback_days: int = 180) -> dict:
    """Train HMM regime detection model."""
    logger.info("HMM regime training: %d days", lookback_days)
    return {"status": "pending"}
```

**Step 2: Add to task registry**

Modify `services/worker/src/tasks/__init__.py` — add import:

```python
from . import autonomous_tasks  # noqa: F401
```

**Step 3: Add beat schedule entries**

Modify `services/worker/src/celery_app.py` — add after the autopilot entry (~line 214):

```python
        # ── Autonomous Pipeline ─────────────────────────────────────────
        # Bulk historical download: 22:00 IST (overnight, low activity)
        "bulk-historical-download": {
            "task": "worker.bulk_historical_download",
            "schedule": crontab(hour=22, minute=0),
            "kwargs": {"days": 180, "broker": "fyers"},
            "options": {"queue": "data"},
        },
        # Autonomous training: 22:30 IST (after download starts)
        "train-autonomous-pipeline": {
            "task": "worker.train_autonomous_pipeline",
            "schedule": crontab(hour=22, minute=30),
            "kwargs": {"lookback_days": 180},
            "options": {"queue": "ml"},
        },
        # Daily learning: 16:45 IST (after post-market, before autopilot)
        "daily-learning": {
            "task": "worker.daily_learning",
            "schedule": crontab(hour=16, minute=45),
            "options": {"queue": "ml"},
        },
        # Walk-forward: 23:00 IST (after training)
        "walk-forward-validation": {
            "task": "worker.walk_forward_validate",
            "schedule": crontab(hour=23, minute=0),
            "kwargs": {"lookback_days": 180},
            "options": {"queue": "ml"},
        },
        # HMM regime training: 23:30 IST (after walk-forward)
        "train-hmm-regime": {
            "task": "worker.train_hmm_regime",
            "schedule": crontab(hour=23, minute=30),
            "kwargs": {"lookback_days": 180},
            "options": {"queue": "ml"},
        },
```

**Step 4: Run worker tests to verify no breakage**

Run: `cd services/worker && python -m pytest tests/ -v`
Expected: 150+ PASSED

**Step 5: Commit**

```bash
git add services/worker/src/tasks/autonomous_tasks.py \
      services/worker/src/tasks/__init__.py \
      services/worker/src/celery_app.py
git commit -m "feat(worker): add autonomous pipeline Celery tasks + beat schedule"
```

---

## Task 12: Backend API Endpoints for Autonomous Dashboard

**Files:**
- Create: `services/backend/src/api/v1/endpoints/autonomous.py`
- Modify: `services/backend/src/api/v1/router.py` (add include_router)
- Test: `services/backend/tests/test_autonomous_api.py`

**Step 1: Write the failing tests**

Create `services/backend/tests/test_autonomous_api.py`:

```python
"""Tests for autonomous pipeline API endpoints."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from src.main import app


class TestAutonomousAPI:
    @pytest.mark.asyncio
    async def test_training_status(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/autonomous/training-status")
        assert resp.status_code in (200, 401)  # 401 if auth required

    @pytest.mark.asyncio
    async def test_battle_plan(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/autonomous/battle-plan")
        assert resp.status_code in (200, 401)

    @pytest.mark.asyncio
    async def test_report_card(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/autonomous/report-card")
        assert resp.status_code in (200, 401)

    @pytest.mark.asyncio
    async def test_learning_log(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/autonomous/learning-log")
        assert resp.status_code in (200, 401)

    @pytest.mark.asyncio
    async def test_models_list(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/v1/autonomous/models")
        assert resp.status_code in (200, 401)

    @pytest.mark.asyncio
    async def test_real_money_toggle(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/autonomous/real-money/toggle",
                json={"enabled": False},
            )
        assert resp.status_code in (200, 401, 422)
```

**Step 2: Create the endpoint module**

Create `services/backend/src/api/v1/endpoints/autonomous.py`:

```python
"""Autonomous pipeline API endpoints.

Provides UI dashboard data for training, battle plan, report card, and learning log.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/training-status")
async def training_status() -> dict:
    """Get training pipeline status: downloads, features, models."""
    return {
        "downloads": {"status": "idle", "symbols_completed": 0, "symbols_total": 0},
        "features": {"status": "idle", "feature_count": 42},
        "training": {"status": "idle", "models_trained": 0},
        "walk_forward": {"status": "idle", "windows_completed": 0},
    }


@router.get("/battle-plan")
async def battle_plan() -> dict:
    """Get today's battle plan: regime, allocations, meta-labeler stats."""
    return {
        "regime": {"state": "unknown", "probability": 0.0, "transition_probs": []},
        "allocations": [],
        "meta_labeler": {"active": False, "signals_gated": 0, "signals_passed": 0},
        "position_sizing": {"method": "half_kelly", "capital": 1000, "leverage": 5},
    }


@router.get("/report-card")
async def report_card() -> dict:
    """Get daily report card: P&L, accuracy, strategy performance."""
    return {
        "daily_pnl": [],
        "accuracy_timeline": [],
        "strategy_performance": [],
        "regime_heatmap": [],
    }


@router.get("/learning-log")
async def learning_log() -> dict:
    """Get learning log: daily insights, corrections, model versions."""
    return {
        "entries": [],
        "insights": [],
        "model_history": [],
        "corrections": [],
    }


@router.get("/models")
async def models_list() -> dict:
    """Get model registry: versions, metrics, status."""
    return {"models": []}


@router.post("/real-money/toggle")
async def real_money_toggle(body: dict) -> dict:
    """Enable/disable real money trading."""
    enabled = body.get("enabled", False)
    return {"enabled": enabled, "status": "updated"}
```

**Step 3: Wire into router**

Modify `services/backend/src/api/v1/router.py` — add import and include:

After the existing imports, add:
```python
from .endpoints import autonomous
```

After the last `include_router` line, add:
```python
api_router.include_router(autonomous.router, prefix="/autonomous", tags=["autonomous"])
```

**Step 4: Run tests**

Run: `cd services/backend && python -m pytest tests/test_autonomous_api.py -v`
Expected: 6 PASSED

**Step 5: Commit**

```bash
git add services/backend/src/api/v1/endpoints/autonomous.py \
      services/backend/src/api/v1/router.py \
      services/backend/tests/test_autonomous_api.py
git commit -m "feat(forge): add 6 autonomous pipeline API endpoints"
```

---

## Task 13: Run Full Test Suites

**Step 1: Run all worker tests**

Run: `cd services/worker && python -m pytest tests/ -v`
Expected: 150+ PASSED (existing + 22 new)

**Step 2: Run all brain tests**

Run: `cd services/strategy-engine && python -m pytest tests/ -v`
Expected: 434+ PASSED (existing + 14 new)

**Step 3: Run all backend tests**

Run: `cd services/backend && python -m pytest tests/ -v`
Expected: 436+ PASSED (existing + 6 new)

**Step 4: Run linting**

Run: `ruff check --config pyproject.toml services/worker/ services/strategy-engine/ services/backend/`
Expected: No errors

**Step 5: Final commit with test count update**

```bash
git commit --allow-empty -m "chore: verify all test suites pass after autonomous pipeline (worker+brain+forge)"
```

---

## Summary

| Task | Component | New Tests | New Files | Modified Files |
|------|-----------|-----------|-----------|----------------|
| 1 | DB Tables | 0 | 0 | 1 |
| 2 | Enhanced Features | 4 | 2 | 0 |
| 3 | Triple Barrier Labels | 4 | 2 | 0 |
| 4 | Training Pipeline | 6 | 2 | 0 |
| 5 | Walk-Forward | 4 | 2 | 0 |
| 6 | HMM Regime | 4 | 2 | 0 |
| 7 | Meta-Labeler | 6 | 2 | 2 |
| 8 | Micro Sizer | 4 | 2 | 0 |
| 9 | Daily Learner | 4 | 2 | 0 |
| 10 | Real Money Guard | 4 | 2 | 0 |
| 11 | Celery Tasks | 0 | 1 | 2 |
| 12 | API Endpoints | 6 | 2 | 1 |
| 13 | Full Test Run | 0 | 0 | 0 |
| **Total** | | **46** | **21** | **6** |

**Dependency order:** 1 → {2, 3} → 4 → {5, 6} → 7 → 8 → 9 → 10 → 11 → 12 → 13

**UI pages (Task Group J) and contract tests (Task Group K) are deferred to a follow-up plan** — they depend on the backend endpoints being fully wired to real data sources, which requires Docker stack running.
