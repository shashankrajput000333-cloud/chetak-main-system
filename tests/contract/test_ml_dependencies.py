"""Contract tests for ML dependency availability.

Verifies ML training libraries are listed in requirements-ml.txt
and the guru Dockerfile installs them. These tests run without Docker —
they check configuration files, not runtime imports.

Runtime import tests (xgboost, lightgbm, catboost) skip locally if libs
are not installed — they pass in Docker guru container.
"""
from __future__ import annotations

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
REQUIREMENTS_ML = REPO_ROOT / "services" / "worker" / "requirements-ml.txt"
DOCKERFILE_ML = REPO_ROOT / "services" / "worker" / "Dockerfile.ml"


class TestMLRequirements:
    """Verify ML libraries are declared in requirements-ml.txt."""

    def setup_method(self):
        self.content = REQUIREMENTS_ML.read_text()

    def test_xgboost_in_requirements(self):
        assert "xgboost" in self.content

    def test_lightgbm_in_requirements(self):
        assert "lightgbm" in self.content

    def test_catboost_in_requirements(self):
        assert "catboost" in self.content

    def test_scikit_learn_in_requirements(self):
        assert "scikit-learn" in self.content or "sklearn" in self.content

    def test_optuna_in_requirements(self):
        assert "optuna" in self.content

    def test_hmmlearn_in_requirements(self):
        """hmmlearn for regime detection."""
        assert "hmmlearn" in self.content


class TestMLDockerfile:
    """Verify guru Dockerfile installs ML requirements."""

    def setup_method(self):
        self.content = DOCKERFILE_ML.read_text()

    def test_installs_requirements_ml(self):
        assert "requirements-ml.txt" in self.content

    def test_installs_libgomp(self):
        """OpenMP runtime required by XGBoost/LightGBM."""
        assert "libgomp" in self.content

    def test_uses_deps_base(self):
        assert "deps-base" in self.content

    def test_ml_training_queue(self):
        """Guru container must consume ml_training queue."""
        assert "ml_training" in self.content

    def test_concurrency_1(self):
        """ML training should be single-concurrent (GPU/memory intensive)."""
        assert "concurrency=1" in self.content or "concurrency 1" in self.content


class TestMLImports:
    """Runtime import tests — skip if libs not installed locally."""

    def test_xgboost_importable(self):
        pytest.importorskip("xgboost")

    def test_lightgbm_importable(self):
        pytest.importorskip("lightgbm")

    def test_catboost_importable(self):
        pytest.importorskip("catboost")

    def test_sklearn_importable(self):
        pytest.importorskip("sklearn")

    def test_optuna_importable(self):
        pytest.importorskip("optuna")
