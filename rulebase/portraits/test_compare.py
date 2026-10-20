"""Tests for compare.py — synthetic fixtures only (helpers come from test_portrait)."""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

import compare
from test_portrait import Tmp, mk, write_atoms
import portrait


class TestStats(unittest.TestCase):
    def test_wilson_known(self):
        lo, hi = compare.wilson(10, 20)
        self.assertAlmostEqual(lo, 0.2993, places=3)
        self.assertAlmostEqual(hi, 0.7007, places=3)
        lo, hi = compare.wilson(0, 20)
        self.assertEqual(lo, 0.0)
        self.assertAlmostEqual(hi, 0.1611, places=3)
        self.assertIsNone(compare.wilson(0, 0))

    def test_rate_cell_always_has_n(self):
        self.assertRegex(compare.rate_cell(3, 24), r"^12\.5 % \(3/24; 95 % CI 4\.3–31\.0\)$")
        self.assertEqual(compare.rate_cell(0, 0), "— (0/0)")


class TestFmt(unittest.TestCase):
    def test_bpm_range_row_says_it_is_a_sampled_range(self):
        import portrait as pt
        cols = [{k: (None, "n=0") for k in pt.LEAF_KEYS}]
        cols[0]["sound.bpm_range"] = ([90.0, 120.0], "n=2")
        row = next(ln for ln in compare.facet_table(["g"], cols) if "bpm_range" in ln)
        self.assertTrue(row.startswith("| sound.bpm_range (sampled range, n clips) † |"), row)

    def test_pipes_in_titles_cannot_break_a_table_cell(self):
        cell = compare.fmt({"night jazz | cafe vol.#": 0.5, "x": 0.25})
        self.assertNotRegex(cell, r"(?<!\\)\|")  # every | is escaped
        long = compare.fmt({"x" * 200: 0.5})
        self.assertLess(len(long), 80)                      # long title templates are cut for the table
        self.assertEqual(compare.fmt(None), "—")
        self.assertEqual(compare.fmt([1.0, 2.5]), "[1, 2.5]")


class TestPairRule(Tmp):
    def vids(self, meta):
        write_atoms(self.dir, meta)
        return portrait.load_table(self.dir)[0]

    def test_pair_rule(self):
        vs = self.vids([
            mk("h1", "A", age=10, views=20000), mk("h2", "A", age=12, views=20000),
            mk("n1", "A", age=11, views=10), mk("n2", "A", age=20, views=10),      # n2 too far from both hits
            mk("h3", "B", age=10, views=20000), mk("na", "B", age=8, views=10), mk("nb", "B", age=12, views=10),
            mk("h4", "C", age=10, views=20000), mk("c9", "C", age=9, views=10, eligible=0),  # not window -> no partner
            mk("x1", "D", age=10, views=10),                                        # other channel never a partner
        ])
        pairs = {h["video_id"]: (p["video_id"] if p else None) for h, p in compare.pair_rule(vs)}
        self.assertEqual(pairs, {"h1": "n1", "h2": None, "h3": "na", "h4": None})  # tie in B -> smaller video_id
        self.assertEqual([h["video_id"] for h, _ in compare.pair_rule(vs)], ["h1", "h2", "h3", "h4"])  # sorted by id

    def test_partner_used_once(self):
        vs = self.vids([mk("h1", "A", age=10, views=20000), mk("h2", "A", age=10.5, views=20000),
                        mk("n1", "A", age=11, views=10)])
        got = [(h["video_id"], p["video_id"] if p else None) for h, p in compare.pair_rule(vs)]
        self.assertEqual(got, [("h1", "n1"), ("h2", None)])

    def test_hits_are_walked_by_video_id_whatever_the_input_order(self):
        # one non-hit, two hits equally far from it: the smaller hit id must win it, in any input order
        rows = [mk("h_b", "A", age=10.2, views=20000), mk("n1", "A", age=10.1, views=10), mk("h_a", "A", age=10, views=20000)]
        for order in (rows, rows[::-1], [rows[1], rows[0], rows[2]]):
            got = [(h["video_id"], p["video_id"] if p else None) for h, p in compare.pair_rule(self.vids(order))]
            self.assertEqual(got, [("h_a", "n1"), ("h_b", None)])

    def test_tie_goes_to_smaller_video_id_even_when_listed_second(self):
        rows = [mk("h1", "A", age=10, views=20000), mk("n_z", "A", age=9, views=10), mk("n_a", "A", age=11, views=10)]
        got = [p["video_id"] for h, p in compare.pair_rule(self.vids(rows))]
        self.assertEqual(got, ["n_a"])

    def test_gap_of_exactly_five_days_pairs_and_more_does_not(self):
        rows = [mk("h1", "A", age=10, views=20000), mk("n1", "A", age=15, views=10),
                mk("h2", "B", age=10, views=20000), mk("n2", "B", age=15.5, views=10)]
        got = {h["video_id"]: p["video_id"] if p else None for h, p in compare.pair_rule(self.vids(rows))}
        self.assertEqual(got, {"h1": "n1", "h2": None})

    def test_boundary_pair_uses_exact_age_not_rounded_csv_age(self):
        # exact gap 4.99997 d (paired); the rounded csv ages 12.3456 / 17.3456 differ by 5.000000000000002 in floats
        vs = self.vids([mk("h1", "A", age=12.34564, age_days=12.3456, views=20000),
                        mk("n1", "A", age=17.34561, age_days=17.3456, views=10)])
        self.assertEqual([(h["video_id"], p["video_id"] if p else None) for h, p in compare.pair_rule(vs)],
                         [("h1", "n1")])


