"""Offline feature computation using chetak-features.

Reads historical data from TimescaleDB and computes features
for model training. Uses the same FeatureComputer as online inference
to guarantee parity.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from chetak_features.compute import FeatureComputer
from chetak_features.registry import CORE_FEATURES

logger = logging.getLogger(__name__)


class OfflineFeatureEngineer:
    """Compute features from historical candle data for training."""

    def __init__(self) -> None:
        self._computer = FeatureComputer()

    def compute_from_candles(self, candles: list[dict[str, Any]]) -> np.ndarray | None:
        """Compute feature matrix from a list of OHLCV candle dicts.

        Each candle should have keys: open, high, low, close, volume, plus
        indicator values (ema_9, rsi_14, etc.)

        Returns: (N, F) numpy array where N=candles, F=feature_count
        """
        if not candles:
            return None
        features = []
        for candle in candles:
            vec = self._computer.compute(
                indicators=candle,
                price=candle.get("close", 0.0),
            )
            if vec is not None:
                features.append(vec)
        if not features:
            return None
        return np.stack(features)

    @property
    def feature_names(self) -> list[str]:
        return [f.name for f in CORE_FEATURES if f.index < self._computer.size]

    @property
    def feature_count(self) -> int:
        return self._computer.size
