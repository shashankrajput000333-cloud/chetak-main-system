"""ML pipeline: feature engineering, training, validation, publishing."""

from .feature_engineering import OfflineFeatureEngineer
from .feature_expander import FeatureExpander, FeatureSpec
from .hyperopt import BayesianHyperOptimizer, OptimizationResult
from .labeling import BarrierConfig, Label, TripleBarrierLabeler
from .model_publisher import ModelPublisher
from .model_registry import ModelTrainerRegistry, get_trainer, list_trainers
from .model_trainer import ModelTrainer
from .purged_cv import PurgedTimeSeriesCV
from .scoring import brier_score, calibration_error, compute_all_scores, log_loss_score
from .sentiment_scorer import SentimentScorer, aggregate_sentiment_scores
from .validation import ModelValidator

try:
    from .transformer_trainer import TransformerModelWrapper, TransformerTrainer
except ImportError:
    pass

try:
    from .rl_trainer import RLTrainer
except ImportError:
    pass

try:
    from .gp_evolver import EvolvedRule, GPConfig, GPEvolver
except ImportError:
    pass

__all__ = [
    "BarrierConfig",
    "BayesianHyperOptimizer",
    "EvolvedRule",
    "FeatureExpander",
    "FeatureSpec",
    "GPConfig",
    "GPEvolver",
    "Label",
    "ModelPublisher",
    "ModelTrainer",
    "ModelTrainerRegistry",
    "ModelValidator",
    "OfflineFeatureEngineer",
    "OptimizationResult",
    "PurgedTimeSeriesCV",
    "RLTrainer",
    "SentimentScorer",
    "TransformerModelWrapper",
    "TransformerTrainer",
    "TripleBarrierLabeler",
    "aggregate_sentiment_scores",
    "brier_score",
    "calibration_error",
    "compute_all_scores",
    "get_trainer",
    "list_trainers",
    "log_loss_score",
]
