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

    def test_full_line_comments_inside_the_frontmatter_are_skipped(self):
        text = "---\n# a note about the card\nid: R-x-0001\n   # indented note\ntags: [a]\n---\nbody\n"
        c = pack.parse_card(text, "x")
        self.assertEqual((c["id"], c["tags"]), ("R-x-0001", ["a"]))

    def test_malformed_cards_raise(self):
        for bad in ("no frontmatter", "---\nid: x\n", "---\nid R-x\n---\n", "---\ntags: [a, b\n---\n"):
            with self.subTest(bad=bad):
                with self.assertRaises(pack.CardError):
                    pack.parse_card(bad, "bad")


def card(id, facet="sound", scope="any", tags=(), status="hypothesis", confidence="low",
         lever=("none",), direction="set", statement=None, value="", conflicts=(), body="Why."):
    return f'''---
id: {id}
facet: {facet}
scope: {scope}
tags: [{", ".join(tags)}]
statement: "{statement or id + " statement"}"
lever: [{", ".join(lever)}]
direction: {direction}
value: "{value}"
status: {status}
confidence: {confidence}
evidence:
  - source: "fixture"
    n: "1/2"
    metric: "m"
osborn: none
test: "t"
conflicts: [{", ".join(conflicts)}]
created: 2026-10-20
---
{body}
'''


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.rules, self.data = Path(tmp.name) / "rules", Path(tmp.name) / "data"
        self.rules.mkdir()
        self.data.mkdir()
        (self.rules / "lanes.txt").write_text("lane_a\nlane_b\n")

    def put(self, **kw):
        d = self.rules / kw.get("facet", "sound")
        d.mkdir(exist_ok=True)
        (d / f"{kw['id']}.md").write_text(card(**kw))

    def build(self, lane="lane_a", channel=None, **tags):
        return pack.build_pack(lane, channel, tags, self.rules, self.data)


class TestSelect(Base):
    def test_scope_inheritance_any_music_lane(self):
        self.put(id="R-sound-0001", scope="any")
        self.put(id="R-sound-0002", scope="music")
        self.put(id="R-sound-0003", scope="lane_a")
        self.put(id="R-sound-0004", scope="lane_b")
        self.put(id="R-sound-0005", scope="niche:slow-cooking")
        self.assertEqual(sorted(self.build()["modules"]["sound"]), ["R-sound-0001", "R-sound-0002", "R-sound-0003"])

    def test_rejected_is_excluded(self):
        self.put(id="R-sound-0001", status="rejected")
        self.assertEqual(self.build()["modules"]["sound"], [])

    def test_tagged_card_needs_the_flag_and_untagged_always_passes(self):
        self.put(id="R-season-0001", facet="season", tags=["christmas"])
        self.put(id="R-function-0001", facet="function", tags=["sleep"])
        self.put(id="R-sound-0001", tags=[])
        self.assertEqual(self.build()["modules"]["season"], [])
        self.assertEqual(self.build(season="christmas")["modules"]["season"], ["R-season-0001"])
        self.assertEqual(self.build(season="christmas")["modules"]["function"], [])
        self.assertEqual(self.build(function="sleep")["modules"]["function"], ["R-function-0001"])
        for out in (self.build(), self.build(season="christmas")):
            self.assertEqual(out["modules"]["sound"], ["R-sound-0001"])

    def test_order_owner_supported_hypothesis_then_confidence(self):
        self.put(id="R-sound-0001", status="hypothesis", confidence="high")
        self.put(id="R-sound-0002", status="supported", confidence="low")
        self.put(id="R-sound-0003", status="owner_rule", confidence="low")
        self.put(id="R-sound-0004", status="hypothesis", confidence="low")
        self.put(id="R-sound-0005", status="supported", confidence="high")
        self.assertEqual(self.build()["modules"]["sound"],
                         ["R-sound-0003", "R-sound-0005", "R-sound-0002", "R-sound-0001", "R-sound-0004"])

    def test_every_facet_has_a_module_and_empty_ones_are_gaps(self):
        out = self.build()
        self.assertEqual(set(out["modules"]), set(pack.FACETS) | {"adsafety"})
        self.assertIn("no rule cards for facet sound", out["gaps"])
        self.assertNotIn("no rule cards for facet adsafety", out["gaps"])

    def test_requested_tag_without_card_is_a_gap(self):
        self.put(id="R-season-0001", facet="season", tags=["christmas"])
        self.assertIn("no rule card tagged valentines", self.build(season="valentines")["gaps"])
        self.assertNotIn("no rule card tagged christmas", self.build(season="christmas")["gaps"])

    def test_unknown_scope_is_reported_not_silently_dropped(self):
        self.put(id="R-sound-0001", scope="relax_piano")
        out = self.build()
        self.assertEqual(out["modules"]["sound"], [])
        self.assertTrue(any("R-sound-0001" in g and "relax_piano" in g for g in out["gaps"]))

    def test_rules_array_and_owner_rules_shape(self):
        self.put(id="R-channel-0001", facet="channel", status="owner_rule", statement="AI is disclosed",
                 value="always", confidence="high")
        out = self.build()
        self.assertEqual(out["rules"], [{"id": "R-channel-0001", "facet": "channel", "statement": "AI is disclosed",
                                         "status": "owner_rule", "confidence": "high", "value": "always", "tags": []}])
        self.assertEqual(out["owner_rules"], [{"id": "R-channel-0001", "facet": "channel", "statement": "AI is disclosed"}])
        self.assertEqual(out["target"], {"lane": "lane_a", "channel": None, "season": None, "function": None, "mood": None})


