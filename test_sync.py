"""Sheet sync (2026-10-14): the data folder override, the anomaly tabs that hold the full table, building without
writing, the insert-only merge of another database, and the sidecar that mirrors the database to the Google Sheet and
raises an alarm when a found channel is not there. No test touches the network or the real folder.
"""
import json
import logging
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import finder

REPO = Path(__file__).resolve().parent
NOW = datetime(2026, 10, 14, 3, 0, tzinfo=timezone.utc)
LINK = finder.ANOMALY_HEAD.index("Ссылка на канал")
SUBS = finder.ANOMALY_HEAD.index("Подписчики")
AGE = finder.ANOMALY_HEAD.index("Возраст (дни)")
ADDED = finder.ANOMALY_HEAD.index("Дата добавления")


def cid(letter):
    """A channel id as YouTube spells it: UC and 22 more characters."""
    return "UC" + letter * 22


def url(letter):
    return "https://www.youtube.com/channel/" + cid(letter)


def add_snapshot(con, at, letter, *, link=None, subs=2500, age=20, videos=1, old=False):
    """One snapshot of channel `letter` in the run `at`. A young channel was created `age` days before the run; an
    old one 200 days before it and its first long video `age` days before it."""
    run_at = finder.stamp(at)
    con.execute("INSERT OR IGNORE INTO runs (run_at, complete) VALUES (?, 1)", (run_at,))
    created = finder.stamp(at - timedelta(days=200 if old else age))
    first_long = finder.stamp(at - timedelta(days=age))
    con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title,"
                " top_published_at, source, white, videos, oldest_at) VALUES (?, ?, ?, ?, ?, 900, 't', ?, ?, NULL, ?, ?)",
                (run_at, cid(letter), link or url(letter), subs, created, first_long, finder.FROM_SEARCH, videos, first_long))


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
        return sheets, [rows for _, _, rows in sheets[2:6]]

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
        runs = sheets[6:-1]
        self.assertEqual([name for name, _, _ in runs], [finder.label(finder.stamp(self.third))])
        self.assertEqual(urls_of(runs[0][2]), sorted([url("C"), url("D")]))  # that run's own channels only
        self.assertEqual(len(tabs[0]) - 1, 3)

    def test_the_run_sheets_still_list_each_runs_channels(self):
        sheets, _ = self.tabs()
        by_name = {name: rows for name, _, rows in sheets[6:-1]}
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
        by_name = {name: rows for name, _, rows in sheets[6:-1]}  # the run sheets of the workbook keep every row
        self.assertIn(url("B"), urls_of(by_name[finder.label(finder.stamp(self.first))]))
        self.assertIn("https://www.youtube.com/@Lofi.Girl", urls_of(by_name[finder.label(finder.stamp(self.third))]))

    def test_an_at_handle_entry_matches_case_blind(self):
        make_db(self.db, (self.third, "E", {"link": "https://www.youtube.com/@Lofi.Girl"}))
        _, tabs = self.tabs(banned=["@LOFI.GIRL"])
        self.assertNotIn("https://www.youtube.com/@Lofi.Girl", urls_of(tabs[0]))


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
            self.assertEqual(write_xlsx.call_args.args[2], 2)  # it opens on «Аномалии 1»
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


if __name__ == "__main__":
    unittest.main()