def window_lines(text):
    """Body lines (after the head's closing '---') that print a percent sign."""
    body = text.split("\n---\n", 1)[1]
    return [ln for ln in body.splitlines() if "%" in ln]


class CompareBase(Tmp):
    def ctx(self, meta, scope="replicable", **atoms):
        write_atoms(self.dir, meta, **atoms)
        videos, sources = portrait.load_table(self.dir)
        return compare.make_ctx(videos, sources, scope)


def hit_world():
    meta = []
    for i, age in enumerate((10, 11, 12), 1):
        meta.append(mk(f"a_h{i}", "A", age=age, views=20000, title_len=50))
    for i, age in enumerate((10.5, 11.5, 12.5), 1):
        meta.append(mk(f"a_n{i}", "A", age=age, views=100, title_len=20))
    meta.append(mk("b_h1", "B", age=10, views=20000, title_len=50))
    for i, age in enumerate((10.5, 20, 21, 22, 23), 1):
        meta.append(mk(f"b_n{i}", "B", age=age, views=100, title_len=20))
    for i in range(1, 4):
        meta.append(mk(f"c{i}", "C", age=10 + i, views=50, target="not_target", content_origin="human"))
    return meta


class TestSplitHit(CompareBase):
    def test_split_hit_groups_and_pairs(self):
        text = compare.render_split_hit(self.ctx(hit_world()), "L1")
        self.assertIn("survivor set", text)                       # Known limits copied into the head
        self.assertIn("Scope: replicable", text)
        self.assertIn("3 channels in lane, 2 replicable", text)
        self.assertIn("Reference, not replicable (all channels)", text)  # all-channel numbers only under this label
        row = next(ln for ln in text.splitlines() if ln.startswith("| title.len_median"))
        self.assertIn("50 (n=4)", row)                            # 4 hit videos
        self.assertIn("20 (n=8)", row)                            # non-hit of channels A, B only (C has no hit)
        self.assertIn("Matched pairs: 4", text)
        self.assertIn("unpaired hits: 0", text)
        for ln in window_lines(text):
            self.assertRegex(ln, r"\d+/\d+", ln)                 # every printed rate carries k/n

    def test_replicable_scope_leaves_other_origins_out_of_every_table(self):
        meta = hit_world() + [mk(f"h{i}", "H", age=10 + i, views=20000, target="not_target", content_origin="human")
                              for i in range(5)]
        text = compare.render_split_hit(self.ctx(meta), "L1")
        body = text.split("\n---\n", 1)[1]
        self.assertNotIn("| H |", body)                           # the human channel is not in the channel table
        self.assertIn("4/12", body)                               # replicable: 4 hits in 12 window videos
        ref = next(ln for ln in text.splitlines() if ln.startswith("Reference, not replicable"))
        self.assertIn("9/20", ref)                                # all channels: 9 hits in 20 window videos

    def test_scope_all_is_labelled_reference(self):
        text = compare.render_split_hit(self.ctx(hit_world(), scope="all"), "L1")
        self.assertIn("Scope: all", text)
        self.assertIn("REFERENCE, NOT REPLICABLE", text)
        self.assertIn("3 channels in lane, 2 replicable", text)

    def test_premiere_free_rate_next_to_every_lane_hit_rate(self):
        meta = [dict(r, premiere=1) if r["video_id"] in ("a_h1", "a_h2") else r for r in hit_world()]
        text = compare.render_split_hit(self.ctx(meta), "L1")
        scope_line = next(ln for ln in text.splitlines() if ln.startswith("Scope:"))
        lane_line = next(ln for ln in text.splitlines() if ln.startswith("Lane hit rate in this scope"))
        chan_row = next(ln for ln in text.splitlines() if ln.startswith("| A |"))
        for line, with_p, without_p in ((scope_line, "(4/12;", "(2/10;"), (lane_line, "(4/12;", "(2/10;"),
                                        (chan_row, "(3/6;", "(1/4;")):
            self.assertIn("without premieres", text)
            self.assertIn(with_p, line)
            self.assertIn(without_p, line)                      # premiere proxy removed: 12 -> 10 videos, 4 -> 2 hits
        self.assertIn("premiere proxy", lane_line)

    def test_channel_level_leaves_are_not_compared_video_by_video(self):
        text = compare.render_split_hit(self.ctx(hit_world()), "L1")
        for leaf in ("cadence.uploads_per_week", "sound.vocal_label", "visual.persona_label"):
            self.assertNotIn(f"| {leaf}", text)               # pooled video sets make these track group size
        self.assertIn("Channel-level leaves", text)             # and the file says why they are missing
        self.assertIn("| cadence.weekday_mode", text)           # video-level leaves stay

    def test_unknown_lane_says_so(self):
        text = compare.render_split_hit(self.ctx(hit_world()), "nope")
        self.assertIn("no window videos", text)


