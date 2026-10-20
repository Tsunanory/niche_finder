"""Tests for rulebase/atoms/meta.py (atoms_meta.csv, contract 02 §4.1). Synthetic data only — made-up ids and titles.

python3 -m unittest discover -s rulebase/atoms -p 'test_meta.py' -v
"""
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import meta


def up(vid, published, **kw):
    u = {"id": vid, "title": "Jazz Mix", "published": published, "duration": 3600, "views": 100, "likes": 1, "comments": 0,
         "category": "10", "tags": ["a", "b"], "description": "", "live": None, "thumb": f"https://example.test/{vid}.jpg"}
    u.update(kw)
    return u


class RowAtoms(unittest.TestCase):
    def test_age_is_a_float_not_timedelta_days(self):
        self.assertEqual(meta.age_days("2026-10-08T01:30:00Z"), 7.5)

    def test_flags_window_hit_and_vpd(self):
        f = meta.flags(up("v", "2026-10-08T01:30:00Z", views=10000))
        self.assertEqual((f["age_days"], f["eligible"], f["window"], f["hit"], f["vpd"], f["premiere"]), (7.5, 1, 1, 1, 1333.333, 0))
        self.assertEqual(meta.flags(up("v", "2026-10-08T01:30:00Z", views=9999))["hit"], 0)

    def test_window_edges_are_inclusive_and_outside_has_no_verdict(self):
        self.assertEqual(meta.flags(up("v", "2026-10-08T13:30:00Z"))["window"], 1)   # exactly 7.0 d
        self.assertEqual(meta.flags(up("v", "2026-09-15T13:30:00Z"))["window"], 1)   # exactly 30.0 d
        for pub in ("2026-10-08T14:30:00Z", "2026-09-15T12:30:00Z"):                 # 6.96 d, 30.04 d
            f = meta.flags(up("v", pub, views=50000))
            self.assertEqual((f["window"], f["hit"]), (0, ""))

    def test_age_below_zero_has_no_hit_and_no_vpd(self):
        f = meta.flags(up("v", "2026-10-16T00:00:00Z", views=50000))
        self.assertEqual((f["hit"], f["vpd"]), ("", ""))

    def test_vpd_needs_one_day(self):
        self.assertEqual(meta.flags(up("v", "2026-10-15T01:30:00Z"))["vpd"], "")      # 0.5 d
        self.assertEqual(meta.flags(up("v", "2026-10-14T13:30:00Z", views=100))["vpd"], 100.0)

    def test_eligible_needs_category_10_string_and_20_minutes(self):
        self.assertEqual(meta.flags(up("v", "2026-10-05T13:30:00Z", category="22"))["eligible"], 0)
        self.assertEqual(meta.flags(up("v", "2026-10-05T13:30:00Z", duration=1199))["eligible"], 0)
        self.assertEqual(meta.flags(up("v", "2026-10-05T13:30:00Z", duration=1200))["eligible"], 1)
        self.assertEqual(meta.flags(up("v", "2026-10-05T13:30:00Z", category="22", views=50000))["hit"], "")

    def test_premiere_is_a_non_null_live_dict(self):
        self.assertEqual(meta.flags(up("v", "2026-10-05T13:30:00Z", live={"actualStartTime": "x"}))["premiere"], 1)
        self.assertEqual(meta.flags(up("v", "2026-10-05T13:30:00Z"))["premiere"], 0)

    def test_chapters(self):
        self.assertEqual(meta.chapters("intro\n0:00 One\n12:34 Two\n1:02:03 Three"), (1, 3))
        self.assertEqual(meta.chapters("00:00 One\n03:00 Two\n06:00 Three\n09:00 Four"), (1, 4))
        self.assertEqual(meta.chapters("0:00:00 One\n0:03:00 Two\n0:06:00 Three"), (1, 3))
        self.assertEqual(meta.chapters("1:00 One\n2:00 Two\n3:00 Three"), (0, ""))        # first is not 0:00
        self.assertEqual(meta.chapters("0:00 One\n3:00 Two"), (0, ""))                    # only 2
        self.assertEqual(meta.chapters("0:00 One\nlunch at 12:34 PM\n12:34 PM lunch\n2021 best of\n1999: hits"), (0, ""))
        self.assertEqual(meta.chapters("0:00 One\n12:34 PM lunch\n3:00 Two\n6:00 Three"), (1, 3))  # PM line not counted
        self.assertEqual(meta.chapters("0:00 One\n3:00 Two\n6:99 bad\n9:00 Three"), (1, 3))        # bad seconds ignored
        self.assertEqual(meta.chapters(""), (0, ""))
        self.assertEqual(meta.chapters(None), (0, ""))

    def test_title_template_merges_numbers(self):
        self.assertEqual(meta.title_template("Quiet Piano Vol.51  Night"), "quiet piano vol.# night")
        self.assertEqual(meta.title_template("quiet piano vol.7 night"), "quiet piano vol.# night")
        self.assertEqual(meta.title_template("Best of 2026 | 3 Hours"), "best of # | # hours")

    def test_title_has_year(self):
        self.assertEqual([meta.title_has_year(t) for t in ("Best of 2026", "Christmas 1950 at the Grand Hotel", "Vol.51", "1950s Jazz", "Top 100")],
                         [1, 1, 0, 0, 0])

    def test_vocal_hint(self):
        self.assertEqual(meta.vocal_hint("Piano Only - No Vocals"), "instrumental")
        self.assertEqual(meta.vocal_hint("Soft Instrumental Jazz"), "instrumental")
        self.assertEqual(meta.vocal_hint("Instrumental with lyrics video"), "")
        self.assertEqual(meta.vocal_hint("Soul feat. Someone"), "vocal")
        self.assertEqual(meta.vocal_hint("Best Songs (Lyrics)"), "vocal")
        self.assertEqual(meta.vocal_hint("Quiet Mix"), "")


