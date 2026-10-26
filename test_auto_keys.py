"""Auto keys: the hot terms of «Подсказки» that a run adds to the search list by itself (finder.pick_auto_keys and friends).

The helpers of test_finder.py are reused: `hit` (a row of suggest_hits), `RunCase` (a temp folder and a fake API, no
network) and NOW / LATER. Nothing here calls the YouTube API.
"""
import io
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import finder
import test_finder as T

RUN = "2026-10-09T12:00:00+00:00"
AT = datetime.fromisoformat("2026-10-10T12:00:00+00:00")  # a day after the hits, inside the 14-day window
NOT_BLOCKED = lambda term: False
REMOVE = "(убрать: впишите в «Чёрный список ключей» — это же уберёт такие каналы из результатов)"


def database():
    """The real schema (snapshots with top_views, suggest_hits, auto_keys) in memory, plus a crowd of ordinary channels
    carrying one tag, so that the usual anomaly share is small (about 1 in 300) and a tag of 3 anomaly channels is far above it."""
    con = sqlite3.connect(":memory:")
    finder.prepare(con)
    for n in range(300):
        T.hit(con, RUN, "filler tag", "ordinary-%d" % n, 0)
    T.hit(con, RUN, "filler tag", "anomaly-filler", 1)
    snap(con, "anomaly-filler", 1000)
    return con


def snap(con, channel_id, views):
    con.execute("INSERT OR IGNORE INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views)"
                " VALUES (?, ?, ?, 2000, ?, ?)", (RUN, channel_id, "https://example.test/" + channel_id, RUN, views))


def tag(con, term, anomalies=("a1", "a2", "a3"), ordinary=1, views=50000):
    """The tag `term` on the anomaly channels `anomalies` (each with a top video of `views`) and on `ordinary` other channels."""
    for channel in anomalies:
        T.hit(con, RUN, term, channel, 1)
        snap(con, channel, views)
    for n in range(ordinary):
        T.hit(con, RUN, term, "%s-ordinary-%d" % (term, n), 0)


def picked(con, phrases=(), blocked=NOT_BLOCKED):
    return [row["term"] for row in finder.pick_auto_keys(con, AT, list(phrases), blocked)]


