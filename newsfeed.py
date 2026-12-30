"""Small client for the Google News RSS feeds.

from newsfeed import NewsFeed

feed = NewsFeed(lang="en", country="US")
for article in feed.search("python", when="7d"):
    print(article.published, article.source, article.title)
"""

from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Optional
from urllib.parse import quote

import feedparser
import requests

BASE_URL = "https://news.google.com/rss"
TOPICS = ("WORLD", "NATION", "BUSINESS", "TECHNOLOGY", "ENTERTAINMENT", "SPORTS", "SCIENCE", "HEALTH")


@dataclass(frozen=True)
class Article:
    title: str
    source: str
    link: str  # Google News redirect, not the publisher's address
    published: Optional[datetime]  # UTC


def safe_cell(value):
    """Keep spreadsheets from running a headline or model output as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def parse(content) -> list[Article]:
    """Turn RSS content into articles, skipping repeated links."""
    feed = feedparser.parse(content)
    if feed.bozo and not feed.entries:
        raise ValueError(f"Not a valid RSS feed: {feed.bozo_exception}")
    articles = {}
    for entry in feed.entries:
        source = entry.get("source", {}).get("title", "")
        title = entry.get("title", "")
        suffix = f" - {source}"
        if source and title.endswith(suffix):
            title = title[: -len(suffix)]
        parsed = entry.get("published_parsed")
        published = datetime(*parsed[:6], tzinfo=timezone.utc) if parsed else None
        link = entry.get("link", "")
        articles.setdefault(link, Article(title, source, link, published))
    return list(articles.values())


class NewsFeed:
    def __init__(self, lang: str = "en", country: str = "US", timeout: float = 30):
        self.lang = lang.lower()
        self.country = country.upper()
        self.timeout = timeout
        self.session = requests.Session()

    def search(
        self,
        query: str,
        when: Optional[str] = None,
        after: Optional[date] = None,
        before: Optional[date] = None,
    ) -> list[Article]:
        """Search articles. `when` is a period such as "12h", "7d" or "1y"."""
        if when and (after or before):
            raise ValueError("Use either 'when' or 'after'/'before', not both")
        for name, value in (("when", when), ("after", after), ("before", before)):
            if value:
                query += f" {name}:{value}"
        return self._get("/search", q=query)

    def top(self) -> list[Article]:
        """Top stories."""
        return self._get("")

    def topic(self, name: str) -> list[Article]:
        name = name.upper()
        if name not in TOPICS:
            raise ValueError(f"Unknown topic {name!r}, choose from: {', '.join(TOPICS)}")
        return self._get(f"/headlines/section/topic/{name}")

    def location(self, place: str) -> list[Article]:
        return self._get(f"/headlines/section/geo/{quote(place, safe='')}")

    def _get(self, path: str, **params) -> list[Article]:
        params.update(hl=self.lang, gl=self.country, ceid=f"{self.country}:{self.lang}")
        response = self.session.get(BASE_URL + path, params=params, timeout=self.timeout)
        response.raise_for_status()
        return parse(response.content)
