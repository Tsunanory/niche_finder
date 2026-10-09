import importlib
import sqlite3
import unittest
from datetime import datetime
from unittest.mock import patch


def database():
    con = sqlite3.connect(":memory:")
    con.execute("""CREATE TABLE suggest_hits (
        run_at TEXT NOT NULL, term TEXT NOT NULL, channel_id TEXT NOT NULL, anomaly INTEGER NOT NULL,
        PRIMARY KEY (run_at, term, channel_id))""")
    con.execute("""CREATE TABLE snapshots (
        run_at TEXT NOT NULL, channel_id TEXT NOT NULL, url TEXT NOT NULL,
        PRIMARY KEY (run_at, channel_id))""")
    return con


def hit(con, run_at, term, channel_id, anomaly):
    con.execute("INSERT INTO suggest_hits VALUES (?, ?, ?, ?)", (run_at, term, channel_id, anomaly))


def function(name):
    try:
        return getattr(importlib.import_module("part_suggest"), name, None)
    except ImportError:
        return None


class CandidateTermsTests(unittest.TestCase):
    def test_normalizes_valid_tags_and_drops_noise(self):
        candidate_terms = function("candidate_terms")
        self.assertIsNotNone(candidate_terms, "candidate_terms must exist")
        if candidate_terms is None:
            return

        got = candidate_terms({
            "channel_title": "My Channel",
            "tags": [
                "“#WESTERN   Gothic!”", "dark americana", "тёмная америка", "country music", "abc",
                "x" * 40, "dark outlaw country ambient",
                "my   channel", "ab", "x" * 41, "dark outlaw country ambient music",
                "music mix", "the and", "123456", "2024",
            ],
        })

        self.assertEqual(got, {"western gothic", "dark americana", "тёмная америка", "country music", "abc",
                               "x" * 40, "dark outlaw country ambient"})
        self.assertEqual(candidate_terms({"channel_title": "My Channel"}), set())


class SuggestRowsTests(unittest.TestCase):
    def test_keeps_only_qualified_channels_for_terms_seeded_by_anomalies(self):
        suggest_rows = function("suggest_rows")
        self.assertIsNotNone(suggest_rows, "suggest_rows must exist")
        if suggest_rows is None:
            return

        videos = {
            **{f"a{i}": {"channel_id": "anomaly", "bucket": "qualified", "tags": ["#Western Gothic"]}
               for i in range(5)},
            "ordinary": {"channel_id": "ordinary", "bucket": "qualified", "tags": ["western gothic"]},
            "ordinary_only": {"channel_id": "ordinary_only", "bucket": "qualified", "tags": ["country music"]},
            "too_short": {"channel_id": "too_short", "bucket": "too_short", "tags": ["western gothic"]},
        }
        run_at = "2026-10-01T12:00:00+00:00"

        got = suggest_rows(videos, {"anomaly"}, run_at)

        self.assertEqual(got, [
            (run_at, "western gothic", "anomaly", 1),
            (run_at, "western gothic", "ordinary", 0),
        ])


