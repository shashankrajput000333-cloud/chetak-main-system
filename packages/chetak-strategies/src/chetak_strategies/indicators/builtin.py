"""Built-in technical indicators -- auto-registered via decorators.

These mirror the indicators previously hardcoded in ``IndicatorEngine._compute_indicators``,
now refactored into composable, individually testable units.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .registry import BaseIndicator, Candle, register_indicator

__all__ = [
    "RSIIndicator",
    "MACDIndicator",
    "EMAIndicator",
    "SMAIndicator",
    "BollingerBandIndicator",
    "ATRIndicator",
    "VolumeRatioIndicator",
]


def _ema(data: np.ndarray, period: int) -> float:
    """Compute exponential moving average."""
    if len(data) < period:
        return float(data[-1])
    alpha = 2.0 / (period + 1)
    ema = float(data[0])
    for val in data[1:]:
        ema = alpha * float(val) + (1 - alpha) * ema
    return ema


@register_indicator("rsi")
class RSIIndicator(BaseIndicator):
    """Relative Strength Index (14-period)."""

    min_candles = 15

    def compute(self, candles: list[Candle], **kwargs: Any) -> dict[str, float]:
        closes = np.array([c.close for c in candles], dtype=np.float64)
        if len(closes) < self.min_candles:
            return {}
        period = 14
        deltas = np.diff(closes)
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)
        # Wilder's smoothing (matches IndicatorEngine._rsi)
        avg_gain = float(gains[:period].mean())
        avg_loss = float(losses[:period].mean())
        for i in range(period, len(gains)):
            avg_gain = (avg_gain * (period - 1) + gains[i]) / period
            avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        if avg_loss == 0:
            return {"rsi_14": 100.0}
        rs = avg_gain / avg_loss
        return {"rsi_14": 100.0 - (100.0 / (1.0 + rs))}


@register_indicator("macd")
class MACDIndicator(BaseIndicator):
    """MACD (12/26/9)."""

    min_candles = 26

    def compute(self, candles: list[Candle], **kwargs: Any) -> dict[str, float]:
        closes = np.array([c.close for c in candles], dtype=np.float64)
        if len(closes) < self.min_candles:
            return {}
        fast_ema = _ema(closes, 12)
        slow_ema = _ema(closes, 26)
        macd_line = fast_ema - slow_ema
        # Approximate signal line
        signal_period = 9
        if len(closes) >= 26 + signal_period:
            macd_vals = []
            for i in range(signal_period):
                idx = len(closes) - signal_period + i
                fe = _ema(closes[: idx + 1], 12)
                se = _ema(closes[: idx + 1], 26)
                macd_vals.append(fe - se)
            sig_val = _ema(np.array(macd_vals), signal_period)
        else:
            sig_val = macd_line
        return {
            "macd": macd_line,
            "macd_signal": sig_val,
            "macd_histogram": macd_line - sig_val,
        }


@register_indicator("ema")
class EMAIndicator(BaseIndicator):
    """EMA ratios (9 and 21 period)."""

    min_candles = 9

    def compute(self, candles: list[Candle], **kwargs: Any) -> dict[str, float]:
        closes = np.array([c.close for c in candles], dtype=np.float64)
        price = kwargs.get("price", closes[-1])
        result: dict[str, float] = {}
        if len(closes) >= 9 and price > 0:
            result["ema_9_ratio"] = _ema(closes, 9) / price
        if len(closes) >= 21 and price > 0:
            result["ema_21_ratio"] = _ema(closes, 21) / price
        return result


@register_indicator("sma")
class SMAIndicator(BaseIndicator):
    """SMA ratios (20 and 50 period)."""

    min_candles = 20

    def compute(self, candles: list[Candle], **kwargs: Any) -> dict[str, float]:
        closes = np.array([c.close for c in candles], dtype=np.float64)
        price = kwargs.get("price", closes[-1])
        result: dict[str, float] = {}
        if len(closes) >= 20 and price > 0:
            result["sma_20_ratio"] = float(closes[-20:].mean()) / price
        if len(closes) >= 50 and price > 0:
            result["sma_50_ratio"] = float(closes[-50:].mean()) / price
        return result


@register_indicator("bollinger")
class BollingerBandIndicator(BaseIndicator):
    """Bollinger Band position (20 period, 2 std)."""

    min_candles = 20

    def compute(self, candles: list[Candle], **kwargs: Any) -> dict[str, float]:
        closes = np.array([c.close for c in candles], dtype=np.float64)
        price = kwargs.get("price", closes[-1])
        if len(closes) < 20:
            return {}
        sma20 = float(closes[-20:].mean())
        std20 = float(closes[-20:].std())
        bb_up = sma20 + 2 * std20
        bb_low = sma20 - 2 * std20
        bb_range = bb_up - bb_low
        return {
            "bb_position": (price - bb_low) / bb_range if bb_range > 0 else 0.5
        }


@register_indicator("atr")
class ATRIndicator(BaseIndicator):
    """Average True Range (14 period, as % of price)."""

    min_candles = 15

    def compute(self, candles: list[Candle], **kwargs: Any) -> dict[str, float]:
        if len(candles) < 2:
            return {}
        highs = np.array([c.high for c in candles], dtype=np.float64)
        lows = np.array([c.low for c in candles], dtype=np.float64)
        closes = np.array([c.close for c in candles], dtype=np.float64)
        price = kwargs.get("price", closes[-1])
        tr = np.maximum(
            highs[1:] - lows[1:],
            np.maximum(
                np.abs(highs[1:] - closes[:-1]),
                np.abs(lows[1:] - closes[:-1]),
            ),
        )
        atr = float(tr[-14:].mean()) if len(tr) >= 14 else float(tr.mean())
        return {"atr_14_pct": atr / price * 100 if price > 0 else 0.0}


@register_indicator("volume_ratio")
class VolumeRatioIndicator(BaseIndicator):
    """Volume ratio vs 20-period average."""

    min_candles = 20

    def compute(self, candles: list[Candle], **kwargs: Any) -> dict[str, float]:
        volumes = np.array([c.volume for c in candles], dtype=np.float64)
        if len(volumes) < 20:
            return {}
        avg_vol = float(volumes[-20:].mean())
        return {"volume_ratio": float(volumes[-1]) / avg_vol if avg_vol > 0 else 0.0}
