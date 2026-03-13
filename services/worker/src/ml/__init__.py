"""ML pipeline: feature engineering, training, validation, publishing."""

from .feature_engineering import OfflineFeatureEngineer
from .feature_expander import FeatureExpander, FeatureSpec
from .hyperopt import BayesianHyperOptimizer, OptimizationResult
from .model_publisher import ModelPublisher
from .model_registry import ModelTrainerRegistry, get_trainer, list_trainers
from .model_trainer import ModelTrainer
from .purged_cv import PurgedTimeSeriesCV
from .scoring import brier_score, calibration_error, compute_all_scores, log_loss_score
from .sentiment_scorer import SentimentScorer, aggregate_sentiment_scores
from .validation import ModelValidator

__all__ = [
    "BayesianHyperOptimizer",
    "FeatureExpander",
    "FeatureSpec",
    "ModelPublisher",
    "ModelTrainer",
    "ModelTrainerRegistry",
    "ModelValidator",
    "OfflineFeatureEngineer",
    "OptimizationResult",
    "PurgedTimeSeriesCV",
    "SentimentScorer",
    "aggregate_sentiment_scores",
    "brier_score",
    "calibration_error",
    "compute_all_scores",
    "get_trainer",
    "list_trainers",
    "log_loss_score",
]
