import contextlib
import csv
import http.server
import io
import json
import os
import re
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import watch

FIX = Path(__file__).parent / "fixtures" / "watch"


def fixture(name):
    return (FIX / name).read_text()


def page(player, data):
    """Build a tiny synthetic watch page from two dicts."""
    return ("<script>var ytInitialPlayerResponse = %s;</script><script>var ytInitialData = %s;</script>"
            % (json.dumps(player), json.dumps(data)))


def heat_data(scores, step_ms=1000):
    markers = [{"startMillis": str(i * step_ms), "durationMillis": str(step_ms), "intensityScoreNormalized": v}
               for i, v in enumerate(scores)]
    return {"frameworkUpdates": {"entityBatchUpdate": {"mutations": [
        {"payload": {"macroMarkersListEntity": {"markersList": {"markerType": "MARKER_TYPE_HEATMAP", "markers": markers}}}}]}}}


class ParserTest(unittest.TestCase):
    def test_extract_json_basic_and_missing(self):
        self.assertEqual(watch.extract_json('var a = {"x": {"y": 1}}; var b = 2;', "a"), {"x": {"y": 1}})
        self.assertIsNone(watch.extract_json("var b = 2;", "a"))

    def test_extract_json_braces_inside_strings(self):
        self.assertEqual(watch.extract_json('var a = {"x": "}{ \\" }"}; var z = 1;', "a"), {"x": '}{ " }'})

    def test_extract_json_skips_non_object(self):
        self.assertEqual(watch.extract_json('var a = null; window.a = {"k": 1};', "a"), {"k": 1})

    def test_heat_and_player_chapters_win(self):
        p = watch.parse_page(fixture("heat_chapters.html"))
        self.assertTrue(p["ok"])
        self.assertEqual(len(p["heat"]), 12)
        self.assertEqual(p["heat"][0], (0, 50000, 0.9))
        self.assertEqual(p["heat"][4], (200000, 50000, 1.0))
        self.assertEqual(p["duration_s"], 600)
        self.assertEqual(p["playability"], "OK")
        self.assertEqual(p["chapters"], [{"start_s": 0, "title": "Alpha Track"}, {"start_s": 200, "title": "Beta Track"},
                                         {"start_s": 400, "title": "Gamma Track"}])  # not AUTO, not description lines
        self.assertEqual(p["chapters_source"], "player")
        self.assertEqual(p["probe"]["MARKER_TYPE_HEATMAP"], 1)

    def test_description_chapters_when_no_player_ones(self):
        p = watch.parse_page(fixture("no_heat_desc.html"))
        self.assertEqual(p["heat"], [])
        self.assertEqual(p["chapters_source"], "desc")
        self.assertEqual([(c["start_s"], c["title"]) for c in p["chapters"]],
                         [(0, "First - Song"), (90, "Second Song"), (180, "Third Song"), (250, "Fourth")])

    def test_nothing(self):
        p = watch.parse_page(fixture("no_heat_nothing.html"))
        self.assertEqual((p["heat"], p["chapters"], p["chapters_source"]), ([], [], "none"))

    def test_hundred_markers(self):
        scores = [i / 100 for i in range(100)]
        p = watch.parse_page(page({"videoDetails": {"lengthSeconds": "100"}}, heat_data(scores)))
        self.assertEqual(len(p["heat"]), 100)
        self.assertEqual(p["heat"][99], (99000, 1000, 0.99))

    def test_desc_needs_three_lines_and_zero_start(self):
        for desc in ("0:00 a\n1:00 b", "0:30 a\n1:00 b\n2:00 c", "no times"):
            p = watch.parse_page(page({"videoDetails": {"lengthSeconds": "300", "shortDescription": desc}}, {}))
            self.assertEqual((p["chapters"], p["chapters_source"]), ([], "none"), desc)

    def test_desc_hours_and_brackets(self):
        desc = "[0:00] Intro\n1:05:00 - Late\n1:10:30. Later"
        p = watch.parse_page(page({"videoDetails": {"lengthSeconds": "5000", "shortDescription": desc}}, {}))
        self.assertEqual([(c["start_s"], c["title"]) for c in p["chapters"]], [(0, "Intro"), (3900, "Late"), (4230, "Later")])

    def test_macro_markers_panel_chapters(self):
        item = lambda s, t: {"macroMarkersListItemRenderer": {"title": {"simpleText": t}, "onTap": {"watchEndpoint": {"startTimeSeconds": s}}}}
        data = {"engagementPanels": [
            {"engagementPanelSectionListRenderer": {"targetId": "engagement-panel-macro-markers-auto-chapters",
                                                    "content": {"macroMarkersListRenderer": {"contents": [item(0, "auto")]}}}},
            {"engagementPanelSectionListRenderer": {"targetId": "engagement-panel-macro-markers-description-chapters",
                                                    "content": {"macroMarkersListRenderer": {"contents": [item(0, "One"), item(95, "Two")]}}}}]}
        p = watch.parse_page(page({"videoDetails": {"lengthSeconds": "300"}}, data))
        self.assertEqual(p["chapters"], [{"start_s": 0, "title": "One"}, {"start_s": 95, "title": "Two"}])
        self.assertEqual(p["chapters_source"], "player")

    def test_heatmap_forms_are_not_double_counted(self):
        entity = heat_data([0.6, 0.2, 0.9, 0.1])
        legacy = {"playerOverlays": {"markersMap": [{"key": "HEATSEEKER", "value": {"heatmap": {"heatmapRenderer": {"heatMarkers": [
            {"heatMarkerRenderer": {"timeRangeStartMillis": i * 1000, "markerDurationMillis": 1000,
                                    "heatMarkerIntensityScoreNormalized": v}} for i, v in enumerate([0.6, 0.2, 0.9, 0.1])]}}}}]}}
        both = dict(entity, **legacy)
        self.assertEqual(len(watch.parse_heatmap(both)), 4)  # entity wins
        self.assertEqual(watch.parse_heatmap(both), watch.parse_heatmap(entity))
        self.assertEqual(watch.parse_heatmap(legacy), [(0, 1000, 0.6), (1000, 1000, 0.2), (2000, 1000, 0.9), (3000, 1000, 0.1)])

    def test_no_player_response_is_not_ok(self):
        self.assertFalse(watch.parse_page("<html>nothing here</html>")["ok"])


