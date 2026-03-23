"""Transformer encoder model trainer for price direction prediction.

Uses PyTorch Transformer encoder to process sequences of technical features,
capturing temporal patterns via multi-head self-attention.

Architecture::

    Input (seq_len, n_features)
      -> Linear(n_features, d_model)
      -> PositionalEncoding (learnable)
      -> TransformerEncoder (num_layers x TransformerEncoderLayer)
      -> Linear(d_model, n_classes)    # from last timestep
      -> Softmax

The trainer converts flat feature matrices ``(n_samples, n_features)`` into
sliding-window sequences ``(n_sequences, seq_len, n_features)`` internally,
so the ``train(X, y)`` interface is compatible with the existing pipeline.

QCLAW: Q-Logic layer (torch + numpy only, no infra imports).
Torch is lazily imported -- this module is safe to import without torch installed.
"""
from __future__ import annotations

import io
import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# Default hyperparameters
_DEFAULTS: dict[str, Any] = {
    "d_model": 64,
    "nhead": 8,
    "num_layers": 2,
    "seq_len": 30,
    "n_classes": 3,
    "dropout": 0.1,
    "lr": 1e-4,
    "weight_decay": 1e-5,
    "batch_size": 64,
    "max_epochs": 50,
    "patience": 5,  # early stopping patience
}


def _prepare_sequences(X: np.ndarray, seq_len: int = 30) -> np.ndarray:
    """Convert flat feature matrix to sliding-window sequences.

    Args:
        X: Feature matrix of shape ``(n_samples, n_features)``.
        seq_len: Number of timesteps per sequence.

    Returns:
        Array of shape ``(n_samples - seq_len + 1, seq_len, n_features)``.
    """
    n_samples, n_features = X.shape
    if n_samples < seq_len:
        msg = f"Need at least {seq_len} samples, got {n_samples}"
        raise ValueError(msg)

    n_sequences = n_samples - seq_len + 1
    # Use stride_tricks for memory efficiency (read-only view), then copy
    # to contiguous float32 for torch.
    from numpy.lib.stride_tricks import as_strided

    item_size = X.strides[-1]
    row_stride = X.strides[0]
    sequences = as_strided(
        X,
        shape=(n_sequences, seq_len, n_features),
        strides=(row_stride, row_stride, item_size),
    )
    return np.array(sequences, dtype=np.float32)


def _build_transformer_classifier(
    n_features: int,
    d_model: int,
    nhead: int,
    num_layers: int,
    n_classes: int,
    seq_len: int,
    dropout: float,
) -> Any:
    """Factory: build a TransformerClassifier nn.Module.

    Torch is imported lazily inside this function so the module-level import
    of ``transformer_trainer`` does not require torch.
    """
    import torch
    import torch.nn as nn

    class TransformerClassifier(nn.Module):
        """Transformer encoder for sequence classification."""

        def __init__(self) -> None:
            super().__init__()
            self.input_proj = nn.Linear(n_features, d_model)
            self.pos_encoding = nn.Parameter(
                torch.randn(1, seq_len, d_model) * 0.02,
            )
            encoder_layer = nn.TransformerEncoderLayer(
                d_model=d_model,
                nhead=nhead,
                dim_feedforward=d_model * 4,
                dropout=dropout,
                batch_first=True,
            )
            self.encoder = nn.TransformerEncoder(
                encoder_layer,
                num_layers=num_layers,
            )
            self.classifier = nn.Sequential(
                nn.LayerNorm(d_model),
                nn.Linear(d_model, n_classes),
            )

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            """Forward pass: (batch, seq_len, n_features) -> (batch, n_classes)."""
            x = self.input_proj(x) + self.pos_encoding
            x = self.encoder(x)
            return self.classifier(x[:, -1, :])  # last timestep

        def set_to_inference_mode(self) -> None:
            """Switch to inference mode (disables dropout, batchnorm)."""
            super().train(False)

    return TransformerClassifier()


