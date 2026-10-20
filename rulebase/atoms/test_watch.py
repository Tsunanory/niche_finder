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


CH = [{"start_s": 0, "title": "A"}, {"start_s": 40, "title": "B"}, {"start_s": 80, "title": "C"}]


def hundred(peaks=(30, 70, 10)):
    """100 markers, 1 s each; marker 0 = 0.9, markers 1-4 = 0.3; peaks at 1.0 / 0.8 / 0.6, rest 0.1."""
    sc = [0.1] * 100
    sc[0] = 0.9
    sc[1:5] = [0.3] * 4
    for i, v in zip(peaks, (1.0, 0.8, 0.6)):
        sc[i] = v
    return {"video_id": "v1", "channel_id": "c1", "fetched_at": "2026-10-20T10:00:00Z", "http_status": 200,
            "duration_s": 100, "heat_start_ms": [i * 1000 for i in range(100)], "heat_score": sc, "chapters": CH}


class PeaksTest(unittest.TestCase):
    def test_find_peaks_best_first_skips_marker_zero(self):
        self.assertEqual(watch.find_peaks([9, 1, 5, 1, 7, 1, 3, 1]), [4, 2, 6])

    def test_find_peaks_plateau_keeps_one_of_adjacent(self):
        self.assertEqual(watch.find_peaks([0, 1, 8, 8, 1, 0, 6, 0]), [2, 6])

    def test_find_peaks_fewer_than_three_and_degenerate(self):
        self.assertEqual(watch.find_peaks([1, 0, 5, 0]), [2])
        self.assertEqual(watch.find_peaks([1, 1, 1, 1, 1]), [])  # flat = no information
        self.assertEqual(watch.find_peaks([3, 2]), [])
        self.assertEqual(watch.find_peaks([]), [])

    def test_find_peaks_last_marker_can_peak(self):
        self.assertEqual(watch.find_peaks([0, 1, 0, 1, 2]), [4, 1])

    def test_track_at(self):
        self.assertEqual(watch.track_at(CH, 60, 100), "B")
        self.assertEqual(watch.track_at(CH, 40, 100), "B")
        self.assertEqual(watch.track_at(CH, 39.9, 100), "A")
        self.assertEqual(watch.track_at(CH, 99, 100), "C")
        self.assertEqual(watch.track_at([], 60, 100), "")
        self.assertEqual(watch.track_at(CH, 100, 100), "")  # at/after the end
        self.assertEqual(watch.track_at([{"start_s": 5, "title": "X"}], 2, 100), "")  # before first chapter

    def test_atoms_row_full(self):
        r = watch.atoms_row(hundred())
        self.assertEqual(list(r), watch.COLUMNS)
        self.assertEqual((r["heat_n"], r["http_status"], r["chapters_n"]), (100, 200, 3))
        self.assertEqual((r["heat_peak1_s"], r["heat_peak2_s"], r["heat_peak3_s"]), (30.0, 70.0, 10.0))
        self.assertEqual(r["heat_peak1_score"], 1.0)
        self.assertEqual(r["heat_intro_drop"], 0.6)  # 0.9 - mean(0.3 x4)
        self.assertEqual(r["heat_mean"], round(sum(hundred()["heat_score"]) / 100, 4))
        self.assertEqual((r["track_at_60s"], r["track_at_peak1"], r["track_at_peak2"]), ("B", "A", "B"))  # peak2 at 70 s is inside B (40-80)
        self.assertEqual(r["peak_track_is_first"], 1)

    def test_atoms_row_peak_not_in_first_track(self):
        self.assertEqual(watch.atoms_row(hundred(peaks=(50, 70, 10)))["peak_track_is_first"], 0)

    def test_atoms_row_no_heat(self):
        j = hundred()
        j["heat_start_ms"], j["heat_score"] = [], []
        r = watch.atoms_row(j)
        self.assertEqual(r["heat_n"], 0)
        for k in ("heat_peak1_s", "heat_peak2_s", "heat_peak3_s", "heat_peak1_score", "heat_intro_drop", "heat_mean",
                  "track_at_peak1", "track_at_peak2", "peak_track_is_first"):
            self.assertEqual(r[k], "", k)
        self.assertEqual((r["chapters_n"], r["track_at_60s"]), (3, "B"))  # chapters do not depend on the heatmap

    def test_atoms_row_no_chapters(self):
        j = hundred()
        j["chapters"] = []
        r = watch.atoms_row(j)
        self.assertEqual((r["chapters_n"], r["track_at_60s"], r["track_at_peak1"], r["peak_track_is_first"]), (0, "", "", ""))
        self.assertEqual(r["heat_peak1_s"], 30.0)


if __name__ == "__main__":
    unittest.main()
