import importlib
import unittest


def function(name):
    try:
        return getattr(importlib.import_module("part_suggest"), name, None)
    except ImportError:
        return None


class CandidateTermsTests(unittest.TestCase):
    def test_normalizes_valid_tags_and_drops_noise(self):
        candidate_terms = function("candidate_terms")
        self.assertIsNotNone(candidate_terms, "candidate_terms must exist")
        if candidate_terms is None:
            return

        got = candidate_terms({
            "channel_title": "My Channel",
            "tags": [
                "“#WESTERN   Gothic!”", "dark americana", "тёмная америка", "country music", "abc",
                "x" * 40, "dark outlaw country ambient",
                "my   channel", "ab", "x" * 41, "dark outlaw country ambient music",
                "music mix", "the and", "123456", "2024",
            ],
        })

        self.assertEqual(got, {"western gothic", "dark americana", "тёмная америка", "country music", "abc",
                               "x" * 40, "dark outlaw country ambient"})
        self.assertEqual(candidate_terms({"channel_title": "My Channel"}), set())


class SuggestRowsTests(unittest.TestCase):
    def test_keeps_only_qualified_channels_for_terms_seeded_by_anomalies(self):
        suggest_rows = function("suggest_rows")
        self.assertIsNotNone(suggest_rows, "suggest_rows must exist")
        if suggest_rows is None:
            return

        videos = {
            **{f"a{i}": {"channel_id": "anomaly", "bucket": "qualified", "tags": ["#Western Gothic"]}
               for i in range(5)},
            "ordinary": {"channel_id": "ordinary", "bucket": "qualified", "tags": ["western gothic"]},
            "ordinary_only": {"channel_id": "ordinary_only", "bucket": "qualified", "tags": ["country music"]},
            "too_short": {"channel_id": "too_short", "bucket": "too_short", "tags": ["western gothic"]},
        }
        run_at = "2026-10-01T12:00:00+00:00"

        got = suggest_rows(videos, {"anomaly"}, run_at)

        self.assertEqual(got, [
            (run_at, "western gothic", "anomaly", 1),
            (run_at, "western gothic", "ordinary", 0),
        ])


if __name__ == "__main__":
    unittest.main()