class TestSplitChannel(CompareBase):
    def world(self, n_hits=range(6), extra_small=True):
        meta = []
        for i in n_hits:
            for j in range(5):
                meta.append(mk(f"c{i}_{j}", f"c{i}", age=10 + j, views=20000 if j < i else 100, title_len=10 + 10 * i))
        if extra_small:
            meta += [mk(f"s_{j}", "small", age=10 + j, views=20000) for j in range(3)]
        return meta

    def test_split_channel_thirds(self):
        text = compare.render_split_channel(self.ctx(self.world()), "L1")
        self.assertIn("Top third (2 channels): c5, c4", text)
        self.assertIn("Bottom third (2 channels): c0, c1", text)
        self.assertIn("small", text)                               # listed as too small, not silently dropped
        self.assertIn("without premieres", next(ln for ln in text.splitlines() if ln.startswith("Top third")))
        row = next(ln for ln in text.splitlines() if ln.startswith("| title.len_median"))
        self.assertIn("55 (2 ch / 10 v)", row)                     # top: channel medians 60 and 50 -> 55
        self.assertIn("15 (2 ch / 10 v)", row)                     # bottom: 10 and 20 -> 15
        for ln in window_lines(text):
            self.assertRegex(ln, r"\d+/\d+", ln)

    def test_channel_level_leaves_stay_in_the_channel_split(self):
        text = compare.render_split_channel(self.ctx(self.world()), "L1")
        self.assertIn("| visual.persona_label", text)
        self.assertNotIn("Channel-level leaves", text)

    def test_fewer_than_three_channels(self):
        text = compare.render_split_channel(self.ctx(self.world(n_hits=range(2), extra_small=False)), "L1")
        self.assertIn("fewer than 3 channels", text)
        self.assertNotIn("| title.len_median", text)