CH = [{"start_s": 0, "title": "A"}, {"start_s": 40, "title": "B"}, {"start_s": 80, "title": "C"}]


def hundred(peaks=(30, 70, 10)):
    """100 markers, 1 s each; marker 0 = 0.9, markers 1-4 = 0.3; peaks at 1.0 / 0.8 / 0.6, rest 0.1."""
    sc = [0.1] * 100
    sc[0] = 0.9
    sc[1:5] = [0.3] * 4
    for i, v in zip(peaks, (1.0, 0.8, 0.6)):
        sc[i] = v
    return {"video_id": "v1", "fetched_at": "2026-10-20T10:00:00Z", "http_status": 200, "duration_s": 100, "heat_n": 100,
            "heat_markers": [[i * 1000, 1000, sc[i]] for i in range(100)], "chapters": CH, "chapters_source": "player",
            "probe": {}}


class PeaksTest(unittest.TestCase):
    def test_find_peaks_best_first_skips_marker_zero(self):
        self.assertEqual(watch.find_peaks([9, 1, 5, 1, 7, 1, 3, 1]), [4, 2, 6])

    def test_find_peaks_plateau_keeps_one_of_adjacent(self):
        self.assertEqual(watch.find_peaks([0, 1, 8, 8, 1, 0, 6, 0]), [2, 6])

    def test_find_peaks_fewer_than_three_and_degenerate(self):
        self.assertEqual(watch.find_peaks([1, 0, 5, 0]), [2])
        self.assertEqual(watch.find_peaks([1, 1, 1, 1, 1]), [])  # flat = no information
        self.assertEqual(watch.find_peaks([3, 2]), [])
        self.assertEqual(watch.find_peaks([]), [])

    def test_find_peaks_last_marker_can_peak(self):
        self.assertEqual(watch.find_peaks([0, 1, 0, 1, 2]), [4, 1])

    def test_track_at(self):
        self.assertEqual(watch.track_at(CH, 60, 100), "B")
        self.assertEqual(watch.track_at(CH, 40, 100), "B")
        self.assertEqual(watch.track_at(CH, 39.9, 100), "A")
        self.assertEqual(watch.track_at(CH, 99, 100), "C")
        self.assertEqual(watch.track_at([], 60, 100), "")
        self.assertEqual(watch.track_at(CH, 100, 100), "")  # at/after the end
        self.assertEqual(watch.track_at([{"start_s": 5, "title": "X"}], 2, 100), "")  # before first chapter

    def test_atoms_row_full(self):
        r = watch.atoms_row(hundred(), "c1")
        self.assertEqual(list(r), watch.COLUMNS)
        self.assertEqual((r["heat_n"], r["http_status"], r["chapters_n"], r["channel_id"]), (100, 200, 3, "c1"))
        self.assertEqual((r["heat_peak1_s"], r["heat_peak2_s"], r["heat_peak3_s"]), (30.0, 70.0, 10.0))
        self.assertEqual(r["heat_peak1_score"], 1.0)
        self.assertEqual(r["heat_intro_drop"], 0.6)  # 0.9 - mean(0.3 x4)
        self.assertEqual(r["heat_mean"], round(sum(m[2] for m in hundred()["heat_markers"]) / 100, 4))
        self.assertEqual((r["track_at_60s"], r["track_at_peak1"], r["track_at_peak2"]), ("B", "A", "B"))  # peak2 at 70 s is inside B (40-80)
        self.assertEqual(r["peak_track_is_first"], 1)

    def test_atoms_row_peak_not_in_first_track(self):
        self.assertEqual(watch.atoms_row(hundred(peaks=(50, 70, 10)), "c1")["peak_track_is_first"], 0)

    def test_atoms_row_no_heat(self):
        j = hundred()
        j["heat_markers"], j["heat_n"] = [], 0
        r = watch.atoms_row(j, "c1")
        self.assertEqual(r["heat_n"], 0)
        for k in ("heat_peak1_s", "heat_peak2_s", "heat_peak3_s", "heat_peak1_score", "heat_intro_drop", "heat_mean",
                  "track_at_peak1", "track_at_peak2", "peak_track_is_first"):
            self.assertEqual(r[k], "", k)
        self.assertEqual((r["chapters_n"], r["track_at_60s"]), (3, "B"))  # chapters do not depend on the heatmap

    def test_atoms_row_no_chapters(self):
        j = hundred()
        j["chapters"] = []
        r = watch.atoms_row(j, "c1")
        self.assertEqual((r["chapters_n"], r["track_at_60s"], r["track_at_peak1"], r["peak_track_is_first"]), (0, "", "", ""))
        self.assertEqual(r["heat_peak1_s"], 30.0)


