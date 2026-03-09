"""HMM-based market regime detection using 4-state GaussianHMM."""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import ClassVar


_REGIME_LABELS: tuple[str, ...] = ("low_vol", "trending", "high_vol", "crisis")


@dataclass(frozen=True, slots=True)
class RegimeState:
    """Detected regime state with transition probabilities."""

    state_id: int
    label: str
    probability: float
    transition_probs: tuple[float, ...]


class HMMRegimeModel:
    """4-state Hidden Markov Model for market regime detection.

    States are mapped by volatility ordering (ascending):
    low_vol -> trending -> high_vol -> crisis.

    Requires hmmlearn (lazy-imported at train/predict time).
    """

    N_STATES_DEFAULT: ClassVar[int] = 4

    def __init__(self, n_states: int = 4) -> None:
        self._n_states = n_states
        self._model: object | None = None
        self._state_labels: dict[int, str] = {}
        self.is_trained: bool = False

    @property
    def state_labels(self) -> dict[int, str]:
        """Return a copy of state-to-label mapping."""
        return dict(self._state_labels)

    def train(self, returns: object, volatilities: object) -> None:
        """Train HMM on returns + volatility features.

        Parameters
        ----------
        returns : array-like, shape (n_samples,)
        volatilities : array-like, shape (n_samples,)
        """
        import numpy as np
        from hmmlearn.hmm import GaussianHMM

        ret = np.asarray(returns, dtype=np.float64)
        vol = np.asarray(volatilities, dtype=np.float64)

        # Stack features: [returns, volatility]
        features = np.column_stack([ret, vol])

        # Remove NaN rows
        mask = ~np.isnan(features).any(axis=1)
        features = features[mask]

        model = GaussianHMM(
            n_components=self._n_states,
            covariance_type="full",
            n_iter=200,
            random_state=42,
        )
        model.fit(features)

        # Map states by sorting volatility means ascending
        vol_means = model.means_[:, 1]
        sorted_indices = np.argsort(vol_means)

        labels = _REGIME_LABELS[: self._n_states]
        self._state_labels = {
            int(sorted_indices[i]): labels[i] for i in range(self._n_states)
        }

        self._model = model
        self.is_trained = True

    def predict(self, returns: object, volatilities: object) -> RegimeState:
        """Predict current regime state.

        Returns default low_vol state if model is not trained.
        """
        if not self.is_trained or self._model is None:
            return RegimeState(
                state_id=0,
                label="low_vol",
                probability=1.0,
                transition_probs=tuple(1.0 for _ in range(self._n_states)),
            )

        import numpy as np

        ret = np.asarray(returns, dtype=np.float64)
        vol = np.asarray(volatilities, dtype=np.float64)
        features = np.column_stack([ret, vol])

        mask = ~np.isnan(features).any(axis=1)
        features = features[mask]

        model = self._model  # type: ignore[assignment]
        state_seq = model.predict(features)
        posteriors = model.predict_proba(features)

        last_state = int(state_seq[-1])
        last_prob = float(posteriors[-1, last_state])
        label = self._state_labels.get(last_state, "low_vol")

        # Transition probabilities from the last state
        trans_probs = tuple(float(p) for p in model.transmat_[last_state])

        return RegimeState(
            state_id=last_state,
            label=label,
            probability=last_prob,
            transition_probs=trans_probs,
        )

    def serialize(self) -> bytes:
        """Serialize model to bytes via joblib."""
        import joblib

        buf = io.BytesIO()
        joblib.dump(
            {"model": self._model, "state_labels": self._state_labels},
            buf,
        )
        return buf.getvalue()

    @classmethod
    def deserialize(cls, data: bytes) -> HMMRegimeModel:
        """Deserialize model from bytes."""
        import joblib

        buf = io.BytesIO(data)
        payload = joblib.load(buf)

        instance = cls()
        instance._model = payload["model"]
        instance._state_labels = payload["state_labels"]
        instance.is_trained = instance._model is not None
        return instance
