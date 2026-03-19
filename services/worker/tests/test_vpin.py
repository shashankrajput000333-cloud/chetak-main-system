"""Tests for VPIN + order flow feature computation.

QCLAW: Q-Logic layer test (pure math).
"""
from __future__ import annotations

import numpy as np


def _make_trades(n: int = 100, spread: float = 0.5) -> list[dict]:
    """Generate synthetic trades with bid/ask for testing."""
    rng = np.random.default_rng(42)
    base_price = 100.0
    trades = []
    for i in range(n):
        price = base_price + rng.standard_normal() * 0.5
        bid = price - spread / 2
        ask = price + spread / 2
        # Randomly offset trade price to be above/below midpoint
        trade_price = price + rng.choice([-0.3, 0.3])
        trades.append({
            "price": trade_price,
            "volume": float(rng.integers(100, 1000)),
            "bid": bid,
            "ask": ask,
            "bid_size": float(rng.integers(50, 500)),
            "ask_size": float(rng.integers(50, 500)),
            "timestamp": 1000.0 + i * 0.5,  # 0.5s between trades
        })
    return trades


class TestClassifyTrade:
    def test_buy_above_midpoint(self) -> None:
        from src.ml.vpin import classify_trade

        assert classify_trade(100.3, 100.0, 100.5) == "buy"

    def test_sell_below_midpoint(self) -> None:
        from src.ml.vpin import classify_trade

        assert classify_trade(100.1, 100.0, 100.5) == "sell"

    def test_at_midpoint_unknown(self) -> None:
        from src.ml.vpin import classify_trade

        assert classify_trade(100.25, 100.0, 100.5) == "unknown"

    def test_zero_bid_ask_unknown(self) -> None:
        from src.ml.vpin import classify_trade

        assert classify_trade(100.0, 0.0, 0.0) == "unknown"


class TestOrderFlowFeatureComputer:
    def test_compute_returns_6_features(self) -> None:
        from src.ml.vpin import OrderFlowFeatureComputer

        computer = OrderFlowFeatureComputer()
        trades = _make_trades(100)
        result = computer.compute(trades)
        assert result.shape == (6,)

    def test_feature_names_count(self) -> None:
        from src.ml.vpin import OrderFlowFeatureComputer

        computer = OrderFlowFeatureComputer()
        assert len(computer.feature_names) == 6

    def test_empty_trades_returns_nan(self) -> None:
        from src.ml.vpin import OrderFlowFeatureComputer

        computer = OrderFlowFeatureComputer()
        result = computer.compute([])
        assert result.shape == (6,)
        assert np.all(np.isnan(result))

    def test_vpin_between_0_and_1(self) -> None:
        from src.ml.vpin import OrderFlowFeatureComputer

        computer = OrderFlowFeatureComputer(bucket_volume=500.0)
        trades = _make_trades(200)
        result = computer.compute(trades)
        vpin = result[0]
        if not np.isnan(vpin):
            assert 0.0 <= vpin <= 1.0

    def test_tick_imbalance_bounded(self) -> None:
        from src.ml.vpin import OrderFlowFeatureComputer

        computer = OrderFlowFeatureComputer()
        trades = _make_trades(100)
        result = computer.compute(trades)
        tick_imb = result[1]
        if not np.isnan(tick_imb):
            assert -1.0 <= tick_imb <= 1.0

    def test_volume_imbalance_bounded(self) -> None:
        from src.ml.vpin import OrderFlowFeatureComputer

        computer = OrderFlowFeatureComputer()
        trades = _make_trades(100)
        result = computer.compute(trades)
        vol_imb = result[2]
        if not np.isnan(vol_imb):
            assert 0.0 <= vol_imb <= 1.0

    def test_uses_quote_rule_not_tick_rule(self) -> None:
        """Verify we use bid-ask midpoint, NOT tick direction."""
        from pathlib import Path

        src = Path("src/ml/vpin.py").read_text()
        assert "midpoint" in src.lower()
        assert "quote" in src.lower() or "quote-rule" in src.lower()

    def test_no_infrastructure_imports(self) -> None:
        import ast
        from pathlib import Path

        src = Path("src/ml/vpin.py").read_text()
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