def write_inputs(d):
    d = Path(d)
    chans = [
        {"channel_id": "UCtestA", "uploads": [
            up("vidA1", "2026-10-05T13:30:00Z", title="Quiet Piano Vol.51 - No Vocals 2026", views=12000, likes=100, comments=5,
               description="0:00 One\n3:00 Two\n6:00 Three"),
            up("vidA2", "2026-10-06T13:30:00Z", title="Jazz Mix", views=500, likes=None, comments=None,
               live={"actualStartTime": "x"}, description="reading nook and study"),
            up("vidA3", "2026-10-14T13:30:00Z", views=100),
            up("vidA4", "2026-10-05T13:30:00Z", category="22", views=50000)]},
        {"channel_id": "UCtestB", "uploads": [
            up("vidB1", "2026-10-16T00:00:00Z", duration=1200, views=5),
            up("vidB2", "2026-10-05T13:30:00Z", duration=600)]},
        {"channel_id": "UCtestX", "uploads": [up("vidX1", "2026-10-05T13:30:00Z")]}]  # not in the classification
    (d / "uploads.jsonl").write_text("\n".join(json.dumps(c) for c in chans))
    with (d / "cls.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["channel_id", "title", "url", "canonical_niche", "decision_group", "source_basis", "target_status",
                    "content_origin_label", "ai_disclosure_status", "notes"])
        w.writerow(["UCtestA", "t", "u", "canon_one", "lane_one", "b", "target", "ai_original", "x", "n"])
        w.writerow(["UCtestB", "t", "u", "canon_two", "lane_two", "b", "outside_target", "covers", "x", "n"])
    (d / "labels.json").write_text(json.dumps({"channels": {
        "UCtestA": {"vocal": "instrumental", "persona": False, "season_theme": "none"},
        "UCtestB": {"vocal": "vocal", "persona": True}}}))
    return str(d / "uploads.jsonl"), str(d / "cls.csv"), str(d / "labels.json")


SYNTH_EXPECTED = {"uploads": 6, "eligible": 4, "window": 2, "hits": 1, "channels_with_window": 1, "lanes": 2,
                  "premiere_window": 1, "premiere_hits": 0, "target_hits": 1, "target_window": 2,
                  "replicable_hits": 1, "replicable_window": 2, "allcat_hits": 2, "allcat_window": 3}