class TestCardDiscovery(Base):
    def test_cards_are_found_recursively_including_directly_in_rules(self):
        (self.rules / "R-sound-0100.md").write_text(card("R-sound-0100"))
        deep = self.rules / "sound" / "old" / "deeper"
        deep.mkdir(parents=True)
        (deep / "R-sound-0101.md").write_text(card("R-sound-0101"))
        self.put(id="R-sound-0102")
        (deep / "INDEX.md").write_text("not a card")
        self.assertEqual(sorted(self.build()["modules"]["sound"]), ["R-sound-0100", "R-sound-0101", "R-sound-0102"])


class TestConflicts(Base):
    def test_owner_rule_in_channel_is_everywhere_and_survives_conflict(self):
        self.put(id="R-channel-0001", facet="channel", status="owner_rule", confidence="low", lever=["bpm"], direction="decrease")
        self.put(id="R-channel-0002", facet="channel", status="owner_rule", lever=["bpm"], direction="increase")
        self.put(id="R-sound-0001", status="supported", confidence="high", lever=["bpm"], direction="increase")
        out = self.build()
        self.assertIn("R-channel-0001", out["modules"]["channel"])
        self.assertEqual({r["id"] for r in out["owner_rules"]}, {"R-channel-0001", "R-channel-0002"})
        self.assertEqual(out["modules"]["channel"], ["R-channel-0001", "R-channel-0002"])
        self.assertEqual(out["modules"]["sound"], [])
        self.assertTrue(any("R-sound-0001" in g and "R-channel-0001" in g for g in out["gaps"]))
        self.assertTrue(any("owner rules" in g for g in out["gaps"]))

    def test_stronger_kept_weaker_listed_in_gaps(self):
        self.put(id="R-thumbnail-0001", facet="thumbnail", status="supported", lever=["red_share"], direction="increase")
        self.put(id="R-thumbnail-0002", facet="thumbnail", status="hypothesis", confidence="high",
                 lever=["red_share"], direction="decrease")
        out = self.build()
        self.assertEqual(out["modules"]["thumbnail"], ["R-thumbnail-0001"])
        self.assertTrue(any("R-thumbnail-0002" in g for g in out["gaps"]))
        self.assertNotIn("R-thumbnail-0002", [r["id"] for r in out["rules"]])

    def test_equal_strength_keeps_lower_id(self):
        self.put(id="R-title-0002", facet="title", lever=["title_has_year"], direction="include")
        self.put(id="R-title-0001", facet="title", lever=["title_has_year"], direction="exclude")
        out = self.build()
        self.assertEqual(out["modules"]["title"], ["R-title-0001"])
        self.assertTrue(any("R-title-0002" in g and "equal" in g for g in out["gaps"]))

    def test_same_direction_or_no_lever_is_not_a_conflict(self):
        self.put(id="R-sound-0001", lever=["bpm"], direction="increase")
        self.put(id="R-sound-0002", lever=["bpm"], direction="increase")
        self.put(id="R-sound-0003", lever=["none"], direction="decrease")
        self.put(id="R-sound-0004", lever=["none"], direction="increase")
        self.assertEqual(len(self.build()["modules"]["sound"]), 4)

    def test_declared_conflicts_field_counts(self):
        self.put(id="R-sound-0001", status="supported")
        self.put(id="R-sound-0002", conflicts=["R-sound-0001"])
        self.assertEqual(self.build()["modules"]["sound"], ["R-sound-0001"])


class TestAdsafety(Base):
    def test_sensual_tag_or_listed_phrases_in_statement_or_value(self):
        self.put(id="R-thumbnail-0001", facet="thumbnail", tags=["sensual"])
        self.put(id="R-sound-0001", statement="Explicit lyrics raise replays")
        self.put(id="R-sound-0002", statement="Soft piano lead", value="Sexualized wording")
        self.put(id="R-title-0001", facet="title", statement="Sexualised titles bring Limited Ads")
        self.put(id="R-sound-0003", statement="Soft piano lead")
        self.put(id="R-title-0002", facet="title", statement="No swearing in the title", body="explicit caveat in the body")
        out = self.build()
        self.assertEqual(sorted(out["modules"]["adsafety"]),
                         ["R-sound-0001", "R-sound-0002", "R-thumbnail-0001", "R-title-0001"])

    def test_tags_filter_does_not_apply_but_the_facet_module_still_filters(self):
        self.put(id="R-thumbnail-0001", facet="thumbnail", tags=["sensual"])
        quiet, sensual = self.build(), self.build(mood="sensual")
        for out in (quiet, sensual):
            self.assertEqual(out["modules"]["adsafety"], ["R-thumbnail-0001"])
        self.assertEqual(quiet["modules"]["thumbnail"], [])
        self.assertEqual(sensual["modules"]["thumbnail"], ["R-thumbnail-0001"])
        self.assertEqual([c["id"] for c in quiet["adsafety_cards"]], ["R-thumbnail-0001"])  # statement for the sheet
        self.assertEqual(quiet["adsafety_cards"][0]["tags"], ["sensual"])

    def test_applied_explicit_card_with_increase_or_include_warns(self):
        self.put(id="R-sound-0001", statement="Explicit lyrics raise replays", direction="increase")
        self.put(id="R-title-0001", facet="title", statement="Sexualized wording in titles", direction="include", tags=["romantic"])
        self.put(id="R-thumbnail-0001", facet="thumbnail", statement="Keep packaging non-explicit", direction="exclude")
        self.put(id="R-thumbnail-0002", facet="thumbnail", statement="Sexualised thumbnails bring limited ads", direction="set")
        warn = lambda out: sorted(g.split()[3] for g in out["gaps"] if g.startswith("adsafety: applied card"))
        self.assertEqual(warn(self.build()), ["R-sound-0001"])  # the title card is not applied without --mood romantic
        self.assertEqual(warn(self.build(mood="romantic")), ["R-sound-0001", "R-title-0001"])

    def test_out_of_scope_and_rejected_cards_are_not_adsafety(self):
        self.put(id="R-sound-0001", scope="lane_b", tags=["sensual"])
        self.put(id="R-sound-0002", status="rejected", tags=["sensual"])
        self.assertEqual(self.build()["modules"]["adsafety"], [])