def V(vid, ch, age, hit, lane="L"):
    return {"video_id": vid, "channel_id": ch, "age_days": age, "hit": hit, "lane": lane, "views": 5, "premiere": 0}


class PairsTest(unittest.TestCase):
    def partners(self, vids):
        return {p["pair"]: (p["partner"] or {}).get("video_id") for p in watch.build_pairs(vids)}

    def test_closest_age_tie_smaller_id_and_hits_by_id(self):
        vids = [V("a2", "c1", 10, 1), V("a1", "c1", 20, 1), V("n1", "c1", 11, 0), V("n3", "c1", 21, 0), V("n2", "c1", 19, 0)]
        self.assertEqual(self.partners(vids), {"a1": "n2", "a2": "n1"})  # a1 first (id order); n2/n3 tie -> n2
        self.assertEqual([p["pair"] for p in watch.build_pairs(vids)], ["a1", "a2"])

    def test_partner_used_once(self):
        vids = [V("b1", "c2", 10, 1), V("b2", "c2", 11, 1), V("m1", "c2", 10.5, 0)]
        self.assertEqual(self.partners(vids), {"b1": "m1", "b2": None})  # unpaired hit stays unpaired

    def test_age_gap_limit_is_five_days_inclusive(self):
        self.assertEqual(self.partners([V("h", "c", 10, 1), V("n", "c", 15.0, 0)]), {"h": "n"})
        self.assertEqual(self.partners([V("h", "c", 10, 1), V("n", "c", 15.01, 0)]), {"h": None})

    def test_same_channel_only(self):
        self.assertEqual(self.partners([V("h", "c1", 10, 1), V("n", "c2", 10, 0)]), {"h": None})

    def test_pick_pilot_two_channels_when_possible(self):
        pairs = watch.build_pairs([V("a", "A", 10, 1), V("a0", "A", 10, 0), V("b", "A", 12, 1), V("b0", "A", 12, 0),
                                   V("c", "B", 10, 1), V("c0", "B", 10, 0), V("z", "B", 20, 1)])
        got = watch.pick_pilot(pairs, ["L"])
        self.assertEqual([(g["lane"], g["n"], g["pair"]["pair"]) for g in got], [("L", 1, "a"), ("L", 2, "c")])

    def test_pick_pilot_one_channel_and_short_lanes(self):
        pairs = watch.build_pairs([V("a", "A", 10, 1, "L1"), V("a0", "A", 10, 0, "L1"), V("b", "A", 30, 1, "L1"), V("b0", "A", 30, 0, "L1"),
                                   V("d", "D", 10, 1, "L2"), V("d0", "D", 10, 0, "L2"), V("u", "E", 10, 1, "L3")])
        got = watch.pick_pilot(pairs, ["L1", "L2", "L3"])
        self.assertEqual([(g["lane"], g["pair"]["pair"]) for g in got], [("L1", "a"), ("L1", "b"), ("L2", "d")])  # L3: unpaired only

    def test_check_expected(self):
        ok = dict(watch.EXPECTED)
        self.assertEqual(watch.check_expected(ok), [])
        bad = dict(ok, hits=632)
        msgs = watch.check_expected(bad)
        self.assertEqual(len(msgs), 1)
        self.assertIn("hits", msgs[0])


