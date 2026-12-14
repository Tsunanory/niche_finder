"""Sheet sync (2026-10-14): the data folder override, the anomaly tabs that hold the full table, building without
writing, the insert-only merge of another database, and the sidecar that mirrors the database to the Google Sheet and
raises an alarm when a found channel is not there. No test touches the network or the real folder.
"""
import hashlib
import io
import itertools
import json
import logging
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import zipfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import finder
finder.LEDGER_FILE = ""  # the quota day's count belongs to the real run: a test must not write it into the checkout (unittest does not load conftest.py)

REPO = Path(__file__).resolve().parent
NOW = datetime(2026, 10, 14, 3, 0, tzinfo=timezone.utc)
LINK = finder.ANOMALY_HEAD.index("Ссылка на канал")
SUBS = finder.ANOMALY_HEAD.index("Подписчики")
AGE = finder.ANOMALY_HEAD.index("Возраст (дни)")
ADDED = finder.ANOMALY_HEAD.index("Дата добавления")
ALL = "Все каналы"  # the tab of every channel ever found (T8); written out here, not taken from finder, so a rename there fails a test
SMALL = "До монеты"  # the Sheet's first tab: small channels that start growing sharply
BOTS = "Стали ботами"  # the tab after «Справка»: channels that were clean and got caught by a bot rule
SMALL_WATCHED = "До монеты: каналов под наблюдением"  # rows of the status tab
SMALL_NEW = "До монеты: новых в последнем прогоне (на вкладке не раньше следующего)"


def cid(letter):
    """A channel id as YouTube spells it: UC and 22 more characters."""
    return "UC" + letter * 22


def url(letter):
    return "https://www.youtube.com/channel/" + cid(letter)


def add_snapshot(con, at, letter, *, link=None, subs=2500, age=20, videos=1, old=False, top=90000, shorts=None, created=None,
                 views=None, bot=None):
    """One snapshot of channel `letter` in the run `at`. A young channel was created `age` days before the run; an
    old one 200 days before it and its first long video `age` days before it; `created` (days before the run) overrides
    both. `top`: the views of its top video (more than its subscribers: no "*"); `shorts`: its Shorts (None: unknown); `views`: the channel's total views (None: unknown);
    `bot`: the bot rule that hit it ("": judged clean, None: never judged)."""
    run_at = finder.stamp(at)
    con.execute("INSERT OR IGNORE INTO runs (run_at, complete) VALUES (?, 1)", (run_at,))
    created = finder.stamp(at - timedelta(days=created if created is not None else 200 if old else age))
    first_long = finder.stamp(at - timedelta(days=age))
    con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title,"
                " top_published_at, source, white, videos, oldest_at, shorts, channel_views, bot)"
                " VALUES (?, ?, ?, ?, ?, ?, 't', ?, ?, NULL, ?, ?, ?, ?, ?)",
                (run_at, cid(letter), link or url(letter), subs, created, top, first_long, finder.FROM_SEARCH, videos,
                 first_long, shorts, views, bot))


def make_db(path, *snapshots):
    """A database at `path` with the snapshots (arguments of add_snapshot, without the connection)."""
    with closing(sqlite3.connect(path)) as con, con:
        finder.prepare(con)
        for at, letter, kwargs in snapshots:
            add_snapshot(con, at, letter, **kwargs)


def urls_of(rows):
    return sorted(row[LINK] for row in rows[1:])


class DataFolderTest(unittest.TestCase):
    def base_of(self, **env):
        run = subprocess.run([sys.executable, "-c", "import finder; print(finder.BASE)"], cwd=REPO, capture_output=True,
                             text=True, env={**{k: v for k, v in os.environ.items() if k != "FINDER_HOME"}, **env})
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout.strip()

    def test_finder_home_moves_the_data_folder_but_not_the_columns_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self.base_of(FINDER_HOME=tmp), str(Path(tmp)))
        self.assertEqual(self.base_of(), str(REPO))
        self.assertEqual(self.base_of(FINDER_HOME=""), str(REPO))  # an empty value is no value
        self.assertEqual(finder.SHEET_COLUMNS.parent, REPO)


class FullTableTest(unittest.TestCase):
    """The four tabs hold every channel's latest snapshot of all runs, not only the newest run's."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "finder.db"
        self.first, self.second, self.third = NOW - timedelta(days=3), NOW - timedelta(days=1), NOW
        make_db(self.db,
                (self.first, "A", {"subs": 2000}), (self.first, "B", {"age": 20, "subs": 1500}),
                (self.second, "A", {"subs": 3000, "age": 22}),  # A is checked again, B is not
                (self.third, "C", {"subs": 1800, "age": 5}),
                (self.third, "D", {"subs": 1200, "age": 40, "old": True}))

    def tabs(self, **kwargs):
        sheets = finder.build_sheets(self.db, now=NOW, **kwargs)
        return sheets, [rows for _, _, rows in sheets[3:7]]

    def test_every_channel_stands_on_its_tabs_even_when_the_newest_run_did_not_check_it(self):
        _, tabs = self.tabs()
        for n in (0, 1):  # young, at most 30 videos: both tabs
            self.assertEqual(urls_of(tabs[n]), sorted([url("A"), url("B"), url("C")]))
        for n in (2, 3):  # old
            self.assertEqual(urls_of(tabs[n]), [url("D")])
        self.assertTrue(all(rows[0] == finder.ANOMALY_HEAD for rows in tabs))

    def test_a_channel_shows_its_latest_snapshot_enriched_against_that_snapshots_own_run(self):
        _, tabs = self.tabs()
        by = {row[LINK]: row for row in tabs[0][1:]}
        self.assertEqual((by[url("A")][SUBS], by[url("A")][AGE]), (3000, 22))  # the second run's, not the first's
        self.assertEqual((by[url("B")][SUBS], by[url("B")][AGE]), (1500, 20))  # age as of its own run, not of NOW
        self.assertEqual(by[url("A")][ADDED], finder.label(finder.stamp(self.first))[:10])  # the channel's first day
        self.assertEqual(by[url("C")][ADDED], finder.label(finder.stamp(self.third))[:10])

    def test_the_rows_keep_their_order_by_score(self):
        _, tabs = self.tabs()
        scores = [row[0] for row in tabs[0][1:]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_the_run_sheets_are_unchanged_and_the_tabs_are_not_limited_by_max_run_sheets(self):
        with mock.patch.object(finder, "MAX_RUN_SHEETS", 1):
            sheets, tabs = self.tabs()
        runs = sheets[8:-2]  # then «Стали ботами» and «Справка»
        self.assertEqual([name for name, _, _ in runs], [finder.label(finder.stamp(self.third))])
        self.assertEqual(urls_of(runs[0][2]), sorted([url("C"), url("D")]))  # that run's own channels only
        self.assertEqual(len(tabs[0]) - 1, 3)

    def test_the_run_sheets_still_list_each_runs_channels(self):
        sheets, _ = self.tabs()
        by_name = {name: rows for name, _, rows in sheets[8:-1]}
        self.assertEqual(urls_of(by_name[finder.label(finder.stamp(self.first))]), sorted([url("A"), url("B")]))
        self.assertEqual(urls_of(by_name[finder.label(finder.stamp(self.second))]), [url("A")])

    def test_a_banned_channel_is_left_out_by_id_and_by_handle_offline(self):
        make_db(self.db, (self.third, "E", {"link": "https://www.youtube.com/@Lofi.Girl"}),
                (self.third, "F", {"link": "https://www.youtube.com/@Other"}))
        banned = ["https://www.youtube.com/@LOFI.girl/videos", cid("B"), "not a channel"]
        with mock.patch.object(finder, "api", side_effect=AssertionError("network")):
            sheets, tabs = self.tabs(banned=banned)
        self.assertEqual(urls_of(tabs[0]), sorted([url("A"), url("C"), "https://www.youtube.com/@Other"]))
        self.assertEqual(urls_of(tabs[1]), urls_of(tabs[0]))
        by_name = {name: rows for name, _, rows in sheets[8:-1]}  # the run sheets of the workbook keep every row
        self.assertIn(url("B"), urls_of(by_name[finder.label(finder.stamp(self.first))]))
        self.assertIn("https://www.youtube.com/@Lofi.Girl", urls_of(by_name[finder.label(finder.stamp(self.third))]))

    def test_an_at_handle_entry_matches_case_blind(self):
        make_db(self.db, (self.third, "E", {"link": "https://www.youtube.com/@Lofi.Girl"}))
        _, tabs = self.tabs(banned=["@LOFI.GIRL"])
        self.assertNotIn("https://www.youtube.com/@Lofi.Girl", urls_of(tabs[0]))


class AllChannelsTabTest(unittest.TestCase):
    """T8: «Все каналы» holds every channel ever found, whatever its age or video count; the four tabs are a subset."""

    def setUp(self):
        finder.WARNED_COLUMNS.clear()  # sheet_bodies says a pending column once per process: do not eat HelpAndConfigTest's
        self.addCleanup(finder.WARNED_COLUMNS.clear)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "finder.db"
        self.first, self.second = NOW - timedelta(days=3), NOW
        make_db(self.db,
                (self.first, "A", {"subs": 2000}), (self.second, "A", {"subs": 3000, "age": 22}),  # checked twice
                (self.first, "B", {}),                                    # on tabs 1 and 2, not checked again
                (self.second, "L", {"videos": 400}),                      # more long videos than any tab takes
                (self.second, "N", {"videos": None}),                     # a row of before v4: no count at all
                (self.second, "O", {"old": True, "videos": 400}))         # old, and too many videos for tab 3 or 4

    def sheets(self, **kwargs):
        return finder.build_sheets(self.db, now=NOW, **kwargs)

    def test_it_is_the_first_sheet_after_phrases_and_suggestions_and_before_the_four_tabs(self):
        sheets = self.sheets()
        self.assertEqual([name for name, _, _ in sheets[:7]],
                         ["Фразы", "Подсказки", ALL, "Аномалии 1", "Аномалии 2", "Аномалии 3", "Аномалии 4"])
        name, widths, rows = sheets[2]
        self.assertEqual((widths, rows[0]), (finder.ANOMALY_WIDTHS, finder.ANOMALY_HEAD))
        self.assertEqual(sheets[-1][0], finder.HELP_TAB)

    def test_the_small_tab_follows_the_four_tabs_and_is_header_only_while_no_small_channel_rises(self):
        sheets = self.sheets()
        self.assertEqual([name for name, _, _ in sheets[:9]],
                         ["Фразы", "Подсказки", ALL, "Аномалии 1", "Аномалии 2", "Аномалии 3", "Аномалии 4", "До монеты",
                          finder.label(finder.stamp(self.second))])  # then the run sheets, newest first, and «Справка»
        self.assertEqual(sheets[7], ("До монеты", finder.SMALL_WIDTHS, [finder.SMALL_HEAD]))

    def test_a_database_from_before_the_small_tables_gets_the_header_only_tab(self):
        with closing(sqlite3.connect(self.db)) as con, con:
            for table in ("small", "small_videos", "small_finds", "small_out"):
                con.execute("DROP TABLE " + table)
        self.assertEqual(self.sheets()[7], ("До монеты", finder.SMALL_WIDTHS, [finder.SMALL_HEAD]))  # build_sheets creates them

    def test_the_bots_tab_stands_right_before_the_help_and_is_header_only_while_no_channel_turned_bot(self):
        sheets = self.sheets()
        self.assertEqual([name for name, _, _ in sheets[-2:]], ["Стали ботами", finder.HELP_TAB])
        self.assertEqual(sheets[-2], ("Стали ботами", finder.BOTS_WIDTHS, [finder.BOTS_HEAD]))

    def test_a_channel_that_was_clean_and_got_caught_is_on_the_bots_tab_and_on_no_other(self):
        make_db(self.db, (self.first, "R", {"bot": "", "views": 50_000}), (self.second, "R", {"bot": "купленные лайки"}))
        for banned, rows in (([], [[url("R"), finder.label(finder.stamp(self.first))[:10], finder.label(finder.stamp(self.second))[:10],
                                    "купленные лайки", 2500, 2500]]), ([cid("R")], [])):
            sheets = self.sheets(banned=banned)
            self.assertEqual(sheets[-2][2], [finder.BOTS_HEAD, *rows])
            self.assertNotIn(url("R"), urls_of(sheets[2][2]))   # the bot is hidden from every tab, the bots tab keeps its history

    def test_a_channel_that_fits_none_of_the_four_tabs_is_on_it(self):
        sheets = self.sheets()
        self.assertEqual(urls_of(sheets[2][2]), sorted(url(letter) for letter in "ABLNO"))
        on_tabs = {row[LINK] for _, _, rows in sheets[3:7] for row in rows[1:]}
        self.assertEqual(on_tabs, {url("A"), url("B")})  # L (400 videos), N (no count) and O fit no tab

    def test_it_holds_one_row_per_channel_its_latest_snapshot(self):
        rows = self.sheets()[2][2]
        links = [row[LINK] for row in rows[1:]]
        self.assertEqual(len(links), len(set(links)))
        by = {row[LINK]: row for row in rows[1:]}
        self.assertEqual((by[url("A")][SUBS], by[url("A")][AGE]), (3000, 22))  # the second snapshot, against its own run
        self.assertEqual(by[url("A")][ADDED], finder.label(finder.stamp(self.first))[:10])  # the channel's first day

    def test_it_is_sorted_like_the_four_tabs_and_every_row_of_a_tab_is_a_row_of_it(self):
        sheets = self.sheets()
        everything = sheets[2][2]
        scores = [row[0] for row in everything[1:]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        for _, _, rows in sheets[3:7]:
            self.assertTrue(all(row in everything[1:] for row in rows[1:]))

    def test_a_banned_channel_is_not_on_it_by_id_nor_by_handle(self):
        make_db(self.db, (self.second, "E", {"link": "https://www.youtube.com/@Lofi.Girl"}))
        banned = ["https://www.youtube.com/@LOFI.girl/videos", cid("L"), "not a channel"]
        with mock.patch.object(finder, "api", side_effect=AssertionError("network")):
            sheets = self.sheets(banned=banned)
        self.assertEqual(urls_of(sheets[2][2]), sorted(url(letter) for letter in "ABNO"))

    def test_a_database_with_no_run_has_no_such_tab_either(self):
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute("DELETE FROM snapshots")
            con.execute("DELETE FROM runs")
        self.assertEqual([name for name, _, _ in self.sheets()], ["Фразы", "Подсказки", finder.HELP_TAB])

    def test_the_sheet_body_starts_with_it_and_every_one_tab_call_keeps_that_order(self):
        bodies = finder.sheet_bodies(self.sheets())
        self.assertEqual([(b["key"], b["name"]) for b in bodies][:7],
                         [("small", "До монеты"), ("all", ALL), ("anomalies_1", "Аномалии 1"), ("anomalies_2", "Аномалии 2"),
                          ("anomalies_3", "Аномалии 3"), ("anomalies_4", "Аномалии 4"), ("lists", "Списки")])
        self.assertEqual(finder.SHEET_TABS[:2], (("small", "До монеты"), ("all", ALL)))  # «До монеты» is the first tab of the Sheet, «Все каналы» the second
        for body in bodies:
            if body["mode"] != "keep":
                self.assertEqual([t["key"] for t in finder.lone_call(bodies, body)["sheets"]], [b["key"] for b in bodies])
        everything, first = bodies[1], bodies[2]
        for field in ("widths", "formats", "notes"):  # the same columns, formats and header notes as the four tabs
            self.assertEqual(everything[field], first[field])
        self.assertEqual(len(everything["rows"]), 6)  # the head and five channels

    def test_bodies_small_first_even_without_rows(self):
        bodies = finder.sheet_bodies(self.sheets())
        self.assertEqual((bodies[0]["key"], bodies[0]["name"], bodies[0]["mode"]), ("small", "До монеты", "replace"))
        self.assertEqual(bodies[0]["rows"], [finder.SMALL_HEAD])  # no small channel rises: the header only, so the owner sees the tab from day one

    def test_bodies_bots_last_after_the_help_even_without_rows(self):
        bodies = finder.sheet_bodies(self.sheets())
        self.assertEqual((bodies[-2]["key"], bodies[-1]["key"], bodies[-1]["name"], bodies[-1]["mode"]),
                         ("help", "bots", "Стали ботами", "replace"))
        self.assertEqual(finder.SHEET_TABS[-2:], (("help", "Справка"), ("bots", "Стали ботами")))  # the status tab comes after them
        self.assertEqual(bodies[-1]["rows"], [finder.BOTS_HEAD])  # no channel turned bot: the header only, so the owner sees the tab from day one
        self.assertEqual((bodies[-1]["widths"], bodies[-1]["formats"], len(bodies[-1]["notes"])),
                         ([45, 16, 16, 40, 14, 14], ["General", "@", "@", "@", "#,##0", "#,##0"], 6))

    def test_its_columns_are_the_columns_of_the_four_tabs_and_it_shares_their_help(self):
        config = json.loads((REPO / "sheet_columns.json").read_text(encoding="utf-8"))["tabs"]
        self.assertEqual(config["all"], config["anomalies_1"])
        for key, *_ in finder.ANOMALY_TABS:
            self.assertEqual(config["all"], config[key])
        self.assertEqual(finder.TAB_GROUPS["all"], "anomalies")
        self.assertEqual(finder.HELP_TITLES["anomalies"], "Все каналы, Аномалии 1–4")

    def test_the_help_tells_the_owners_rules(self):
        self.assertIn("SHORTS_PER_VIDEO", " ".join(finder.COLUMN_HELP["anomalies"]["Всего видео"]))
        self.assertIn("в любом возрасте", finder.COLUMN_HELP["anomalies"]["*"][1])
        self.assertIn("26.10.2026", finder.COLUMN_HELP["anomalies"]["*"][1])
        self.assertIn("SHORTS_PER_VIDEO", finder.COLUMN_HELP["help"]["Вкладка"][1])
        self.assertIn("Отсеяны правилами: шортсы, «*», накрутка (не показаны)", finder.COLUMN_HELP["sync"]["Что"][1])
        self.assertIn("left_out", finder.__doc__)

    def test_the_help_of_the_status_tab_names_the_two_rows_of_the_small_channels(self):
        what, value = finder.COLUMN_HELP["sync"]["Что"][1], finder.COLUMN_HELP["sync"]["Значение"][1]
        self.assertIn("Двенадцать строк по порядку", what)
        self.assertEqual(what.count(SMALL_WATCHED) + what.count(SMALL_NEW), 2)
        self.assertIn(SMALL_WATCHED + ": сколько каналов меньше чем с 1000 подписчиков", value)
        self.assertIn(SMALL_NEW + ": сколько из них записано в последнем прогоне впервые", value)

    def test_the_help_says_what_each_kind_of_tab_holds(self):
        everything = " ".join(finder.COLUMN_HELP["anomalies"]["Всего видео"])
        self.assertIn("«Все каналы»", everything)
        self.assertIn("«Все каналы»", finder.COLUMN_HELP["help"]["Вкладка"][1])
        self.assertIn("«Все каналы»", " ".join(finder.COLUMN_HELP["runs"]["Вкладки"]))  # a row of before v4 is only there
        self.assertIn("«Все каналы»", finder.__doc__)

    def test_the_workbook_opens_on_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            make_db(folder / "finder.db", (NOW, "A", {}))
            with mock.patch.object(finder, "write_xlsx") as write_xlsx:
                finder.write_table(folder, now=NOW)
            self.assertEqual(write_xlsx.call_args.args[1][write_xlsx.call_args.args[2]][0], ALL)


class LeftOutTest(unittest.TestCase):
    """The owner's rules of 2026-10-16 and 2026-10-26: a channel with more Shorts than long videos, one with more subscribers
    than its top video has views (the "*", at any age), and one with under 10 views a subscriber are on no channel tab; the run
    sheets keep them."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "finder.db"

    def shown(self, *snapshots):
        """The links on «Все каналы» and on the four tabs, and the links of the newest run sheet."""
        make_db(self.db, *snapshots)
        sheets = finder.build_sheets(self.db, now=NOW)
        tabs = {name: set(urls_of(rows)) for name, _, rows in sheets[2:7]}
        return tabs, set(urls_of(sheets[8][2]))

    def test_a_channel_with_the_star_is_on_no_tab_but_stays_on_its_run_sheet(self):
        tabs, run = self.shown((NOW, "S", {"old": True, "subs": 5000, "top": 4999}),  # more subscribers than top views
                               (NOW, "K", {"old": True, "subs": 5000, "top": 5000}),  # as many: no star, it stays
                               (NOW, "Y", {"age": 10, "subs": 5000, "top": 4999}))    # young with the star: out since 2026-10-26
        self.assertEqual(tabs[ALL], {url("K")})
        self.assertEqual(tabs["Аномалии 3"], {url("K")})
        self.assertEqual(tabs["Аномалии 4"], {url("K")})
        self.assertEqual(tabs["Аномалии 1"], set())
        self.assertEqual(run, {url("S"), url("K"), url("Y")})

    def test_the_star_hides_a_channel_at_any_age_even_the_day_before_it_is_old(self):
        tabs, _ = self.shown((NOW, "Y", {"age": 89, "subs": 5000, "top": 100}), (NOW, "Z", {"created": 90, "subs": 5000, "top": 100}),
                             (NOW, "K", {}))
        self.assertEqual(tabs[ALL], {url("K")})

    def test_a_snapshot_with_a_star_is_out_whatever_the_newest_run_is(self):
        """The age no longer matters, so neither does the newest run: Z was starred 10 days before it."""
        tabs, _ = self.shown((NOW - timedelta(days=10), "Z", {"age": 5, "subs": 5000, "top": 100}),
                             (NOW - timedelta(days=10), "W", {"age": 5, "subs": 5000, "top": 5000}), (NOW, "K", {}))
        self.assertEqual(tabs[ALL], {url("W"), url("K")})

    def test_under_10_views_a_subscriber_is_on_no_tab_whatever_the_verdict(self):
        tabs, run = self.shown((NOW, "N", {"subs": 5000, "views": 49_999, "bot": ""}),        # 9.99 a subscriber, judged clean: out
                               (NOW, "K", {"subs": 5000, "views": 50_000, "bot": ""}),        # exactly 10: stays
                               (NOW, "U", {"subs": 5000, "views": None, "bot": ""}),          # unknown count: no reason
                               (NOW, "B", {"subs": 5000, "views": 5_000_000, "bot": "купленные лайки"}))
        self.assertEqual(tabs[ALL], {url("K"), url("U")})
        self.assertEqual(run, {url(letter) for letter in "NKUB"})

    def test_a_channel_without_top_views_has_no_star_and_stays(self):
        tabs, _ = self.shown((NOW, "N", {"old": True, "subs": 5000, "top": None}))
        self.assertEqual(tabs[ALL], {url("N")})

    def test_more_shorts_than_long_videos_is_on_no_tab_and_as_many_or_unknown_stays(self):
        tabs, run = self.shown((NOW, "M", {"videos": 10, "shorts": 11}),
                               (NOW, "E", {"videos": 10, "shorts": 10}),
                               (NOW, "U", {"videos": 10, "shorts": None}),  # not read yet
                               (NOW, "O", {"videos": 10, "shorts": 50, "old": True}))
        self.assertEqual(tabs[ALL], {url("E"), url("U")})
        self.assertEqual(tabs["Аномалии 1"], {url("E"), url("U")})
        self.assertEqual(run, {url(letter) for letter in "MEUO"})

    def test_the_shorts_rule_holds_on_every_tab(self):
        tabs, _ = self.shown((NOW, "M", {"videos": 40, "shorts": 41}),             # young, 40 videos: tab 2
                             (NOW, "O", {"videos": 10, "shorts": 11, "old": True}),  # old: tabs 3 and 4
                             (NOW, "K", {"videos": 40, "shorts": 40, "old": True}))
        self.assertEqual({name: links for name, links in tabs.items()},
                         {ALL: {url("K")}, "Аномалии 1": set(), "Аномалии 2": set(), "Аномалии 3": set(), "Аномалии 4": {url("K")}})

    def test_the_share_of_shorts_is_a_setting(self):
        with mock.patch.object(finder, "SHORTS_PER_VIDEO", 2):
            tabs, _ = self.shown((NOW, "M", {"videos": 10, "shorts": 21}), (NOW, "E", {"videos": 10, "shorts": 20}))
        self.assertEqual(tabs[ALL], {url("E")})

    def test_shorts_without_a_count_of_long_videos_are_no_reason(self):
        tabs, _ = self.shown((NOW, "N", {"videos": None, "shorts": 5}))  # a row of before v4 that fill_shorts gave a count
        self.assertEqual(tabs[ALL], {url("N")})

    def test_a_channel_whose_snapshot_has_a_bot_rule_is_on_no_tab_but_stays_on_its_run_sheet(self):
        tabs, run = self.shown((NOW, "B", {"bot": "купленные лайки"}), (NOW, "E", {}))
        self.assertEqual(tabs[ALL], {url("E")})
        self.assertEqual(tabs["Аномалии 1"], {url("E")})
        self.assertEqual(run, {url("B"), url("E")})

    def test_a_channel_with_10_views_per_subscriber_that_no_bot_rule_caught_is_shown(self):
        tabs, _ = self.shown((NOW, "L", {"subs": 5000, "views": 50_000, "bot": ""}))  # judged clean; the rule of 50 to 1 hid it until 2026-10-23
        self.assertEqual(tabs[ALL], {url("L")})

    def test_a_snapshot_no_bot_rule_has_judged_yet_still_goes_by_the_old_rule_of_50_views_per_subscriber(self):
        """Rows of before 2026-10-23 have bot NULL until fill_bots reads the channel: the old rule stands in for the verdict."""
        tabs, run = self.shown((NOW, "N", {"subs": 5000, "views": 249_999}),                         # never judged, 49.99 a subscriber: out
                               (NOW, "K", {"subs": 5000, "views": 250_000}),                         # exactly 50: stays
                               (NOW, "U", {"subs": 5000, "views": None}),                            # unknown count: no reason
                               (NOW, "C", {"subs": 5000, "views": 50_000, "bot": ""}),               # judged clean: stays
                               (NOW, "B", {"subs": 5000, "views": 5_000_000, "bot": "купленные лайки"}))  # a reason: out
        self.assertEqual(tabs[ALL], {url(letter) for letter in "KUC"})
        self.assertEqual(tabs["Аномалии 1"], {url(letter) for letter in "KUC"})
        self.assertEqual(run, {url(letter) for letter in "NKUCB"})  # the run sheet keeps every row

    def test_a_channel_judged_clean_is_not_flagged_for_60_days(self):
        tabs, _ = self.shown((NOW, "C", {"bot": ""}), (NOW + timedelta(days=1), "E", {}))
        self.assertEqual(tabs[ALL], {url("C"), url("E")})  # "" is no reason: only a rule's name hides a channel

    def test_a_clean_snapshot_after_a_never_judged_one_ends_the_old_rule(self):
        tabs, _ = self.shown((NOW - timedelta(days=1), "N", {"subs": 5000, "views": 50_000}), (NOW, "N", {"subs": 5000, "views": 50_000, "bot": ""}))
        self.assertEqual(tabs[ALL], {url("N")})  # the latest snapshot's own verdict counts

    def test_the_counts_of_a_run_use_the_same_stopgap(self):
        make_db(self.db, (NOW, "N", {"subs": 5000, "views": 50_000}), (NOW, "M", {"subs": 5000, "views": 50_000}),
                (NOW, "C", {"subs": 5000, "views": 50_000, "bot": ""}))  # two never judged (out), one judged clean (counted)
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(finder.tab_counts(con, finder.stamp(NOW)), [1, 1, 0, 0])

    def test_a_flag_holds_for_60_days_before_the_channels_own_newest_snapshot(self):
        """The window counts back from the channel's own last data, not from the newest run: E's run is far later in every case."""
        for days, on in ((59, False), (60, False), (61, True)):
            with self.subTest(days=days):
                self.db.unlink(missing_ok=True)
                tabs, _ = self.shown((NOW, "B", {"bot": "мёртвые подписчики"}), (NOW + timedelta(days=days), "B", {"bot": ""}),  # re-checked clean
                                     (NOW + timedelta(days=200), "E", {}))
                self.assertEqual(url("B") in tabs[ALL], on)

    def test_a_channel_no_run_checks_again_keeps_the_verdict_of_its_last_data(self):
        """fill_bots writes into old snapshots: a verdict of a channel that is never re-checked must not expire with the days."""
        tabs, _ = self.shown((NOW, "B", {"bot": "мёртвые подписчики"}), (NOW + timedelta(days=200), "E", {}))
        self.assertEqual(tabs[ALL], {url("E")})

    def test_the_newest_flag_counts_and_a_clean_snapshot_after_it_clears_nothing(self):
        tabs, _ = self.shown((NOW, "B", {"bot": "мёртвые подписчики"}), (NOW + timedelta(days=50), "B", {"bot": "мёртвые подписчики"}),
                             (NOW + timedelta(days=100), "E", {}))
        self.assertEqual(tabs[ALL], {url("E")})  # its own newest snapshot is flagged
        self.db.unlink()
        tabs, _ = self.shown((NOW, "B", {"bot": "мёртвые подписчики"}), (NOW + timedelta(days=30), "B", {}), (NOW + timedelta(days=40), "E", {}))
        self.assertEqual(tabs[ALL], {url("E")})  # the flag is 30 days before its newest snapshot

    def test_subscribers_in_a_batch_between_two_snapshots_hide_the_channel_with_no_flag_set(self):
        clean = {"bot": ""}  # judged: the old rule of 50 views per subscriber does not stand in
        tabs, _ = self.shown((NOW - timedelta(days=2), "B", {"subs": 1000, "views": 50_000, **clean}), (NOW, "B", {"subs": 1060, "views": 51_000, **clean}),
                             (NOW - timedelta(days=2), "E", {"subs": 1000, "views": 50_000, **clean}), (NOW, "E", {"subs": 1060, "views": 51_300, **clean}))
        self.assertEqual(tabs[ALL], {url("E")})  # 60 on 1000 views is a batch, 60 on 1300 is not

    def test_the_counts_of_a_run_leave_out_a_batch_the_same_as_the_tabs(self):
        clean = {"bot": ""}
        make_db(self.db, (NOW - timedelta(days=2), "B", {"subs": 1000, "views": 50_000, **clean}),
                (NOW, "B", {"subs": 1060, "views": 51_000, **clean}), (NOW, "E", clean))
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(finder.tab_counts(con, finder.stamp(NOW)), [1, 1, 0, 0])

    def test_the_snapshots_are_read_by_the_time_of_their_run_not_by_the_order_they_were_inserted(self):
        """A merge of databases may insert the newest row first."""
        clean = {"bot": ""}
        tabs, _ = self.shown((NOW, "B", {"subs": 1060, "views": 51_000, **clean}), (NOW - timedelta(days=2), "B", {"subs": 1000, "views": 50_000, **clean}),
                             (NOW, "E", clean))
        self.assertEqual(tabs[ALL], {url("E")})
        self.db.unlink()
        tabs, _ = self.shown((NOW, "B", {"subs": 1070, "views": 51_000, **clean}), (NOW - timedelta(days=1), "B", {"subs": 1050, "views": 50_500, **clean}),
                             (NOW - timedelta(days=3), "B", {"subs": 1000, "views": 50_000, **clean}))
        self.assertEqual(tabs[ALL], set())  # +70 on 1000 views against the measure 3 days older

    def test_a_video_that_is_gone_makes_no_batch_through_the_snapshots(self):
        clean = {"bot": ""}
        tabs, _ = self.shown((NOW - timedelta(days=2), "B", {"subs": 1000, "views": 50_000, "videos": 10, **clean}),
                             (NOW, "B", {"subs": 1060, "views": 51_000, "videos": 9, **clean}))
        self.assertEqual(tabs[ALL], {url("B")})

    def test_a_batch_is_50_subscribers_for_a_channel_under_1000(self):
        for gain, hit in ((50, True), (49, False)):
            with self.subTest(gain=gain):
                self.db.unlink(missing_ok=True)
                tabs, _ = self.shown((NOW - timedelta(days=2), "B", {"subs": 990, "views": 50_000, "bot": ""}),
                                     (NOW, "B", {"subs": 990 + gain, "views": 50_000, "bot": ""}))
                self.assertEqual(url("B") in tabs[ALL], not hit)

    def test_the_rules_read_the_latest_snapshot(self):
        tabs, _ = self.shown((NOW - timedelta(days=1), "A", {"videos": 10, "shorts": 30}),
                             (NOW, "A", {"videos": 10, "shorts": 3}))  # it deleted its Shorts: back
        self.assertEqual(tabs[ALL], {url("A")})


