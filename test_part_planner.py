import part_planner as M

from bisect import bisect_left
from datetime import datetime, timedelta, timezone
import random
import unittest

UTC = timezone.utc
START = datetime(2026, 10, 1, tzinfo=UTC)
NOW = datetime(2026, 10, 9, 12, tzinfo=UTC)
END = NOW - timedelta(hours=48)
PUBLISHED_AT = []


def videos_in(a, b):
    return bisect_left(PUBLISHED_AT, b) - bisect_left(PUBLISHED_AT, a)


def seeded_world(rate, start, stop, seed):
    rng = random.Random(seed)
    step = timedelta(days=1 / rate)
    stamp = start + timedelta(seconds=rng.random() * step.total_seconds())
    times = []
    while stamp < stop:
        times.append(stamp)
        stamp += step
    return times


def planned_visit(keyword, memory, now, rng):
    visits = M.plan_visits([keyword], memory, {}, now, rng)
    if not visits:
        return None
    keyword, start, stop, probe = visits[0]
    prior = memory.get(keyword)
    days = (stop - start).total_seconds() / 86400
    pages = M.pages_wanted(days, probe, prior["wide"] if prior else False)
    found = videos_in(start, stop)
    exhausted = found <= pages * 50
    state = M.cursor_after({
        "from": start, "to": stop, "found": found,
        "exhausted": exhausted, "probe": probe, "cut": False,
    })
    return keyword, start, stop, probe, found, pages, exhausted, state


class NextWindowTests(unittest.TestCase):
    def test_window_targets_about_thirty_videos(self):
        self.assertEqual(M.next_window(30, 1, True), 1)
        self.assertEqual(M.next_window(13, 1, True), 2)
        self.assertEqual(M.next_window(5, 1, True), 6)
        self.assertEqual(M.next_window(0, 1, True), 7)

    def test_window_stays_one_day_when_incomplete_or_empty(self):
        self.assertEqual(M.next_window(20, 4, False), 1)
        self.assertEqual(M.next_window(45, 1, True), 1)
        self.assertEqual(M.next_window(0, 0, True), 1)

    def test_rounding_tolerates_a_rate_near_an_integer_window(self):
        self.assertEqual(M.next_window(41, 4.1, True), 3)


class PagesWantedTests(unittest.TestCase):
    def test_page_limit_depends_on_probe_window_and_wide_sample(self):
        self.assertEqual(M.pages_wanted(30, True, False), 2)
        self.assertEqual(M.pages_wanted(2, False, False), 5)
        self.assertEqual(M.pages_wanted(1, False, False), 2)
        self.assertEqual(M.pages_wanted(1.25, False, True), 1)


