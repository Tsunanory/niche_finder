import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path

import index

HERE = Path(__file__).resolve().parent

# The section 7 example of 02-contracts.md, verbatim.
EXAMPLE = '''---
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

ORDER = ["id", "facet", "scope", "tags", "statement", "lever", "direction", "value", "status", "confidence",
         "evidence", "osborn", "test", "conflicts", "created"]
QUOTED = {"statement", "value", "test"}
DEFAULT = {
    "id": "R-thumbnail-0001", "facet": "thumbnail", "scope": "any", "tags": [], "statement": "A statement",
    "lever": ["red_share"], "direction": "increase", "value": ">= 0.30", "status": "hypothesis",
    "confidence": "low",
    "evidence": [{"source": "docs/x.md:1", "n": "29/120", "metric": "hit (views-based proxy for CTR)"}],
    "osborn": "none", "test": "how to test", "conflicts": [], "created": "2026-10-20",
}


def render(over=None, drop=(), body="Because it might.\n"):
    f = dict(DEFAULT)
    f.update(over or {})
    out = ["---"]
    for k in ORDER:
        if k in drop:
            continue
        v = f[k]
        if k == "evidence":
            out.append("evidence:")
            for e in v:
                out += [f'  - source: "{e["source"]}"', f'    n: "{e["n"]}"', f'    metric: "{e["metric"]}"']
        elif isinstance(v, list):
            out.append(f"{k}: [{', '.join(v)}]")
        elif k in QUOTED:
            out.append(f'{k}: "{v}"')
        else:
            out.append(f"{k}: {v}")
    return "\n".join(out + ["---", body])


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def put(self, text, facet="thumbnail", name=None):
        d = self.dir / facet
        d.mkdir(exist_ok=True)
        stem = name or index.parse_card(text).get("id", "bad")
        (d / f"{stem}.md").write_text(text, encoding="utf-8")

    def errors(self, over=None, drop=(), body="Because it might.\n"):
        self.put(render(over, drop, body), facet=(over or {}).get("facet", "thumbnail"),
                 name=(over or {}).get("id", DEFAULT["id"]))
        return index.load_rules(self.dir)[1]

    def has(self, errs, fragment):
        self.assertTrue(any(fragment in e for e in errs), f"no error with {fragment!r} in {errs}")

    def run_main(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            code = index.main(list(argv))
        return code, buf.getvalue()


class TestParse(unittest.TestCase):
    def test_example_parses_exactly(self):
        c = index.parse_card(EXAMPLE)
        self.assertEqual(c["id"], "R-thumbnail-0003")
        self.assertEqual(c["tags"], [])
        self.assertEqual(c["lever"], ["red_share"])
        self.assertEqual(c["conflicts"], [])
        self.assertEqual(c["created"], "2026-10-20")
        self.assertEqual(c["evidence"], [{"source": "docs/2026-10-15-top-niches-v2.md:120", "n": "29/120",
                                           "metric": "hit (views-based proxy for CTR)"}])
        self.assertEqual(c["value"], ">= 0.30")
        self.assertEqual(c["statement"], "Red-dominant thumbnails get more hits")

    def test_comment_outside_quotes_is_dropped_inside_is_kept(self):
        c = index.parse_card(render().replace("status: hypothesis", "status: hypothesis # note")
                             .replace('statement: "A statement"', 'statement: "A # statement"'))
        self.assertEqual(c["status"], "hypothesis")
        self.assertEqual(c["statement"], "A # statement")

    def test_list_items_and_quoted_item_with_comma(self):
        c = index.parse_card(render({"lever": ["red_share", "contrast"]}).replace(
            "tags: []", 'tags: [autumn, "a, b"]'))
        self.assertEqual(c["lever"], ["red_share", "contrast"])
        self.assertEqual(c["tags"], ["autumn", "a, b"])

    def test_body_is_returned(self):
        self.assertEqual(index.parse_card(EXAMPLE)["_body"].strip(), "Why it might work, caveats, what would reject it.")

    def test_lanes_file_has_61_unique_sorted_ids(self):
        lines = (HERE / "lanes.txt").read_text(encoding="utf-8").split()
        self.assertEqual(len(lines), 61)
        self.assertEqual(len(set(lines)), 61)
        self.assertEqual(lines, sorted(lines))
        self.assertIn("bedroom_dark_rnb", lines)


class TestValidate(Base):
    def test_valid_card_has_no_errors(self):
        self.assertEqual(self.errors(), [])

    def test_missing_key(self):
        self.has(self.errors(drop=("test",)), "missing key: test")

    def test_unknown_key(self):
        self.put(render().replace("created: 2026-10-20", "created: 2026-10-20\nextra: 1"))
        self.has(index.load_rules(self.dir)[1], "unknown key: extra")

    def test_empty_body(self):
        self.has(self.errors(body=""), "empty body")

    def test_bad_enums(self):
        for key, bad in (("direction", "up"), ("status", "maybe"), ("confidence", "huge"), ("osborn", "scamper")):
            with self.subTest(key=key):
                self.has(self.errors({key: bad}), f"bad {key}")

    def test_bad_facet(self):
        self.has(self.errors({"id": "R-nonsense-0001", "facet": "nonsense"}), "bad facet")

    def test_id_must_match_facet_and_filename(self):
        self.has(self.errors({"id": "R-title-0001"}), "id facet")
        self.put(render(), name="other-name")
        self.has(index.load_rules(self.dir)[1], "file name")

    def test_id_pattern(self):
        self.has(self.errors({"id": "R-thumbnail-3"}), "bad id")

    def test_duplicate_id(self):
        self.put(render(), facet="thumbnail", name="R-thumbnail-0001")
        self.put(render(), facet="title", name="R-thumbnail-0001")
        self.has(index.load_rules(self.dir)[1], "duplicate id")

    def test_scope_values(self):
        for ok in ("any", "music", "bedroom_dark_rnb", "niche:slow-living-cooking"):
            with self.subTest(scope=ok):
                self.assertEqual(self.errors({"scope": ok}), [])
        for bad in ("nowhere", "niche:Bad Slug", "niche:", "Music"):
            with self.subTest(scope=bad):
                self.has(self.errors({"scope": bad}), "bad scope")

    def test_lanes_txt_next_to_cards_wins(self):
        (self.dir / "lanes.txt").write_text("only_lane\n", encoding="utf-8")
        self.assertEqual(self.errors({"scope": "only_lane"}), [])
        self.has(self.errors({"scope": "bedroom_dark_rnb"}), "bad scope")

    def test_unknown_tag(self):
        self.has(self.errors({"tags": ["autumn", "sparkles"]}), "unknown tag: sparkles")

    def test_known_tags_pass(self):
        self.assertEqual(self.errors({"tags": ["autumn", "reading", "calm"]}), [])

    def test_season_and_function_facets_need_tags(self):
        for facet in ("season", "function"):
            with self.subTest(facet=facet):
                self.has(self.errors({"id": f"R-{facet}-0001", "facet": facet, "tags": []}), "tags required")

    def test_lever(self):
        self.assertEqual(self.errors({"lever": ["none"]}), [])
        self.assertEqual(self.errors({"lever": ["bpm", "static_proxy"]}), [])
        self.has(self.errors({"lever": ["colour"]}), "bad lever: colour")
        self.has(self.errors({"lever": ["none", "bpm"]}), "none must be alone")

    def test_evidence_required_for_every_status(self):
        for status in ("hypothesis", "supported", "rejected", "owner_rule"):
            with self.subTest(status=status):
                self.has(self.errors({"status": status, "evidence": []}), "evidence required")

    def test_n_grammar(self):
        for ok in ("29/120", "10/18 vs 3/5", "96", "owner statement", "vendor statement", "course statement",
                   "research statement", "0/82"):
            with self.subTest(n=ok):
                ev = [{"source": "docs/x.md:1", "n": ok, "metric": "m"}]
                self.assertEqual(self.errors({"evidence": ev}), [])
        for bad in ("many", "5/0", "9/3", "29/120/4", "3 of 10", ""):
            with self.subTest(n=bad):
                ev = [{"source": "docs/x.md:1", "n": bad, "metric": "m"}]
                self.has(self.errors({"evidence": ev}), "bad n")

    def test_high_needs_every_n_at_least_30_and_a_lane(self):
        ev = lambda n: [{"source": "docs/x.md:1", "n": n, "metric": "m"}]
        self.assertEqual(self.errors({"confidence": "high", "scope": "bedroom_dark_rnb", "evidence": ev("32/82")}), [])
        self.has(self.errors({"confidence": "high", "scope": "bedroom_dark_rnb", "evidence": ev("20/29")}), "high needs")
        self.has(self.errors({"confidence": "high", "scope": "bedroom_dark_rnb",
                              "evidence": ev("32/82") + ev("1/5")}), "high needs")
        self.has(self.errors({"confidence": "high", "scope": "bedroom_dark_rnb", "evidence": ev("vendor statement")}),
                 "high needs")
        self.has(self.errors({"confidence": "high", "scope": "any", "evidence": ev("32/82")}), "high needs")

    def test_high_compares_every_group_of_a_comparison(self):
        ev = [{"source": "docs/x.md:1", "n": "40/100 vs 2/20", "metric": "m"}]
        self.has(self.errors({"confidence": "high", "scope": "bedroom_dark_rnb", "evidence": ev}), "high needs")

    def test_owner_rule_needs_owner_source(self):
        ev = lambda s: [{"source": s, "n": "owner statement", "metric": "owner rule"}]
        for ok in ("OM:1663", "R41", "memory:content-factory-2026-10-12", "00-prompt.md:11", "01-master-plan.md:77",
                   "docs/2026-10-16-youtube-access-rule.md:3"):
            with self.subTest(source=ok):
                self.assertEqual(self.errors({"status": "owner_rule", "confidence": "low", "evidence": ev(ok)}), [])
        self.has(self.errors({"status": "owner_rule", "evidence": ev("docs/x.md:1")}), "owner source")

    def test_owner_rule_one_owner_source_among_several_is_enough(self):
        ev = [{"source": "docs/research.md:275", "n": "research statement", "metric": "m"},
              {"source": "01-master-plan.md:77", "n": "owner statement", "metric": "m"}]
        self.assertEqual(self.errors({"status": "owner_rule", "confidence": "low", "evidence": ev}), [])

    def test_statement_n_needs_confidence_low(self):
        for n in ("owner statement", "vendor statement", "course statement", "research statement"):
            with self.subTest(n=n):
                ev = [{"source": "docs/x.md:1", "n": n, "metric": "m"}]
                self.assertEqual(self.errors({"evidence": ev}), [])
                self.has(self.errors({"evidence": ev, "confidence": "medium"}), "needs confidence low")
                self.has(self.errors({"evidence": ev, "confidence": "high"}), "needs confidence low")

    def test_supported_allows_only_vendor_statement(self):
        ev = lambda n: [{"source": "docs/x.md:1", "n": n, "metric": "m"}]
        self.assertEqual(self.errors({"status": "supported", "evidence": ev("vendor statement")}), [])
        for n in ("course statement", "research statement", "owner statement"):
            with self.subTest(n=n):
                self.has(self.errors({"status": "supported", "evidence": ev(n)}), "supported allows only vendor")
        self.assertEqual(self.errors({"status": "supported", "evidence": ev("29/120")}), [])

    def test_conflicts(self):
        self.has(self.errors({"conflicts": ["R-title-0099"]}), "unknown conflict")
        self.has(self.errors({"conflicts": ["R-thumbnail-0001"]}), "conflicts with itself")

    def test_conflict_to_existing_card_passes(self):
        self.put(render({"id": "R-title-0002", "facet": "title"}), facet="title", name="R-title-0002")
        self.assertEqual(self.errors({"conflicts": ["R-title-0002"]}), [])

    def test_created_must_be_a_date(self):
        self.has(self.errors({"created": "2026-13-40"}), "bad created")
        self.has(self.errors({"created": "yesterday"}), "bad created")

    def test_index_md_is_not_a_card(self):
        (self.dir / "INDEX.md").write_text("# not a card\n", encoding="utf-8")
        self.assertEqual(self.errors(), [])


class TestBase(Base):
    """--base: validate a candidate batch against an existing rules dir."""

    def setUp(self):
        super().setUp()
        self.base = self.dir / "base"
        (self.base / "title").mkdir(parents=True)
        (self.base / "title" / "R-title-0002.md").write_text(render({"id": "R-title-0002", "facet": "title"}),
                                                             encoding="utf-8")
        self.cand = self.dir / "cand"
        self.cand.mkdir()

    def put_cand(self, text, facet="thumbnail", name=None):
        d = self.cand / facet
        d.mkdir(exist_ok=True)
        (d / f"{name or index.parse_card(text)['id']}.md").write_text(text, encoding="utf-8")

    def test_conflict_to_a_base_card_needs_the_base(self):
        self.put_cand(render({"conflicts": ["R-title-0002"]}))
        self.has(index.load_rules(self.cand)[1], "unknown conflict id")
        self.assertEqual(index.load_rules(self.cand, self.base)[1], [])

    def test_duplicate_id_with_base(self):
        self.put_cand(render({"id": "R-title-0002", "facet": "title"}), facet="title")
        self.has(index.load_rules(self.cand, self.base)[1], "duplicate id R-title-0002")

    def test_next_id_counts_the_base(self):
        code, out = self.run_main("--rules", str(self.cand), "--base", str(self.base), "--next-id", "title")
        self.assertEqual((code, out.strip()), (0, "R-title-0003"))

    def test_several_bases_all_count(self):
        sib = self.dir / "sibling" / "title"
        sib.mkdir(parents=True)
        (sib / "R-title-0007.md").write_text(render({"id": "R-title-0007", "facet": "title"}), encoding="utf-8")
        code, out = self.run_main("--rules", str(self.cand), "--base", str(self.base), "--base", str(self.dir / "sibling"),
                                  "--next-id", "title")
        self.assertEqual((code, out.strip()), (0, "R-title-0008"))
        self.put_cand(render({"conflicts": ["R-title-0007"]}))
        self.assertEqual(index.load_rules(self.cand, [self.base, self.dir / "sibling"])[1], [])

    def test_invalid_base_card_does_not_fail_the_batch(self):
        (self.base / "title" / "R-title-0009.md").write_text("not a card", encoding="utf-8")
        self.put_cand(render())
        code, _ = self.run_main("--rules", str(self.cand), "--base", str(self.base), "--no-write")
        self.assertEqual(code, 0)

    def test_base_cards_are_not_indexed_into_the_batch(self):
        self.put_cand(render())
        self.run_main("--rules", str(self.cand), "--base", str(self.base))
        text = (self.cand / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("R-thumbnail-0001", text)
        self.assertNotIn("R-title-0002", text)


class TestCli(Base):
    def test_writes_index_with_one_line_per_card(self):
        self.put(render())
        self.put(render({"id": "R-title-0001", "facet": "title"}), facet="title")
        code, out = self.run_main("--rules", str(self.dir))
        self.assertEqual(code, 0)
        self.assertIn("2 cards", out)
        lines = [l for l in (self.dir / "INDEX.md").read_text(encoding="utf-8").splitlines() if l.startswith("- ")]
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("- R-thumbnail-0001") or lines[1].startswith("- R-thumbnail-0001"))

    def test_index_is_deterministic(self):
        self.put(render())
        self.run_main("--rules", str(self.dir))
        first = (self.dir / "INDEX.md").read_text(encoding="utf-8")
        self.run_main("--rules", str(self.dir))
        self.assertEqual(first, (self.dir / "INDEX.md").read_text(encoding="utf-8"))

    def test_no_write_leaves_index_untouched(self):
        self.put(render())
        code, _ = self.run_main("--rules", str(self.dir), "--no-write")
        self.assertEqual(code, 0)
        self.assertFalse((self.dir / "INDEX.md").exists())

    def test_invalid_card_exits_1_names_file_and_skips_index(self):
        self.put(render({"scope": "nowhere"}))
        code, out = self.run_main("--rules", str(self.dir))
        self.assertEqual(code, 1)
        self.assertIn("R-thumbnail-0001.md", out)
        self.assertIn("bad scope", out)
        self.assertFalse((self.dir / "INDEX.md").exists())

    def test_next_id(self):
        self.put(render())
        self.put(render({"id": "R-thumbnail-0007"}), name="R-thumbnail-0007")
        code, out = self.run_main("--rules", str(self.dir), "--next-id", "thumbnail")
        self.assertEqual((code, out.strip()), (0, "R-thumbnail-0008"))
        code, out = self.run_main("--rules", str(self.dir), "--next-id", "sound")
        self.assertEqual((code, out.strip()), (0, "R-sound-0001"))
        code, _ = self.run_main("--rules", str(self.dir), "--next-id", "nonsense")
        self.assertEqual(code, 2)

    def test_next_id_does_not_write_index(self):
        self.put(render())
        self.run_main("--rules", str(self.dir), "--next-id", "title")
        self.assertFalse((self.dir / "INDEX.md").exists())

    def test_empty_rules_dir_is_ok(self):
        code, out = self.run_main("--rules", str(self.dir), "--no-write")
        self.assertEqual(code, 0)
        self.assertIn("0 cards", out)


if __name__ == "__main__":
    unittest.main()