class BuildWithoutWritingTest(unittest.TestCase):
    def test_build_sheets_reads_the_given_database_and_writes_no_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            make_db(folder / "other.db", (NOW, "A", {}))
            sheets = finder.build_sheets(folder / "other.db", now=NOW)
            self.assertEqual([name for name, _, _ in sheets[:2]], ["Фразы", "Подсказки"])
            self.assertEqual(sheets[-1][0], finder.HELP_TAB)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["other.db"])  # no аномалии.xlsx, no finder.db

    def test_write_table_writes_what_build_sheets_builds(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            make_db(folder / "finder.db", (NOW, "A", {}))
            with mock.patch.object(finder, "write_xlsx") as write_xlsx, mock.patch.object(finder, "push_sheets") as push:
                self.assertTrue(finder.write_table(folder, push=True, now=NOW))
            self.assertEqual(write_xlsx.call_args.args[0], folder / finder.TABLE)
            self.assertEqual(write_xlsx.call_args.args[1], finder.build_sheets(folder / "finder.db", now=NOW))
            self.assertEqual(write_xlsx.call_args.args[2], 2)  # it opens on «Все каналы»
            push.assert_called_once_with(write_xlsx.call_args.args[1])

    def test_write_table_passes_the_black_list_of_channels_to_the_tabs(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            make_db(folder / "finder.db", (NOW, "A", {}), (NOW, "B", {}))
            with mock.patch.object(finder, "write_xlsx") as write_xlsx:
                finder.write_table(folder, now=NOW, banned=[cid("A")])
            self.assertEqual(urls_of(write_xlsx.call_args.args[1][2][2]), [url("B")])


class MergeDbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.target = self.folder / "finder.db"
        self.other = self.folder / "cloud.db"
        patcher = mock.patch.object(finder, "BASE", self.folder)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.t1, self.t2 = NOW - timedelta(days=2), NOW - timedelta(days=1)

    def rows(self, path, sql):
        with closing(sqlite3.connect(path)) as con:
            return con.execute(sql).fetchall()

    def test_it_inserts_what_the_target_lacks_and_never_changes_what_it_has(self):
        make_db(self.target, (self.t1, "A", {"subs": 2000}))
        make_db(self.other, (self.t1, "A", {"subs": 9999}), (self.t1, "B", {}), (self.t2, "A", {"subs": 2100}))
        with closing(sqlite3.connect(self.other)) as con, con:
            con.execute("INSERT INTO finds VALUES (?, ?, 'lofi')", (finder.stamp(self.t1), cid("B")))
            con.execute("INSERT INTO auto_keys VALUES ('banjo', ?, 3, 4.0, 20000)", (finder.stamp(self.t1),))
        with self.assertLogs("finder", level="INFO") as logs:
            counts = finder.merge_db(self.other)
        self.assertEqual(counts["snapshots"], 2)  # (t1, B) and (t2, A); (t1, A) stays as the target has it
        self.assertEqual(counts["runs"], 1)
        self.assertEqual((counts["finds"], counts["auto_keys"], counts["funnel"]), (1, 1, 0))
        self.assertEqual(self.rows(self.target, "SELECT run_at, channel_id, subs FROM snapshots ORDER BY 1, 2"),
                         [(finder.stamp(self.t1), cid("A"), 2000), (finder.stamp(self.t1), cid("B"), 2500),
                          (finder.stamp(self.t2), cid("A"), 2100)])
        said = " ".join(r.getMessage() for r in logs.records)
        self.assertIn("snapshots 2", said)
        self.assertIn("было 1, стало 2", said)  # the distinct channels before and after

    def test_merge_tables_include_small(self):  # the watch list of the small channels comes along with the rest
        make_db(self.target, (self.t1, "A", {}))
        make_db(self.other, (self.t1, "B", {}))
        t1 = finder.stamp(self.t1)
        with closing(sqlite3.connect(self.other)) as con, con:
            con.execute("INSERT INTO small (run_at, channel_id, url, subs, created) VALUES (?, 'C_s', 'https://x', 500, ?)", (t1, t1))
            con.execute("INSERT INTO small_videos (run_at, channel_id, video_id, title, published_at, views)"
                        " VALUES (?, 'C_s', 'v1', 't', ?, 70)", (t1, t1))
            con.execute("INSERT INTO small_finds VALUES (?, 'C_s', 'lofi')", (t1,))
            con.execute("INSERT INTO small_out VALUES ('C_o', ?, 'ЦА')", (t1,))
        with self.assertLogs("finder", level="INFO"):
            counts = finder.merge_db(self.other)
        self.assertEqual((counts["small"], counts["small_videos"], counts["small_finds"], counts["small_out"]), (1, 1, 1, 1))
        self.assertEqual(self.rows(self.target, "SELECT channel_id, subs FROM small"), [("C_s", 500)])
        self.assertEqual(self.rows(self.target, "SELECT channel_id, why FROM small_out"), [("C_o", "ЦА")])

    def test_the_other_database_and_the_temp_copy_are_left_alone(self):
        make_db(self.target, (self.t1, "A", {}))
        make_db(self.other, (self.t1, "B", {}))
        before = self.rows(self.other, "SELECT * FROM snapshots")
        with tempfile.TemporaryDirectory() as clean, mock.patch.object(tempfile, "tempdir", clean), self.assertLogs("finder"):
            finder.merge_db(self.other)
            self.assertEqual(list(Path(clean).iterdir()), [])
        self.assertEqual(self.rows(self.other, "SELECT * FROM snapshots"), before)

    def test_a_second_merge_of_the_same_file_adds_nothing(self):
        make_db(self.target, (self.t1, "A", {}))
        make_db(self.other, (self.t1, "B", {}))
        with self.assertLogs("finder"):
            finder.merge_db(self.other)
            self.assertEqual(set(finder.merge_db(self.other).values()), {0})

    def test_only_the_columns_both_tables_have_are_copied(self):
        make_db(self.target, (self.t1, "A", {}))
        with closing(sqlite3.connect(self.other)) as con, con:  # an older layout, and a table with a column the target lacks
            con.executescript("CREATE TABLE runs (run_at TEXT PRIMARY KEY, complete INTEGER NOT NULL, extra TEXT);"
                              "CREATE TABLE snapshots (run_at TEXT NOT NULL, channel_id TEXT NOT NULL, url TEXT NOT NULL,"
                              " subs INTEGER NOT NULL, first_video_at TEXT NOT NULL, top_views INTEGER, top_title TEXT,"
                              " top_published_at TEXT, source TEXT, white TEXT, PRIMARY KEY (run_at, channel_id));")
            con.execute("INSERT INTO runs VALUES (?, 1, 'x')", (finder.stamp(self.t2),))
            con.execute("INSERT INTO snapshots VALUES (?, ?, ?, 1500, ?, 5, 't', ?, 'поиск', NULL)",
                        (finder.stamp(self.t2), cid("B"), url("B"), finder.stamp(self.t2), finder.stamp(self.t2)))
        with self.assertLogs("finder"):
            counts = finder.merge_db(self.other)
        self.assertEqual((counts["runs"], counts["snapshots"]), (1, 1))
        self.assertEqual(self.rows(self.target, "SELECT channel_id, subs, videos, top_likes FROM snapshots ORDER BY 1"),
                         [(cid("A"), 2500, 1, None), (cid("B"), 1500, None, None)])

    def test_it_refuses_the_target_itself_and_a_missing_file(self):
        make_db(self.target, (self.t1, "A", {}))
        with self.assertLogs("finder", level="ERROR") as logs:
            self.assertIsNone(finder.merge_db(self.target))
            self.assertIsNone(finder.merge_db(self.folder / "." / "finder.db"))  # the same file, spelled otherwise
            self.assertIsNone(finder.merge_db(self.folder / "nope.db"))
        self.assertEqual(len(logs.records), 3)
        self.assertEqual(self.rows(self.target, "SELECT COUNT(*) FROM snapshots"), [(1,)])

    def test_the_command_line_exits_with_1_when_it_refuses_and_with_0_when_it_merges(self):
        make_db(self.target, (self.t1, "A", {}))
        make_db(self.other, (self.t1, "B", {}))
        with mock.patch.object(finder.logging, "basicConfig"), self.assertLogs("finder"):
            with self.assertRaises(SystemExit) as refused:
                finder.main(["--merge-db", str(self.target)])
            with self.assertRaises(SystemExit) as merged:
                finder.main(["--merge-db", str(self.other)])
        self.assertEqual((refused.exception.code, merged.exception.code), (1, 0))
        self.assertEqual(self.rows(self.target, "SELECT COUNT(DISTINCT channel_id) FROM snapshots"), [(2,)])

    def test_the_merge_waits_for_a_writer_instead_of_failing(self):
        make_db(self.target, (self.t1, "A", {}))
        make_db(self.other, (self.t1, "B", {}))
        timeouts = []
        real = sqlite3.connect

        def connect(*args, **kwargs):
            timeouts.append(kwargs.get("timeout"))
            return real(*args, **kwargs)

        with mock.patch.object(finder.sqlite3, "connect", connect), self.assertLogs("finder"):
            finder.merge_db(self.other)
        self.assertIn(120, timeouts)  # the connection to the target
        self.assertEqual(finder.MERGE_BUSY_SECONDS, 120)

    def test_the_module_doc_warns_about_the_synthetic_union_databases(self):
        self.assertIn("finder_union", finder.__doc__)


class HistoryTest(unittest.TestCase):
    """history/*.db are the finder databases of machines that are gone; every sync start merges them into the run's
    database, so the cloud never lacks the channels the Sheet already has (lost_history would refuse every write)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "run"
        self.history = Path(tmp.name) / "history"
        self.folder.mkdir()
        self.history.mkdir()
        self.t1 = NOW - timedelta(days=6)
        for name, value in (("BASE", self.folder), ("HISTORY_DIR", self.history)):
            patcher = mock.patch.object(finder, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def channels(self):
        with closing(sqlite3.connect(self.folder / "finder.db")) as con:
            return [row[0] for row in con.execute("SELECT DISTINCT channel_id FROM snapshots ORDER BY 1")]

    def test_every_history_database_is_merged_and_a_second_start_adds_nothing(self):
        make_db(self.folder / "finder.db", (self.t1, "A", {}))
        make_db(self.history / "mac.db", (self.t1, "B", {}))
        make_db(self.history / "bee.db", (self.t1, "C", {}), (self.t1, "A", {"subs": 9999}))
        with self.assertLogs("finder", level="INFO"):
            finder.merge_history()
            finder.merge_history()
        self.assertEqual(self.channels(), [cid("A"), cid("B"), cid("C")])
        with closing(sqlite3.connect(self.folder / "finder.db")) as con:
            self.assertEqual(con.execute("SELECT COUNT(*), MAX(subs) FROM snapshots").fetchone(), (3, 2500))

    def test_without_a_database_nothing_is_created(self):
        make_db(self.history / "mac.db", (self.t1, "B", {}))
        finder.merge_history()  # a fresh machine: the daily routine must still see that the state was lost
        self.assertFalse((self.folder / "finder.db").exists())

    def test_a_broken_history_file_is_an_error_line_and_the_others_still_merge(self):
        make_db(self.folder / "finder.db", (self.t1, "A", {}))
        (self.history / "a-broken.db").write_bytes(b"not a database")
        make_db(self.history / "b-good.db", (self.t1, "B", {}))
        with self.assertLogs("finder", level="INFO") as logs:
            finder.merge_history()  # returns: the sync goes on
        self.assertEqual(self.channels(), [cid("A"), cid("B")])
        self.assertIn(logging.ERROR, [r.levelno for r in logs.records])



class ShippedHistoryTest(unittest.TestCase):
    def test_the_repo_ships_the_mac_history_of_october_7_to_9(self):
        shipped = sorted((REPO / "history").glob("*.db"))
        self.assertEqual([p.name for p in shipped], ["mac-2026-10-14.db"])
        with closing(sqlite3.connect("%s?mode=ro" % shipped[0].as_uri(), uri=True)) as con:
            self.assertEqual(con.execute("SELECT COUNT(DISTINCT channel_id) FROM snapshots").fetchone(), (102,))
        self.assertEqual(finder.HISTORY_DIR, REPO / "history")


class StartSyncTest(unittest.TestCase):
    """A run starts the sync beside it: the cloud needs no extra step for every channel to reach the Sheet live."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, value in (("BASE", Path(tmp.name)), ("SHEETS_URL", "https://x.invalid/exec"), ("SHEETS_TOKEN", "T")):
            patcher = mock.patch.object(finder, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_it_starts_finder_py_sync_on_the_run_folder_detached_from_the_run(self):
        with mock.patch.object(finder.subprocess, "Popen") as popen:
            finder.start_sync()
        popen.assert_called_once()
        args, kwargs = popen.call_args
        self.assertEqual(args[0], [sys.executable, str(REPO / "finder.py"), "--sync"])
        self.assertEqual(kwargs["env"]["FINDER_HOME"], str(finder.BASE))
        self.assertTrue(kwargs["start_new_session"])  # the run ending (or killed) does not take the sync with it
        self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)  # it logs to sync.log itself

    def test_the_sync_writes_hanoi_dates_unless_the_machine_sets_its_own_time_zone(self):
        for environ, zone in (({}, "Asia/Ho_Chi_Minh"), ({"TZ": "Europe/Paris"}, "Europe/Paris")):
            with mock.patch.dict(os.environ, environ, clear=True), mock.patch.object(finder.subprocess, "Popen") as popen:
                finder.start_sync()
            self.assertEqual(popen.call_args.kwargs["env"]["TZ"], zone)

    def held(self, state):
        """The sync lock held by a running sync whose state file says `state`; returns the mocks of pkill and sync_lock."""
        (finder.BASE / "sync").mkdir()
        (finder.BASE / "sync" / "state.json").write_text(json.dumps(state), encoding="utf-8")
        lock = mock.Mock(side_effect=[None, None, mock.Mock()])  # held, held after the first look, free
        for name, value in (("sync_lock", lock), ("SYNC_STOP_WAIT", 5)):
            patcher = mock.patch.object(finder, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        for target in (mock.patch.object(finder.time, "sleep"),):
            target.start()
            self.addCleanup(target.stop)
        return lock

    def test_a_running_sync_that_does_not_follow_the_branch_is_stopped_before_the_start(self):
        self.held({"state": "OK"})  # no "code": started before 2026-10-16, or without FINDER_SYNC_UPDATE
        with mock.patch.object(finder.subprocess, "run") as run, mock.patch.object(finder.subprocess, "Popen") as popen, \
                self.assertLogs("finder", level="INFO"):
            finder.start_sync()
        self.assertEqual(run.call_args_list[0].args[0], ["pkill", "-TERM", "-f", "finder[.]py --sync"])
        self.assertEqual(len(run.call_args_list), 1)  # it let go of the lock: no KILL
        popen.assert_called_once()

    def test_one_that_keeps_the_lock_is_killed(self):
        lock = self.held({})
        lock.side_effect = [None] + [None] * 5 + [mock.Mock()]  # held through the whole wait after TERM
        with mock.patch.object(finder.subprocess, "run") as run, mock.patch.object(finder.subprocess, "Popen"), \
                self.assertLogs("finder", level="INFO"):
            finder.start_sync()
        self.assertEqual([c.args[0][1] for c in run.call_args_list], ["-TERM", "-KILL"])

    def test_a_sync_that_follows_the_branch_or_none_at_all_is_left_alone(self):
        self.held({"state": "OK", "code": "a273582"})
        with mock.patch.object(finder.subprocess, "run") as run, mock.patch.object(finder.subprocess, "Popen") as popen:
            finder.start_sync()
        run.assert_not_called()
        popen.assert_called_once()
        free = mock.Mock()
        with mock.patch.object(finder, "sync_lock", return_value=free), mock.patch.object(finder.subprocess, "run") as run, \
                mock.patch.object(finder.subprocess, "Popen"):
            finder.start_sync()
        run.assert_not_called()
        free.close.assert_called_once()  # the look took the lock: it gives it back for the sync it starts

    def test_where_there_is_no_fcntl_nothing_is_stopped(self):
        with mock.patch.object(finder, "sync_lock", side_effect=ImportError("fcntl")), \
                mock.patch.object(finder.subprocess, "run") as run, mock.patch.object(finder.subprocess, "Popen") as popen:
            finder.start_sync()
        run.assert_not_called()
        popen.assert_called_once()

    def test_without_a_sheet_nothing_is_started(self):
        with mock.patch.object(finder, "SHEETS_URL", None), mock.patch.object(finder.subprocess, "Popen") as popen:
            finder.start_sync()
        popen.assert_not_called()

    def test_a_start_that_fails_is_a_warning_and_the_run_goes_on(self):
        with mock.patch.object(finder.subprocess, "Popen", side_effect=OSError("no fork")), \
                self.assertLogs("finder", level="WARNING"):
            finder.start_sync()  # returns


class NormLinkTest(unittest.TestCase):
    def test_a_link_is_compared_without_case_spaces_a_trailing_slash_or_the_formula_around_it(self):
        for cell in ("https://www.youtube.com/@Lofi.Girl", "  https://www.youtube.com/@lofi.girl/ ",
                     '=HYPERLINK("https://www.youtube.com/@LOFI.GIRL")'):
            self.assertEqual(finder.norm_link(cell), "https://www.youtube.com/@lofi.girl", cell)


def google_book(tabs, pad=3):
    """Bytes of a workbook shaped like the Google Sheet's export: shared strings, absolute relationship targets, a link
    as a =HYPERLINK formula cell (t="str" with the text in <v>), and the grid padded with empty styled cells.
    `tabs` is [(name, rows)]; a row is a list of cells, None for an empty one."""
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    strings = []

    def cell(ref, value):
        if value is None:
            return '<c r="%s" s="2"/>' % ref
        if isinstance(value, str) and value.startswith("https://"):
            return '<c r="%s" s="13" t="str"><f>HYPERLINK(&quot;%s&quot;)</f><v>%s</v></c>' % (ref, value, value)
        if isinstance(value, str):
            strings.append(value)
            return '<c r="%s" s="4" t="s"><v>%d</v></c>' % (ref, len(strings) - 1)
        return '<c r="%s" s="3"><v>%s</v></c>' % (ref, value)

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        sheets, rels = "", ""
        for i, (name, rows) in enumerate(tabs, 1):
            width = max([len(row) for row in rows] + [1]) + pad
            data = "".join('<row r="%d">%s</row>' % (r, "".join(
                cell("%s%d" % (finder.xlsx_column(c + 1), r), row[c] if c < len(row) else None) for c in range(width)))
                for r, row in enumerate([*rows, *([[]] * pad)], 1))
            z.writestr("xl/worksheets/sheet%d.xml" % i, '<worksheet xmlns="%s"><sheetData>%s</sheetData></worksheet>' % (main, data))
            sheets += '<sheet state="visible" name="%s" sheetId="%d" r:id="rId%d"/>' % (name, i, i + 4)
            rels += '<Relationship Id="rId%d" Type="%s/worksheet" Target="/xl/worksheets/sheet%d.xml"/>' % (i + 4, rel, i)
        z.writestr("xl/workbook.xml", '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>' % (main, rel, sheets))
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId3" Type="%s/sharedStrings" Target="sharedStrings.xml"/>%s</Relationships>' % (rel, rels))
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="%s">%s</sst>' % (main, "".join(
            "<si><t>%s</t></si>" % s.replace("&", "&amp;") for s in strings)))
    return out.getvalue()


