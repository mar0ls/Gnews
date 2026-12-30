<div id="header" align="center">
    <img src="https://media3.giphy.com/media/l1UkRZuk6FPFYn0ewa/200w.webp?cid=ecf05e473z0b3z233bd1kiq6eqpbtdjvl3e64fdlquc9oonx&rid=200w.webp&ct=g" width="100"/>
</div>

# Gnews
Collect Google News headlines from the terminal, translate them and score their sentiment. Data comes from the Google News RSS feeds, so no API key is needed.

- Terminal UI and command line tools
- Bulk collection over long date ranges, resumable, stored in SQLite
- Several search languages in one run
- Headline translation and sentiment computed on your machine
- [newsfeed.py](newsfeed.py), a small Google News library you can reuse

# Quick start
Requires Python 3.9+.
```bash
git clone https://github.com/mar0ls/Gnews.git
cd Gnews
python3 start.py
```
The first run creates `.venv/` and downloads the models into `.models/`, both inside the project folder (several GB). After that the terminal UI opens.

Tested on macOS (Apple Silicon). Builds of the translation engine are also pinned for Linux x86-64 and Windows x64, but those platforms are untested.

# Tools

| Command | Purpose |
|---|---|
| `python3 start.py` | terminal UI |
| `python3 start.py collector.py` | bulk collection without the UI |
| `python3 start.py analyze.py` | sentiment and translation for a CSV file |
| `python3 start.py gnews.py` | one search saved to CSV |

The UI, bulk collection and analysis are described in [GUIDE.md](GUIDE.md).

## Single search
```bash
python3 start.py gnews.py                 # asks for the search term
python3 start.py gnews.py "artificial intelligence" --lang de --country DE --to en --limit 20
```

| Option | Meaning | Default |
|---|---|---|
| `-l`, `--lang` | article language | `en` |
| `-c`, `--country` | article region | `US` |
| `--to` | language to translate titles into | `en` |
| `-n`, `--limit` | maximum number of articles | all returned by the feed |
| `-w`, `--when` | only recent articles, e.g. `12h`, `7d`, `1y` | no filter |
| `-o`, `--output` | output CSV file | `output_file_<timestamp>.csv` |

CSV columns: `date`, `source`, `title`, `translation`, `sentiment`, `link`, newest first. `translation` is empty when the articles are already in the target language. `sentiment` ranges from -1 (negative) to 1 (positive) and is only approximate.

# Library
```python
from datetime import date
from newsfeed import NewsFeed

feed = NewsFeed(lang="en", country="US")
feed.search("python", when="7d")
feed.search("python", after=date(2026, 12, 1), before=date(2026, 12, 8))
feed.top()
feed.topic("technology")
feed.location("London")
```
Each call returns a list of `Article(title, source, link, published)`. `location()` can return an empty list for some name and language pairs.

# Good to know
- Google News is not a complete archive, and it may refuse requests if there are too many. Wait and run again.
- Links are Google News redirects. Article text is not downloaded.
- Headlines are translated and scored locally. Search queries go to Google News, and optional keyword translation goes to Google Translate.
- Check the Google News terms of use before sharing collected data.

# Development
```bash
.venv/bin/python -m unittest
pipx run ruff check . && pipx run ruff format --check .
```

# Licence
[MIT](LICENSE). The downloaded models and llama.cpp have their own licences, listed in [GUIDE.md](GUIDE.md) and their repositories.

Inspired by [pygooglenews](https://github.com/kotartemiy/pygooglenews).

# Have a nice coding
<div id="header" align="center">
    <img src="https://media4.giphy.com/media/5b9iSaucUKpukkTQpG/giphy.webp?cid=ecf05e47re7iy1g2ylltujanvyqc14ag4ttttwf2ysmoy4n4&rid=giphy.webp&ct=g" width="100"/>
</div>





