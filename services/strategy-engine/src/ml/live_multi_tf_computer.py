"""LiveMultiTFComputer — per-symbol rolling buffers for multi-TF inference.

Maintains per-symbol, per-timeframe deques of OHLCV candles. On each
``get_features()`` call, computes 40 multi-TF features (10 per TF)
from the latest buffered candles.

Feature names and computation match ``MultiTFFeatureComputer`` on the
training side exactly — ensuring training-serving parity.

QCLAW: Q-Logic layer — pure math, no infrastructure imports.
"""
from __future__ import annotations

import logging
from collections import defaultdict, deque
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

_TIMEFRAMES = ("5m", "15m", "1h", "daily")
_MIN_CANDLES = {"5m": 20, "15m": 15, "1h": 10, "daily": 5}
_MAX_BUFFER = 50

_INDICATORS = [
    "rsi_14", "macd_hist", "atr_pct", "ema_spread",
    "bb_position", "volume_ratio", "momentum_10",
    "roc_10", "obv_slope", "hl_range_pct",
]


class LiveMultiTFComputer:
    """Live multi-timeframe feature computer for inference.

    Usage::

        computer = LiveMultiTFComputer()
        computer.update_candle("NSE:RELIANCE", "5m", candle_dict)
        features = computer.get_features("NSE:RELIANCE")  # (40,) or None
    """

    def __init__(self, buffer_size: int = _MAX_BUFFER) -> None:
        self._buffer_size = buffer_size
        # {symbol: {tf: deque of candle dicts}}
        self._buffers: dict[str, dict[str, deque[dict[str, Any]]]] = defaultdict(
            lambda: {tf: deque(maxlen=buffer_size) for tf in _TIMEFRAMES}
        )
        self.feature_names: list[str] = [
            f"{ind}_{tf}" for tf in _TIMEFRAMES for ind in _INDICATORS
        ]

    def update_candle(
        self, symbol: str, timeframe: str, candle: dict[str, Any],
    ) -> None:
        """Append a completed candle to the symbol's buffer for a timeframe."""
        if timeframe not in _TIMEFRAMES:
            return
        self._buffers[symbol][timeframe].append(candle)

    def bulk_update(
        self, symbol: str, timeframe: str, candles: list[dict[str, Any]],
    ) -> None:
        """Replace the buffer for a symbol+timeframe with new candle list."""
        if timeframe not in _TIMEFRAMES:
            return
        buf = self._buffers[symbol][timeframe]
        buf.clear()
        for c in candles[-self._buffer_size :]:
            buf.append(c)

    def get_features(self, symbol: str) -> np.ndarray | None:
        """Compute 40 multi-TF features from buffered candles.

        Returns None if no timeframe has enough data for warmup.
        """
        if symbol not in self._buffers:
            return None

        buffers = self._buffers[symbol]
        has_any = False
        features: list[float] = []

        for tf in _TIMEFRAMES:
            buf = buffers[tf]
            min_needed = _MIN_CANDLES.get(tf, 5)
            if len(buf) < min_needed:
                features.extend([np.nan] * len(_INDICATORS))
                continue
            has_any = True
            df = pd.DataFrame(list(buf))
            features.extend(_compute_tf_features(df))

        if not has_any:
            return None

        return np.array(features, dtype=np.float64)

    def reset(self) -> None:
        """Clear all symbol buffers."""
        self._buffers.clear()

    def reset_symbol(self, symbol: str) -> None:
        """Clear buffers for a single symbol."""
        self._buffers.pop(symbol, None)


# --------------------------------------------------------------------------
# Feature computation (mirrors MultiTFFeatureComputer from worker)
# --------------------------------------------------------------------------


def _compute_tf_features(df: pd.DataFrame) -> list[float]:
    """Compute 10 indicators from a single timeframe DataFrame."""
    close = df["close"].values.astype(np.float64)
    high = df["high"].values.astype(np.float64)
    low = df["low"].values.astype(np.float64)
    volume = df["volume"].values.astype(np.float64)
    n = len(close)

    return [
        _rsi(close, 14),
        _macd_hist(close),
        _atr_pct(high, low, close),
        _ema_spread(close, 9, 21),
        _bb_position(close, 20),
        _volume_ratio(volume, 20),
        _momentum(close, min(10, n - 1)),
        _roc(close, min(10, n - 1)),
        _obv_slope(close, volume, 10),
        _hl_range_pct(high, low, close),
    ]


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


def _macd_hist(close: np.ndarray, fast: int = 12, slow: int = 26, signal: int = 9) -> float:
    if len(close) < slow + signal:
        return np.nan
    ema_fast = pd.Series(close).ewm(span=fast).mean().values
    ema_slow = pd.Series(close).ewm(span=slow).mean().values
    macd_line = ema_fast - ema_slow
    signal_line = pd.Series(macd_line).ewm(span=signal).mean().values
    return float((macd_line - signal_line)[-1])


def _atr_pct(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> float:
    if len(close) < period + 1:
        return np.nan
    tr = np.maximum(
        high[1:] - low[1:],
        np.maximum(np.abs(high[1:] - close[:-1]), np.abs(low[1:] - close[:-1])),
    )
    atr = np.mean(tr[-period:])
    return float(atr / close[-1] * 100) if close[-1] > 0 else np.nan


def _ema_spread(close: np.ndarray, fast: int = 9, slow: int = 21) -> float:
    if len(close) < slow:
        return np.nan
    ema_f = pd.Series(close).ewm(span=fast).mean().values[-1]
    ema_s = pd.Series(close).ewm(span=slow).mean().values[-1]
    return float((ema_f - ema_s) / ema_s * 100) if ema_s > 0 else np.nan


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


def _volume_ratio(volume: np.ndarray, period: int = 20) -> float:
    if len(volume) < period:
        return np.nan
    avg = np.mean(volume[-period:])
    return float(volume[-1] / avg) if avg > 0 else np.nan


def _momentum(close: np.ndarray, period: int = 10) -> float:
    if len(close) < period + 1:
        return np.nan
    return float((close[-1] / close[-period - 1] - 1.0) * 100)


def _roc(close: np.ndarray, period: int = 10) -> float:
    if len(close) < period + 1:
        return np.nan
    prev = close[-period - 1]
    return float((close[-1] - prev) / prev * 100) if prev > 0 else np.nan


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


def _hl_range_pct(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> float:
    return float((high[-1] - low[-1]) / close[-1] * 100) if close[-1] > 0 else np.nan
