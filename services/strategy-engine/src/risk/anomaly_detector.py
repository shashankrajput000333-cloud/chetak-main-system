"""AnomalyDetector -- per-symbol multivariate outlier detection.

Uses Mahalanobis distance to detect outlier feature vectors that may
indicate data glitches, model extrapolation, or flash-crash conditions.

When a feature vector is anomalous (distance > threshold), the detector
returns a penalty factor that the caller uses to reduce signal
confidence.  This prevents spurious signals from propagating to the
order pipeline.

Design:
  * Pure Q-Logic -- no infrastructure imports
  * **Per-symbol** rolling covariance -- each symbol has its own
    distribution (different price levels, volatility profiles, and
    feature scales make a single global covariance meaningless)
  * Auto-calibrated threshold from chi-squared p99 quantile when no
    explicit threshold is provided (adapts to feature dimensionality)
  * Proportional regularization (5% of avg variance) instead of fixed
    1e-6 -- stable across different feature scales
  * Warmup period: no detection until >= min_samples collected per symbol
  * Prometheus counter for anomaly events

Usage::

    detector = AnomalyDetector(min_samples=500)
    penalty = detector.check(feature_vector, symbol="NSE:RELIANCE")
    # 1.0 = normal, 0.5 = anomalous
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np

from ..metrics import ANOMALIES_DETECTED

logger = logging.getLogger(__name__)

# Minimum observations per symbol before detection activates.
# For D-dimensional features, covariance estimation needs at least 5-10x D
# samples for stability.  500 is conservative for 8D (62.5x).
_DEFAULT_MIN_SAMPLES = 500

# Rolling window size for covariance estimation
_DEFAULT_WINDOW = 1000

# Confidence penalty for anomalous vectors
_ANOMALY_PENALTY = 0.5

# chi2.ppf(0.99, D) -> sqrt() lookup table for D=1..20.
# Pre-computed to avoid scipy dependency.  Used to auto-calibrate
# threshold based on feature dimensionality.
_CHI2_P99_SQRT: dict[int, float] = {
    1: 2.58, 2: 3.03, 3: 3.37, 4: 3.64, 5: 3.88,
    6: 4.10, 7: 4.30, 8: 4.48, 9: 4.66, 10: 4.82,
    11: 4.97, 12: 5.12, 13: 5.26, 14: 5.40, 15: 5.53,
    16: 5.66, 17: 5.78, 18: 5.90, 19: 6.02, 20: 6.13,
}


def _auto_threshold(ndim: int) -> float:
    """Compute Mahalanobis distance threshold for the given dimensionality.

    Returns sqrt(chi2.ppf(0.99, ndim)) -- the 99th percentile of the
    chi-squared distribution with ndim degrees of freedom, square-rooted
    to match the Mahalanobis distance scale.
    """
    if ndim in _CHI2_P99_SQRT:
        return _CHI2_P99_SQRT[ndim]
    # Wilson-Hilferty approximation for ndim > 20
    z = 2.326  # z for p=0.99
    ratio = 2.0 / (9.0 * ndim)
    x = ndim * (1.0 - ratio + z * ratio**0.5) ** 3
    return float(np.sqrt(max(0.0, x)))


@dataclass
class _SymbolState:
    """Per-symbol rolling statistics for anomaly detection."""

    buffer: list[np.ndarray] = field(default_factory=list)
    mean: np.ndarray | None = None
    inv_cov: np.ndarray | None = None
    obs_count: int = 0


class AnomalyDetector:
    """Per-symbol Mahalanobis-distance outlier detector for feature vectors.

    Each symbol maintains its own rolling buffer and covariance matrix.
    This prevents cross-symbol distribution mixing that makes a single
    global covariance meaningless (e.g., RELIANCE at Rs 3000 vs TCS at
    Rs 4000 have different MACD histogram and BB bandwidth scales).

    The threshold is auto-computed from the chi-squared p99 quantile
    for the feature dimensionality on the first ``check()`` call,
    unless an explicit threshold is provided.
    """

    def __init__(
        self,
        threshold_sigma: float | None = None,
        min_samples: int = _DEFAULT_MIN_SAMPLES,
        window_size: int = _DEFAULT_WINDOW,
    ) -> None:
        self._explicit_threshold = threshold_sigma
        self._threshold: float | None = threshold_sigma
        self._min_samples = min_samples
        self._window_size = window_size

        self._symbols: dict[str, _SymbolState] = {}
        self._anomaly_count: int = 0

    # ── Public API ────────────────────────────────────────────────────

    def check(self, features: np.ndarray, *, symbol: str = "") -> float:
        """Check a feature vector for anomalies.

        Args:
            features: 1-D float array of feature values.
            symbol: Trading symbol (e.g. ``"NSE:RELIANCE"``).  Each
                symbol maintains its own distribution statistics.

        Returns:
            Penalty multiplier: 1.0 (normal) or 0.5 (anomalous).
        """
        features = np.asarray(features, dtype=np.float64)

        # Replace NaN with 0 (safe default for distance calc)
        features = np.nan_to_num(features, nan=0.0)

        # Auto-compute threshold from dimensionality on first call
        if self._threshold is None:
            self._threshold = _auto_threshold(len(features))
            logger.info(
                "Anomaly threshold auto-set to %.2f for %dD features",
                self._threshold, len(features),
            )

        # Per-symbol state
        state = self._symbols.get(symbol)
        if state is None:
            state = _SymbolState()
            self._symbols[symbol] = state

        # Add to rolling buffer
        state.buffer.append(features)
        if len(state.buffer) > self._window_size:
            state.buffer.pop(0)
        state.obs_count += 1

        # Warmup: need enough data for this specific symbol
        if state.obs_count < self._min_samples:
            return 1.0

        # Recompute covariance periodically
        if state.inv_cov is None or state.obs_count % self._min_samples == 0:
            self._update_stats(state)

        if state.inv_cov is None:
            return 1.0

        # Mahalanobis distance
        distance = self._mahalanobis(features, state)

        if distance > self._threshold:
            self._anomaly_count += 1
            ANOMALIES_DETECTED.inc()
            logger.warning(
                "Anomalous feature vector [%s]: Mahalanobis=%.2f > %.1f (count=%d)",
                symbol,
                distance,
                self._threshold,
                self._anomaly_count,
            )
            return _ANOMALY_PENALTY

        return 1.0

    # ── Properties ────────────────────────────────────────────────────

    @property
    def anomaly_count(self) -> int:
        return self._anomaly_count

    @property
    def is_warmed_up(self) -> bool:
        """True if at least one symbol has a valid covariance matrix."""
        return any(s.inv_cov is not None for s in self._symbols.values())

    @property
    def total_observations(self) -> int:
        """Total observations across all symbols."""
        return sum(s.obs_count for s in self._symbols.values())

    @property
    def tracked_symbols(self) -> int:
        """Number of symbols currently tracked."""
        return len(self._symbols)

    # ── Internal ──────────────────────────────────────────────────────

    def _update_stats(self, state: _SymbolState) -> None:
        """Recompute mean and inverse covariance from buffer."""
        if len(state.buffer) < self._min_samples:
            return

        data = np.array(state.buffer, dtype=np.float64)
        state.mean = np.mean(data, axis=0)
        cov = np.cov(data, rowvar=False)

        # Handle 1-D edge case (cov is scalar, not matrix)
        if cov.ndim == 0:
            cov = np.array([[float(cov)]])

        # Proportional regularization: 5% of average variance.
        # This scales with the data magnitude (unlike a fixed 1e-6)
        # and prevents ill-conditioned matrices when some features
        # have very low variance.
        p = cov.shape[0]
        avg_var = np.trace(cov) / p
        reg = max(1e-4, 0.05 * avg_var)
        cov += np.eye(p) * reg

        try:
            state.inv_cov = np.linalg.inv(cov)
        except np.linalg.LinAlgError:
            logger.warning("Covariance matrix singular for symbol -- skipping")
            state.inv_cov = None

    @staticmethod
    def _mahalanobis(x: np.ndarray, state: _SymbolState) -> float:
        """Compute Mahalanobis distance of x from the symbol's distribution."""
        diff = x - state.mean
        left = diff @ state.inv_cov
        dist_sq = left @ diff
        # Clamp to avoid sqrt of negative (numerical precision)
        return float(np.sqrt(max(0.0, dist_sq)))

    def reset(self) -> None:
        """Clear all per-symbol state (called daily at pre-market)."""
        self._symbols.clear()
        self._anomaly_count = 0
        # Keep threshold -- dimensionality doesn't change across days