HEAD = ["Score", "Ссылка на канал", "Подписчики"]
EMPTY_BOOK = [(name, [HEAD]) for name in [ALL, *(name for _, name, _, _ in finder.ANOMALY_TABS)]]


class ReadSheetLinksTest(unittest.TestCase):
    """read_sheet_links takes the whole Sheet as ONE xlsx download and reads the four anomaly tabs from it: gviz answers
    the FIRST tab for a name it does not know, so a tab that was renamed would be read as «Аномалии 1»."""

    def read(self, answer, sheet_id="SID"):
        """read_sheet_links with the network mocked: `answer` is the bytes (or the exception) of the one download."""
        seen = []

        def urlopen(request, timeout):
            seen.append((request, timeout))
            if isinstance(answer, Exception):
                raise answer
            return io.BytesIO(answer)

        with mock.patch.object(finder.urllib.request, "urlopen", urlopen):
            try:
                return finder.read_sheet_links(sheet_id), seen
            except finder.SyncAlarm as err:
                return err, seen

    def book(self, **tabs):
        """A Google-shaped workbook of «Все каналы» (`everything=[...rows]`) and the four anomaly tabs, `a1=[...rows]`..., with
        the other tabs of the real Sheet after them."""
        rows = {SMALL: tabs.get("small", [HEAD]), ALL: tabs.get("everything", [HEAD]),
                **{name: tabs.get("a%d" % n, [HEAD]) for n, (_, name, _, _) in enumerate(finder.ANOMALY_TABS, 1)}}
        return google_book([*rows.items(), ("Списки", [["Фразы"], ["lofi"]]), ("Справка", [["Вкладка", "Колонка"]])])

    def test_it_reads_the_five_tabs_from_one_xlsx_download_and_collects_the_normalised_links(self):
        answer = self.book(everything=[HEAD, [1, "https://www.youtube.com/@Z", 1]], a1=[HEAD, [1.5, "https://www.youtube.com/@A/", 10], [2, "https://www.youtube.com/@b", 11],
                               [3, None, None], [4]],
                           a3=[HEAD, [9, "https://www.youtube.com/@Old", 5]])
        found, seen = self.read(answer)
        self.assertEqual(found, {ALL: {"https://www.youtube.com/@z"},
                                 "Аномалии 1": {"https://www.youtube.com/@a", "https://www.youtube.com/@b"}, "Аномалии 2": set(),
                                 "Аномалии 3": {"https://www.youtube.com/@old"}, "Аномалии 4": set()})
        self.assertEqual(len(seen), 1)
        request, timeout = seen[0]
        self.assertEqual((request.full_url, timeout), ("https://docs.google.com/spreadsheets/d/SID/export?format=xlsx", 60))

    def test_a_workbook_made_by_write_xlsx_reads_the_same(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.xlsx"
            finder.write_xlsx(path, [(name, [10, 10, 10], [HEAD, [1, "https://www.youtube.com/@Z/", 5]] if n == 1 else [HEAD])
                                     for n, name in enumerate([ALL, *(name for _, name, _, _ in finder.ANOMALY_TABS)], 1)])
            found, _ = self.read(path.read_bytes())
        self.assertEqual(found[ALL], {"https://www.youtube.com/@z"})
        self.assertEqual(found["Аномалии 1"], set())
        self.assertEqual(found["Аномалии 4"], set())

    def test_a_tab_the_owner_renamed_is_read_by_its_place_not_as_the_first_tab(self):
        """The old name-only read gave a renamed «Аномалии 4» the links of «Аномалии 1», so a channel that was only on
        tab 4 was never compared and the check said it was missing for ever."""
        answer = google_book([(SMALL, [HEAD]), (ALL, [HEAD]), ("Аномалии 1", [HEAD, [1, "https://www.youtube.com/@young", 1]]),
                              ("Аномалии 2", [HEAD]), ("Аномалии 3", [HEAD]),
                              ("Старые каналы", [HEAD, [2, "https://www.youtube.com/@old", 2]]), ("Списки", [["Фразы"]])])
        found, _ = self.read(answer)
        self.assertEqual(found["Аномалии 1"], {"https://www.youtube.com/@young"})
        self.assertEqual(found["Аномалии 4"], {"https://www.youtube.com/@old"})

    def test_all_channels_is_found_by_its_name_and_else_by_its_place_the_second_tab(self):
        link = lambda n: [HEAD, [1, "https://www.youtube.com/@t%d" % n, 1]]
        by_name = google_book([("Что-то", link(9)), ("Аномалии 1", link(1)), (ALL, link(0)), ("Аномалии 2", link(2))])
        found, _ = self.read(by_name)
        self.assertEqual(found[ALL], {"https://www.youtube.com/@t0"})  # the name wins over the place
        found, _ = self.read(google_book([(SMALL, [HEAD]), ("Все ссылки", link(0)), ("Аномалии 1", link(1))]))  # renamed by the owner
        self.assertEqual((found[ALL], found["Аномалии 1"]), ({"https://www.youtube.com/@t0"}, {"https://www.youtube.com/@t1"}))
        found, _ = self.read(google_book([(SMALL, [HEAD]), ("Аномалии 1", link(1))]))  # a Sheet of before «Все каналы» was added: the place is the second tab
        self.assertEqual(found[ALL], {"https://www.youtube.com/@t1"})

    def test_all_channels_without_the_link_column_is_a_read_failure_too(self):
        err, _ = self.read(google_book([(ALL, [["Score", "Подписчики"], [1, 2]])]))
        self.assertIsInstance(err, finder.SyncAlarm)
        self.assertIn(ALL, str(err))

    def test_a_tab_found_by_its_name_stays_right_when_another_tab_is_put_before_it(self):
        names = [ALL, *(name for _, name, _, _ in finder.ANOMALY_TABS)]
        answer = google_book([("Копия Аномалии 1", [HEAD, [1, "https://www.youtube.com/@copy", 1]]),
                              *[(name, [HEAD, [1, "https://www.youtube.com/@t%d" % n, 1]]) for n, name in enumerate(names)]])
        found, _ = self.read(answer)
        self.assertEqual({name: sorted(links) for name, links in found.items()},
                         {name: ["https://www.youtube.com/@t%d" % n] for n, name in enumerate(names)})

    def test_a_sheet_with_fewer_tabs_holds_nothing_on_the_missing_ones(self):
        found, _ = self.read(google_book([(ALL, [HEAD, [1, "https://www.youtube.com/@a", 1]])]))
        self.assertEqual(found, {ALL: {"https://www.youtube.com/@a"}, "Аномалии 1": set(), "Аномалии 2": set(),
                                 "Аномалии 3": set(), "Аномалии 4": set()})
        found, _ = self.read(google_book([("Sheet1", [])]))  # a Sheet made a minute ago: one empty tab
        self.assertEqual(found, {name: set() for name in [ALL, *(name for _, name, _, _ in finder.ANOMALY_TABS)]})

    def test_an_emptied_tab_holds_no_links_so_the_next_push_can_repair_it(self):
        """The script clears a tab before it writes it: if it dies in between, or somebody clears the tab, the tab has no
        header at all. That is a Sheet with nothing left to wipe, not one that cannot be read."""
        for emptied in ([], [[]], [[None, None]], [[""]]):
            with self.subTest(rows=emptied):
                found, _ = self.read(google_book([("Аномалии 1", [HEAD, [1, "https://www.youtube.com/@a", 1]]),
                                                  ("Аномалии 2", emptied), ("Аномалии 3", [HEAD]), ("Аномалии 4", [HEAD])]))
                self.assertEqual(found["Аномалии 1"], {"https://www.youtube.com/@a"})
                self.assertEqual((found["Аномалии 2"], found["Аномалии 3"]), (set(), set()))

    def test_a_tab_with_data_but_no_link_column_is_a_read_failure(self):
        for rows in ([["Score", "Подписчики"], [1, 2]], [[1, 2], [3, 4]], [[None, "Ссылка", None], [1, 2]]):
            with self.subTest(rows=rows):
                err, _ = self.read(google_book([(SMALL, [HEAD]), (ALL, [HEAD]), ("Аномалии 1", [HEAD]), ("Аномалии 2", rows),
                                                ("Аномалии 3", [HEAD]), ("Аномалии 4", [HEAD])]))
                self.assertIsInstance(err, finder.SyncAlarm)
                self.assertTrue(str(err).startswith("таблица не читается: "), str(err))
                self.assertIn("Аномалии 2", str(err))
                self.assertIn(finder.LINK_HEADER, str(err))

    def test_a_network_error_or_a_bad_answer_is_a_read_failure(self):
        html = b"<html><body>Sign in to Google</body></html>"  # the sharing was switched off: a login page with status 200
        notebook = io.BytesIO()
        with zipfile.ZipFile(notebook, "w") as z:
            z.writestr("hello.txt", "a zip, but no workbook")
        for answer in (urllib.error.URLError("down"), OSError("reset"), urllib.error.HTTPError("u", 404, "nf", {}, io.BytesIO(b"x")),
                       html, b"", b"PK\x03\x04 cut off", notebook.getvalue()):
            with self.subTest(answer=answer):
                err, _ = self.read(answer)
                self.assertIsInstance(err, finder.SyncAlarm)
                self.assertTrue(str(err).startswith("таблица не читается: "), str(err))

    def test_a_title_with_a_line_break_or_an_ampersand_in_another_column_does_not_matter(self):
        found, _ = self.read(self.book(a1=[["Название", "Ссылка на канал"], ["two\nlines & more", "https://www.youtube.com/@a"]]))
        self.assertEqual(found["Аномалии 1"], {"https://www.youtube.com/@a"})


UNSET = object()
DATA_TABS = [key for key, _ in finder.SHEET_TABS if key != "lists"]  # the tabs a push writes, one call each: "Списки" is only kept
REAL_READ = finder.read_sheet_links  # SyncCase swaps both reads for the fake Sheet's; a few tests put them back
REAL_SHEET = finder.read_sheet
LINK_KEYS = ["all", *(key for key, *_ in finder.ANOMALY_TABS)]  # the tabs with a column of channel links: the rest are counted by rows


class FakeSheet:
    """The Google Sheet as the sync sees it: what the pushes leave in «Все каналы» and the four tabs, and what a read of them says."""

    def __init__(self):
        self.tabs = {name: set() for name in [ALL, *(name for _, name, _, _ in finder.ANOMALY_TABS)]}
        self.calls = []  # every body that went through sheets_call
        self.answer = "ok 5"  # what the script answers; None = no network
        self.answers = {}  # {tab key: the answer to the call that writes that tab}, over `answer`
        self.status_answer = UNSET  # when set (None: no network), the answer to a status-only call
        self.lands = True  # False: the script says "ok", the tabs do not change
        self.lands_anyway = set()  # keys of tabs whose call lands although its answer is not "ok" (a timeout: the script finished)
        self.lag = 0  # the first reads after a push that still show the old tabs
        self.read_error = None
        self.reads = 0
        self.pending = None
        self.renamed = {}  # {tab name: the name the owner gave it}: only the xlsx export shows it
        self.rows = {}  # {tab name: how many rows with text it holds} of «Фразы», «Подсказки», «Справка»; a deleted tab is missing

    def export(self):
        """The Sheet as Google's xlsx export: «До монеты», «Все каналы» and the four anomaly tabs in their places (a renamed one under
        its new name), then «Списки». Nothing here is a fallback to the first tab: that is what gviz does, an export does not."""
        return google_book([(self.renamed.get(SMALL, SMALL), [["x"]] * self.rows.get(SMALL, 0))]
                           + [(self.renamed.get(name, name), [HEAD, *([1, link] for link in sorted(links))])
                              for name, links in self.tabs.items()] + [("Списки", [["Фразы"], ["lofi"]])]
                           + [(self.renamed.get(name, name), [["x"]] * count) for name, count in self.rows.items() if name != SMALL])

    def call(self, body, failed):
        self.calls.append(body)
        data = [t for t in body["sheets"] if t["mode"] == "replace" and t["key"] != "sync"]
        if not data:  # a status-only call
            return self.answer if self.status_answer is UNSET else self.status_answer
        tab = data[0]  # one tab a call: the tests check that elsewhere
        answer = self.answers.get(tab["key"], self.answer)
        if self.lands and ((answer is not None and answer.startswith("ok")) or tab["key"] in self.lands_anyway):
            self.pending = {**(self.pending or {}), **{t["name"]: {finder.norm_link(r[t["rows"][0].index(finder.LINK_HEADER)]) for r in t["rows"][1:]}
                                                       for t in data if t["key"] in LINK_KEYS}}
            self.rows.update({t["name"]: filled(t) for t in data if t["key"] not in LINK_KEYS})
            self.lag_left = self.lag
            if not self.lag:
                self.tabs.update(self.pending)
                self.pending = None
        return answer

    def read(self, sheet_id):
        self.reads += 1
        if self.read_error:
            raise self.read_error
        if self.pending is not None and self.lag_left <= 0:
            self.tabs.update(self.pending)
            self.pending = None
        elif self.pending is not None:
            self.lag_left -= 1
        return {name: set(links) for name, links in self.tabs.items()}

    def read_sheet(self, sheet_id):
        links = self.read(sheet_id)
        return links, dict(self.rows)


def filled(body):
    """How many rows of a tab's body hold some text: what the Sheet's export shows of them."""
    return sum(1 for row in body["rows"] if any(str(cell).strip() for cell in row))


def body_of(call, key):
    return next(t for t in call["sheets"] if t["key"] == key)


def status_of(call):
    return {row[0]: row[1] for row in body_of(call, "sync")["rows"][1:]}


class SyncCase(unittest.TestCase):
    """A sync cycle against a database in a temp folder, a fake Sheet, and mocked lists, process list and sleep."""

    def setUp(self):
        finder.WARNED_COLUMNS.clear()
        self.addCleanup(finder.WARNED_COLUMNS.clear)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.before = NOW - timedelta(hours=1)
        make_db(self.folder / "finder.db", (self.before, "A", {}), (self.before, "B", {"old": True}))
        self.sheet, self.running, self.sleep = FakeSheet(), False, mock.Mock()
        self.lists = {"keywords": ["lofi"], "blacklist": [], "ta": [], "white": [], "channels": []}
        for name, patch in (("SHEETS_URL", "https://x.invalid/exec"), ("SHEETS_TOKEN", "T"), ("SHEET_ID", "SID"),
                            ("sheets_call", mock.Mock(side_effect=self.sheet.call)),
                            ("read_sheet_links", mock.Mock(side_effect=self.sheet.read)),
                            ("read_sheet", mock.Mock(side_effect=self.sheet.read_sheet)),
                            ("load_lists", mock.Mock(side_effect=lambda folder: self.lists)),
                            ("finder_running", mock.Mock(side_effect=lambda: self.running))):
            patcher = mock.patch.object(finder, name, patch)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(finder.time, "sleep", self.sleep)
        patcher.start()
        self.addCleanup(patcher.stop)

    def cycle(self, minutes=0):
        return finder.sync_cycle(self.folder, NOW + timedelta(minutes=minutes))

    def zone(self, name):
        """Run the rest of the test with the machine in the time zone `name`."""
        old = os.environ.get("TZ")
        self.addCleanup(lambda: (os.environ.pop("TZ", None) if old is None else os.environ.update(TZ=old), time.tzset()))
        os.environ["TZ"] = name
        time.tzset()

    def state(self):
        return json.loads((self.folder / "sync" / "state.json").read_text(encoding="utf-8"))

    def alarm_file(self):
        path = self.folder / "SYNC_ALARM"
        return path.read_text(encoding="utf-8").removesuffix("\n") if path.exists() else None

    def data_pushes(self):
        """The calls that write a data tab (one tab each)."""
        return [c for c in self.sheet.calls if any(t["mode"] == "replace" and t["key"] != "sync" for t in c["sheets"])]

    def written(self, since=0):
        """The keys of the data tabs the calls from number `since` on wrote, in call order."""
        return [t["key"] for c in self.sheet.calls[since:] for t in c["sheets"] if t["mode"] == "replace" and t["key"] != "sync"]

    def status_calls(self):
        return [c for c in self.sheet.calls if all(t["mode"] == "keep" or t["key"] == "sync" for t in c["sheets"])]

    def add_channels(self, *letters, **kwargs):
        make_db(self.folder / "finder.db", *((NOW - timedelta(minutes=30), letter, kwargs) for letter in letters))

    def add_phrase(self, keyword, found=5):
        """A phrase visit in the database: «Фразы» changes."""
        with closing(sqlite3.connect(self.folder / "finder.db")) as con, con:
            con.execute("INSERT OR REPLACE INTO funnel (run_at, keyword, found, blacklisted, ta, live_or_bad, too_short, qualified,"
                        " channels, anomalies, cut) VALUES (?, ?, ?, 0, 0, 0, 0, ?, 3, 1, 0)",
                        (finder.stamp(self.before), keyword, found, found))

    def real_read(self):
        """Put the real reads of the Sheet back, over the fake Sheet's xlsx export (its script answers no `read`)."""
        for patcher in (mock.patch.object(finder, "read_sheet_links", REAL_READ), mock.patch.object(finder, "read_sheet", REAL_SHEET),
                        mock.patch.object(finder, "script_tabs", return_value=(None, "в .env нет скрипта")),
                        mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout: io.BytesIO(self.sheet.export()))):
            patcher.start()
            self.addCleanup(patcher.stop)


