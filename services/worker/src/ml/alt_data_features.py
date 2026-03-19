"""Alternative data feature computation for ML training and inference.

Computes 10 features from non-price data sources:
  1. sentiment_score — FinBERT sentiment (-1 to 1)
  2. sentiment_magnitude — absolute sentiment strength
  3. hours_since_sentiment — recency decay (>6h = 0.5x weight)
  4. delivery_pct_prev — T-1 delivery percentage (intraday safety)
  5. fii_net_flow — FII net buy/sell (normalized, T-1)
  6. dii_net_flow — DII net buy/sell (normalized, T-1)
  7. india_vix — India VIX level (fear gauge)
  8. put_call_ratio — Nifty PCR from option chain
  9. oi_change_pct — daily OI change percentage
  10. distance_to_max_pain — price distance to max pain level

Data sources:
  - Redis DB 3: sentiment:{symbol} (2h TTL), india:vix
  - DB: market_data.institutional_flow (T-1), bhavcopy delivery%
  - Fyers API: option chain PCR, OI (via existing tasks)

QCLAW: Q-Logic layer — pure computation. Data loading is caller's
responsibility (pass pre-loaded dict, not Redis/DB handles).
"""
from __future__ import annotations

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

_FEATURE_NAMES = [
    "sentiment_score",
    "sentiment_magnitude",
    "hours_since_sentiment",
    "delivery_pct_prev",
    "fii_net_flow",
    "dii_net_flow",
    "india_vix",
    "put_call_ratio",
    "oi_change_pct",
    "distance_to_max_pain",
]


class AltDataFeatureComputer:
    """Compute 10 alternative data features for a single symbol."""

    def __init__(self) -> None:
        self.feature_names: list[str] = list(_FEATURE_NAMES)

    def compute(self, data: dict[str, Any]) -> np.ndarray:
        """Compute 10 alt-data features from pre-loaded data dict.

        Parameters
        ----------
        data : dict
            Expected keys (all optional, NaN for missing):
              - sentiment_score: float (-1 to 1)
              - sentiment_magnitude: float (0 to 1)
              - sentiment_hours_ago: float (hours since last sentiment)
              - delivery_pct: float (T-1 delivery percentage, 0-100)
              - fii_net_value: float (crores, T-1)
              - dii_net_value: float (crores, T-1)
              - india_vix: float (current VIX level)
              - put_call_ratio: float (Nifty PCR)
              - oi_change_pct: float (daily OI change %)
              - max_pain: float (max pain strike price)
              - current_price: float (current stock/index price)

        Returns
        -------
        np.ndarray of shape (10,)
        """
        features = np.full(10, np.nan, dtype=np.float64)

        # 1. sentiment_score (-1 to 1)
        features[0] = data.get("sentiment_score", np.nan)

        # 2. sentiment_magnitude (absolute strength)
        score = data.get("sentiment_score", np.nan)
        features[1] = abs(score) if not np.isnan(score) else np.nan

        # 3. hours_since_sentiment (recency — >6h gets 0.5x decay)
        hours = data.get("sentiment_hours_ago", np.nan)
        if not np.isnan(hours):
            features[2] = min(hours, 48.0)  # Cap at 48h
        else:
            features[2] = np.nan

        # 4. delivery_pct_prev (T-1 delivery %, 0-100 range)
        features[3] = data.get("delivery_pct", np.nan)

        # 5. fii_net_flow (normalized: crores / 1000 for scale)
        fii = data.get("fii_net_value", np.nan)
        features[4] = fii / 1000.0 if not np.isnan(fii) else np.nan

        # 6. dii_net_flow (normalized: crores / 1000)
        dii = data.get("dii_net_value", np.nan)
        features[5] = dii / 1000.0 if not np.isnan(dii) else np.nan

        # 7. india_vix (raw level, typically 10-40)
        features[6] = data.get("india_vix", np.nan)

        # 8. put_call_ratio (typically 0.5-2.0)
        features[7] = data.get("put_call_ratio", np.nan)

        # 9. oi_change_pct (daily OI change, can be -50 to +200%)
        features[8] = data.get("oi_change_pct", np.nan)

        # 10. distance_to_max_pain (% distance from current price)
        max_pain = data.get("max_pain", np.nan)
        price = data.get("current_price", np.nan)
        if not np.isnan(max_pain) and not np.isnan(price) and price > 0:
            features[9] = (price - max_pain) / price * 100.0
        else:
            features[9] = np.nan

        return features

    def compute_batch(
        self, symbol_data: dict[str, dict[str, Any]],
    ) -> dict[str, np.ndarray]:
        """Compute alt-data features for multiple symbols.

        Parameters
        ----------
        symbol_data:
            {symbol: data_dict} where data_dict follows compute() format.

        Returns
        -------
        {symbol: (10,) ndarray}
        """
        return {
            symbol: self.compute(data)
            for symbol, data in symbol_data.items()
        }
