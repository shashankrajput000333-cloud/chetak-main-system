"""FeatureComputer -- real-time feature engineering from live ticks.

Transforms indicator values from IndicatorEngine into a flat feature vector
suitable for ML model inference.

Feature categories:
  * Technical: RSI, MACD, EMA ratios, BB position
  * Volume: volume ratio, volume spike
  * Derived: returns, momentum, volatility
"""

from __future__ import annotations

import logging

import numpy as np

logger = logging.getLogger(__name__)


class FeatureComputer:
    """Compute feature vectors from indicator dicts for ML inference.

    Usage::

        fc = FeatureComputer()
        features = fc.compute(indicators, price=2456.75)
        # features = np.array([...])  -- shape (N,)
    """

    # Feature names in the order they appear in the vector
    FEATURE_NAMES: list[str] = [
        "rsi_14",
        "macd",
        "macd_signal",
        "macd_histogram",
        "ema_9_ratio",      # ema_9 / price
        "ema_21_ratio",     # ema_21 / price
        "sma_20_ratio",     # sma_20 / price
        "sma_50_ratio",     # sma_50 / price
        "bb_position",      # (price - bb_lower) / (bb_upper - bb_lower)
        "atr_14_pct",       # atr_14 / price * 100
        "volume_ratio",     # current volume / 20-day MA
    ]

    def compute(
        self,
        indicators: dict[str, float],
        price: float,
    ) -> np.ndarray | None:
        """Compute feature vector from indicator dict.

        Returns ``None`` if insufficient indicators are available.
        """
        if not indicators or price <= 0:
            return None

        features: list[float] = []

        # RSI
        features.append(indicators.get("rsi_14", 50.0))

        # MACD
        features.append(indicators.get("macd", 0.0))
        features.append(indicators.get("macd_signal", 0.0))
        features.append(indicators.get("macd_histogram", 0.0))

        # EMA ratios (normalised by price)
        ema_9 = indicators.get("ema_9", price)
        ema_21 = indicators.get("ema_21", price)
        features.append(ema_9 / price)
        features.append(ema_21 / price)

        # SMA ratios
        sma_20 = indicators.get("sma_20", price)
        sma_50 = indicators.get("sma_50", price)
        features.append(sma_20 / price)
        features.append(sma_50 / price)

        # Bollinger Band position (0 = lower, 1 = upper)
        bb_upper = indicators.get("bb_upper", price + 1)
        bb_lower = indicators.get("bb_lower", price - 1)
        bb_range = bb_upper - bb_lower
        if bb_range > 0:
            features.append((price - bb_lower) / bb_range)
        else:
            features.append(0.5)

        # ATR as percentage of price
        atr = indicators.get("atr_14", 0.0)
        features.append(atr / price * 100 if price > 0 else 0.0)

        # Volume ratio
        features.append(indicators.get("volume_ratio", 1.0))

        return np.array(features, dtype=np.float32)

    @property
    def feature_count(self) -> int:
        return len(self.FEATURE_NAMES)
