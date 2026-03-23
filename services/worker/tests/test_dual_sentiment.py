"""Tests for DualSentimentScorer and multi-query news collection.

Covers: dual scoring (VADER+FinBERT), single-scorer fallback,
both-unavailable fallback, edge cases, batch scoring, custom weights,
and NewsCollector.collect_symbol_news() with deduplication.
"""
from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# DualSentimentScorer tests
# ---------------------------------------------------------------------------


class TestDualSentimentScorerBothAvailable:
    """Tests when both VADER and FinBERT are available (mocked)."""

    def test_combined_score_uses_weights(self) -> None:
        """Verify combined = 0.3 * vader + 0.7 * finbert."""
        from src.ml.sentiment_scorer import DualSentimentScorer

        vader_compound = 0.8
        finbert_numeric = 0.6

        with (
            patch.object(
                DualSentimentScorer, "_init_vader"
            ) as mock_vader_init,
            patch.object(
                DualSentimentScorer, "_init_finbert"
            ) as mock_finbert_init,
        ):
            # Mock VADER
            mock_vader = MagicMock()
            mock_vader.polarity_scores.return_value = {"compound": vader_compound}
            mock_vader_init.return_value = mock_vader

            # Mock FinBERT (SentimentScorer)
            mock_finbert = MagicMock()
            mock_finbert.score_batch.return_value = [("positive", 0.6)]
            mock_finbert.to_numeric.return_value = finbert_numeric
            mock_finbert_init.return_value = mock_finbert

            scorer = DualSentimentScorer(vader_weight=0.3, finbert_weight=0.7)
            result = scorer.score_text("stocks surged today")

        expected = 0.3 * vader_compound + 0.7 * finbert_numeric
        assert result == pytest.approx(expected)

    def test_combined_negative_score(self) -> None:
        """Verify negative text produces negative combined score."""
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader"
            ) as mock_vader_init,
            patch.object(
                DualSentimentScorer, "_init_finbert"
            ) as mock_finbert_init,
        ):
            mock_vader = MagicMock()
            mock_vader.polarity_scores.return_value = {"compound": -0.7}
            mock_vader_init.return_value = mock_vader

            mock_finbert = MagicMock()
            mock_finbert.score_batch.return_value = [("negative", 0.8)]
            mock_finbert.to_numeric.return_value = -0.8
            mock_finbert_init.return_value = mock_finbert

            scorer = DualSentimentScorer()
            result = scorer.score_text("market crashed badly")

        expected = 0.3 * (-0.7) + 0.7 * (-0.8)
        assert result == pytest.approx(expected)
        assert result < 0

    def test_combined_score_clamped_to_range(self) -> None:
        """Verify output is clamped to [-1, 1] even with extreme inputs."""
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader"
            ) as mock_vader_init,
            patch.object(
                DualSentimentScorer, "_init_finbert"
            ) as mock_finbert_init,
        ):
            mock_vader = MagicMock()
            mock_vader.polarity_scores.return_value = {"compound": 1.0}
            mock_vader_init.return_value = mock_vader

            mock_finbert = MagicMock()
            mock_finbert.score_batch.return_value = [("positive", 1.0)]
            mock_finbert.to_numeric.return_value = 1.0
            mock_finbert_init.return_value = mock_finbert

            scorer = DualSentimentScorer()
            result = scorer.score_text("extremely positive news")

        assert -1.0 <= result <= 1.0


