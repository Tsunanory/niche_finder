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


FUNNEL_NOW = datetime(2026, 10, 9, tzinfo=timezone.utc)


def funnel_inputs(videos, found_by, *, days=3, exhausted=None, cut=None, probes=None, heads=None,
                  big_ids=None, anomaly_ids=None, known=None, stopped=None, tables=None, prior=(0, 0)):
    keywords = found_by
    heads = heads or {}
    return {
        "now": FUNNEL_NOW,
        "found_by": found_by,
        "windows": {keyword: (FUNNEL_NOW - timedelta(days=days), FUNNEL_NOW, keyword in (probes or set()))
                    for keyword in keywords},
        "stage": {
            "exhausted": set(exhausted or ()),
            "cut": set(cut or ()),
            "head": {keyword: heads.get(keyword, len(ids)) for keyword, ids in found_by.items()},
            "pages": {keyword: 1 for keyword in found_by},
        },
        "videos": videos,
        "big_ids": set(big_ids or ()),
        "anomaly_ids": set(anomaly_ids or ()),
        "known": set(known or ()),
        "stopped": set(stopped or ()),
        "let_go": {},
        "tables": tables if tables is not None else {0: {}, 1: {}},
        "prior": prior,
    }


class FunnelRowsTests(unittest.TestCase):
    def test_empty_found_by_returns_no_rows_views_or_flags(self):
        self.assertEqual(M.funnel_rows(**funnel_inputs({}, {})), ([], [], {}))

    def test_row_has_the_exact_32_columns_in_the_required_order(self):
        expected = (
            "run_at", "keyword", "found", "blacklisted", "ta", "live_or_bad", "too_short", "qualified", "channels", "anomalies",
            "cut", "searches", "window_from", "window_to", "probe", "exhausted", "let_go", "on_topic", "views_n", "views_sum",
            "ratio_n", "ratio_sum", "new_anomalies", "crawl_anomalies", "core", "core_anomalies", "core_fresh", "arch", "arch_luck",
            "head_found", "head_new", "deep_new",
        )
        self.assertEqual(M.FUNNEL_COLUMNS, expected)
        video = {"v": {"bucket": "qualified", "channel_id": "ch", "text": "hurdy gurdy", "views": 100,
                       "published_at": FUNNEL_NOW - timedelta(days=1)}}
        inputs = funnel_inputs(video, {"hurdy gurdy": ["v"]}, exhausted={"hurdy gurdy"}, big_ids={"ch"},
                               tables={0: {}, 1: {0: (1_000, 100)}})
        rows, _, _ = M.funnel_rows(**inputs)
        self.assertEqual(len(rows[0]), len(M.FUNNEL_COLUMNS))
        self.assertNotIn("total_est", M.FUNNEL_COLUMNS)
        self.assertEqual(rows[0], (
            "2026-10-09T00:00:00+00:00", "hurdy gurdy", 1, 0, 0, 0, 0, 1, 1, 0, 0, 1,
            "2026-10-06T00:00:00+00:00", "2026-10-09T00:00:00+00:00", 0, 1, 0.0, 1,
            1, 100, 1, 1.0, 0.0, 0.0, 1, 0, 0, 0, None, 1, 0, 0,
        ))

    def test_one_new_anomaly_found_by_two_phrases_is_shared_equally(self):
        videos = {"v": {"bucket": "qualified", "channel_id": "new", "text": "hurdy gurdy", "views": None, "published_at": None}}
        inputs = funnel_inputs(videos, {"hurdy gurdy": ["v"], "hurdy music": ["v"]},
                               big_ids={"new"}, anomaly_ids={"new"})
        rows, _, _ = M.funnel_rows(**inputs)
        credits = [dict(zip(M.FUNNEL_COLUMNS, row))["new_anomalies"] for row in rows]
        self.assertEqual(credits, [0.5, 0.5])

    def test_previously_known_anomaly_is_not_new_and_does_not_flag(self):
        video = {"v": {"bucket": "qualified", "channel_id": "known", "text": "hurdy gurdy", "views": None, "published_at": None}}
        inputs = funnel_inputs(video, {"hurdy gurdy": ["v"]}, exhausted={"hurdy gurdy"},
                               big_ids={"known"}, anomaly_ids={"known"}, known={"known"})
        rows, _, flagged = M.funnel_rows(**inputs)
        row = dict(zip(M.FUNNEL_COLUMNS, rows[0]))
        self.assertEqual(row["new_anomalies"], 0.0)
        self.assertEqual(row["core_fresh"], 0)
        self.assertEqual(row["arch"], 0)
        self.assertEqual(flagged, {})

    def test_stopped_channel_rolls_back_window_and_excludes_views(self):
        video = {"v": {"bucket": "qualified", "channel_id": "stopped", "text": "hurdy gurdy", "views": 10,
                        "published_at": FUNNEL_NOW - timedelta(days=1)}}
        inputs = funnel_inputs(video, {"hurdy gurdy": ["v"]}, big_ids={"stopped"}, stopped={"stopped"})
        rows, views, _ = M.funnel_rows(**inputs)
        row = dict(zip(M.FUNNEL_COLUMNS, rows[0]))
        self.assertEqual(row["window_to"], row["window_from"])
        self.assertEqual(row["exhausted"], 0)
        self.assertEqual(views, [])

    def test_stopped_probe_leaves_no_row(self):
        video = {"v": {"bucket": "qualified", "channel_id": "stopped", "text": "hurdy gurdy", "views": None,
                        "published_at": None}}
        inputs = funnel_inputs(video, {"hurdy gurdy": ["v"]}, probes={"hurdy gurdy"}, big_ids={"stopped"},
                               stopped={"stopped"})
        self.assertEqual(M.funnel_rows(**inputs), ([], [], {}))

    def test_full_and_sampled_rows_use_their_own_norm_tables(self):
        video = {"v": {"bucket": "qualified", "channel_id": "ch", "text": "hurdy gurdy", "views": 100,
                        "published_at": FUNNEL_NOW - timedelta(days=1)}}
        tables = {0: {0: (1_000, 100)}, 1: {0: (1_000, 200)}}
        sample = funnel_inputs(video, {"hurdy gurdy": ["v"]}, tables=tables)
        full = funnel_inputs(video, {"hurdy gurdy": ["v"]}, exhausted={"hurdy gurdy"}, tables=tables)
        sample_row = dict(zip(M.FUNNEL_COLUMNS, M.funnel_rows(**sample)[0][0]))
        full_row = dict(zip(M.FUNNEL_COLUMNS, M.funnel_rows(**full)[0][0]))
        self.assertEqual(sample_row["ratio_sum"], 1.0)
        self.assertEqual(full_row["ratio_sum"], 0.5)

    def test_raw_views_count_without_publish_date_but_age_data_does_not(self):
        video = {"v": {"bucket": "qualified", "channel_id": "ch", "text": "hurdy gurdy", "views": 1_234,
                        "published_at": None}}
        inputs = funnel_inputs(video, {"hurdy gurdy": ["v"]}, exhausted={"hurdy gurdy"},
                               tables={0: {}, 1: {}})
        rows, views, _ = M.funnel_rows(**inputs)
        row = dict(zip(M.FUNNEL_COLUMNS, rows[0]))
        self.assertEqual(row["views_n"], 1)
        self.assertEqual(row["views_sum"], 1_234)
        self.assertEqual(row["ratio_n"], 0)
        self.assertEqual(views, [])

    def test_padding_estimates_six_on_topic_videos_and_flags_two_fresh_anomalies(self):
        anomaly_channels = {"anomaly-1", "anomaly-2", "padding-anomaly"}
        videos = {
            f"v{i}": {
                "bucket": "qualified", "channel_id": ("anomaly-1" if i == 0 else "anomaly-2" if i == 1 else
                                                           "padding-anomaly" if i == 6 else f"channel-{i}"),
                "text": "hurdy gurdy" if i < 6 else "unrelated result", "views": None, "published_at": None,
            }
            for i in range(40)
        }
        inputs = funnel_inputs(videos, {"hurdy gurdy": list(videos)}, big_ids=anomaly_channels, anomaly_ids=anomaly_channels)
        rows, _, flagged = M.funnel_rows(**inputs)
        row = dict(zip(M.FUNNEL_COLUMNS, rows[0]))
        self.assertEqual(row["on_topic"], 6)
        self.assertEqual(row["core"], 6)
        self.assertEqual(row["core_anomalies"], 2)
        self.assertEqual(row["core_fresh"], 2)
        self.assertEqual(row["arch"], 1)
        self.assertIn("hurdy gurdy", flagged)
        self.assertIsNotNone(row["arch_luck"])
        self.assertAlmostEqual(row["arch_luck"], flagged["hurdy gurdy"], places=4)

    def test_no_on_topic_videos_and_cut_windows_have_unknown_size(self):
        videos = {f"v{i}": {"bucket": "qualified", "channel_id": f"ch{i}", "text": "unrelated result",
                             "views": None, "published_at": None} for i in range(40)}
        no_hits = funnel_inputs(videos, {"hurdy gurdy": list(videos)})
        cut = funnel_inputs({"v": {"bucket": "qualified", "channel_id": "ch", "text": "hurdy gurdy",
                                   "views": None, "published_at": None}}, {"hurdy gurdy": ["v"]}, cut={"hurdy gurdy"})
        no_hits_row = dict(zip(M.FUNNEL_COLUMNS, M.funnel_rows(**no_hits)[0][0]))
        cut_row = dict(zip(M.FUNNEL_COLUMNS, M.funnel_rows(**cut)[0][0]))
        self.assertIsNone(no_hits_row["core"])
        self.assertIsNone(cut_row["core"])

    def test_missing_video_id_is_counted_as_bad_without_crashing(self):
        inputs = funnel_inputs({}, {"hurdy gurdy": ["missing"]})
        rows, _, _ = M.funnel_rows(**inputs)
        row = dict(zip(M.FUNNEL_COLUMNS, rows[0]))
        self.assertEqual(row["found"], 1)
        self.assertEqual(row["live_or_bad"], 1)
        self.assertEqual(row["qualified"], 0)

    def test_channel_seen_on_first_page_is_not_new_on_later_pages(self):
        videos = {
            "head": {"bucket": "qualified", "channel_id": "new-head", "text": "hurdy gurdy", "views": None, "published_at": None},
            "deep-duplicate": {"bucket": "qualified", "channel_id": "new-head", "text": "hurdy gurdy", "views": None,
                               "published_at": None},
            "deep-new": {"bucket": "qualified", "channel_id": "new-deep", "text": "hurdy gurdy", "views": None,
                         "published_at": None},
        }
        inputs = funnel_inputs(videos, {"hurdy gurdy": ["head", "deep-duplicate", "deep-new"]}, heads={"hurdy gurdy": 1},
                               big_ids={"new-head", "new-deep"}, anomaly_ids={"new-head", "new-deep"})
        rows, _, _ = M.funnel_rows(**inputs)
        row = dict(zip(M.FUNNEL_COLUMNS, rows[0]))
        self.assertEqual(row["head_new"], 1)
        self.assertEqual(row["deep_new"], 1)

    def test_video_view_rows_keep_full_flag_and_deduplicate_repeated_video(self):
        video = {"v": {"bucket": "qualified", "channel_id": "ch", "text": "hurdy gurdy", "views": 100,
                        "published_at": FUNNEL_NOW - timedelta(days=1)}}
        sample = funnel_inputs(video, {"hurdy gurdy": ["v"]})
        full = funnel_inputs(video, {"hurdy gurdy": ["v"]}, exhausted={"hurdy gurdy"})
        duplicate = funnel_inputs(video, {"hurdy gurdy": ["v"], "hurdy country": ["v"]},
                                  exhausted={"hurdy country"})
        sample_views = M.funnel_rows(**sample)[1]
        full_views = M.funnel_rows(**full)[1]
        duplicate_views = M.funnel_rows(**duplicate)[1]
        self.assertEqual(sample_views[0][4], 0)
        self.assertEqual(full_views[0][4], 1)
        self.assertEqual(len(duplicate_views), 1)
        self.assertEqual(duplicate_views[0][4], 1)

    def test_empty_phrase_words_do_not_create_a_topic_size_from_missing_videos(self):
        ids = [f"v{i}" for i in range(40)]
        videos = {"v0": {"bucket": "qualified", "channel_id": "c", "text": "unrelated", "views": 10,
                          "published_at": FUNNEL_NOW - timedelta(days=3)}}
        inputs = funnel_inputs(videos, {"music mix": ids}, days=14, big_ids={"c"}, anomaly_ids={"c"})
        rows, _, flagged = M.funnel_rows(**inputs)
        row = dict(zip(M.FUNNEL_COLUMNS, rows[0]))
        self.assertIsNone(row["core"])
        self.assertEqual(row["arch"], 0)
        self.assertEqual(flagged, {})

    def test_missing_video_text_prevents_sampled_topic_size_estimate(self):
        ids = [f"v{i}" for i in range(40)]
        videos = {
            f"v{i}": {"bucket": "qualified", "channel_id": f"anomaly-{i}" if i < 2 else f"ch-{i}",
                       "text": "hurdy gurdy", "views": None, "published_at": None}
            for i in range(6)
        }
        anomalies = {"anomaly-0", "anomaly-1"}
        inputs = funnel_inputs(videos, {"hurdy gurdy": ids}, big_ids=anomalies, anomaly_ids=anomalies)
        rows, _, flagged = M.funnel_rows(**inputs)
        row = dict(zip(M.FUNNEL_COLUMNS, rows[0]))
        self.assertIsNone(row["core"])
        self.assertEqual(row["arch"], 0)
        self.assertEqual(flagged, {})


if __name__ == "__main__":
    unittest.main()