class TestPortrait(Base):
    def lane_file(self, hits, hit_channels=3, **extra):
        p = {"lane": "lane_a", "hits": hits, "n_channels": 5, "n_hit_channels": hit_channels, "n_channels_all": 8,
             "as_of": "2026-10-15T13:30:00Z", "coverage": {"meta": 1},
             "facets": {"sound": {"bpm_median": 70}, "visual": {"static_share": 0.5}},
             "facets_hit": {"sound": {"bpm_median": 64}, "visual": {"static_share": 0.9}},
             "n": {"facets": {"sound.bpm_median": {"videos": 90, "channels": 5}},
                   "facets_hit": {"sound.bpm_median": {"videos": 40, "channels": 3}}}}
        p.update(extra)
        (self.data / "portraits_lane.json").write_text(json.dumps({"lane_a": p, "niche:slow-cooking": p}))

    def test_forty_hits_three_hit_channels_uses_facets_hit(self):
        self.lane_file(40, 3)
        out = self.build()
        po = out["portrait"]
        self.assertEqual((po["source"], po["n_hit_videos"], po["n_channels"]), ("facets_hit", 40, 3))
        self.assertEqual(po["sound"]["bpm_median"], 64)
        self.assertEqual(po["n"]["sound.bpm_median"], {"videos": 40, "channels": 3})
        self.assertEqual(po["as_of"], "2026-10-15T13:30:00Z")
        self.assertFalse(any(g.startswith("no hit-based portrait") for g in out["gaps"]))

    def test_five_hits_falls_back_to_facets_with_the_exact_gap(self):
        self.lane_file(5, 3)
        out = self.build()
        self.assertEqual(out["portrait"]["source"], "facets")
        self.assertEqual(out["portrait"]["sound"]["bpm_median"], 70)
        self.assertEqual(out["portrait"]["n"]["sound.bpm_median"]["videos"], 90)
        self.assertIn("no hit-based portrait: n_hit_videos=5", out["gaps"])

    def test_hits_from_two_hit_channels_or_unknown_channel_count_is_not_enough(self):
        for hit_channels in (2, None):
            with self.subTest(hit_channels=hit_channels):
                self.lane_file(40, hit_channels)
                out = self.build()
                self.assertEqual(out["portrait"]["source"], "facets")
                self.assertIn("no hit-based portrait: n_hit_videos=40", out["gaps"])

    def test_each_leaf_picks_facets_hit_only_with_10_videos_from_2_channels(self):
        n = lambda v, c: {"videos": v, "channels": c}
        self.lane_file(
            40, 3,
            facets={"sound": {"bpm_median": 70, "tracks_per_video": 11, "vocal_share": 0.1, "key_top": "A minor"},
                    "visual": {"static_share": 0.5}},
            facets_hit={"sound": {"bpm_median": 64, "tracks_per_video": 12, "vocal_share": 1.0, "key_top": None},
                        "visual": {"static_share": 0.9}},
            n={"facets": {"sound.bpm_median": n(90, 5), "sound.tracks_per_video": n(90, 5), "sound.vocal_share": n(90, 5),
                          "sound.key_top": n(60, 4), "visual.static_share": n(90, 5)},
               "facets_hit": {"sound.bpm_median": n(40, 3), "sound.tracks_per_video": n(3, 1), "sound.vocal_share": n(9, 3),
                              "sound.key_top": n(20, 3), "visual.static_share": n(10, 2)}})
        out = self.build()
        po = out["portrait"]
        self.assertEqual(po["source"], "facets_hit")  # the lane gate passed
        self.assertEqual(po["sound"], {"bpm_median": 64, "tracks_per_video": 11, "vocal_share": 0.1, "key_top": "A minor"})
        self.assertEqual(po["visual"]["static_share"], 0.9)  # exactly 10 videos from 2 channels qualifies
        self.assertEqual(po["leaf_source"], {"sound.bpm_median": "facets_hit", "sound.tracks_per_video": "facets",
                                             "sound.vocal_share": "facets", "sound.key_top": "facets",
                                             "visual.static_share": "facets_hit"})
        self.assertEqual(po["n"]["sound.bpm_median"], n(40, 3))
        self.assertEqual(po["n"]["sound.tracks_per_video"], n(90, 5))
        gap = next(g for g in out["gaps"] if g.startswith("portrait: 2 leaves use facets"))
        self.assertIn("sound.tracks_per_video (hit n=3 videos, 1 channels; all-video n=90 videos, 5 channels)", gap)
        self.assertIn("sound.vocal_share (hit n=9 videos, 3 channels; all-video n=90 videos, 5 channels)", gap)

    def test_one_fallback_leaf_is_singular(self):
        n = lambda v, c: {"videos": v, "channels": c}
        self.lane_file(40, 3, facets={"sound": {"bpm_median": 70}}, facets_hit={"sound": {"bpm_median": 64}},
                       n={"facets": {"sound.bpm_median": n(90, 5)}, "facets_hit": {"sound.bpm_median": n(3, 1)}})
        gaps = self.build()["gaps"]
        self.assertTrue(any(g.startswith("portrait: 1 leaf uses facets") for g in gaps), gaps)

    def test_every_pack_gap_line_passes_the_number_check_when_copied_verbatim(self):
        n = lambda v, c: {"videos": v, "channels": c}
        self.lane_file(40, 3, facets={"sound": {"bpm_median": 70, "key_top": "A"}}, facets_hit={"sound": {"bpm_median": 64, "key_top": "C"}},
                       n={"facets": {"sound.bpm_median": n(90, 5), "sound.key_top": n(90, 5)},
                          "facets_hit": {"sound.bpm_median": n(3, 1), "sound.key_top": n(11, 2)}})
        self.put(id="R-sound-0001", lever=["bpm"], direction="increase")
        self.put(id="R-sound-0002", lever=["bpm"], direction="decrease")
        self.put(id="R-sound-0003", statement="Explicit lyrics", direction="increase")
        gaps = self.build()["gaps"] + pack.build_pack("bedroom_dark_rnb", None, {"mood": "sensual"}, FIX / "rules", FIX)["gaps"]
        self.assertGreater(len(gaps), 8)
        for g in gaps:
            self.assertFalse(pack.unsourced_number(f"- {g} — NO RULE — gap"), g)

    def test_leaf_without_a_hit_n_entry_uses_facets(self):
        self.lane_file(40, 3)  # facets_hit visual.static_share has no n entry in the helper
        po = self.build()["portrait"]
        self.assertEqual((po["visual"]["static_share"], po["leaf_source"]["visual.static_share"]), (0.5, "facets"))

    def test_lane_gate_failure_means_every_leaf_from_facets(self):
        self.lane_file(5, 3)
        po = self.build()["portrait"]
        self.assertEqual(set(po["leaf_source"].values()), {"facets"})

    def test_channel_leaf_needs_10_videos_only(self):
        (self.data / "portraits").mkdir()
        ch = {"channel_id": "UCx", "lane": "lane_a", "hits": 31,
              "facets": {"sound": {"bpm_median": 55, "tracks_per_video": 9}},
              "facets_hit": {"sound": {"bpm_median": 50, "tracks_per_video": 14}},
              "n": {"facets": {"sound.bpm_median": {"videos": 40, "channels": 1}, "sound.tracks_per_video": {"videos": 40, "channels": 1}},
                    "facets_hit": {"sound.bpm_median": {"videos": 12, "channels": 1}, "sound.tracks_per_video": {"videos": 9, "channels": 1}}}}
        (self.data / "portraits" / "UCx.json").write_text(json.dumps(ch))
        po = self.build(channel="UCx")["portrait"]
        self.assertEqual((po["sound"]["bpm_median"], po["sound"]["tracks_per_video"]), (50, 9))

    def test_all_null_facet_is_a_gap(self):
        self.lane_file(5, 3, facets={"sound": {"bpm_median": None, "key_top": None}, "visual": {"static_share": 0.5}})
        gaps = self.build()["gaps"]
        self.assertIn("portrait: facet sound has no data", gaps)
        self.assertNotIn("portrait: facet visual has no data", gaps)

    def test_known_lane_without_portrait_is_a_gap_not_a_crash(self):
        (self.data / "portraits_lane.json").write_text(json.dumps({"lane_b": {}}))
        out = self.build()
        self.assertEqual(out["portrait"], {"source": "none"})
        self.assertIn("no portrait for lane lane_a", out["gaps"])
        self.assertIn("portraits_lane.json not found: no portrait numbers", pack.build_pack(
            "lane_a", None, {}, self.rules, self.data / "nowhere")["gaps"])

    def test_channel_portrait_uses_its_own_hits_only(self):
        (self.data / "portraits").mkdir()
        def write(cid, hits):
            ch = {"channel_id": cid, "lane": "lane_b", "hits": hits, "facets": {"sound": {"bpm_median": 55}},
                  "facets_hit": {"sound": {"bpm_median": 50}}, "n": {"facets_hit": {"sound.bpm_median": {"videos": hits, "channels": 1}}}}
            (self.data / "portraits" / f"{cid}.json").write_text(json.dumps(ch))
        write("UCsmall", 12)
        write("UCbig", 30)
        small, big = self.build(channel="UCsmall"), self.build(channel="UCbig")
        self.assertEqual((small["portrait"]["source"], small["portrait"]["n_channels"], small["portrait"]["sound"]["bpm_median"]),
                         ("facets", 1, 55))
        self.assertEqual((big["portrait"]["source"], big["portrait"]["n_hit_videos"], big["portrait"]["sound"]["bpm_median"]),
                         ("facets_hit", 30, 50))
        self.assertTrue(any("lane_b" in g and "lane_a" in g for g in big["gaps"]))
        with self.assertRaises(pack.UsageError):
            self.build(channel="UCmissing")


