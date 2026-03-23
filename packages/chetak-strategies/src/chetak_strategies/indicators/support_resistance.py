"""Support/Resistance level detection via swing-point clustering.

Identifies key price levels where buying/selling pressure concentrates.
Algorithm:
  1. Detect swing highs (local maxima) and swing lows (local minima) in OHLCV data.
  2. Cluster nearby swings within a tolerance band (pct of price).
  3. Weight each cluster by touch count and average volume at those touches.
  4. Return top N levels sorted by strength; nearest support/resistance relative
     to the current price; and normalized strength scores.

Output keys (integrated via IndicatorEngine):
  ``sr_nearest_resistance``, ``sr_nearest_support``, ``sr_level_count``,
  ``sr_resistance_strength``, ``sr_support_strength``

Q-Logic layer -- zero infra imports.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class SRLevel:
    """A detected support or resistance level."""

    price: float
    touches: int  # Number of swing points that clustered at this level
    avg_volume: float  # Average volume at touch points
    strength: float  # Combined score: touches * volume_weight
    is_resistance: bool  # True if level formed by swing highs


def _find_swing_points(
    data: np.ndarray,
    lookback: int,
    *,
    find_highs: bool,
) -> list[tuple[int, float]]:
    """Find swing highs or swing lows in a 1-D price array.

    A swing high at index *i* means ``data[i]`` is the maximum within
    ``data[i - lookback : i + lookback + 1]``.  Swing lows are the
    symmetric minimum case.

    Parameters
    ----------
    data:
        1-D float array (highs for swing-highs, lows for swing-lows).
    lookback:
        Number of bars on each side of the candidate bar.
    find_highs:
        If True find maxima, otherwise find minima.

    Returns
    -------
    list of (index, price) tuples for every detected swing point.
    """
    swings: list[tuple[int, float]] = []
    n = len(data)
    cmp_fn = np.max if find_highs else np.min
    for i in range(lookback, n - lookback):
        window = data[i - lookback : i + lookback + 1]
        if data[i] == cmp_fn(window):
            swings.append((i, float(data[i])))
    return swings


def _cluster_swing_points(
    swings: list[tuple[int, float]],
    volumes: np.ndarray,
    tolerance: float,
    *,
    is_resistance: bool,
) -> list[SRLevel]:
    """Cluster nearby swing points into S/R levels.

    Walks through swings sorted by price.  Two consecutive swings belong
    to the same cluster when their price difference is within *tolerance*
    (as a fraction of the earlier price).  Each cluster becomes one
    :class:`SRLevel`.

    Parameters
    ----------
    swings:
        (index, price) tuples from :func:`_find_swing_points`.
    volumes:
        Full volume array (same length as original OHLCV data) so we can
        look up volume at each swing index.
    tolerance:
        Maximum fractional deviation between consecutive sorted swings to
        stay in the same cluster (e.g. 0.005 = 0.5%).
    is_resistance:
        Whether these swings represent resistance (True) or support (False).
    """
    if not swings:
        return []

    sorted_swings = sorted(swings, key=lambda s: s[1])
    vol_len = len(volumes)
    global_avg_vol = float(np.mean(volumes)) if vol_len > 0 else 1.0

    clusters: list[list[tuple[int, float]]] = []
    current_cluster: list[tuple[int, float]] = [sorted_swings[0]]

    for i in range(1, len(sorted_swings)):
        prev_price = sorted_swings[i - 1][1]
        curr_price = sorted_swings[i][1]

        if prev_price > 0 and abs(curr_price - prev_price) / prev_price <= tolerance:
            current_cluster.append(sorted_swings[i])
        else:
            clusters.append(current_cluster)
            current_cluster = [sorted_swings[i]]
    clusters.append(current_cluster)

    levels: list[SRLevel] = []
    for cluster in clusters:
        prices = [s[1] for s in cluster]
        indices = [s[0] for s in cluster]
        avg_price = sum(prices) / len(prices)

        vols = [float(volumes[idx]) for idx in indices if idx < vol_len]
        avg_vol = sum(vols) / len(vols) if vols else 0.0

        touches = len(cluster)
        # Strength: touch count weighted by relative volume
        vol_weight = 1.0 + (avg_vol / max(global_avg_vol, 1e-10))
        strength = touches * vol_weight

        levels.append(
            SRLevel(
                price=round(avg_price, 4),
                touches=touches,
                avg_volume=round(avg_vol, 2),
                strength=round(strength, 4),
                is_resistance=is_resistance,
            )
        )
    return levels


def compute_support_resistance(
    highs: np.ndarray,
    lows: np.ndarray,
    closes: np.ndarray,
    volumes: np.ndarray,
    current_price: float,
    *,
    swing_lookback: int = 5,
    tolerance_pct: float = 0.5,
    max_levels: int = 10,
) -> dict[str, float]:
    """Detect S/R levels and return indicator dict.

    The function is pure (no side-effects, no instance state) so the
    :class:`IndicatorEngine` can call it directly from
    ``_compute_indicators`` without holding a mutable detector object.

    Parameters
    ----------
    highs, lows, closes, volumes:
        Equal-length numpy arrays of completed candle data.
    current_price:
        Most-recent close (used to classify nearest S/R).
    swing_lookback:
        Bars on each side for swing detection (default 5).
    tolerance_pct:
        Clustering tolerance in percent (default 0.5%).
    max_levels:
        Maximum number of levels to keep (strongest first).

    Returns
    -------
    dict with keys:
        ``sr_nearest_resistance``  -- price of nearest level above current
        ``sr_nearest_support``     -- price of nearest level below current
        ``sr_level_count``         -- total number of significant levels
        ``sr_resistance_strength`` -- normalized strength [0, 1] of nearest resistance
        ``sr_support_strength``    -- normalized strength [0, 1] of nearest support
    Empty dict when insufficient data (< ``swing_lookback * 3`` bars).
    """
    min_bars = swing_lookback * 3
    if len(highs) < min_bars:
        return {}

    tolerance = tolerance_pct / 100.0

    # 1. Find swing highs and swing lows
    swing_highs = _find_swing_points(highs, swing_lookback, find_highs=True)
    swing_lows = _find_swing_points(lows, swing_lookback, find_highs=False)

    if not swing_highs and not swing_lows:
        return {}

    # 2. Cluster into levels
    resistance_levels = _cluster_swing_points(
        swing_highs, volumes, tolerance, is_resistance=True,
    )
    support_levels = _cluster_swing_points(
        swing_lows, volumes, tolerance, is_resistance=False,
    )

    # 3. Merge, sort by strength, trim to max_levels
    all_levels = resistance_levels + support_levels
    all_levels.sort(key=lambda lv: lv.strength, reverse=True)
    all_levels = all_levels[:max_levels]

    if not all_levels:
        return {}

    # 4. Find nearest S/R relative to current price
    above = [lv for lv in all_levels if lv.price > current_price]
    below = [lv for lv in all_levels if lv.price <= current_price]

    above.sort(key=lambda lv: lv.price)  # nearest first
    below.sort(key=lambda lv: -lv.price)  # nearest first

    max_strength = max(lv.strength for lv in all_levels)

    result: dict[str, float] = {
        "sr_level_count": float(len(all_levels)),
    }

    if above:
        nearest_r = above[0]
        result["sr_nearest_resistance"] = nearest_r.price
        result["sr_resistance_strength"] = round(
            nearest_r.strength / max(max_strength, 1e-10), 4,
        )

    if below:
        nearest_s = below[0]
        result["sr_nearest_support"] = nearest_s.price
        result["sr_support_strength"] = round(
            nearest_s.strength / max(max_strength, 1e-10), 4,
        )

    return result
