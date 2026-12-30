#!/usr/bin/env python3
"""Collect many Google News articles into SQLite, one date window at a time."""

import argparse
import csv
import sqlite3
import sys
import threading
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from functools import partial

import requests

from newsfeed import NewsFeed, safe_cell

DEFAULT_DB = "news.db"
WINDOW_DAYS = 7
SATURATED = 90  # the feed stops at about 100 items, so a window this full is split
MIN_DELAY = 1.0
# country used when only the language is given
COUNTRIES = {
    "pl": "PL",
    "en": "US",
    "de": "DE",
    "fr": "FR",
    "es": "ES",
    "it": "IT",
    "pt": "PT",
    "nl": "NL",
    "cs": "CZ",
    "sk": "SK",
    "uk": "UA",
    "ru": "RU",
    "lt": "LT",
    "sv": "SE",
}


def build_query(keywords, match_all=False):
    words = [word.strip().replace('"', "") for word in keywords.split(",")]
    words = [f'"{word}"' if " " in word else word for word in words if word]
    if not words:
        raise ValueError("Enter at least one keyword")
    return (" " if match_all else " OR ").join(words)


def parse_editions(text):
    """'pl, en, de-AT' -> [('pl', 'PL'), ('en', 'US'), ('de', 'AT')]"""
    editions = []
    for item in text.split(","):
        lang, _, country = item.strip().partition("-")
        if not lang:
            continue
        lang = lang.lower()
        country = country.upper() or COUNTRIES.get(lang)
        if not country:
            raise ValueError(f"Add a country for language '{lang}', e.g. {lang}-US")
        if (lang, country) not in editions:
            editions.append((lang, country))
    if not editions:
        raise ValueError("Enter at least one language")
    return editions


def build_jobs(keywords, editions, match_all=False, translator=None):
    """One (lang, country, query) per edition, with keywords optionally translated."""
    build_query(keywords, match_all)  # reject empty input before any request
    jobs = []
    for lang, country in editions:
        words = [word.strip() for word in keywords.split(",") if word.strip()]
        if translator:
            translated = [translator(word, lang) for word in words]
            if not all(translated):
                raise ValueError(f"Could not translate the keywords into '{lang}'")
            words = [word.replace(",", " ") for word in translated]
        jobs.append((lang, country, build_query(",".join(words), match_all)))
    return jobs


def keyword_translator(word, lang, source="en"):
    """Translate a keyword from the source language into the edition's language."""
    if lang == source:
        return word
    params = {"client": "gtx", "sl": source, "tl": lang, "dt": "t", "q": word}
    # unofficial endpoint: no API key, but Google may change or limit it
    response = requests.get("https://translate.googleapis.com/translate_a/single", params=params, timeout=30)
    response.raise_for_status()
    return "".join(part[0] for part in response.json()[0])


def windows(start, end, days=WINDOW_DAYS):
    """Inclusive date windows covering start..end, newest first."""
    while end >= start:
        first = max(start, end - timedelta(days=days - 1))
        yield first, end
        end = first - timedelta(days=1)


@dataclass
class Progress:
    done_days: int
    total_days: int
    new: int
    message: str


