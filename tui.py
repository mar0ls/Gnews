#!/usr/bin/env python3
"""Terminal interface for collector.py."""

import sqlite3
import threading
import time
import webbrowser
from datetime import date, timedelta
from functools import partial

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import Button, Checkbox, DataTable, Footer, Header, Input, Label, ProgressBar, RichLog

from analyze import analyze
from collector import DEFAULT_DB, Store, build_jobs, collect_jobs, keyword_translator, parse_editions, search_key
from runtime import LANGUAGES

SHOWN_ROWS = 500


class NewsApp(App):
    TITLE = "Gnews"
    BINDINGS = [
        # priority: otherwise a focused Input takes ctrl+e and ctrl+x for text editing
        Binding("ctrl+s", "start", "Start", priority=True),
        Binding("ctrl+x", "stop", "Stop", priority=True),
        Binding("ctrl+e", "export", "CSV", priority=True),
        Binding("ctrl+a", "analyze", "Analyze", priority=True),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]
    CSS = """
    Horizontal { height: auto; }
    #dates Input, #dates Checkbox { width: 1fr; }
    Button { margin-right: 1; }
    ProgressBar { margin: 0 1; }
    DataTable { height: 1fr; }
    RichLog { height: 6; border-top: solid $primary; }
    """

    def __init__(self, db=DEFAULT_DB):
        super().__init__()
        self.db = db
        self.stop_event = threading.Event()
        self.current = None  # (searches, start, end) shown in the table
        self.running = False

    def compose(self) -> ComposeResult:
        yield Header()
        yield Input(placeholder="Keywords, comma separated, e.g. cyberattack, data leak", id="keywords")
        with Horizontal(id="dates"):
            yield Input(str(date.today() - timedelta(days=30)), placeholder="from YYYY-MM-DD", id="start")
            yield Input(str(date.today()), placeholder="to YYYY-MM-DD", id="end")
            yield Input("en", placeholder="search languages, e.g. en, de, pl", id="lang")
            yield Input("en", placeholder="your language", id="mylang")
        with Horizontal():
            yield Checkbox("all keywords", id="all")
            yield Checkbox("translate keywords from your language", id="translate")
        with Horizontal():
            yield Button("Start", id="start-button", variant="success")
            yield Button("Stop", id="stop-button", variant="error", disabled=True)
            yield Button("Export CSV", id="export-button", disabled=True)
            yield Button("Analyze", id="analyze-button", disabled=True)
            yield Label("", id="count")
        yield ProgressBar(show_eta=False)
        yield DataTable(cursor_type="row", zebra_stripes=True)
        yield RichLog(wrap=True)
        yield Footer()

    def on_mount(self):
        self.query_one(DataTable).add_columns("Date", "Edition", "Source", "Title")

    def value(self, name):
        return self.query_one(f"#{name}", Input).value.strip()

    def say(self, text):
        self.query_one(RichLog).write(text)

    @on(Button.Pressed, "#start-button")
    @on(Input.Submitted)
    def action_start(self):
        if self.running:
            return
        try:
            editions = parse_editions(self.value("lang"))
            start = date.fromisoformat(self.value("start"))
            end = date.fromisoformat(self.value("end"))
            if start > end:
                raise ValueError("The start date is after the end date")
            if not self.value("keywords").strip(" ,"):
                raise ValueError("Enter at least one keyword")
            if self.value("mylang").lower() not in LANGUAGES:
                raise ValueError(f"Your language must be one of: {', '.join(LANGUAGES)}")
        except ValueError as error:
            self.say(f"Error: {error}")
            return
        self.current = None
        self.links = []
        self.query_one(DataTable).clear()
        self.stop_event.clear()
        self.set_running(True)
        self.query_one(ProgressBar).update(total=((end - start).days + 1) * len(editions), progress=0)
        match_all = self.query_one("#all", Checkbox).value
        translator = None
        if self.query_one("#translate", Checkbox).value:
            translator = partial(keyword_translator, source=self.value("mylang").lower())
        self.run_collect(self.value("keywords"), editions, match_all, translator, start, end)

    @work(thread=True)
    def run_collect(self, keywords, editions, match_all, translator, start, end):
        try:
            jobs = build_jobs(keywords, editions, match_all, translator)
            searches = [search_key(query, lang, country) for lang, country, query in jobs]
            self.call_from_thread(self.begin, searches, start, end)
            store = Store(self.db)  # SQLite connections stay in their own thread
            try:
                refreshed = 0.0
                for progress in collect_jobs(store, jobs, start, end, stop=self.stop_event):
                    self.call_from_thread(self.show, progress)
                    if time.monotonic() - refreshed > 3:
                        self.call_from_thread(self.refresh_table)
                        refreshed = time.monotonic()
            finally:
                store.close()
            message = "Stopped. Press Start to resume." if self.stop_event.is_set() else "Done."
        except (OSError, ValueError, sqlite3.Error) as error:
            message = f"Error: {error}. Try later; Start resumes the collection."
        self.call_from_thread(self.finish, message)

    def begin(self, searches, start, end):
        self.current = (searches, start, end)
        self.query_one("#export-button", Button).disabled = False
        self.query_one("#analyze-button", Button).disabled = False
        for search in searches:
            self.say(search)
        self.refresh_table()

    def show(self, progress):
        self.query_one(ProgressBar).update(progress=progress.done_days)
        self.say(progress.message)

    def finish(self, message):
        self.set_running(False)
        if self.current:
            self.refresh_table()
        self.say(message)

    def set_running(self, running):
        self.running = running
        self.query_one("#start-button", Button).disabled = running
        self.query_one("#stop-button", Button).disabled = not running
        self.query_one("#export-button", Button).disabled = self.current is None
        self.query_one("#analyze-button", Button).disabled = running or self.current is None

    def refresh_table(self):
        store = Store(self.db)
        rows = store.rows(*self.current, limit=SHOWN_ROWS)
        total = store.count(*self.current)
        store.close()
        table = self.query_one(DataTable)
        table.clear()
        self.links = []
        for published, edition, source, title, link in rows:
            # Text() keeps brackets in headlines from being parsed as markup
            table.add_row(published, edition, Text(source[:25]), Text(title))
            self.links.append(link)
        shown = f" (table shows the newest {SHOWN_ROWS})" if total > SHOWN_ROWS else ""
        self.query_one("#count", Label).update(f"Articles: {total}{shown}")

    @on(DataTable.RowSelected)
    def open_article(self, event):
        link = self.links[event.cursor_row]
        if link.startswith("https://"):
            webbrowser.open(link)

    @on(Button.Pressed, "#stop-button")
    def action_stop(self):
        self.stop_event.set()

    @on(Button.Pressed, "#export-button")
    def action_export(self):
        if not self.current:
            return
        path = f"export_{time.strftime('%Y%m%d-%H%M%S')}.csv"
        try:
            store = Store(self.db)
            count = store.export_csv(path, *self.current)
            store.close()
        except (OSError, sqlite3.Error) as error:
            self.say(f"Export failed: {error}")
            return
        self.say(f"Saved {count} articles to {path}")

    @on(Button.Pressed, "#analyze-button")
    def action_analyze(self):
        if not self.current or self.running:
            return
        target = self.value("mylang").lower()
        if target not in LANGUAGES:
            self.say(f"Your language must be one of: {', '.join(LANGUAGES)}")
            return
        self.set_running(True)
        self.query_one("#stop-button", Button).disabled = True
        self.say("Analyzing with local models (loading them takes a while)...")
        self.run_analysis(target, *self.current)

    @work(thread=True)
    def run_analysis(self, target, searches, start, end):
        path = f"export_{time.strftime('%Y%m%d-%H%M%S')}.csv"
        try:
            store = Store(self.db)
            store.export_csv(path, searches, start, end)
            store.close()

            def progress(done, total):
                self.call_from_thread(self.say, f"Analysis: {done}/{total}")

            message = f"Saved {analyze(path, translate_to=target, on_progress=progress)}"
        except Exception as error:  # model loading raises many unrelated types
            message = f"Analysis failed: {error}"
        self.call_from_thread(self.finish, message)

    async def action_quit(self):
        self.stop_event.set()
        self.exit()


if __name__ == "__main__":
    NewsApp().run()
