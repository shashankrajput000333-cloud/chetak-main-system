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


class DualSentimentScorer:
    """Combined VADER (lexicon) + FinBERT (transformer) sentiment scorer.

    Combined score: 0.3 * VADER + 0.7 * FinBERT.
    Falls back gracefully if either is unavailable.
    """

    def __init__(self, vader_weight: float = 0.3, finbert_weight: float = 0.7) -> None:
        if not 0.0 <= vader_weight <= 1.0:
            msg = f"vader_weight must be in [0, 1], got {vader_weight}"
            raise ValueError(msg)
        if not 0.0 <= finbert_weight <= 1.0:
            msg = f"finbert_weight must be in [0, 1], got {finbert_weight}"
            raise ValueError(msg)
        self._vader_weight = vader_weight
        self._finbert_weight = finbert_weight
        self._vader = self._init_vader()
        self._finbert = self._init_finbert()

    @staticmethod
    def _init_vader() -> Any:
        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

            return SentimentIntensityAnalyzer()
        except ImportError:
            return None

    def _init_finbert(self) -> SentimentScorer | None:
        try:
            return SentimentScorer()
        except Exception:
            return None

    def score_text(self, text: str) -> float:
        """Score a single text. Returns value in [-1.0, +1.0]."""
        if not text or not text.strip():
            return 0.0
        vader_score = 0.0
        finbert_score = 0.0
        vader_ok = self._vader is not None
        finbert_ok = self._finbert is not None
        if vader_ok:
            try:
                vader_score = self._vader.polarity_scores(text)["compound"]
            except Exception:
                vader_ok = False
        if finbert_ok:
            try:
                result = self._finbert.score_batch([text])
                if result and isinstance(result[0], tuple):
                    label, confidence = result[0]
                    if hasattr(self._finbert, "to_numeric"):
                        finbert_score = self._finbert.to_numeric(label, confidence)
                    else:
                        # Fallback: positive→+conf, negative→-conf
                        finbert_score = confidence if label == "positive" else -confidence
                elif result:
                    finbert_score = float(result[0])
            except Exception:
                finbert_ok = False
        if vader_ok and finbert_ok:
            return self._vader_weight * vader_score + self._finbert_weight * finbert_score
        elif vader_ok:
            return vader_score
        elif finbert_ok:
            return finbert_score
        return 0.0

    @property
    def vader_available(self) -> bool:
        """Whether VADER scorer is loaded."""
        return self._vader is not None

    @property
    def finbert_available(self) -> bool:
        """Whether FinBERT scorer is loaded."""
        return self._finbert is not None

    def score_batch(self, texts: list[str]) -> list[float]:
        """Score a batch of texts."""
        return [self.score_text(t) for t in texts]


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
