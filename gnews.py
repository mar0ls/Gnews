#!/usr/bin/env python3
"""Search Google News (RSS), translate titles, score sentiment and save to CSV."""

import argparse
import csv
import sys
import time

import models
from newsfeed import NewsFeed, safe_cell
from runtime import LANGUAGES

FIELDS = ["date", "source", "title", "translation", "sentiment", "link"]


def build_rows(articles, lang, target):
    titles = [article.title for article in articles]
    translations = [""] * len(titles) if lang == target else models.translate_batch(titles, lang, target)
    scores = models.sentiment_batch(titles)
    return [
        {
            "date": article.published.date().isoformat() if article.published else "",
            "source": article.source,
            "title": article.title,
            "translation": translation,
            "sentiment": score,
            "link": article.link,
        }
        for article, translation, (_, score) in zip(articles, translations, scores)
    ]


def save_csv(rows, path):
    # utf-8-sig lets Excel display non-ASCII characters correctly
    with open(path, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({name: safe_cell(value) for name, value in row.items()} for row in rows)


def banner():
    print("""
░██████╗░███╗░░██╗███████╗░██╗░░░░░░░██╗░██████╗
██╔════╝░████╗░██║██╔════╝░██║░░██╗░░██║██╔════╝
██║░░██╗░██╔██╗██║█████╗░░░╚██╗████╗██╔╝╚█████╗░
██║░░╚██╗██║╚████║██╔══╝░░░░████╔═████║░░╚═══██╗
╚██████╔╝██║░╚███║███████╗░░╚██╔╝░╚██╔╝░██████╔╝
░╚═════╝░╚═╝░░╚══╝╚══════╝░░░╚═╝░░░╚═╝░░╚═════╝░
Google News RSS - M4AR0LS""")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", help="search term (asked for if omitted)")
    parser.add_argument("-l", "--lang", help="article language, e.g. en (default: en)")
    parser.add_argument("-c", "--country", help="article region, e.g. US (default: US)")
    parser.add_argument(
        "--to",
        default="en",
        choices=LANGUAGES,
        metavar="LANG",
        help="translate titles into this language (default: en)",
    )
    parser.add_argument("-n", "--limit", type=int, help="maximum number of articles")
    parser.add_argument("-w", "--when", help="only recent articles, e.g. 12h, 7d, 1y")
    parser.add_argument("-o", "--output", help="output CSV file")
    return parser.parse_args()


def main():
    args = parse_args()
    banner()
    if not args.query:
        args.query = input("Enter your search term: ").strip()
        args.lang = args.lang or input("Enter the language of the article [en]: ")
        args.country = args.country or input("Enter the region of the article [US]: ")
    if not args.query:
        sys.exit("The search term cannot be empty.")
    lang = (args.lang or "").strip().lower() or "en"
    country = (args.country or "").strip().upper() or "US"

    articles = NewsFeed(lang, country).search(args.query, when=args.when)[: args.limit]
    if not articles:
        sys.exit("No articles found.")

    if not models.available():
        sys.exit("Model libraries are missing, run: python3 start.py gnews.py")
    print(f"Analysing {len(articles)} articles...")
    rows = build_rows(articles, lang, args.to)
    rows.sort(key=lambda row: row["date"], reverse=True)

    path = args.output or f"output_file_{time.strftime('%Y%m%d-%H%M%S')}.csv"
    save_csv(rows, path)
    print(f"-- Done. Saved {len(rows)} articles to '{path}' --")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("\nInterrupted.")
    except (OSError, ValueError) as error:
        sys.exit(str(error))
