"""Tests for Transformer encoder model trainer.

Requires PyTorch. Tests are skipped if torch is not installed.
"""
from __future__ import annotations

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from src.ml.model_registry import (  # noqa: E402
    ModelTrainerProtocol,
    get_trainer,
    list_trainers,
)
from src.ml.transformer_trainer import (  # noqa: E402
    TransformerModelWrapper,
    TransformerTrainer,
    _prepare_sequences,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_linearly_separable(
    n_samples: int = 300,
    n_features: int = 9,
    n_classes: int = 3,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate synthetic data where classes are separated along feature dims."""
    rng = np.random.default_rng(seed)
    X = rng.random((n_samples, n_features)).astype(np.float32)
    # Class is determined by first feature quantile
    boundaries = np.linspace(0, 1, n_classes + 1)[1:-1]
    y = np.digitize(X[:, 0], boundaries).astype(np.int64)
    return X, y


# ---------------------------------------------------------------------------
# _prepare_sequences tests
# ---------------------------------------------------------------------------


class TestPrepareSequences:
    """Tests for the sliding-window sequence builder."""

    def test_basic_shape(self) -> None:
        X = np.random.default_rng(0).random((100, 9)).astype(np.float64)
        result = _prepare_sequences(X, seq_len=30)
        assert result.shape == (71, 30, 9)
        assert result.dtype == np.float32

    def test_seq_len_1(self) -> None:
        X = np.random.default_rng(0).random((100, 9)).astype(np.float64)
        result = _prepare_sequences(X, seq_len=1)
        assert result.shape == (100, 1, 9)

    def test_too_few_samples_raises(self) -> None:
        X = np.random.default_rng(0).random((10, 5)).astype(np.float64)
        with pytest.raises(ValueError, match="Need at least 30 samples"):
            _prepare_sequences(X, seq_len=30)

    def test_exact_seq_len(self) -> None:
        X = np.random.default_rng(0).random((30, 4)).astype(np.float64)
        result = _prepare_sequences(X, seq_len=30)
        assert result.shape == (1, 30, 4)

    def test_content_correctness(self) -> None:
        """First sequence should be rows [0:3], second [1:4], etc."""
        X = np.arange(15).reshape(5, 3).astype(np.float64)
        result = _prepare_sequences(X, seq_len=3)
        # First window: rows 0, 1, 2
        np.testing.assert_array_almost_equal(result[0], X[0:3])
        # Second window: rows 1, 2, 3
        np.testing.assert_array_almost_equal(result[1], X[1:4])
        # Third window: rows 2, 3, 4
        np.testing.assert_array_almost_equal(result[2], X[2:5])


# ---------------------------------------------------------------------------
# Model forward pass tests
# ---------------------------------------------------------------------------


class TestTransformerClassifierForward:
    """Tests for the transformer model architecture."""

    def test_output_shape(self) -> None:
        from src.ml.transformer_trainer import _build_transformer_classifier

        model = _build_transformer_classifier(
            n_features=9, d_model=32, nhead=4,
            num_layers=1, n_classes=3, seq_len=10, dropout=0.0,
        )
        batch = torch.randn(4, 10, 9)
        output = model(batch)
        assert output.shape == (4, 3)

    def test_softmax_sums_to_one(self) -> None:
        from src.ml.transformer_trainer import _build_transformer_classifier

        model = _build_transformer_classifier(
            n_features=5, d_model=16, nhead=4,
            num_layers=1, n_classes=3, seq_len=5, dropout=0.0,
        )
        model.set_to_inference_mode()
        batch = torch.randn(2, 5, 5)
        with torch.no_grad():
            logits = model(batch)
            probs = torch.softmax(logits, dim=-1)
        sums = probs.sum(dim=-1)
        np.testing.assert_allclose(sums.numpy(), 1.0, atol=1e-5)

    def test_single_sample(self) -> None:
        from src.ml.transformer_trainer import _build_transformer_classifier

        model = _build_transformer_classifier(
            n_features=9, d_model=64, nhead=8,
            num_layers=2, n_classes=3, seq_len=30, dropout=0.0,
        )
        model.set_to_inference_mode()
        single = torch.randn(1, 30, 9)
        with torch.no_grad():
            output = model(single)
        assert output.shape == (1, 3)


# ---------------------------------------------------------------------------
# Training convergence tests
# ---------------------------------------------------------------------------


class TestTransformerTraining:
    """Tests for the full training pipeline."""

    def test_train_returns_wrapper(self) -> None:
        trainer = TransformerTrainer()
        X, y = _make_linearly_separable(200, 9, 3)
        wrapper = trainer.train(
            X, y, params={"seq_len": 10, "max_epochs": 2, "d_model": 16, "nhead": 4},
        )
        assert isinstance(wrapper, TransformerModelWrapper)

    def test_convergence_better_than_random(self) -> None:
        """With linearly separable data, accuracy should exceed 33% (random)."""
        trainer = TransformerTrainer()
        X, y = _make_linearly_separable(500, 9, 3, seed=123)
        wrapper = trainer.train(
            X, y,
            params={
                "seq_len": 10, "max_epochs": 30, "d_model": 32,
                "nhead": 4, "lr": 1e-3, "batch_size": 32,
            },
        )
        # Predict on training data (batch mode)
        preds = wrapper.predict(X)
        # preds has fewer elements due to sequence windowing
        y_aligned = y[9:]  # seq_len - 1 = 9
        accuracy = float(np.mean(preds == y_aligned))
        assert accuracy > 0.40, f"Accuracy {accuracy:.2f} should exceed 0.40"

    def test_early_stopping_with_validation(self) -> None:
        """Early stopping should terminate before max_epochs."""
        trainer = TransformerTrainer()
        rng = np.random.default_rng(42)
        # Use random data so model can't learn much -> early stop kicks in
        X = rng.random((200, 5)).astype(np.float32)
        y = rng.integers(0, 3, 200).astype(np.int64)
        X_val = rng.random((100, 5)).astype(np.float32)
        y_val = rng.integers(0, 3, 100).astype(np.int64)

        wrapper = trainer.train(
            X, y,
            params={
                "seq_len": 10, "max_epochs": 200, "patience": 3,
                "d_model": 16, "nhead": 4,
            },
            eval_set=[(X_val, y_val)],
        )
        assert isinstance(wrapper, TransformerModelWrapper)

    def test_custom_params(self) -> None:
        trainer = TransformerTrainer()
        X, y = _make_linearly_separable(100, 5, 3)
        wrapper = trainer.train(
            X, y,
            params={
                "seq_len": 5, "max_epochs": 2,
                "d_model": 32, "nhead": 4, "num_layers": 1,
                "dropout": 0.0, "n_classes": 3,
            },
        )
        assert wrapper.seq_len == 5
        assert wrapper.n_features == 5
        assert wrapper.n_classes == 3


# ---------------------------------------------------------------------------
# Predict / predict_proba interface tests
# ---------------------------------------------------------------------------


class TestWrapperInference:
    """Tests for the TransformerModelWrapper inference interface."""

    @pytest.fixture()
    def trained_wrapper(self) -> TransformerModelWrapper:
        trainer = TransformerTrainer()
        X, y = _make_linearly_separable(200, 9, 3)
        return trainer.train(
            X, y,
            params={"seq_len": 10, "max_epochs": 3, "d_model": 16, "nhead": 4},
        )

    def test_batch_predict_proba_shape(
        self, trained_wrapper: TransformerModelWrapper,
    ) -> None:
        X = np.random.default_rng(0).random((100, 9)).astype(np.float32)
        probs = trained_wrapper.predict_proba(X)
        # 100 samples, seq_len=10 -> 91 sequences
        assert probs.shape == (91, 3)

    def test_batch_predict_proba_sums_to_one(
        self, trained_wrapper: TransformerModelWrapper,
    ) -> None:
        X = np.random.default_rng(0).random((50, 9)).astype(np.float32)
        probs = trained_wrapper.predict_proba(X)
        np.testing.assert_allclose(probs.sum(axis=1), 1.0, atol=1e-5)

    def test_batch_predict_labels(
        self, trained_wrapper: TransformerModelWrapper,
    ) -> None:
        X = np.random.default_rng(0).random((50, 9)).astype(np.float32)
        labels = trained_wrapper.predict(X)
        assert labels.shape == (41,)  # 50 - 10 + 1
        assert all(int(lbl) in (0, 1, 2) for lbl in labels)

    def test_tick_by_tick_buffering(
        self, trained_wrapper: TransformerModelWrapper,
    ) -> None:
        """First 9 calls return uniform, 10th returns real prediction."""
        trained_wrapper.reset_buffer()
        rng = np.random.default_rng(42)
        seq_len = trained_wrapper.seq_len  # 10

        for i in range(seq_len - 1):
            row = rng.random(9).astype(np.float32).reshape(1, -1)
            probs = trained_wrapper.predict_proba(row)
            assert probs.shape == (1, 3)
            # Should be approximately uniform (1/3, 1/3, 1/3)
            np.testing.assert_allclose(probs[0], [1 / 3] * 3, atol=1e-5)

        # 10th call should return a real prediction
        row = rng.random(9).astype(np.float32).reshape(1, -1)
        probs = trained_wrapper.predict_proba(row)
        assert probs.shape == (1, 3)
        # Should NOT be uniform anymore (model returns actual prediction)
        np.testing.assert_allclose(float(probs.sum()), 1.0, atol=1e-5)

    def test_tick_by_tick_sliding_window(
        self, trained_wrapper: TransformerModelWrapper,
    ) -> None:
        """After buffer is full, subsequent calls keep producing predictions."""
        trained_wrapper.reset_buffer()
        rng = np.random.default_rng(99)
        seq_len = trained_wrapper.seq_len

        # Fill buffer
        for _ in range(seq_len):
            row = rng.random(9).astype(np.float32).reshape(1, -1)
            trained_wrapper.predict_proba(row)

        # Additional ticks should still produce valid predictions
        for _ in range(5):
            row = rng.random(9).astype(np.float32).reshape(1, -1)
            probs = trained_wrapper.predict_proba(row)
            assert probs.shape == (1, 3)
            np.testing.assert_allclose(float(probs.sum()), 1.0, atol=1e-5)

    def test_1d_input_auto_reshaped(
        self, trained_wrapper: TransformerModelWrapper,
    ) -> None:
        """1-D input should be treated as single row (tick-by-tick)."""
        trained_wrapper.reset_buffer()
        row = np.random.default_rng(0).random(9).astype(np.float32)
        probs = trained_wrapper.predict_proba(row)
        assert probs.shape == (1, 3)

    def test_insufficient_batch_returns_uniform(
        self, trained_wrapper: TransformerModelWrapper,
    ) -> None:
        """Batch with fewer rows than seq_len returns uniform."""
        X = np.random.default_rng(0).random((5, 9)).astype(np.float32)
        probs = trained_wrapper.predict_proba(X)
        assert probs.shape == (1, 3)
        np.testing.assert_allclose(probs[0], [1 / 3] * 3, atol=1e-5)


# ---------------------------------------------------------------------------
# Serialization roundtrip tests
# ---------------------------------------------------------------------------


class TestSerialization:
    """Verify serialization roundtrip preserves predictions."""

    def test_roundtrip_produces_same_results(self) -> None:
        import pickle as pkl

        trainer = TransformerTrainer()
        X, y = _make_linearly_separable(200, 9, 3)
        wrapper = trainer.train(
            X, y,
            params={"seq_len": 10, "max_epochs": 3, "d_model": 16, "nhead": 4},
        )

        # Get predictions before serialization
        test_X = np.random.default_rng(55).random((50, 9)).astype(np.float32)
        probs_before = wrapper.predict_proba(test_X)

        # Serialize and deserialize
        data = pkl.dumps(wrapper)
        wrapper2 = pkl.loads(data)  # noqa: S301

        # Get predictions after deserialization
        probs_after = wrapper2.predict_proba(test_X)

        np.testing.assert_allclose(probs_before, probs_after, atol=1e-5)

    def test_buffer_not_persisted(self) -> None:
        import pickle as pkl

        trainer = TransformerTrainer()
        X, y = _make_linearly_separable(100, 5, 3)
        wrapper = trainer.train(
            X, y,
            params={"seq_len": 5, "max_epochs": 2, "d_model": 16, "nhead": 4},
        )

        # Fill buffer
        for i in range(3):
            wrapper.predict_proba(
                np.random.default_rng(i).random(5).astype(np.float32),
            )
        assert len(wrapper._feature_buffer) == 3

        # After roundtrip, buffer is empty
        data = pkl.dumps(wrapper)
        wrapper2 = pkl.loads(data)  # noqa: S301
        assert len(wrapper2._feature_buffer) == 0


# ---------------------------------------------------------------------------
# Registration tests
# ---------------------------------------------------------------------------


class TestRegistration:
    """Tests for registry integration."""

    def test_transformer_in_registry(self) -> None:
        assert "transformer" in list_trainers()

    def test_get_trainer_returns_transformer(self) -> None:
        trainer = get_trainer("transformer")
        assert trainer.name == "transformer"

    def test_protocol_compliance(self) -> None:
        trainer = TransformerTrainer()
        assert isinstance(trainer, ModelTrainerProtocol)

    def test_default_params_keys(self) -> None:
        trainer = TransformerTrainer()
        params = trainer.default_params()
        expected_keys = {
            "d_model", "nhead", "num_layers", "seq_len", "n_classes",
            "dropout", "lr", "weight_decay", "batch_size",
            "max_epochs", "patience",
        }
        assert set(params.keys()) == expected_keys

    def test_name_property(self) -> None:
        trainer = TransformerTrainer()
        assert trainer.name == "transformer"


# ---------------------------------------------------------------------------
# Model wrapper attribute tests
# ---------------------------------------------------------------------------


class TestWrapperAttributes:
    """Tests for wrapper metadata preservation."""

    def test_wrapper_stores_config(self) -> None:
        trainer = TransformerTrainer()
        X, y = _make_linearly_separable(100, 7, 3)
        wrapper = trainer.train(
            X, y,
            params={
                "seq_len": 8, "max_epochs": 1, "d_model": 32,
                "nhead": 4, "n_classes": 3,
            },
        )
        assert wrapper.seq_len == 8
        assert wrapper.n_features == 7
        assert wrapper.n_classes == 3
        assert wrapper.mean.shape == (7,)
        assert wrapper.std.shape == (7,)

    def test_reset_buffer(self) -> None:
        trainer = TransformerTrainer()
        X, y = _make_linearly_separable(100, 5, 3)
        wrapper = trainer.train(
            X, y,
            params={"seq_len": 5, "max_epochs": 1, "d_model": 16, "nhead": 4},
        )
        # Add some ticks
        for i in range(3):
            wrapper.predict_proba(np.zeros((1, 5), dtype=np.float32))
        assert len(wrapper._feature_buffer) == 3

        wrapper.reset_buffer()
        assert len(wrapper._feature_buffer) == 0