class PickTests(unittest.TestCase):
    def setUp(self):
        self.con = database()
        self.addCleanup(self.con.close)

    def test_a_hot_term_is_picked_with_its_numbers(self):
        tag(self.con, "swamp blues", views=50000)
        (row,) = finder.pick_auto_keys(self.con, AT, [], NOT_BLOCKED)
        self.assertEqual((row["term"], row["anomaly_channels"], row["channels"], row["median_views"]), ("swamp blues", 3, 4, 50000))
        self.assertGreater(row["lift"], finder.AUTO_KEYS_MIN_LIFT)

    def test_each_threshold_alone_keeps_a_term_out(self):
        cases = {
            "two anomaly channels": dict(anomalies=("a1", "a2")),
            "a crowd of ordinary channels carries it too (lift under 3)": dict(ordinary=150),
            "median top video under 10,000 views": dict(views=9999),
        }
        for name, kwargs in cases.items():
            with self.subTest(name):
                con = database()
                self.addCleanup(con.close)
                tag(con, "swamp blues", **kwargs)
                self.assertEqual(picked(con), [])

    def test_the_median_not_the_mean_of_the_top_videos_decides(self):
        tag(self.con, "swamp blues")
        self.con.execute("UPDATE snapshots SET top_views = 5 WHERE channel_id = 'a1'")
        self.con.execute("UPDATE snapshots SET top_views = 900000 WHERE channel_id = 'a3'")  # 5, 50000, 900000: median 50000
        (row,) = finder.pick_auto_keys(self.con, AT, [], NOT_BLOCKED)
        self.assertEqual(row["median_views"], 50000)
        self.con.execute("UPDATE snapshots SET top_views = 6000 WHERE channel_id = 'a2'")  # 5, 6000, 900000: the mean is 300,000, the median 6000
        self.assertEqual(picked(self.con), [])

    def test_a_term_with_no_top_video_numbers_is_not_picked(self):
        tag(self.con, "swamp blues")
        self.con.execute("UPDATE snapshots SET top_views = NULL")
        self.assertEqual(picked(self.con), [])

    def test_a_blacklisted_term_is_never_picked(self):
        tag(self.con, "swamp blues")
        tag(self.con, "rain blues", anomalies=("b1", "b2", "b3"))
        self.assertEqual(picked(self.con, blocked=lambda term: "rain" in term), ["swamp blues"])

    def test_a_term_that_is_a_key_or_holds_one_is_not_picked_ignoring_case_and_yo(self):
        tag(self.con, "тёмный блюз")
        tag(self.con, "50s music", anomalies=("c1", "c2", "c3"))
        tag(self.con, "swampy blues", anomalies=("d1", "d2", "d3"))
        self.assertEqual(picked(self.con), ["50s music", "swampy blues", "тёмный блюз"])
        for phrase in ("Тёмный  Блюз", "темный блюз", "ТЁМНЫЙ БЛЮЗ"):  # the same phrase, spelled differently
            self.assertNotIn("тёмный блюз", picked(self.con, [phrase]))
        self.assertNotIn("50s music", picked(self.con, ["50s"]))  # holds the key "50s" as a whole word
        self.assertIn("swampy blues", picked(self.con, ["swamp"]))  # "swamp" is not a word of it

    def test_a_glued_hashtag_is_not_a_phrase_but_a_short_name_is(self):
        tag(self.con, "rebelsoul")
        tag(self.con, "ugk", anomalies=("b1", "b2", "b3"))
        tag(self.con, "outlaw country", anomalies=("c1", "c2", "c3"))
        self.assertEqual(sorted(picked(self.con)), ["outlaw country", "ugk"])

    def test_a_genre_spelled_as_one_long_word_is_picked_and_a_glued_hashtag_is_not(self):
        genres = ["bluegrass", "rockabilly", "americana", "vaporwave", "psychedelic", "instrumental", "synthwave"]
        hashtags = ["rebelsoul", "bikermusic", "outlawmusic", "southernrock", "darkcountryplaylist"]
        for term in genres + hashtags:
            self.assertGreater(len(term), finder.AUTO_KEYS_GLUED)
            with self.subTest(term=term):
                con = database()
                self.addCleanup(con.close)
                tag(con, term)
                self.assertEqual(picked(con), [term] if term in genres else [])

    def test_at_most_three_a_run_hottest_first(self):
        for n, ordinary in enumerate((9, 3, 5, 1, 7)):  # fewer ordinary channels = a higher share = hotter
            tag(self.con, "term %d" % n, anomalies=("t%d-%d" % (n, m) for m in range(3)), ordinary=ordinary)
        self.assertEqual(picked(self.con), ["term 3", "term 1", "term 2"])

    def test_the_total_is_capped(self):
        tag(self.con, "swamp blues")
        tag(self.con, "delta blues", anomalies=("b1", "b2", "b3"))
        with self.con:
            for n in range(finder.AUTO_KEYS_MAX - 1):
                self.con.execute("INSERT INTO auto_keys VALUES (?, ?, 3, 4.0, 20000)", ("older key %d" % n, RUN))
        self.assertEqual(len(picked(self.con)), 1)  # room for one
        with self.con:
            self.con.execute("INSERT INTO auto_keys VALUES ('last key', ?, 3, 4.0, 20000)", (RUN,))
        self.assertEqual(picked(self.con), [])

    def test_a_key_the_owner_black_lists_frees_its_place_in_the_cap(self):
        tag(self.con, "swamp blues")
        with self.con:
            for n in range(finder.AUTO_KEYS_MAX):
                self.con.execute("INSERT INTO auto_keys VALUES (?, ?, 3, 4.0, 20000)", ("older key %d" % n, RUN))
        self.assertEqual(picked(self.con), [])  # all the places are taken
        self.assertEqual(picked(self.con, blocked=lambda term: term == "older key 0"), ["swamp blues"])

    def test_terms_carried_by_the_same_channels_count_once(self):
        tag(self.con, "swamp blues")
        tag(self.con, "swamp music", anomalies=("a1", "a2", "a3"))  # the same three channels wear both tags
        tag(self.con, "delta blues", anomalies=("a1", "b2", "b3"))   # one of three is shared: fine
        self.assertEqual(picked(self.con), ["delta blues", "swamp blues"])

    def test_channels_of_an_earlier_auto_key_count_too(self):
        tag(self.con, "swamp blues")
        self.con.execute("INSERT INTO auto_keys VALUES ('swamp blues', ?, 3, 4.0, 20000)", (RUN,))  # added by an earlier run
        tag(self.con, "bayou blues", anomalies=("a1", "a2", "b3"))  # two of its three channels are swamp blues's
        tag(self.con, "delta blues", anomalies=("a1", "b2", "c3"))  # one of three is shared: fine
        self.assertEqual(picked(self.con, ["swamp blues"]), ["delta blues"])

    def test_a_term_already_stored_as_an_auto_key_is_not_picked_again(self):
        tag(self.con, "swamp blues")
        self.con.execute("INSERT INTO auto_keys VALUES ('swamp blues', ?, 3, 4.0, 20000)", (RUN,))
        self.assertEqual(picked(self.con), [])

    def test_spaced_spells_a_phrase_in_one_way(self):
        self.assertEqual(finder.spaced("  Тёмный   Блюз! "), " темный блюз ")
        self.assertIn(finder.spaced("blues"), finder.spaced("Swamp Blues"))
        self.assertNotIn(finder.spaced("swamp"), finder.spaced("swampy blues"))


