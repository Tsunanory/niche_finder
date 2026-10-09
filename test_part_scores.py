import part_scores as M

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


if __name__ == "__main__":
    unittest.main()
