"""Tests for live multi-TF feature computation during inference.

QCLAW: Q-Logic layer test (pure math, no infra imports).
"""
from __future__ import annotations

import numpy as np


class TestLiveMultiTFComputer:
    def test_update_and_get_features(self) -> None:
        """After sufficient candle updates, returns 40-dim vector."""
        from src.ml.live_multi_tf_computer import LiveMultiTFComputer

        computer = LiveMultiTFComputer()
        symbol = "NSE:RELIANCE"

        # Feed 25 5m candles (enough for warmup)
        for i in range(25):
            computer.update_candle(symbol, "5m", {
                "open": 100 + i * 0.1, "high": 101 + i * 0.1,
                "low": 99 + i * 0.1, "close": 100.5 + i * 0.1,
                "volume": 5000,
            })

        features = computer.get_features(symbol)
        assert features is not None
        assert len(features) == 40

    def test_returns_none_before_warmup(self) -> None:
        from src.ml.live_multi_tf_computer import LiveMultiTFComputer

        computer = LiveMultiTFComputer()
        features = computer.get_features("NSE:RELIANCE")
        assert features is None

    def test_feature_names_match_training(self) -> None:
        """Inference feature names must match training feature names exactly."""
        from src.ml.live_multi_tf_computer import LiveMultiTFComputer

        computer = LiveMultiTFComputer()
        expected_names = [
            f"{ind}_{tf}"
            for tf in ("5m", "15m", "1h", "daily")
            for ind in (
                "rsi_14", "macd_hist", "atr_pct", "ema_spread",
                "bb_position", "volume_ratio", "momentum_10",
                "roc_10", "obv_slope", "hl_range_pct",
            )
        ]
        assert computer.feature_names == expected_names

    def test_per_symbol_isolation(self) -> None:
        """Different symbols maintain separate buffers."""
        from src.ml.live_multi_tf_computer import LiveMultiTFComputer

        computer = LiveMultiTFComputer()

        # Feed candles to SYM_A only
        for i in range(25):
            computer.update_candle("SYM_A", "5m", {
                "open": 100, "high": 101, "low": 99,
                "close": 100.5, "volume": 5000,
            })

        assert computer.get_features("SYM_A") is not None
        assert computer.get_features("SYM_B") is None

    def test_reset_clears_all(self) -> None:
        """Reset should clear all symbol data."""
        from src.ml.live_multi_tf_computer import LiveMultiTFComputer

        computer = LiveMultiTFComputer()
        for i in range(25):
            computer.update_candle("NSE:RELIANCE", "5m", {
                "open": 100, "high": 101, "low": 99,
                "close": 100.5, "volume": 5000,
            })

        assert computer.get_features("NSE:RELIANCE") is not None
        computer.reset()
        assert computer.get_features("NSE:RELIANCE") is None

    def test_multiple_timeframes(self) -> None:
        """Features from multiple timeframes get filled when data available."""
        from src.ml.live_multi_tf_computer import LiveMultiTFComputer

        computer = LiveMultiTFComputer()
        symbol = "NSE:TCS"

        # Feed enough candles for both 5m and 15m
        for i in range(25):
            computer.update_candle(symbol, "5m", {
                "open": 200, "high": 202, "low": 198,
                "close": 201, "volume": 3000,
            })
            computer.update_candle(symbol, "15m", {
                "open": 200, "high": 203, "low": 197,
                "close": 201.5, "volume": 9000,
            })

        features = computer.get_features(symbol)
        assert features is not None
        # 5m features (indices 0-9) should have values
        assert not np.all(np.isnan(features[:10]))
        # 15m features (indices 10-19) should have values
        assert not np.all(np.isnan(features[10:20]))
        # 1h and daily (indices 20-39) should be NaN (no data)
        assert np.all(np.isnan(features[20:]))

    def test_no_infrastructure_imports(self) -> None:
        """QCLAW: must be pure math."""
        import ast
        from pathlib import Path

        src = Path("src/ml/live_multi_tf_computer.py").read_text()
        tree = ast.parse(src)
        imports = [
            node.names[0].name for node in ast.walk(tree)
            if isinstance(node, ast.Import)
        ] + [
            node.module for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        ]
        forbidden = {"asyncpg", "redis", "aioredis", "aiokafka", "httpx"}
        assert not forbidden.intersection(imports)
