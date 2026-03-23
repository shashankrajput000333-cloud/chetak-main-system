"""Indian financial news collector via RSS feeds.

Fetches articles from Moneycontrol, Economic Times, LiveMint, NDTV Profit.
Uses feedparser for RSS and newspaper4k for article text extraction.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger(__name__)

# Indian financial news RSS feeds
INDIAN_NEWS_FEEDS: list[dict[str, str]] = [
    {"name": "Moneycontrol", "url": "https://www.moneycontrol.com/rss/latestnews.xml"},
    {"name": "Economic Times Markets", "url": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"},
    {"name": "LiveMint Markets", "url": "https://www.livemint.com/rss/markets"},
    {"name": "NDTV Profit", "url": "https://feeds.feedburner.com/ndtvprofit-latest"},
]


SYMBOL_QUERY_TEMPLATES: tuple[str, ...] = (
    "{symbol} stock",
    "{symbol} earnings",
    "{symbol} market",
    "{symbol} outlook",
    "{symbol} analyst",
    "{symbol} quarterly results",
    "{symbol} management",
)


class NewsCollector:
    """Collect financial news from Indian RSS feeds."""

    def __init__(self, feeds: list[dict[str, str]] | None = None) -> None:
        self._feeds = feeds or INDIAN_NEWS_FEEDS

    def collect(self, max_articles: int = 50) -> list[dict[str, Any]]:
        """Fetch articles from all configured RSS feeds.

        Returns list of dicts with keys: title, text, url, source, published_at.
        """
        try:
            import feedparser
        except ImportError:
            logger.warning("feedparser not installed, skipping news collection")
            return []

        articles: list[dict[str, Any]] = []
        for feed_config in self._feeds:
            try:
                entries = self._fetch_feed(feedparser, feed_config)
                articles.extend(entries)
            except Exception:
                logger.exception("Failed to fetch feed: %s", feed_config["name"])

            if len(articles) >= max_articles:
                break

        return articles[:max_articles]

    def collect_symbol_news(
        self,
        symbol: str,
        max_articles_per_query: int = 10,
        query_templates: tuple[str, ...] | None = None,
    ) -> list[dict[str, Any]]:
        """Collect news for a specific symbol using multiple query variations.

        Deduplicates articles by URL across all queries.
        """
        try:
            import feedparser
        except ImportError:
            logger.warning("feedparser not installed, skipping symbol news")
            return []

        company = symbol.split(":")[-1] if ":" in symbol else symbol
        templates = query_templates or SYMBOL_QUERY_TEMPLATES
        seen_urls: set[str] = set()
        articles: list[dict[str, Any]] = []

        for template in templates:
            query = template.format(symbol=company)
            rss_url = f"https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
            try:
                feed = feedparser.parse(rss_url)
                for entry in feed.entries[:max_articles_per_query]:
                    url = entry.get("link", "")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        articles.append({
                            "title": entry.get("title", ""),
                            "text": entry.get("summary", ""),
                            "url": url,
                            "source": f"Google News ({query})",
                            "published_at": self._parse_date(entry),
                        })
            except Exception:
                logger.debug("Failed query: %s", query)
                continue

        return articles

    def _fetch_feed(self, feedparser: Any, feed_config: dict[str, str]) -> list[dict[str, Any]]:
        """Parse a single RSS feed."""
        feed = feedparser.parse(feed_config["url"])
        articles: list[dict[str, Any]] = []

        for entry in feed.entries[:20]:  # Max 20 per feed
            published = self._parse_date(entry)
            articles.append({
                "title": entry.get("title", ""),
                "text": entry.get("summary", ""),
                "url": entry.get("link", ""),
                "source": feed_config["name"],
                "published_at": published,
            })

        return articles

    @staticmethod
    def _parse_date(entry: Any) -> datetime:
        """Extract publication date from feed entry."""
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            import time

            return datetime.fromtimestamp(
                time.mktime(entry.published_parsed), tz=UTC
            )
        return datetime.now(UTC)


def extract_article_text(url: str) -> str:
    """Extract full article text using newspaper4k.

    Falls back to empty string on failure.
    """
    try:
        from newspaper import Article
    except ImportError:
        return ""

    try:
        article = Article(url)
        article.download()
        article.parse()
        return article.text or ""
    except Exception:
        logger.debug("Failed to extract text from %s", url)
        return ""
