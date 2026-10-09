import part_scores as M

from datetime import datetime, timedelta, timezone
import math
import unittest


class NormTests(unittest.TestCase):
    def test_age_classes_start_at_the_specified_boundaries(self):
        self.assertEqual([M.age_bucket(x) for x in (0, 2.99, 3, 4.99, 5, 8.99, 9, 15.99, 16)],
                         [0, 0, 1, 1, 2, 2, 3, 3, 4])

    def test_mean_ratio_in_a_normed_class_is_one(self):
        rows = [(1, views) for views in range(1, 31)]
        table = M.norms(rows)
        ratios = [M.ratio(age, views, table) for age, views in rows]
        self.assertAlmostEqual(sum(ratios) / len(ratios), 1.0)

    def test_29_videos_do_not_create_a_norm(self):
        rows = [(1, 100)] * 29
        table = M.norms(rows)
        self.assertEqual(table, {})
        self.assertIsNone(M.ratio(1, 100, table))

    def test_norms_do_not_mix_age_classes(self):
        rows = [(1, 50)] * 30 + [(4, 500)] * 30 + [(6, 200)] * 29
        table = M.norms(rows)
        self.assertIn(0, table)
        self.assertIn(1, table)
        self.assertNotIn(2, table)
        self.assertAlmostEqual(M.ratio(1, 50, table), 1.0)
        self.assertAlmostEqual(M.ratio(4, 500, table), 1.0)
        self.assertIsNone(M.ratio(6, 200, table))

    def test_giant_is_capped_at_ten_times_the_class_median(self):
        rows = [(1, 100)] * 29 + [(1, 1_000_000)]
        cap, mean = M.norms(rows)[0]
        self.assertEqual(cap, 1_000)
        self.assertAlmostEqual(M.ratio(1, 1_000_000, {0: (cap, mean)}), cap / mean)

    def test_zero_median_does_not_create_a_norm(self):
        table = M.norms([(1, 0)] * 30)
        self.assertEqual(table, {})
        self.assertIsNone(M.ratio(1, 0, table))


class KeyScoreTests(unittest.TestCase):
    def test_spec_examples_and_small_sample(self):
        hurdy = {"ratio_n": 9, "ratio_sum": 19.8, "ex_found": 11, "ex_days": 44, "best": 0}
        noisy = {"ratio_n": 100, "ratio_sum": 150, "ex_found": 0, "ex_days": 0, "best": 50}
        two_videos = {"ratio_n": 2, "ratio_sum": 2, "ex_found": 0, "ex_days": 0, "best": 0}
        self.assertAlmostEqual(M.key_score(hurdy, 6), 3.14, places=2)
        self.assertAlmostEqual(M.key_score(noisy, 6), 0.5038, places=3)
        self.assertEqual(M.key_score(two_videos, 6), 1.0)

    def test_no_typical_rate_leaves_score_at_one(self):
        totals = {"ratio_n": 10, "ratio_sum": 50, "ex_found": 0, "ex_days": 0, "best": 0}
        self.assertEqual(M.key_score(totals, 0), 1.0)

    def test_score_clamps_at_point_one_and_ten(self):
        low = {"ratio_n": 1_000, "ratio_sum": 0, "ex_found": 0, "ex_days": 0, "best": 0}
        high = {"ratio_n": 3, "ratio_sum": 1_000_000, "ex_found": 0, "ex_days": 0, "best": 0}
        self.assertEqual(M.key_score(low, 6), 0.1)
        self.assertEqual(M.key_score(high, 6), 10.0)

    def test_weight_stays_between_half_and_two(self):
        self.assertEqual(M.weight_of(0.01), 0.5)
        self.assertEqual(M.weight_of(100), 2.0)
        self.assertEqual(M.weight_of(4), 2.0)
        self.assertEqual(M.weight_of(2.25), 1.5)

    def test_more_views_raise_score_and_more_videos_per_day_lower_it(self):
        base = {"ratio_n": 10, "ratio_sum": 30, "ex_found": 100, "ex_days": 10, "best": 0}
        more_views = {**base, "ratio_sum": 60}
        more_videos = {**base, "ex_found": 300}
        self.assertGreater(M.key_score(more_views, 6), M.key_score(base, 6))
        self.assertGreater(M.key_score(base, 6), M.key_score(more_videos, 6))

    def test_low_rate_effect_stops_at_twice_the_view_score(self):
        slow = {"ratio_n": 10, "ratio_sum": 30, "ex_found": 0, "ex_days": 100_000, "best": 0}
        self.assertLess(M.phrase_rate(slow, 6), 1.5)
        self.assertEqual(M.key_score(slow, 6), 4.0)