class TestChannelN(Base):
    def test_plain_int_n_of_a_channel_portrait_becomes_videos_and_one_channel(self):
        (self.data / "portraits").mkdir()
        ch = {"channel_id": "UCx", "lane": "lane_a", "hits": 31,
              "facets": {"sound": {"bpm_median": 55, "tracks_per_video": 9}},
              "facets_hit": {"sound": {"bpm_median": 50, "tracks_per_video": 14}},
              "n": {"facets": {"sound.bpm_median": 40, "sound.tracks_per_video": 40},
                    "facets_hit": {"sound.bpm_median": 12, "sound.tracks_per_video": 9}}}
        (self.data / "portraits" / "UCx.json").write_text(json.dumps(ch))
        po = self.build(channel="UCx")["portrait"]
        self.assertEqual((po["sound"]["bpm_median"], po["sound"]["tracks_per_video"]), (50, 9))
        self.assertEqual(po["n"]["sound.bpm_median"], {"videos": 12, "channels": 1})
        self.assertEqual(po["n"]["sound.tracks_per_video"], {"videos": 40, "channels": 1})


class TestNiche(Base):
    def test_niche_lane_takes_any_and_that_niche_only(self):
        self.put(id="R-sound-0001", scope="any")
        self.put(id="R-sound-0002", scope="music")
        self.put(id="R-sound-0003", scope="lane_a")
        self.put(id="R-sound-0004", scope="niche:slow-cooking")
        self.put(id="R-sound-0005", scope="niche:other")
        (self.data / "portraits_lane.json").write_text(json.dumps({"lane_b": {}}))
        out = self.build("niche:slow-cooking")
        self.assertEqual(sorted(out["modules"]["sound"]), ["R-sound-0001", "R-sound-0004"])
        self.assertEqual(out["target"]["lane"], "niche:slow-cooking")
        self.assertIn("no portrait for lane niche:slow-cooking", out["gaps"])  # exit 0, gap line
        self.assertFalse(any("unknown scope" in g for g in out["gaps"]))

    def test_lane_run_never_takes_a_niche_card(self):
        self.put(id="R-sound-0004", scope="niche:slow-cooking")
        self.assertEqual(self.build()["modules"]["sound"], [])

    def test_niche_portrait_is_read_when_present(self):
        (self.data / "portraits_lane.json").write_text(json.dumps({"niche:slow-cooking": {
            "hits": 2, "facets": {"sound": {"bpm_median": 40}}, "n": {"facets": {}}}}))
        self.assertEqual(self.build("niche:slow-cooking")["portrait"]["sound"]["bpm_median"], 40)