class Build(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.d = Path(self._tmp.name)
        self.up, self.cls, self.lab = write_inputs(self.d)
        self.out = self.d / "out" / "atoms_meta.csv"

    def tearDown(self):
        self._tmp.cleanup()

    def read(self):
        with self.out.open(newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_header_is_the_32_contract_columns_and_has_no_title(self):
        rows = meta.load_rows(self.up, self.cls, self.lab)
        meta.write_csv(rows, self.out)
        self.assertEqual(self.out.read_text().splitlines()[0], (
            "video_id,channel_id,lane,canonical_niche,target,content_origin,vocal_label,persona_label,published,age_days,"
            "duration_s,views,likes,comments,vpd,eligible,window,hit,premiere,title_len,title_has_year,title_template,"
            "season,function,mood,vocal_hint,has_chapters,track_count,tracks_source,desc_len,tags_count,thumb_url"))
        self.assertEqual(len(meta.COLUMNS), 32)
        self.assertNotIn("title", meta.COLUMNS)
        self.assertEqual([p.name for p in self.out.parent.iterdir()], ["atoms_meta.csv"])  # no .tmp left behind

    def test_rows_join_classification_and_labels_and_drop_unclassified_channels(self):
        meta.write_csv(meta.load_rows(self.up, self.cls, self.lab), self.out)
        by = {r["video_id"]: r for r in self.read()}
        self.assertEqual(sorted(by), ["vidA1", "vidA2", "vidA3", "vidA4", "vidB1", "vidB2"])
        a1, b1 = by["vidA1"], by["vidB1"]
        self.assertEqual((a1["lane"], a1["canonical_niche"], a1["target"], a1["content_origin"], a1["vocal_label"], a1["persona_label"]),
                         ("lane_one", "canon_one", "target", "ai_original", "instrumental", "0"))
        self.assertEqual((b1["lane"], b1["target"], b1["content_origin"], b1["vocal_label"], b1["persona_label"]),
                         ("lane_two", "outside_target", "covers", "vocal", "1"))

    def test_row_values(self):
        meta.write_csv(meta.load_rows(self.up, self.cls, self.lab), self.out)
        by = {r["video_id"]: r for r in self.read()}
        a1, a2 = by["vidA1"], by["vidA2"]
        self.assertEqual((a1["age_days"], a1["duration_s"], a1["views"], a1["likes"], a1["comments"]), ("10.0", "3600", "12000", "100", "5"))
        self.assertEqual((a1["eligible"], a1["window"], a1["hit"], a1["premiere"]), ("1", "1", "1", "0"))
        self.assertEqual((a1["has_chapters"], a1["track_count"], a1["tracks_source"]), ("1", "3", "desc"))
        self.assertEqual((a1["title_template"], a1["title_has_year"], a1["vocal_hint"], a1["tags_count"]), ("quiet piano vol.# - no vocals #", "1", "instrumental", "2"))
        self.assertEqual((a1["title_len"], a1["desc_len"]), (str(len("Quiet Piano Vol.51 - No Vocals 2026")), str(len("0:00 One\n3:00 Two\n6:00 Three"))))
        self.assertEqual(a1["thumb_url"], "https://example.test/vidA1.jpg")
        self.assertEqual((a2["likes"], a2["comments"], a2["hit"], a2["premiere"]), ("", "", "0", "1"))  # null counters -> ""
        self.assertEqual((a2["has_chapters"], a2["track_count"], a2["tracks_source"]), ("0", "", ""))
        self.assertEqual((by["vidA3"]["window"], by["vidA3"]["hit"], by["vidA3"]["vpd"]), ("0", "", "100.0"))
        self.assertEqual((by["vidA4"]["eligible"], by["vidA4"]["hit"]), ("0", ""))
        self.assertEqual((by["vidB1"]["eligible"], by["vidB1"]["window"], by["vidB1"]["hit"], by["vidB1"]["vpd"]), ("1", "0", "", ""))

    def test_age_days_is_not_rounded_so_a_just_under_5_day_gap_survives_the_csv(self):
        # S3/S4/S9 rebuild the pair rule (|delta age| <= 5) from this column; rounding to 4 decimals turned 4.99997 into 5.0
        cls = {"decision_group": "l", "canonical_niche": "c", "target_status": "t", "content_origin_label": "o"}
        a = meta.row_for(up("vidP1", "2026-10-05T13:30:00Z"), "UCtestA", cls, {})            # exactly 10 days old
        b = meta.row_for(up("vidP2", "2026-09-30T13:30:03Z"), "UCtestA", cls, {})            # 10 d + 431,997 s -> 14.99996528 d
        meta.write_csv([a, b], self.out)
        got = {r["video_id"]: float(r["age_days"]) for r in self.read()}
        self.assertEqual(got["vidP2"], meta.age_days("2026-09-30T13:30:03Z"))                 # exact float round trip
        self.assertLess(got["vidP2"] - got["vidP1"], 5.0)
        self.assertGreater(got["vidP2"] - got["vidP1"], 4.9999)

    def test_axes_use_the_title_only(self):
        meta.write_csv(meta.load_rows(self.up, self.cls, self.lab), self.out)
        a2 = {r["video_id"]: r for r in self.read()}["vidA2"]   # description says "reading nook and study", title is "Jazz Mix"
        self.assertEqual((a2["season"], a2["function"], a2["mood"]), ("", "", ""))

    def test_axes_columns_are_semicolon_joined_in_section_6_order(self):
        r = meta.row_for(up("vidZ", "2026-10-05T13:30:00Z", title="Rainy Night Jazz for Studying in Autumn"), "UCtestA",
                         {"decision_group": "l", "canonical_niche": "c", "target_status": "t", "content_origin_label": "o"}, {})
        self.assertEqual((r["season"], r["function"]), ("autumn", "study;late_night;rain_cozy"))

    def test_measured_matches_the_hand_count(self):
        self.assertEqual(meta.measured(meta.load_rows(self.up, self.cls, self.lab)), SYNTH_EXPECTED)

    def test_main_prints_the_expected_table_first_and_writes_when_it_matches(self):
        buf = io.StringIO()
        with mock.patch.object(meta, "EXPECTED", SYNTH_EXPECTED), contextlib.redirect_stdout(buf):
            rc = meta.main(["build", "--uploads", self.up, "--classification", self.cls, "--labels", self.lab, "--out", str(self.out)])
        self.assertEqual(rc, 0)
        self.assertTrue(self.out.exists())
        self.assertIn("xpected", buf.getvalue().splitlines()[0])
        self.assertNotIn("DIFF", buf.getvalue())

    def test_main_exits_1_and_writes_nothing_when_a_number_differs(self):
        buf = io.StringIO()
        with mock.patch.object(meta, "EXPECTED", dict(SYNTH_EXPECTED, hits=2)), contextlib.redirect_stdout(buf):
            rc = meta.main(["build", "--uploads", self.up, "--classification", self.cls, "--labels", self.lab, "--out", str(self.out)])
        self.assertEqual(rc, 1)
        self.assertFalse(self.out.exists())
        self.assertIn("DIFF", buf.getvalue())


class Stats(unittest.TestCase):
    def test_stats_counts_by_hand(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "m.csv"
            base = {c: "" for c in meta.COLUMNS}
            rows = [dict(base, video_id="a", lane="L1", eligible="1", window="1", hit="1", season="autumn", function="sleep;study", has_chapters="1"),
                    dict(base, video_id="b", lane="L1", eligible="1", window="1", hit="0", season="autumn", has_chapters="0"),
                    dict(base, video_id="c", lane="L1", eligible="1", window="0", hit="", has_chapters="1"),
                    dict(base, video_id="d", lane="L2", eligible="0", window="0", hit=""),
                    dict(base, video_id="e", lane="L2", eligible="1", window="1", hit="0", mood="calm")]
            with p.open("w", newline="") as f:
                w = csv.DictWriter(f, meta.COLUMNS)
                w.writeheader()
                w.writerows(rows)
            s = meta.stats(p)
        self.assertEqual(s["lanes"], {"L1": {"videos": 3, "eligible": 3, "window": 2, "hits": 1, "chapters": 2},
                                      "L2": {"videos": 2, "eligible": 1, "window": 1, "hits": 0, "chapters": 0}})
        self.assertEqual(s["window_n"], 3)
        self.assertEqual(s["tags"][:3], [("autumn", 2), ("calm", 1), ("sleep", 1)])  # n desc, then name
        self.assertEqual(s["axis_any"], {"season": 2, "function": 1, "mood": 1})


if __name__ == "__main__":
    unittest.main()
