"""VPIN + order flow feature computation.

Volume-Synchronized Probability of Informed Trading (VPIN) and 5 additional
microstructure features from tick-level data.

6 features:
  1. vpin — VPIN estimate (0-1, higher = more informed trading)
  2. tick_imbalance — uptick/downtick ratio
  3. volume_imbalance — buy volume / total volume
  4. trade_intensity — trades per minute
  5. amihud_illiq — Amihud illiquidity ratio (|return|/volume)
  6. book_imbalance — (bid_size - ask_size) / (bid_size + ask_size)

IMPORTANT: Uses **quote-rule** trade classification (compare trade price to
bid-ask midpoint), NOT Lee-Ready tick-rule. Quote-rule achieves 85%+ accuracy
vs 70-75% for tick-rule when bid/ask data is available.

QCLAW: Q-Logic layer — pure math, no infrastructure imports.
"""
from __future__ import annotations

import logging
from collections import deque

import numpy as np

logger = logging.getLogger(__name__)

_FEATURE_NAMES = [
    "vpin",
    "tick_imbalance",
    "volume_imbalance",
    "trade_intensity",
    "amihud_illiq",
    "book_imbalance",
]


def classify_trade(price: float, bid: float, ask: float) -> str:
    """Quote-rule trade classification. 85%+ accuracy with bid/ask data.

    Trade above midpoint = buy, below = sell.
    """
    if bid <= 0 or ask <= 0:
        return "unknown"
    midpoint = (bid + ask) / 2.0
    if price > midpoint:
        return "buy"
    if price < midpoint:
        return "sell"
    return "unknown"


class OrderFlowFeatureComputer:
    """Compute 6 order flow features from tick-level data."""

    def __init__(self, vpin_buckets: int = 50, bucket_volume: float = 10000.0) -> None:
        self.feature_names: list[str] = list(_FEATURE_NAMES)
        self._vpin_buckets = vpin_buckets
        self._bucket_volume = bucket_volume

    def compute(self, trades: list[dict]) -> np.ndarray:
        """Compute 6 order flow features from a list of trade records.

        Parameters
        ----------
        trades : list[dict]
            Each dict should have:
              - price: float
              - volume: float
              - bid: float (best bid at trade time)
              - ask: float (best ask at trade time)
              - timestamp: float (epoch seconds)

        Returns
        -------
        np.ndarray of shape (6,)
        """
        if not trades or len(trades) < 10:
            return np.full(6, np.nan, dtype=np.float64)

        features = np.full(6, np.nan, dtype=np.float64)

        prices = np.array([t["price"] for t in trades], dtype=np.float64)
        volumes = np.array([t["volume"] for t in trades], dtype=np.float64)
        bids = np.array([t.get("bid", 0.0) for t in trades], dtype=np.float64)
        asks = np.array([t.get("ask", 0.0) for t in trades], dtype=np.float64)
        timestamps = np.array([t.get("timestamp", 0.0) for t in trades], dtype=np.float64)

        # Classify each trade using quote-rule
        buy_vol = 0.0
        sell_vol = 0.0
        upticks = 0
        downticks = 0

        for i, t in enumerate(trades):
            side = classify_trade(t["price"], t.get("bid", 0.0), t.get("ask", 0.0))
            if side == "buy":
                buy_vol += t["volume"]
                upticks += 1
            elif side == "sell":
                sell_vol += t["volume"]
                downticks += 1

        total_vol = buy_vol + sell_vol

        # 1. VPIN (simplified bucket-based estimate)
        features[0] = self._compute_vpin(trades)

        # 2. tick_imbalance (uptick/downtick ratio, centered at 0)
        total_ticks = upticks + downticks
        if total_ticks > 0:
            features[1] = (upticks - downticks) / total_ticks

        # 3. volume_imbalance (buy volume fraction)
        if total_vol > 0:
            features[2] = buy_vol / total_vol

        # 4. trade_intensity (trades per minute)
        if len(timestamps) >= 2:
            duration_min = (timestamps[-1] - timestamps[0]) / 60.0
            if duration_min > 0:
                features[3] = len(trades) / duration_min

        # 5. amihud_illiq (|return|/volume, averaged)
        if len(prices) >= 2 and np.sum(volumes[1:]) > 0:
            returns = np.abs(np.diff(prices) / np.where(prices[:-1] != 0, prices[:-1], 1.0))
            vol_safe = np.where(volumes[1:] > 0, volumes[1:], 1.0)
            features[4] = float(np.mean(returns / vol_safe) * 1e6)

        # 6. book_imbalance
        valid_book = (bids > 0) & (asks > 0)
        if np.any(valid_book):
            bid_sizes = np.array([t.get("bid_size", 0.0) for t in trades], dtype=np.float64)
            ask_sizes = np.array([t.get("ask_size", 0.0) for t in trades], dtype=np.float64)
            total_sizes = bid_sizes + ask_sizes
            valid_sizes = total_sizes > 0
            if np.any(valid_sizes):
                imbalances = (bid_sizes[valid_sizes] - ask_sizes[valid_sizes]) / total_sizes[valid_sizes]
                features[5] = float(np.mean(imbalances))

        return features

    def _compute_vpin(self, trades: list[dict]) -> float:
        """Compute VPIN using volume-synchronized buckets.

        Splits trade flow into equal-volume buckets, classifies each
        trade using quote-rule, computes |buy - sell| / total per bucket.
        VPIN = average order imbalance across last N buckets.
        """
        if len(trades) < 20:
            return np.nan

        buckets: deque[float] = deque(maxlen=self._vpin_buckets)
        bucket_buy = 0.0
        bucket_sell = 0.0
        bucket_total = 0.0

        for t in trades:
            vol = t["volume"]
            side = classify_trade(t["price"], t.get("bid", 0.0), t.get("ask", 0.0))

            if side == "buy":
                bucket_buy += vol
            elif side == "sell":
                bucket_sell += vol
            bucket_total += vol

            # When bucket is full, record and reset
            if bucket_total >= self._bucket_volume:
                if bucket_total > 0:
                    imbalance = abs(bucket_buy - bucket_sell) / bucket_total
                    buckets.append(imbalance)
                bucket_buy = 0.0
                bucket_sell = 0.0
                bucket_total = 0.0

        if not buckets:
            return np.nan

        return float(np.mean(list(buckets)))
