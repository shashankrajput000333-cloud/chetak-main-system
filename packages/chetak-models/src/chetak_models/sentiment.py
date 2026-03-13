"""Sentiment data models."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True, slots=True)
class NewsArticle:
    """A news article with extracted metadata."""

    url: str
    title: str
    text: str
    source: str
    published_at: datetime
    symbols: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class SentimentResult:
    """Aggregated sentiment for a symbol."""

    symbol: str
    score: float  # -1.0 to +1.0
    confidence: float  # 0.0 to 1.0
    article_count: int
    source_breakdown: dict[str, float] = field(default_factory=dict)
    computed_at: datetime = field(default_factory=datetime.utcnow)