class SyncOkTest(SyncCase):
    def test_the_first_cycle_pushes_the_full_table_then_the_status_and_is_ok(self):
        with self.assertLogs("finder", level="INFO") as logs:
            self.assertTrue(self.cycle())
        said = [r.getMessage() for r in logs.records if r.levelno == logging.INFO]
        self.assertEqual(len(said), 1, said)  # one INFO line for a cycle that pushed
        self.assertTrue(said[0].startswith("Синхронизация: "), said)
        self.assertEqual(self.written(), DATA_TABS)  # one call a tab, then the status call
        self.assertEqual(len(self.sheet.calls), len(DATA_TABS) + 1)
        self.assertEqual(len(self.status_calls()), 1)
        self.assertEqual(self.sheet.calls[0]["sheets"][0]["key"], "small")  # the first tab of the Sheet is the first one written
        self.assertEqual(self.sheet.tabs[ALL], {url("A").casefold(), url("B").casefold()})
        self.assertEqual(self.sheet.tabs["Аномалии 1"], {url("A").casefold()})
        self.assertEqual(self.sheet.tabs["Аномалии 3"], {url("B").casefold()})
        state = self.state()
        self.assertEqual((state["state"], state["message"]), ("OK", ""))
        self.assertEqual((state["channels_in_db"], state["channels_in_sheet"], state["channels_in_tabs"], state["banned"]),
                         (2, 2, 2, 0))
        self.assertNotIn("hidden_by_rules", state)
        self.assertEqual(sorted(state["tab_hashes"]), sorted(DATA_TABS))
        self.assertEqual(state["dirty"], {})
        self.assertNotIn("payload_hash", state)
        self.assertEqual(state["last_ok_push_at"], NOW.isoformat(timespec="seconds"))
        self.assertIsNone(self.alarm_file())

    def test_a_database_from_before_the_small_tables_syncs_with_the_header_only_small_tab(self):
        with closing(sqlite3.connect(self.folder / "finder.db")) as con, con:
            for table in ("small", "small_videos", "small_finds", "small_out"):
                con.execute("DROP TABLE " + table)
        self.assertTrue(self.cycle())  # prepare makes the tables in the copy; no lost-history alarm, the run's database is not touched
        self.assertEqual(self.written(), DATA_TABS)
        small = body_of(self.sheet.calls[0], "small")
        self.assertEqual(small["rows"], [finder.SMALL_HEAD])
        self.assertIsNone(self.alarm_file())
        with closing(sqlite3.connect(self.folder / "finder.db")) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM sqlite_master WHERE name = 'small'").fetchone()[0], 0)

    def test_the_status_tab_is_written_by_the_last_call_alone_with_every_other_tab_kept(self):
        self.cycle()
        *pushes, status = self.sheet.calls
        self.assertTrue(all(t["key"] != "sync" for call in pushes for t in call["sheets"]))  # it rides with no data tab
        sync = body_of(status, "sync")
        self.assertEqual((sync["name"], sync["mode"], sync["rows"][0], sync["formats"], sync["widths"]),
                         ("Синхронизация", "replace", ["Что", "Значение"], ["@", "@"], finder.SYNC_WIDTHS))
        self.assertEqual([r[0] for r in sync["rows"][1:]],
                         ["Состояние", "Проверено", "Последняя удачная выгрузка", "Каналов в базе", "Каналов в таблице",
                          "Из них на вкладках «Аномалии 1–4»", "В чёрном списке каналов (не показаны)",
                          "Отсеяны правилами: шортсы, «*», накрутка (не показаны)", SMALL_WATCHED, SMALL_NEW, "Прогон",
                          "Следующая отметка не позже"])
        self.assertEqual(len(sync["notes"]), 2)
        self.assertTrue(all(len(r) == 2 for r in sync["rows"]))
        self.assertEqual([(t["key"], t["name"], t["mode"]) for t in status["sheets"][:-1]],
                         [(key, name, "keep") for key, name in finder.SHEET_TABS])
        self.assertTrue(all(set(t) == {"key", "name", "mode"} for t in status["sheets"][:-1]))  # nothing else is rewritten
        self.assertEqual(status["sheets"][-1]["key"], "sync")
        self.assertEqual(status_of(status)["Состояние"], "OK")  # said after the check, not before it
        self.assertEqual(status_of(status)["Каналов в базе"], "2")

    def test_the_tab_names_the_sync_knows_are_those_the_data_push_makes(self):
        make_db(self.folder / "other.db", (NOW, "A", {}))
        bodies = finder.sheet_bodies(finder.build_sheets(self.folder / "other.db", now=NOW))
        self.assertEqual([(b["key"], b["name"]) for b in bodies], list(finder.SHEET_TABS))

    def test_the_status_times_are_local_with_their_offset_and_the_run_and_the_deadline_are_told(self):
        self.zone("Asia/Ho_Chi_Minh")
        self.running = True
        self.cycle()
        status = status_of(self.sheet.calls[-1])
        self.assertEqual(status["Проверено"], "2026-10-14 10:00 +0700")  # 03:00 UTC
        self.assertEqual(status["Последняя удачная выгрузка"], "2026-10-14 10:00 +0700")
        self.assertEqual(status["Прогон"], "идёт")
        self.assertEqual(status["Следующая отметка не позже"], "2026-10-14 10:45 +0700")  # running: 45 minutes on
        self.running = False
        self.cycle(minutes=31)  # the heartbeat push again
        status = status_of(self.sheet.calls[-1])
        self.assertEqual(status["Прогон"], "не идёт")
        self.assertEqual(status["Следующая отметка не позже"], "2026-10-14 18:01 +0700")  # 08:01 UTC + 3 h = 11:01 UTC = 18:01 local

    def test_the_status_times_say_their_offset_so_that_no_reader_has_to_know_the_zone_of_the_sync(self):
        for n, (zone, offset, deadline) in enumerate((("UTC", "+0000", "11:01"), ("Europe/Moscow", "+0300", "14:01"),
                                                      ("America/Los_Angeles", "-0700", "04:01"))):
            with self.subTest(zone=zone):
                self.zone(zone)
                self.running = False
                self.cycle(minutes=31 * n)  # a fresh heartbeat each time
                status = status_of(self.sheet.calls[-1])
                self.assertEqual(status["Следующая отметка не позже"], "2026-10-14 %s %s" % (deadline, offset))
                self.assertTrue(status["Проверено"].endswith(" " + offset), status["Проверено"])

    def test_the_cycle_clock_is_utc_whatever_zone_the_machine_is_in(self):
        """The run stores its time in UTC and the suggestions compare it as text: a clock in the local zone moves the
        14-day window and the end of it by the offset."""
        self.zone("Asia/Ho_Chi_Minh")
        seen = []
        with mock.patch.object(finder, "sync_check", lambda folder, now, old, new: seen.append(now)):
            finder.sync_cycle(self.folder)
        self.assertEqual(seen[0].utcoffset(), timedelta(0))
        with mock.patch.object(finder, "suggest_sheet_of", wraps=finder.suggest_sheet_of) as suggest:
            finder.build_sheets(self.folder / "finder.db")  # no `now`: the default
        self.assertEqual(suggest.call_args.args[1].utcoffset(), timedelta(0))

    def test_nothing_is_sent_while_nothing_changes_and_the_heartbeat_is_a_status_call_every_30_minutes(self):
        self.cycle()
        done = len(self.sheet.calls)
        with self.assertNoLogs("finder", level="INFO"):
            self.assertTrue(self.cycle(minutes=2))
            self.assertTrue(self.cycle(minutes=29))
        self.assertEqual(len(self.sheet.calls), done)  # not even a status call: the state did not change
        with self.assertNoLogs("finder", level="INFO"):
            self.assertTrue(self.cycle(minutes=30))
        self.assertEqual(len(self.data_pushes()), len(DATA_TABS))  # the data is not written again
        self.assertEqual(len(self.status_calls()), 2)

    def test_the_status_tab_is_written_again_when_the_run_starts_and_when_it_ends(self):
        """It promises a sign of life within 45 minutes while a run is on and, after it, the next day's: a promise that
        is not renewed when the run ends expires on the Mac as 'the cloud went quiet' if the sync dies before the heartbeat."""
        self.zone("Asia/Ho_Chi_Minh")
        self.running = True
        self.cycle()
        written = len(self.status_calls())
        self.assertTrue(self.cycle(minutes=2))  # nothing changed, the run goes on
        self.assertEqual(len(self.status_calls()), written)
        self.running = False
        self.assertTrue(self.cycle(minutes=4))  # the run ended, no data changed, the heartbeat is far off
        self.assertEqual(len(self.status_calls()), written + 1)
        self.assertEqual(len(self.data_pushes()), len(DATA_TABS))  # a status call, no data push
        status = status_of(self.sheet.calls[-1])
        self.assertEqual((status["Прогон"], status["Следующая отметка не позже"]), ("не идёт", "2026-10-14 18:01 +0700"))
        self.assertTrue(self.cycle(minutes=6))
        self.assertEqual(len(self.status_calls()), written + 1)  # still not running: nothing to say
        self.running = True
        self.assertTrue(self.cycle(minutes=8))  # a run starts: the tab says so, with the short promise
        self.assertEqual(len(self.status_calls()), written + 2)
        status = status_of(self.sheet.calls[-1])
        self.assertEqual((status["Прогон"], status["Следующая отметка не позже"]), ("идёт", "2026-10-14 10:53 +0700"))

    def test_a_new_channel_in_the_database_is_pushed_at_once(self):
        self.cycle()
        self.add_channels("C")
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(self.written(since), ["all", "anomalies_1", "anomalies_2"])  # a young channel: all channels and those two tabs, no other
        self.assertIn(url("C").casefold(), self.sheet.tabs[ALL])
        self.assertIn(url("C").casefold(), self.sheet.tabs["Аномалии 1"])
        self.assertEqual(self.state()["channels_in_db"], 3)

    def test_the_run_folder_database_is_only_read_and_no_workbook_is_written(self):
        db = self.folder / "finder.db"
        digest = hashlib.sha256(db.read_bytes()).hexdigest()
        self.cycle()
        self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), digest)
        self.assertFalse((self.folder / finder.TABLE).exists())
        self.assertTrue((self.folder / "sync" / "finder.db").exists())  # the copy the build used

    def test_an_old_layout_database_is_given_its_columns_on_the_copy_only(self):
        db = self.folder / "old.db"
        with closing(sqlite3.connect(db)) as con, con:
            con.executescript("CREATE TABLE runs (run_at TEXT PRIMARY KEY, complete INTEGER NOT NULL);"
                              "CREATE TABLE snapshots (run_at TEXT NOT NULL, channel_id TEXT NOT NULL, url TEXT NOT NULL,"
                              " subs INTEGER NOT NULL, first_video_at TEXT NOT NULL, top_views INTEGER, top_title TEXT,"
                              " top_published_at TEXT, source TEXT, white TEXT, PRIMARY KEY (run_at, channel_id));")
            con.execute("INSERT INTO runs VALUES (?, 1)", (finder.stamp(self.before),))
            con.execute("INSERT INTO snapshots VALUES (?, ?, ?, 1500, ?, 1500, 't', ?, 'поиск', NULL)",  # as many top views as subscribers: no "*"
                        (finder.stamp(self.before), cid("A"), url("A"), finder.stamp(self.before), finder.stamp(self.before)))
        (self.folder / "finder.db").unlink()
        db.rename(self.folder / "finder.db")
        digest = hashlib.sha256((self.folder / "finder.db").read_bytes()).hexdigest()
        self.assertTrue(self.cycle())  # a row of before v4 fits no anomaly tab: it is on «Все каналы», not an error
        self.assertEqual(hashlib.sha256((self.folder / "finder.db").read_bytes()).hexdigest(), digest)
        state = self.state()
        self.assertEqual((state["channels_in_db"], state["channels_in_sheet"], state["channels_in_tabs"]), (1, 1, 0))
        self.assertEqual(self.sheet.tabs[ALL], {url("A").casefold()})

    def test_a_channel_that_fits_no_anomaly_tab_is_on_all_channels_and_the_banned_one_is_nowhere(self):
        self.add_channels("H", videos=None)  # a row of before v4: no anomaly tab
        self.add_channels("M", videos=400)   # too many videos for any tab
        self.add_channels("X")
        self.lists["channels"] = [cid("X")]
        self.assertTrue(self.cycle())
        self.assertEqual(self.sheet.tabs[ALL], {url(letter).casefold() for letter in "ABHM"})
        self.assertEqual(set().union(*(links for name, links in self.sheet.tabs.items() if name != ALL)),
                         {url("A").casefold(), url("B").casefold()})
        self.assertNotIn(url("X").casefold(), set().union(*self.sheet.tabs.values()))

    def test_the_status_counts_the_channels_in_the_base_the_table_the_tabs_and_the_black_list(self):
        self.add_channels("H", videos=None)
        self.add_channels("M", videos=400)
        self.add_channels("X")
        self.lists["channels"] = [cid("X")]
        self.assertTrue(self.cycle())
        state = self.state()
        self.assertEqual((state["channels_in_db"], state["channels_in_sheet"], state["channels_in_tabs"], state["banned"]),
                         (5, 4, 2, 1))
        self.assertNotIn("hidden_by_rules", state)
        status = status_of(self.sheet.calls[-1])
        self.assertEqual((status["Каналов в базе"], status["Каналов в таблице"], status["Из них на вкладках «Аномалии 1–4»"],
                          status["В чёрном списке каналов (не показаны)"]), ("5", "4", "2", "1"))
        self.assertNotIn("Каналов на вкладках", status)
        self.assertNotIn("Не показаны правилами вкладок", status)

    def test_the_status_counts_the_channels_the_owners_rules_leave_out(self):
        self.add_channels("M", shorts=99)                            # more Shorts than long videos
        self.add_channels("S", old=True, subs=5000, top=10)          # old with the "*"
        self.add_channels("Y", subs=5000, top=10)                    # young with the "*" (out since 2026-10-26)
        self.add_channels("V", subs=5000, views=49_999, bot="")      # under 10 views a subscriber (out since 2026-10-26)
        self.add_channels("X", old=True, subs=5000, top=10)          # and on the black list too: counted there only
        self.lists["channels"] = [cid("X")]
        self.assertTrue(self.cycle())
        state = self.state()
        self.assertEqual((state["channels_in_db"], state["channels_in_sheet"], state["banned"], state["left_out"]),
                         (7, 2, 1, 4))
        status = status_of(self.sheet.calls[-1])
        self.assertEqual(status["Отсеяны правилами: шортсы, «*», накрутка (не показаны)"], "4")
        self.assertEqual(self.sheet.tabs[ALL], {url("A").casefold(), url("B").casefold()})

    def test_the_status_counts_the_bot_channels_with_the_rules_the_same_set_as_the_tabs_leave_out(self):
        self.add_channels("M", bot="купленные просмотры")                       # flagged by a run
        make_db(self.folder / "finder.db", (NOW - timedelta(days=3), "S", {"subs": 1000, "views": 50_000}))
        self.add_channels("S", subs=1060, views=51_000)                         # 60 subscribers on 1000 views in 3 days
        self.assertTrue(self.cycle())
        state = self.state()
        self.assertEqual((state["channels_in_db"], state["channels_in_sheet"], state["left_out"]), (4, 2, 2))
        self.assertEqual(status_of(self.sheet.calls[-1])["Отсеяны правилами: шортсы, «*», накрутка (не показаны)"], "2")
        self.assertEqual(self.sheet.tabs[ALL], {url("A").casefold(), url("B").casefold()})

    def test_the_status_counts_a_channel_that_only_the_batch_rule_hides_the_same_as_the_tabs(self):
        make_db(self.folder / "finder.db", (NOW - timedelta(days=3), "S", {"subs": 1000, "views": 50_000, "bot": ""}))
        self.add_channels("S", subs=1060, views=51_000, bot="")  # judged clean by every rule that reads the uploads: 60 subscribers on 1000 views
        self.assertTrue(self.cycle())
        state = self.state()
        self.assertEqual((state["channels_in_db"], state["channels_in_sheet"], state["left_out"]), (3, 2, 1))

    def add_small(self, at, *letters):
        """One `small` row per channel in the run `at` (a measure of a channel under 1000 subscribers)."""
        with closing(sqlite3.connect(self.folder / "finder.db")) as con, con:
            for letter in letters:
                con.execute("INSERT INTO small (run_at, channel_id, url, subs, created) VALUES (?, ?, ?, 500, ?)",
                            (finder.stamp(at), cid("s" + letter), url("s" + letter), finder.stamp(at - timedelta(days=5))))

    def test_the_status_counts_the_small_channels_of_the_newest_run_and_those_seen_first_there(self):
        self.add_small(NOW - timedelta(days=2), "9")                       # measured once, not since: watched no more, not new
        self.add_small(NOW - timedelta(days=1), "1", "2", "5")             # 5 is not measured again either
        self.add_small(NOW - timedelta(minutes=30), "1", "2", "3")         # the newest run: 3 channels, 1 and 2 seen before, 3 new
        self.assertTrue(self.cycle())
        state = self.state()
        self.assertEqual((state["small_watched"], state["small_new"]), (3, 1))
        status = status_of(self.sheet.calls[-1])
        self.assertEqual((status[SMALL_WATCHED], status[SMALL_NEW]), ("3", "1"))

    def test_the_status_counts_no_small_channels_of_a_database_that_has_none(self):
        self.assertTrue(self.cycle())
        self.assertEqual((self.state()["small_watched"], self.state()["small_new"]), (0, 0))
        status = status_of(self.sheet.calls[-1])
        self.assertEqual((status[SMALL_WATCHED], status[SMALL_NEW]), ("0", "0"))

    def test_a_flag_does_not_expire_with_the_clock_of_the_cycle(self):
        self.add_channels("M", bot="купленные просмотры")  # the run that flagged it is the newest one
        self.assertTrue(self.cycle(minutes=61 * 24 * 60))  # the cycle runs 61 days later, the finder has not run since
        state = self.state()
        self.assertEqual((state["channels_in_db"], state["channels_in_sheet"], state["left_out"]), (3, 2, 1))

    def test_the_status_counts_a_never_judged_channel_by_the_old_rule_the_same_as_the_tabs(self):
        self.add_channels("M", subs=5000, views=50_000)               # bot NULL: 10 views a subscriber, out by the stopgap
        self.add_channels("C", subs=5000, views=50_000, bot="")       # judged clean: stays
        self.assertTrue(self.cycle())
        state = self.state()
        self.assertEqual((state["channels_in_db"], state["channels_in_sheet"], state["left_out"]), (4, 3, 1))
        self.assertEqual(self.sheet.tabs[ALL], {url(letter).casefold() for letter in "ABC"})

    def test_the_count_of_the_rules_is_taken_from_the_latest_snapshots_not_by_subtraction(self):
        """H's black-listed handle is of an older snapshot: H is on the Sheet, the black list count still takes it."""
        make_db(self.folder / "finder.db", (NOW - timedelta(days=5), "H", {"link": "https://www.youtube.com/@oldhandle"}))
        self.add_channels("H", link="https://www.youtube.com/@newhandle")
        self.add_channels("M", shorts=99)
        self.lists["channels"] = ["@oldhandle"]
        self.assertTrue(self.cycle())
        state = self.state()
        self.assertIn("https://www.youtube.com/@newhandle", self.sheet.tabs[ALL])
        self.assertEqual((state["channels_in_db"], state["channels_in_sheet"], state["left_out"]), (4, 3, 1))

    def test_a_channel_tab_that_holds_a_channel_the_table_hides_is_written_again_without_an_alarm(self):
        """The push of a run on older code puts the hidden channels back: the next cycle takes them out again."""
        self.add_channels("S", old=True, subs=5000, top=10)
        self.assertTrue(self.cycle())
        stray = url("S").casefold()
        for name in (ALL, "Аномалии 3", "Аномалии 4"):
            self.sheet.tabs[name].add(stray)
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))  # it sees them: OK, the tabs are marked
        self.assertTrue(self.cycle(minutes=4))  # and written again
        self.assertEqual(sorted(set(self.written(since))), ["all", "anomalies_3", "anomalies_4"])
        self.assertNotIn(stray, set().union(*self.sheet.tabs.values()))
        self.assertTrue(self.cycle(minutes=6))
        self.assertEqual(self.state()["dirty"], {})

    def test_the_state_names_the_code_of_a_sync_that_follows_the_branch_and_none_otherwise(self):
        with mock.patch.object(finder, "SYNC_CODE", "a273582"):
            self.cycle()
        self.assertEqual(self.state()["code"], "a273582")
        self.cycle(minutes=2)  # the same folder, a sync that does not follow the branch
        self.assertNotIn("code", self.state())

    def test_an_old_state_file_loses_the_field_the_new_ones_replace(self):
        self.cycle()
        state = self.state()
        state["hidden_by_rules"] = 3
        (self.folder / "sync" / "state.json").write_text(json.dumps(state), encoding="utf-8")
        self.cycle(minutes=2)
        self.assertNotIn("hidden_by_rules", self.state())

    def test_a_channel_on_all_channels_only_is_pushed_and_checked_there(self):
        """A found channel that no anomaly tab takes (400 videos) used to be outside every check."""
        self.cycle()
        self.add_channels("M", videos=400)
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(self.written(since), ["all"])  # no anomaly tab changed
        self.assertIn(url("M").casefold(), self.sheet.tabs[ALL])

    def test_the_lists_the_black_list_of_ta_and_the_auto_keys_reach_the_build(self):
        with closing(sqlite3.connect(self.folder / "finder.db")) as con, con:
            con.execute("INSERT INTO auto_keys VALUES ('banjo', ?, 3, 4.0, 20000)", (finder.stamp(NOW),))
        self.lists.update(keywords=["lofi"], blacklist=["spam"], ta=["Индия"], white=[("США", finder.parse_ta([]))])
        with mock.patch.object(finder, "build_sheets", wraps=finder.build_sheets) as build:
            self.assertTrue(self.cycle())
        args, kwargs = build.call_args
        self.assertEqual(args[0], self.folder / "sync" / "finder.db")
        self.assertEqual(args[1], ["США"])
        self.assertEqual(kwargs["phrases"], ["lofi", "banjo"])
        self.assertEqual(kwargs["banned"], [])
        self.assertTrue(kwargs["blocked"]("a spam term") and not kwargs["blocked"]("a fine term"))