class StoreAndLogTests(unittest.TestCase):
    def setUp(self):
        self.con = database()
        self.addCleanup(self.con.close)

    def test_the_picked_terms_are_stored_and_one_line_is_logged(self):
        tag(self.con, "swamp blues")
        with self.assertLogs("finder", level="INFO") as logs:
            finder.add_auto_keys(self.con, AT, [], NOT_BLOCKED)
        (term, added_at, channels, lift, views), = self.con.execute("SELECT * FROM auto_keys")
        self.assertEqual((term, added_at, channels, views), ("swamp blues", finder.stamp(AT), 3, 50000))
        (line,) = [r.getMessage() for r in logs.records]
        self.assertEqual(line, "Авто-ключи в поиске (1): swamp blues; новые в этом запуске: swamp blues " + REMOVE)

    def test_the_line_lists_every_auto_key_in_the_search_and_marks_the_new_ones(self):
        tag(self.con, "swamp blues")
        for n, term in enumerate(("old one", "old two", "old blocked")):  # added by earlier runs, the oldest first
            self.con.execute("INSERT INTO auto_keys VALUES (?, ?, 3, 4.0, 20000)", (term, "2026-10-0%dT00:00:00+00:00" % (n + 1)))
        with self.assertLogs("finder", level="INFO") as logs:
            finder.add_auto_keys(self.con, AT, [], lambda term: "blocked" in term)  # the owner black-listed "old blocked"
        (line,) = [r.getMessage() for r in logs.records]
        self.assertEqual(line, "Авто-ключи в поиске (3): old one, old two, swamp blues; новые в этом запуске: swamp blues " + REMOVE)

    def test_old_auto_keys_are_still_listed_when_the_run_adds_none(self):
        self.con.execute("INSERT INTO auto_keys VALUES ('old one', ?, 3, 4.0, 20000)", (RUN,))
        with self.assertLogs("finder", level="INFO") as logs:
            finder.add_auto_keys(self.con, AT, [], NOT_BLOCKED)
        self.assertEqual(logs.records[0].getMessage(), "Авто-ключи в поиске (1): old one; новые в этом запуске: нет " + REMOVE)

    def test_a_run_that_adds_nothing_still_says_so(self):
        with self.assertLogs("finder", level="INFO") as logs:
            finder.add_auto_keys(self.con, AT, [], NOT_BLOCKED)
        self.assertEqual(logs.records[0].getMessage(), "Авто-ключи в поиске (0): нет; новые в этом запуске: нет " + REMOVE)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM auto_keys").fetchone()[0], 0)

    def test_the_tab_marks_an_auto_key_and_keeps_it_beyond_the_top_twenty(self):
        for n in range(finder.SUGGEST_TOP):  # twenty hotter terms fill the tab
            tag(self.con, "hot term %02d" % n, anomalies=("h%d-%d" % (n, m) for m in range(3)), ordinary=1)
        tag(self.con, "swamp blues", anomalies=("b1", "b2"), ordinary=30)  # cool: below the twenty
        self.con.execute("INSERT INTO auto_keys VALUES ('swamp blues', ?, 3, 4.0, 20000)", (finder.stamp(AT),))
        name, widths, rows = finder.suggest_sheet_of(self.con, AT, ["Swamp Blues"], NOT_BLOCKED)  # the list holds it: still shown
        self.assertEqual((name, rows[0][-1], len(rows[0])), ("Подсказки", "В поиске с", len(finder.SUGGEST_WIDTHS)))
        marked = [r for r in rows[1:] if r[-1]]
        self.assertEqual([(r[0], r[-1]) for r in marked], [("swamp blues", finder.label(finder.stamp(AT))[:10])])
        self.assertEqual(len(rows) - 1, finder.SUGGEST_TOP + 1)
        self.assertTrue(all(len(r) == len(rows[0]) for r in rows))


class MergeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def store(self, *terms):
        with closing(sqlite3.connect(self.folder / "finder.db")) as con, con:
            finder.prepare(con)
            for n, term in enumerate(terms):
                con.execute("INSERT INTO auto_keys VALUES (?, ?, 3, 4.0, 20000)", (term, "2026-10-0%dT00:00:00+00:00" % (n + 1)))

    def test_no_database_no_auto_keys(self):
        self.assertEqual(finder.auto_keys_of(self.folder, ["a"]), [])

    def test_an_old_database_gets_the_table_and_gives_nothing(self):
        with closing(sqlite3.connect(self.folder / "finder.db")) as con, con:
            con.execute("CREATE TABLE runs (run_at TEXT PRIMARY KEY, complete INTEGER NOT NULL)")
        self.assertEqual(finder.auto_keys_of(self.folder, ["a"]), [])

    def test_stored_terms_come_oldest_first_without_those_the_list_has(self):
        self.store("swamp blues", "тёмный блюз", "delta blues")
        self.assertEqual(finder.auto_keys_of(self.folder, ["a", "Темный Блюз"]), ["swamp blues", "delta blues"])

    def test_main_searches_the_stored_terms_with_the_owners_phrases(self):
        (self.folder / ".env").write_text("YT_API_KEY=k\n", encoding="utf-8")
        (self.folder / "keywords.txt").write_text("lofi\n", encoding="utf-8")
        self.store("swamp blues")
        stats = {"keywords": 2, "crawled": 0, "table": True, "anomalies": 0, "new": 0, "channels": 0, "videos": 0,
                 "qualified": 0, "tabs": [0] * 4, "banned": 0, "quota_hit": False, "recent": False, "idle": False, "stale": False}
        with (mock.patch.object(finder, "BASE", self.folder), mock.patch.object(finder, "API_KEY", None),
              mock.patch.object(finder, "SHEETS_URL", None), mock.patch.object(finder, "SHEETS_TOKEN", None),
              mock.patch.object(finder.logging, "basicConfig"), mock.patch.object(finder.logging, "FileHandler"),
              mock.patch.object(finder, "log_scorecard"), mock.patch.object(finder, "log_spend"),
              mock.patch.object(finder, "run", return_value=stats) as run):
            finder.main()
        self.assertEqual(run.call_args.args[0], ["lofi", "swamp blues"])

    def test_the_stored_terms_are_never_sent_to_the_lists_tab_of_the_sheet(self):
        (self.folder / ".env").write_text("YT_API_KEY=k\nSHEETS_WEBHOOK_URL=https://script.google.com/x\n"
                                          "SHEETS_WEBHOOK_TOKEN=T\n", encoding="utf-8")
        (self.folder / "keywords.txt").write_text("lofi\n", encoding="utf-8")
        self.store("swamp blues")
        sent = []

        def urlopen(request, timeout=None):
            sent.append(request.data.decode())
            return io.BytesIO(b"ok")

        stats = {"keywords": 2, "crawled": 0, "table": True, "anomalies": 0, "new": 0, "channels": 0, "videos": 0,
                 "qualified": 0, "tabs": [0] * 4, "banned": 0, "quota_hit": False, "recent": False, "idle": False, "stale": False}
        with (mock.patch.object(finder, "BASE", self.folder), mock.patch.object(finder, "API_KEY", None),
              mock.patch.object(finder, "SHEETS_URL", None), mock.patch.object(finder, "SHEETS_TOKEN", None),
              mock.patch.object(finder.logging, "basicConfig"), mock.patch.object(finder.logging, "FileHandler"),
              mock.patch.object(finder, "log_scorecard"), mock.patch.object(finder, "log_spend"),
              mock.patch.object(finder.urllib.request, "urlopen", urlopen),
              mock.patch.object(finder, "start_sync"),  # the .env has a Sheet: no real sync process may start
              mock.patch.object(finder, "run", return_value=stats) as run):
            finder.main()
        self.assertEqual(run.call_args.args[0], ["lofi", "swamp blues"])
        (body,) = sent  # the one write the tab sees: the read of the owner's lists, which the merge comes after
        self.assertIn("lofi", body)
        self.assertNotIn("swamp blues", body)