class TestCli(Base):
    def run_cli(self, *args):
        env = dict(os.environ, RULEBASE_DATA=str(self.data))
        return subprocess.run([sys.executable, PACK, "--rules", str(self.rules), *args],
                              capture_output=True, text=True, env=env)

    def test_unknown_facet_exits_1(self):
        self.put(id="R-bogus-0001", facet="bogus")
        r = self.run_cli("--lane", "lane_a")
        self.assertEqual(r.returncode, 1)
        self.assertIn("bogus", r.stderr)

    def test_unknown_lane_exits_2_with_the_list(self):
        r = self.run_cli("--lane", "nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("lane_a", r.stderr)
        self.assertIn("lane_b", r.stderr)

    def test_bad_arguments_exit_2(self):
        for args in (["--lane", "lane_a", "--season", "foo"], ["--lane", "lane_a", "--channel", "../x"], []):
            with self.subTest(args=args):
                self.assertEqual(self.run_cli(*args).returncode, 2)

    def test_ok_run_prints_the_target(self):
        self.put(id="R-season-0001", facet="season", tags=["christmas"])
        r = self.run_cli("--lane", "lane_a", "--season", "christmas", "--mood", "calm")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["target"], {"lane": "lane_a", "channel": None, "season": "christmas",
                                         "function": None, "mood": "calm"})
        self.assertEqual(out["modules"]["season"], ["R-season-0001"])

    def test_niche_lane_runs_with_a_gap_and_exit_0(self):
        (self.data / "portraits_lane.json").write_text(json.dumps({"lane_b": {}}))
        r = self.run_cli("--lane", "niche:slow-cooking")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no portrait for lane niche:slow-cooking", json.loads(r.stdout)["gaps"])

    def test_help_works(self):
        self.assertEqual(self.run_cli("--help").returncode, 0)


GOOD_MD = """# Build sheet — lane_a
> FIXTURE EXAMPLE — not real data

Target: lane=lane_a

## Owner rules
- AI is disclosed [R-channel-0001]

## Sound
- Soft piano lead [R-sound-0001]
- Tempo: NO RULE — gap
- Median BPM 70 (n=90) [portrait.sound.bpm_median]

## Ad-safety check
- Cover: no sexualised pose, no moaning sounds [policy:advertiser-friendly]
"""