class TestDualSentimentScorerVaderOnly:
    """Tests when only VADER is available (FinBERT unavailable)."""

    def test_vader_only_positive(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader"
            ) as mock_vader_init,
            patch.object(
                DualSentimentScorer, "_init_finbert",
                return_value=None,
            ),
        ):
            mock_vader = MagicMock()
            mock_vader.polarity_scores.return_value = {"compound": 0.75}
            mock_vader_init.return_value = mock_vader

            scorer = DualSentimentScorer()
            result = scorer.score_text("stocks surged today")

        assert result == pytest.approx(0.75)

    def test_vader_only_negative(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader"
            ) as mock_vader_init,
            patch.object(
                DualSentimentScorer, "_init_finbert",
                return_value=None,
            ),
        ):
            mock_vader = MagicMock()
            mock_vader.polarity_scores.return_value = {"compound": -0.65}
            mock_vader_init.return_value = mock_vader

            scorer = DualSentimentScorer()
            result = scorer.score_text("market crashed badly")

        assert result == pytest.approx(-0.65)

    def test_vader_only_neutral(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader"
            ) as mock_vader_init,
            patch.object(
                DualSentimentScorer, "_init_finbert",
                return_value=None,
            ),
        ):
            mock_vader = MagicMock()
            mock_vader.polarity_scores.return_value = {"compound": 0.02}
            mock_vader_init.return_value = mock_vader

            scorer = DualSentimentScorer()
            result = scorer.score_text("the market was open today")

        assert abs(result) < 0.1


class TestDualSentimentScorerFinBERTOnly:
    """Tests when only FinBERT is available (VADER unavailable)."""

    def test_finbert_only_fallback(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader",
                return_value=None,
            ),
            patch.object(
                DualSentimentScorer, "_init_finbert"
            ) as mock_finbert_init,
        ):
            mock_finbert = MagicMock()
            mock_finbert.score_batch.return_value = [("positive", 0.9)]
            mock_finbert.to_numeric.return_value = 0.9
            mock_finbert_init.return_value = mock_finbert

            scorer = DualSentimentScorer()
            result = scorer.score_text("great earnings report")

        assert result == pytest.approx(0.9)

    def test_finbert_only_uses_to_numeric(self) -> None:
        """Verify FinBERT path calls score_batch then to_numeric."""
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader",
                return_value=None,
            ),
            patch.object(
                DualSentimentScorer, "_init_finbert"
            ) as mock_finbert_init,
        ):
            mock_finbert = MagicMock()
            mock_finbert.score_batch.return_value = [("negative", 0.85)]
            mock_finbert.to_numeric.return_value = -0.85
            mock_finbert_init.return_value = mock_finbert

            scorer = DualSentimentScorer()
            result = scorer.score_text("company reported losses")

        mock_finbert.score_batch.assert_called_once()
        mock_finbert.to_numeric.assert_called_once_with("negative", 0.85)
        assert result == pytest.approx(-0.85)


class TestDualSentimentScorerNeitherAvailable:
    """Tests when neither VADER nor FinBERT is available."""

    def test_both_unavailable_returns_zero(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader",
                return_value=None,
            ),
            patch.object(
                DualSentimentScorer, "_init_finbert",
                return_value=None,
            ),
        ):
            scorer = DualSentimentScorer()
            result = scorer.score_text("any text at all")

        assert result == 0.0

    def test_both_unavailable_batch_returns_zeros(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader",
                return_value=None,
            ),
            patch.object(
                DualSentimentScorer, "_init_finbert",
                return_value=None,
            ),
        ):
            scorer = DualSentimentScorer()
            results = scorer.score_batch(["text one", "text two", "text three"])

        assert results == [0.0, 0.0, 0.0]