class RunTests(T.RunCase):
    """A whole run on the fake API of RunCase: two anomaly channels (C_new, C_young) share the tag "western gothic"."""

    def setUp(self):
        super().setUp()
        for video in ("v_new", "v_young"):
            self.fake.videos[video]["snippet"]["tags"] = ["western gothic", "gothic"]
        for name, value in (("AUTO_KEYS_MIN_CHANNELS", 2), ("AUTO_KEYS_MIN_LIFT", 0.0), ("AUTO_KEYS_MIN_VIEWS", 0)):
            patcher = mock.patch.object(finder, name, value)  # the fake has two channels, 2500 and 1800 views: the defaults need more
            patcher.start()
            self.addCleanup(patcher.stop)

    def auto(self):
        return self.query("SELECT term, added_at, anomaly_channels, median_views FROM auto_keys")

    def test_a_run_adds_a_term_and_logs_one_line(self):
        with self.assertLogs("finder", level="INFO") as logs:
            self.run_finder(["a"], T.NOW)
        lines = [r.getMessage() for r in logs.records if r.getMessage().startswith("Авто-ключи")]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0], "Авто-ключи в поиске (1): gothic; новые в этом запуске: gothic " + REMOVE)  # "western gothic" has the same channels: once
        self.assertEqual(self.auto(), [{"term": "gothic", "added_at": finder.stamp(T.NOW), "anomaly_channels": 2, "median_views": 2150}])  # the median of 2500 and 1800

    def test_auto_keys_off_adds_nothing(self):
        with mock.patch.object(finder, "AUTO_KEYS", False), self.assertLogs("finder", level="INFO") as logs:
            self.run_finder(["a"], T.NOW)
        self.assertFalse([r for r in logs.records if r.getMessage().startswith("Авто-ключи")])
        self.assertEqual(self.auto(), [])

    def test_an_auto_key_does_not_break_the_20_hour_pause_but_a_new_manual_phrase_does(self):
        self.run_finder(["a"], T.NOW)
        searched = len(self.searches())
        self.run_finder(["a", "gothic"], T.NOW + timedelta(hours=3))  # "gothic" is new to the planner, but it is an auto key
        self.assertEqual(len(self.searches()), searched)
        self.run_finder(["a", "gothic", "zzz"], T.NOW + timedelta(hours=3))  # the owner's own new phrase starts a run
        self.assertEqual(self.searches()[searched:], ["gothic", "zzz"])

    def test_the_next_full_run_probes_the_auto_key_for_30_days(self):
        self.run_finder(["a"], T.NOW)
        self.run_finder(["a", "gothic"], T.LATER)
        window = self.funnel()["gothic"]
        self.assertEqual((window["probe"], window["window_to"]), (1, finder.stamp(T.LATER - timedelta(hours=finder.INDEX_LAG_HOURS))))
        self.assertEqual(datetime.fromisoformat(window["window_to"]) - datetime.fromisoformat(window["window_from"]),
                         timedelta(days=finder.FIRST_WINDOW_DAYS))

    def test_a_key_the_owner_black_lists_is_not_searched(self):
        self.run_finder(["a"], T.NOW)
        stats = self.run_finder(["a", "gothic"], T.LATER, blacklist=["gothic"])
        self.assertEqual(stats["skipped_keywords"], 1)
        self.assertNotIn("gothic", self.searches())
        self.assertEqual([r["term"] for r in self.auto()], ["gothic"])  # still stored, never searched; nothing re-adds it


if __name__ == "__main__":
    unittest.main()
