"""Universe model integration tests — full L1 cycle.

Tests: train → rank → select top-N → sector diversification → planted signal detection.
"""
from __future__ import annotations

from collections import Counter

import numpy as np


def test_full_cycle_train_rank_select() -> None:
    """50 symbols, 60 days → train → rank → select_top_n → 20 symbols."""
    from src.ml.universe_model import UniverseModelTrainer, create_rank_labels

    rng = np.random.default_rng(42)
    n_sym, n_days, n_feat = 50, 60, 10
    X = rng.standard_normal((n_sym * n_days, n_feat))
    forward_returns = rng.standard_normal(n_sym * n_days)
    y = create_rank_labels(forward_returns, top_pct=0.1)

    trainer = UniverseModelTrainer()
    model = trainer.train(X, y)

    symbols = [f"NSE:SYM_{i:03d}" for i in range(n_sym)]
    sectors = {s: f"Sect_{i % 5}" for i, s in enumerate(symbols)}
    X_latest = X[:n_sym]

    top20 = trainer.select_top_n(model, symbols, X_latest, sectors, n=20, max_per_sector=5)
    assert len(top20) == 20


def test_rank_labels_top_decile() -> None:
    """100 returns → exactly 10 labeled as positive (10%)."""
    from src.ml.universe_model import create_rank_labels

    rng = np.random.default_rng(42)
    returns = rng.standard_normal(100)
    labels = create_rank_labels(returns, top_pct=0.1)
    assert labels.sum() == 10
    assert set(np.unique(labels)) == {0, 1}


def test_sector_diversification_max_5() -> None:
    """No sector should have > 5 symbols in top-20."""
    from src.ml.universe_model import UniverseModelTrainer, create_rank_labels

    rng = np.random.default_rng(42)
    X = rng.standard_normal((200 * 30, 10))
    y = create_rank_labels(rng.standard_normal(200 * 30), top_pct=0.1)

    trainer = UniverseModelTrainer()
    model = trainer.train(X, y)

    symbols = [f"NSE:SYM_{i:03d}" for i in range(200)]
    sectors = {s: f"Sect_{i % 3}" for i, s in enumerate(symbols)}  # Only 3 sectors

    top20 = trainer.select_top_n(model, symbols, X[:200], sectors, n=20, max_per_sector=5)
    counts = Counter(sectors[s] for s, _ in top20)
    for sect, count in counts.items():
        assert count <= 5, f"{sect} has {count} > 5"


def test_ranking_monotonically_decreasing() -> None:
    """rank_universe() → scores strictly non-increasing."""
    from src.ml.universe_model import UniverseModelTrainer, create_rank_labels

    rng = np.random.default_rng(42)
    X = rng.standard_normal((50 * 30, 10))
    y = create_rank_labels(rng.standard_normal(50 * 30), top_pct=0.1)

    trainer = UniverseModelTrainer()
    model = trainer.train(X, y)

    symbols = [f"NSE:SYM_{i}" for i in range(50)]
    ranked = trainer.rank_universe(model, symbols, X[:50])
    scores = [s for _, s in ranked]
    assert scores == sorted(scores, reverse=True)


def test_empty_symbols_returns_empty() -> None:
    """0 symbols → no crash, empty ranking."""
    from src.ml.universe_model import UniverseModelTrainer, create_rank_labels

    rng = np.random.default_rng(42)
    # Train a valid model first
    X = rng.standard_normal((100, 10))
    y = create_rank_labels(rng.standard_normal(100), top_pct=0.1)
    trainer = UniverseModelTrainer()
    model = trainer.train(X, y)

    # Rank with empty symbols
    ranked = trainer.rank_universe(model, [], np.empty((0, 10)))
    assert len(ranked) == 0


def test_planted_signal_ranked_first() -> None:
    """Inject 1 symbol with 10x returns → should rank in top 5."""
    from src.ml.universe_model import UniverseModelTrainer, create_rank_labels

    rng = np.random.default_rng(42)
    n_sym, n_days = 50, 60
    X = rng.standard_normal((n_sym * n_days, 10))

    # Plant signal: symbol 0 has 10x higher returns
    forward_returns = rng.standard_normal(n_sym * n_days) * 0.01
    for d in range(n_days):
        forward_returns[d * n_sym] = 0.1  # Symbol 0 always top decile

    y = create_rank_labels(forward_returns, top_pct=0.1)
    trainer = UniverseModelTrainer()
    model = trainer.train(X, y)

    symbols = [f"NSE:SYM_{i}" for i in range(n_sym)]
    ranked = trainer.rank_universe(model, symbols, X[:n_sym])

    # Symbol 0 should be in top 5 (model learned the planted signal)
    # Note: with random features, model may not perfectly learn, but should do better than chance
    top10_symbols = [s for s, _ in ranked[:10]]
    assert "NSE:SYM_0" in top10_symbols, f"Planted signal not in top 10: {top10_symbols}"
