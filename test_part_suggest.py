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


if __name__ == "__main__":
    unittest.main()
