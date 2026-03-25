"""Offline feature computation using chetak-features.

Reads historical data from TimescaleDB and computes features
for model training. Uses the same FeatureComputer as online inference
to guarantee parity.

The IndicatorComputer bridges the gap between raw OHLCV candles and
the indicator dicts expected by FeatureComputer. It computes technical
indicators (RSI, MACD, EMAs, etc.) from price/volume history using
numpy, then passes those indicator dicts to FeatureComputer.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np
import pandas as pd

from chetak_features.compute import FeatureComputer
from chetak_features.registry import CORE_FEATURES

logger = logging.getLogger(__name__)


class IndicatorComputer:
    """Compute technical indicators from OHLCV candle history.

    All methods operate on numpy arrays and return arrays of the same
    length as the input.  Early entries that lack sufficient lookback
    are set to NaN.
    """

    def compute_all(self, candles: list[dict[str, Any]]) -> list[dict[str, float]]:
        """Return indicator dicts (same length as *candles*).

        Early entries where lookback is insufficient will contain NaN
        for the affected indicators.
        """
        n = len(candles)
        if n == 0:
            return []

        closes = np.array([c["close"] for c in candles], dtype=np.float64)
        highs = np.array([c["high"] for c in candles], dtype=np.float64)
        lows = np.array([c["low"] for c in candles], dtype=np.float64)
        volumes = np.array([c["volume"] for c in candles], dtype=np.float64)

        rsi = self._rsi(closes, 14)
        macd_line, macd_sig, macd_hist = self._macd(closes)
        ema_9 = self._ema(closes, 9)
        ema_21 = self._ema(closes, 21)
        sma_20 = self._sma(closes, 20)
        sma_50 = self._sma(closes, 50)
        bb_pos = self._bb_position(closes, 20, 2.0)
        atr_pct = self._atr_pct(highs, lows, closes, 14)
        vol_ratio = self._volume_ratio(volumes, 20)

        result: list[dict[str, float]] = []
        for i in range(n):
            price = closes[i]
            safe = price > 0.0
            result.append({
                "rsi_14": float(rsi[i]),
                "macd": float(macd_line[i]),
                "macd_signal": float(macd_sig[i]),
                "macd_histogram": float(macd_hist[i]),
                "ema_9_ratio": float(ema_9[i] / price) if safe else float("nan"),
                "ema_21_ratio": float(ema_21[i] / price) if safe else float("nan"),
                "sma_20_ratio": float(sma_20[i] / price) if safe else float("nan"),
                "sma_50_ratio": float(sma_50[i] / price) if safe else float("nan"),
                "bb_position": float(bb_pos[i]),
                "atr_14_pct": float(atr_pct[i]),
                "volume_ratio": float(vol_ratio[i]),
            })
        return result

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _ema(data: np.ndarray, period: int) -> np.ndarray:
        """Exponential moving average."""
        out = np.full_like(data, np.nan)
        if len(data) < period:
            return out
        # Seed with SMA of the first *period* values
        out[period - 1] = np.mean(data[:period])
        k = 2.0 / (period + 1)
        for i in range(period, len(data)):
            out[i] = data[i] * k + out[i - 1] * (1.0 - k)
        return out

    @staticmethod
    def _sma(data: np.ndarray, period: int) -> np.ndarray:
        """Simple moving average using a cumulative-sum trick."""
        out = np.full_like(data, np.nan)
        if len(data) < period:
            return out
        cs = np.cumsum(data)
        out[period - 1] = cs[period - 1] / period
        out[period:] = (cs[period:] - cs[:-period]) / period
        return out

    @staticmethod
    def _rsi(closes: np.ndarray, period: int) -> np.ndarray:
        """RSI using Wilder's smoothing (NOT Cutler's)."""
        out = np.full_like(closes, np.nan)
        n = len(closes)
        if n < period + 1:
            return out

        deltas = np.diff(closes)
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)

        # Seed: simple average of first *period* changes
        avg_gain = np.mean(gains[:period])
        avg_loss = np.mean(losses[:period])

        if avg_loss == 0.0:
            out[period] = 100.0
        else:
            rs = avg_gain / avg_loss
            out[period] = 100.0 - 100.0 / (1.0 + rs)

        # Wilder's smoothing for the rest
        for i in range(period, len(deltas)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
            if avg_loss == 0.0:
                out[i + 1] = 100.0
            else:
                rs = avg_gain / avg_loss
                out[i + 1] = 100.0 - 100.0 / (1.0 + rs)
        return out

    def _macd(
        self, closes: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """MACD line, signal line, and histogram."""
        ema12 = self._ema(closes, 12)
        ema26 = self._ema(closes, 26)
        macd_line = ema12 - ema26  # NaN where either EMA is NaN

        # Signal = EMA(9) of MACD line.  We need to handle the leading NaNs.
        signal = np.full_like(closes, np.nan)
        histogram = np.full_like(closes, np.nan)

        # The MACD line becomes valid at index 25 (0-based, after 26-period EMA seeds).
        # Find the first non-NaN index in macd_line.
        valid_mask = ~np.isnan(macd_line)
        valid_idx = np.where(valid_mask)[0]
        if len(valid_idx) < 9:
            return macd_line, signal, histogram

        start = int(valid_idx[0])
        macd_valid = macd_line[start:]

        # Compute EMA(9) of the valid MACD segment
        sig_period = 9
        sig_segment = np.full_like(macd_valid, np.nan)
        sig_segment[sig_period - 1] = np.mean(macd_valid[:sig_period])
        k = 2.0 / (sig_period + 1)
        for i in range(sig_period, len(macd_valid)):
            sig_segment[i] = macd_valid[i] * k + sig_segment[i - 1] * (1.0 - k)

        signal[start:] = sig_segment
        histogram = macd_line - signal  # NaN propagates correctly
        return macd_line, signal, histogram

    def _bb_position(
        self, closes: np.ndarray, period: int, num_std: float
    ) -> np.ndarray:
        """Bollinger Band position: (price - lower) / (upper - lower)."""
        out = np.full_like(closes, np.nan)
        n = len(closes)
        if n < period:
            return out
        sma = self._sma(closes, period)
        # Rolling std using cumulative sums of squares
        for i in range(period - 1, n):
            window = closes[i - period + 1 : i + 1]
            std = float(np.std(window, ddof=0))
            upper = sma[i] + num_std * std
            lower = sma[i] - num_std * std
            band_width = upper - lower
            if band_width > 0.0:
                out[i] = (closes[i] - lower) / band_width
            else:
                out[i] = 0.5  # flat bands -- price is at midpoint
        return out

    def _atr_pct(
        self,
        highs: np.ndarray,
        lows: np.ndarray,
        closes: np.ndarray,
        period: int,
    ) -> np.ndarray:
        """ATR(period) / price * 100."""
        out = np.full_like(closes, np.nan)
        n = len(closes)
        if n < period + 1:
            return out

        # True Range series (starts at index 1)
        tr = np.empty(n, dtype=np.float64)
        tr[0] = highs[0] - lows[0]
        for i in range(1, n):
            hl = highs[i] - lows[i]
            hc = abs(highs[i] - closes[i - 1])
            lc = abs(lows[i] - closes[i - 1])
            tr[i] = max(hl, hc, lc)

        # Wilder's smoothing for ATR (same as RSI smoothing)
        atr_val = np.mean(tr[1 : period + 1])
        if closes[period] > 0.0:
            out[period] = atr_val / closes[period] * 100.0

        for i in range(period + 1, n):
            atr_val = (atr_val * (period - 1) + tr[i]) / period
            if closes[i] > 0.0:
                out[i] = atr_val / closes[i] * 100.0
        return out

    def _volume_ratio(
        self, volumes: np.ndarray, period: int
    ) -> np.ndarray:
        """Volume / SMA(volume, period)."""
        out = np.full_like(volumes, np.nan)
        sma = self._sma(volumes, period)
        valid = sma > 0.0
        out[valid] = volumes[valid] / sma[valid]
        return out


TSFRESH_FINANCIAL_PARAMS: dict[str, Any] = {
    "autocorrelation": [{"lag": i} for i in range(1, 11)],
    "partial_autocorrelation": [{"lag": i} for i in range(1, 6)],
    "sample_entropy": None,
    "c3": [{"lag": 1}, {"lag": 2}, {"lag": 3}],
    "number_peaks": [{"n": 3}, {"n": 5}, {"n": 10}],
    "skewness": None,
    "kurtosis": None,
    "longest_strike_above_mean": None,
    "longest_strike_below_mean": None,
    "agg_autocorrelation": [
        {"f_agg": "mean", "maxlag": 10},
        {"f_agg": "var", "maxlag": 10},
    ],
    "change_quantiles": [
        {"ql": 0.1, "qh": 0.9, "isabs": True, "f_agg": "mean"},
    ],
    "approximate_entropy": [{"m": 2, "r": 0.1}],
}


def compute_tsfresh_features(ohlcv_df: pd.DataFrame) -> pd.DataFrame:
    """Extract tsfresh features from close+volume series.

    Uses curated financial feature subset (~50 features).
    Falls back to empty DataFrame if tsfresh unavailable.
    """
    try:
        from tsfresh import extract_features
    except ImportError:
        logger.warning("tsfresh not installed, skipping temporal features")
        return pd.DataFrame()

    # tsfresh expects long-format with id, time, value columns
    df = ohlcv_df[["symbol", "timestamp", "close", "volume"]].copy()
    df = df.melt(
        id_vars=["symbol", "timestamp"],
        value_vars=["close", "volume"],
        var_name="kind",
        value_name="value",
    )

    try:
        features = extract_features(
            df,
            column_id="symbol",
            column_sort="timestamp",
            column_kind="kind",
            column_value="value",
            default_fc_parameters=TSFRESH_FINANCIAL_PARAMS,
            n_jobs=1,
            disable_progressbar=True,
        )
        return features.fillna(0.0)
    except Exception:
        logger.exception("tsfresh extraction failed")
        return pd.DataFrame()


class OfflineFeatureEngineer:
    """Compute features from historical candle data for training."""

    def __init__(self, use_tsfresh: bool = False) -> None:
        self._computer = FeatureComputer()
        self._indicator_computer = IndicatorComputer()
        self._use_tsfresh = use_tsfresh
        self._last_tsfresh_count = 0
        if use_tsfresh:
            try:
                import tsfresh  # noqa: F401
            except ImportError:
                self._use_tsfresh = False

    def compute_from_candles(
        self, candles: list[dict[str, Any]]
    ) -> tuple[np.ndarray | None, list[int]]:
        """Compute feature matrix from a list of OHLCV candle dicts.

        Each candle needs only: open, high, low, close, volume, symbol, timestamp.
        Technical indicators are computed internally from the OHLCV history
        and then passed to FeatureComputer.  When ``use_tsfresh=True``, tsfresh
        temporal features are horizontally concatenated to the indicator features.

        Returns:
            (feature_matrix, valid_indices) where:
            - feature_matrix: (N, F) numpy array (N=valid candles, F=features)
            - valid_indices: list of candle indices that produced valid features,
              so callers can align other arrays (e.g. close prices) correctly.
        """
        if not candles:
            return None, []

        # Step 1: compute indicator dicts from raw OHLCV
        indicator_rows = self._indicator_computer.compute_all(candles)

        # Step 2: feed indicator dicts into FeatureComputer
        features: list[np.ndarray] = []
        valid_indices: list[int] = []
        for idx, (indicators, candle) in enumerate(
            zip(indicator_rows, candles, strict=False)
        ):
            vec = self._computer.compute(
                indicators=indicators,
                price=candle.get("close", 0.0),
            )
            if vec is not None:
                # Skip rows where ALL indicator values are NaN
                if not np.all(np.isnan(vec)):
                    features.append(vec)
                    valid_indices.append(idx)

        if not features:
            return None, []

        base_matrix = np.stack(features)

        # Step 3: append tsfresh temporal features if enabled
        if self._use_tsfresh and len(candles) >= 20:
            tsfresh_matrix = self._compute_tsfresh_block(candles, valid_indices)
            if tsfresh_matrix is not None:
                base_matrix = np.hstack([base_matrix, tsfresh_matrix])

        return base_matrix, valid_indices

    def _compute_tsfresh_block(
        self, candles: list[dict[str, Any]], valid_indices: list[int],
    ) -> np.ndarray | None:
        """Compute tsfresh features and align rows to valid_indices."""
        ohlcv_df = pd.DataFrame(candles)
        # Ensure required columns exist
        for col in ("symbol", "timestamp", "close", "volume"):
            if col not in ohlcv_df.columns:
                return None

        tf_df = compute_tsfresh_features(ohlcv_df)
        if tf_df.empty:
            return None

        self._last_tsfresh_count = len(tf_df.columns)

        # tsfresh returns one row per symbol; broadcast to all valid indices
        tf_row = tf_df.iloc[0].values.astype(np.float64)
        return np.tile(tf_row, (len(valid_indices), 1))

    @property
    def feature_names(self) -> list[str]:
        return [f.name for f in CORE_FEATURES if f.index < self._computer.size]

    @property
    def feature_count(self) -> int:
        return self._computer.size + self._last_tsfresh_count
