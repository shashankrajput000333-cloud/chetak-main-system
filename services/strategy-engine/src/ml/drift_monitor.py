"""DriftMonitor -- live feature drift detection using PSI.

Monitors the distribution of live feature vectors against a training
reference distribution.  When drift is detected (PSI > threshold), the
monitor:
  1. Emits a Prometheus gauge per feature
  2. Returns a ``drift_penalty`` factor (0.0-1.0) that can be used to
     reduce ML weight in the :class:`SignalAggregator`

The reference distribution is stored by the training pipeline in
``ml:model:{model_type}:ref_distribution`` as a JSON-serialised numpy
array.  If no reference is available, the monitor is a no-op.

Usage::

    monitor = DriftMonitor(check_interval=100)
    monitor.set_reference(training_features)  # (N, F) array

    # On every inference
    penalty = monitor.observe(feature_vector)
    # penalty = 1.0 (no drift) .. 0.1 (severe drift)
"""

from __future__ import annotations

import logging

import numpy as np
from chetak_features.drift import PSI_NORMAL, PSI_WARNING, classify_psi, compute_psi
from chetak_features.registry import CORE_FEATURES

from ..metrics import ML_FEATURE_DRIFT

logger = logging.getLogger(__name__)

# How many observations to buffer before computing drift
_DEFAULT_CHECK_INTERVAL = 100

# Rolling buffer size for current distribution
_DEFAULT_BUFFER_SIZE = 500

# Penalty applied when drift severity >= "moderate"
_SEVERE_PENALTY = 0.1

# Penalty applied when drift severity == "warning"
_WARNING_PENALTY = 0.5


class DriftMonitor:
    """Live feature drift detection via PSI.

    Collects live feature vectors into a rolling buffer and periodically
    computes PSI against the training reference.  The ``observe`` method
    returns a penalty multiplier in [0.1, 1.0] that the caller can use
    to scale down ML confidence.
    """

    def __init__(
        self,
        check_interval: int = _DEFAULT_CHECK_INTERVAL,
        buffer_size: int = _DEFAULT_BUFFER_SIZE,
    ) -> None:
        self._check_interval = max(1, check_interval)
        self._buffer_size = buffer_size

        # Reference distribution from training (N, F) float32
        self._reference: np.ndarray | None = None

        # Rolling buffer of live feature vectors
        self._buffer: list[np.ndarray] = []
        self._obs_count: int = 0

        # Last computed drift scores per feature
        self._last_psi: dict[str, float] = {}
        self._last_penalty: float = 1.0

    # ── Configuration ─────────────────────────────────────────────────

    def set_reference(self, reference: np.ndarray) -> None:
        """Set the training reference distribution.

        Args:
            reference: (N, F) array of training feature vectors.
        """
        if reference.ndim != 2 or reference.shape[0] < 20:
            logger.warning("Invalid reference shape %s -- drift monitor disabled", reference.shape)
            return
        self._reference = reference.astype(np.float32)
        logger.info("Drift monitor: reference set with %d samples, %d features", *reference.shape)

    @property
    def is_active(self) -> bool:
        return self._reference is not None

    # ── Observe ───────────────────────────────────────────────────────

    def observe(self, features: np.ndarray) -> float:
        """Record one feature vector and return drift penalty.

        Returns:
            Penalty multiplier in [0.1, 1.0].  1.0 = no drift.
        """
        if self._reference is None:
            return 1.0

        # Add to rolling buffer
        self._buffer.append(features.astype(np.float32))
        if len(self._buffer) > self._buffer_size:
            self._buffer.pop(0)

        self._obs_count += 1

        # Check drift every N observations
        if self._obs_count % self._check_interval == 0 and len(self._buffer) >= self._check_interval:
            self._compute_drift()

        return self._last_penalty

    # ── Internal ──────────────────────────────────────────────────────

    def _compute_drift(self) -> None:
        """Compute PSI for each feature and update penalty."""
        current = np.array(self._buffer, dtype=np.float32)
        n_features = min(current.shape[1], self._reference.shape[1], len(CORE_FEATURES))

        max_psi = 0.0
        drifted_count = 0

        for i in range(n_features):
            ref_col = self._reference[:, i]
            cur_col = current[:, i]

            # Remove NaN
            ref_valid = ref_col[~np.isnan(ref_col)]
            cur_valid = cur_col[~np.isnan(cur_col)]

            if len(ref_valid) < 10 or len(cur_valid) < 10:
                continue

            psi = compute_psi(ref_valid, cur_valid)
            feature_name = CORE_FEATURES[i].name if i < len(CORE_FEATURES) else f"feature_{i}"
            self._last_psi[feature_name] = psi

            # Prometheus gauge
            ML_FEATURE_DRIFT.labels(feature=feature_name).set(psi)

            if psi > max_psi:
                max_psi = psi
            if psi > PSI_WARNING:
                drifted_count += 1

        # Compute penalty
        severity = classify_psi(max_psi)
        if severity == "critical" or severity == "moderate":
            self._last_penalty = _SEVERE_PENALTY
        elif severity == "warning" or drifted_count >= 3:
            self._last_penalty = _WARNING_PENALTY
        else:
            self._last_penalty = 1.0

        if self._last_penalty < 1.0:
            logger.warning(
                "Feature drift detected: max_psi=%.3f severity=%s drifted=%d/%d penalty=%.1f",
                max_psi,
                severity,
                drifted_count,
                n_features,
                self._last_penalty,
            )

    # ── Query ─────────────────────────────────────────────────────────

    @property
    def last_psi_scores(self) -> dict[str, float]:
        """Last computed PSI per feature."""
        return dict(self._last_psi)

    @property
    def penalty(self) -> float:
        """Current drift penalty multiplier."""
        return self._last_penalty

    def reset(self) -> None:
        """Clear buffer and reset state."""
        self._buffer.clear()
        self._obs_count = 0
        self._last_psi.clear()
        self._last_penalty = 1.0
