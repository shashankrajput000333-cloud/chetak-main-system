"""CRITICAL: online vs offline byte-identical output test.

Pod 6 (FeatureComputer.compute single-tick) and Pod 7
(FeatureComputer.compute_batch) MUST produce identical results
for the same inputs. This test verifies that property.
"""

import numpy as np

from chetak_features.compute import FeatureComputer


def _sample_indicators() -> dict[str, float]:
    """Return a sample indicator dict with all 18 features."""
    return {
        "rsi_14": 55.0,
        "macd": 0.5,
        "macd_signal": 0.3,
        "macd_histogram": 0.2,
        "ema_9_ratio": 1.002,
        "ema_21_ratio": 0.998,
        "sma_20_ratio": 1.001,
        "sma_50_ratio": 0.995,
        "bb_position": 0.65,
        "atr_14_pct": 1.2,
        "volume_ratio": 1.5,
        "doji_score": 0.0,
        "engulfing_score": 0.0,
        "support_distance": 2.1,
        "resistance_distance": 3.5,
        "bid_ask_imbalance": 0.15,
        "trade_flow_ratio": 0.55,
        "spread_pct": 0.03,
    }


def test_online_offline_parity() -> None:
    """Single-tick compute() and batch compute_batch() produce identical bytes."""
    fc = FeatureComputer(include_pattern=True, include_orderflow=True)
    indicators = _sample_indicators()
    price = 2456.75

    # Online (Pod 6 path)
    online_vec = fc.compute(indicators, price)
    assert online_vec is not None

    # Offline (Pod 7 path)
    batch = fc.compute_batch([indicators], [price])
    offline_vec = batch[0]

    # Byte-identical comparison
    np.testing.assert_array_equal(online_vec, offline_vec)


def test_technical_only_vector_size() -> None:
    """Technical-only FeatureComputer produces 11-element vector."""
    fc = FeatureComputer()
    assert fc.size == 11

    indicators = _sample_indicators()
    vec = fc.compute(indicators, 2456.75)
    assert vec is not None
    assert len(vec) == 11


def test_full_vector_size() -> None:
    """Full FeatureComputer produces 18-element vector."""
    fc = FeatureComputer(include_pattern=True, include_orderflow=True)
    assert fc.size == 18

    indicators = _sample_indicators()
    vec = fc.compute(indicators, 2456.75)
    assert vec is not None
    assert len(vec) == 18


def test_invalid_price_returns_none() -> None:
    """Price <= 0 returns None."""
    fc = FeatureComputer()
    assert fc.compute(_sample_indicators(), 0.0) is None
    assert fc.compute(_sample_indicators(), -1.0) is None


def test_empty_indicators_returns_none() -> None:
    """Empty indicator dict returns None."""
    fc = FeatureComputer()
    assert fc.compute({}, 100.0) is None