class SyncAlarmTest(SyncCase):
    def test_a_first_unreadable_cycle_is_no_alarm_and_pushes_nothing(self):
        """2026-10-16: one lost answer of the script put «ТРЕВОГА: таблица не читается» in the Sheet for ten minutes and the
        Mac told the owner; the next cycle read it fine. One bad cycle is retried, as a write that got no answer is."""
        self.assertTrue(self.cycle())  # an OK sync
        calls = len(self.sheet.calls)
        self.sheet.read_error = finder.SyncAlarm("таблица не читается: через скрипт: URLError: timed out")
        with self.assertLogs("finder", level="WARNING") as logs:
            self.assertFalse(self.cycle(minutes=2))  # not verified, so not True; but no alarm
        self.assertEqual([r.levelno for r in logs.records], [logging.WARNING])
        self.assertIn("timed out", logs.records[0].getMessage())
        self.assertEqual(len(self.sheet.calls), calls)  # fail closed: no push, and the status tab keeps its OK
        self.assertIsNone(self.alarm_file())
        self.assertEqual((self.state()["state"], self.state()["read_failures"]), ("OK", 1))
        self.sheet.read_error = None
        self.assertTrue(self.cycle(minutes=4))
        self.assertEqual(self.state()["read_failures"], 0)

    def test_two_failures_that_are_not_in_a_row_are_no_alarm(self):
        """Cycle 1 cannot read; cycle 2 reads and writes, then its check read fails: one failure a cycle, never two reads in a row."""
        steps = iter([finder.SyncAlarm("таблица не читается: a"), None, finder.SyncAlarm("таблица не читается: b")])

        def read(sheet_id):
            step = next(steps, None)
            if step is not None:
                raise step
            return self.sheet.read_sheet(sheet_id)

        finder.read_sheet.side_effect = read
        with self.assertLogs("finder", level="WARNING") as logs:
            self.assertFalse(self.cycle())
            self.assertFalse(self.cycle(minutes=2))
        self.assertNotIn(logging.ERROR, [r.levelno for r in logs.records])
        self.assertNotEqual(self.state()["state"], "ALARM")
        self.assertEqual(self.state()["read_failures"], 1)

    def test_a_sheet_that_cannot_be_read_two_cycles_in_a_row_stops_the_push_and_raises_the_alarm(self):
        self.sheet.read_error = finder.SyncAlarm("таблица не читается: Аномалии 1 (URLError)")
        with self.assertLogs("finder", level="WARNING"):
            self.assertFalse(self.cycle())
        self.assertEqual(self.state()["state"], "STARTING")  # a first cycle that could not read has no verdict yet
        with self.assertLogs("finder", level="ERROR") as logs:
            self.assertFalse(self.cycle(minutes=2))
        self.assertEqual(self.data_pushes(), [])  # fail closed
        self.assertEqual([r.getMessage() for r in logs.records],
                         ["СИНХРОНИЗАЦИЯ НАРУШЕНА: таблица не читается: Аномалии 1 (URLError)"])
        self.assertEqual(self.alarm_file(), "таблица не читается: Аномалии 1 (URLError)")
        self.assertEqual(self.state()["state"], "ALARM")
        self.assertEqual(status_of(self.status_calls()[-1])["Состояние"], "ТРЕВОГА: таблица не читается: Аномалии 1 (URLError)")
        self.assertEqual(self.state()["channels_in_db"], 2)  # what the cycle learned before it failed is kept

    def test_the_alarm_file_goes_away_when_the_sync_is_ok_again_and_the_alarm_is_logged_every_cycle(self):
        self.sheet.read_error = finder.SyncAlarm("таблица не читается: x")
        with self.assertLogs("finder", level="WARNING") as logs:
            self.cycle()
            self.cycle(minutes=2)
            self.cycle(minutes=4)
        said = [r.levelno for r in logs.records if not r.getMessage().startswith("Новая колонка")]  # that one is said once a process
        self.assertEqual(said, [logging.WARNING, logging.ERROR, logging.ERROR])
        self.assertEqual(len(self.status_calls()), 1)  # the same message is written to the Sheet once
        self.sheet.read_error = None
        self.assertTrue(self.cycle(minutes=6))
        self.assertIsNone(self.alarm_file())
        self.assertEqual(self.state()["state"], "OK")
        self.assertEqual(status_of(self.status_calls()[-1])["Состояние"], "OK")

    def test_a_database_that_lost_history_never_wipes_the_sheet(self):
        self.sheet.tabs["Аномалии 1"] = {url("A").casefold(), url("Z").casefold(), url("Y").casefold()}
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle())
        self.assertEqual(self.data_pushes(), [])
        message = self.alarm_file()
        self.assertTrue(message.startswith("в базе нет 2 каналов, которые уже есть в таблице ("), message)
        self.assertTrue(message.endswith("): база потеряла историю, нужна починка"), message)
        self.assertIn(url("Z").casefold(), message)

    def test_the_guard_reads_all_channels_too(self):
        self.sheet.tabs[ALL] = {url("A").casefold(), url("Z").casefold()}  # only «Все каналы» holds Z, and the database has not heard of it
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle())
        self.assertEqual(self.data_pushes(), [])
        message = self.alarm_file()
        self.assertTrue(message.startswith("в базе нет 1 каналов, которые уже есть в таблице ("), message)
        self.assertIn(url("Z").casefold(), message)

    def test_a_channel_missing_from_all_channels_is_the_alarm_and_the_tab_is_rewritten_alone_next_cycle(self):
        self.cycle()
        self.sheet.tabs[ALL] = {url("A").casefold()}  # somebody deleted the row of B
        since = len(self.sheet.calls)
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle(minutes=2))
        self.assertEqual(self.written(since), [])  # found out: the alarm first, the repair is next cycle's
        self.assertEqual(self.alarm_file(), "найдено, но нет в таблице: 1 каналов: " + url("B").casefold())
        self.assertEqual(self.state()["dirty"], {"all": 1})
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=4))
        self.assertEqual(self.written(since), ["all"])  # that tab, no other
        self.assertIsNone(self.alarm_file())
        self.assertEqual(self.state()["dirty"], {})
        self.assertEqual(self.sheet.tabs[ALL], {url("A").casefold(), url("B").casefold()})

    def test_a_channel_that_only_all_channels_would_hold_is_an_alarm_when_the_sheet_never_shows_it(self):
        self.sheet.lands = False
        self.add_channels("M", videos=400)  # on no anomaly tab
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle())
        message = self.alarm_file()
        self.assertTrue(message.startswith("найдено, но нет в таблице: 3 каналов: "), message)
        self.assertIn(url("M").casefold(), message)
        self.assertEqual(self.state()["dirty"], {"all": 1, **{key: 1 for key, *_ in finder.ANOMALY_TABS}})

    def test_without_approved_columns_for_all_channels_the_main_check_is_an_alarm_not_blind(self):
        config = {key: value for key, value in finder.approved_tabs().items() if key != "all"}
        with mock.patch.object(finder, "approved_tabs", return_value=config), self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle())
        self.assertEqual(self.data_pushes(), [])
        self.assertTrue(self.alarm_file().startswith("в выгрузке нет вкладки «Все каналы»"), self.alarm_file())

    def test_a_banned_link_that_the_database_does_not_know_is_no_lost_history(self):
        self.sheet.tabs["Аномалии 1"] = {url("Z").casefold(), "https://www.youtube.com/@gone"}
        self.lists["channels"] = [cid("Z"), "https://www.youtube.com/@Gone/videos"]
        self.assertTrue(self.cycle())
        self.assertEqual(self.written(), DATA_TABS)

    def test_an_empty_database_is_an_alarm_not_an_empty_push(self):
        with closing(sqlite3.connect(self.folder / "finder.db")) as con, con:
            con.execute("DELETE FROM snapshots")
            con.execute("DELETE FROM runs")
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle())
        self.assertEqual(self.data_pushes(), [])
        self.assertEqual(self.alarm_file(), "в базе нет ни одного канала: выгружать нечего (база пуста или потеряла историю)")

    def test_a_missing_database_is_an_alarm(self):
        (self.folder / "finder.db").unlink()
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle())
        self.assertTrue(self.alarm_file().startswith("нет базы "))

    def test_a_channel_that_does_not_reach_the_sheet_is_an_alarm_after_the_tries(self):
        self.sheet.lands = False
        self.add_channels(*"CDEFGHIJKLMN")
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle())
        self.assertEqual(self.sheet.reads, 1 + finder.SYNC_VERIFY_TRIES)  # the check before the push, then the tries
        self.assertEqual(self.sleep.call_args_list, [mock.call(15)] * (finder.SYNC_VERIFY_TRIES - 1))
        message = self.alarm_file()
        self.assertTrue(message.startswith("найдено, но нет в таблице: 14 каналов: "), message)
        listed = message.split(": ", 2)[2].split(", ")
        self.assertEqual(listed, sorted(listed))
        self.assertEqual(len(listed), 10)  # the first ten only
        self.assertEqual(len(self.status_calls()), 1)  # the verdict reaches the Sheet in the status call
        self.assertTrue(status_of(self.status_calls()[-1])["Состояние"].startswith("ТРЕВОГА: найдено, но нет в таблице"))

    def test_a_sheet_that_shows_the_push_late_is_not_an_alarm(self):
        self.sheet.lag = 1
        self.assertTrue(self.cycle())
        self.assertEqual(self.sleep.call_args_list, [mock.call(15)])

    def test_a_tab_the_owner_renamed_is_no_permanent_false_alarm(self):
        self.real_read()
        self.sheet.renamed = {"Аномалии 4": "Старые каналы"}  # the Apps Script finds its tabs by key and allows it
        self.assertTrue(self.cycle())
        self.assertEqual(self.sheet.tabs["Аномалии 4"], {url("B").casefold()})  # the push landed on the renamed tab
        for minutes in (2, 4, 31):
            with self.subTest(minutes=minutes):
                self.assertTrue(self.cycle(minutes=minutes))
        self.assertIsNone(self.alarm_file())
        self.assertEqual(self.sleep.call_args_list, [])  # and the verify never had to wait for a channel it could not see

    def test_a_channel_only_a_renamed_tab_holds_is_not_wiped_by_a_database_that_lacks_it(self):
        self.real_read()
        self.sheet.renamed = {"Аномалии 4": "Старые каналы"}
        self.sheet.tabs["Аномалии 4"] = {url("Z").casefold()}  # old, 100 long videos: on tab 4 and nowhere else
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle())
        self.assertEqual(self.data_pushes(), [])
        self.assertTrue(self.alarm_file().startswith("в базе нет 1 каналов, которые уже есть в таблице ("), self.alarm_file())
        self.assertEqual(self.sheet.tabs["Аномалии 4"], {url("Z").casefold()})

    def test_a_status_the_sheet_did_not_take_is_sent_again_next_cycle(self):
        for refusal in (None, "forbidden"):
            with self.subTest(refusal=refusal):
                self.sheet.status_answer = refusal
                self.assertTrue(self.cycle())  # the data is in the Sheet: no alarm for a status that did not land
                self.assertIsNone(self.state().get("status_sent"))
        self.sheet.status_answer = "ok 1"
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(len(self.status_calls()), 3)
        self.assertEqual(self.state()["status_sent"], ["OK", "", False])
        self.assertTrue(self.cycle(minutes=3))
        self.assertEqual(len(self.status_calls()), 3)  # taken: not sent again

    def test_an_exception_in_a_cycle_is_an_alarm_with_the_traceback_not_a_crash(self):
        with mock.patch.object(finder, "build_sheets", side_effect=RuntimeError("boom")), \
                self.assertLogs("finder", level="ERROR") as logs:
            self.assertFalse(self.cycle())
        self.assertEqual(self.data_pushes(), [])
        self.assertEqual(self.alarm_file(), "сбой синхронизации: RuntimeError, подробности в sync.log")
        self.assertTrue(any(r.exc_info and "boom" in str(r.exc_info[1]) for r in logs.records))
        self.assertEqual(self.state()["state"], "ALARM")
        self.assertTrue(self.cycle(minutes=2))  # and the next cycle is a fresh start
        self.assertIsNone(self.alarm_file())

    def test_a_state_file_that_is_not_json_is_a_fresh_start(self):
        (self.folder / "sync").mkdir()
        (self.folder / "sync" / "state.json").write_text("{not json", encoding="utf-8")
        self.assertTrue(self.cycle())