class TestLanesAndCross(CompareBase):
    def lanes_world(self):
        return [mk("a1", "A", lane="L1", views=20000, duration_s=1800), mk("a2", "A", lane="L1", duration_s=3600),
                mk("b1", "B", lane="L1", views=20000, duration_s=5400), mk("b2", "B", lane="L1", duration_s=3600),
                mk("c1", "C", lane="L2", views=20000, duration_s=7200), mk("c2", "C", lane="L2", duration_s=7200)]

    def test_lanes_columns(self):
        text = compare.render_lanes(self.ctx(self.lanes_world()), ["L1", "L2", "L3"])
        header = next(ln for ln in text.splitlines() if ln.startswith("| facet |"))
        self.assertEqual([c.strip() for c in header.strip("|").split("|")], ["facet", "L1", "L2"])
        row = next(ln for ln in text.splitlines() if ln.startswith("| length.duration_median_min"))
        self.assertIn("60 (2 ch / 4 v)", row)                      # L1: channel medians 45 and 75 -> 60
        self.assertIn("120 (1 ch / 2 v)", row)
        self.assertIn("L3", text.split("---", 1)[1])               # missing lane is named, not silently dropped
        self.assertIn("no channels in this scope", text)
        self.assertIn("hit rate without premieres", next(ln for ln in text.splitlines() if ln.startswith("| lane |")))
        hit = text.split("## Hit videos only", 1)[1]
        self.assertIn("(2 ch / 2 v)", next(ln for ln in hit.splitlines() if ln.startswith("| length.duration_median_min")))
        for ln in window_lines(text):
            self.assertRegex(ln, r"\d+/\d+", ln)

    def cross_world(self):
        meta, i = [], 0
        for (y, p), n in (((1, 1), 25), ((1, 0), 25), ((0, 1), 12), ((0, 0), 30)):
            for j in range(n):
                i += 1
                meta.append(mk(f"v{i}", "A" if i % 2 else "B", age=10 + (j % 10),
                               views=20000 if j % 5 == 0 else 100, title_has_year=y, premiere=p))
        return meta

    def test_facet_cross_skips_small_cells(self):
        text = compare.render_facet_cross(self.ctx(self.cross_world()), "L1")
        self.assertIn("title_has_year × premiere", text)
        self.assertIn("skipped (n=12)", text)
        self.assertIn("(5/25;", text)
        self.assertIn("hit channels 2", text)
        self.assertNotIn("vocal_hint ×", text)                     # no vocal hints in the fixture -> no pair with it
        self.assertNotIn("× vocal_hint", text)
        self.assertNotIn("(0/0)", text)
        for ln in window_lines(text):
            self.assertRegex(ln, r"\d+/\d+", ln)

    def test_facet_cross_thumb_and_frame_flags(self):
        meta, thumb, auto, frames = [], [], [], []
        for i in range(60):
            vid = f"v{i}"
            meta.append(mk(vid, "AB"[i % 2], age=10 + i % 10, views=20000 if i % 4 == 0 else 100))
            thumb.append(dict(video_id=vid, channel_id="AB"[i % 2], red_share=0.30 if i < 30 else 0.29))  # >= 0.30 is the flag
            auto.append(dict(video_id=vid, channel_id="AB"[i % 2], static_proxy=int(i < 20)))
            frames.append(dict(video_id=vid, channel_id="AB"[i % 2], static=int(i < 25)))
        text = compare.render_facet_cross(self.ctx(meta, thumb=thumb, auto=auto, frames=frames), "L1")
        single = lambda flag, val: next(ln for ln in text.splitlines() if ln.startswith(f"| {flag} | {val} |"))
        self.assertIn("/30;", single("red_share>=0.30", 1))        # exactly 0.30 counts, 0.29 does not
        self.assertIn("/30;", single("red_share>=0.30", 0))
        self.assertIn("/20;", single("static_proxy", 1))           # 3 auto-frames only
        self.assertIn("/25;", single("static", 1))                 # frames atoms, not merged with the proxy
        self.assertIn("### static_proxy × static", text)
        self.assertIn("### red_share>=0.30 × static_proxy", text)

    def test_facet_cross_flags_from_missing_sources_are_skipped(self):
        text = compare.render_facet_cross(self.ctx(self.cross_world()), "L1")
        line = next(ln for ln in text.splitlines() if ln.startswith("Flags with no data"))
        for flag in ("vocal_hint", "red_share", "has_text", "static_proxy", "static"):
            self.assertIn(flag, line)                              # named, not silently dropped
        self.assertNotIn("title_has_year", line)


