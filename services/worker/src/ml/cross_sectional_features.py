"""Cross-sectional feature computation for universe model (L1).

Computes 10 features that compare each stock against the broader universe
at a single point in time. These are inherently cross-sectional — they
cannot be computed per-symbol in isolation.

Features:
  1. sector_encoding — leave-one-out mean 5-day sector return
  2. relative_strength_5d — percentile rank of 5-day return
  3. relative_strength_20d — percentile rank of 20-day return
  4. cap_quintile — market cap quintile (1-5)
  5. beta_to_nifty — 60-day rolling beta vs NIFTY50
  6. sector_momentum_rank — sector percentile vs other sectors
  7. correlation_to_sector — 20-day corr with sector median
  8. spread_vs_sector — (stock return - sector return) z-score
  9. volume_rank_in_sector — volume percentile within sector
  10. delivery_pct_rank — delivery% percentile in universe

QCLAW: Q-Logic layer — pure math, no infrastructure imports.
"""
from __future__ import annotations

import logging
from collections import defaultdict

import numpy as np

logger = logging.getLogger(__name__)

_FEATURE_NAMES = [
    "sector_encoding",
    "relative_strength_5d",
    "relative_strength_20d",
    "cap_quintile",
    "beta_to_nifty",
    "sector_momentum_rank",
    "correlation_to_sector",
    "spread_vs_sector",
    "volume_rank_in_sector",
    "delivery_pct_rank",
]


class CrossSectionalFeatureComputer:
    """Compute 10 cross-sectional features for a universe of stocks."""

    def __init__(self) -> None:
        self.feature_names: list[str] = list(_FEATURE_NAMES)

    def compute(self, universe: dict) -> np.ndarray:
        """Compute (N, 10) cross-sectional feature matrix.

        Parameters
        ----------
        universe : dict
            Must contain:
              - symbols: list[str]
              - sectors: dict[str, str]
              - daily_returns: dict[str, np.ndarray]  (per-symbol daily returns)
              - daily_volume: dict[str, np.ndarray]
              - market_caps: dict[str, float]
              - delivery_pcts: dict[str, float]
              - nifty_returns: np.ndarray

        Returns
        -------
        np.ndarray of shape (N, 10)
        """
        symbols = universe["symbols"]
        sectors = universe["sectors"]
        returns = universe["daily_returns"]
        volumes = universe["daily_volume"]
        caps = universe["market_caps"]
        delivery = universe["delivery_pcts"]
        nifty = universe["nifty_returns"]
        n = len(symbols)

        result = np.full((n, 10), np.nan, dtype=np.float64)

        # Precompute per-symbol return series
        ret_5d = np.array([np.sum(returns[s][-5:]) for s in symbols])
        ret_20d = np.array([np.sum(returns[s][-20:]) for s in symbols])
        cap_arr = np.array([caps.get(s, 0.0) for s in symbols])
        del_arr = np.array([delivery.get(s, 0.0) for s in symbols])
        vol_last = np.array([volumes[s][-1] if len(volumes[s]) > 0 else 0.0 for s in symbols])

        # Group by sector
        sector_indices: dict[str, list[int]] = defaultdict(list)
        for i, s in enumerate(symbols):
            sector_indices[sectors.get(s, "Unknown")].append(i)

        # 1. sector_encoding (leave-one-out 5d sector return)
        for sector, indices in sector_indices.items():
            sector_ret = ret_5d[indices]
            total = np.sum(sector_ret)
            count = len(indices)
            for idx in indices:
                if count > 1:
                    loo_mean = (total - ret_5d[idx]) / (count - 1)
                else:
                    loo_mean = 0.0
                result[idx, 0] = loo_mean

        # 2. relative_strength_5d (percentile rank)
        result[:, 1] = _percentile_rank(ret_5d)

        # 3. relative_strength_20d (percentile rank)
        result[:, 2] = _percentile_rank(ret_20d)

        # 4. cap_quintile (1-5)
        result[:, 3] = _quintile(cap_arr)

        # 5. beta_to_nifty (60-day rolling beta)
        for i, s in enumerate(symbols):
            r = returns[s]
            min_len = min(len(r), len(nifty), 60)
            if min_len < 20:
                continue
            stock_r = r[-min_len:]
            nifty_r = nifty[-min_len:]
            cov = np.cov(stock_r, nifty_r)
            var_nifty = cov[1, 1]
            if var_nifty > 0:
                result[i, 4] = cov[0, 1] / var_nifty

        # 6. sector_momentum_rank
        sector_returns: dict[str, float] = {}
        for sector, indices in sector_indices.items():
            sector_returns[sector] = float(np.mean(ret_5d[indices]))
        sector_vals = list(sector_returns.values())
        sector_ranks = _percentile_rank(np.array(sector_vals))
        sector_rank_map = dict(zip(sector_returns.keys(), sector_ranks, strict=False))
        for i, s in enumerate(symbols):
            sect = sectors.get(s, "Unknown")
            result[i, 5] = sector_rank_map.get(sect, 0.5)

        # 7. correlation_to_sector (20-day corr with sector median return)
        for sector, indices in sector_indices.items():
            if len(indices) < 2:
                continue
            sector_daily = np.array([returns[symbols[j]][-20:] for j in indices])
            sector_median = np.median(sector_daily, axis=0)
            for idx in indices:
                r = returns[symbols[idx]][-20:]
                if len(r) == len(sector_median) and np.std(r) > 0 and np.std(sector_median) > 0:
                    result[idx, 6] = float(np.corrcoef(r, sector_median)[0, 1])

        # 8. spread_vs_sector (z-score of stock return vs sector return)
        for sector, indices in sector_indices.items():
            sector_mean = float(np.mean(ret_5d[indices]))
            sector_std = float(np.std(ret_5d[indices]))
            for idx in indices:
                if sector_std > 0:
                    result[idx, 7] = (ret_5d[idx] - sector_mean) / sector_std
                else:
                    result[idx, 7] = 0.0

        # 9. volume_rank_in_sector
        for sector, indices in sector_indices.items():
            sector_vols = vol_last[indices]
            ranks = _percentile_rank(sector_vols)
            for j, idx in enumerate(indices):
                result[idx, 8] = ranks[j]

        # 10. delivery_pct_rank (universe-wide)
        result[:, 9] = _percentile_rank(del_arr)

        return result


def _percentile_rank(values: np.ndarray) -> np.ndarray:
    """Compute percentile rank (0 to 1) for each element."""
    n = len(values)
    if n <= 1:
        return np.full(n, 0.5)
    order = np.argsort(np.argsort(values))
    return order / (n - 1)


def _quintile(values: np.ndarray) -> np.ndarray:
    """Assign quintile 1-5 based on value (1=lowest, 5=highest)."""
    n = len(values)
    if n < 5:
        return np.clip(np.arange(1, n + 1), 1, 5).astype(np.float64)
    ranks = _percentile_rank(values)
    return np.clip(np.floor(ranks * 5) + 1, 1, 5)