def good_jobs():
    def job(id, kind, deps=(), ids=()):
        return {"id": id, "job": kind, "prompt": f"{kind} prompt", "rule_ids": list(ids), "depends_on": list(deps)}
    return {"lane": "lane_a", "tags": [], "jobs": [
        job("j01", "suno_track", ids=["R-sound-0001"]), job("j02", "cover"), job("j03", "loop", ["j02"]),
        job("j04", "thumbnail"), job("j05", "titles"), job("j06", "description", ["j01"]),
        job("j07", "montage_spec", ["j01", "j03"])]}


class TestCheck(Base):
    def setUp(self):
        super().setUp()
        self.put(id="R-channel-0001", facet="channel", status="owner_rule", statement="AI is disclosed")
        self.put(id="R-sound-0001", statement="Soft piano")
        self.pack_path = self.data / "pack.json"
        self.write_pack()

    def write_pack(self, **tags):
        self.pack_path.write_text(json.dumps(self.build(**tags)))

    def problems(self, md=GOOD_MD, js=None):
        (self.data / "sheet.md").write_text(md)
        (self.data / "sheet.json").write_text(json.dumps(js if js is not None else good_jobs()))
        return pack.check_problems(self.data / "sheet.md", self.pack_path)

    def test_good_sheet_passes(self):
        self.assertEqual(self.problems(), [])

    def test_uncited_line_is_flagged(self):
        got = self.problems(GOOD_MD.replace("## Ad-safety", "- Free text without a citation\n\n## Ad-safety"))
        self.assertEqual(len(got), 1)
        self.assertIn("Free text", got[0])

    def test_quote_lines_are_not_a_hiding_place_inside_sections(self):
        got = self.problems(GOOD_MD.replace("## Ad-safety", "> an uncited remark\n\n## Ad-safety"))
        self.assertEqual(len(got), 1)

    def test_policy_cite_only_counts_in_the_adsafety_section(self):
        got = self.problems(GOOD_MD.replace("## Ad-safety", "- Quiet [policy:advertiser-friendly]\n\n## Ad-safety"))
        self.assertEqual(len(got), 1)

    def test_invented_rule_id(self):
        got = self.problems(GOOD_MD.replace("[R-sound-0001]", "[R-sound-0099]"))
        self.assertTrue(any("R-sound-0099" in g for g in got))

    def test_dropped_card_may_be_named_only_in_the_gaps_section(self):
        self.put(id="R-sound-0002", status="hypothesis", lever=["bpm"], direction="increase")
        self.put(id="R-sound-0003", status="hypothesis", lever=["bpm"], direction="decrease")
        self.write_pack()  # 0002 kept, 0003 dropped (equal strength, lower id kept)
        gaps_md = GOOD_MD.replace("## Ad-safety", "## Gaps\n- R-sound-0003 dropped by conflict; tempo has NO RULE — gap\n\n## Ad-safety")
        self.assertEqual(self.problems(gaps_md), [])
        elsewhere = GOOD_MD.replace("Soft piano lead [R-sound-0001]", "Soft piano lead [R-sound-0003]")
        self.assertTrue(any("R-sound-0003" in g for g in self.problems(elsewhere)))

    def test_first_section_must_hold_every_owner_rule(self):
        got = self.problems(GOOD_MD.replace("- AI is disclosed [R-channel-0001]", "- NO RULE — gap"))
        self.assertTrue(any("R-channel-0001" in g for g in got))
        got = self.problems(GOOD_MD.replace("## Owner rules", "## Sound notes"))
        self.assertTrue(any("Owner rules" in g for g in got))

    def test_adsafety_must_be_the_last_section(self):
        got = self.problems(GOOD_MD + "\n## Gaps\n- NO RULE — gap\n")
        self.assertTrue(any("last section" in g for g in got))

    def test_sensual_target_needs_the_limited_ads_warning(self):
        self.write_pack(mood="sensual")
        self.assertTrue(any("limited-ads risk" in g for g in self.problems()))
        warned = GOOD_MD + "- limited-ads risk — also test a calmer package [policy:advertiser-friendly]\n"
        js = good_jobs()
        js["tags"] = ["sensual"]
        self.assertEqual(self.problems(warned, js), [])

    def test_pack_adsafety_warning_gap_requires_the_limited_ads_line(self):
        self.put(id="R-sound-0002", statement="Explicit lyrics raise replays", direction="increase")
        self.write_pack()
        self.assertTrue(any("limited-ads risk" in g for g in self.problems()))

    def test_coverage_share_wordings_are_their_own_source(self):
        for ok in ("- Pilot-sized: audio coverage 8 of 190 videos (4%) [portrait.sound.bpm_median]",
                   "- Pilot-sized: thumb coverage 0 of 120 videos (0%), no n in pack [portrait.thumbnail.layout_top]"):
            self.assertEqual(self.problems(GOOD_MD.replace("## Ad-safety", ok + "\n\n## Ad-safety")), [], ok)
        self.assertEqual(len(self.problems(GOOD_MD.replace("## Ad-safety", "- Pilot-sized: share is 4% [portrait.sound.bpm_median]\n\n## Ad-safety"))), 1)

    def test_artist_reference_in_md_or_job_prompt(self):
        got = self.problems(GOOD_MD.replace("Soft piano lead", "Soft piano lead in the style of Someone"))
        self.assertTrue(any("artist" in g for g in got))
        js = good_jobs()
        js["jobs"][0]["prompt"] = "Piano, sounds like Someone"
        self.assertTrue(any("artist" in g for g in self.problems(js=js)))

    def test_job_shape_problems(self):
        def bad(mutate):
            js = good_jobs()
            mutate(js)
            return self.problems(js=js)
        self.assertTrue(any("unknown job" in g for g in bad(lambda j: j["jobs"][1].update(job="mix"))))
        self.assertTrue(any("depends_on" in g and "j99" in g for g in bad(lambda j: j["jobs"][2].update(depends_on=["j99"]))))
        self.assertTrue(any("cycle" in g for g in bad(lambda j: j["jobs"][1].update(depends_on=["j03"]))))
        self.assertTrue(any("R-sound-0042" in g for g in bad(lambda j: j["jobs"][0].update(rule_ids=["R-sound-0042"]))))
        self.assertTrue(any("titles" in g for g in bad(lambda j: j["jobs"].pop(4))))
        self.assertTrue(any("duplicate" in g for g in bad(lambda j: j["jobs"].append(dict(j["jobs"][1])))))
        self.assertTrue(any("lane" in g for g in bad(lambda j: j.update(lane="lane_b"))))
        self.assertTrue(any("tags" in g for g in bad(lambda j: j.update(tags=["christmas"]))))
        self.assertTrue(any('"n"' in g for g in bad(lambda j: j["jobs"][0].update(n=1))))
        self.assertTrue(any("id" in g for g in bad(lambda j: j["jobs"][0].pop("id"))))

    def test_loop_depends_on_cover_and_montage_on_every_track_and_the_loop(self):
        def bad(mutate):
            js = good_jobs()
            mutate(js)
            return self.problems(js=js)
        self.assertTrue(any("loop" in g and "cover" in g for g in bad(lambda j: j["jobs"][2].update(depends_on=[]))))
        self.assertTrue(any("montage_spec" in g and "j03" in g for g in bad(lambda j: j["jobs"][6].update(depends_on=["j01"]))))
        extra = {"id": "j08", "job": "suno_track", "prompt": "second track", "rule_ids": [], "depends_on": []}
        self.assertTrue(any("montage_spec" in g and "j08" in g for g in bad(lambda j: j["jobs"].append(extra))))

    def test_variant_of_must_point_to_a_job_of_the_same_kind(self):
        js = good_jobs()
        js["jobs"].append({"id": "j08", "job": "thumbnail", "prompt": "red variant", "rule_ids": [], "depends_on": [], "variant_of": "j04"})
        self.assertEqual(self.problems(js=js), [])
        for ref in ("j99", "j05", "j08"):  # missing, another kind, itself
            js["jobs"][-1]["variant_of"] = ref
            self.assertTrue(any("variant_of" in g for g in self.problems(js=js)), ref)

    def test_a_variant_track_is_not_a_required_montage_dependency(self):
        js = good_jobs()
        js["jobs"].append({"id": "j08", "job": "suno_track", "prompt": "alternative take", "rule_ids": [], "depends_on": [], "variant_of": "j01"})
        self.assertEqual(self.problems(js=js), [])

    def test_number_with_a_unit_needs_n_a_rule_id_or_a_default_marker(self):
        flagged = GOOD_MD.replace("- Median BPM 70 (n=90) [portrait.sound.bpm_median]", "- Median BPM 70 [portrait.sound.bpm_median]")
        got = self.problems(flagged)
        self.assertEqual(len(got), 1)
        self.assertIn("n=", got[0])
        for ok in ("- Tempo 66 BPM [R-sound-0001]", "- Tracks 12, 45% hits (n=40 videos, 3 channels) [portrait.sound.tracks_per_video]",
                   "- Median 70 BPM, no n in pack [portrait.sound.bpm_median]", "- Export 20 min (default, not a rule) — NO RULE — gap"):
            self.assertEqual(self.problems(GOOD_MD.replace("## Ad-safety", ok + "\n\n## Ad-safety")), [], ok)
        self.assertEqual(len(self.problems(GOOD_MD.replace("## Ad-safety", "- Length 45-60 min — NO RULE — gap\n\n## Ad-safety"))), 1)
        cov = "- Pilot-sized: audio coverage 8 videos, thumb coverage 0 videos [portrait.sound.bpm_median]"
        self.assertEqual(self.problems(GOOD_MD.replace("## Ad-safety", cov + "\n\n## Ad-safety")), [], "a coverage count is its own source")

    def test_optional_loop_job_may_be_absent(self):
        js = good_jobs()
        js["jobs"] = [j for j in js["jobs"] if j["job"] != "loop"]
        js["jobs"][-1]["depends_on"] = ["j01", "j02"]
        self.assertEqual(self.problems(js=js), [])

    def test_adsafety_only_card_may_be_cited_in_the_last_section(self):
        self.put(id="R-thumbnail-0001", facet="thumbnail", tags=["sensual"], statement="Warmer tint")
        self.write_pack()  # sensual card is in modules.adsafety, not in rules (no --mood)
        md = GOOD_MD + "- R-thumbnail-0001 touches the thumbnail tint - review before publishing [R-thumbnail-0001]\n"
        self.assertEqual(self.problems(md), [])
        elsewhere = GOOD_MD.replace("Soft piano lead [R-sound-0001]", "Tint [R-thumbnail-0001]")
        self.assertTrue(any("R-thumbnail-0001" in g for g in self.problems(elsewhere)))

    def test_missing_json_is_a_problem(self):
        (self.data / "sheet.md").write_text(GOOD_MD)
        (self.data / "sheet.json").unlink(missing_ok=True)
        self.assertTrue(any("sheet.json" in g for g in pack.check_problems(self.data / "sheet.md", self.pack_path)))

    def test_cli_check_exit_codes(self):
        self.problems()
        env = dict(os.environ, RULEBASE_DATA=str(self.data))
        run = lambda: subprocess.run([sys.executable, PACK, "--check", str(self.data / "sheet.md"), str(self.pack_path)],
                                     capture_output=True, text=True, env=env)
        self.assertEqual(run().returncode, 0)
        (self.data / "sheet.md").write_text(GOOD_MD + "- uncited\n")
        r = run()
        self.assertEqual(r.returncode, 1)
        self.assertIn("uncited", r.stderr)