class TestDualSentimentScorerEdgeCases:
    """Edge case tests for DualSentimentScorer."""

    def test_empty_text_returns_zero(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(DualSentimentScorer, "_init_vader", return_value=None),
            patch.object(DualSentimentScorer, "_init_finbert", return_value=None),
        ):
            scorer = DualSentimentScorer()
            assert scorer.score_text("") == 0.0

    def test_whitespace_text_returns_zero(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(DualSentimentScorer, "_init_vader", return_value=None),
            patch.object(DualSentimentScorer, "_init_finbert", return_value=None),
        ):
            scorer = DualSentimentScorer()
            assert scorer.score_text("   \n\t  ") == 0.0

    def test_batch_scoring_multiple_texts(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader"
            ) as mock_vader_init,
            patch.object(
                DualSentimentScorer, "_init_finbert",
                return_value=None,
            ),
        ):
            mock_vader = MagicMock()
            mock_vader.polarity_scores.side_effect = [
                {"compound": 0.8},
                {"compound": -0.5},
                {"compound": 0.0},
            ]
            mock_vader_init.return_value = mock_vader

            scorer = DualSentimentScorer()
            results = scorer.score_batch(["good", "bad", "neutral"])

        assert len(results) == 3
        assert results[0] == pytest.approx(0.8)
        assert results[1] == pytest.approx(-0.5)
        assert results[2] == pytest.approx(0.0)

    def test_custom_weights_equal(self) -> None:
        """Custom 50/50 weights produce simple average."""
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader"
            ) as mock_vader_init,
            patch.object(
                DualSentimentScorer, "_init_finbert"
            ) as mock_finbert_init,
        ):
            mock_vader = MagicMock()
            mock_vader.polarity_scores.return_value = {"compound": 0.6}
            mock_vader_init.return_value = mock_vader

            mock_finbert = MagicMock()
            mock_finbert.score_batch.return_value = [("positive", 0.4)]
            mock_finbert.to_numeric.return_value = 0.4
            mock_finbert_init.return_value = mock_finbert

            scorer = DualSentimentScorer(vader_weight=0.5, finbert_weight=0.5)
            result = scorer.score_text("mixed signals")

        expected = 0.5 * 0.6 + 0.5 * 0.4
        assert result == pytest.approx(expected)

    def test_invalid_weights_raise_valueerror(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(DualSentimentScorer, "_init_vader", return_value=None),
            patch.object(DualSentimentScorer, "_init_finbert", return_value=None),
        ):
            with pytest.raises(ValueError, match="vader_weight"):
                DualSentimentScorer(vader_weight=-0.1, finbert_weight=0.7)
            with pytest.raises(ValueError, match="finbert_weight"):
                DualSentimentScorer(vader_weight=0.3, finbert_weight=1.5)

    def test_vader_exception_falls_through_to_finbert(self) -> None:
        """If VADER raises at score time, fall back to FinBERT only."""
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader"
            ) as mock_vader_init,
            patch.object(
                DualSentimentScorer, "_init_finbert"
            ) as mock_finbert_init,
        ):
            mock_vader = MagicMock()
            mock_vader.polarity_scores.side_effect = RuntimeError("VADER broke")
            mock_vader_init.return_value = mock_vader

            mock_finbert = MagicMock()
            mock_finbert.score_batch.return_value = [("positive", 0.7)]
            mock_finbert.to_numeric.return_value = 0.7
            mock_finbert_init.return_value = mock_finbert

            scorer = DualSentimentScorer()
            result = scorer.score_text("test text")

        # VADER failed at runtime, should fall back to FinBERT only
        assert result == pytest.approx(0.7)

    def test_finbert_exception_falls_through_to_vader(self) -> None:
        """If FinBERT raises at score time, fall back to VADER only."""
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(
                DualSentimentScorer, "_init_vader"
            ) as mock_vader_init,
            patch.object(
                DualSentimentScorer, "_init_finbert"
            ) as mock_finbert_init,
        ):
            mock_vader = MagicMock()
            mock_vader.polarity_scores.return_value = {"compound": 0.55}
            mock_vader_init.return_value = mock_vader

            mock_finbert = MagicMock()
            mock_finbert.score_batch.side_effect = RuntimeError("FinBERT broke")
            mock_finbert_init.return_value = mock_finbert

            scorer = DualSentimentScorer()
            result = scorer.score_text("test text")

        # FinBERT failed at runtime, should fall back to VADER only
        assert result == pytest.approx(0.55)

    def test_properties_report_availability(self) -> None:
        from src.ml.sentiment_scorer import DualSentimentScorer

        with (
            patch.object(DualSentimentScorer, "_init_vader") as mock_v,
            patch.object(DualSentimentScorer, "_init_finbert") as mock_f,
        ):
            mock_v.return_value = MagicMock()
            mock_f.return_value = MagicMock()
            scorer = DualSentimentScorer()
            assert scorer.vader_available is True
            assert scorer.finbert_available is True

        with (
            patch.object(DualSentimentScorer, "_init_vader", return_value=None),
            patch.object(DualSentimentScorer, "_init_finbert", return_value=None),
        ):
            scorer2 = DualSentimentScorer()
            assert scorer2.vader_available is False
            assert scorer2.finbert_available is False


