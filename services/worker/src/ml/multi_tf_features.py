"""Multi-timeframe feature computation for ML training.

Computes 40 features from 4 higher timeframes (5m, 15m, 1h, daily).
Each timeframe contributes 10 features: RSI, MACD hist, ATR%, EMA spread,
BB position, volume ratio, momentum, ROC, OBV slope, high-low range.

Provides:
- ``compute()``  — single snapshot (40,) for live inference
- ``compute_aligned()`` — (N, 40) matrix for training, temporally aligned
  via ``pd.merge_asof`` to prevent lookahead bias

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
        ohlcv_5m: pd.DataFrame | None = None,
        ohlcv_15m: pd.DataFrame | None = None,
        ohlcv_1h: pd.DataFrame | None = None,
        ohlcv_daily: pd.DataFrame | None = None,
    ) -> np.ndarray:
        """Compute 40 multi-TF features (single snapshot). Returns (40,) array."""
        tf_data = {
            "5m": ohlcv_5m,
            "15m": ohlcv_15m,
            "1h": ohlcv_1h,
            "daily": ohlcv_daily,
        }
        features: list[float] = []
        for tf in _TIMEFRAMES:
            df = tf_data.get(tf)
            if df is None or len(df) < _MIN_CANDLES.get(tf, 5):
                features.extend([np.nan] * len(_INDICATORS))
                continue
            features.extend(self._compute_tf_features(df))
        return np.array(features, dtype=np.float64)

    def compute_aligned(
        self,
        timestamps_1m: np.ndarray,
        ohlcv_5m: pd.DataFrame | None = None,
        ohlcv_15m: pd.DataFrame | None = None,
        ohlcv_1h: pd.DataFrame | None = None,
        ohlcv_daily: pd.DataFrame | None = None,
    ) -> np.ndarray:
        """Compute (N, 40) matrix — each row aligned to its own point-in-time.

        Uses pd.merge_asof(direction="backward") to find the last completed
        higher-TF candle <= each 1m timestamp. This prevents lookahead bias
        (unlike np.tile which gives every row the same latest snapshot).
        """
        n = len(timestamps_1m)
        tf_data = {"5m": ohlcv_5m, "15m": ohlcv_15m, "1h": ohlcv_1h, "daily": ohlcv_daily}

        # Build a 1m reference DataFrame — strip timezone for merge_asof compat
        ref = pd.DataFrame({"timestamp": timestamps_1m})
        ref["timestamp"] = pd.to_datetime(ref["timestamp"], utc=True).dt.tz_localize(None)

        all_features = np.full((n, 40), np.nan, dtype=np.float64)
        col_offset = 0

        for tf in _TIMEFRAMES:
            df = tf_data.get(tf)
            if df is None or len(df) < _MIN_CANDLES.get(tf, 5):
                col_offset += len(_INDICATORS)
                continue

            # Ensure timestamp column is datetime — strip tz for merge_asof compat
            df = df.copy()
            df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True).dt.tz_localize(None)
            df = df.sort_values("timestamp")

            # Compute 10 features for every row of the higher-TF DataFrame
            tf_features = np.array([
                self._compute_tf_features(df.iloc[: i + 1])
                for i in range(len(df))
            ])  # (M, 10)

            # Add feature columns to the higher-TF DataFrame
            feat_cols = [f"feat_{j}" for j in range(len(_INDICATORS))]
            tf_with_feats = df[["timestamp"]].copy()
            for j, col_name in enumerate(feat_cols):
                tf_with_feats[col_name] = tf_features[:, j]

            # merge_asof: for each 1m timestamp, find last higher-TF candle <= it
            merged = pd.merge_asof(
                ref, tf_with_feats,
                on="timestamp", direction="backward",
            )

            for j, col_name in enumerate(feat_cols):
                all_features[:, col_offset + j] = merged[col_name].values

            col_offset += len(_INDICATORS)

        return all_features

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
        tr = np.maximum(
            high[1:] - low[1:],
            np.maximum(np.abs(high[1:] - close[:-1]), np.abs(low[1:] - close[:-1])),
        )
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