class ArchAnomalyTests(unittest.TestCase):
    def test_binomial_chances_match_the_spec_examples(self):
        self.assertAlmostEqual(M.chance(12, 2, 0.08), 0.25, delta=0.005)
        self.assertAlmostEqual(M.chance(12, 3, 0.08), 0.065, delta=0.001)
        self.assertAlmostEqual(M.chance(35, 3, 0.08), 0.54, delta=0.005)
        self.assertAlmostEqual(M.chance(35, 6, 0.08), 0.06, delta=0.005)

    def test_chance_stays_finite_and_between_zero_and_one_for_small_p(self):
        for p in (0.01, 0.08, 0.5, 0.9, 0.97, 0.99, 1.0):
            for n in range(1, 51):
                for k in range(n + 1):
                    result = M.chance(n, k, p)
                    self.assertTrue(math.isfinite(result))
                    self.assertGreaterEqual(result, 0.0)
                    self.assertLessEqual(result, 1.0)

    def test_probability_rounding_cannot_hide_a_default_arch_flag(self):
        self.assertEqual(M.chance(18, 1, 0.97), 1.0)
        self.assertTrue(M.is_archanomaly(18, 3.6, 1, 1, 0.97)[0])

    def test_arch_base_includes_prior_and_respects_its_floor(self):
        self.assertEqual(M.arch_base(0, 0), 0.05)
        self.assertEqual(M.arch_base(0, 100), 0.025)
        self.assertEqual(M.arch_base(0, 1_000_000), 0.01)

    def test_default_flags_a_small_set_with_a_fresh_anomaly(self):
        self.assertEqual(M.ARCH_CHANCE, 1.0)
        flagged, luck = M.is_archanomaly(12, 3, 2, 1, 0.08)
        self.assertTrue(flagged)
        self.assertAlmostEqual(luck, 0.25, delta=0.005)

    def test_chance_filter_keeps_only_the_unlikely_set(self):
        old = M.ARCH_CHANCE
        try:
            M.ARCH_CHANCE = 0.2
            self.assertFalse(M.is_archanomaly(12, 3, 2, 1, 0.08)[0])
            self.assertTrue(M.is_archanomaly(12, 3, 3, 1, 0.08)[0])
        finally:
            M.ARCH_CHANCE = old

    def test_known_unknown_and_size_boundaries_control_the_flag(self):
        self.assertFalse(M.is_archanomaly(12, 3, 3, 0, 0.08)[0])
        self.assertFalse(M.is_archanomaly(None, 3, 1, 1, 0.08)[0])
        self.assertTrue(M.is_archanomaly(50, 10, 1, 1, 0.08)[0])
        self.assertFalse(M.is_archanomaly(51, 10, 1, 1, 0.08)[0])
        self.assertFalse(M.is_archanomaly(50, 9.99, 1, 1, 0.08)[0])
        self.assertFalse(M.is_archanomaly(1, 0, 1, 1, 0.08)[0])


class TopicEstimateTests(unittest.TestCase):
    def test_real_hits_before_padding_give_on_topic_size(self):
        hits = [True] * 6 + [False] * 34
        self.assertEqual(M.topic_end(hits), 6)

    def test_no_hit_or_hits_in_the_tail_leave_size_unknown(self):
        self.assertIsNone(M.topic_end([False] * 40))
        self.assertIsNone(M.topic_end([True] * 6 + [False] * 14 + [True] * 20))

    def test_one_stray_tail_hit_is_allowed_but_two_are_not(self):
        one_tail_hit = [True] * 6 + [False] * 19 + [True] + [False] * 14
        two_tail_hits = [True] * 6 + [False] * 18 + [True, True] + [False] * 14
        self.assertEqual(M.topic_end(one_tail_hit), 7)
        self.assertIsNone(M.topic_end(two_tail_hits))

    def test_fewer_than_forty_results_leave_size_unknown(self):
        self.assertIsNone(M.topic_end([True] * 6 + [False] * 33))


class PhraseWordTests(unittest.TestCase):
    def test_all_content_words_are_required_and_substrings_match(self):
        self.assertFalse(M.holds_words("acoustic guitar lesson", ["fingerstyle", "guitar"]))
        self.assertTrue(M.holds_words("fingerstyle guitars", ["fingerstyle", "guitar"]))

    def test_stop_words_and_short_tokens_are_removed_from_meaningful_phrases(self):
        self.assertEqual(M.phrase_words("fingerstyle music and guitar playlist"), ["fingerstyle", "guitar"])
        self.assertEqual(M.phrase_words("12 string guitar"), ["string", "guitar"])

    def test_twelve_string_and_numeric_string_are_a_known_miss(self):
        words = M.phrase_words("twelve string guitar")
        self.assertFalse(M.holds_words("12 string guitar", words))

    def test_all_stop_words_and_short_tokens_are_removed_safely(self):
        words = M.phrase_words("music mix")
        self.assertEqual(words, [])
        self.assertEqual(M.phrase_words("a 12"), [])
        self.assertTrue(M.holds_words("any title", words))
        self.assertIsNone(M.topic_end([M.holds_words("any title", words)] * 40))


class GrowthTests(unittest.TestCase):
    def test_double_growth_and_growth_from_zero(self):
        to = datetime(2026, 1, 29, tzinfo=timezone.utc)
        history = [(to - timedelta(days=20), 20, 10), (to - timedelta(days=5), 40, 10)]
        from_zero = [(to - timedelta(days=20), 0, 10), (to - timedelta(days=5), 30, 10)]
        self.assertEqual(M.growth(history, to), 2.0)
        self.assertEqual(M.growth(from_zero, to), 99.0)

    def test_growth_needs_ten_days_in_each_period_and_thirty_videos(self):
        to = datetime(2026, 1, 29, tzinfo=timezone.utc)
        short_period = [(to - timedelta(days=20), 20, 9), (to - timedelta(days=5), 40, 10)]
        few_videos = [(to - timedelta(days=20), 10, 10), (to - timedelta(days=5), 10, 10)]
        self.assertEqual(M.growth(short_period, to), "")
        self.assertEqual(M.growth(few_videos, to), "")


if __name__ == "__main__":
    unittest.main()