# ---------------------------------------------------------------------------
# Multi-query news collection tests
# ---------------------------------------------------------------------------


def _make_feed_entry(
    title: str,
    url: str,
    summary: str = "",
) -> MagicMock:
    """Create a mock feedparser entry."""
    entry = MagicMock()
    entry.get = lambda k, default="": {
        "title": title,
        "summary": summary,
        "link": url,
    }.get(k, default)
    entry.published_parsed = None
    return entry


def _make_feed_result(entries: list[MagicMock]) -> MagicMock:
    """Create a mock feedparser.parse() result."""
    feed = MagicMock()
    feed.entries = entries
    return feed


class TestCollectSymbolNews:
    """Tests for NewsCollector.collect_symbol_news()."""

    def test_generates_all_query_templates(self) -> None:
        """Verify 7 queries generated for one symbol."""
        from src.ml.news_collector import SYMBOL_QUERY_TEMPLATES, NewsCollector

        mock_fp = MagicMock()
        mock_fp.parse.return_value = _make_feed_result([])

        with patch.dict("sys.modules", {"feedparser": mock_fp}):
            collector = NewsCollector()
            collector.collect_symbol_news("NSE:RELIANCE")

        # Each template produces one feedparser.parse() call
        assert mock_fp.parse.call_count == len(SYMBOL_QUERY_TEMPLATES)

    def test_symbol_extraction_from_canonical(self) -> None:
        """'NSE:RELIANCE' -> queries use 'RELIANCE'."""
        from src.ml.news_collector import NewsCollector

        mock_fp = MagicMock()
        mock_fp.parse.return_value = _make_feed_result([])

        with patch.dict("sys.modules", {"feedparser": mock_fp}):
            collector = NewsCollector()
            collector.collect_symbol_news("NSE:RELIANCE")

        # Every query URL should contain "RELIANCE"
        for call_args in mock_fp.parse.call_args_list:
            url_arg = call_args[0][0]
            assert "RELIANCE" in url_arg

    def test_symbol_without_prefix(self) -> None:
        """Plain 'INFY' symbol also works."""
        from src.ml.news_collector import NewsCollector

        mock_fp = MagicMock()
        mock_fp.parse.return_value = _make_feed_result([])

        with patch.dict("sys.modules", {"feedparser": mock_fp}):
            collector = NewsCollector()
            collector.collect_symbol_news("INFY")

        for call_args in mock_fp.parse.call_args_list:
            url_arg = call_args[0][0]
            assert "INFY" in url_arg

    def test_deduplication_by_url(self) -> None:
        """Same article URL from multiple queries is counted once."""
        from src.ml.news_collector import NewsCollector

        # Same article returned from multiple queries
        shared_entry = _make_feed_entry(
            title="RELIANCE Q4 earnings",
            url="https://example.com/reliance-q4",
        )
        unique_entry = _make_feed_entry(
            title="RELIANCE stock outlook",
            url="https://example.com/reliance-outlook",
        )

        call_count = 0

        def mock_parse(url: str) -> MagicMock:
            nonlocal call_count
            call_count += 1
            if call_count <= 3:
                # First 3 queries return the same shared article
                return _make_feed_result([shared_entry])
            elif call_count == 4:
                # 4th query returns a unique article
                return _make_feed_result([unique_entry])
            return _make_feed_result([])

        mock_fp = MagicMock()
        mock_fp.parse.side_effect = mock_parse

        with patch.dict("sys.modules", {"feedparser": mock_fp}):
            collector = NewsCollector()
            articles = collector.collect_symbol_news("NSE:RELIANCE")

        # Should only have 2 unique articles (not 4+)
        urls = [a["url"] for a in articles]
        assert len(urls) == len(set(urls))
        assert len(articles) == 2

    def test_max_articles_per_query(self) -> None:
        """Respects max_articles_per_query limit."""
        from src.ml.news_collector import NewsCollector

        entries = [
            _make_feed_entry(
                title=f"Article {i}",
                url=f"https://example.com/article-{i}",
            )
            for i in range(15)
        ]

        mock_fp = MagicMock()
        mock_fp.parse.return_value = _make_feed_result(entries)

        with patch.dict("sys.modules", {"feedparser": mock_fp}):
            collector = NewsCollector()
            articles = collector.collect_symbol_news(
                "NSE:TCS", max_articles_per_query=5,
            )

        # Each query limited to 5, but dedup across queries
        # (all queries return same 15 entries, limited to 5 each,
        # but URLs overlap so dedup kicks in)
        # First query returns entries 0-4, subsequent queries return same entries
        # so dedup means only 5 unique articles
        assert len(articles) <= 5 * 7  # theoretical max
        # But practically all queries return same URLs, so only 5 unique
        assert len(articles) == 5

    def test_feedparser_unavailable_returns_empty(self) -> None:
        """Returns empty list if feedparser not installed."""
        from src.ml.news_collector import NewsCollector

        with patch.dict("sys.modules", {"feedparser": None}):
            collector = NewsCollector()
            # feedparser is None in sys.modules, but the actual import
            # inside collect_symbol_news uses `import feedparser`
            # We need to make the import fail
            pass

        # Test the actual ImportError path by patching builtins
        import builtins
        original_import = builtins.__import__

        def fail_feedparser(name: str, *args: Any, **kwargs: Any) -> Any:
            if name == "feedparser":
                raise ImportError("no feedparser")
            return original_import(name, *args, **kwargs)

        with patch.object(builtins, "__import__", side_effect=fail_feedparser):
            collector = NewsCollector()
            articles = collector.collect_symbol_news("NSE:RELIANCE")
            assert articles == []

    def test_failed_query_skipped_gracefully(self) -> None:
        """If one query fails, others still succeed."""
        from src.ml.news_collector import NewsCollector

        call_count = 0

        def mock_parse(url: str) -> MagicMock:
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                raise ConnectionError("network error")
            entry = _make_feed_entry(
                title=f"Article from query {call_count}",
                url=f"https://example.com/q{call_count}",
            )
            return _make_feed_result([entry])

        mock_fp = MagicMock()
        mock_fp.parse.side_effect = mock_parse

        with patch.dict("sys.modules", {"feedparser": mock_fp}):
            collector = NewsCollector()
            articles = collector.collect_symbol_news("NSE:HDFCBANK")

        # 7 templates, 1 failed = 6 successful queries
        assert len(articles) == 6

    def test_custom_query_templates(self) -> None:
        """Custom query templates can be passed."""
        from src.ml.news_collector import NewsCollector

        custom_templates = ("{symbol} dividend", "{symbol} buyback")

        mock_fp = MagicMock()
        mock_fp.parse.return_value = _make_feed_result([])

        with patch.dict("sys.modules", {"feedparser": mock_fp}):
            collector = NewsCollector()
            collector.collect_symbol_news(
                "NSE:ITC",
                query_templates=custom_templates,
            )

        assert mock_fp.parse.call_count == 2
        urls = [call[0][0] for call in mock_fp.parse.call_args_list]
        assert any("dividend" in u for u in urls)
        assert any("buyback" in u for u in urls)