class LoadVideosTest(unittest.TestCase):
    def test_flags(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            cp, up = Path(d) / "c.csv", Path(d) / "u.jsonl"
            cp.write_text("channel_id,title,url,canonical_niche,decision_group,source_basis,target_status,content_origin_label,"
                          "ai_disclosure_status,notes\nC1,t,u,n,laneA,s,target,ai_original,x,\nC2,t,u,n,laneB,s,watch,covers,x,\n")

            def u(i, age, views=20000, cat="10", dur=1500, live=None):
                pub = (watch.AS_OF - __import__("datetime").timedelta(days=age)).strftime("%Y-%m-%dT%H:%M:%SZ")
                return {"id": i, "published": pub, "duration": dur, "views": views, "category": cat, "live": live}
            rows = [{"channel_id": "C1", "uploads": [u("hit", 10), u("low", 10, views=5), u("young", 3), u("short", 10, dur=900),
                                                     u("cat", 10, cat="22"), u("prem", 10, live={"x": 1}), u("future", -0.5)]},
                    {"channel_id": "C2", "uploads": [u("other", 10)]}, {"channel_id": "C9", "uploads": [u("ghost", 10)]}]
            up.write_text("\n".join(json.dumps(r) for r in rows))
            vids, n_lanes = watch.load_videos(up, cp)
        by = {v["video_id"]: v for v in vids}
        self.assertEqual((len(vids), n_lanes), (8, 2))  # C9 is not in the 272 -> dropped
        self.assertEqual((by["hit"]["hit"], by["low"]["hit"]), (1, 0))
        self.assertEqual((by["young"]["window"], by["young"]["hit"]), (False, None))
        self.assertEqual((by["short"]["eligible"], by["cat"]["eligible"]), (False, False))
        self.assertEqual((by["prem"]["premiere"], by["hit"]["premiere"]), (1, 0))
        self.assertEqual((by["future"]["hit"], by["future"]["window"]), (None, False))
        self.assertTrue(by["hit"]["replicable"] and not by["other"]["replicable"])
        self.assertAlmostEqual(by["hit"]["age_days"], 10.0, places=3)
        st = watch.compute_stats(vids, n_lanes)
        self.assertEqual((st["window"], st["hits"], st["replicable_window"], st["premiere_window"]), (4, 3, 3, 1))
        self.assertEqual((st["allcat_window"], st["allcat_hits"]), (5, 4))  # 'cat' counts when category is ignored


NOW = lambda: datetime(2026, 10, 20, 10, 0, tzinfo=timezone.utc)


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        for patcher in (mock.patch.object(watch, "DATA_DIR", self.d),
                        mock.patch.dict(os.environ, {"RULEBASE_REMOTE_COLLECTOR": "1"}),
                        mock.patch.object(watch.socket, "gethostname", return_value="collector-1")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        self.sleeps, self.urls = [], []
        self.ok_page = fixture("heat_chapters.html")

    def sample(self, ids):
        watch.write_csv(self.d / "watch_sample.csv", watch.SAMPLE_COLS,
                        [{"priority": 1, "lane": "L", "pair": i, "role": "hit", "video_id": i, "channel_id": "C" + i,
                          "age_days": "10", "views": 1, "premiere": 0} for i in ids])

    def opener(self, *responses):
        """Fake network: one response per call, (status, final_url, body) or an exception instance; the last one repeats."""
        it = iter(responses)
        last = [None]

        def op(url):
            self.urls.append(url)
            try:
                last[0] = next(it)
            except StopIteration:
                pass
            if isinstance(last[0], Exception):
                raise last[0]
            return last[0]
        return op

    def run_(self, op, max_n=60, cap=20):
        return watch.fetch_run(max_n, cap, op, sleep=self.sleeps.append, now=NOW)

    def log_lines(self):
        return (self.d / "watch.log").read_text().splitlines() if (self.d / "watch.log").exists() else []

    def ok(self, body=None):
        return (200, "https://www.youtube.com/watch?v=x", body or self.ok_page)

    def test_happy_path(self):
        self.sample(["v1", "v2", "v3"])
        r = self.run_(self.opener(self.ok()))
        self.assertEqual(r["fetched"], 3)
        self.assertEqual(self.urls, ["https://www.youtube.com/watch?v=%s" % i for i in ("v1", "v2", "v3")])
        self.assertEqual(len(self.sleeps), 2)
        self.assertTrue(all(6 <= x <= 10 for x in self.sleeps), self.sleeps)
        self.assertTrue(all(re.fullmatch(r"2026-10-20 v\d ok \d+ 12 3", l) for l in self.log_lines()), self.log_lines())
        j = json.loads((self.d / "watch" / "v1.json").read_text())
        self.assertEqual((j["video_id"], j["http_status"], j["duration_s"], j["heat_n"]), ("v1", 200, 600, 12))
        self.assertEqual(j["heat_markers"][1], [50000, 50000, 0.5])
        self.assertEqual((j["chapters_source"], len(j["chapters"])), ("player", 3))
        self.assertEqual(set(j), {"video_id", "fetched_at", "http_status", "duration_s", "heat_n", "heat_markers", "chapters",
                                  "chapters_source", "probe", "playability"})  # contract §4.3 + playability
        self.assertNotIn("ytInitialData", (self.d / "watch" / "v1.json").read_text())  # extracted fields only, no raw HTML
        with open(self.d / "atoms_watch.csv", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual((len(rows), rows[0]["video_id"], rows[0]["heat_n"], rows[0]["track_at_60s"]), (3, "v1", "12", "Alpha Track"))
        self.assertEqual(rows[0]["channel_id"], "Cv1")  # from watch_sample.csv, not from the page json

    def test_atoms_csv_rewritten_after_every_page(self):
        self.sample(["v1", "v2", "v3"])
        counts = []
        op = self.opener(self.ok())

        def op2(url):
            f = self.d / "atoms_watch.csv"
            n = 0
            if f.exists():
                with open(f, encoding="utf-8", newline="") as fh:
                    n = len(list(csv.DictReader(fh)))
            counts.append(n)
            return op(url)
        self.run_(op2)
        self.assertEqual(counts, [0, 1, 2])  # each request sees the rows of the pages before it
        self.assertFalse(list(self.d.glob("*.tmp")))

    def test_daily_cap_counts_todays_log_lines_only(self):
        self.sample(["v%d" % i for i in range(10)])
        (self.d / "watch.log").write_text("".join("2026-10-20 old%d ok 1 0 0\n" % i for i in range(17))
                                          + "2026-10-19 y ok 1 0 0\n2026-10-20 e neterr 0 0 0\n2026-10-20 w wall 0 0 0\n")
        r = self.run_(self.opener(self.ok()), max_n=60, cap=20)  # 17 ok + neterr + wall = 19 today (a timeout may have reached YouTube)
        self.assertEqual(r["fetched"], 1)

    def test_neterr_timeouts_cannot_exceed_the_cap_across_restarts(self):
        self.sample(["v%d" % i for i in range(60)])
        for _ in range(30):  # every request times out; each run stops after 2 bad pages in a row
            self.run_(self.opener(OSError("timed out")))
        self.assertEqual(len(self.urls), 20)

    def test_cap_reached_no_requests(self):
        self.sample(["v1"])
        (self.d / "watch.log").write_text("".join("2026-10-20 o%d ok 1 0 0\n" % i for i in range(20)))
        self.assertEqual(self.run_(self.opener(self.ok()))["fetched"], 0)
        self.assertEqual(self.urls, [])

    def test_max_limits_run(self):
        self.sample(["v1", "v2", "v3"])
        self.assertEqual(self.run_(self.opener(self.ok()), max_n=1)["fetched"], 1)

    def test_resume_skips_only_stored_pages_wall_noparse_http_neterr_are_retried(self):
        self.sample(["have", "walled", "noparse", "http500", "retry", "new"])
        (self.d / "watch").mkdir()
        (self.d / "watch" / "have.json").write_text(json.dumps(
            {"video_id": "have", "fetched_at": "x", "http_status": 200, "duration_s": 1, "heat_n": 0, "heat_markers": [], "chapters": [],
             "chapters_source": "none", "probe": {}}))
        (self.d / "watch.log").write_text("2026-10-19 have ok 1 0 0\n2026-10-19 walled wall 0 0 0\n2026-10-19 noparse noparse 5 0 0\n"
                                          "2026-10-19 http500 http500 0 0 0\n2026-10-19 retry neterr 0 0 0\n")
        self.run_(self.opener(self.ok()))
        self.assertEqual([u.rsplit("=", 1)[1] for u in self.urls], ["walled", "retry", "new", "noparse", "http500"])  # all retried; ids that failed to parse go behind the untried ones

    def test_first_sample_id_walled_yesterday_is_the_first_request_today(self):
        self.sample(["first", "second"])
        (self.d / "watch.log").write_text("2026-10-19 first wall 0 0 0\n")
        self.run_(self.opener(self.ok()), max_n=1)
        self.assertEqual([u.rsplit("=", 1)[1] for u in self.urls], ["first"])

    def test_persistent_bad_ids_do_not_block_the_queue_and_are_skipped_after_three(self):
        self.sample(["bad1", "bad2", "good1", "good2"])
        bad = (200, "https://www.youtube.com/watch?v=x", "<html>empty</html>")

        def op(url):
            self.urls.append(url)
            return bad if "bad" in url else self.ok()

        def day(d):
            self.urls.clear()
            r = watch.fetch_run(60, 20, op, sleep=self.sleeps.append,
                                now=lambda: datetime(2026, 10, d, 10, 0, tzinfo=timezone.utc))
            return [u.rsplit("=", 1)[1] for u in self.urls], r
        asked, r = day(20)
        self.assertEqual(asked, ["bad1", "bad2"])  # day 1: nothing tried yet, sample order; 2 bad in a row -> stop
        asked, r = day(21)
        self.assertEqual(asked, ["good1", "good2", "bad1", "bad2"])  # untried ids first, failed ones behind them
        self.assertEqual(r["fetched"], 2)
        asked, r = day(22)
        self.assertEqual(asked, ["bad1", "bad2"])  # third failure for both
        asked, r = day(23)
        self.assertEqual(asked, [])  # skipped after 3 noparse lines
        self.assertEqual(r["skipped"], ["bad1", "bad2"])

    def test_skipped_ids_are_named_in_the_stop_message(self):
        self.sample(["bad", "a", "b"])
        (self.d / "watch.log").write_text("".join("2026-10-1%d bad noparse 5 0 0\n" % i for i in (7, 8, 9)))
        bad = (200, "https://www.youtube.com/watch?v=x", "<html>empty</html>")
        r = self.run_(self.opener(bad))  # a and b both fail -> stop
        self.assertEqual(r["skipped"], ["bad"])
        self.assertIn("bad", r["stopped"])
        self.assertEqual([u.rsplit("=", 1)[1] for u in self.urls], ["a", "b"])

    def test_http5xx_counts_like_noparse_but_wall_and_neterr_do_not_demote(self):
        self.sample(["w", "n", "h", "z"])
        (self.d / "watch.log").write_text("2026-10-19 w wall 0 0 0\n2026-10-19 n neterr 0 0 0\n2026-10-19 h http503 0 0 0\n")
        self.run_(self.opener(self.ok()))
        self.assertEqual([u.rsplit("=", 1)[1] for u in self.urls], ["w", "n", "z", "h"])  # only h (http5xx) moves back

    def test_stop_file_blocks_everything(self):
        self.sample(["v1"])
        (self.d / "YT_STOP").write_text("S2 2026-10-20T09:00:00Z https://i.ytimg.com/x 429\n")
        r = self.run_(self.opener(self.ok()))
        self.assertEqual((r["fetched"], self.urls), (0, []))
        self.assertIn("YT_STOP", r["stopped"])

    def test_stop_file_appearing_mid_run_stops_before_next_request(self):
        self.sample(["v1", "v2"])
        op = self.opener(self.ok())
        first = []

        def op2(url):
            res = op(url)
            if not first:
                first.append(1)
                (self.d / "YT_STOP").write_text("S4 2026-10-20T10:00:05Z u 403\n")
            return res
        self.assertEqual(self.run_(op2)["fetched"], 1)

    def test_walls_write_stop_and_halt(self):
        for resp in ((403, "https://www.youtube.com/watch?v=v1", ""), (429, "https://www.youtube.com/watch?v=v1", ""),
                     (200, "https://consent.youtube.com/m?continue=x", "<html>consent</html>"),
                     (200, "https://www.google.com/sorry/index?continue=x", "<html>captcha</html>"),
                     (200, "https://www.youtube.com/watch?v=v1", "<html>... https://consent.youtube.com/save ...</html>")):
            with self.subTest(resp=resp[:2]):
                (self.d / "YT_STOP").unlink(missing_ok=True)
                (self.d / "watch.log").unlink(missing_ok=True)
                self.urls.clear()
                self.sample(["v1", "v2"])
                r = self.run_(self.opener(resp))
                self.assertEqual(len(self.urls), 1)
                self.assertEqual(r["fetched"], 0)
                stop = (self.d / "YT_STOP").read_text().splitlines()
                self.assertEqual(len(stop), 1)
                self.assertTrue(stop[0].startswith("S3 2026-10-20T10:00:00Z https://www.youtube.com/watch?v=v1 "), stop)
                self.assertRegex(self.log_lines()[0], r"^2026-10-20 v1 wall ")
                self.assertFalse((self.d / "watch" / "v1.json").exists())

    def test_noparse_twice_stops_but_one_is_forgiven(self):
        self.sample(["v1", "v2", "v3"])
        bad = (200, "https://www.youtube.com/watch?v=x", "<html>empty</html>")
        self.run_(self.opener(bad))
        self.assertEqual(len(self.urls), 2)  # v3 never requested
        self.assertEqual([l.split()[2] for l in self.log_lines()], ["noparse", "noparse"])
        self.assertFalse((self.d / "YT_STOP").exists())  # not a wall
        self.urls.clear()
        (self.d / "watch.log").unlink()
        self.run_(self.opener(bad, self.ok(), self.ok()))
        self.assertEqual(len(self.urls), 3)

    def test_neterr_is_logged_and_run_continues(self):
        self.sample(["v1", "v2"])
        self.run_(self.opener(OSError("timed out"), self.ok()))
        self.assertEqual([l.split()[2] for l in self.log_lines()], ["neterr", "ok"])

    def test_unplayable_page_is_recorded(self):
        self.sample(["v1"])
        body = page({"playabilityStatus": {"status": "ERROR"}, "videoDetails": {}}, {})
        self.run_(self.opener(self.ok(body)))
        self.assertEqual(self.log_lines()[0].split()[2], "unplayable")
        self.assertEqual(json.loads((self.d / "watch" / "v1.json").read_text())["playability"], "ERROR")

    def test_http_get_sends_no_cookie_and_the_agreed_headers(self):
        self.check_client(watch.http_get)

    def test_curl_get_same_contract(self):
        self.check_client(watch.curl_get)

    def test_cookie_check_catches_a_client_with_a_cookie_jar(self):
        import urllib.request
        import http.cookiejar
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

        def jar_client(url):
            with op.open(url) as r:
                return r.status, r.geturl(), r.read().decode()
        first, second = self.two_requests(jar_client)
        self.assertNotIn("cookie", first)
        self.assertIn("cookie", second)  # the test below would fail for this client

    def two_requests(self, client):
        """Run client twice against a local server that sets a cookie on every reply; return the 2 header dicts."""
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append({k.lower(): v for k, v in self.headers.items()})
                body = "h\u00e9llo".encode()
                self.send_response(200)
                self.send_header("Set-Cookie", "a=b; Path=/")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        url = "http://127.0.0.1:%d/watch" % srv.server_port
        status, final, body = client(url)
        self.assertEqual((status, body), (200, "h\u00e9llo"))
        self.assertTrue(final.endswith("/watch"))
        client(url)
        self.assertEqual(len(seen), 2)
        return seen

    def check_client(self, client):
        first, second = self.two_requests(client)
        for seen in (first, second):  # the server set a cookie on reply 1; request 2 must not send it back
            self.assertNotIn("cookie", seen)
            self.assertEqual(seen["accept-language"], "en-US,en;q=0.9")
            self.assertIn("Chrome", seen["user-agent"])


class RemoteGuardTest(unittest.TestCase):
    """Owner rule 2026-10-21: no YouTube access from this Mac or any home-network device."""
    HOME = ["MacBookAir.lan", "tsunanory", "Ivans-Mac-mini.local", "bee", "BEE", "Tsunanory", "other.lan", "x.LOCAL", ""]

    def test_problem_text(self):
        on = {"RULEBASE_REMOTE_COLLECTOR": "1"}
        for h in self.HOME:
            self.assertIn("home network", watch.remote_collector_problem(h, on) or "", h)
        for h in ("collector-1", "vps-12.example.com", "ubuntu"):
            self.assertIsNone(watch.remote_collector_problem(h, on), h)
        for env in ({}, {"RULEBASE_REMOTE_COLLECTOR": "0"}, {"RULEBASE_REMOTE_COLLECTOR": "yes"}):
            self.assertIn("RULEBASE_REMOTE_COLLECTOR", watch.remote_collector_problem("collector-1", env))

    def run_cli(self, env, host):
        out = io.StringIO()
        calls = []
        with mock.patch.dict(os.environ, env), mock.patch.object(watch.socket, "gethostname", return_value=host), \
                mock.patch.object(watch, "fetch_run", side_effect=lambda *a, **k: calls.append(a) or
                                  {"fetched": 0, "used_today": 0, "cap": 20, "left_in_sample": 0, "atoms_rows": 0,
                                   "stopped": None, "skipped": []}), contextlib.redirect_stdout(out):
            if "RULEBASE_REMOTE_COLLECTOR" not in env:
                os.environ.pop("RULEBASE_REMOTE_COLLECTOR", None)  # patch.dict restores the real environment afterwards
            rc = watch.main(["run", "--max", "1"])
        return rc, out.getvalue(), calls

    def test_run_refuses_without_the_env_var(self):
        rc, out, calls = self.run_cli({}, "collector-1")
        self.assertEqual((rc, calls), (3, []))
        self.assertIn("REFUSED", out)
        self.assertIn("RULEBASE_REMOTE_COLLECTOR=1", out)

    def test_run_refuses_on_a_home_host_even_with_the_env_var(self):
        for h in ("MacBookAir.lan", "tsunanory", "Ivans-Mac-mini.local", "bee", "anything.local"):
            rc, out, calls = self.run_cli({"RULEBASE_REMOTE_COLLECTOR": "1"}, h)
            self.assertEqual((rc, calls), (3, []), h)
            self.assertIn("home network", out)

    def test_run_goes_through_on_a_remote_collector(self):
        rc, out, calls = self.run_cli({"RULEBASE_REMOTE_COLLECTOR": "1"}, "collector-1")
        self.assertEqual((rc, len(calls)), (0, 1))

    def test_http_clients_refuse_by_themselves_and_send_nothing(self):
        hits = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(1)
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        url = "http://127.0.0.1:%d/" % srv.server_port
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(watch.socket, "gethostname", return_value="tsunanory"):
            os.environ["RULEBASE_REMOTE_COLLECTOR"] = "1"
            for client in (watch.http_get, watch.curl_get):
                with self.assertRaises(RuntimeError):  # not OSError: fetch_run would log that as a retryable neterr
                    client(url)
        self.assertEqual(hits, [])


class SummaryTest(unittest.TestCase):
    def setUp(self):
        a = hundred()                                   # peak1 at 30 s of 100 s, first track, 3 chapters
        b = dict(hundred(peaks=(50, 70, 10)), video_id="v2")  # peak1 at 50 s -> track B, not first
        c = dict(hundred(), video_id="v3", heat_markers=[], heat_n=0, chapters=[])  # no heatmap, no chapters
        d = dict(hundred(), video_id="v4", chapters=[])  # heatmap, no chapters
        self.js = [a, b, c, d]
        self.lane = {"v1": "A", "v2": "A", "v3": "B", "v4": "B"}

    def test_numbers(self):
        g = watch.summary_data(self.js, self.lane)
        A, B, ALL = g["A"], g["B"], g["ALL"]
        self.assertEqual((A["pages"], A["with_heat"], B["pages"], B["with_heat"], ALL["pages"], ALL["with_heat"]), (2, 2, 2, 1, 4, 3))
        self.assertEqual((A["intro_drop_median"], A["intro_drop_n"]), (0.6, 2))
        self.assertEqual(A["peak1_minutes"], {"<1": 2, "1-3": 0, "3-10": 0, "10+": 0})
        self.assertEqual((A["peak1_rel_median"], A["peak1_rel_n"]), (0.4, 2))  # (0.3 + 0.5) / 2
        self.assertEqual((A["peak_first_k"], A["peak_first_n"]), (1, 2))
        self.assertEqual((B["peak_first_k"], B["peak_first_n"]), (0, 0))  # no chapters -> no denominator
        self.assertEqual((A["chapters_median"], A["with_chapters"]), (3, 2))
        self.assertEqual(B["with_chapters"], 0)

    def test_lines_carry_n_and_the_proxy_label(self):
        text = "\n".join(watch.summary_lines(self.js, self.lane))
        self.assertIn("proxy for retention, not retention", text)
        for line in text.splitlines():
            if line.startswith(("  heatmap", "  intro", "  peak1", "  peak track", "  chapters")):
                self.assertIn("n=", line, line)


if __name__ == "__main__":
    unittest.main()
