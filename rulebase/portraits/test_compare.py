"""Tests for compare.py — synthetic fixtures only (helpers come from test_portrait)."""
import re
import unittest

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


def window_lines(text):
    """Body lines (after the head's closing '---') that print a percent sign."""
    body = text.split("\n---\n", 1)[1]
    return [ln for ln in body.splitlines() if "%" in ln]


class CompareBase(Tmp):
    def ctx(self, meta, scope="all", **atoms):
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
        self.assertIn("Scope: all", text)
        row = next(ln for ln in text.splitlines() if ln.startswith("| title.len_median"))
        self.assertIn("50 (n=4)", row)                            # 4 hit videos
        self.assertIn("20 (n=8)", row)                            # non-hit of channels A, B only (C has no hit)
        self.assertIn("Matched pairs: 4", text)
        self.assertIn("unpaired hits: 0", text)
        for ln in window_lines(text):
            self.assertRegex(ln, r"\d+/\d+", ln)                 # every printed rate carries k/n

    def test_scope_replicable_drops_other_origins(self):
        text = compare.render_split_hit(self.ctx(hit_world(), scope="replicable"), "L1")
        self.assertIn("Scope: replicable", text)
        self.assertIn("3 channels in lane, 2 replicable", text)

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
        row = next(ln for ln in text.splitlines() if ln.startswith("| title.len_median"))
        self.assertIn("55 (2 ch / 10 v)", row)                     # top: channel medians 60 and 50 -> 55
        self.assertIn("15 (2 ch / 10 v)", row)                     # bottom: 10 and 20 -> 15
        for ln in window_lines(text):
            self.assertRegex(ln, r"\d+/\d+", ln)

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

    def test_facet_cross_flags_from_missing_sources_are_skipped(self):
        text = compare.render_facet_cross(self.ctx(self.cross_world()), "L1")
        line = next(ln for ln in text.splitlines() if ln.startswith("Flags with no data"))
        for flag in ("vocal_hint", "red_share", "has_text", "static_proxy", "static"):
            self.assertIn(flag, line)                              # named, not silently dropped
        self.assertNotIn("title_has_year", line)


if __name__ == "__main__":
    unittest.main()
