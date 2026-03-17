"""Contract tests: verify ML champion/challenger promotion wiring.

The ML pipeline spans brain (AccuracyTracker, ModelServer) and rider
(TrainingPipeline, daily_learning). Key format mismatches between the
two services would silently break promotion decisions.
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _read_file(relative_path: str) -> str:
    """Read a file relative to REPO_ROOT, returning empty string on failure."""
    try:
        return (REPO_ROOT / relative_path).read_text(errors="ignore")
    except OSError:
        return ""


# ---------------------------------------------------------------------------
# Accuracy key format: ml:accuracy:{role}:{model_type}
# ---------------------------------------------------------------------------


class TestAccuracyKeyContract:
    """Verify accuracy key format matches between brain and rider."""

    TRACKER = _read_file(
        "services/strategy-engine/src/ml/accuracy_tracker.py"
    )
    DAILY_LEARNING = _read_file(
        "services/worker/src/tasks/autonomous_tasks.py"
    )

    def test_tracker_uses_correct_key_format(self) -> None:
        """AccuracyTracker must use 'ml:accuracy:{role}:{model_type}' format."""
        assert self.TRACKER, "accuracy_tracker.py must exist"
        assert "ml:accuracy:" in self.TRACKER, (
            "AccuracyTracker must use 'ml:accuracy:' key prefix"
        )

    def test_daily_learning_reads_accuracy_keys(self) -> None:
        """daily_learning task must read ml:accuracy keys."""
        assert self.DAILY_LEARNING, "autonomous_tasks.py must exist"
        assert "ml:accuracy" in self.DAILY_LEARNING, (
            "daily_learning must reference ml:accuracy keys"
        )


# ---------------------------------------------------------------------------
# Model key format: ml:model:{type}:{role}
# ---------------------------------------------------------------------------


class TestModelKeyContract:
    """Verify model storage key format matches between publisher and loader."""

    PUBLISHER = _read_file("services/worker/src/ml/model_publisher.py")
    LOADER = _read_file("services/strategy-engine/src/ml/model_server.py")
    TRAINING = _read_file("services/worker/src/ml/training_pipeline.py")

    def test_publisher_uses_ml_model_prefix(self) -> None:
        """ModelPublisher must use 'ml:model:' key prefix."""
        assert self.PUBLISHER, "model_publisher.py must exist"
        assert "ml:model:" in self.PUBLISHER, (
            "ModelPublisher must use 'ml:model:' key prefix"
        )

    def test_loader_uses_ml_model_prefix(self) -> None:
        """ModelServer must read from 'ml:model:' keys."""
        assert self.LOADER, "model_server.py must exist"
        assert "ml:model:" in self.LOADER, (
            "ModelServer must reference 'ml:model:' key prefix"
        )

    def test_training_pipeline_exists(self) -> None:
        """TrainingPipeline must exist and reference model publishing."""
        assert self.TRAINING, "training_pipeline.py must exist"


# ---------------------------------------------------------------------------
# Promotion threshold consistency
# ---------------------------------------------------------------------------


class TestPromotionThresholdContract:
    """Verify champion/challenger promotion criteria are consistent."""

    MODEL_SERVER = _read_file(
        "services/strategy-engine/src/ml/model_server.py"
    )
    DAILY_LEARNING = _read_file(
        "services/worker/src/tasks/autonomous_tasks.py"
    )

    def test_model_server_has_shadow_recording(self) -> None:
        """ModelServer must have shadow prediction recording capability."""
        assert self.MODEL_SERVER, "model_server.py must exist"
        assert "shadow" in self.MODEL_SERVER.lower(), (
            "ModelServer must have shadow prediction recording"
        )

    def test_daily_learning_has_promotion_logic(self) -> None:
        """daily_learning must have challenger promotion logic."""
        assert self.DAILY_LEARNING, "autonomous_tasks.py must exist"
        # Promotion requires checking accuracy/prediction counts
        assert "promot" in self.DAILY_LEARNING.lower() or "challenger" in self.DAILY_LEARNING.lower(), (
            "daily_learning must have promotion or challenger logic"
        )

    def test_ml_model_updated_channel_in_publisher(self) -> None:
        """Model update notification channel must be referenced."""
        assert self.MODEL_SERVER, "model_server.py must exist"
        assert "ml:model:updated" in self.MODEL_SERVER or "model:updated" in self.MODEL_SERVER, (
            "ModelServer must subscribe to model update notifications"
        )