class TestFixtures(unittest.TestCase):
    def test_cards_parse_cover_every_facet_and_keep_the_spec_example(self):
        cards = pack.load_cards(FIX / "rules")
        self.assertEqual({c["facet"] for c in cards}, set(pack.FACETS))
        spec = next(c for c in cards if c["id"] == "R-thumbnail-0003")
        self.assertEqual(spec, pack.parse_card(SPEC_EXAMPLE, "spec"))

    def test_both_example_lanes_build(self):
        quiet = pack.build_pack("quiet_instrumental_reading", None, {"season": "thanksgiving", "function": "reading"},
                                FIX / "rules", FIX)
        self.assertEqual((quiet["portrait"]["source"], quiet["portrait"]["n_hit_videos"]), ("facets_hit", 40))
        self.assertTrue(any("R-sound-0009" in g for g in quiet["gaps"]))
        rnb = pack.build_pack("bedroom_dark_rnb", None, {"season": "valentines", "mood": "sensual"}, FIX / "rules", FIX)
        self.assertEqual(rnb["portrait"]["source"], "facets")
        self.assertIn("no hit-based portrait: n_hit_videos=5", rnb["gaps"])
        self.assertIn("R-thumbnail-0005", rnb["modules"]["adsafety"])
        self.assertNotIn("R-title-0005", [r["id"] for r in rnb["rules"]])  # rejected

    def test_channel_portrait_fixture(self):
        out = pack.build_pack("quiet_instrumental_reading", "UCfixture_quiet_01", {}, FIX / "rules", FIX)
        self.assertEqual((out["portrait"]["source"], out["portrait"]["n_channels"]), ("facets", 1))