class TransformerModelWrapper:
    """Wrapper providing sklearn-compatible predict/predict_proba interface.

    This wrapper is the object that gets serialized and published to Redis.
    On deserialization it lazily imports torch for inference.  If torch is not
    available, ``predict_proba`` returns uniform probabilities.

    For **batch** input ``(N, n_features)`` with ``N >= seq_len`` the wrapper
    converts to sequences and returns ``(N - seq_len + 1, n_classes)`` probs.

    For **tick-by-tick** input ``(1, n_features)`` the wrapper maintains an
    internal feature buffer and returns actual predictions once the buffer
    reaches ``seq_len``.  Before that it returns uniform probabilities.
    """

    def __init__(
        self,
        model_state: bytes,
        mean: np.ndarray,
        std: np.ndarray,
        seq_len: int,
        n_features: int,
        n_classes: int,
        d_model: int,
        nhead: int,
        num_layers: int,
        dropout: float,
    ) -> None:
        self._model_state = model_state
        self.mean = mean
        self.std = std
        self.seq_len = seq_len
        self.n_features = n_features
        self.n_classes = n_classes
        self._d_model = d_model
        self._nhead = nhead
        self._num_layers = num_layers
        self._dropout = dropout
        # Tick-by-tick buffer (not persisted across serialization)
        self._feature_buffer: list[np.ndarray] = []
        # Lazily reconstructed model
        self._model: Any | None = None

    def _ensure_model(self) -> Any:
        """Lazily rebuild the torch model from saved state_dict bytes."""
        if self._model is not None:
            return self._model

        import torch

        model = _build_transformer_classifier(
            n_features=self.n_features,
            d_model=self._d_model,
            nhead=self._nhead,
            num_layers=self._num_layers,
            n_classes=self.n_classes,
            seq_len=self.seq_len,
            dropout=self._dropout,
        )
        buf = io.BytesIO(self._model_state)
        model.load_state_dict(
            torch.load(buf, map_location="cpu", weights_only=True),
        )
        model.set_to_inference_mode()
        self._model = model
        return model

    def _uniform_proba(self, n_rows: int = 1) -> np.ndarray:
        """Return uniform class probabilities (no information)."""
        p = 1.0 / self.n_classes
        return np.full((n_rows, self.n_classes), p, dtype=np.float32)

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Predict class probabilities.

        Args:
            X: Feature matrix.  Accepts shapes:
               - ``(n_features,)`` -- single row, auto-reshaped
               - ``(1, n_features)`` -- tick-by-tick (uses internal buffer)
               - ``(N, n_features)`` where N >= seq_len -- batch mode

        Returns:
            Array of shape ``(M, n_classes)`` where M depends on input mode.
        """
        try:
            import torch  # noqa: F811
        except ImportError:
            logger.warning("torch unavailable -- returning uniform probas")
            return self._uniform_proba()

        if X.ndim == 1:
            X = X.reshape(1, -1)

        # --- tick-by-tick mode ---
        if X.shape[0] == 1:
            self._feature_buffer.append(X[0].copy())
            if len(self._feature_buffer) > self.seq_len:
                self._feature_buffer = self._feature_buffer[-self.seq_len :]
            if len(self._feature_buffer) < self.seq_len:
                return self._uniform_proba()
            sequence = np.array(self._feature_buffer, dtype=np.float32)
            X_seq = sequence.reshape(1, self.seq_len, self.n_features)
        # --- batch mode ---
        elif X.shape[0] >= self.seq_len:
            X_seq = _prepare_sequences(X, self.seq_len)
        else:
            return self._uniform_proba()

        # Normalize
        X_seq = (X_seq - self.mean) / self.std

        model = self._ensure_model()
        with torch.no_grad():
            tensor = torch.from_numpy(X_seq).float()
            logits = model(tensor)
            probs = torch.softmax(logits, dim=-1).cpu().numpy()

        return probs

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Predict class labels."""
        probs = self.predict_proba(X)
        return np.argmax(probs, axis=-1)

    def reset_buffer(self) -> None:
        """Clear the tick-by-tick feature buffer."""
        self._feature_buffer.clear()

    def __getstate__(self) -> dict[str, Any]:
        """Custom serialization: exclude transient model + buffer."""
        state = self.__dict__.copy()
        state["_model"] = None
        state["_feature_buffer"] = []
        return state

    def __setstate__(self, state: dict[str, Any]) -> None:
        """Custom deserialization: restore with empty transients."""
        self.__dict__.update(state)
        self._model = None
        self._feature_buffer = []


