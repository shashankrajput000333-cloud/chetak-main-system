"""Tests for news collector."""
from __future__ import annotations

import sys
from types import ModuleType
from unittest.mock import MagicMock, patch

import pytest

# Stub feedparser before importing news_collector so patch() can resolve it
_fake_feedparser = ModuleType("feedparser")
_fake_feedparser.parse = MagicMock()  # type: ignore[attr-defined]


def _make_entry(
    title: str = "Article",
    summary: str = "Text",
    link: str = "http://example.com",
    published_parsed: object = None,
) -> dict:
    """Create a dict that mimics a feedparser entry (supports .get() and hasattr)."""
    entry = {
        "title": title,
        "summary": summary,
        "link": link,
    }
    if published_parsed is not None:
        entry["published_parsed"] = published_parsed
    return entry


@pytest.fixture(autouse=True)
def _stub_feedparser():
    """Ensure feedparser is importable for patch() resolution."""
    was_present = "feedparser" in sys.modules
    sys.modules["feedparser"] = _fake_feedparser
    yield
    if not was_present:
        sys.modules.pop("feedparser", None)


class TestNewsCollector:
    def test_collect_returns_articles(self) -> None:
        from src.ml.news_collector import NewsCollector

        mock_feed = MagicMock()
        mock_feed.entries = [_make_entry(title="Test Article", summary="Test text")]

        with patch("feedparser.parse", return_value=mock_feed):
            collector = NewsCollector(feeds=[{"name": "Test", "url": "http://test.com/rss"}])
            articles = collector.collect()
            assert len(articles) == 1
            assert articles[0]["title"] == "Test Article"
            assert articles[0]["source"] == "Test"
            assert articles[0]["url"] == "http://example.com"

    def test_collect_empty_on_import_error(self) -> None:
        from src.ml.news_collector import NewsCollector

        with patch.dict("sys.modules", {"feedparser": None}):
            collector = NewsCollector()
            articles = collector.collect()
            assert articles == []

    def test_max_articles_limit(self) -> None:
        from src.ml.news_collector import NewsCollector

        mock_feed = MagicMock()
        mock_feed.entries = [
            _make_entry(title=f"Article {i}", link=f"http://example.com/{i}")
            for i in range(30)
        ]

        with patch("feedparser.parse", return_value=mock_feed):
            collector = NewsCollector(feeds=[{"name": "Test", "url": "http://test.com/rss"}])
            articles = collector.collect(max_articles=5)
            assert len(articles) == 5

    def test_multiple_feeds(self) -> None:
        from src.ml.news_collector import NewsCollector

        mock_feed = MagicMock()
        mock_feed.entries = [_make_entry(title="Article 1", link="http://example.com/1")]

        feeds = [
            {"name": "Feed A", "url": "http://a.com/rss"},
            {"name": "Feed B", "url": "http://b.com/rss"},
        ]
        with patch("feedparser.parse", return_value=mock_feed):
            collector = NewsCollector(feeds=feeds)
            articles = collector.collect()
            assert len(articles) == 2

    def test_feed_error_continues_to_next(self) -> None:
        from src.ml.news_collector import NewsCollector

        call_count = 0

        def side_effect(url: str) -> MagicMock:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ConnectionError("Network error")
            mock_feed = MagicMock()
            mock_feed.entries = [_make_entry(title="Good Article")]
            return mock_feed

        feeds = [
            {"name": "Bad Feed", "url": "http://bad.com/rss"},
            {"name": "Good Feed", "url": "http://good.com/rss"},
        ]
        with patch("feedparser.parse", side_effect=side_effect):
            collector = NewsCollector(feeds=feeds)
            articles = collector.collect()
            assert len(articles) == 1
            assert articles[0]["title"] == "Good Article"

    def test_parse_date_with_published_parsed(self) -> None:
        import time

        from src.ml.news_collector import NewsCollector

        entry = MagicMock()
        entry.published_parsed = time.gmtime(1700000000)

        dt = NewsCollector._parse_date(entry)
        assert dt.year == 2023

    def test_parse_date_without_published_parsed(self) -> None:
        from src.ml.news_collector import NewsCollector

        entry = MagicMock(spec=[])  # No published_parsed attribute

        dt = NewsCollector._parse_date(entry)
        assert dt.tzinfo is not None  # Should be timezone-aware
