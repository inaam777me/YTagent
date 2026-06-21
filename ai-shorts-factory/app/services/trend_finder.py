"""Trend discovery from RSS feeds."""

from dataclasses import dataclass
from typing import List

import feedparser
import httpx

from app.config import Settings
from app.services.base import normalize_topic
from app.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class TrendTopic:
    """A trending topic extracted from a news source."""

    title: str
    source: str
    link: str = ""


class TrendFinderService:
    """Fetch and deduplicate trending topics from configurable RSS feeds."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._feeds = settings.rss_feed_list

    async def fetch_top_topics(self, limit: int = 10) -> List[TrendTopic]:
        """
        Return up to ``limit`` unique trending topics from all configured feeds.

        Topics are deduplicated by normalized title and ordered by feed appearance.
        """
        seen: set[str] = set()
        topics: list[TrendTopic] = []

        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            for feed_url in self._feeds:
                try:
                    response = await client.get(feed_url)
                    response.raise_for_status()
                    parsed = feedparser.parse(response.text)
                    source = parsed.feed.get("title", feed_url)

                    for entry in parsed.entries:
                        title = (entry.get("title") or "").strip()
                        if not title:
                            continue
                        key = normalize_topic(title)
                        if key in seen:
                            continue
                        seen.add(key)
                        topics.append(
                            TrendTopic(
                                title=title,
                                source=source,
                                link=entry.get("link", ""),
                            )
                        )
                        if len(topics) >= limit:
                            return topics
                except Exception as exc:
                    logger.warning("Failed to fetch feed %s: %s", feed_url, exc)

        return topics[:limit]