class Store:
    def __init__(self, path=DEFAULT_DB):
        self.db = sqlite3.connect(path, timeout=30)
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS articles (
                search TEXT, link TEXT, title TEXT, source TEXT, published TEXT,
                PRIMARY KEY (search, link));
            CREATE TABLE IF NOT EXISTS done (
                search TEXT, first TEXT, last TEXT, PRIMARY KEY (search, first, last));
            """
        )

    def add(self, search, articles):
        with self.db:
            before = self.db.total_changes
            self.db.executemany(
                "INSERT OR IGNORE INTO articles VALUES (?, ?, ?, ?, ?)",
                [(search, a.link, a.title, a.source, a.published.isoformat()) for a in articles],
            )
            return self.db.total_changes - before

    def is_done(self, search, first, last):
        sql = "SELECT 1 FROM done WHERE search = ? AND first = ? AND last = ?"
        return self.db.execute(sql, (search, str(first), str(last))).fetchone() is not None

    def mark_done(self, search, first, last):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO done VALUES (?, ?, ?)", (search, str(first), str(last)))

    def rows(self, searches, start, end, limit=-1):
        marks = ", ".join("?" * len(searches))
        sql = f"""SELECT substr(published, 1, 10), substr(search, 1, instr(search, ':') - 1),
                         source, title, link FROM articles
                  WHERE search IN ({marks}) AND substr(published, 1, 10) BETWEEN ? AND ?
                  ORDER BY published DESC LIMIT ?"""
        return self.db.execute(sql, (*searches, str(start), str(end), limit)).fetchall()

    def count(self, searches, start, end):
        marks = ", ".join("?" * len(searches))
        sql = f"""SELECT COUNT(*) FROM articles
                  WHERE search IN ({marks}) AND substr(published, 1, 10) BETWEEN ? AND ?"""
        return self.db.execute(sql, (*searches, str(start), str(end))).fetchone()[0]

    def export_csv(self, path, searches, start, end):
        rows = self.rows(searches, start, end)
        with open(path, "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow(["date", "edition", "source", "title", "link"])
            for row in rows:
                writer.writerow([safe_cell(value) for value in row])
        return len(rows)

    def close(self):
        self.db.close()


def search_key(query, lang, country):
    return f"{lang.lower()}-{country.upper()}: {query}"


def collect(store, feed, query, start, end, delay=2.0, stop=None):
    """Yield Progress after every request. Network errors end the run; rerun to resume."""
    if start > end:
        raise ValueError("The start date is after the end date")
    stop = stop or threading.Event()
    delay = max(delay, MIN_DELAY)
    search = search_key(query, feed.lang, feed.country)
    total = (end - start).days + 1
    done = new = 0
    queue = list(windows(start, end))
    while queue and not stop.is_set():
        first, last = queue.pop(0)
        days = (last - first).days + 1
        label = f"{first} – {last}"
        if store.is_done(search, first, last):
            done += days
            yield Progress(done, total, new, f"{label}: already collected, skipping")
            continue
        found = feed.search(query, after=first, before=last + timedelta(days=1))
        inside = [a for a in found if a.published and first <= a.published.date() <= last]
        added = store.add(search, inside)
        new += added
        message = f"{label}: {len(inside)} results, {added} new"
        if len(found) >= SATURATED and days > 1:
            middle = first + timedelta(days=days // 2)
            queue[:0] = [(middle, last), (first, middle - timedelta(days=1))]
            message += " (window full, splitting)"
        else:
            done += days
            if len(found) >= SATURATED:
                message += " (WARNING: Google limit reached, this day may be incomplete)"
            # recent days can still gain articles, so they are fetched again next time
            if last < datetime.now(timezone.utc).date() - timedelta(days=1):
                store.mark_done(search, first, last)
        yield Progress(done, total, new, message)
        if queue:
            stop.wait(delay)


def collect_jobs(store, jobs, start, end, delay=2.0, stop=None, feed_class=NewsFeed):
    """Run collect() for every edition, reporting progress over all of them."""
    stop = stop or threading.Event()
    days = (end - start).days + 1
    new = 0
    for number, (lang, country, query) in enumerate(jobs):
        if stop.is_set():
            return
        if number:
            stop.wait(max(delay, MIN_DELAY))
        added = 0
        for p in collect(store, feed_class(lang, country), query, start, end, delay, stop):
            added = p.new
            yield Progress(number * days + p.done_days, len(jobs) * days, new + added, f"{lang}-{country} {p.message}")
        new += added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keywords", help="comma separated, e.g. 'cyberattack, data leak'")
    parser.add_argument("--from", dest="start", type=date.fromisoformat, required=True)
    parser.add_argument("--to", dest="end", type=date.fromisoformat, default=date.today())
    parser.add_argument("--all", action="store_true", help="require all keywords")
    parser.add_argument("-l", "--lang", default="en", help="one or more, e.g. 'en,de,pl' (default: en)")
    parser.add_argument("-t", "--translate", action="store_true", help="translate keywords into each language")
    parser.add_argument("--keywords-lang", default="en", help="language the keywords are written in (default: en)")
    parser.add_argument("--delay", type=float, default=2.0, help="seconds between requests")
    parser.add_argument("--db", default=DEFAULT_DB)
    parser.add_argument("-o", "--output", help="also export the results to CSV")
    args = parser.parse_args()
    try:
        translator = partial(keyword_translator, source=args.keywords_lang.lower()) if args.translate else None
        jobs = build_jobs(args.keywords, parse_editions(args.lang), args.all, translator)
        for lang, country, query in jobs:
            print(f"{lang}-{country}: {query}")
        store = Store(args.db)
        for p in collect_jobs(store, jobs, args.start, args.end, args.delay):
            print(f"[{p.done_days}/{p.total_days}] {p.message}")
        if args.output:
            keys = [search_key(query, lang, country) for lang, country, query in jobs]
            count = store.export_csv(args.output, keys, args.start, args.end)
            print(f"Saved {count} articles to {args.output}")
    except KeyboardInterrupt:
        sys.exit("\nInterrupted. Run again to resume.")
    except (OSError, ValueError, sqlite3.Error) as error:
        sys.exit(f"Error: {error}\nRun again later to resume.")


if __name__ == "__main__":
    main()
