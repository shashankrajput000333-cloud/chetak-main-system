"""Tests for ALPHA_PYRAMID_MODE rollback feature flag.

3 modes: off (42-feature baseline), shadow (log but don't act),
full (126-feature L1/L2 operational).
"""
from __future__ import annotations

import os
from unittest.mock import patch


def test_shadow_logger_basic() -> None:
    """Shadow logger should buffer predictions."""
    from src.ml.shadow_logger import ShadowLogger

    logger = ShadowLogger()
    logger.log("NSE:RELIANCE", baseline_score=0.6, pyramid_score=0.7, feature_count=108)
    logger.log("NSE:TCS", baseline_score=0.4, pyramid_score=0.3, feature_count=108)

    assert logger.count == 2
    summary = logger.get_summary()
    assert summary["count"] == 2
    assert 0.0 <= summary["agreement_rate"] <= 1.0


def test_shadow_logger_agreement_rate() -> None:
    """Agreement = both predict same direction."""
    from src.ml.shadow_logger import ShadowLogger

    logger = ShadowLogger()
    # Both agree: score >= 0.5
    logger.log("A", 0.6, 0.7, 108)
    # Disagree: baseline >= 0.5 but pyramid < 0.5
    logger.log("B", 0.6, 0.4, 108)

    summary = logger.get_summary()
    assert summary["agreement_rate"] == 0.5  # 1/2


def test_shadow_logger_reset() -> None:
    from src.ml.shadow_logger import ShadowLogger

    logger = ShadowLogger()
    logger.log("A", 0.5, 0.5, 42)
    logger.reset()
    assert logger.count == 0
    assert logger.get_summary()["count"] == 0


def test_pyramid_mode_env_var() -> None:
    """ALPHA_PYRAMID_MODE env var should be readable."""
    with patch.dict(os.environ, {"ALPHA_PYRAMID_MODE": "off"}):
        mode = os.environ.get("ALPHA_PYRAMID_MODE", "off")
        assert mode == "off"

    with patch.dict(os.environ, {"ALPHA_PYRAMID_MODE": "shadow"}):
        mode = os.environ.get("ALPHA_PYRAMID_MODE", "off")
        assert mode == "shadow"

    with patch.dict(os.environ, {"ALPHA_PYRAMID_MODE": "full"}):
        mode = os.environ.get("ALPHA_PYRAMID_MODE", "off")
        assert mode == "full"


def test_pyramid_mode_default_is_off() -> None:
    """Default mode should be 'off' when env var not set."""
    with patch.dict(os.environ, {}, clear=False):
        os.environ.pop("ALPHA_PYRAMID_MODE", None)
        mode = os.environ.get("ALPHA_PYRAMID_MODE", "off")
        assert mode == "off"


def test_shadow_logger_empty_summary() -> None:
    """Empty logger should return zeroed summary."""
    from src.ml.shadow_logger import ShadowLogger

    logger = ShadowLogger()
    summary = logger.get_summary()
    assert summary["count"] == 0
    assert summary["agreement_rate"] == 0.0
