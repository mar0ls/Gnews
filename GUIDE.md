# Bulk collection guide

Collect many Google News headlines from the terminal, translate them and score their sentiment.

## Quick start (Python 3.9+)
```bash
python3 start.py
```
The first run creates `.venv`, installs the libraries and downloads the models into `.models/`, all inside the project folder. It needs several GB of disk space and a network connection. A ready-made translation engine is pinned for macOS (Apple Silicon), Linux x86-64 and Windows x64.

## Terminal UI
Type comma separated keywords, set the dates and press Enter.

| Key | Button | Action |
|---|---|---|
| Ctrl+S | `Start` | start or resume |
| Ctrl+X | `Stop` | stop |
| Ctrl+E | `Export CSV` | export the current search |
| Ctrl+A | `Analyze` | sentiment and translation into your language, of the current search |
| Ctrl+Q | | quit |

Press Enter on a table row to open the article in your browser.

| Checkbox | Meaning |
|---|---|
| `all keywords` | require all keywords instead of any |
| `translate keywords from your language` | translate keywords into each search language |

## Several languages
There are two language fields. The first lists the languages to search, for example `en, de-AT, pl`. The second is your language (default `en`): keywords are translated from it and headlines into it.

In the list, a language code alone picks a default country (`en` means US); add another after a hyphen.

Keyword translation uses an unofficial Google Translate endpoint, because the local model got single words wrong. The translated queries appear in the log at the bottom. Check them: single words can still come out wrong. Without translation the same words are searched in every edition.

## Without the UI (servers, cron)
```bash
python3 start.py collector.py "cyberattack, data leak" --from 2026-01-01 --to 2026-06-30 -o results.csv
```
- `--all` requires all keywords
- `-l en,de,pl` selects search languages (default `en`)
- `-t` translates the keywords; `--keywords-lang pl` says what language they are written in (default `en`)

## Translation and sentiment
```bash
python3 start.py analyze.py results.csv          # sentiment
python3 start.py analyze.py results.csv -t en    # sentiment and translation into English
```
The result is written to `*_analysis.csv`. Headlines are processed on your computer and are not sent to any service.

| Task | Model | Size | Licence |
|---|---|---|---|
| headline translation | tencent/Hy-MT3-1.8B (Q4_K_M), run by llama.cpp | about 1.35 GB | Apache 2.0 |
| sentiment | lxyuan/distilbert-base-multilingual-cased-sentiments-student | about 0.5 GB | Apache 2.0 |

On an Apple Silicon machine translation took about 2 s per headline, so 1000 headlines need more than half an hour. Expect it to be slower without acceleration. Treat the scores as approximate: Polish is not on the sentiment model's language list. Check a sample by hand before drawing conclusions.

## How collection works
- One query returns about 100 articles at most, so the date range is split into weeks, and full windows are split further, down to a single day.
- Results go into `news.db` (SQLite). Repeated links are skipped.
- An interrupted run can be resumed with the same settings. Finished windows are skipped as long as the `from` and `to` dates are unchanged.

## Limitations
- This is not a complete archive: Google returns a selection of results, not everything that was published.
- There is a pause between requests (2 s by default, at least 1 s). When Google starts refusing requests, collection stops. Wait and resume; do not shorten the pauses.
- Links are Google News redirects, and article text is not downloaded.
- Check the Google News terms of use before you use or share the collected data.