def spread(prefix, n, hits, channels, **over):
    """n window videos spread over channels; the first `hits` are hits, taken round-robin so every channel gets some."""
    return [mk(f"{prefix}{i}", channels[i % len(channels)], age=10 + (i % 15), views=20000 if i < hits else 100, **over)
            for i in range(n)]


def combo(rows, name):
    return next(r for r in rows if r["combo"] == name)


class TestIntersections(Tmp):
    def rows(self, meta, **atoms):
        write_atoms(self.dir, meta, **atoms)
        videos, _ = portrait.load_table(self.dir)
        return compare.intersections(videos)

    def amplify_world(self):
        return (spread("g1_", 30, 12, "AB", season="autumn", function="study")
                + spread("g2_", 30, 3, "A", season="autumn")
                + spread("g3_", 30, 3, "B", function="study")
                + spread("l2_", 30, 0, "C", lane="L2"))

    def test_amplifies_needs_lift_n_and_two_units(self):
        rows = self.rows(self.amplify_world())
        r = combo(rows, "season=autumn × function=study")
        self.assertEqual((r["n_videos"], r["hits"], r["hit_rate"]), (30, 12, 0.4))
        self.assertEqual(r["best_single_rate"], 0.25)
        self.assertEqual(r["lift_over_best_single"], 0.15)
        self.assertEqual(r["baseline"], 0.15)                      # no lane in the combo -> overall 18/120
        self.assertEqual((r["hit_channels"], r["independent_units"]), (2, 2))
        self.assertEqual(r["label"], "amplifies;two_channel")
        self.assertEqual(r["lane"], "")

    def test_single_tag_with_same_rate_is_not_amplifies(self):
        r = combo(self.rows(self.amplify_world()), "lane=L1 × season=autumn")
        self.assertEqual(r["baseline"], 0.2)                       # lane L1: 18/90
        self.assertEqual(r["lift_over_best_single"], 0.0)          # the season tag alone already gives 25 %
        self.assertNotIn("amplifies", r["label"])
        self.assertEqual(r["lane"], "L1")

    def test_baseline_and_best_single_carry_their_own_interval(self):
        write_atoms(self.dir, self.amplify_world())
        videos, sources = portrait.load_table(self.dir)
        text, _ = compare.render_intersections(compare.make_ctx(videos, sources, "all"))
        row = next(ln for ln in text.splitlines() if ln.startswith("| season=autumn × function=study"))
        self.assertEqual(row.count("95 % CI"), 3, row)         # combo rate, baseline, best single tag

    def test_triples_enumerated(self):
        rows = self.rows(self.amplify_world())
        t = combo(rows, "lane=L1 × season=autumn × function=study")
        self.assertEqual((t["n_videos"], t["hits"]), (30, 12))
        self.assertIn("amplifies", t["label"])                     # best single is the 25 % tag, 40 % > 25 %

    def test_lift_with_a_single_unit_is_not_amplifies(self):
        # autumn x calm: 15/25 = 60 % beats both singles (30 %), but every hit is from channel A
        meta = (spread("a", 25, 15, "A", season="autumn", mood="calm") + spread("b", 25, 0, "B", season="autumn")
                + spread("c", 25, 0, "C", mood="calm"))
        r = combo(self.rows(meta), "season=autumn × mood=calm")
        self.assertGreater(r["lift_over_best_single"], 0.2)
        self.assertEqual(r["independent_units"], 1)
        self.assertEqual(r["label"], "one_channel")

    def test_ranking_uses_gap_to_baseline_not_the_raw_hit_rate(self):
        high_rate_small_gap = {"combo": "x", "n_videos": 30, "hit_rate": 0.5, "independent_units": 3, "_raw_gap": 0.05}
        low_rate_big_gap = {"combo": "y", "n_videos": 30, "hit_rate": 0.4, "independent_units": 3, "_raw_gap": 0.30}
        two_units = {"combo": "z", "n_videos": 30, "hit_rate": 0.9, "independent_units": 2, "_raw_gap": 0.80}
        got = [r["combo"] for r in compare.top_ranked([high_rate_small_gap, two_units, low_rate_big_gap])]
        self.assertEqual(got, ["y", "x"])

    def test_below_min_n_not_listed(self):
        rows = self.rows(spread("x", 19, 5, "AB", season="autumn", function="study"))
        self.assertEqual(rows, [])

    def test_one_channel_combo(self):
        meta = spread("a", 25, 10, "A", season="autumn", mood="calm") + spread("b", 30, 0, "B")
        r = combo(self.rows(meta), "season=autumn × mood=calm")
        self.assertEqual((r["hit_channels"], r["independent_units"]), (1, 1))
        self.assertEqual(r["label"], "one_channel")

    def test_cross_channel_reuse_group_is_one_unit(self):
        meta = spread("a", 40, 10, "AB", season="autumn", mood="calm")
        self.assertEqual(combo(self.rows(meta), "season=autumn × mood=calm")["independent_units"], 2)
        thumb = [dict(video_id="a0", channel_id="A", reuse_group="g1"), dict(video_id="a1", channel_id="B", reuse_group="g1")]
        r = combo(self.rows(meta, thumb=thumb), "season=autumn × mood=calm")
        self.assertEqual((r["hit_channels"], r["independent_units"]), (2, 1))
        self.assertEqual(r["label"], "one_channel")

    def test_video_with_two_tags_counts_in_both(self):
        rows = self.rows(spread("a", 20, 4, "AB", season="autumn;halloween", function="study"))
        self.assertEqual(combo(rows, "season=autumn × function=study")["n_videos"], 20)
        self.assertEqual(combo(rows, "season=halloween × function=study")["n_videos"], 20)

    def test_top10_needs_three_units(self):
        meta = (spread("a", 30, 15, "ABC", season="autumn", function="study")        # 3 units
                + spread("b", 30, 20, "AB", season="summer", function="study")       # 2 units, higher rate
                + spread("z", 60, 0, "Z"))
        rows = self.rows(meta)
        top = compare.top_ranked(rows)
        names = [r["combo"] for r in top]
        self.assertIn("season=autumn × function=study", names)
        self.assertNotIn("season=summer × function=study", names)
        self.assertTrue(all(r["independent_units"] >= 3 for r in top))
        self.assertLessEqual(len(top), 10)

    def test_replicable_scope_adds_reference_table_over_all_channels(self):
        meta = (spread("a", 30, 15, "ABC", season="autumn", function="study")
                + spread("n", 20, 20, "N", season="autumn", function="study", target="not_target", content_origin="human"))
        write_atoms(self.dir, meta)
        videos, sources = portrait.load_table(self.dir)
        text, rows = compare.render_intersections(compare.make_ctx(videos, sources, "replicable"))
        top, ref = text.split("## Reference, not replicable", 1)
        row = next(ln for ln in top.splitlines() if ln.startswith("| season=autumn × function=study"))
        self.assertIn("50.0 % (15/30;", row)                      # replicable numbers in the ranked list
        self.assertNotIn("35/50", row)
        ref_row = next(ln for ln in ref.splitlines() if ln.startswith("| season=autumn × function=study"))
        self.assertIn("(35/50", ref_row)                          # all-channel numbers only in the labelled table
        self.assertEqual(combo(rows, "season=autumn × function=study")["n_videos"], 30)

    def test_render_has_sections_csv_columns_and_n(self):
        write_atoms(self.dir, self.amplify_world())
        videos, sources = portrait.load_table(self.dir)
        ctx = compare.make_ctx(videos, sources, "all")
        text, rows = compare.render_intersections(ctx)
        for title in ("## Top 10", "## amplifies", "## one_channel", "## two_channel"):
            self.assertIn(title, text)
        self.assertIn("reuse groups unknown", text)        # no atoms_thumb.csv in this fixture -> units = hit channels
        for ln in window_lines(text):
            self.assertRegex(ln, r"\d+/\d+", ln)
        csv_text = compare.intersections_csv(rows)
        self.assertEqual(csv_text.splitlines()[0], "combo,lane,n_videos,hits,hit_rate,baseline,best_single_rate,"
                         "lift_over_best_single,hit_channels,independent_units,label,hit_rate_ci_lo,hit_rate_ci_hi")
        r = combo(rows, "season=autumn × function=study")
        self.assertAlmostEqual(r["hit_rate_ci_lo"], 0.246, places=3)  # Wilson of 12/30, checked by hand: 0.246-0.577
        self.assertAlmostEqual(r["hit_rate_ci_hi"], 0.577, places=3)
        self.assertEqual(len(csv_text.splitlines()[1].split(",")), 13)


