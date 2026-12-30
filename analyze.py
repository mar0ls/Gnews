#!/usr/bin/env python3
"""Add sentiment (and optionally translation) to a CSV of headlines, using local models."""

import argparse
import csv
import sys
from pathlib import Path

import models
from newsfeed import safe_cell
from runtime import LANGUAGES

CHUNK = 64


def analyze(path, output=None, translate_to=None, on_progress=lambda done, total: None):
    """Read a CSV with a 'title' column, write a copy with the new columns, return its path."""
    if not models.available():
        raise ValueError("Model libraries are missing, run: python3 start.py")
    with open(path, newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    if not rows or "title" not in rows[0]:
        raise ValueError(f"{path}: no data or no 'title' column")
    output = output or str(Path(path).with_suffix("")) + "_analysis.csv"
    fields = list(rows[0])
    new_fields = ["sentiment_label", "sentiment"] + (["translation"] if translate_to else [])
    fields += [name for name in new_fields if name not in fields]

    for start in range(0, len(rows), CHUNK):
        chunk = rows[start : start + CHUNK]
        for row, (label, score) in zip(chunk, models.sentiment_batch([r["title"] for r in chunk])):
            row["sentiment_label"], row["sentiment"] = label, score
        if translate_to:
            languages = {}
            for row in chunk:
                # the 'edition' column looks like "de-DE"; without it, translate everything
                languages.setdefault((row.get("edition") or "").split("-")[0], []).append(row)
            for language, group in languages.items():
                titles = [r["title"] for r in group]
                if language == translate_to:
                    translated = [""] * len(group)
                else:
                    translated = models.translate_batch(titles, language, translate_to)
                for row, text in zip(group, translated):
                    row["translation"] = safe_cell(text)
        on_progress(start + len(chunk), len(rows))

    with open(output, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="CSV from collector.py, the TUI or gnews.py")
    parser.add_argument("-t", "--translate", metavar="LANG", choices=LANGUAGES, help="also translate titles, e.g. en")
    parser.add_argument("-o", "--output")
    args = parser.parse_args()
    try:
        output = analyze(args.input, args.output, args.translate, lambda done, total: print(f"{done}/{total}"))
    except (OSError, ValueError) as error:
        sys.exit(f"Error: {error}")
    except KeyboardInterrupt:
        sys.exit("\nInterrupted.")
    print(f"Saved {output}")


if __name__ == "__main__":
    main()
