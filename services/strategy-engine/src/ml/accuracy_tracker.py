"""AccuracyTracker — extracted from ModelServer for SRP.

Tracks champion/challenger prediction accuracy with Redis persistence.
Redis DB 4, keys: ``ml:accuracy:{role}:{model_type}``, 30-day TTL.
"""
from __future__ import annotations

import logging

import orjson

logger = logging.getLogger(__name__)

_TTL_SECONDS = 30 * 86400  # 30 days


class AccuracyTracker:
    """Track prediction accuracy for champion and challenger models.

    Extracted from ModelServer to satisfy SRP — ModelServer handles
    inference and model loading; this class handles accuracy tracking
    and persistence.
    """

    def __init__(self, model_types: tuple[str, ...] = ()) -> None:
        self._model_types = model_types
        self.champion_predictions: dict[str, int] = {}
        self.champion_correct: dict[str, int] = {}
        self.champion_accuracy: dict[str, float] = {}
        self.challenger_predictions: dict[str, int] = {}
        self.challenger_correct: dict[str, int] = {}
        self.challenger_accuracy: dict[str, float] = {}

    def record_outcome(
        self,
        model_type: str,
        predicted: float,
        actual: float,
        *,
        role: str = "champion",
    ) -> None:
        """Record a prediction outcome for accuracy tracking.

        A prediction is correct if predicted and actual have the same sign
        (both positive = buy, both negative = sell).
        """
        if role == "champion":
            preds, correct, acc = (
                self.champion_predictions,
                self.champion_correct,
                self.champion_accuracy,
            )
        else:
            preds, correct, acc = (
                self.challenger_predictions,
                self.challenger_correct,
                self.challenger_accuracy,
            )

        preds[model_type] = preds.get(model_type, 0) + 1
        correct.setdefault(model_type, 0)
        if (predicted > 0 and actual > 0) or (predicted < 0 and actual < 0):
            correct[model_type] += 1

        total = preds[model_type]
        n_correct = correct.get(model_type, 0)
        acc[model_type] = n_correct / total if total > 0 else 0.0

    async def save(self, redis) -> None:
        """Persist accuracy counters to Redis DB 4 (30-day TTL)."""
        for model_type in set(
            list(self.champion_predictions.keys())
            + list(self.challenger_predictions.keys())
        ):
            for role, preds, correct, acc in [
                ("champion", self.champion_predictions, self.champion_correct, self.champion_accuracy),
                ("challenger", self.challenger_predictions, self.challenger_correct, self.challenger_accuracy),
            ]:
                if model_type not in preds:
                    continue
                key = f"ml:accuracy:{role}:{model_type}"
                data = {
                    "predictions": preds.get(model_type, 0),
                    "correct": correct.get(model_type, 0),
                    "accuracy": acc.get(model_type, 0.0),
                }
                try:
                    await redis.set(key, orjson.dumps(data), ex=_TTL_SECONDS)
                except Exception:
                    logger.warning("Failed to save accuracy for %s:%s", role, model_type)

    async def restore(self, redis) -> None:
        """Restore accuracy counters from Redis DB 4."""
        for model_type in self._model_types:
            for role in ("champion", "challenger"):
                key = f"ml:accuracy:{role}:{model_type}"
                try:
                    raw = await redis.get(key)
                    if raw is None:
                        continue
                    data = orjson.loads(raw)
                    if role == "champion":
                        self.champion_predictions[model_type] = data["predictions"]
                        self.champion_correct[model_type] = data["correct"]
                        self.champion_accuracy[model_type] = data["accuracy"]
                    else:
                        self.challenger_predictions[model_type] = data["predictions"]
                        self.challenger_correct[model_type] = data["correct"]
                        self.challenger_accuracy[model_type] = data["accuracy"]
                    logger.info(
                        "Restored %s accuracy for %s: %d/%d (%.1f%%)",
                        role, model_type,
                        data["correct"], data["predictions"],
                        data["accuracy"] * 100,
                    )
                except Exception:
                    logger.warning("Failed to restore accuracy for %s:%s", role, model_type)

    def get_status(self) -> dict[str, dict]:
        """Return accuracy status for all tracked models."""
        status: dict[str, dict] = {}
        all_types = set(
            list(self.champion_predictions.keys())
            + list(self.challenger_predictions.keys())
        )
        for mt in all_types:
            status[mt] = {
                "champion_predictions": self.champion_predictions.get(mt, 0),
                "champion_correct": self.champion_correct.get(mt, 0),
                "champion_accuracy": round(self.champion_accuracy.get(mt, 0.0), 4),
                "challenger_predictions": self.challenger_predictions.get(mt, 0),
                "challenger_correct": self.challenger_correct.get(mt, 0),
                "challenger_accuracy": round(self.challenger_accuracy.get(mt, 0.0), 4),
            }
        return status