def write_uploads(path, titles):
    """titles: {channel_id: [(video_id, title)]} -> synthetic uploads jsonl (only the fields compare.py reads)."""
    with open(path, "w", encoding="utf-8") as f:
        for cid, items in titles.items():
            f.write(json.dumps({"channel_id": cid, "uploads": [{"id": i, "title": t} for i, t in items]}) + "\n")


class TestKeywords(CompareBase):
    def kw_world(self):
        """X (L1), Y (L2), W (L1) share jazz-night vocabulary; Z (L3) is a gym channel. Each has 6 window videos."""
        spec = {"X": ("L1", 1, "Rainy Night Jazz Cafe Vol {i}"), "Y": ("L2", 4, "Rainy Night Jazz Coffee Shop 2026 #{i}"),
                "W": ("L1", 2, "Rainy Night Jazz Piano {i}"), "Z": ("L3", 5, "Heavy Gym Workout Motivation {i}")}
        meta, titles = [], {}
        for cid, (lane, hits, tpl) in spec.items():
            ids = [f"{cid.lower()}{i}" for i in range(6)]
            meta += [mk(vid, cid, lane=lane, age=10 + i, views=20000 if i < hits else 100) for i, vid in enumerate(ids)]
            titles[cid] = [(vid, tpl.format(i=i)) for i, vid in enumerate(ids)]
        return meta, titles

    def test_title_tokens_drop_digits_and_stopwords(self):
        self.assertEqual(compare.title_tokens("Best Jazz 2026 Vol 5 for the night"), ["jazz", "night"])
        self.assertEqual(compare.title_tokens("Smooth R&B Slow Jams"), ["smooth", "rnb", "slow", "jams"])

    def test_channel_tokens_need_repeat_and_have_bigrams(self):
        meta, titles = self.kw_world()
        up = self.dir / "u.jsonl"
        titles["X"].append(("x_odd", "Totally Unique Words Once"))
        write_uploads(up, titles)
        toks = compare.channel_tokens(up, {v["video_id"] for v in meta} | {"x_odd"})
        self.assertIn("jazz", toks["X"])
        self.assertIn("night jazz", toks["X"])
        self.assertNotIn("unique", toks["X"])      # appears in one title only
        self.assertNotIn("2026", toks["Y"])
        up2 = compare.channel_tokens(up, {"x0"})   # titles of ineligible videos are ignored
        self.assertEqual(up2.get("X", set()), set())

    def test_two_channels_in_different_lanes_one_group(self):
        meta, titles = self.kw_world()
        up = self.dir / "u.jsonl"
        write_uploads(up, titles)
        toks = compare.channel_tokens(up, {v["video_id"] for v in meta})
        groups = compare.keyword_groups(toks, 0.3)
        self.assertIn(["W", "X", "Y"], groups)      # X, W in L1 and Y in L2 end up together
        self.assertIn(["Z"], groups)

    def test_group_best_vs_rest_and_shared_tokens(self):
        meta, titles = self.kw_world()
        up = self.dir / "u.jsonl"
        write_uploads(up, titles)
        text = compare.render_keywords(self.ctx(meta), up)
        self.assertIn("Best (1 of 3 qualifying channels): Y", text)
        self.assertIn("Rest (2): ", text)
        self.assertIn("hit rate without premieres", next(ln for ln in text.splitlines() if ln.startswith("| channel |")))
        self.assertIn("jazz (3/3)", text)           # shared token with its channel count
        self.assertIn("night jazz (3/3)", text)
        self.assertNotIn("workout", text)           # the gym channel is a singleton: no group section
        for ln in window_lines(text):
            self.assertRegex(ln, r"\d+/\d+", ln)


