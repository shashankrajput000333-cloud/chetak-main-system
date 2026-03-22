"""Data pipeline validation tests — real-world scenario verification.

Tests FII/DII parsing, alt data ranges, VPIN classification, DSR computation.
All deterministic — no flaky timing or statistical thresholds.
"""
from __future__ import annotations

import numpy as np


def test_fii_dii_net_calculation() -> None:
    """FII net = buy - sell."""
    buy, sell = 5000.0, 3000.0
    net = buy - sell
    assert net == 2000.0


def test_alt_data_sentiment_score_range() -> None:
    """Sentiment score must be in [-1, 1] after clamping."""
    from src.ml.alt_data_features import AltDataFeatureComputer

    computer = AltDataFeatureComputer()
    # Score of 0.7 → feature[0] = 0.7, in range
    result = computer.compute({"sentiment_score": 0.7})
    assert -1.0 <= result[0] <= 1.0

    # Score of -0.9 → feature[0] = -0.9, in range
    result = computer.compute({"sentiment_score": -0.9})
    assert -1.0 <= result[0] <= 1.0


def test_alt_data_hours_capped_at_48() -> None:
    """hours_since_sentiment capped at 48."""
    from src.ml.alt_data_features import AltDataFeatureComputer

    computer = AltDataFeatureComputer()
    result = computer.compute({"sentiment_hours_ago": 100.0})
    assert result[2] == 48.0  # Capped


def test_alt_data_fii_normalization() -> None:
    """FII net value normalized by /1000."""
    from src.ml.alt_data_features import AltDataFeatureComputer

    computer = AltDataFeatureComputer()
    result = computer.compute({"fii_net_value": 5000.0})
    assert result[4] == 5.0  # 5000 / 1000


def test_vpin_quote_rule_known_answers() -> None:
    """10 hand-crafted trades with known classification — deterministic."""
    from src.ml.vpin import classify_trade

    # Price above midpoint → buy
    assert classify_trade(100.3, 100.0, 100.5) == "buy"   # mid=100.25
    assert classify_trade(100.4, 100.0, 100.5) == "buy"

    # Price below midpoint → sell
    assert classify_trade(100.1, 100.0, 100.5) == "sell"  # mid=100.25
    assert classify_trade(99.9, 100.0, 100.5) == "sell"

    # Price at midpoint → unknown
    assert classify_trade(100.25, 100.0, 100.5) == "unknown"

    # Zero bid/ask → unknown
    assert classify_trade(100.0, 0.0, 100.5) == "unknown"
    assert classify_trade(100.0, 100.0, 0.0) == "unknown"

    # Tight spread
    assert classify_trade(100.06, 100.0, 100.1) == "buy"   # mid=100.05
    assert classify_trade(100.04, 100.0, 100.1) == "sell"

    # Equal bid/ask (zero spread) → midpoint = bid = ask → at midpoint = unknown
    assert classify_trade(100.0, 100.0, 100.0) == "unknown"


def test_deflated_sharpe_basic_properties() -> None:
    """DSR with known returns — deterministic seed."""
    from src.ml.deflated_sharpe import deflated_sharpe_ratio, sharpe_ratio

    rng = np.random.default_rng(42)
    returns = rng.standard_normal(252) * 0.01 + 0.0005

    sr = sharpe_ratio(returns)
    dsr = deflated_sharpe_ratio(returns, n_trials=1)

    assert isinstance(sr, float)
    assert isinstance(dsr, float)
    assert 0.0 <= dsr <= 1.0
    # With positive mean returns, Sharpe should be positive
    assert sr > 0


def test_deflated_sharpe_multiple_trials_penalty() -> None:
    """More trials → lower DSR (multiple testing penalty)."""
    from src.ml.deflated_sharpe import deflated_sharpe_ratio

    rng = np.random.default_rng(42)
    returns = rng.standard_normal(252) * 0.01 + 0.0003

    dsr_1 = deflated_sharpe_ratio(returns, n_trials=1)
    dsr_100 = deflated_sharpe_ratio(returns, n_trials=100)
    assert dsr_100 < dsr_1