class SuggestionsTests(unittest.TestCase):
    def test_counts_distinct_channels_in_the_inclusive_14_day_window(self):
        suggestions = function("suggestions")
        self.assertIsNotNone(suggestions, "suggestions must exist")
        if suggestions is None:
            return
        con = database()
        self.addCleanup(con.close)
        for row in (
            ("2026-09-25T12:00:00+00:00", "western gothic", "a1", 1),
            ("2026-10-01T12:00:00+00:00", "western gothic", "a1", 0),
            ("2026-10-02T12:00:00+00:00", "western gothic", "a2", 1),
            ("2026-10-02T12:00:00+00:00", "western gothic", "o1", 0),
            ("2026-10-03T12:00:00+00:00", "western gothic", "o1", 0),
            ("2026-10-02T12:00:00+00:00", "single anomaly", "a3", 1),
            ("2026-10-10T12:00:00+00:00", "future term", "a4", 1),
            ("2026-10-10T12:00:00+00:00", "future term", "a5", 1),
            ("2026-09-24T12:00:00+00:00", "old term", "a6", 1),
            ("2026-09-24T12:00:00+00:00", "old term", "a7", 1),
        ):
            hit(con, *row)

        got = suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), [], lambda term: False)

        self.assertEqual([(r["term"], r["anomaly_channels"], r["channels"], r["share"]) for r in got], [
            ("western gothic", 2, 3, 2 / 3),
        ])

    def test_filters_existing_phrase_substrings_and_blocked_terms_directionally(self):
        suggestions = function("suggestions")
        self.assertIsNotNone(suggestions, "suggestions must exist")
        if suggestions is None:
            return
        con = database()
        self.addCleanup(con.close)
        for term in ("country", "outlaw country", "dark outlaw country", "blocked style"):
            hit(con, "2026-10-09T12:00:00+00:00", term, "a1", 1)
            hit(con, "2026-10-09T12:00:00+00:00", term, "a2", 1)

        got = suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), ["OUTLAW COUNTRY"],
                          lambda term: term == "blocked style")

        self.assertEqual({r["term"] for r in got}, {"dark outlaw country"})

    def test_ranks_counts_then_share_then_term_and_limits_to_twenty(self):
        suggestions = function("suggestions")
        self.assertIsNotNone(suggestions, "suggestions must exist")
        if suggestions is None:
            return
        con = database()
        self.addCleanup(con.close)
        run_at = "2026-10-09T12:00:00+00:00"
        for channel_id in ("a1", "a2", "a3"):
            hit(con, run_at, "high", channel_id, 1)
        hit(con, run_at, "high", "ordinary", 0)
        for term in ("full", "alpha", "beta", *(f"term {i:02d}" for i in range(18))):
            hit(con, run_at, term, "a1", 1)
            hit(con, run_at, term, "a2", 1)
        for channel_id in ("a1", "a2"):
            hit(con, run_at, "lower", channel_id, 1)
        hit(con, run_at, "lower", "o1", 0)
        hit(con, run_at, "lower", "o2", 0)

        got = suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)

        self.assertEqual(len(got), 20)
        self.assertEqual([r["term"] for r in got[:4]], ["high", "alpha", "beta", "full"])
        self.assertEqual(got[-1]["term"], "term 15")

    def test_sorts_same_anomaly_count_by_share_then_term(self):
        suggestions = function("suggestions")
        self.assertIsNotNone(suggestions, "suggestions must exist")
        if suggestions is None:
            return
        con = database()
        self.addCleanup(con.close)
        run_at = "2026-10-09T12:00:00+00:00"
        for term in ("z more share", "alpha", "beta", "z less share"):
            hit(con, run_at, term, "a1", 1)
            hit(con, run_at, term, "a2", 1)
        for term in ("alpha", "beta", "z less share"):
            hit(con, run_at, term, "o1", 0)
            hit(con, run_at, term, "o2", 0)

        got = suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)

        self.assertEqual([r["term"] for r in got], ["z more share", "alpha", "beta", "z less share"])

    def test_added_uses_oldest_hit_on_the_retained_30_day_boundary(self):
        suggestions = function("suggestions")
        self.assertIsNotNone(suggestions, "suggestions must exist")
        if suggestions is None:
            return
        con = database()
        self.addCleanup(con.close)
        for row in (
            ("2026-09-08T12:00:00+00:00", "western gothic", "stale", 1),
            ("2026-09-09T12:00:00+00:00", "western gothic", "first", 0),
            ("2026-10-08T12:00:00+00:00", "western gothic", "a1", 1),
            ("2026-10-09T12:00:00+00:00", "western gothic", "a2", 1),
            ("2026-10-10T12:00:00+00:00", "western gothic", "future", 1),
        ):
            hit(con, *row)

        with patch("finder.label", side_effect=lambda run_at: run_at.replace("T", " ")):
            got = suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), [], lambda term: False)

        self.assertEqual(got[0]["added"], "2026-09-09")

    def test_added_stays_the_same_on_a_later_day_while_the_hit_is_retained(self):
        suggestions = function("suggestions")
        self.assertIsNotNone(suggestions, "suggestions must exist")
        if suggestions is None:
            return
        con = database()
        self.addCleanup(con.close)
        for row in (
            ("2026-09-19T12:00:00+00:00", "western gothic", "first", 0),
            ("2026-10-08T12:00:00+00:00", "western gothic", "a1", 1),
            ("2026-10-09T12:00:00+00:00", "western gothic", "a2", 1),
        ):
            hit(con, *row)

        with patch("finder.label", side_effect=lambda run_at: run_at.replace("T", " ")):
            first = suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), [], lambda term: False)
            later = suggestions(con, datetime.fromisoformat("2026-10-10T12:00:00+00:00"), [], lambda term: False)

        self.assertEqual(first[0]["added"], "2026-09-19")
        self.assertEqual(later[0]["added"], "2026-09-19")

    def test_example_uses_latest_snapshot_for_a_recent_anomaly_channel(self):
        suggestions = function("suggestions")
        self.assertIsNotNone(suggestions, "suggestions must exist")
        if suggestions is None:
            return
        con = database()
        self.addCleanup(con.close)
        hit(con, "2026-10-08T12:00:00+00:00", "western gothic", "a1", 1)
        hit(con, "2026-10-09T12:00:00+00:00", "western gothic", "a2", 1)
        con.executemany("INSERT INTO snapshots VALUES (?, ?, ?)", [
            ("2026-10-04T12:00:00+00:00", "a1", "https://example.test/a1-old"),
            ("2026-10-05T12:00:00+00:00", "a1", "https://example.test/a1-new"),
            ("2026-10-05T12:00:00+00:00", "a2", "https://example.test/a2-new"),
            ("2026-10-10T12:00:00+00:00", "a2", "https://example.test/future"),
            ("2026-10-08T12:00:00+00:00", "other", "https://example.test/other"),
        ])

        got = suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), [], lambda term: False)

        self.assertEqual(got[0]["example_url"], "https://example.test/a1-new")