class CursorAfterTests(unittest.TestCase):
    def test_completed_window_moves_cursor_to_its_end(self):
        result = M.cursor_after({
            "from": START, "to": START + timedelta(days=1), "found": 30,
            "exhausted": True, "probe": False, "cut": False,
        })
        self.assertEqual(result["cursor"], START + timedelta(days=1))

    def test_sampled_and_cut_probes_return_to_their_start(self):
        for cut in (False, True):
            with self.subTest(cut=cut):
                result = M.cursor_after({
                    "from": START, "to": START + timedelta(days=30), "found": 100,
                    "exhausted": False, "probe": True, "cut": cut,
                })
                self.assertEqual(result, {"cursor": START, "length": 1, "wide": False, "cap": 1})

    def test_completed_probe_moves_cursor_to_its_end(self):
        end = START + timedelta(days=30)
        result = M.cursor_after({
            "from": START, "to": end, "found": 10,
            "exhausted": True, "probe": True, "cut": False,
        })
        self.assertEqual(result["cursor"], end)

    def test_incomplete_multiday_window_restarts_one_day_at_a_time(self):
        result = M.cursor_after({
            "from": START, "to": START + timedelta(days=3), "found": 200,
            "exhausted": False, "probe": False, "cut": False,
        })
        self.assertEqual(result, {"cursor": START, "length": 1, "wide": False, "cap": 1})

    def test_cut_retries_the_same_positive_span(self):
        end = START + timedelta(days=2)
        result = M.cursor_after({
            "from": START, "to": end, "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        self.assertEqual(result, {"cursor": START, "length": 2, "wide": False, "cap": 2})

    def test_empty_cut_has_a_minimum_retry_cap(self):
        result = M.cursor_after({
            "from": START, "to": START, "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        self.assertEqual(result["cap"], 1)

    def test_empty_cut_can_retry_a_nonempty_window(self):
        memory = {"empty": M.cursor_after({
            "from": START, "to": START, "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })}
        visits = M.plan_visits(["empty"], memory, {}, START + timedelta(days=3))
        self.assertGreater(visits[0][2], visits[0][1])

    def test_negative_cut_has_a_minimum_retry_cap(self):
        result = M.cursor_after({
            "from": START, "to": START - timedelta(hours=1), "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        self.assertEqual(result["cap"], 1)

    def test_twenty_hour_cut_keeps_its_original_cap(self):
        result = M.cursor_after({
            "from": START, "to": START + timedelta(hours=20), "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        self.assertAlmostEqual(result["cap"], 20 / 24)

    def test_split_boundary_is_stable_with_one_millisecond_offsets(self):
        short = M.cursor_after({
            "from": START, "to": START + timedelta(days=1.25) - timedelta(milliseconds=1),
            "found": 50, "exhausted": False, "probe": False, "cut": False,
        })
        long = M.cursor_after({
            "from": START, "to": START + timedelta(days=1.25) + timedelta(milliseconds=1),
            "found": 50, "exhausted": False, "probe": False, "cut": False,
        })
        self.assertEqual(short["cursor"], START + timedelta(days=1.25) - timedelta(milliseconds=1))
        self.assertEqual((short["cap"], short["wide"]), (2, True))
        self.assertEqual((long["cursor"], long["cap"], long["wide"]), (START, 1, False))

    def test_cut_length_rounding_is_stable_with_one_millisecond_offsets(self):
        short = M.cursor_after({
            "from": START, "to": START + timedelta(days=2) - timedelta(milliseconds=1), "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        long = M.cursor_after({
            "from": START, "to": START + timedelta(days=2) + timedelta(milliseconds=1), "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        self.assertEqual(short["length"], 2)
        self.assertEqual(long["length"], 3)

    def test_catch_up_cap_targets_about_one_hundred_fifty_videos(self):
        result = M.cursor_after({
            "from": START, "to": START + timedelta(days=4), "found": 100,
            "exhausted": True, "probe": False, "cut": False,
        })
        self.assertEqual(result["cap"], 6)
        self.assertGreaterEqual(result["cap"], 2)
        self.assertLessEqual(result["cap"], 8)

    def test_empty_window_uses_a_week_and_eight_day_cap(self):
        result = M.cursor_after({
            "from": START, "to": START + timedelta(days=7), "found": 0,
            "exhausted": True, "probe": False, "cut": False,
        })
        self.assertEqual(result["length"], 7)
        self.assertEqual(result["cap"], 8)

    def test_full_one_day_window_is_wide_but_zero_day_window_is_not(self):
        full = M.cursor_after({
            "from": START, "to": START + timedelta(days=1), "found": 45,
            "exhausted": True, "probe": False, "cut": False,
        })
        empty = M.cursor_after({
            "from": START, "to": START, "found": 45,
            "exhausted": False, "probe": False, "cut": False,
        })
        self.assertTrue(full["wide"])
        self.assertFalse(empty["wide"])

    def test_one_day_rates_44_and_45_split_narrow_from_wide(self):
        def wide_for(found):
            return M.cursor_after({
                "from": START, "to": START + timedelta(days=1), "found": found,
                "exhausted": True, "probe": False, "cut": False,
            })["wide"]

        self.assertFalse(wide_for(44))
        self.assertTrue(wide_for(45))

    def test_wide_threshold_is_daily_rate_for_fractional_windows(self):
        for days, found, expected in (
            (1.25, 50, False),
            (1.25, 57, True),
            (20 / 24, 37, False),
            (20 / 24, 38, True),
        ):
            with self.subTest(days=days, found=found):
                result = M.cursor_after({
                    "from": START, "to": START + timedelta(days=days), "found": found,
                    "exhausted": True, "probe": False, "cut": False,
                })
                self.assertEqual(result["wide"], expected)

    def test_complete_multiday_window_uses_daily_wide_threshold(self):
        for found, expected in ((135, True), (132, False)):
            with self.subTest(found=found):
                result = M.cursor_after({
                    "from": START, "to": START + timedelta(days=3), "found": found,
                    "exhausted": True, "probe": False, "cut": False,
                })
                self.assertEqual(result["wide"], expected)


class PlanVisitsTests(unittest.TestCase):
    def test_new_phrase_gets_one_thirty_day_probe(self):
        visits = M.plan_visits(["new"], {}, {}, NOW)
        self.assertEqual(visits, [("new", END - timedelta(days=30), END, True)])

    def test_duplicate_phrase_is_planned_once(self):
        visits = M.plan_visits(["new", "new"], {}, {}, NOW)
        self.assertEqual(len(visits), 1)
        self.assertEqual(visits[0][0], "new")

    def test_due_slack_skips_nineteen_hours_and_fifty_nine_minutes(self):
        memory = {"late": {
            "cursor": END - timedelta(hours=19, minutes=59), "length": 1,
            "wide": False, "cap": 1,
        }}
        self.assertEqual(M.plan_visits(["late"], memory, {}, NOW), [])

    def test_due_slack_includes_exactly_twenty_hours(self):
        memory = {"due": {
            "cursor": END - timedelta(hours=20), "length": 1,
            "wide": False, "cap": 1,
        }}
        visits = M.plan_visits(["due"], memory, {}, NOW)
        self.assertEqual(visits, [("due", END - timedelta(hours=20), END, False)])

    def test_due_slack_boundary_is_stable_with_one_millisecond_offsets(self):
        for waited, expected_count in (
            (timedelta(hours=20) - timedelta(milliseconds=1), 0),
            (timedelta(hours=20) + timedelta(milliseconds=1), 1),
        ):
            with self.subTest(waited=waited):
                memory = {"phrase": {
                    "cursor": END - waited, "length": 1, "wide": False, "cap": 1,
                }}
                self.assertEqual(len(M.plan_visits(["phrase"], memory, {}, NOW)), expected_count)

    def test_history_is_cut_to_thirty_days_and_window_respects_cap(self):
        old = {"cursor": END - timedelta(days=100), "length": 1, "wide": False, "cap": 2.5}
        visits = M.plan_visits(["old"], {"old": old}, {}, NOW)
        self.assertEqual(visits[0][1], END - timedelta(days=30))
        self.assertLessEqual((visits[0][2] - visits[0][1]).total_seconds(), 2.5 * 86400)
        self.assertLessEqual(visits[0][2], END)

    def test_wide_phrase_moves_to_the_newest_split_window(self):
        memory = {"wide": {
            "cursor": END - timedelta(days=10), "length": 1,
            "wide": True, "cap": 3,
        }}
        visits = M.plan_visits(["wide"], memory, {}, NOW)
        self.assertEqual(visits[0][1], END - timedelta(days=1.25))
        self.assertEqual(visits[0][2], END)

    def test_waited_days_are_multiplied_by_weight(self):
        memory = {
            "short": {"cursor": END - timedelta(days=2), "length": 1, "wide": False, "cap": 1},
            "weighted": {"cursor": END - timedelta(days=1), "length": 1, "wide": False, "cap": 1},
        }
        visits = M.plan_visits(["short", "weighted"], memory, {"short": 0.5, "weighted": 2}, NOW)
        self.assertEqual([visit[0] for visit in visits], ["weighted", "short"])

    def test_wide_phrase_priority_uses_its_actual_wait(self):
        memory = {
            "wide": {"cursor": END - timedelta(days=10), "length": 1, "wide": True, "cap": 3},
            "narrow": {"cursor": END - timedelta(days=2), "length": 1, "wide": False, "cap": 1},
        }
        visits = M.plan_visits(["wide", "narrow"], memory, {}, NOW)
        self.assertEqual([visit[0] for visit in visits], ["wide", "narrow"])
        self.assertEqual(visits[0][1], END - timedelta(days=1.25))

    def test_thirty_day_window_clamp_preserves_relative_queue_wait(self):
        memory = {
            "older": {"cursor": END - timedelta(days=60), "length": 1, "wide": False, "cap": 1},
            "less_old": {"cursor": END - timedelta(days=40), "length": 1, "wide": False, "cap": 1},
        }
        visits = M.plan_visits(["older", "less_old"], memory, {}, NOW, random.Random(1))
        self.assertEqual([visit[0] for visit in visits], ["older", "less_old"])
        self.assertEqual([visit[1] for visit in visits], [END - timedelta(days=30)] * 2)

    def test_equal_ranks_follow_the_seeded_shuffle(self):
        keywords = ["alpha", "beta", "gamma", "delta", "epsilon"]
        visits = M.plan_visits(keywords, {}, {}, NOW, random.Random(41))
        self.assertEqual([visit[0] for visit in visits], ["beta", "epsilon", "alpha", "gamma", "delta"])

    def test_future_cursor_is_skipped_and_never_emits_a_future_window(self):
        future = {"cursor": END + timedelta(days=4), "length": 1, "wide": False, "cap": 2}
        visits = M.plan_visits(["future", "new"], {"future": future}, {}, NOW)
        self.assertEqual([visit[0] for visit in visits], ["new"])
        self.assertTrue(all(visit[2] <= END for visit in visits))


if __name__ == "__main__":
    unittest.main()
