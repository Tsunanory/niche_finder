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


if __name__ == "__main__":
    unittest.main()