class SuggestSheetTests(unittest.TestCase):
    def test_writes_date_after_term_and_formats_share_as_percent(self):
        suggest_sheet_of = function("suggest_sheet_of")
        self.assertIsNotNone(suggest_sheet_of, "suggest_sheet_of must exist")
        if suggest_sheet_of is None:
            return
        con = database()
        self.addCleanup(con.close)
        run_at = "2026-10-09T12:00:00+00:00"
        hit(con, run_at, "western gothic", "a1", 1)
        hit(con, run_at, "western gothic", "a2", 1)

        with patch("finder.label", side_effect=lambda value: value.replace("T", " ")):
            got = suggest_sheet_of(con, datetime.fromisoformat(run_at), [], lambda term: False)

        self.assertEqual(got, (
            "Подсказки",
            [32, 14, 18, 13, 15, 45],
            [
                ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных",
                 "Пример канала"],
                ["western gothic", "2026-10-09", 2, 2, "100%", ""],
            ],
        ))
        self.assertLessEqual(len(got[2]) - 1, 20)

    def test_empty_hits_return_only_the_header(self):
        suggest_sheet_of = function("suggest_sheet_of")
        self.assertIsNotNone(suggest_sheet_of, "suggest_sheet_of must exist")
        if suggest_sheet_of is None:
            return
        con = database()
        self.addCleanup(con.close)

        got = suggest_sheet_of(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), [], lambda term: False)

        self.assertEqual(got, (
            "Подсказки",
            [32, 14, 18, 13, 15, 45],
            [["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных",
              "Пример канала"]],
        ))


class RealisticSuggestionsTests(unittest.TestCase):
    def test_suggests_only_shared_anomaly_tags_in_a_realistic_run(self):
        suggest_rows = function("suggest_rows")
        suggestions = function("suggestions")
        self.assertIsNotNone(suggest_rows, "suggest_rows must exist")
        self.assertIsNotNone(suggestions, "suggestions must exist")
        if suggest_rows is None or suggestions is None:
            return
        run_at = "2026-10-09T12:00:00+00:00"
        videos = {
            **{f"anomaly_video_{i}": {
                "channel_id": f"anomaly_{i}", "bucket": "qualified", "tags": ["western gothic", "dark americana"],
                "channel_title": f"Anomaly {i}",
            } for i in range(3)},
            **{f"ordinary_video_{i}": {
                "channel_id": f"ordinary_{i}", "bucket": "qualified", "tags": ["relaxing music", "country music"],
                "channel_title": f"Ordinary {i}",
            } for i in range(20)},
        }
        qualified = [video for video in videos.values() if video["bucket"] == "qualified"]
        without_tags = [video for video in qualified if not video.get("tags")]
        self.assertEqual((len(qualified), len(without_tags)), (23, 0))
        con = database()
        self.addCleanup(con.close)
        con.executemany("INSERT INTO suggest_hits VALUES (?, ?, ?, ?)",
                        suggest_rows(videos, {f"anomaly_{i}" for i in range(3)}, run_at))

        with patch("finder.label", side_effect=lambda value: value.replace("T", " ")):
            got = suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)

        self.assertEqual([row["term"] for row in got], ["dark americana", "western gothic"])
        self.assertEqual([(row["anomaly_channels"], row["channels"], row["share"]) for row in got],
                         [(3, 3, 1.0), (3, 3, 1.0)])

    def test_qualified_videos_with_missing_or_empty_tags_add_no_rows(self):
        suggest_rows = function("suggest_rows")
        self.assertIsNotNone(suggest_rows, "suggest_rows must exist")
        if suggest_rows is None:
            return
        videos = {
            "missing": {"channel_id": "a1", "bucket": "qualified"},
            "empty": {"channel_id": "a2", "bucket": "qualified", "tags": []},
        }
        no_tag_count = sum(not video.get("tags") for video in videos.values())

        got = suggest_rows(videos, {"a1", "a2"}, "2026-10-09T12:00:00+00:00")

        self.assertEqual((len(videos), no_tag_count), (2, 2))
        self.assertEqual(got, [])


if __name__ == "__main__":
    unittest.main()
