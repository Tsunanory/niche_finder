import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pack  # noqa: E402

PACK = str(HERE / "pack.py")
FIX = HERE / "fixtures"

# 02-contracts.md §7 example, verbatim.
SPEC_EXAMPLE = '''---
id: R-thumbnail-0003
facet: thumbnail
scope: any
tags: []
statement: "Red-dominant thumbnails get more hits"
lever: [red_share]
direction: increase
value: ">= 0.30"
status: hypothesis
confidence: low
evidence:
  - source: "docs/2026-10-15-top-niches-v2.md:120"
    n: "29/120"
    metric: "hit (views-based proxy for CTR)"
osborn: none
test: "within-lane: hit rate red_share >= 0.30 vs < 0.30, window videos, n per group"
conflicts: []
created: 2026-10-20
---
Why it might work, caveats, what would reject it.
'''


class TestParser(unittest.TestCase):
    def test_spec_example_parses_exactly(self):
        c = pack.parse_card(SPEC_EXAMPLE, "example")
        self.assertEqual(c["id"], "R-thumbnail-0003")
        self.assertEqual(c["tags"], [])
        self.assertEqual(c["lever"], ["red_share"])
        self.assertEqual(c["conflicts"], [])
        self.assertEqual(c["created"], "2026-10-20")
        self.assertEqual(c["value"], ">= 0.30")
        self.assertEqual(c["evidence"], [{"source": "docs/2026-10-15-top-niches-v2.md:120",
                                          "n": "29/120", "metric": "hit (views-based proxy for CTR)"}])
        self.assertTrue(c["body"].startswith("Why it might work"))

    def test_comments_lists_and_two_evidence_items(self):
        text = '''---
id: R-x-0001   # trailing comment
statement: "keeps # inside quotes"
tags: [christmas, winter]
evidence:
  - source: "a:1"
    n: "1/2"
    metric: "m"
  - source: "b:2"
    n: "3"
    metric: "m2"
---
'''
        c = pack.parse_card(text, "x")
        self.assertEqual(c["id"], "R-x-0001")
        self.assertEqual(c["statement"], "keeps # inside quotes")
        self.assertEqual(c["tags"], ["christmas", "winter"])
        self.assertEqual([e["source"] for e in c["evidence"]], ["a:1", "b:2"])

    def test_malformed_cards_raise(self):
        for bad in ("no frontmatter", "---\nid: x\n", "---\nid R-x\n---\n", "---\ntags: [a, b\n---\n"):
            with self.subTest(bad=bad):
                with self.assertRaises(pack.CardError):
                    pack.parse_card(bad, "bad")


if __name__ == "__main__":
    unittest.main()