class TransformerTrainer:
    """PyTorch Transformer encoder trainer for the ML pipeline.

    Implements ``ModelTrainerProtocol``.  Torch is lazily imported to avoid
    hard dependency -- this trainer is skipped if torch is unavailable at
    registration time.
    """

    @property
    def name(self) -> str:
        return "transformer"

    def default_params(self) -> dict[str, Any]:
        return dict(_DEFAULTS)

    def train(
        self,
        X: np.ndarray,
        y: np.ndarray,
        params: dict[str, Any] | None = None,
        *,
        eval_set: list[tuple[np.ndarray, np.ndarray]] | None = None,
    ) -> TransformerModelWrapper:
        """Train a Transformer encoder classifier.

        Args:
            X: Feature matrix ``(n_samples, n_features)``.  Converted to
               sliding-window sequences internally.
            y: Labels ``(n_samples,)``.  Values 0, 1, 2 (hold, buy, sell).
            params: Hyperparameters overriding defaults.
            eval_set: Optional ``[(X_val, y_val)]`` for early stopping.

        Returns:
            A :class:`TransformerModelWrapper` compatible with serialization
            and ``predict_proba`` / ``predict`` interface.
        """
        import torch
        import torch.nn as nn
        from torch.utils.data import DataLoader, TensorDataset

        hp = {**_DEFAULTS, **(params or {})}
        seq_len: int = hp["seq_len"]
        n_features: int = X.shape[1]
        n_classes: int = hp["n_classes"]

        # --- Prepare sequences ---
        X_seq = _prepare_sequences(X, seq_len)
        y_seq = y[seq_len - 1 :]  # Align labels with sequence ends

        # --- Per-feature normalization (StandardScaler) ---
        flat = X_seq.reshape(-1, n_features)
        mean = flat.mean(axis=0).astype(np.float32)
        std = flat.std(axis=0).astype(np.float32)
        std[std == 0] = 1.0  # prevent division by zero
        X_seq = (X_seq - mean) / std

        # --- Build model ---
        model = _build_transformer_classifier(
            n_features=n_features,
            d_model=hp["d_model"],
            nhead=hp["nhead"],
            num_layers=hp["num_layers"],
            n_classes=n_classes,
            seq_len=seq_len,
            dropout=hp["dropout"],
        )

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model.to(device)

        # --- Data loaders ---
        X_tensor = torch.from_numpy(X_seq).float()
        y_tensor = torch.from_numpy(y_seq.astype(np.int64))
        dataset = TensorDataset(X_tensor, y_tensor)
        loader = DataLoader(
            dataset,
            batch_size=hp["batch_size"],
            shuffle=True,
            drop_last=False,
        )

        # --- Validation set ---
        val_loader: DataLoader | None = None
        if eval_set:
            X_val, y_val = eval_set[0]
            if X_val.shape[0] >= seq_len:
                X_val_seq = _prepare_sequences(X_val, seq_len)
                y_val_seq = y_val[seq_len - 1 :]
                X_val_seq = (X_val_seq - mean) / std
                val_dataset = TensorDataset(
                    torch.from_numpy(X_val_seq).float(),
                    torch.from_numpy(y_val_seq.astype(np.int64)),
                )
                val_loader = DataLoader(
                    val_dataset,
                    batch_size=hp["batch_size"],
                    drop_last=False,
                )

        # --- Training loop ---
        optimizer = torch.optim.AdamW(
            model.parameters(),
            lr=hp["lr"],
            weight_decay=hp["weight_decay"],
        )
        criterion = nn.CrossEntropyLoss()

        best_val_loss = float("inf")
        patience_counter = 0
        best_state: bytes | None = None

        for epoch in range(hp["max_epochs"]):
            model.train()
            total_loss = 0.0
            n_batches = 0
            for batch_X, batch_y in loader:
                batch_X = batch_X.to(device)
                batch_y = batch_y.to(device)
                optimizer.zero_grad()
                logits = model(batch_X)
                loss = criterion(logits, batch_y)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
                total_loss += loss.item()
                n_batches += 1

            # Validation + early stopping
            if val_loader is not None:
                model.set_to_inference_mode()
                val_loss = 0.0
                val_batches = 0
                with torch.no_grad():
                    for vX, vy in val_loader:
                        vX = vX.to(device)
                        vy = vy.to(device)
                        vlogits = model(vX)
                        val_loss += criterion(vlogits, vy).item()
                        val_batches += 1
                avg_val_loss = val_loss / max(val_batches, 1)

                if avg_val_loss < best_val_loss:
                    best_val_loss = avg_val_loss
                    patience_counter = 0
                    buf = io.BytesIO()
                    torch.save(model.state_dict(), buf)
                    best_state = buf.getvalue()
                else:
                    patience_counter += 1
                    if patience_counter >= hp["patience"]:
                        logger.info(
                            "Early stopping at epoch %d (val_loss=%.4f)",
                            epoch,
                            avg_val_loss,
                        )
                        break
            else:
                # No validation: always save latest state
                buf = io.BytesIO()
                torch.save(model.state_dict(), buf)
                best_state = buf.getvalue()

        # --- Restore best state ---
        if best_state is not None:
            state_buf = io.BytesIO(best_state)
            model.load_state_dict(
                torch.load(state_buf, map_location=device, weights_only=True),
            )

        model.set_to_inference_mode()
        model.cpu()

        # Save final state_dict bytes for the wrapper
        final_buf = io.BytesIO()
        torch.save(model.state_dict(), final_buf)
        model_state_bytes = final_buf.getvalue()

        return TransformerModelWrapper(
            model_state=model_state_bytes,
            mean=mean,
            std=std,
            seq_len=seq_len,
            n_features=n_features,
            n_classes=n_classes,
            d_model=hp["d_model"],
            nhead=hp["nhead"],
            num_layers=hp["num_layers"],
            dropout=hp["dropout"],
        )
