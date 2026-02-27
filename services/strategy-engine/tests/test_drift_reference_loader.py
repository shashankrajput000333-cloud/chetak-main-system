"""Tests for DriftReferenceLoader — serialize/deserialize reference data."""
from __future__ import annotations

import numpy as np

from src.ml.drift_reference_loader import DriftReferenceLoader


class TestDriftReferenceLoader:
    def test_serialize_deserialize_roundtrip(self):
        """Save and reload preserves shape and values."""
        loader = DriftReferenceLoader()
        features = np.random.randn(500, 8).astype(np.float32)
        blob = loader.serialize(features)
        restored = loader.deserialize(blob)
        assert restored.shape == (500, 8)
        np.testing.assert_array_almost_equal(features, restored, decimal=5)

    def test_deserialize_none_returns_none(self):
        loader = DriftReferenceLoader()
        assert loader.deserialize(None) is None

    def test_serialize_empty_array(self):
        loader = DriftReferenceLoader()
        features = np.array([], dtype=np.float32).reshape(0, 8)
        blob = loader.serialize(features)
        restored = loader.deserialize(blob)
        assert restored.shape == (0, 8)

    def test_min_samples_constant(self):
        assert DriftReferenceLoader.MIN_SAMPLES == 200