class SyncLightPushTest(SyncCase):
    """T7: a call writes one tab, a tab is written only when it changed, the heartbeat writes no data, and a slow script
    is no alarm by itself (the Apps Script kills a run at 6 minutes, in the middle of a tab)."""

    TABS = [key for key, _ in finder.SHEET_TABS]
    DATA = DATA_TABS

    def test_each_call_carries_one_data_tab_and_every_other_tab_as_keep_in_the_tab_order(self):
        self.cycle()
        *writes, status = self.sheet.calls
        self.assertEqual(self.written(), self.DATA)  # in tab order, the status tab last, "Списки" never
        self.assertEqual(len(writes), len(self.DATA))
        for call in writes:
            self.assertEqual([t["key"] for t in call["sheets"]], self.TABS)  # the body's order is the Sheet's order
            self.assertEqual(len([t for t in call["sheets"] if t["mode"] != "keep"]), 1)
            for t in call["sheets"]:
                if t["mode"] == "keep":  # only its place; «Списки» keeps its notes body
                    self.assertEqual(set(t), {"key", "name", "mode", "notes"} if t["key"] == "lists" else {"key", "name", "mode"})
            self.assertTrue(body_of(call, "lists")["notes"])
        self.assertEqual([t["key"] for t in status["sheets"]], self.TABS + ["sync"])
        self.assertEqual([t["mode"] for t in status["sheets"]], ["keep"] * len(self.TABS) + ["replace"])

    def test_only_the_tabs_that_changed_are_written_and_each_once(self):
        self.cycle()
        self.add_channels("C")  # a young channel: all channels and the first two tabs
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(self.written(since), ["all", "anomalies_1", "anomalies_2"])  # the others did not change: not sent
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=4))
        self.assertEqual(self.written(since), [])  # nothing changed since

    def test_a_hash_is_stored_only_for_a_write_the_script_answered_ok_to(self):
        self.cycle()
        before = self.state()["tab_hashes"]
        self.assertEqual(sorted(before), sorted(self.DATA))
        self.assertTrue(all(len(h) == 64 for h in before.values()))
        self.add_phrase("lofi")  # «Фразы» changes
        self.sheet.answers["phrases"] = "oops"
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))  # the first failure of a tab is no alarm
        self.assertEqual(self.written(since), ["phrases"])
        self.assertEqual(self.state()["tab_hashes"], before)  # no new hash: the answer was not ok
        self.sheet.answers.clear()
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=4))
        self.assertEqual(self.written(since), ["phrases"])  # once more, on its own
        after = self.state()["tab_hashes"]
        self.assertNotEqual(after["phrases"], before["phrases"])
        self.assertEqual({k: v for k, v in after.items() if k != "phrases"}, {k: v for k, v in before.items() if k != "phrases"})
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=6))
        self.assertEqual(self.written(since), [])

    def test_the_heartbeat_is_the_status_call_alone_and_writes_no_data_tab(self):
        self.cycle()
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=29))
        self.assertEqual(len(self.sheet.calls), since)
        self.assertTrue(self.cycle(minutes=31))
        beat, = self.sheet.calls[since:]
        self.assertEqual(self.written(since), [])
        self.assertEqual([t["key"] for t in beat["sheets"]], self.TABS + ["sync"])
        self.assertNotEqual(status_of(beat)["Проверено"], status_of(self.sheet.calls[since - 1])["Проверено"])  # it proves life
        self.assertEqual(self.state()["last_ok_push_at"], NOW.isoformat(timespec="seconds"))  # and is no push
        self.assertTrue(self.cycle(minutes=60))  # the next beat counts from this one
        self.assertEqual(len(self.sheet.calls), since + 1)
        self.assertTrue(self.cycle(minutes=62))
        self.assertEqual(len(self.sheet.calls), since + 2)
        self.assertEqual(self.written(since), [])

    def test_a_timeout_on_an_anomaly_tab_that_the_sheet_shows_anyway_is_no_alarm_but_the_tab_is_written_again(self):
        """Only the script's own "ok" proves a write. The links being in the Sheet proves less: a call that died before it
        cleared the tab, or after setValues but before its notes, leaves old or half a tab with the same links."""
        self.sheet.answers["anomalies_1"] = None  # the client gave up, the script may have finished
        self.sheet.lands_anyway = {"anomalies_1"}
        with self.assertNoLogs("finder", level="ERROR"):
            self.assertTrue(self.cycle())
        self.assertIsNone(self.alarm_file())
        self.assertNotIn("anomalies_1", self.state()["tab_hashes"])  # not counted as written
        self.assertEqual(self.state()["dirty"], {"anomalies_1": 1})
        self.sheet.answers.clear()
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(self.written(since), ["anomalies_1"])  # that tab alone, once more
        self.assertIn("anomalies_1", self.state()["tab_hashes"])
        self.assertEqual(self.state()["dirty"], {})
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=4))
        self.assertEqual(self.written(since), [])

    def test_a_timeout_on_another_tab_is_retried_next_cycle_and_the_second_failure_in_a_row_is_the_alarm(self):
        self.sheet.answers["help"] = None
        self.assertTrue(self.cycle())  # the first failure: no alarm, the tab stays to be written
        self.assertEqual(self.state()["dirty"], {"help": 1})
        self.assertNotIn("help", self.state()["tab_hashes"])
        message = "вкладка «Справка» не записывается: нет связи с Google-таблицей"
        since = len(self.sheet.calls)
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle(minutes=2))
        self.assertEqual(self.written(since), ["help"])  # only the tab that failed is tried again
        self.assertEqual(self.alarm_file(), message)
        self.assertEqual(status_of(self.status_calls()[-1])["Состояние"], "ТРЕВОГА: " + message)
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle(minutes=4))  # and again, and the alarm stays
        self.sheet.answers.clear()
        self.assertTrue(self.cycle(minutes=6))
        self.assertEqual((self.alarm_file(), self.state()["dirty"]), (None, {}))
        self.assertIn("help", self.state()["tab_hashes"])

    def test_it_is_the_same_tab_failing_twice_in_a_row_that_raises_the_alarm(self):
        self.sheet.answers = {"help": None, "suggest": None}
        self.assertTrue(self.cycle())
        self.assertEqual(self.state()["dirty"], {"suggest": 1, "help": 1})
        self.sheet.answers = {"suggest": "<html>Exceeded maximum execution time</html>"}  # «Справка» is written now
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle(minutes=2))
        self.assertEqual(self.alarm_file(), "вкладка «Подсказки» не записывается: ответ: <html>Exceeded maximum execution time</html>")
        self.assertEqual(self.state()["dirty"], {"suggest": 2})

    def test_a_refusal_of_the_script_is_an_alarm_at_once_and_the_tabs_are_tried_again(self):
        for answer in ("forbidden", "columns anomalies_1,help"):
            with self.subTest(answer=answer):
                self.sheet.answer = answer
                with self.assertLogs("finder", level="ERROR"):
                    self.assertFalse(self.cycle())
                self.assertEqual(self.alarm_file(), "выгрузка отклонена: " + answer)  # said once, not once a tab
                self.assertEqual(self.state()["tab_hashes"], {})
        self.sheet.answer = "ok 5"
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(self.written(), self.DATA * 2 + self.DATA)

    def test_no_answer_or_an_error_page_is_no_refusal_the_sheet_decides_for_the_anomaly_tabs(self):
        for answer in (None, "", "x" * 200):
            with self.subTest(answer=answer):
                self.sheet.answer = answer
                with self.assertLogs("finder", level="ERROR"):
                    self.assertFalse(self.cycle())
                self.assertTrue(self.alarm_file().startswith("найдено, но нет в таблице: 2 каналов: "), self.alarm_file())
                self.assertEqual(self.state()["tab_hashes"], {})
        self.sheet.answer = "ok 5"
        self.assertTrue(self.cycle(minutes=2))
        self.assertIsNone(self.alarm_file())
        self.assertEqual(sorted(self.state()["tab_hashes"]), sorted(self.DATA))

    def test_a_tab_that_lost_rows_in_the_sheet_is_marked_and_rewritten_alone_next_cycle(self):
        self.cycle()
        self.sheet.tabs["Аномалии 1"] = set()  # somebody cleared a tab
        since = len(self.sheet.calls)
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle(minutes=2))
        self.assertEqual(self.written(since), [])  # found out: the alarm first, the repair is next cycle's
        self.assertTrue(self.alarm_file().startswith("найдено, но нет в таблице: 1 каналов: "))
        self.assertEqual(self.state()["dirty"], {"anomalies_1": 1})
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=4))
        self.assertEqual(self.written(since), ["anomalies_1"])  # that tab, no other
        self.assertIsNone(self.alarm_file())
        self.assertEqual(self.state()["dirty"], {})
        self.assertEqual(self.sheet.tabs["Аномалии 1"], {url("A").casefold()})

    def test_a_tab_whose_rows_never_show_up_is_rewritten_a_few_times_not_for_ever(self):
        """The script has a daily quota of run time: a Sheet that never takes the rows (another file than the one read)
        must not be written to every two minutes."""
        self.sheet.lands = False
        with self.assertLogs("finder", level="ERROR"):
            for n in range(6):
                self.cycle(minutes=2 * n)
        self.assertEqual(self.written().count("anomalies_1"), 1 + finder.SYNC_REWRITES)
        self.assertTrue(self.alarm_file().startswith("найдено, но нет в таблице: "))  # the alarm stays

    def test_a_state_from_before_the_light_pushes_writes_every_tab_once_and_drops_the_old_hash(self):
        (self.folder / "sync").mkdir()
        (self.folder / "sync" / "state.json").write_text(json.dumps({"state": "OK", "message": "", "payload_hash": "f" * 64,
                                                                    "last_ok_push_at": NOW.isoformat()}), encoding="utf-8")
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(self.written(), self.DATA)
        self.assertNotIn("payload_hash", self.state())

    def test_the_client_waits_longer_than_the_six_minutes_the_script_may_run(self):
        self.assertEqual(finder.SHEETS_TIMEOUT, 400)


class SyncProofTest(SyncCase):
    """A write counts only when the script answered "ok". The channels' links being in the Sheet is no proof: a call that
    never ran (HTTP 500, a quota page, an openById error) leaves the old tab, so a banned channel or a changed cell stays."""

    PAGE = "<html>Exceeded maximum execution time</html>"
    # A is young, B is old; both are on «Все каналы», which a ban or a changed cell of theirs changes too
    TABS_OF_A, TABS_OF_B = ["all", "anomalies_1", "anomalies_2"], ["all", "anomalies_3", "anomalies_4"]

    def refused(self, keys, change):
        """Cycle 1 puts A and B in the Sheet, `change()` makes the tabs `keys` differ (their links stay a subset of the
        Sheet's, or the tab holds none), and then the script answers those tabs with an error page. Returns the record of
        cycle 1 and the Sheet as the failed cycle 2 left it."""
        self.assertTrue(self.cycle())
        first = self.state()
        change()
        self.sheet.answers = {key: self.PAGE for key in keys}  # nothing lands
        before = {name: set(links) for name, links in self.sheet.tabs.items()}
        since = len(self.sheet.calls)
        with self.assertLogs("finder", level="INFO") as logs:
            self.assertTrue(self.cycle(minutes=2))  # the first failure of a tab is no alarm
        said = [r.getMessage() for r in logs.records]
        self.assertFalse([m for m in said if m.startswith("Синхронизация: ")], said)  # no "written, all in place"
        self.assertTrue(any("Exceeded" in m for m in said), said)  # the error page is told, not only a lost network
        self.assertEqual(self.written(since), keys)
        state = self.state()
        for key in keys:
            self.assertEqual(state["tab_hashes"][key], first["tab_hashes"][key], key)  # the old hash stays
        self.assertEqual(state["dirty"], {key: 1 for key in keys})
        self.assertEqual(state["last_ok_push_at"], first["last_ok_push_at"])  # nothing was written
        self.assertIsNone(self.alarm_file())
        self.assertEqual(self.sheet.tabs, before)
        return first

    def repaired(self, keys, first):
        """The script answers again: the tabs, and only they, are written once more and counted."""
        self.sheet.answers.clear()
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=4))
        self.assertEqual(self.written(since), keys)
        self.assertEqual(self.state()["dirty"], {})
        for key in keys:
            self.assertNotEqual(self.state()["tab_hashes"][key], first["tab_hashes"][key], key)

    def test_an_error_page_for_a_tab_that_lost_a_banned_channel_does_not_count_as_written(self):
        first = self.refused(self.TABS_OF_A, lambda: self.lists.update(channels=[cid("A")]))
        self.assertIn(url("A").casefold(), self.sheet.tabs["Аномалии 1"])  # the banned channel is still in the Sheet
        self.repaired(self.TABS_OF_A, first)
        self.assertEqual((self.sheet.tabs["Аномалии 1"], self.sheet.tabs["Аномалии 2"]), (set(), set()))

    def test_an_error_page_for_a_tab_whose_cells_changed_does_not_count_as_written(self):
        self.repaired(self.TABS_OF_A, self.refused(self.TABS_OF_A, lambda: self.add_channels("A", subs=9000)))  # same link, more subs

    def test_an_error_page_for_a_tab_that_is_left_with_no_channel_does_not_count_as_written(self):
        """An empty payload is a subset of any Sheet: it used to pass for a tab emptied of its header, or one that kept its channels."""
        first = self.refused(self.TABS_OF_B, lambda: self.lists.update(channels=[cid("B")]))
        self.repaired(self.TABS_OF_B, first)
        self.assertEqual((self.sheet.tabs["Аномалии 3"], self.sheet.tabs["Аномалии 4"]), (set(), set()))

    def test_the_same_tab_unanswered_twice_in_a_row_is_the_alarm_and_stays_while_it_lasts(self):
        first = self.refused(self.TABS_OF_A, lambda: self.lists.update(channels=[cid("A")]))
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle(minutes=4))
        self.assertEqual(self.alarm_file(), "; ".join("вкладка «%s» не записывается: ответ: %s" % (name, self.PAGE)
                                                      for name in (ALL, "Аномалии 1", "Аномалии 2")))
        self.assertEqual(self.state()["dirty"], {key: 2 for key in self.TABS_OF_A})
        since = len(self.sheet.calls)
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle(minutes=6))
        self.assertEqual(self.written(since), self.TABS_OF_A)  # tried again every cycle: the hash was never stored
        self.sheet.answers.clear()
        self.assertTrue(self.cycle(minutes=8))
        self.assertEqual((self.alarm_file(), self.state()["dirty"]), (None, {}))
        self.assertNotEqual(self.state()["tab_hashes"]["anomalies_1"], first["tab_hashes"]["anomalies_1"])


class SyncTargetTest(SyncCase):
    """The hashes say what was written to the Sheet the sync wrote to: another Sheet or another script has none of it."""

    def test_a_new_sheet_gets_every_tab_again_and_so_does_a_new_script(self):
        self.assertTrue(self.cycle())
        for minutes, (name, value) in zip((2, 6), (("SHEET_ID", "NEW"), ("SHEETS_URL", "https://y.invalid/exec"))):
            with self.subTest(changed=name), mock.patch.object(finder, name, value):
                self.sheet.tabs = {tab: set() for tab in self.sheet.tabs}  # the new Sheet is empty
                self.sheet.rows = {}
                since, statuses = len(self.sheet.calls), len(self.status_calls())
                self.assertTrue(self.cycle(minutes=minutes))
                self.assertEqual(self.written(since), DATA_TABS)  # every tab, not only the anomaly tabs
                self.assertEqual(len(self.status_calls()), statuses + 1)
                since = len(self.sheet.calls)
                self.assertTrue(self.cycle(minutes=minutes + 2))
                self.assertEqual(self.written(since), [])  # and then it is quiet again

    def test_the_marks_of_the_old_sheet_go_too(self):
        self.sheet.lands = False  # the Sheet never takes the rows: the tab is marked again and again
        with self.assertLogs("finder", level="ERROR"):
            for n in range(4):
                self.cycle(minutes=2 * n)
        self.assertGreater(self.state()["dirty"]["anomalies_1"], finder.SYNC_REWRITES)
        with mock.patch.object(finder, "SHEET_ID", "NEW"), self.assertLogs("finder", level="ERROR"):
            self.cycle(minutes=10)
        self.assertEqual(self.state()["dirty"]["anomalies_1"], 1)  # counted afresh: the new Sheet gets its own tries

    def test_the_record_names_the_target_but_not_the_address_of_the_script(self):
        self.assertTrue(self.cycle())
        self.assertNotIn("x.invalid", json.dumps(self.state()))  # the address of the script is half a key: not written to disk
        self.assertTrue(self.state()["target"])
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(len(self.sheet.calls), since)  # the same Sheet keeps its hashes

    def test_a_record_from_before_the_target_was_kept_is_written_once_more_in_full(self):
        self.assertTrue(self.cycle())
        state = self.state()
        del state["target"]
        (self.folder / "sync" / "state.json").write_text(json.dumps(state), encoding="utf-8")
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(self.written(since), DATA_TABS)


class SyncSheetCheckTest(SyncCase):
    """A tab other than the anomaly tabs is checked against the xlsx export that is read every cycle: it must be there and
    hold the rows of its body. One that is missing, emptied or cut (by hand, or by a script that died in it) is written again."""

    TABS = {"small": SMALL, "phrases": "Фразы", "suggest": "Подсказки", "help": "Справка", "bots": BOTS}

    def setUp(self):
        super().setUp()
        for n in range(3):
            self.add_phrase("phrase %d" % n)  # «Фразы» has rows below its header

    def test_a_tab_the_sheet_lost_or_cut_is_written_again_alone_and_without_an_alarm(self):
        self.assertTrue(self.cycle())
        minutes = 0
        for key, name in self.TABS.items():
            for damage in ("deleted", "emptied", "one row short"):
                with self.subTest(tab=name, damage=damage):
                    if damage == "deleted":
                        self.sheet.rows.pop(name)
                    else:
                        self.sheet.rows[name] = 0 if damage == "emptied" else self.sheet.rows[name] - 1
                    since = len(self.sheet.calls)
                    minutes += 2
                    self.assertTrue(self.cycle(minutes=minutes))
                    self.assertEqual(self.written(since), [key])  # that tab alone, at once
                    self.assertIsNone(self.alarm_file())
                    self.assertEqual(self.state()["dirty"], {key: 1})
                    since = len(self.sheet.calls)
                    minutes += 2
                    self.assertTrue(self.cycle(minutes=minutes))
                    self.assertEqual(self.written(since), [])
                    self.assertEqual(self.state()["dirty"], {})  # it is whole again

    def test_sync_small_tab_row_check(self):
        """«До монеты» is checked by its row count, as «Фразы» is: its channels have no snapshot, so no link check can see them."""
        self.assertTrue(self.cycle())
        self.assertEqual(self.sheet.rows[SMALL], 1)  # the header: no small channel rises yet
        minutes = 0
        for damage in ("deleted", "emptied"):
            with self.subTest(damage=damage):
                self.sheet.rows.pop(SMALL) if damage == "deleted" else self.sheet.rows.update({SMALL: 0})
                since, minutes = len(self.sheet.calls), minutes + 2
                self.assertTrue(self.cycle(minutes=minutes))  # no lost-history alarm: the tab holds no link
                self.assertEqual(self.written(since), ["small"])  # that tab alone, at once
                self.assertIsNone(self.alarm_file())
                self.assertEqual(self.state()["dirty"], {"small": 1})
                since, minutes = len(self.sheet.calls), minutes + 2
                self.assertTrue(self.cycle(minutes=minutes))
                self.assertEqual(self.written(since), [])
                self.assertEqual(self.state()["dirty"], {})  # it is whole again

    def test_sync_bots_tab_row_check(self):
        """«Стали ботами» is checked by its row count: its channels are hidden from every link tab, no link check could see them."""
        make_db(self.folder / "finder.db", (NOW - timedelta(days=2), "R", {"bot": "", "views": 50_000}), (NOW - timedelta(minutes=30), "R", {"bot": "купленные лайки"}))
        self.assertTrue(self.cycle())
        self.assertEqual(self.sheet.rows[BOTS], 2)  # the header and R
        self.assertEqual(self.sheet.tabs[ALL], {url("A").casefold(), url("B").casefold()})  # R is on no link tab
        self.sheet.rows[BOTS] = 1
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))  # no lost-history alarm
        self.assertEqual(self.written(since), ["bots"])  # that tab alone, at once
        self.assertIsNone(self.alarm_file())
        self.assertEqual(self.state()["dirty"], {"bots": 1})
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=4))
        self.assertEqual(self.written(since), [])
        self.assertEqual(self.state()["dirty"], {})

    def test_a_tab_written_this_cycle_is_not_judged_by_the_read_before_its_write(self):
        self.assertTrue(self.cycle())
        self.add_phrase("new")
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(self.written(since), ["phrases"])  # it grew, so the Sheet's older count is no fault
        self.assertEqual(self.state()["dirty"], {})
        self.assertIsNone(self.alarm_file())

    def test_a_tab_that_stays_short_is_written_again_twice_then_left_to_the_alarm(self):
        self.assertTrue(self.cycle())
        want = self.sheet.rows["Фразы"]
        self.sheet.lands = False  # the script says "ok", the tab does not come
        self.sheet.rows.pop("Фразы")
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))  # the first time is no alarm: the rewrite is under way
        with self.assertLogs("finder", level="ERROR"):
            for n in range(2, 6):
                self.cycle(minutes=2 * n)
        self.assertEqual(self.written(since).count("phrases"), finder.SYNC_REWRITES)  # and then it is left alone
        self.assertEqual(self.alarm_file(), "вкладка «Фразы» в таблице неполная: строк 0 из %d" % want)
        self.sheet.rows["Фразы"] = want  # somebody puts it back
        self.assertTrue(self.cycle(minutes=20))
        self.assertEqual((self.alarm_file(), self.state()["dirty"]), (None, {}))

    def test_a_renamed_tab_is_found_by_its_place_and_is_no_permanent_false_alarm(self):
        self.real_read()
        self.sheet.renamed = {"Фразы": "Мои фразы", "Подсказки": "Идеи", "Справка": "Help"}
        self.assertTrue(self.cycle())
        for minutes in (2, 4, 31):
            with self.subTest(minutes=minutes):
                since = len(self.sheet.calls)
                self.assertTrue(self.cycle(minutes=minutes))
                self.assertEqual(self.written(since), [])
        self.assertEqual((self.alarm_file(), self.state()["dirty"]), (None, {}))

    def test_a_deleted_tab_is_written_again_when_the_sheet_is_read_for_real(self):
        self.real_read()
        self.assertTrue(self.cycle())
        self.sheet.rows.pop("Подсказки")
        since = len(self.sheet.calls)
        self.assertTrue(self.cycle(minutes=2))
        self.assertEqual(self.written(since), ["suggest"])

    def test_the_rows_the_sync_counts_in_a_body_are_the_rows_the_export_shows_of_it(self):
        """The two counts must agree on the real bodies, or a whole tab would be rewritten for ever and be an alarm."""
        sheets = finder.build_sheets(self.folder / "finder.db", now=NOW, phrases=["lofi"])
        bodies = [b for b in finder.sheet_bodies(sheets) if b["key"] in self.TABS]
        self.assertEqual(sorted(b["key"] for b in bodies), sorted(self.TABS))
        book = google_book(EMPTY_BOOK + [("Списки", [["Фразы"]])] + [(b["name"], b["rows"]) for b in bodies])
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout: io.BytesIO(book)), \
                mock.patch.object(finder, "script_tabs", return_value=(None, "в .env нет скрипта")):
            _, rows = REAL_SHEET("SID")
        self.assertEqual(rows, {b["name"]: finder.text_rows(b) for b in bodies})
        self.assertGreater(rows["Фразы"], 1)
        shown = json.dumps({b["key"]: [["" if cell is None else str(cell) for cell in row] for row in b["rows"]] for b in bodies})
        with mock.patch.object(finder, "script_post", return_value=shown), mock.patch.object(finder, "SHEETS_URL", "u"), \
                mock.patch.object(finder, "SHEETS_TOKEN", "t"):
            _, rows = REAL_SHEET("SID")  # the script's read shows every row of the tab, a blank one too
        self.assertEqual(rows, {b["name"]: finder.text_rows(b) for b in bodies})

    def test_a_whole_sheet_costs_no_data_write(self):
        self.assertTrue(self.cycle())
        since = len(self.sheet.calls)
        for minutes in (2, 4, 6):
            self.assertTrue(self.cycle(minutes=minutes))
        self.assertEqual(len(self.sheet.calls), since)


