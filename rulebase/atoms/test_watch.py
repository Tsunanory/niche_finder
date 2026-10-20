import json
import unittest
from pathlib import Path

import watch

FIX = Path(__file__).parent / "fixtures" / "watch"


def fixture(name):
    return (FIX / name).read_text()


def page(player, data):
    """Build a tiny synthetic watch page from two dicts."""
    return ("<script>var ytInitialPlayerResponse = %s;</script><script>var ytInitialData = %s;</script>"
            % (json.dumps(player), json.dumps(data)))


def heat_data(scores, step_ms=1000):
    markers = [{"startMillis": str(i * step_ms), "durationMillis": str(step_ms), "intensityScoreNormalized": v}
               for i, v in enumerate(scores)]
    return {"frameworkUpdates": {"entityBatchUpdate": {"mutations": [
        {"payload": {"macroMarkersListEntity": {"markersList": {"markerType": "MARKER_TYPE_HEATMAP", "markers": markers}}}}]}}}


class ParserTest(unittest.TestCase):
    def test_extract_json_basic_and_missing(self):
        self.assertEqual(watch.extract_json('var a = {"x": {"y": 1}}; var b = 2;', "a"), {"x": {"y": 1}})
        self.assertIsNone(watch.extract_json("var b = 2;", "a"))

    def test_extract_json_braces_inside_strings(self):
        self.assertEqual(watch.extract_json('var a = {"x": "}{ \\" }"}; var z = 1;', "a"), {"x": '}{ " }'})

    def test_extract_json_skips_non_object(self):
        self.assertEqual(watch.extract_json('var a = null; window.a = {"k": 1};', "a"), {"k": 1})

    def test_heat_and_player_chapters_win(self):
        p = watch.parse_page(fixture("heat_chapters.html"))
        self.assertTrue(p["ok"])
        self.assertEqual(len(p["heat"]), 12)
        self.assertEqual(p["heat"][0], (0, 0.9))
        self.assertEqual(p["heat"][4], (200000, 1.0))
        self.assertEqual(p["duration_s"], 600)
        self.assertEqual(p["playability"], "OK")
        self.assertEqual(p["chapters"], [{"start_s": 0, "title": "Alpha Track"}, {"start_s": 200, "title": "Beta Track"},
                                         {"start_s": 400, "title": "Gamma Track"}])  # not AUTO, not description lines
        self.assertEqual(p["chapters_source"], "player")
        self.assertEqual(p["probe"]["MARKER_TYPE_HEATMAP"], 1)

    def test_description_chapters_when_no_player_ones(self):
        p = watch.parse_page(fixture("no_heat_desc.html"))
        self.assertEqual(p["heat"], [])
        self.assertEqual(p["chapters_source"], "desc")
        self.assertEqual([(c["start_s"], c["title"]) for c in p["chapters"]],
                         [(0, "First - Song"), (90, "Second Song"), (180, "Third Song"), (250, "Fourth")])

    def test_nothing(self):
        p = watch.parse_page(fixture("no_heat_nothing.html"))
        self.assertEqual((p["heat"], p["chapters"], p["chapters_source"]), ([], [], ""))

    def test_hundred_markers(self):
        scores = [i / 100 for i in range(100)]
        p = watch.parse_page(page({"videoDetails": {"lengthSeconds": "100"}}, heat_data(scores)))
        self.assertEqual(len(p["heat"]), 100)
        self.assertEqual(p["heat"][99], (99000, 0.99))

    def test_desc_needs_three_lines_and_zero_start(self):
        for desc in ("0:00 a\n1:00 b", "0:30 a\n1:00 b\n2:00 c", "no times"):
            p = watch.parse_page(page({"videoDetails": {"lengthSeconds": "300", "shortDescription": desc}}, {}))
            self.assertEqual((p["chapters"], p["chapters_source"]), ([], ""), desc)

    def test_desc_hours_and_brackets(self):
        desc = "[0:00] Intro\n1:05:00 - Late\n1:10:30. Later"
        p = watch.parse_page(page({"videoDetails": {"lengthSeconds": "5000", "shortDescription": desc}}, {}))
        self.assertEqual([(c["start_s"], c["title"]) for c in p["chapters"]], [(0, "Intro"), (3900, "Late"), (4230, "Later")])

    def test_macro_markers_panel_chapters(self):
        item = lambda s, t: {"macroMarkersListItemRenderer": {"title": {"simpleText": t}, "onTap": {"watchEndpoint": {"startTimeSeconds": s}}}}
        data = {"engagementPanels": [
            {"engagementPanelSectionListRenderer": {"targetId": "engagement-panel-macro-markers-auto-chapters",
                                                    "content": {"macroMarkersListRenderer": {"contents": [item(0, "auto")]}}}},
            {"engagementPanelSectionListRenderer": {"targetId": "engagement-panel-macro-markers-description-chapters",
                                                    "content": {"macroMarkersListRenderer": {"contents": [item(0, "One"), item(95, "Two")]}}}}]}
        p = watch.parse_page(page({"videoDetails": {"lengthSeconds": "300"}}, data))
        self.assertEqual(p["chapters"], [{"start_s": 0, "title": "One"}, {"start_s": 95, "title": "Two"}])
        self.assertEqual(p["chapters_source"], "player")

    def test_no_player_response_is_not_ok(self):
        self.assertFalse(watch.parse_page("<html>nothing here</html>")["ok"])


if __name__ == "__main__":
    unittest.main()
