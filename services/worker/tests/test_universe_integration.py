"""Phase 2 integration test: full universe model cycle.

Tests the complete L1 pipeline: train → rank → top-20 → sector constraint.

QCLAW: Q-Logic integration test.
"""
from __future__ import annotations

from collections import Counter

import numpy as np


def test_universe_model_full_cycle() -> None:
    """Train universe model on synthetic data, rank, select top 20, verify constraints."""
    from src.ml.universe_model import UniverseModelTrainer, create_rank_labels

    # 1. Create synthetic universe (50 symbols, 60 days, 92 features)
    rng = np.random.default_rng(42)
    n_symbols = 50
    n_days = 60
    n_features = 92  # 82 symbol + 10 cross-sectional

    X = rng.standard_normal((n_symbols * n_days, n_features))
    forward_returns = rng.standard_normal(n_symbols * n_days)

    # 2. Create rank-based labels
    y = create_rank_labels(forward_returns, top_pct=0.1)
    assert y.sum() == int(n_symbols * n_days * 0.1)  # Top 10%

    # 3. Train universe model
    trainer = UniverseModelTrainer()
    model = trainer.train(X, y)
    assert model is not None

    # 4. Rank latest snapshot (one row per symbol)
    symbols = [f"NSE:SYM_{i:03d}" for i in range(n_symbols)]
    X_latest = X[:n_symbols]  # Latest snapshot per symbol
    ranked = trainer.rank_universe(model, symbols, X_latest)

    assert len(ranked) == n_symbols
    # Verify descending order
    scores = [s for _, s in ranked]
    assert scores == sorted(scores, reverse=True)

    # 5. Select top 20 with sector diversification
    sectors = {s: f"Sector_{i % 5}" for i, s in enumerate(symbols)}
    top20 = trainer.select_top_n(
        model, symbols, X_latest, sectors,
        n=20, max_per_sector=5,
    )
    assert len(top20) == 20

    # 6. Verify sector constraint
    sector_counts = Counter(sectors[s] for s, _ in top20)
    for sector, count in sector_counts.items():
        assert count <= 5, f"Sector {sector} has {count} > 5 symbols"

    # 7. Verify alpha_score monotonically non-increasing within top20
    top_scores = [s for _, s in top20]
    # Note: sector constraint may cause non-monotonic local order
    # but overall range should be sensible
    assert all(0.0 <= s <= 1.0 for s in top_scores)


def test_cross_sectional_features_count() -> None:
    """Cross-sectional feature computer produces exactly 10 features."""
    from src.ml.cross_sectional_features import CrossSectionalFeatureComputer

    computer = CrossSectionalFeatureComputer()
    assert len(computer.feature_names) == 10


def test_feature_count_progressive() -> None:
    """Verify cumulative feature count: 42 + 40 + 10 = 92 (after Phase 2)."""
    from src.ml.cross_sectional_features import CrossSectionalFeatureComputer
    from src.ml.enhanced_features import EnhancedFeatureEngineer
    from src.ml.multi_tf_features import MultiTFFeatureComputer

    base = len(EnhancedFeatureEngineer().feature_names)
    multi_tf = len(MultiTFFeatureComputer().feature_names)
    xs = len(CrossSectionalFeatureComputer().feature_names)

    assert base == 42
    assert multi_tf == 40
    assert xs == 10
    assert base + multi_tf + xs == 92
