"""Tests for FinBERT sentiment scorer."""
from __future__ import annotations

import pytest


class TestSentimentScorer:
    def test_to_numeric_positive(self) -> None:
        from src.ml.sentiment_scorer import SentimentScorer

        scorer = SentimentScorer.__new__(SentimentScorer)
        assert scorer.to_numeric("positive", 0.95) == pytest.approx(0.95)

    def test_to_numeric_negative(self) -> None:
        from src.ml.sentiment_scorer import SentimentScorer

        scorer = SentimentScorer.__new__(SentimentScorer)
        assert scorer.to_numeric("negative", 0.80) == pytest.approx(-0.80)

    def test_to_numeric_neutral(self) -> None:
        from src.ml.sentiment_scorer import SentimentScorer

        scorer = SentimentScorer.__new__(SentimentScorer)
        assert scorer.to_numeric("neutral", 0.70) == pytest.approx(0.0)

    def test_to_numeric_clamped_high(self) -> None:
        from src.ml.sentiment_scorer import SentimentScorer

        scorer = SentimentScorer.__new__(SentimentScorer)
        assert scorer.to_numeric("positive", 1.5) == pytest.approx(1.0)
        assert scorer.to_numeric("negative", 1.5) == pytest.approx(-1.0)

    def test_to_numeric_clamped_low(self) -> None:
        from src.ml.sentiment_scorer import SentimentScorer

        scorer = SentimentScorer.__new__(SentimentScorer)
        assert scorer.to_numeric("positive", -0.5) == pytest.approx(0.0)
        assert scorer.to_numeric("negative", -0.5) == pytest.approx(0.0)


class TestAggregateSentimentScores:
    def test_aggregate_weighted(self) -> None:
        from src.ml.sentiment_scorer import aggregate_sentiment_scores

        scores = [
            {"score": 0.8, "confidence": 0.9, "recency_weight": 1.0},
            {"score": -0.3, "confidence": 0.7, "recency_weight": 0.5},
        ]
        result = aggregate_sentiment_scores(scores)
        assert -1.0 <= result["score"] <= 1.0
        assert result["article_count"] == 2
        assert result["confidence"] > 0.0

    def test_aggregate_empty_returns_neutral(self) -> None:
        from src.ml.sentiment_scorer import aggregate_sentiment_scores

        result = aggregate_sentiment_scores([])
        assert result["score"] == 0.0
        assert result["confidence"] == 0.0
        assert result["article_count"] == 0

    def test_aggregate_single_score(self) -> None:
        from src.ml.sentiment_scorer import aggregate_sentiment_scores

        scores = [{"score": 0.6, "confidence": 0.85, "recency_weight": 1.0}]
        result = aggregate_sentiment_scores(scores)
        assert result["score"] == pytest.approx(0.6)
        assert result["confidence"] == pytest.approx(0.85)
        assert result["article_count"] == 1

    def test_aggregate_default_weights(self) -> None:
        from src.ml.sentiment_scorer import aggregate_sentiment_scores

        scores = [{"score": 0.5}, {"score": -0.5}]
        result = aggregate_sentiment_scores(scores)
        assert result["score"] == pytest.approx(0.0)
        assert result["article_count"] == 2

    def test_aggregate_clamps_output(self) -> None:
        from src.ml.sentiment_scorer import aggregate_sentiment_scores

        scores = [
            {"score": 1.0, "confidence": 1.0, "recency_weight": 1.0},
            {"score": 1.0, "confidence": 1.0, "recency_weight": 1.0},
        ]
        result = aggregate_sentiment_scores(scores)
        assert result["score"] <= 1.0
        assert result["score"] >= -1.0