class TestKnownLimits(CompareBase):
    def test_counts_come_from_the_table_not_from_the_contract_text(self):
        meta = [mk("a1", "A", season="autumn", has_chapters=1), mk("a2", "A", season="autumn;christmas"),
                mk("b1", "B", lane="L2", age=40), mk("b2", "B", lane="L2", age=45, season="halloween", eligible=0),
                mk("c1", "C", lane="bedroom_dark_rnb", has_chapters=1)]
        write_atoms(self.dir, meta)
        videos, _ = portrait.load_table(self.dir)
        text = compare.known_limits(videos)
        self.assertIn("survivor set", text)
        self.assertIn("autumn 2", text)
        self.assertIn("christmas 1", text)
        self.assertNotIn("halloween", text.split("no eligible video tagged:")[0])  # b2 is not eligible
        self.assertIn("valentines", text.split("no eligible video tagged:")[1])
        self.assertIn("2026-08 1, 2026-09 4", text)       # as-of 10-15: b2 (45 d) is 08-31, b1 (40 d) and three 15-d videos in Sep
        self.assertIn("2/4 eligible videos", text)                                 # has_chapters on a1 and c1; b2 not eligible
        self.assertIn("1/1 in bedroom_dark_rnb", text)
        self.assertIn("channels per lane: smallest 1", text)

    def test_head_prints_the_computed_limits(self):
        text = compare.render_split_hit(self.ctx([mk("a1", "A", views=20000, season="autumn")]), "L1")
        self.assertIn("Known limits (counts computed from atoms_meta.csv):", text)
        self.assertNotIn("christmas 334", text)                                    # the old contract text is gone


