import unittest
from datetime import date, datetime, timedelta, timezone

from collector import (
    SATURATED,
    Store,
    build_jobs,
    build_query,
    collect,
    collect_jobs,
    parse_editions,
    search_key,
    windows,
)
from newsfeed import Article


class FakeFeed:
    lang, country = "pl", "PL"

    def __init__(self):
        self.calls = 0

    def search(self, query, after, before):
        self.calls += 1
        days = (before - after).days
        published = datetime(after.year, after.month, after.day, tzinfo=timezone.utc)
        count = SATURATED if days > 2 else 1
        return [Article(f"t{i}", "s", f"https://x/{after}/{i}", published) for i in range(count)]


class Stopper:
    """Stands in for threading.Event so tests do not wait between requests."""

    def is_set(self):
        return False

    def wait(self, seconds):
        pass


class CollectorTest(unittest.TestCase):
    def test_query(self):
        self.assertEqual(build_query("a, b c,"), 'a OR "b c"')
        self.assertEqual(build_query("a,b", match_all=True), "a b")
        with self.assertRaises(ValueError):
            build_query(" , ")

    def test_editions_and_translation(self):
        editions = parse_editions("pl, EN, de-at, pl")
        self.assertEqual(editions, [("pl", "PL"), ("en", "US"), ("de", "AT")])
        with self.assertRaises(ValueError):
            parse_editions("xx")
        jobs = build_jobs("deszcz", editions[1:2], translator=lambda word, lang: "heavy rain")
        self.assertEqual(jobs, [("en", "US", '"heavy rain"')])
        with self.assertRaises(ValueError):
            build_jobs("deszcz", editions, translator=lambda word, lang: None)

    def test_progress_spans_all_editions(self):
        class Feed(FakeFeed):
            def __init__(self, lang, country):
                super().__init__()
                self.lang, self.country = lang, country

        store = Store(":memory:")
        jobs = [("pl", "PL", "a"), ("en", "US", "a")]
        steps = list(collect_jobs(store, jobs, date(2026, 1, 1), date(2026, 1, 2), stop=Stopper(), feed_class=Feed))
        self.assertEqual((steps[-1].done_days, steps[-1].total_days, steps[-1].new), (4, 4, 2))
        store.close()

    def test_windows_cover_range_without_overlap(self):
        days = [
            first + timedelta(d)
            for first, last in windows(date(2026, 1, 1), date(2026, 1, 20))
            for d in range((last - first).days + 1)
        ]
        self.assertEqual(sorted(days), [date(2026, 1, 1) + timedelta(d) for d in range(20)])

    def test_splits_full_windows_and_resumes(self):
        store, feed = Store(":memory:"), FakeFeed()
        args = (store, feed, "a", date(2026, 1, 1), date(2026, 1, 7))
        first = list(collect(*args, stop=Stopper()))
        self.assertEqual(first[-1].done_days, 7)
        self.assertGreater(feed.calls, 1)
        rows = store.rows([search_key("a", "pl", "PL")], date(2026, 1, 1), date(2026, 1, 7))
        self.assertTrue(rows)
        total = store.count([search_key("a", "pl", "PL")], date(2026, 1, 1), date(2026, 1, 7))
        self.assertEqual(total, len(rows))
        second = list(collect(*args, stop=Stopper()))
        self.assertEqual(second[-1].new, 0)
        store.close()


if __name__ == "__main__":
    unittest.main()
