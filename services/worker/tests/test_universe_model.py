"""Tests for universe model trainer (L1 cross-sectional ranking model).

QCLAW: Q-Logic layer test (ML model, pure math).
"""
from __future__ import annotations

import numpy as np


class TestUniverseModelTrainer:
    def _make_training_data(
        self, n_symbols: int = 50, n_days: int = 60, n_features: int = 92,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Create synthetic (N_symbols * N_days, n_features) training data."""
        rng = np.random.default_rng(42)
        n_rows = n_symbols * n_days
        X = rng.standard_normal((n_rows, n_features))
        # Rank-based labels: top decile = 1
        forward_returns = rng.standard_normal(n_rows)
        threshold = np.percentile(forward_returns, 90)
        y = (forward_returns >= threshold).astype(np.int64)
        return X, y

    def test_train_returns_model(self) -> None:
        """Training should return a model object."""
        from src.ml.universe_model import UniverseModelTrainer

        trainer = UniverseModelTrainer()
        X, y = self._make_training_data()
        model = trainer.train(X, y)
        assert model is not None

    def test_predict_returns_scores(self) -> None:
        """Prediction should return alpha_score per row."""
        from src.ml.universe_model import UniverseModelTrainer

        trainer = UniverseModelTrainer()
        X, y = self._make_training_data()
        model = trainer.train(X, y)

        X_test = X[:50]
        scores = trainer.predict(model, X_test)
        assert len(scores) == 50
        assert all(0.0 <= s <= 1.0 for s in scores)

    def test_rank_universe(self) -> None:
        """rank_universe returns sorted (symbol, score) pairs."""
        from src.ml.universe_model import UniverseModelTrainer

        trainer = UniverseModelTrainer()
        X, y = self._make_training_data(n_symbols=20, n_days=60)
        model = trainer.train(X, y)

        symbols = [f"NSE:SYM_{i:03d}" for i in range(20)]
        X_latest = X[:20]  # One row per symbol (latest snapshot)
        ranked = trainer.rank_universe(model, symbols, X_latest)

        assert len(ranked) == 20
        # Should be sorted by score descending
        scores = [score for _, score in ranked]
        assert scores == sorted(scores, reverse=True)

    def test_select_top_n(self) -> None:
        """select_top_n returns top N symbols with sector diversification."""
        from src.ml.universe_model import UniverseModelTrainer

        trainer = UniverseModelTrainer()
        X, y = self._make_training_data(n_symbols=20, n_days=60)
        model = trainer.train(X, y)

        symbols = [f"NSE:SYM_{i:03d}" for i in range(20)]
        sectors = {s: f"Sector_{i % 3}" for i, s in enumerate(symbols)}
        X_latest = X[:20]

        top = trainer.select_top_n(
            model, symbols, X_latest, sectors,
            n=10, max_per_sector=5,
        )
        assert len(top) == 10
        # Verify sector constraint
        from collections import Counter
        sector_counts = Counter(sectors[s] for s, _ in top)
        assert all(c <= 5 for c in sector_counts.values())

    def test_rank_based_labels(self) -> None:
        """Verify label creation: top decile = 1, rest = 0."""
        from src.ml.universe_model import create_rank_labels

        rng = np.random.default_rng(42)
        returns = rng.standard_normal(100)
        labels = create_rank_labels(returns, top_pct=0.1)

        assert labels.sum() == 10  # Top 10% of 100
        assert set(np.unique(labels)) == {0, 1}
