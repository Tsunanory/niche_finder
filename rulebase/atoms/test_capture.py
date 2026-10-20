"""Tests for capture.py. Offline: synthetic data in temp dirs, 127.0.0.1 only, never a YouTube page.
Run: uv run --with pillow --with numpy --with playwright python -m unittest discover -s rulebase/atoms -p 'test_capture.py' -v
"""
import argparse
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import capture

try:
    import playwright  # noqa: F401
    HAVE_BROWSER = Path("/Applications/Google Chrome.app").exists() and bool(shutil.which("ffmpeg"))
except ImportError:
    HAVE_BROWSER = False

AS_OF = capture.AS_OF


def iso(age_days):
    from datetime import timedelta
    return (AS_OF - timedelta(days=age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def up(vid, age, views, dur=1500, cat="10", live=None):
    return {"id": vid, "published": iso(age), "duration": dur, "views": views, "category": cat, "live": live}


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
                up("h1", 10, 20000), up("n1", 11, 100), up("n1b", 9, 100),  # n1, n1b both 1 day from h1: tie -> n1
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

    def test_stats_cover_every_gate_value(self):
        jl, cl = self.write_inputs(self.channels())
        videos = capture.load_videos(jl, cl)
        st = capture.stats(videos, capture.pair_rule(videos))
        self.assertEqual({k: st[k] for k in ("uploads", "eligible", "window", "hits", "premiere_window")},
                         {"uploads": 16, "eligible": 14, "window": 12, "hits": 6, "premiere_window": 1})
        # target = target_status 'target' (C1, C2); all categories = any category, duration >= 1200, 7-30 days
        self.assertEqual((st["target_hits"], st["target_window"], st["allcat_hits"], st["allcat_window"]), (5, 10, 7, 13))
        for k in ("target_hits", "target_window", "allcat_hits", "allcat_window"):
            self.assertIn(k, capture.EXPECTED)
        self.assertEqual((capture.EXPECTED["target_hits"], capture.EXPECTED["target_window"]), (525, 3636))
        self.assertEqual((capture.EXPECTED["allcat_hits"], capture.EXPECTED["allcat_window"]), (648, 4103))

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

    def test_read_chapters(self):
        w = capture.DATA_DIR / "watch"
        w.mkdir()
        (w / "a.json").write_text(json.dumps({"chapters": [{"start_s": 465, "title": "x"}, {"start_s": 0, "title": "y"},
                                                           {"start_s": 190, "title": "z"}, {"start_s": 190, "title": "dup"}]}))
        (w / "b.json").write_text(json.dumps({"chapters": []}))
        (w / "c.json").write_text("not json")
        (w / "d.json").write_text(json.dumps({"chapters": [{"title": "no start"}]}))
        self.assertEqual(capture.read_chapters("a"), [0, 190, 465])
        for vid in ("b", "c", "d", "missing"):
            self.assertEqual(capture.read_chapters(vid), [], vid)

    def test_read_watch(self):
        capture.write_csv(capture.DATA_DIR / "atoms_watch.csv", ["video_id", "heat_n", "heat_peak1_s", "heat_peak2_s"],
                          [{"video_id": "a", "heat_n": 100, "heat_peak1_s": 900, "heat_peak2_s": ""},
                           {"video_id": "b", "heat_n": 0, "heat_peak1_s": "", "heat_peak2_s": ""}])
        w = capture.read_watch()
        self.assertEqual(w["a"], {"heat_n": 100, "heat_peak1_s": 900, "heat_peak2_s": None})
        self.assertEqual(capture.plan_clips(3600, w["a"], [])[1:], [("peak1", 900), ("mid", 1800)])  # one peak + the mid fallback
        self.assertEqual(capture.plan_clips(3600, w["b"], [])[1][0], "pct25")  # heat_n 0 -> fallbacks

    def test_cmd_sample_writes_and_checks_s3_file(self):
        jl, cl = self.write_inputs(self.channels())
        args = argparse.Namespace(uploads=jl, classification=cl)
        with mock.patch.object(capture, "PILOT_LANES", ["laneA"]):
            capture.cmd_sample(args, expected=None)
            text = (capture.DATA_DIR / "capture_sample.csv").read_text()
            self.assertEqual(text.splitlines()[0], "lane,pair,role,video_id,channel_id,age_days,views,premiere")  # = pilot_pairs.csv
            out = list(csv.DictReader(io.StringIO(text)))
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
            s3([("h1", "hit", "h1"), ("h1", "partner", "n1"), ("h4", "hit", "h4"), ("h4", "partner", "n4")])  # other pair numbering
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

    def test_short_clip_and_probe_knobs(self):
        self.assertEqual(capture.plan_clips(14, None, [], clip_s=3), [("60s", 10), ("pct25", 3), ("mid", 7)])
        self.assertEqual(capture.probe_starts(14, probe_s=5), [1, 7, 8])

    def test_probe_starts(self):
        self.assertEqual(capture.probe_starts(1200), [120, 600, 1020])
        self.assertEqual(capture.probe_starts(70), [7, 9, 9])  # clamped to duration - 61


class DataDir(unittest.TestCase):
    def test_default_is_the_notes_data_dir(self):
        env = {k: v for k, v in os.environ.items() if k != "RULEBASE_DATA"}
        out = subprocess.run([sys.executable, "-c", "import capture; print(capture.DATA_DIR)"], cwd=Path(__file__).parent, env=env,
                             capture_output=True, text=True, check=True).stdout.strip()
        self.assertTrue(out.endswith("side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956/data"), out)
        self.assertNotIn("analysis_inputs", out)

    def test_refuses_data_dir_inside_the_owner_checkout(self):
        for bad in ("/Users/tsunanory/Desktop/niche_finder/analysis_inputs/rulebase", "/Users/tsunanory/Desktop/niche_finder",
                    "/Users/tsunanory/Desktop/niche_finder/.claude/worktrees/x/data",
                    "/users/tsunanory/desktop/niche_finder/analysis_inputs/rulebase",  # APFS is case-insensitive
                    "/Users/Tsunanory/Desktop/NICHE_FINDER/data", "/USERS/TSUNANORY/DESKTOP/NICHE_FINDER"):
            with mock.patch.object(capture, "DATA_DIR", Path(bad)):
                with self.assertRaises(SystemExit) as cm:
                    capture.check_data_dir()
                self.assertEqual(cm.exception.code, 2, bad)
        with mock.patch.object(capture, "DATA_DIR", Path(tempfile.gettempdir()) / "ok"):
            capture.check_data_dir()  # outside: fine

    def test_main_refuses_before_writing_anything(self):
        with mock.patch.object(capture, "DATA_DIR", Path("/Users/tsunanory/Desktop/niche_finder/analysis_inputs/rulebase")):
            with mock.patch.object(capture, "write_csv") as w:
                for argv in (["sample"], ["run", "--go", "box"], ["summary"]):
                    with self.assertRaises(SystemExit) as cm:
                        capture.main(argv)
                    self.assertEqual(cm.exception.code, 2, argv)
                self.assertFalse(w.called)


YT = "https://www.youtube.com"


class Collector(Tmp):
    """Owner rule 2026-10-21: no YouTube access from this Mac or any home-network device; only a remote collector may run."""

    def host(self, name, remote="1"):
        env = {k: v for k, v in os.environ.items() if k != capture.REMOTE_ENV}
        if remote is not None:
            env[capture.REMOTE_ENV] = remote
        p1 = mock.patch.dict(os.environ, env, clear=True)
        p2 = mock.patch.object(capture.socket, "gethostname", return_value=name)
        p1.start(), p2.start()
        self.addCleanup(p1.stop), self.addCleanup(p2.stop)

    def test_needs_the_env_flag(self):
        for flag in (None, "", "0", "true", "yes", "11"):
            self.host("collector-01", remote=flag)
            self.assertIn(capture.REMOTE_ENV, capture.collector_refusal(YT) or "", flag)

    def test_denied_and_home_network_hosts(self):
        for name in ("MacBookAir.lan", "macbookair.LAN", "tsunanory", "TSUNANORY", "Ivans-Mac-mini.local", "ivans-mac-mini.LOCAL",
                     "bee", "Bee", "ivans-mac-mini", "macbookair", "someone-else.lan", "printer.local", "bee.lan", ""):
            self.host(name)
            self.assertIsNotNone(capture.collector_refusal(YT), name)

    def test_remote_hosts_pass(self):
        for name in ("collector-01", "vps-12345.example.com", "bee-server", "ip-10-0-0-5.ec2.internal"):
            self.host(name)
            self.assertIsNone(capture.collector_refusal(YT), name)

    def test_loopback_is_always_allowed_for_offline_tests(self):
        self.host("MacBookAir.lan", remote=None)
        for url in ("http://127.0.0.1:8000/watch?v=a", "http://localhost:1/x", "http://[::1]:5/"):
            self.assertIsNone(capture.collector_refusal(url), url)

    def test_run_refuses_with_exit_3_before_any_browser_or_file(self):
        RunLoop.sample(self, ["a"])
        self.host("MacBookAir.lan", remote=None)
        args = RunLoop.args(self, base_url=YT)
        err = io.StringIO()
        with mock.patch.object(capture, "browser_session") as b, mock.patch("sys.stderr", err):
            with self.assertRaises(SystemExit) as cm:
                capture.cmd_run(args, analyze=object())
        self.assertEqual(cm.exception.code, 3)
        self.assertFalse(b.called)
        self.assertIn("remote collector", err.getvalue())
        self.assertFalse((capture.DATA_DIR / "capture.log").exists())
        self.assertFalse((capture.DATA_DIR / "YT_STOP").exists())

    def test_run_still_needs_go_on_a_remote_collector(self):
        RunLoop.sample(self, ["a"])
        self.host("collector-01")
        with mock.patch.object(capture, "browser_session") as b:
            self.assertEqual(capture.cmd_run(RunLoop.args(self, base_url=YT, go=None), analyze=object()), 2)
        self.assertFalse(b.called)

    def test_run_proceeds_on_a_remote_collector_with_go(self):
        RunLoop.sample(self, ["a"])
        self.host("collector-01")
        sessions = mock.MagicMock()
        sessions.return_value.__enter__.return_value = (None, None)
        with mock.patch.object(capture, "browser_session", sessions), mock.patch.object(capture, "process_video", return_value="ok") as pv:
            self.assertEqual(capture.cmd_run(RunLoop.args(self, base_url=YT), analyze=object()), 0)
        self.assertEqual(pv.call_args[0][3], f"{YT}/watch?v=a")

    def test_process_video_cannot_be_used_to_bypass_the_gate(self):
        self.host("MacBookAir.lan", remote=None)
        page = mock.MagicMock()
        with self.assertRaises(SystemExit) as cm:
            capture.process_video(page, {"video_id": "a", "channel_id": "c"}, object(), f"{YT}/watch?v=a")
        self.assertEqual(cm.exception.code, 3)
        self.assertFalse(page.goto.called)

    def test_main_run_refuses_from_the_command_line(self):
        self.host("MacBookAir.lan", remote=None)
        with mock.patch.object(capture, "browser_session") as b:
            with self.assertRaises(SystemExit) as cm:
                capture.main(["run", "--go", "box"])
        self.assertEqual(cm.exception.code, 3)
        self.assertFalse(b.called)


class Guards(Tmp):
    def test_wall_reason(self):
        for url, status, want in [("https://www.google.com/sorry/index?x=1", 200, "sorry"), ("https://consent.youtube.com/m?x", 200, "consent"),
                                  ("https://www.youtube.com/watch?v=a", 403, "403"), ("https://www.youtube.com/watch?v=a", 429, "429"),
                                  ("https://www.youtube.com/watch?v=a", 200, None), ("http://127.0.0.1:1/", 200, None)]:
            self.assertEqual(capture.wall_reason(url, status), want, (url, status))

    def test_which_goto_errors_are_walls(self):
        yt = "at https://www.youtube.com/watch?v=abc"
        for text, want in [(f"Page.goto: net::ERR_HTTP_RESPONSE_CODE_FAILURE {yt}", True),
                           (f"Page.goto: Timeout 60000ms exceeded. navigating to {yt}", False),
                           (f"Page.goto: net::ERR_NAME_NOT_RESOLVED {yt}", False),
                           (f"Page.goto: net::ERR_INTERNET_DISCONNECTED {yt}", False),
                           (f"Page.goto: net::ERR_CONNECTION_REFUSED {yt}", False)]:
            self.assertEqual(capture.is_wall_error(Exception(text)), want, text)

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


PAGE = """<!doctype html><title>fixture</title>
<div id="movie_player"><video id="v" src="clip.webm" muted playsinline preload="auto" width="640" height="360"></video></div>"""


def pcm_seconds(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    return len(raw) / 4 / 16000


class _Quiet(SimpleHTTPRequestHandler):
    """Static handler WITH Range support: without it Chrome treats the file as unseekable and currentTime never moves."""

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def do_GET(self):
        if self.path.startswith("/watch"):
            self.path = "/index.html"
        m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        path = self.translate_path(self.path)
        if not m or not os.path.isfile(path):
            return super().do_GET()
        size = os.path.getsize(path)
        a, b = int(m.group(1) or 0), int(m.group(2) or size - 1)
        b = min(b, size - 1)
        with open(path, "rb") as f:
            f.seek(a)
            body = f.read(b - a + 1)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {a}-{b}/{size}")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@unittest.skipUnless(HAVE_BROWSER, "Playwright or the Chrome binary is not available")
class SmokeTest(unittest.TestCase):
    """Real headless Chrome (fresh temp profile) against a local page on 127.0.0.1: never YouTube."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="s4smoke-"))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10", "-f", "lavfi",
                        "-i", "sine=frequency=440:sample_rate=48000", "-t", "14", "-c:v", "libvpx-vp9", "-b:v", "200k",
                        "-c:a", "libopus", str(cls.tmp / "clip.webm")], check=True)
        (cls.tmp / "index.html").write_text(PAGE)
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Quiet, directory=str(cls.tmp)))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/index.html"
        cls.profiles = []
        real = tempfile.mkdtemp
        with mock.patch.object(capture.tempfile, "mkdtemp", side_effect=lambda **k: cls.profiles.append(real(**k)) or cls.profiles[-1]):
            cls.cm = capture.browser_session()
            cls.ctx, cls.page = cls.cm.__enter__()
        cls.page.goto(cls.url)

    @classmethod
    def tearDownClass(cls):
        cls.cm.__exit__(None, None, None)
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_clip_length_within_20_percent(self):
        self.assertAlmostEqual(capture.video_ready(self.page), 14, delta=1)
        dest = self.tmp / "out.webm"
        capture.record_clip(self.page, 2, 5, dest)
        sec = pcm_seconds(dest)
        print(f"\nrecorded {sec:.2f} s for a 5 s request")
        self.assertLessEqual(abs(sec - 5) / 5, 0.2)

    def test_seek_screenshot_gives_distinct_frames(self):
        import numpy as np
        a, b, a2 = (capture.shot_gray(self.page, t) for t in (1, 7, 1))
        self.assertEqual(a.shape, (36, 64))
        d = lambda x, y: float(np.abs(x.astype(int) - y.astype(int)).mean())
        print(f"\nframe diff t1 vs t7 = {d(a, b):.2f}, t1 vs t1 again = {d(a, a2):.2f}")
        self.assertGreater(d(a, b), 1.0)
        self.assertLess(d(a, a2), 0.5)

    def test_assert_signed_out(self):
        p = self.ctx.new_page()
        try:
            p.set_content('<a aria-label="Sign in" href="#">Sign in</a>')
            capture.assert_signed_out(p)
            p.set_content('<button id="avatar-btn">me</button>')
            with self.assertRaises(capture.SignedInError):
                capture.assert_signed_out(p)
            p.set_content("<p>no masthead at all</p>")
            with self.assertRaises(capture.SignedInError):
                capture.assert_signed_out(p, wait_ms=300)
        finally:
            p.close()

    def test_close_consent_declines(self):
        p = self.ctx.new_page()
        try:
            p.set_content('<div role="dialog"><button aria-label="Reject all" onclick="this.parentNode.remove()">Reject all</button></div>')
            self.assertTrue(capture.close_consent(p))
            self.assertEqual(p.locator("[role=dialog]").count(), 0)
            self.assertFalse(capture.close_consent(p))
        finally:
            p.close()


@unittest.skipUnless(HAVE_BROWSER, "Playwright or the Chrome binary is not available")
class SessionCleanup(unittest.TestCase):
    def test_profile_is_gone_afterwards(self):
        made = []
        real = tempfile.mkdtemp
        with mock.patch.object(capture.tempfile, "mkdtemp", side_effect=lambda **k: made.append(real(**k)) or made[-1]):
            with capture.browser_session() as (ctx, page):
                self.assertTrue(Path(made[0]).exists())
                page.set_content("<p>x</p>")
        self.assertEqual(len(made), 1)
        self.assertFalse(Path(made[0]).exists())


class Summary(unittest.TestCase):
    def test_summarize(self):
        samp = [{"lane": "laneA", "pair": "1", "role": "hit", "video_id": "h"}, {"lane": "laneA", "pair": "1", "role": "partner", "video_id": "p"}]
        fr = [{"video_id": "h", "visual_kind": "subtle_loop", "static": "0", "loop_s": "8", "cuts_per_min": "0", "motion_mean": "0.9"},
              {"video_id": "p", "visual_kind": "still", "static": "1", "loop_s": "", "cuts_per_min": "0", "motion_mean": "0.0"}]
        ac = lambda v, reason, bpm, voc, g: {"video_id": v, "clip_reason": reason, "bpm": bpm, "vocals": voc, "genre_tags": g,
                                             "lyrics_theme": "love" if voc == "1" else ""}
        au = [ac("h", "60s", "70", "1", "R&B;soul"), ac("h", "peak1", "80", "0", "R&B"), ac("p", "60s", "90", "0", "jazz")]
        auto = [{"video_id": "h", "static_proxy": "0"}, {"video_id": "p", "static_proxy": "1"}]
        text = capture.summarize(samp, fr, au, auto)
        self.assertIn("proves nothing", text)
        self.assertIn("- hit: videos 1", text)
        self.assertIn("{'subtle_loop': 1}", text)
        self.assertIn("vocal 1/1", text)                 # hit: any-vocal over its clips
        self.assertIn("static=1 & proxy=1: 1", text)     # p agrees
        self.assertIn("static=0 & proxy=0: 1", text)     # h agrees
        self.assertIn("peak clips n=1: vocal 0/1", text)  # peak vs 60 s of the SAME videos
        self.assertIn("60s clips of those videos n=1: vocal 1/1", text)
        self.assertIn("motion_mean n=2", text)

    def test_empty_inputs_do_not_crash(self):
        self.assertIn("no frames rows yet", capture.summarize([], [], [], []))


MARK = "zxqmarker"


class FakeAnalyze:
    """Stands in for audio_atoms.analyze_clips: a 'transcript' full of marker words goes in, only features may come out."""

    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def __call__(self, clips, tmp, clip_s=45):
        import audio_atoms
        self.calls.append(len(clips))
        if self.fail:
            raise RuntimeError(MARK + " tool crashed")
        assert all(Path(c).exists() for c in clips)
        segs = [{"text": f"{MARK}one {MARK}two love you baby darling kiss me tonight", "no_speech_prob": 0.1}]
        ac = {"bpm": 140.0, "key": "A minor", "key_confidence": 0.9, "genre": ["R&B"], "mood": ["sad"], "instruments": ["piano"]}
        return [(ac, audio_atoms.lyric_features(segs, "en", clip_s)) for _ in clips]


class RunLoop(Tmp):
    """cmd_run's guards, with the browser and the analyzer mocked out."""

    def args(self, **kw):
        base = dict(go="box", max=20, base_url="http://127.0.0.1:1", whisper_model="small", no_tags=True, motion_t=0.3,
                    sleep=0, probe_s=5, clip_s=3)
        return argparse.Namespace(**{**base, **kw})

    def sample(self, ids):
        capture.write_csv(capture.DATA_DIR / "capture_sample.csv", capture.SAMPLE_COLS,
                          [{"lane": "l", "pair": 1, "role": "hit", "video_id": i, "channel_id": "c", "age_days": 9, "views": 1,
                            "premiere": 0} for i in ids])

    def run_mocked(self, args):
        calls = []
        sessions = mock.MagicMock()
        sessions.return_value.__enter__.return_value = (None, None)
        with mock.patch.object(capture, "browser_session", sessions), \
                mock.patch.object(capture, "process_video", side_effect=lambda page, row, *a, **k: calls.append(row["video_id"]) or "ok"):
            code = capture.cmd_run(args, analyze=object())
        return code, calls, sessions.called

    def test_needs_go(self):
        self.sample(["a"])
        code, calls, opened = self.run_mocked(self.args(go=None))
        self.assertEqual((code, calls, opened), (2, [], False))

    def test_stop_file_blocks_before_browser(self):
        self.sample(["a"])
        capture.trip_stop("https://www.youtube.com/watch?v=x", 429)
        with self.assertRaises(SystemExit) as cm:
            self.run_mocked(self.args())
        self.assertEqual(cm.exception.code, 4)

    def test_cap_and_resume(self):
        self.sample(["a", "b", "c"])
        capture.log_line("a", "ok", 1)
        code, calls, _ = self.run_mocked(self.args())
        self.assertEqual((code, calls), (0, ["b", "c"]))  # a is done
        for i in range(capture.DAILY_CAP):
            capture.log_line(f"x{i}", "error:Timeout", 1)
        code, calls, opened = self.run_mocked(self.args())
        self.assertEqual((code, calls, opened), (0, [], False))  # cap reached: no browser

    def test_max_limits(self):
        self.sample(["a", "b", "c"])
        self.assertEqual(self.run_mocked(self.args(max=2))[1], ["a", "b"])


@unittest.skipUnless(HAVE_BROWSER, "Playwright or the Chrome binary is not available")
class RunEndToEnd(Tmp):
    """cmd_run with the REAL browser against the local fixture page and a fake analyzer: files, log, leaks, temp dirs."""

    def serve(self):
        src = Path(tempfile.mkdtemp(prefix="s4e2e-"))
        self.addCleanup(shutil.rmtree, src, ignore_errors=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10", "-f", "lavfi", "-i",
                        "sine=frequency=440:sample_rate=48000", "-t", "14", "-c:v", "libvpx-vp9", "-b:v", "200k", "-c:a", "libopus",
                        str(src / "clip.webm")], check=True)
        (src / "index.html").write_text(PAGE)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Quiet, directory=str(src)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        RunLoop.sample(self, ["vid123"])
        return RunLoop.args(self, base_url=f"http://127.0.0.1:{srv.server_address[1]}")

    def run_cmd(self, args, analyze):
        import io
        from contextlib import redirect_stderr, redirect_stdout
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = capture.cmd_run(args, analyze=analyze)
        return code, out.getvalue() + err.getvalue()

    def leftovers(self):
        return {d for d in os.listdir(tempfile.gettempdir()) if d.startswith(("s4clips-", "s4prof-"))}

    def test_end_to_end(self):
        args = self.serve()
        before = self.leftovers()
        fake = FakeAnalyze()
        code, said = self.run_cmd(args, fake)
        self.assertEqual(code, 0, said)
        log = (capture.DATA_DIR / "capture.log").read_text().splitlines()
        self.assertEqual(len(log), 1)
        utc, vid, status, secs = log[0].split()
        self.assertEqual((vid, status), ("vid123", "ok"), log)
        fr = list(csv.DictReader(io.StringIO((capture.DATA_DIR / "atoms_frames.csv").read_text())))
        au = list(csv.DictReader(io.StringIO((capture.DATA_DIR / "atoms_audio.csv").read_text())))
        self.assertEqual((len(fr), fr[0]["probes"], fr[0]["video_id"], fr[0]["channel_id"]), (1, "3", "vid123", "c"))
        self.assertIn(fr[0]["visual_kind"], ("still", "subtle_loop", "slideshow", "full_motion"))
        self.assertEqual([r["clip_reason"] for r in au], ["60s", "pct25", "mid"])
        self.assertEqual((au[0]["bpm"], au[0]["bpm_octave_flag"], au[0]["lyrics_theme"], au[0]["vocals"]), ("70.0", "1", "love", "1"))
        self.assertEqual(fake.calls, [3])  # ONE batch for the whole video
        # no transcript word anywhere: CSVs, log, DATA_DIR files, stdout/stderr
        self.assertNotIn(MARK, said + "".join(p.read_text() for p in capture.DATA_DIR.iterdir() if p.is_file()))
        self.assertEqual(self.leftovers() - before, set())  # nothing left behind in the temp dir
        code, _ = self.run_cmd(args, fake)  # resume: a second run finds nothing to do
        self.assertEqual(code, 0)
        self.assertEqual(len((capture.DATA_DIR / "capture.log").read_text().splitlines()), 1)

    def test_systemexit_from_the_analyzer_still_counts_toward_the_cap(self):
        args = self.serve()

        def dies(clips, tmp, clip_s=45):
            raise SystemExit("uv not found on PATH")

        with self.assertRaises(SystemExit):
            self.run_cmd(args, dies)
        self.assertEqual(capture.today_count(), 1)  # the visited page is in capture.log
        self.assertEqual((capture.DATA_DIR / "capture.log").read_text().split()[1:3], ["vid123", "aborted"])
        self.assertEqual(capture.done_ids(), set())  # and it is retried, not "done"
        self.assertTrue((capture.DATA_DIR / "atoms_frames.csv").exists())

    def wall_case(self, status, body):
        """A local server that answers every GET with `status` and `body` (empty body = Chromium raises from goto)."""
        class Wall429(SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Wall429)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        RunLoop.sample(self, ["vidA", "vidB"])
        args = RunLoop.args(self, base_url=f"http://127.0.0.1:{srv.server_address[1]}")
        called = []
        code, said = self.run_cmd(args, lambda *a, **k: called.append(1))
        self.assertEqual(code, 5, said)  # wall: exit code 5
        stop = (capture.DATA_DIR / "YT_STOP").read_text().splitlines()
        self.assertEqual(len(stop), 1, stop)
        log = (capture.DATA_DIR / "capture.log").read_text().splitlines()
        self.assertEqual(len(log), 1, log)  # vidB was never visited
        self.assertEqual(log[0].split()[1], "vidA")
        self.assertEqual(called, [])
        return stop[0], log[0].split()[2]

    def test_a_dead_connection_is_a_plain_error_not_a_wall(self):
        import socket
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()  # nothing listens here: ERR_CONNECTION_REFUSED, like a dropped Wi-Fi or a DNS failure
        RunLoop.sample(self, ["vidA", "vidB"])
        code, said = self.run_cmd(RunLoop.args(self, base_url=f"http://127.0.0.1:{port}"), lambda *a, **k: None)
        self.assertEqual(code, 0, said)
        self.assertFalse((capture.DATA_DIR / "YT_STOP").exists())  # the shared stop file is for real walls only
        log = [l.split() for l in (capture.DATA_DIR / "capture.log").read_text().splitlines()]
        self.assertEqual([(l[1], l[2]) for l in log], [("vidA", "error:Error"), ("vidB", "error:Error")])  # both visited and counted
        self.assertEqual(capture.today_count(), 2)

    def test_empty_body_429_is_a_wall(self):
        stop, status = self.wall_case(429, b"")
        self.assertTrue(stop.startswith("S4 ") and "vidA" in stop, stop)
        self.assertEqual(status, "wall:goto-failed")

    def test_empty_body_403_is_a_wall(self):
        self.assertEqual(self.wall_case(403, b"")[1], "wall:goto-failed")

    def test_429_with_a_body_is_a_wall(self):
        stop, status = self.wall_case(429, b"<html>too many</html>")
        self.assertTrue(stop.endswith(" 429"), stop)
        self.assertEqual(status, "wall:429")

    def test_audio_failure_keeps_frames_and_leaks_nothing(self):
        args = self.serve()
        before = self.leftovers()
        code, said = self.run_cmd(args, FakeAnalyze(fail=True))
        self.assertEqual(code, 0)
        self.assertEqual((capture.DATA_DIR / "capture.log").read_text().split()[2], "partial_audio")
        self.assertTrue((capture.DATA_DIR / "atoms_frames.csv").exists())
        self.assertFalse((capture.DATA_DIR / "atoms_audio.csv").exists())
        self.assertNotIn(MARK, said + "".join(p.read_text() for p in capture.DATA_DIR.iterdir() if p.is_file()))
        self.assertEqual(self.leftovers() - before, set())


if __name__ == "__main__":
    unittest.main()
