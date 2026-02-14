"""Model validation + PSI drift check using chetak-features."""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from chetak_features.drift import compute_psi

logger = logging.getLogger(__name__)


class ModelValidator:
    """Validate trained models before deployment."""

    def validate_model(
        self,
        model: Any,
        test_features: np.ndarray,
        test_labels: np.ndarray,
    ) -> dict:
        """Run validation checks on a trained model.

        Returns a dict with validation metrics and a pass/fail verdict.
        """
        if not hasattr(model, "predict"):
            return {"valid": False, "reason": "Model has no predict method"}

        try:
            predictions = model.predict(test_features)
        except Exception as e:
            return {"valid": False, "reason": f"Prediction failed: {e}"}

        # Basic metrics
        accuracy = (
            float(np.mean(predictions == test_labels)) if len(test_labels) > 0 else 0.0
        )

        result = {
            "valid": accuracy > 0.5,  # Minimum acceptable accuracy
            "accuracy": accuracy,
            "test_size": len(test_labels),
            "predictions_shape": list(predictions.shape),
        }

        if accuracy <= 0.5:
            result["reason"] = f"Accuracy {accuracy:.3f} below threshold 0.5"

        return result

    def check_drift(
        self,
        reference: np.ndarray,
        current: np.ndarray,
        threshold: float = 0.2,
    ) -> dict:
        """Check for feature distribution drift using PSI.

        Uses chetak_features.drift.compute_psi for the calculation.
        """
        n_features = reference.shape[1] if reference.ndim > 1 else 1
        drifted_features = []
        psi_values = []

        for i in range(n_features):
            ref_col = reference[:, i] if reference.ndim > 1 else reference
            cur_col = current[:, i] if current.ndim > 1 else current
            psi = compute_psi(ref_col, cur_col)
            psi_values.append(psi)
            if psi > threshold:
                drifted_features.append(i)

        return {
            "drift_detected": len(drifted_features) > 0,
            "drifted_features": drifted_features,
            "psi_values": psi_values,
            "threshold": threshold,
            "max_psi": max(psi_values) if psi_values else 0.0,
        }
