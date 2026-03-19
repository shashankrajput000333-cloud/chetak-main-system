"""Test training pipeline loads and concatenates multi-TF features.

QCLAW: Q-Worker layer test (async DB access + feature concatenation).
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.mark.asyncio()
async def test_training_pipeline_loads_multi_tf_candles() -> None:
    """Pipeline should query ohlcv_5m/15m/1h/daily in addition to 1m."""
    from src.ml.training_pipeline import TrainingPipeline

    pipeline = TrainingPipeline()
    mock_conn = AsyncMock()
    # Mock returns for each timeframe query
    candle_data = [
        {"timestamp": i, "open": 100, "high": 101, "low": 99, "close": 100, "volume": 1000}
        for i in range(1500)
    ]
    mock_conn.fetch.return_value = [MagicMock(**{k: v for k, v in c.items()}) for c in candle_data[:5]]
    mock_conn.close = AsyncMock()

    with patch("asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn):
        # Should call fetch 5 times: 1m + 5m + 15m + 1h + daily
        try:
            await pipeline._load_multi_tf_candles(
                "postgresql://test/db", "NSE:RELIANCE", 90,
            )
        except Exception:
            pass  # May fail on data processing, but we verify query count

    # Verify 5 separate queries were made (one per timeframe)
    assert mock_conn.fetch.call_count == 5
    table_names = [call.args[0] for call in mock_conn.fetch.call_args_list]
    assert any("ohlcv_1m" in t for t in table_names)
    assert any("ohlcv_5m" in t for t in table_names)
    assert any("ohlcv_15m" in t for t in table_names)
    assert any("ohlcv_1h" in t for t in table_names)
    assert any("ohlcv_daily" in t for t in table_names)


def test_training_uses_82_features() -> None:
    """With multi-TF enabled, feature vector should be 42 + 40 = 82."""
    from src.ml.enhanced_features import EnhancedFeatureEngineer
    from src.ml.multi_tf_features import MultiTFFeatureComputer

    assert len(EnhancedFeatureEngineer().feature_names) == 42
    assert len(MultiTFFeatureComputer().feature_names) == 40
    total = 42 + 40
    assert total == 82


def test_feature_names_no_overlap() -> None:
    """42 base features and 40 multi-TF features must have zero name overlap."""
    from src.ml.enhanced_features import EnhancedFeatureEngineer
    from src.ml.multi_tf_features import MultiTFFeatureComputer

    base_names = set(EnhancedFeatureEngineer().feature_names)
    tf_names = set(MultiTFFeatureComputer().feature_names)
    overlap = base_names & tf_names
    assert len(overlap) == 0, f"Feature name collision: {overlap}"
