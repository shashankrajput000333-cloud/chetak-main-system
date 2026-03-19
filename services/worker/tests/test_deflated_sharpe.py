"""Tests for Deflated Sharpe Ratio.

QCLAW: Q-Logic layer test (pure math).
"""
from __future__ import annotations

import numpy as np


def test_dsr_penalizes_multiple_trials() -> None:
    """DSR should decrease with more trials (multiple testing penalty)."""
    from src.ml.deflated_sharpe import deflated_sharpe_ratio

    rng = np.random.default_rng(42)
    returns = rng.standard_normal(252) * 0.01 + 0.0003

    dsr_1 = deflated_sharpe_ratio(returns, n_trials=1)
    dsr_100 = deflated_sharpe_ratio(returns, n_trials=100)
    assert dsr_100 < dsr_1, "DSR should decrease with more trials"


def test_dsr_penalizes_fat_tails() -> None:
    """Fat-tailed returns should have lower DSR than normal returns."""
    from src.ml.deflated_sharpe import deflated_sharpe_ratio

    rng = np.random.default_rng(42)
    # Use strong positive mean so DSR is non-zero for both
    normal = rng.standard_normal(500) * 0.01 + 0.001
    fat_tail = rng.standard_t(df=3, size=500) * 0.01
    fat_tail = fat_tail / fat_tail.std() * normal.std()
    fat_tail += normal.mean() - fat_tail.mean()

    dsr_normal = deflated_sharpe_ratio(normal, n_trials=1)
    dsr_fat = deflated_sharpe_ratio(fat_tail, n_trials=1)
    # Fat tails increase SR variance → lower DSR (may both be 0 with many trials)
    assert dsr_fat <= dsr_normal, f"Fat tails DSR={dsr_fat} should be <= normal DSR={dsr_normal}"


def test_dsr_between_0_and_1() -> None:
    """DSR should be a probability in [0, 1]."""
    from src.ml.deflated_sharpe import deflated_sharpe_ratio

    rng = np.random.default_rng(42)
    returns = rng.standard_normal(252) * 0.01 + 0.0002
    dsr = deflated_sharpe_ratio(returns, n_trials=5)
    assert 0.0 <= dsr <= 1.0


def test_sharpe_ratio_basic() -> None:
    """Sharpe ratio of known returns."""
    from src.ml.deflated_sharpe import sharpe_ratio

    # Constant positive returns → high Sharpe
    returns = np.full(252, 0.001)
    sr = sharpe_ratio(returns)
    assert sr > 5.0  # Very high for constant returns


def test_dsr_short_returns_zero() -> None:
    """Too few returns → DSR = 0."""
    from src.ml.deflated_sharpe import deflated_sharpe_ratio

    returns = np.array([0.01, -0.01, 0.02])
    assert deflated_sharpe_ratio(returns) == 0.0
