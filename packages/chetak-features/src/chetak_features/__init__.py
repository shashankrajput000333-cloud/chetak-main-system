"""Shared FeatureRegistry + FeatureComputer for Chetak Trading Platform.

CRITICAL: Version bumps trigger CI parity test (test_parity.py).
Pod 6 (online) and Pod 7 (offline) MUST produce identical feature vectors.
"""

from chetak_features.compute import FeatureComputer
from chetak_features.registry import CORE_FEATURES, FeatureCategory, FeatureDefinition, FeatureRegistry

__all__ = [
    "FeatureDefinition",
    "FeatureCategory",
    "FeatureRegistry",
    "CORE_FEATURES",
    "FeatureComputer",
]
