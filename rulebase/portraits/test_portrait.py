"""Tests for portrait.py — synthetic fixtures only (no real ids, titles or handles)."""
import csv
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import portrait

AS_OF = datetime(2026, 10, 15, 13, 30, tzinfo=timezone.utc)

META_COLS = ("video_id channel_id lane canonical_niche target content_origin vocal_label persona_label published "
             "age_days duration_s views likes comments vpd eligible window hit premiere title_len title_has_year "
             "title_template season function mood vocal_hint has_chapters track_count tracks_source desc_len "
             "tags_count thumb_url").split()
THUMB_COLS = ("video_id channel_id fetched_at thumb_res w h phash palette red_share warm_share sat_mean val_mean "
              "contrast has_text text_share face_count layout reuse_group reuse_prev_dist").split()
AUTO_COLS = "video_id channel_id fetched_at d12 d23 d13 static_proxy".split()
WATCH_COLS = ("video_id channel_id fetched_at http_status heat_n heat_peak1_s heat_peak2_s heat_peak3_s "
              "heat_peak1_score heat_intro_drop heat_mean chapters_n track_at_60s track_at_peak1 track_at_peak2 "
              "peak_track_is_first").split()
FRAMES_COLS = ("video_id channel_id fetched_at probes motion_mean static animated visual_kind loop_s cuts_per_min "
               "mascot_hint").split()
AUDIO_COLS = ("video_id channel_id fetched_at clip_at_s clip_reason bpm bpm_octave_flag key key_conf vocals "
              "genre_tags mood_tags instrument_tags lyrics_lang lyrics_theme rhyme_scheme words_per_min").split()


def mk(video_id, channel_id, lane="L1", age=15.0, views=5000, **over):
    """One atoms_meta row. window / hit / vpd / published are derived from age + views like S1 does (§3)."""
    row = dict.fromkeys(META_COLS, "")
    eligible = over.pop("eligible", 1)
    window = int(eligible and 7 <= age <= 30)
    row.update(video_id=video_id, channel_id=channel_id, lane=lane, canonical_niche=lane, target="target",
               content_origin="ai_original", vocal_label="instrumental", persona_label="0",
               published=(AS_OF - timedelta(days=age)).strftime("%Y-%m-%dT%H:%M:%SZ"), age_days=age,
               duration_s=3600, views=views, likes=50, comments=5, vpd=views / age if age >= 1 else "",
               eligible=eligible, window=window, hit=(int(views >= 10000) if window else ""), premiere=0,
               title_len=40, title_has_year=0, title_template="title #", season="", function="", mood="",
               vocal_hint="", has_chapters=0, thumb_url="x")
    row.update(over)
    return row


def write_csv(path, cols, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in cols})


def write_atoms(d, meta, thumb=None, auto=None, watch=None, frames=None, audio=None):
    d = Path(d)
    write_csv(d / "atoms_meta.csv", META_COLS, meta)
    for name, cols, rows in (("thumb", THUMB_COLS, thumb), ("autoframes", AUTO_COLS, auto),
                             ("watch", WATCH_COLS, watch), ("frames", FRAMES_COLS, frames),
                             ("audio", AUDIO_COLS, audio)):
        if rows is not None:
            write_csv(d / f"atoms_{name}.csv", cols, rows)


class Tmp(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)


class TestLoadTable(Tmp):
    def test_meta_only_table(self):
        write_atoms(self.dir, [mk("a1", "A"), mk("b1", "B"), mk("c1", "C", lane="L2", age=3, views=9)])
        videos, sources = portrait.load_table(self.dir)
        self.assertEqual({v["channel_id"] for v in videos}, {"A", "B", "C"})
        self.assertEqual(list(sources), ["meta"])
        self.assertEqual(sources["meta"]["rows"], 3)
        self.assertFalse(any(v.get("has_thumb") for v in videos))
        c1 = next(v for v in videos if v["video_id"] == "c1")
        self.assertIsNone(c1["hit"])  # outside the window = no verdict, never 0
        self.assertEqual(next(v for v in videos if v["video_id"] == "a1")["hit"], 0)

    def test_audio_collapse(self):
        write_atoms(self.dir, [mk("a1", "A"), mk("a2", "A")], audio=[
            dict(video_id="a1", channel_id="A", bpm=80, key="C minor", vocals=0, lyrics_theme="night", rhyme_scheme="AABB"),
            dict(video_id="a1", channel_id="A", bpm=100, key="C minor", vocals=1, lyrics_theme="night", rhyme_scheme="free"),
            dict(video_id="a1", channel_id="A", bpm=90, key="D major", vocals=0, lyrics_theme="love", rhyme_scheme="AABB"),
        ])
        videos, _ = portrait.load_table(self.dir)
        a1 = next(v for v in videos if v["video_id"] == "a1")
        a2 = next(v for v in videos if v["video_id"] == "a2")
        self.assertEqual(a1["bpm"], 90)
        self.assertEqual(a1["bpm_n_clips"], 3)
        self.assertEqual(a1["vocal"], 1)  # any clip with vocals
        self.assertEqual(a1["key"], "C minor")
        self.assertEqual(a1["lyrics_theme"], "night")
        self.assertEqual(a1["rhyme_scheme"], "AABB")
        self.assertTrue(a1["has_audio"])
        self.assertFalse(a2.get("has_audio"))

    def test_vocal_fallback_order(self):
        write_atoms(self.dir, [
            mk("v1", "A", vocal_hint="instrumental"),  # audio says vocal -> audio wins
            mk("v2", "A", vocal_hint="vocal"),         # no audio -> hint
            mk("v3", "A", vocal_hint="instrumental"),
            mk("v4", "A", vocal_hint=""),              # nothing -> excluded
        ], audio=[dict(video_id="v1", channel_id="A", bpm=70, vocals=1)])
        videos, _ = portrait.load_table(self.dir)
        got = {v["video_id"]: v["vocal"] for v in videos}
        self.assertEqual(got, {"v1": 1, "v2": 1, "v3": 0, "v4": None})

    def test_reuse_cross_flag(self):
        write_atoms(self.dir, [mk("a1", "A"), mk("a2", "A"), mk("b1", "B"), mk("b2", "B")], thumb=[
            dict(video_id="a1", channel_id="A", reuse_group="g1"),
            dict(video_id="b1", channel_id="B", reuse_group="g1"),   # g1 spans two channels
            dict(video_id="a2", channel_id="A", reuse_group="g2"),
            dict(video_id="b2", channel_id="B", reuse_group="g3"),
        ])
        videos, _ = portrait.load_table(self.dir)
        got = {v["video_id"]: v["reuse_cross"] for v in videos}
        self.assertEqual(got, {"a1": True, "b1": True, "a2": False, "b2": False})


if __name__ == "__main__":
    unittest.main()
