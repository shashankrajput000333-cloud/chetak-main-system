"""FeatureComputer -- real-time feature engineering from live ticks.

Re-exports FeatureComputer from chetak-features shared package to guarantee
training-serving parity. Pod 7 (training) uses the same FeatureComputer via
OfflineFeatureEngineer.

Feature categories (from chetak_features.registry):
  * Technical (11 core): RSI, MACD, EMA ratios, SMA ratios, BB position, ATR, volume
  * Pattern (4 optional): doji, engulfing, support/resistance distance
  * Order Flow (3 optional): bid-ask imbalance, trade flow, spread
"""

from __future__ import annotations

from chetak_features.compute import FeatureComputer

__all__ = ["FeatureComputer"]
