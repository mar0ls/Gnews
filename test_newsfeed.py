import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch

from newsfeed import NewsFeed, parse, safe_cell

ITEM = """<item><title>Rain - and more rain - Daily</title><link>https://example.com/1</link>
<pubDate>Tue, 29 Dec 2026 10:30:00 GMT</pubDate>
<source url="https://example.com">Daily</source></item>"""
RSS = f"<rss version='2.0'><channel><title>t</title>{ITEM}{ITEM}</channel></rss>"


class ParseTest(unittest.TestCase):
    def test_fields_and_duplicates(self):
        [article] = parse(RSS)
        self.assertEqual(article.title, "Rain - and more rain")
        self.assertEqual(article.source, "Daily")
        self.assertEqual(article.published, datetime(2026, 12, 29, 10, 30, tzinfo=timezone.utc))

    def test_invalid_content(self):
        with self.assertRaises(ValueError):
            parse("<html><body>blocked")


class SafeCellTest(unittest.TestCase):
    def test_formulas_are_escaped(self):
        self.assertEqual(safe_cell("=1+1"), "'=1+1")
        self.assertEqual(safe_cell("Rain"), "Rain")
        self.assertEqual(safe_cell(-0.5), -0.5)


class QueryTest(unittest.TestCase):
    def test_date_filters(self):
        with patch.object(NewsFeed, "_get") as get:
            NewsFeed().search("rain", after=date(2026, 12, 1), before=date(2026, 12, 8))
        get.assert_called_once_with("/search", q="rain after:2026-12-01 before:2026-12-08")

    def test_rejected_arguments(self):
        with self.assertRaises(ValueError):
            NewsFeed().search("rain", when="7d", after=date(2026, 12, 1))
        with self.assertRaises(ValueError):
            NewsFeed().topic("weather")


if __name__ == "__main__":
    unittest.main()
