"""FinBERT-based financial sentiment scorer.

Uses ProsusAI/finbert (438MB, 110M params) for financial text classification.
CPU-only inference. Model loaded once at startup, cached.
Memory: ~500MB model + ~200MB inference overhead.
Latency: ~50-200ms per sentence on CPU.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class SentimentScorer:
    """FinBERT sentiment scorer with batch inference.

    Lazy-loads transformers pipeline on first use.
    """

    def __init__(self) -> None:
        self._pipe: Any = None

    def _ensure_model(self) -> None:
        if self._pipe is not None:
            return
        from transformers import pipeline

        logger.info("Loading FinBERT model (ProsusAI/finbert)...")
        self._pipe = pipeline(
            "text-classification",
            model="ProsusAI/finbert",
            tokenizer="ProsusAI/finbert",
            device=-1,
            batch_size=16,
            truncation=True,
            max_length=512,
        )
        logger.info("FinBERT model loaded.")

    def score_batch(self, texts: list[str]) -> list[tuple[str, float]]:
        """Score batch of texts. Returns [(label, confidence), ...]."""
        self._ensure_model()
        assert self._pipe is not None
        results: list[dict[str, Any]] = self._pipe(texts)
        return [(r["label"], r["score"]) for r in results]

    def to_numeric(self, label: str, confidence: float) -> float:
        """Convert label+confidence to -1.0..+1.0 score."""
        confidence = min(max(confidence, 0.0), 1.0)
        if label == "positive":
            return confidence
        elif label == "negative":
            return -confidence
        return 0.0


def aggregate_sentiment_scores(scores: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate multiple article scores into a single symbol sentiment.

    Weights by confidence x recency_weight.
    """
    if not scores:
        return {"score": 0.0, "confidence": 0.0, "article_count": 0}

    total_weight = 0.0
    weighted_score = 0.0
    total_confidence = 0.0

    for s in scores:
        w = s.get("confidence", 0.5) * s.get("recency_weight", 1.0)
        weighted_score += s["score"] * w
        total_confidence += s.get("confidence", 0.5)
        total_weight += w

    if total_weight == 0:
        return {"score": 0.0, "confidence": 0.0, "article_count": len(scores)}

    return {
        "score": max(-1.0, min(1.0, weighted_score / total_weight)),
        "confidence": total_confidence / len(scores),
        "article_count": len(scores),
    }
