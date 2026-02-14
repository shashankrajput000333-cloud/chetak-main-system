"""FeatureComputer: converts indicator dict into fixed-length numpy vector.

Shared between Pod 6 (online inference) and Pod 7 (offline training).
CRITICAL: Both pods MUST produce byte-identical output for the same input.

Source: STRATEGY_ENGINE_ARCHITECTURE.md Section 10.2, AI_ML_ARCHITECTURE.md
"""

from __future__ import annotations

import math

import numpy as np

from chetak_features.registry import CORE_FEATURES, FeatureCategory, get_feature_count


class FeatureComputer:
    """Compute fixed-length feature vectors from indicator dicts.

    Args:
        include_pattern: Include pattern features (index 11-14).
        include_orderflow: Include order flow features (index 15-17).
    """

    def __init__(
        self,
        include_pattern: bool = False,
        include_orderflow: bool = False,
    ) -> None:
        self._include_pattern = include_pattern
        self._include_orderflow = include_orderflow
        self._size = get_feature_count(include_pattern, include_orderflow)

        # Build active feature list
        self._active_features = [
            f for f in CORE_FEATURES
            if (
                f.category == FeatureCategory.TECHNICAL
                or (f.category == FeatureCategory.PATTERN and include_pattern)
                or (f.category == FeatureCategory.ORDER_FLOW and include_orderflow)
            )
        ]

    @property
    def size(self) -> int:
        """Feature vector length."""
        return self._size

    def compute(
        self,
        indicators: dict[str, float],
        price: float,
    ) -> np.ndarray | None:
        """Compute feature vector from indicator dict.

        Args:
            indicators: Dict of indicator name -> value (from IndicatorEngine).
            price: Current price (LTP) for ratio calculations.

        Returns:
            np.float32 array of shape (self._size,), or None if invalid input.
        """
        if price <= 0 or not indicators:
            return None

        vec = np.full(self._size, np.nan, dtype=np.float32)
        slot = 0

        for feat in self._active_features:
            value = indicators.get(feat.name, math.nan)
            if feat.min_value is not None and not math.isnan(value):
                value = max(value, feat.min_value)
            if feat.max_value is not None and not math.isnan(value):
                value = min(value, feat.max_value)
            vec[slot] = value
            slot += 1

        return vec

    def compute_batch(
        self,
        indicator_rows: list[dict[str, float]],
        prices: list[float],
    ) -> np.ndarray:
        """Batch compute for offline training (Pod 7).

        Args:
            indicator_rows: List of indicator dicts, one per bar.
            prices: Corresponding prices for each bar.

        Returns:
            np.float32 array of shape (len(indicator_rows), self._size).
        """
        n = len(indicator_rows)
        out = np.full((n, self._size), np.nan, dtype=np.float32)
        for i in range(n):
            row = self.compute(indicator_rows[i], prices[i])
            if row is not None:
                out[i] = row
        return out
