"""AnomalyDetector -- multivariate outlier detection on feature vectors.

Uses Mahalanobis distance to detect outlier feature vectors that may
indicate data glitches, model extrapolation, or flash-crash conditions.

When a feature vector is anomalous (distance > threshold), the detector
returns a penalty factor that the caller uses to reduce signal
confidence.  This prevents spurious signals from propagating to the
order pipeline.

Design:
  * Pure Q-Logic -- no infrastructure imports
  * Rolling covariance estimated from the last N observations
  * Warmup period: no detection until >= min_samples collected
  * Prometheus counter for anomaly events

Usage::

    detector = AnomalyDetector(threshold_sigma=3.0, min_samples=200)
    penalty = detector.check(feature_vector)
    # 1.0 = normal, 0.5 = anomalous
"""

from __future__ import annotations

import logging

import numpy as np

from ..metrics import ANOMALIES_DETECTED

logger = logging.getLogger(__name__)

# Default threshold: for 8 normalized features, chi2(8) p99 ≈ sqrt(20.09) ≈ 4.5
# Use 4.5 as a dimensionality-aware default
_DEFAULT_THRESHOLD = 4.5

# Minimum observations before detection activates
_DEFAULT_MIN_SAMPLES = 200

# Rolling window size for covariance estimation
_DEFAULT_WINDOW = 1000

# Confidence penalty for anomalous vectors
_ANOMALY_PENALTY = 0.5


class AnomalyDetector:
    """Mahalanobis-distance outlier detector for feature vectors.

    Maintains a rolling covariance matrix and mean vector.  On each
    ``check()`` call, computes the Mahalanobis distance of the new
    observation and returns a penalty if anomalous.
    """

    def __init__(
        self,
        threshold_sigma: float = _DEFAULT_THRESHOLD,
        min_samples: int = _DEFAULT_MIN_SAMPLES,
        window_size: int = _DEFAULT_WINDOW,
    ) -> None:
        self._threshold = threshold_sigma
        self._min_samples = min_samples
        self._window_size = window_size

        self._buffer: list[np.ndarray] = []
        self._mean: np.ndarray | None = None
        self._inv_cov: np.ndarray | None = None
        self._obs_count: int = 0
        self._anomaly_count: int = 0

    # ── Public API ────────────────────────────────────────────────────

    def check(self, features: np.ndarray) -> float:
        """Check a feature vector for anomalies.

        Args:
            features: 1-D float array of feature values.

        Returns:
            Penalty multiplier: 1.0 (normal) or 0.5 (anomalous).
        """
        features = np.asarray(features, dtype=np.float64)

        # Replace NaN with 0 (safe default for distance calc)
        features = np.nan_to_num(features, nan=0.0)

        # Add to rolling buffer
        self._buffer.append(features)
        if len(self._buffer) > self._window_size:
            self._buffer.pop(0)
        self._obs_count += 1

        # Warmup: recompute stats periodically
        if self._obs_count < self._min_samples:
            return 1.0

        # Recompute covariance every min_samples observations
        if self._inv_cov is None or self._obs_count % self._min_samples == 0:
            self._update_stats()

        if self._inv_cov is None:
            return 1.0

        # Mahalanobis distance
        distance = self._mahalanobis(features)

        if distance > self._threshold:
            self._anomaly_count += 1
            ANOMALIES_DETECTED.inc()
            logger.warning(
                "Anomalous feature vector: Mahalanobis=%.2f > %.1f (count=%d)",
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
        return self._inv_cov is not None

    # ── Internal ──────────────────────────────────────────────────────

    def _update_stats(self) -> None:
        """Recompute mean and inverse covariance from buffer."""
        if len(self._buffer) < self._min_samples:
            return

        data = np.array(self._buffer, dtype=np.float64)
        self._mean = np.mean(data, axis=0)
        cov = np.cov(data, rowvar=False)

        # Regularize: add small diagonal to prevent singular matrix
        cov += np.eye(cov.shape[0]) * 1e-6

        try:
            self._inv_cov = np.linalg.inv(cov)
        except np.linalg.LinAlgError:
            logger.warning("Covariance matrix is singular -- anomaly detection disabled")
            self._inv_cov = None

    def _mahalanobis(self, x: np.ndarray) -> float:
        """Compute Mahalanobis distance of x from the distribution."""
        diff = x - self._mean
        left = diff @ self._inv_cov
        dist_sq = left @ diff
        # Clamp to avoid sqrt of negative (numerical precision)
        return float(np.sqrt(max(0.0, dist_sq)))

    def reset(self) -> None:
        """Clear all state."""
        self._buffer.clear()
        self._mean = None
        self._inv_cov = None
        self._obs_count = 0
        self._anomaly_count = 0