class ReadSheetRowsTest(unittest.TestCase):
    """read_sheet also counts the rows with text of «До монеты», «Фразы», «Подсказки» and «Справка» in the same download."""

    def read(self, answer):
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout: io.BytesIO(answer)):
            return finder.read_sheet("SID")

    def book(self, **named):
        tabs = [(name, [HEAD]) for name in [SMALL, ALL, *(name for _, name, _, _ in finder.ANOMALY_TABS)]] + [("Списки", [["Фразы"]])]
        return google_book(tabs + [(named.get(key, name), rows) for (key, name), rows in zip(
            [("phrases", "Фразы"), ("suggest", "Подсказки"), ("help", "Справка"), ("bots", BOTS)], self.ROWS)])

    ROWS = ([["Фраза"], ["a"], [None, None], ["b"]], [["Подсказка"]], [["Вкладка"], ["x"], ["y"], ["z"]],
            [["Ссылка на канал"], ["https://www.youtube.com/@r"]])

    def test_the_rows_with_text_are_counted_a_blank_row_is_not(self):
        links, rows = self.read(self.book())
        self.assertEqual(rows, {SMALL: 1, "Фразы": 3, "Подсказки": 1, "Справка": 4, BOTS: 2})
        self.assertEqual(sorted(links), sorted([ALL, *(name for _, name, _, _ in finder.ANOMALY_TABS)]))

    def test_a_renamed_tab_is_found_by_its_place_and_a_missing_one_counts_zero(self):
        _, rows = self.read(self.book(suggest="Идеи"))
        self.assertEqual(rows["Подсказки"], 1)
        _, rows = self.read(google_book([("Sheet1", [])]))
        self.assertEqual(rows, {SMALL: 0, "Фразы": 0, "Подсказки": 0, "Справка": 0, BOTS: 0})

    def test_text_rows_counts_the_rows_with_some_text(self):
        self.assertEqual(finder.text_rows({"rows": [["a"], [""], [None, " "], [0], ["", "b"], []]}), 3)

    def test_read_sheet_links_is_the_links_of_read_sheet(self):
        answer = self.book()
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout: io.BytesIO(answer)):
            self.assertEqual(finder.read_sheet_links("SID"), finder.read_sheet("SID")[0])


class ScriptReadTest(unittest.TestCase):
    """With a script in .env, read_sheet reads the Sheet through it (its `read` action): the cloud machine cannot reach
    docs.google.com (2026-10-15: «таблица не читается: URLError» every cycle), but it reaches the script it writes through.
    The xlsx export is read only when the script does not answer that (an older deployment, a network error)."""

    SCRIPT = "https://script.google.com/macros/s/X/exec"

    def setUp(self):
        for name, value in (("SHEETS_URL", self.SCRIPT), ("SHEETS_TOKEN", "T")):
            patcher = mock.patch.object(finder, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(finder.time, "sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def read(self, script, export=b""):
        """read_sheet with the network mocked: `script` is the script's answer (bytes, or an exception), `export` the
        bytes of the xlsx download. Returns (the result or the SyncAlarm, the bodies the script got, the export URLs)."""
        bodies, exports = [], []

        answers = list(script) if isinstance(script, list) else None  # a list: one answer per call, in order

        def urlopen(request, timeout):
            if request.full_url == self.SCRIPT:
                bodies.append(json.loads(request.data))
                answer = answers.pop(0) if answers is not None else script
                if isinstance(answer, Exception):
                    raise answer
                return io.BytesIO(answer)
            exports.append(request.full_url)
            if isinstance(export, Exception):
                raise export
            return io.BytesIO(export)

        with mock.patch.object(finder.urllib.request, "urlopen", urlopen):  # the tests check the logs themselves
            try:
                return finder.read_sheet("SID"), bodies, exports
            except finder.SyncAlarm as err:
                return err, bodies, exports

    def test_the_tabs_come_from_the_script_and_the_export_is_not_downloaded(self):
        answer = json.dumps({"all": [["Score", "Ссылка на канал"], ["1", '=HYPERLINK("https://www.youtube.com/@Z/")'], ["", ""]],
                             "anomalies_1": [["Score", "Ссылка на канал"], ["2", "https://www.youtube.com/@A"]],
                             "phrases": [["Фраза"], ["a"], ["", ""], ["b"]], "help": [[""]]}).encode()
        (links, rows), bodies, exports = self.read(answer)
        self.assertEqual(exports, [])
        self.assertEqual(bodies, [{"token": "T", "read": [{"key": key, "name": name} for key, name in finder.SHEET_TABS
                                                           if key != "lists"]}])
        self.assertEqual(links, {ALL: {"https://www.youtube.com/@z"}, "Аномалии 1": {"https://www.youtube.com/@a"},
                                 **{name: set() for _, name, _, _ in finder.ANOMALY_TABS[1:]}})
        self.assertEqual(rows, {SMALL: 0, "Фразы": 3, "Подсказки": 0, "Справка": 0, BOTS: 0})

    def test_read_sheet_counts_small_rows(self):
        """«До монеты» holds channels that have no snapshot: its rows are counted like those of «Фразы», its links are never
        read (lost_history would call them lost), and a link column is not demanded of it."""
        small = [["Score", "Ссылка на канал"], ["9", '=HYPERLINK("https://www.youtube.com/@S";"x")'], ["", ""], ["8", "https://www.youtube.com/@T"]]
        (links, rows), _, exports = self.read(json.dumps({"small": small, "all": [["Ссылка на канал"], ["https://www.youtube.com/@z"]]}).encode())
        self.assertEqual((rows[SMALL], exports), (3, []))
        self.assertNotIn(SMALL, links)
        self.assertEqual(set().union(*links.values()), {"https://www.youtube.com/@z"})  # nothing of the small tab is a link
        self.assertIsNone(finder.lost_history(links, [("Z", "https://www.youtube.com/@z")]))
        (links, rows), *_ = self.read(json.dumps({"small": [["Score", "Канал"], ["1", "x"]]}).encode())  # no link column: no alarm either
        self.assertEqual(rows[SMALL], 2)

    def test_read_sheet_counts_the_rows_of_the_bots_tab(self):
        """«Стали ботами» lists channels the tabs hide: its rows are counted, never read as links, and no link column is demanded."""
        bots = [["Ссылка на канал", "Когда был нормальным"], ["https://www.youtube.com/@R", "2026-10-20"], ["", ""]]
        (links, rows), _, exports = self.read(json.dumps({"bots": bots, "all": [["Ссылка на канал"], ["https://www.youtube.com/@z"]]}).encode())
        self.assertEqual((rows[BOTS], exports), (2, []))
        self.assertNotIn(BOTS, links)
        self.assertIsNone(finder.lost_history(links, [("Z", "https://www.youtube.com/@z")]))  # the hidden channel is no lost history

    def test_a_channel_tab_without_the_link_column_is_an_alarm_as_with_the_export(self):
        err, _, exports = self.read(json.dumps({"all": [["Score", "Канал"], ["1", "x"]]}).encode())
        self.assertIsInstance(err, finder.SyncAlarm)
        self.assertIn("Ссылка на канал", str(err))
        self.assertEqual(exports, [])

    def test_an_older_script_or_a_network_error_falls_back_to_the_export(self):
        book = google_book([(ALL, [HEAD, [1, "https://www.youtube.com/@x", 1]])])
        for script in (b"<!DOCTYPE html><title>TypeError: Cannot read properties of undefined</title>", b"ok 0",
                       urllib.error.URLError("refused")):
            with self.subTest(script=script), self.assertLogs("finder", level="WARNING"):
                (links, _), bodies, exports = self.read(script, book)
            self.assertEqual(links[ALL], {"https://www.youtube.com/@x"})
            self.assertEqual((len(bodies), exports), (finder.SYNC_READ_TRIES, ["https://docs.google.com/spreadsheets/d/SID/export?format=xlsx"]))

    def test_a_lost_answer_is_read_again_before_anything_else(self):
        good = json.dumps({"all": [["Ссылка на канал"], ["https://www.youtube.com/@x"]]}).encode()
        (links, _), bodies, exports = self.read([urllib.error.URLError("timed out"), b"<html>Service unavailable</html>", good])
        self.assertEqual((links[ALL], len(bodies), exports), ({"https://www.youtube.com/@x"}, 3, []))
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list], [finder.SYNC_READ_PAUSE] * 2)

    def test_a_read_waits_the_read_timeout_not_the_write_timeout(self):
        """2026-10-16 an answer hung and the read waited the 400 s of a write before it failed."""
        seen = []
        good = json.dumps({"all": [["Ссылка на канал"]]}).encode()
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout: seen.append(timeout) or io.BytesIO(good)):
            finder.read_sheet("SID")
        self.assertEqual(seen, [finder.SYNC_READ_TIMEOUT])
        self.assertLess(finder.SYNC_READ_TIMEOUT, finder.SHEETS_TIMEOUT)

    def test_when_both_paths_fail_the_alarm_names_the_script_reason_first(self):
        """2026-10-16 the alarm said only «URLError»: that was the export, which the cloud can never reach; why the script
        did not answer was lost. Now both reasons are told, the network's own words included."""
        page = b"<html><head><title>Error</title></head><body><div>Exception: Service Spreadsheets timed out</div></body></html>"
        with self.assertLogs("finder", level="WARNING"):
            err, bodies, _ = self.read(page, urllib.error.URLError("Tunnel connection failed: 403 Forbidden"))
        self.assertIsInstance(err, finder.SyncAlarm)
        self.assertEqual(str(err), "таблица не читается: через скрипт: ответ не таблица: Error Exception: Service Spreadsheets "
                                   "timed out; выгрузка xlsx: URLError: Tunnel connection failed: 403 Forbidden")
        self.assertEqual(len(bodies), finder.SYNC_READ_TRIES)

    def test_without_a_script_only_the_export_is_read(self):
        with mock.patch.object(finder, "SHEETS_URL", None):
            (links, _), bodies, exports = self.read(b"", google_book([(ALL, [HEAD])]))
        self.assertEqual((bodies, len(exports)), ([], 1))


class RunPushGuardTest(SyncCase):
    """The finder run pushes the table twice (write_table(push=True): after the search stage and at the end). That push
    needs the guard the sync has, or a run on a fresh or wrong database wipes the Sheet and the sync, which compares the
    Sheet with the same database, finds nothing wrong afterwards (the incident of 2026-10-10)."""

    def push(self, **kwargs):
        return finder.write_table(self.folder, push=True, now=NOW, **kwargs)

    def test_a_run_whose_database_lacks_channels_the_sheet_holds_does_not_wipe_it(self):
        held = {url(letter).casefold() for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}  # the database knows A and B
        self.sheet.tabs["Аномалии 1"] = set(held)
        with self.assertLogs("finder", level="ERROR") as logs:
            self.assertTrue(self.push())  # the workbook is saved: only the push is held back
        self.assertEqual(self.data_pushes(), [])
        self.assertEqual(self.sheet.tabs["Аномалии 1"], held)
        message = self.alarm_file()
        self.assertTrue(message.startswith("в базе нет 24 каналов, которые уже есть в таблице ("), message)
        self.assertTrue(message.endswith("): база потеряла историю, нужна починка"), message)
        self.assertEqual([r.getMessage() for r in logs.records], ["Выгрузка в Google-таблицу отменена: " + message])
        with self.assertLogs("finder", level="ERROR"):
            self.assertFalse(self.cycle())  # and the sync says the same

    def test_the_runs_push_writes_every_tab_one_per_call_in_tab_order_and_no_status_tab(self):
        self.assertTrue(self.push())
        keys = [key for key, _ in finder.SHEET_TABS]
        self.assertEqual(self.written(), [key for key in keys if key != "lists"])
        self.assertEqual(len(self.sheet.calls), len(keys) - 1)
        for call in self.sheet.calls:
            self.assertEqual([t["key"] for t in call["sheets"]], keys)
            self.assertEqual(len([t for t in call["sheets"] if t["mode"] != "keep"]), 1)
        self.assertEqual(self.status_calls(), [])

    def test_the_runs_push_writes_all_channels_right_after_the_small_tab_with_every_channel_found(self):
        self.add_channels("M", videos=400)  # on no anomaly tab
        self.assertTrue(self.push())
        self.assertEqual(self.written()[:3], ["small", "all", "anomalies_1"])
        self.assertEqual(self.sheet.tabs[ALL], {url(letter).casefold() for letter in "ABM"})
        self.assertNotIn(url("M").casefold(), set().union(*(links for name, links in self.sheet.tabs.items() if name != ALL)))
        second = self.sheet.calls[1]["sheets"][1]
        self.assertEqual((second["key"], second["name"], second["mode"]), ("all", ALL, "replace"))

    def test_the_runs_push_stops_at_the_first_call_that_fails_so_a_dead_network_costs_one_wait(self):
        for answer in (None, "forbidden"):
            with self.subTest(answer=answer):
                self.sheet.calls.clear()
                self.sheet.answer = answer
                with self.assertLogs("finder", level="WARNING") as logs:
                    self.assertTrue(self.push())
                self.assertEqual(len(self.sheet.calls), 1)
                said = [r.getMessage() for r in logs.records if r.getMessage().startswith("Google-таблица")]
                self.assertEqual(len(said), 0 if answer is None else 1)  # a network error is said by sheets_call itself, which is mocked here

    def test_a_sheet_that_cannot_be_read_stops_the_run_push_too(self):
        self.sheet.read_error = finder.SyncAlarm("таблица не читается: URLError")
        with self.assertLogs("finder", level="ERROR"):
            self.assertTrue(self.push())
        self.assertEqual(self.data_pushes(), [])
        self.assertEqual(self.alarm_file(), "таблица не читается: URLError")

    def test_a_database_that_knows_the_sheet_pushes_and_clears_an_alarm_left_by_an_earlier_refusal(self):
        (self.folder / finder.SYNC_ALARM).write_text("таблица не читается: URLError\n", encoding="utf-8")
        self.sheet.tabs["Аномалии 1"] = {url("A").casefold()}
        self.assertTrue(self.push())
        self.assertEqual(self.written(), DATA_TABS)
        self.assertEqual(self.sheet.tabs["Аномалии 1"], {url("A").casefold()})
        self.assertIsNone(self.alarm_file())

    def test_a_new_empty_sheet_is_pushed(self):
        self.assertTrue(self.push())
        self.assertEqual(self.written(), DATA_TABS)

    def test_a_banned_channel_the_database_does_not_know_is_no_lost_history(self):
        self.sheet.tabs["Аномалии 1"] = {url("A").casefold(), url("Z").casefold()}
        with self.assertLogs("finder", level="ERROR"):
            self.push()
        self.assertEqual(self.data_pushes(), [])
        self.push(banned=[cid("Z")])
        self.assertEqual(self.written(), DATA_TABS)

    def test_without_a_sheet_address_the_run_reads_nothing_and_pushes_nothing(self):
        with mock.patch.object(finder, "SHEETS_URL", None):
            self.assertTrue(self.push())
        self.assertEqual((self.sheet.reads, self.sheet.calls), (0, []))

    def test_a_surprise_in_the_read_is_a_refusal_not_a_crash_of_the_run(self):
        with mock.patch.object(finder, "read_sheet_links", side_effect=EOFError("cut off")), \
                self.assertLogs("finder", level="ERROR"):
            self.assertTrue(self.push())
        self.assertEqual(self.data_pushes(), [])
        self.assertEqual(self.alarm_file(), "сбой проверки таблицы: EOFError")

    def test_a_guard_that_cannot_read_the_database_or_write_its_alarm_never_stops_the_run(self):
        built = finder.build_sheets(self.folder / "finder.db", now=NOW)
        with mock.patch.object(finder.sqlite3, "connect", side_effect=sqlite3.OperationalError("database is locked")), \
                mock.patch.object(finder, "build_sheets", return_value=built), mock.patch.object(finder, "write_xlsx"), \
                self.assertLogs("finder", level="ERROR"):
            finder.write_table(self.folder, push=True, now=NOW)
        self.assertEqual(self.data_pushes(), [])
        self.assertEqual(self.alarm_file(), "сбой проверки таблицы: OperationalError")
        with mock.patch.object(finder.Path, "write_text", side_effect=PermissionError("read-only")), \
                self.assertLogs("finder", level="ERROR"):
            self.sheet.tabs["Аномалии 1"] = {url("Z").casefold()}
            self.assertTrue(self.push())  # the refusal is said in the log even when the alarm file cannot be written
        self.assertEqual(self.data_pushes(), [])


class NextExpectedTest(unittest.TestCase):
    def test_a_running_finder_promises_a_sign_in_45_minutes_else_the_next_daily_run_plus_3_hours(self):
        at = lambda *parts: datetime(*parts, tzinfo=timezone.utc)
        self.assertEqual(finder.next_expected(at(2026, 10, 14, 3, 0), True), at(2026, 10, 14, 3, 45))
        self.assertEqual(finder.next_expected(at(2026, 10, 14, 3, 0), False), at(2026, 10, 14, 11, 1))
        self.assertEqual(finder.next_expected(at(2026, 10, 14, 8, 1), False), at(2026, 10, 15, 11, 1))  # the run's own minute is past
        self.assertEqual(finder.next_expected(at(2026, 10, 14, 9, 0), False), at(2026, 10, 15, 11, 1))
        self.assertEqual(finder.next_expected(at(2026, 10, 14, 23, 59), False), at(2026, 10, 15, 11, 1))

    def test_the_time_comes_back_aware_in_the_local_zone(self):
        self.assertIsNotNone(finder.next_expected(NOW, False).tzinfo)


class FinderRunningTest(unittest.TestCase):
    def running(self, listing):
        done = subprocess.CompletedProcess([], 0, stdout=listing)
        with mock.patch.object(finder.subprocess, "run", return_value=done) as run:
            result = finder.finder_running()
        self.assertEqual(run.call_args.args[0], ["ps", "-eo", "args"])
        return result

    def test_a_process_with_finder_or_run_all_in_its_command_line_counts_but_not_the_sync_itself(self):
        self.assertTrue(self.running("ARGS\n/bin/zsh\npython3 /home/x/finder.py\n"))
        self.assertTrue(self.running("python3 run_all.py\n"))
        self.assertFalse(self.running("ARGS\npython3 /home/x/finder.py --sync\npython3 finder.py --sync-once\ntail -f finder.log\n"))
        self.assertFalse(self.running(""))

    def test_only_a_script_named_finder_or_run_all_counts_not_a_name_that_ends_with_it_or_a_log(self):
        for line in ("python3 /srv/ensure_finder.py", "python3 -m pytest test_finder.py", "python3 mini_run_all.py",
                     "tail -f /srv/finder.log", "vim finder.py.bak", "python3 finder.pyc"):
            with self.subTest(line=line):
                self.assertFalse(self.running("ARGS\n%s\n" % line))
        for line in ("python3 -u /srv/niche/finder.py", "/usr/bin/python3.11 finder.py --merge-db x.db",
                     "/bin/sh /srv/run_all.py", "nohup python3 finder.py"):
            with self.subTest(line=line):
                self.assertTrue(self.running("ARGS\n%s\n" % line))

    def test_a_ps_that_fails_means_not_running(self):
        for err in (OSError("no ps"), subprocess.TimeoutExpired("ps", 10)):
            with mock.patch.object(finder.subprocess, "run", side_effect=err):
                self.assertFalse(finder.finder_running())


