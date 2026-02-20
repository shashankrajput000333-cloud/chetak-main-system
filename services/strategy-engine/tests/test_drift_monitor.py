"""Tests for DriftMonitor -- live feature drift detection."""
from __future__ import annotations

import numpy as np
import pytest

from src.ml.drift_monitor import DriftMonitor


class TestDriftMonitorInit:
    def test_default_state(self):
        m = DriftMonitor()
        assert not m.is_active
        assert m.penalty == 1.0
        assert m.last_psi_scores == {}

    def test_set_reference(self):
        m = DriftMonitor()
        ref = np.random.randn(100, 11).astype(np.float32)
        m.set_reference(ref)
        assert m.is_active

    def test_reject_small_reference(self):
        m = DriftMonitor()
        ref = np.random.randn(5, 11).astype(np.float32)
        m.set_reference(ref)
        assert not m.is_active

    def test_reject_1d_reference(self):
        m = DriftMonitor()
        ref = np.random.randn(100).astype(np.float32)
        m.set_reference(ref)
        assert not m.is_active


class TestDriftMonitorObserve:
    def test_no_reference_returns_1(self):
        m = DriftMonitor()
        features = np.random.randn(11).astype(np.float32)
        assert m.observe(features) == 1.0

    def test_stable_distribution_no_penalty(self):
        """Same distribution -> PSI ≈ 0 -> penalty = 1.0."""
        m = DriftMonitor(check_interval=200, buffer_size=1000)
        rng = np.random.default_rng(42)
        # Large reference for stable PSI estimates
        ref = rng.standard_normal((2000, 11)).astype(np.float32)
        m.set_reference(ref)

        # Feed 500 observations from same distribution
        for _ in range(500):
            features = rng.standard_normal(11).astype(np.float32)
            penalty = m.observe(features)

        # After 500 obs with large reference -> stable PSI -> no penalty
        assert penalty == 1.0

    def test_shifted_distribution_detects_drift(self):
        """Shifted distribution -> high PSI -> penalty < 1.0."""
        m = DriftMonitor(check_interval=50, buffer_size=200)
        rng = np.random.default_rng(42)

        # Reference: centered at 0
        ref = rng.standard_normal((200, 11)).astype(np.float32)
        m.set_reference(ref)

        # Live: shifted by +5 (massive drift)
        for _ in range(100):
            features = (rng.standard_normal(11) + 5.0).astype(np.float32)
            penalty = m.observe(features)

        assert penalty < 1.0

    def test_buffer_does_not_grow_unbounded(self):
        m = DriftMonitor(check_interval=10, buffer_size=50)
        ref = np.random.randn(100, 11).astype(np.float32)
        m.set_reference(ref)

        for _ in range(200):
            m.observe(np.random.randn(11).astype(np.float32))

        assert len(m._buffer) == 50


class TestDriftMonitorReset:
    def test_reset_clears_state(self):
        m = DriftMonitor(check_interval=10, buffer_size=50)
        ref = np.random.randn(100, 11).astype(np.float32)
        m.set_reference(ref)

        for _ in range(50):
            m.observe(np.random.randn(11).astype(np.float32))

        m.reset()
        assert m.penalty == 1.0
        assert m.last_psi_scores == {}
        assert len(m._buffer) == 0
        # Reference is still set
        assert m.is_active
