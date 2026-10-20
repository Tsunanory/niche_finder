"""Tests for capture.py. Offline: synthetic data in temp dirs, 127.0.0.1 only, never a YouTube page.
Run: uv run --with pillow --with numpy --with playwright python -m unittest discover -s rulebase/atoms -p 'test_capture.py' -v
"""
import argparse
import csv
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import capture

AS_OF = capture.AS_OF


def iso(age_days):
    from datetime import timedelta
    return (AS_OF - timedelta(days=age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def up(vid, age, views, dur=1500, cat="10", live=None, desc=""):
    return {"id": vid, "published": iso(age), "duration": dur, "views": views, "category": cat, "live": live, "description": desc}


CHAPTERS = "intro\n0:00 one\n3:10 two\n7:45 three\n1:02:03 four\n"


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="s4test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        p = mock.patch.object(capture, "DATA_DIR", self.tmp / "data")
        p.start()
        self.addCleanup(p.stop)
        (self.tmp / "data").mkdir()


class Sample(Tmp):
    def write_inputs(self, channels):
        jl, cl = self.tmp / "u.jsonl", self.tmp / "c.csv"
        jl.write_text("".join(json.dumps({"channel_id": c, "uploads": u}) + "\n" for c, (_, _, _, u) in channels.items()))
        with open(cl, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["channel_id", "title", "url", "canonical_niche", "decision_group", "source_basis", "target_status",
                        "content_origin_label", "ai_disclosure_status", "notes"])
            for c, (lane, tgt, org, _) in channels.items():
                w.writerow([c, "t", "u", lane, lane, "", tgt, org, "", ""])
        return jl, cl

    def channels(self):
        return {
            "C1": ("laneA", "target", "ai_original", [
                up("h1", 10, 20000, desc=CHAPTERS), up("n1", 11, 100), up("n1b", 9, 100),  # n1, n1b both 1 day from h1: tie -> n1
                up("h2", 20, 15000), up("n2", 21, 500, live={"x": 1}),
                up("h3", 8, 12000), up("n3", 29, 50), up("h6", 7.5, 13000),  # h6 has no partner within 5 days
                up("short", 12, 99999, dur=600), up("cat", 12, 99999, cat="22"), up("young", 5, 99999), up("old", 40, 99999),
            ]),
            "C2": ("laneA", "target", "ai_original", [up("h4", 10, 20000), up("n4", 12, 10)]),
            "C3": ("laneB", "non_target", "ai_original", [up("h5", 10, 20000), up("n5", 11, 10)]),  # not replicable
            "C9": ("laneA", "target", "ai_original", []),
        }

    def test_pair_rule(self):
        jl, cl = self.write_inputs(self.channels())
        videos = capture.load_videos(jl, cl)
        by = {v["video_id"]: v for v in videos}
        self.assertIsInstance(by["h1"]["age_days"], float)
        self.assertEqual((by["short"]["eligible"], by["cat"]["eligible"]), (False, False))
        self.assertEqual((by["young"]["window"], by["old"]["window"], by["h1"]["window"]), (False, False, True))
        self.assertEqual((by["h1"]["hit"], by["n1"]["hit"], by["young"]["hit"]), (1, 0, ""))
        self.assertEqual(by["n2"]["premiere"], 1)
        pairs = {h["video_id"]: (p["video_id"] if p else None) for h, p in capture.pair_rule(videos)}
        self.assertEqual(pairs, {"h1": "n1", "h2": "n2", "h3": "n1b", "h4": "n4", "h6": None})  # C3 not replicable

    def test_pilot_two_channels_and_one(self):
        ch = self.channels()
        ch["C2"][3].extend([up("h0", 10, 20000), up("n0", 11, 1)])  # C2 gets an earlier hit id: h0
        jl, cl = self.write_inputs(ch)
        pairs = capture.pair_rule(capture.load_videos(jl, cl))
        rows = capture.pilot_rows(pairs, lanes=["laneA"])
        # laneA pairs by hit id: h0(C2) h1(C1) h2(C1) h4(C2) -> first h0 (C2), second from the other channel: h1 (C1)
        self.assertEqual([(r["pair"], r["role"], r["video_id"]) for r in rows],
                         [(1, "hit", "h0"), (1, "partner", "n0"), (2, "hit", "h1"), (2, "partner", "n1")])
        one = capture.pilot_rows([p for p in pairs if p[0]["channel_id"] == "C1"], lanes=["laneA"])
        self.assertEqual([r["video_id"] for r in one], ["h1", "n1", "h2", "n2"])  # one channel: next pair
        self.assertEqual(rows[2]["chapter_starts_s"], "0;190;465;3723")

    def test_chapter_starts(self):
        self.assertEqual(capture.chapter_starts(CHAPTERS), [0, 190, 465, 3723])
        self.assertEqual(capture.chapter_starts("0:00 a\n1:00 b"), [])  # only 2 lines
        self.assertEqual(capture.chapter_starts("0:30 a\n1:00 b\n2:00 c"), [])  # first is not 0:00
        self.assertEqual(capture.chapter_starts("see 0:00 here\n0:00 a\n1:00 b\n2:00 c")[0], 0)  # prose line is not a stamp

    def test_cmd_sample_writes_and_checks_s3_file(self):
        jl, cl = self.write_inputs(self.channels())
        args = argparse.Namespace(uploads=jl, classification=cl)
        with mock.patch.object(capture, "PILOT_LANES", ["laneA"]):
            capture.cmd_sample(args, expected=None)
            out = list(csv.DictReader(io.StringIO((capture.DATA_DIR / "capture_sample.csv").read_text())))
            self.assertEqual([r["video_id"] for r in out], ["h1", "n1", "h4", "n4"])
            self.assertFalse((capture.DATA_DIR / "capture_sample.csv.tmp").exists())
            # S3 file equal -> ok; swapped partner -> exit 1 (file still written)
            def s3(ids):
                with open(capture.DATA_DIR / "pilot_pairs.csv", "w", newline="") as f:
                    w = csv.writer(f)
                    w.writerow(["lane", "pair", "role", "video_id", "channel_id", "age_days", "views", "premiere"])
                    for (pair, role, vid) in ids:
                        w.writerow(["laneA", pair, role, vid, "C1", 0, 0, 0])
            s3([(1, "hit", "h1"), (1, "partner", "n1"), (2, "hit", "h4"), (2, "partner", "n4")])
            capture.cmd_sample(args, expected=None)
            s3([(1, "hit", "h1"), (1, "partner", "n1b"), (2, "hit", "h4"), (2, "partner", "n4")])
            with self.assertRaises(SystemExit) as cm:
                capture.cmd_sample(args, expected=None)
            self.assertEqual(cm.exception.code, 1)

    def test_expected_mismatch_stops(self):
        jl, cl = self.write_inputs(self.channels())
        with self.assertRaises(SystemExit) as cm:
            capture.cmd_sample(argparse.Namespace(uploads=jl, classification=cl), expected={"uploads": 12026})
        self.assertEqual(cm.exception.code, 1)
        self.assertFalse((capture.DATA_DIR / "capture_sample.csv").exists())


class Planning(unittest.TestCase):
    def test_plan_with_peaks_and_chapters(self):
        heat = {"heat_n": 100, "heat_peak1_s": 900, "heat_peak2_s": 2400}
        plan = capture.plan_clips(3600, heat, [0, 200, 500, 800, 1100, 1400, 1700])
        self.assertEqual([r for r, _ in plan], ["60s", "peak1", "peak2"] + [f"chapter{i}" for i in range(1, 6)])
        self.assertEqual((dict(plan)["peak2"], dict(plan)["chapter2"]), (2400, 205))  # chapter clip = start + 5 s; only 5 chapters

    def test_plan_fallback_and_clamp(self):
        plan = capture.plan_clips(1300, None, [])
        self.assertEqual(plan, [("60s", 60), ("pct25", 325), ("mid", 650)])
        self.assertEqual(capture.plan_clips(1300, {"heat_n": 0}, [])[1][0], "pct25")
        self.assertEqual(capture.plan_clips(100, None, [])[0], ("60s", 54))  # clamped to duration - 46

    def test_chapter_near_other_clip_is_dropped(self):
        plan = capture.plan_clips(3600, None, [0, 66, 2000])
        self.assertEqual([r for r, _ in plan], ["60s", "pct25", "mid", "chapter1", "chapter3"])  # chapter2 (71 s) overlaps 60 s

    def test_probe_starts(self):
        self.assertEqual(capture.probe_starts(1200), [120, 600, 1020])
        self.assertEqual(capture.probe_starts(70), [7, 9, 9])  # clamped to duration - 61


class Guards(Tmp):
    def test_wall_reason(self):
        for url, status, want in [("https://www.google.com/sorry/index?x=1", 200, "sorry"), ("https://consent.youtube.com/m?x", 200, "consent"),
                                  ("https://www.youtube.com/watch?v=a", 403, "403"), ("https://www.youtube.com/watch?v=a", 429, "429"),
                                  ("https://www.youtube.com/watch?v=a", 200, None), ("http://127.0.0.1:1/", 200, None)]:
            self.assertEqual(capture.wall_reason(url, status), want, (url, status))

    def test_stop_file(self):
        capture.check_stop()  # no file: returns
        capture.trip_stop("https://www.youtube.com/watch?v=a", 429)
        lines = (capture.DATA_DIR / "YT_STOP").read_text().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("S4 ") and lines[0].endswith("https://www.youtube.com/watch?v=a 429"), lines)
        with self.assertRaises(SystemExit) as cm:
            capture.check_stop()
        self.assertEqual(cm.exception.code, 4)

    def test_log_cap_and_resume(self):
        capture.log_line("v1", "ok", 612)
        capture.log_line("v2", "error:Timeout", 30)
        text = (capture.DATA_DIR / "capture.log").read_text()
        self.assertEqual([len(l.split()) for l in text.splitlines()], [4, 4])
        self.assertEqual(capture.today_count(), 2)
        self.assertEqual(capture.done_ids(), {"v1"})
        (capture.DATA_DIR / "capture.log").write_text("2020-01-01T00:00:00Z v3 ok 5\n" + text)
        self.assertEqual(capture.today_count(), 2)  # old day not counted
        self.assertEqual(capture.done_ids(), {"v1", "v3"})


class Writers(Tmp):
    def test_merge_csv(self):
        p = capture.DATA_DIR / "x.csv"
        cols = ["video_id", "clip_reason", "v"]
        capture.merge_csv(p, cols, [{"video_id": "a", "clip_reason": "60s", "v": 1}, {"video_id": "b", "clip_reason": "60s", "v": 2}],
                          ("video_id", "clip_reason"))
        capture.merge_csv(p, cols, [{"video_id": "a", "clip_reason": "60s", "v": 9}], ("video_id", "clip_reason"))
        rows = list(csv.DictReader(io.StringIO(p.read_text())))
        self.assertEqual([(r["video_id"], r["v"]) for r in rows], [("b", "2"), ("a", "9")])
        self.assertEqual(p.read_text().splitlines()[0], "video_id,clip_reason,v")
        self.assertEqual([f for f in os.listdir(capture.DATA_DIR) if f.endswith(".tmp")], [])


if __name__ == "__main__":
    unittest.main()