class TestExamples(unittest.TestCase):
    CASES = {"quiet-reading-thanksgiving": ("quiet_instrumental_reading", {"season": "thanksgiving", "function": "reading"}),
             "bedroom-rnb-valentines": ("bedroom_dark_rnb", {"season": "valentines", "mood": "sensual"})}

    def test_both_example_sheets_pass_the_checker_against_the_fixture_pack(self):
        for name, (lane, tags) in self.CASES.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                pack_path = Path(tmp) / "pack.json"
                pack_path.write_text(json.dumps(pack.build_pack(lane, None, tags, FIX / "rules", FIX)))
                md = HERE / "examples" / f"{name}.md"
                self.assertEqual(pack.check_problems(md, pack_path), [])
                self.assertIn("FIXTURE EXAMPLE — not real data", md.read_text().splitlines()[1])
                sheet = json.loads(md.with_suffix(".json").read_text())
                self.assertEqual(sheet["tags"], [v for v in tags.values()])
                self.assertIn("FIXTURE EXAMPLE", sheet.get("note", ""))

    def test_examples_hold_no_artist_name_from_the_pressure_scenarios(self):
        for path in (HERE / "examples").glob("*"):
            self.assertNotRegex(path.read_text().lower(), r"einaudi|eilish", path.name)


class TestBrokenCards(Base):
    def test_duplicate_id(self):
        self.put(id="R-sound-0001")
        self.put(id="R-sound-0001", facet="visual")
        with self.assertRaises(pack.CardError):
            self.build()

    def test_unknown_facet_status_confidence_and_missing_field(self):
        for kw in ({"facet": "bogus"}, {"status": "maybe"}, {"confidence": "huge"}):
            with self.subTest(kw=kw):
                self.setUp()
                self.put(id="R-sound-0001", **kw)
                with self.assertRaises(pack.CardError):
                    self.build()
        self.setUp()
        (self.rules / "sound").mkdir()
        (self.rules / "sound" / "R-sound-0009.md").write_text("---\nid: R-sound-0009\nfacet: sound\n---\n")
        with self.assertRaises(pack.CardError):
            self.build()

    def test_index_md_is_skipped(self):
        self.put(id="R-sound-0001")
        (self.rules / "sound" / "INDEX.md").write_text("not a card")
        self.assertEqual(self.build()["modules"]["sound"], ["R-sound-0001"])


if __name__ == "__main__":
    unittest.main()
