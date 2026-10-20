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


class TestLeaves(Tmp):
    def table(self, meta, **atoms):
        write_atoms(self.dir, meta, **atoms)
        return portrait.load_table(self.dir)[0]

    def test_all_39_leaf_keys_even_when_empty(self):
        L = portrait.leaves([])
        self.assertEqual(list(L), portrait.LEAF_KEYS)
        self.assertEqual(len(L), 39)
        self.assertTrue(all(L[k] == (None, 0) for k in L))

    def test_median_with_n(self):
        vs = self.table([mk("a1", "A", duration_s=1200), mk("a2", "A", duration_s=3600), mk("a3", "A", duration_s=7200)])
        L = portrait.leaves(vs)
        self.assertEqual(L["length.duration_median_min"], (60.0, 3))
        self.assertEqual(L["length.duration_iqr_min"], ([40.0, 90.0], 3))
        self.assertEqual(L["title.len_median"], (40.0, 3))

    def test_share_with_n(self):
        vs = self.table([mk("a1", "A", title_has_year=1), mk("a2", "A"), mk("a3", "A")])
        self.assertEqual(portrait.leaves(vs)["title.year_share"], (0.3333, 3))

    def test_null_when_source_absent_and_static_never_merged(self):
        meta = [mk("a1", "A"), mk("a2", "A")]
        L = portrait.leaves(self.table(meta))
        self.assertEqual(L["visual.static_share"], (None, 0))
        self.assertEqual(L["visual.static_proxy_share"], (None, 0))
        self.assertEqual(L["thumbnail.red_share_median"], (None, 0))
        L = portrait.leaves(self.table(meta, auto=[dict(video_id="a1", channel_id="A", static_proxy=1),
                                                   dict(video_id="a2", channel_id="A", static_proxy=1)]))
        self.assertEqual(L["visual.static_proxy_share"], (1.0, 2))
        self.assertEqual(L["visual.static_share"], (None, 0))  # proxy never fills the frames leaf
        L = portrait.leaves(self.table(meta, frames=[dict(video_id="a1", channel_id="A", static=1, animated=0, visual_kind="still"),
                                                     dict(video_id="a2", channel_id="A", static=0, animated=1, visual_kind="full_motion", loop_s=12, cuts_per_min=3)]))
        self.assertEqual(L["visual.static_share"], (0.5, 2))
        self.assertEqual(L["visual.animated_share"], (0.5, 2))
        self.assertEqual(L["visual.loop_s_median"], (12.0, 1))
        self.assertEqual(L["visual.cuts_per_min"], (3.0, 1))
        self.assertEqual(L["visual.visual_kind_top"], ("full_motion", 2))  # tie -> alphabetical

    def test_two_axis_tags_count_in_both(self):
        vs = self.table([mk("a1", "A", season="autumn;halloween"), mk("a2", "A", season="autumn"), mk("a3", "A")])
        L = portrait.leaves(vs)
        self.assertEqual(L["axes.season"], ({"autumn": 0.6667, "halloween": 0.3333}, 3))
        self.assertEqual(L["axes.base"], ({"L1": 1.0}, 3))
        self.assertEqual(L["axes.mood"], ({}, 3))

    def test_cadence(self):
        vs = self.table([mk("a1", "A", age=14), mk("a2", "A", age=21), mk("a3", "A", age=28)])
        L = portrait.leaves(vs)
        self.assertEqual(L["cadence.uploads_per_week"], (1.0, 3))  # (3-1) / (14 d / 7)
        self.assertEqual(L["cadence.weekday_mode"], ("Thu", 3))
        self.assertEqual(L["cadence.hour_mode_utc"], (13, 3))
        self.assertEqual(portrait.leaves(vs[:2])["cadence.uploads_per_week"], (None, 0))  # n < 3

    def test_templates_need_repeat(self):
        vs = self.table([mk("a1", "A", title_template="t a #"), mk("a2", "A", title_template="t a #"),
                         mk("a3", "A", title_template="t b #")])
        self.assertEqual(portrait.leaves(vs)["title.templates"], ({"t a #": 0.6667}, 3))
        vs = self.table([mk("a1", "A", title_template="t a #"), mk("a2", "A", title_template="t b #")])
        self.assertEqual(portrait.leaves(vs)["title.templates"], (None, 0))

    def test_palette_bucket_and_text_layout(self):
        vs = self.table([mk("a1", "A"), mk("a2", "A")], thumb=[
            dict(video_id="a1", channel_id="A", palette="#112233;#aabbcc", red_share=0.4, text_share=0.1, layout="center"),
            dict(video_id="a2", channel_id="A", palette="#102030;#000000", red_share=0.2, text_share=0.3, layout="center")])
        L = portrait.leaves(vs)
        self.assertEqual(L["thumbnail.palette_top"], ({"#002020": 1.0}, 2))
        self.assertEqual(L["thumbnail.red_share_median"], (0.3, 2))
        self.assertEqual(L["thumbnail.text_share"], (0.2, 2))
        self.assertEqual(L["thumbnail.layout_top"], ("center", 2))

    def test_reuse_leaves(self):
        meta = [mk("a1", "A"), mk("a2", "A"), mk("a3", "A"), mk("b1", "B")]
        vs = self.table(meta, thumb=[
            dict(video_id="a1", channel_id="A", reuse_group="g1", reuse_prev_dist=""),
            dict(video_id="a2", channel_id="A", reuse_group="", reuse_prev_dist=3),
            dict(video_id="a3", channel_id="A", reuse_group="", reuse_prev_dist=20),
            dict(video_id="b1", channel_id="B", reuse_group="g1", reuse_prev_dist="")])
        L = portrait.leaves([v for v in vs if v["channel_id"] == "A"])
        self.assertEqual(L["thumbnail.reuse_inside"], (0.5, 2))
        self.assertEqual(L["thumbnail.reuse_cross_group"], (0.3333, 3))

    def test_heat_leaves(self):
        meta = [mk("a1", "A", duration_s=3600), mk("a2", "A", duration_s=7200), mk("a3", "A")]
        vs = self.table(meta, watch=[
            dict(video_id="a1", channel_id="A", heat_n=100, heat_peak1_s=360, heat_intro_drop=0.3),
            dict(video_id="a2", channel_id="A", heat_n=100, heat_peak1_s=1440, heat_intro_drop=0.5),
            dict(video_id="a3", channel_id="A", heat_n=0)])
        L = portrait.leaves(vs)
        self.assertEqual(L["engagement.heat_peak_rel_median"], (0.15, 2))
        self.assertEqual(L["engagement.heat_intro_drop_median"], (0.4, 2))

    def test_likes_per_1k_skips_missing(self):
        vs = self.table([mk("a1", "A", views=1000, likes=50, comments=10), mk("a2", "A", views=1000, likes="", comments=""),
                         mk("a3", "A", views=2000, likes=20, comments=4), mk("a4", "A", views=0, likes=0, comments=0)])
        L = portrait.leaves(vs)
        self.assertEqual(L["engagement.likes_per_1k"], (30.0, 2))
        self.assertEqual(L["engagement.comments_per_1k"], (6.0, 2))
        self.assertEqual(L["engagement.premiere_share"], (0.0, 4))

    def test_sound_leaves(self):
        meta = [mk("a1", "A", track_count=10, vocal_hint="vocal"), mk("a2", "A", track_count=20, vocal_hint="instrumental"),
                mk("a3", "A")]
        vs = self.table(meta, audio=[
            dict(video_id="a1", channel_id="A", bpm=80, key="C minor", vocals=0, lyrics_theme="night", rhyme_scheme="AABB"),
            dict(video_id="a1", channel_id="A", bpm=100, key="C minor", vocals=0, lyrics_theme="night", rhyme_scheme="AABB"),
            dict(video_id="a2", channel_id="A", bpm=120, key="D major", vocals=1, lyrics_theme="love", rhyme_scheme="free")])
        L = portrait.leaves(vs)
        self.assertEqual(L["sound.tracks_per_video"], (15.0, 2))
        self.assertEqual(L["sound.bpm_median"], (105.0, 2))   # per-video bpm 90 and 120
        self.assertEqual(L["sound.bpm_range"], ([90.0, 120.0], 2))
        self.assertEqual(L["sound.bpm_n_clips"], (3, 2))
        self.assertEqual(L["sound.key_top"], ("C minor", 2))
        self.assertEqual(L["sound.vocal_share"], (0.5, 2))    # a1 audio 0 beats hint "vocal"; a2 audio 1; a3 excluded
        self.assertEqual(L["sound.lyric_themes"], ({"love": 0.5, "night": 0.5}, 2))
        self.assertEqual(L["sound.rhyme_top"], ("AABB", 2))
        self.assertEqual(L["sound.vocal_label"], ("instrumental", 3))
        self.assertEqual(L["visual.persona_label"], (0, 3))


if __name__ == "__main__":
    unittest.main()