class SyncLockTest(unittest.TestCase):
    def test_only_one_instance_holds_the_lock_and_it_is_free_again_when_that_one_ends(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = finder.sync_lock(Path(tmp))
            self.assertIsNotNone(first)
            self.assertIsNone(finder.sync_lock(Path(tmp)))
            first.close()
            again = finder.sync_lock(Path(tmp))
            self.assertIsNotNone(again)
            again.close()


class SyncCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        (self.folder / ".env").write_text("YT_API_KEY=KEY\nSHEETS_WEBHOOK_URL='https://x.invalid/exec'\n"
                                          "SHEETS_WEBHOOK_TOKEN=T\n", encoding="utf-8")
        for name, value in (("BASE", self.folder), ("SHEETS_URL", None), ("SHEETS_TOKEN", None), ("SHEET_ID", "DEFAULT")):
            patcher = mock.patch.object(finder, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(finder.logging, "basicConfig")
        self.basic_config = patcher.start()
        self.addCleanup(patcher.stop)

    def main(self, flag, cycle):
        with mock.patch.object(finder, "sync_cycle", cycle):
            with self.assertRaises(SystemExit) as stop:
                finder.main([flag])
        return stop.exception.code

    def test_sync_once_exits_0_when_ok_and_2_on_an_alarm_and_logs_to_sync_log_not_finder_log(self):
        self.assertEqual(self.main("--sync-once", mock.Mock(return_value=True)), 0)
        self.assertEqual(self.main("--sync-once", mock.Mock(return_value=False)), 2)
        handlers = self.basic_config.call_args.kwargs["handlers"]
        self.assertEqual([h.baseFilename for h in handlers if isinstance(h, logging.FileHandler)], [str(self.folder / "sync.log")])
        for h in handlers:
            h.close()

    def test_the_sheet_id_comes_from_the_env_line_when_there_is_one(self):
        (self.folder / ".env").write_text("SHEETS_WEBHOOK_URL=u\nSHEETS_WEBHOOK_TOKEN=t\nSHEETS_ID=OTHER\n", encoding="utf-8")
        self.main("--sync-once", mock.Mock(return_value=True))
        self.assertEqual(finder.SHEET_ID, "OTHER")
        (self.folder / ".env").write_text("SHEETS_WEBHOOK_URL=u\nSHEETS_WEBHOOK_TOKEN=t\n", encoding="utf-8")
        finder.SHEET_ID = "DEFAULT"
        self.main("--sync-once", mock.Mock(return_value=True))
        self.assertEqual(finder.SHEET_ID, "DEFAULT")

    def test_no_sheet_is_built_into_the_code_and_without_an_id_the_alarm_says_what_to_write(self):
        source = (REPO / "finder.py").read_text(encoding="utf-8") + (REPO / "mac" / "numbers_mirror.py").read_text(encoding="utf-8")
        self.assertNotRegex(source, r"SHEET_ID = \"[A-Za-z0-9-]{30,}")
        with mock.patch.object(finder, "script_tabs", return_value=(None, "сбой")), mock.patch.object(finder, "export_tabs") as export, \
                self.assertRaisesRegex(finder.SyncAlarm, "SHEETS_ID"):
            finder.read_sheet("")
        export.assert_not_called()

    def test_the_clock_and_the_start_time_come_from_the_env_lines(self):
        def back(old=os.environ.get("TZ")):
            os.environ.pop("TZ", None) if old is None else os.environ.update(TZ=old)
            time.tzset()
        self.addCleanup(back)
        with mock.patch.object(finder, "SYNC_NEXT_RUN_UTC", "08:01"):
            finder.local_settings({"TZ": "Europe/Paris", "SYNC_NEXT_RUN_UTC": "21:30"})
            self.assertEqual((os.environ["TZ"], finder.SYNC_NEXT_RUN_UTC), ("Europe/Paris", "21:30"))
            with self.assertLogs("finder", level="WARNING"):
                finder.local_settings({"SYNC_NEXT_RUN_UTC": "25:00"})
            finder.local_settings({"TZ": "", "SYNC_NEXT_RUN_UTC": "", "SHEETS_ID": ""})
            self.assertEqual((os.environ["TZ"], finder.SYNC_NEXT_RUN_UTC), ("Europe/Paris", "21:30"))

    def test_no_youtube_key_is_needed_but_the_sheet_address_and_token_are(self):
        (self.folder / ".env").write_text("SHEETS_WEBHOOK_URL=u\n", encoding="utf-8")
        cycle = mock.Mock(return_value=True)
        with self.assertLogs("finder", level="ERROR"):
            self.assertEqual(self.main("--sync-once", cycle), 1)
        cycle.assert_not_called()
        (self.folder / ".env").write_text("SHEETS_WEBHOOK_URL=u\nSHEETS_WEBHOOK_TOKEN=t\n", encoding="utf-8")
        self.assertEqual(self.main("--sync-once", cycle), 0)
        self.assertIsNone(finder.API_KEY)  # never read, never needed

    def test_a_second_instance_logs_one_line_and_exits_0_without_a_cycle(self):
        lock = finder.sync_lock(self.folder)
        self.addCleanup(lock.close)
        cycle = mock.Mock(return_value=False)
        with self.assertLogs("finder", level="INFO") as logs:
            self.assertEqual(self.main("--sync", cycle), 0)
            self.assertEqual(self.main("--sync-once", cycle), 0)
        cycle.assert_not_called()
        self.assertEqual(len(logs.records), 2)  # one line each

    def test_sync_runs_cycles_until_sigterm_ends_it_cleanly_and_an_exception_does_not_end_it(self):
        calls = []

        def cycle(folder):
            calls.append(folder)
            if len(calls) == 1:
                raise RuntimeError("full disk")
            if len(calls) == 3:
                os.kill(os.getpid(), signal.SIGTERM)
            return True

        before = signal.getsignal(signal.SIGTERM)
        self.addCleanup(signal.signal, signal.SIGTERM, before)
        with mock.patch.object(finder, "sync_cycle", cycle), mock.patch.object(finder, "SYNC_EVERY", 0.01), \
                self.assertLogs("finder", level="INFO") as logs:
            finder.main(["--sync"])  # returns: exit code 0
        self.assertEqual(calls, [self.folder] * 3)
        self.assertEqual(logs.records[-1].getMessage(), "Синхронизация остановлена")
        again = finder.sync_lock(self.folder)  # the lock is free again
        self.assertIsNotNone(again)
        again.close()

    def test_the_history_is_merged_before_the_first_cycle(self):
        order = mock.Mock()
        order.cycle.return_value = True
        with mock.patch.object(finder, "merge_history", order.merge):
            self.assertEqual(self.main("--sync-once", order.cycle), 0)
        self.assertEqual([c[0] for c in order.mock_calls], ["merge", "cycle"])

    def test_the_two_flags_and_merge_db_exclude_each_other(self):
        with self.assertRaises(SystemExit) as stop, mock.patch("sys.stderr", new=io.StringIO()):
            finder.main(["--sync", "--sync-once"])
        self.assertEqual(stop.exception.code, 2)


class CodeUpdateTest(unittest.TestCase):
    """A running sync follows origin/v2-table: every fix of 2026-10-15 reached the cloud only after the owner pasted a
    restart into the cloud session, because the sync is a long-lived process that kept its old code."""

    def git(self, cwd, *args):
        return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True).stdout.strip()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.origin, self.dev, self.box = root / "origin.git", root / "dev", root / "box"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "v2-table", str(self.origin)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.dev)], check=True, capture_output=True)
        self.git(self.dev, "config", "user.email", "t@t"), self.git(self.dev, "config", "user.name", "t")
        self.commit("X = 1\n")
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.box)], check=True, capture_output=True)
        self.git(self.box, "checkout", "-q", "--detach", "origin/v2-table")  # as the cloud's checkouts are

    def commit(self, code):
        (self.dev / "finder.py").write_text(code, encoding="utf-8")
        self.git(self.dev, "add", "finder.py")
        self.git(self.dev, "commit", "-q", "-m", code[:20])
        self.git(self.dev, "push", "-q", "origin", "HEAD:v2-table")
        return self.git(self.dev, "rev-parse", "HEAD")

    def test_a_detached_checkout_behind_origin_is_moved_to_it(self):
        self.assertFalse(finder.code_update(self.box))  # nothing new yet
        new = self.commit("X = 2\n")
        with self.assertLogs("finder", level="INFO"):
            self.assertTrue(finder.code_update(self.box))
        self.assertEqual(self.git(self.box, "rev-parse", "HEAD"), new)

    def test_the_runners_own_edit_of_the_white_tags_never_blocks_a_move(self):
        """cloud/run_all.py rewrites the tracked tags_white.txt at every start: a commit that changes that file must still
        reach the cloud (review of 2026-10-19), and the runner applies its edit again on the restart."""
        (self.dev / "tags_white.txt").write_text("[A]\na\n[Japan]\nj\n", encoding="utf-8")
        self.git(self.dev, "add", "tags_white.txt")
        self.commit("X = 2\n")
        self.git(self.box, "fetch", "-q", "origin"), self.git(self.box, "checkout", "-q", "--detach", "origin/v2-table")
        (self.box / "tags_white.txt").write_text("[A]\na\n", encoding="utf-8")  # the runner dropped [Japan]
        (self.dev / "tags_white.txt").write_text("[A]\na\n[B]\nb\n[Japan]\nj\n", encoding="utf-8")
        self.git(self.dev, "add", "tags_white.txt")
        new = self.commit("X = 3\n")
        with self.assertLogs("finder", level="INFO"):
            self.assertTrue(finder.code_update(self.box))
        self.assertEqual(self.git(self.box, "rev-parse", "HEAD"), new)
        self.assertIn("[B]", (self.box / "tags_white.txt").read_text(encoding="utf-8"))

    def test_a_branch_checkout_a_conflicting_change_or_a_side_branch_is_never_moved(self):
        self.commit("X = 2\n")
        branch = self.box.parent / "branch"
        subprocess.run(["git", "clone", "-q", str(self.origin), str(branch)], check=True, capture_output=True)
        self.git(branch, "reset", "-q", "--hard", "HEAD~1")  # a developer's branch, behind
        self.assertFalse(finder.code_update(branch))
        (self.box / "finder.py").write_text("edited by hand", encoding="utf-8")  # someone is working here
        with self.assertLogs("finder", level="WARNING") as logs:
            self.assertFalse(finder.code_update(self.box))
        self.assertIn("git отказал", logs.records[0].getMessage())
        self.git(self.box, "checkout", "-q", "--", "finder.py")
        self.git(self.box, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "local")
        self.assertFalse(finder.code_update(self.box))  # HEAD is not behind origin, it went its own way

    def test_no_git_no_network_is_no_update_and_no_error(self):
        self.assertFalse(finder.code_update(self.box.parent / "nowhere"))
        self.assertEqual(finder.code_head(self.box.parent / "nowhere"), "")
        self.git(self.box, "remote", "set-url", "origin", str(self.box.parent / "gone.git"))
        self.assertFalse(finder.code_update(self.box))

    def test_new_code_counts_a_checkout_the_daily_routine_moved_too(self):
        """The routine's `checkout -f --detach` moves the run's checkout under a sync that runs from it: nothing is behind
        then, but the sync still runs the old commit (review of 2026-10-16)."""
        started = self.git(self.box, "rev-parse", "HEAD")
        self.assertFalse(finder.new_code(self.box, started))
        self.commit("X = 2\n")
        self.git(self.box, "fetch", "-q", "origin"), self.git(self.box, "checkout", "-q", "-f", "--detach", "origin/v2-table")
        self.assertTrue(finder.new_code(self.box, started))

    def test_code_that_does_not_start_is_moved_back_and_the_sync_stays_on_its_own(self):
        started = self.git(self.box, "rev-parse", "HEAD")
        self.commit("raise ImportError('broken')\n")
        with self.assertLogs("finder", level="ERROR") as logs:
            self.assertFalse(finder.new_code(self.box, started))
        self.assertIn("не запускается", logs.records[-1].getMessage())
        self.assertEqual(self.git(self.box, "rev-parse", "HEAD"), started)

    def test_a_commit_already_here_is_taken_without_the_network_and_never_backwards(self):
        """The run's checkout follows the sync's commit between runs: both are worktrees of one clone, nothing to fetch."""
        old = self.git(self.box, "rev-parse", "HEAD")
        new = self.commit("X = 2\n")
        self.git(self.box, "fetch", "-q", "origin")
        self.git(self.box, "remote", "set-url", "origin", str(self.box.parent / "gone.git"))
        with self.assertLogs("finder", level="INFO"):
            self.assertTrue(finder.code_update(self.box, new))
        self.assertEqual(self.git(self.box, "rev-parse", "HEAD"), new)
        self.assertFalse(finder.code_update(self.box, old))
        self.assertFalse(finder.code_update(self.box, "0" * 40))  # a commit this clone does not have
        self.assertEqual(self.git(self.box, "rev-parse", "HEAD"), new)

    def test_a_run_in_its_own_checkout_starts_over_on_new_code(self):
        """2026-10-17..19: the cloud agent was refused the daily routine's `git checkout`, so the run stayed on e750173,
        which does not start the sync, and the Sheet got none of the three days' channels."""
        new = self.commit("X = 2\n")
        execs = []
        with mock.patch.object(finder, "CODE_DIR", self.box), mock.patch.object(finder, "BASE", self.box), \
                mock.patch.object(finder.os, "execv", lambda *a: execs.append(a)), self.assertLogs("finder", level="INFO"):
            finder.run_on_new_code()
        self.assertEqual(self.git(self.box, "rev-parse", "HEAD"), new)
        self.assertEqual(execs, [(sys.executable, sys.orig_argv)])  # the very command line: ensure_finder.py knows the run by "python3 …run_all.py"

    def test_a_run_on_another_data_folder_or_new_code_that_does_not_start_keeps_its_code(self):
        before = self.git(self.box, "rev-parse", "HEAD")
        self.commit("X = 2\n")
        with mock.patch.object(finder, "CODE_DIR", self.box), mock.patch.object(finder.os, "execv") as execv:
            finder.run_on_new_code()  # BASE is not the code's folder: a test, or a checkout on FINDER_HOME
        self.assertEqual(self.git(self.box, "rev-parse", "HEAD"), before)
        self.commit("raise ImportError('broken')\n")
        with mock.patch.object(finder, "CODE_DIR", self.box), mock.patch.object(finder, "BASE", self.box), \
                mock.patch.object(finder.os, "execv") as execv, self.assertLogs("finder", level="ERROR"):
            finder.run_on_new_code()
        execv.assert_not_called()
        self.assertEqual(self.git(self.box, "rev-parse", "HEAD"), before)

    def run_loop(self, environ, *, execv=None, cycles=3, running=False):
        """sync_main --sync with every look due; ends after `cycles` cycles. Returns (new_code mock, execv calls, log);
        self.moves gets the (checkout, commit) of every code_update of the run's checkout, self.folder the data folder."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = self.folder = Path(tmp.name)
        self.moves = []
        (folder / ".env").write_text("SHEETS_WEBHOOK_URL=u\nSHEETS_WEBHOOK_TOKEN=t\n", encoding="utf-8")
        for name in ("API_KEY", "SHEETS_URL", "SHEETS_TOKEN", "SHEET_ID"):  # sync_main sets them from the .env: put them back after
            patcher = mock.patch.object(finder, name, getattr(finder, name))
            patcher.start()
            self.addCleanup(patcher.stop)
        done, ticks = [], itertools.count()

        def cycle(f):
            done.append(f)
            if len(done) > cycles:
                raise SystemExit(0)
            return True

        execs = []
        with mock.patch.dict(os.environ, environ), mock.patch.object(finder, "BASE", folder), \
                mock.patch.object(finder.logging, "basicConfig"), mock.patch.object(finder, "sync_cycle", cycle), \
                mock.patch.object(finder, "SYNC_EVERY", 0), mock.patch.object(finder, "merge_history"), \
                mock.patch.object(finder.time, "monotonic", lambda: next(ticks) * finder.SYNC_UPDATE_EVERY), \
                mock.patch.object(finder, "code_head", return_value="abc1234"), \
                mock.patch.object(finder, "new_code", return_value=True) as look, \
                mock.patch.object(finder, "finder_running", return_value=running), \
                mock.patch.object(finder, "code_update", lambda here, to="": self.moves.append((here, to)) and False), \
                mock.patch.object(finder.os, "execv", side_effect=execv or (lambda *a: execs.append(a) or (_ for _ in ()).throw(SystemExit(0)))), \
                self.assertLogs("finder", level="INFO") as logs, self.assertRaises(SystemExit):
            finder.main(["--sync"])
        lock = finder.sync_lock(folder)  # free again: let go before the restart, or at the end
        self.assertIsNotNone(lock)
        lock.close()
        return look, execs, [r.getMessage() for r in logs.records]

    def test_the_sync_restarts_itself_on_new_code_when_asked_to_follow_the_branch(self):
        look, execs, _ = self.run_loop({"FINDER_SYNC_UPDATE": "1"})
        self.assertEqual(look.call_args.args, (finder.CODE_DIR, "abc1234"))
        self.assertEqual(execs[0][1][1:], [str(REPO / "finder.py"), "--sync"])

    def test_without_the_flag_the_sync_never_looks_at_the_branch(self):
        look, execs, _ = self.run_loop({"FINDER_SYNC_UPDATE": ""})
        look.assert_not_called()
        self.assertEqual((execs, self.moves), ([], []))

    def test_between_runs_the_runs_checkout_follows_the_code_of_the_sync(self):
        """So the next run starts on code that starts the sync by itself (main), whatever the routine's agent may do."""
        self.run_loop({"FINDER_SYNC_UPDATE": "1"})
        self.assertEqual(self.moves, [(self.folder, "abc1234")])
        self.run_loop({"FINDER_SYNC_UPDATE": "1"}, running=True)  # a run is on: its code is never moved under it
        self.assertEqual(self.moves, [])

    def test_a_restart_that_fails_keeps_the_old_sync_going(self):
        _, _, said = self.run_loop({"FINDER_SYNC_UPDATE": "1"}, execv=OSError("no python"), cycles=2)
        self.assertTrue(any(m.startswith("Перезапуск на новом коде не удался") for m in said), said)

    def test_start_sync_asks_the_sync_to_follow_the_branch(self):
        with mock.patch.object(finder, "SHEETS_URL", "u"), mock.patch.object(finder, "SHEETS_TOKEN", "t"), \
                mock.patch.object(finder.subprocess, "Popen") as popen:
            finder.start_sync()
        self.assertEqual(popen.call_args.kwargs["env"]["FINDER_SYNC_UPDATE"], "1")
        self.assertIn("FINDER_SYNC_UPDATE=1", (REPO / "cloud" / "ensure_sync.sh").read_text(encoding="utf-8"))


class PageTextTest(unittest.TestCase):
    def test_an_error_page_gives_its_words_without_styles_scripts_or_addresses(self):
        page = ("<html><head><style>body {margin: 0} .x {color: red}</style><script>var a = 1;</script>"
                "<title>Error</title></head><body><div>Exception: see https://script.google.com/macros/s/SECRET/exec now</div></body></html>")
        self.assertEqual(finder.page_text(page), "Error Exception: see [адрес] now")
        self.assertEqual(finder.page_text(""), "пусто")


class EnsureSyncLineTest(unittest.TestCase):
    """cloud/ensure_sync.sh prints the sync's state in one line; the owner reads it to see that every channel is in the table."""

    def line(self, state, since=""):
        script = (REPO / "cloud" / "ensure_sync.sh").read_text(encoding="utf-8")
        tail = script.split("<<'EOF'\n", 1)[1].split("\nEOF", 1)[0]  # the python tail only: the rest starts git and processes
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text(json.dumps(state), encoding="utf-8")
            done = subprocess.run([sys.executable, "-I", "-c", tail, str(path), "", str(since), "0"], capture_output=True, text=True)
        return done.returncode, done.stdout.strip()

    def test_right_after_a_restart_the_state_of_the_stopped_sync_is_not_shown(self):
        """2026-10-15: the cloud printed the old «таблица не читается» alarm right after the restart that fixed it."""
        old = {"state": "ALARM", "message": "таблица не читается: URLError", "channels_in_db": 5, "channels_in_tabs": 1}
        self.assertEqual(self.line(old, since=time.time() + 60), (0, "SYNC=STARTING первая проверка ещё не прошла"))
        self.assertEqual(self.line(old, since=time.time() - 60)[0], 2)  # written after the start: it is the new sync's

    def test_it_counts_the_channels_in_the_table_and_not_only_those_on_the_four_anomaly_tabs(self):
        code, out = self.line({"state": "OK", "message": "", "channels_in_db": 513, "channels_in_sheet": 513, "channels_in_tabs": 93})
        self.assertEqual(code, 0)
        self.assertIn("в базе 513", out)
        self.assertIn("в таблице 513", out)
        self.assertIn("«Аномалии» 93", out)

    def test_starting_exits_0(self):
        self.assertEqual(self.line({"state": "STARTING", "message": "", "channels_in_db": 5, "channels_in_tabs": 1})[0], 0)

    def test_an_alarm_exits_with_2(self):
        code, out = self.line({"state": "ALARM", "message": "x", "channels_in_db": 5, "channels_in_sheet": 4, "channels_in_tabs": 1})
        self.assertEqual(code, 2)
        self.assertIn("SYNC=ALARM x", out)


class HelpAndConfigTest(unittest.TestCase):
    def setUp(self):
        finder.WARNED_COLUMNS.clear()  # a test that waits for the once-per-process column warning must not depend on test order
        self.addCleanup(finder.WARNED_COLUMNS.clear)

    def test_the_status_tab_is_registered_like_the_others(self):
        config = json.loads((REPO / "sheet_columns.json").read_text(encoding="utf-8"))["tabs"]
        self.assertEqual(config["sync"], {"approved": ["Что", "Значение"], "pending": []})
        self.assertEqual((finder.TAB_GROUPS["sync"], finder.HELP_TITLES["sync"]), ("sync", "Синхронизация"))
        self.assertEqual(list(finder.COLUMN_HELP["sync"]), ["Что", "Значение"])
        self.assertEqual(finder.COLUMN_FORMATS["sync"], {"Что": "@", "Значение": "@"})

    def test_the_status_tab_is_only_in_the_sheet_not_in_the_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_db(Path(tmp) / "finder.db", (NOW, "A", {}))
            names = [name for name, _, _ in finder.build_sheets(Path(tmp) / "finder.db", now=NOW)]
        self.assertNotIn("Синхронизация", names)

    def make(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        make_db(Path(tmp.name) / "finder.db", (NOW, "A", {}))
        return Path(tmp.name) / "finder.db"

    def test_the_help_tab_of_the_sheet_explains_the_status_columns(self):
        with self.assertLogs("finder", level="WARNING"):
            help_rows = next(b for b in finder.sheet_bodies(finder.build_sheets(self.make(), now=NOW)) if b["key"] == "help")["rows"]
        self.assertEqual([r[:2] for r in help_rows if r[0] == "Синхронизация"], [["Синхронизация", "Что"], ["Синхронизация", "Значение"]])


if __name__ == "__main__":
    unittest.main()