class TestCli(CompareBase):
    def run_cli(self, *args, uploads=None):
        cmd = [sys.executable, str(Path(compare.__file__)), "--no-check", *args]
        if uploads:
            cmd += ["--uploads", str(uploads)]
        out = subprocess.run(cmd, env={**os.environ, "RULEBASE_DATA": str(self.dir)}, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return out

    def test_cli_writes_the_section5_file_names(self):
        meta = hit_world()
        write_atoms(self.dir, meta)
        out = self.dir / "compare"
        self.run_cli("--lane", "L1", "--split", "hit")
        self.run_cli("--lane", "L1", "--split", "channel", "--scope", "all")
        self.run_cli("--lane", "L1", "--facet-cross")
        self.run_cli("--lanes", "L1,L9", "--name", "two")
        self.run_cli("--intersections")
        self.run_cli("--intersections", "--scope", "all")
        up = self.dir / "u.jsonl"
        write_uploads(up, {"A": [(v["video_id"], "Rainy Night Jazz Cafe") for v in map(dict, meta) if v["channel_id"] == "A"]})
        self.run_cli("--keywords", uploads=up)
        self.assertEqual(sorted(os.listdir(out)), sorted([
            "lane-L1-hit.md", "lane-L1-channel-all.md", "facet-cross-L1.md", "lanes-two.md", "intersections.md",
            "intersections.csv", "intersections-all.md", "intersections-all.csv", "keywords.md"]))
        self.assertIn("Known limits", (out / "lane-L1-hit.md").read_text())
        self.assertIn("REFERENCE, NOT REPLICABLE", (out / "intersections-all.md").read_text())

    def test_cli_needs_exactly_one_mode(self):
        out = subprocess.run([sys.executable, str(Path(compare.__file__)), "--no-check"], capture_output=True, text=True,
                             env={**os.environ, "RULEBASE_DATA": str(self.dir)})
        self.assertNotEqual(out.returncode, 0)


if __name__ == "__main__":
    unittest.main()
