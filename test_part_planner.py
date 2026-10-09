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
        "from": start, "to": stop, "found": min(found, pages * 50),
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

    def test_incomplete_window_at_split_boundary_advances_as_wide(self):
        end = START + timedelta(days=M.SPLIT_DAYS)
        result = M.cursor_after({
            "from": START, "to": end, "found": 50,
            "exhausted": False, "probe": False, "cut": False,
        })
        self.assertEqual((result["cursor"], result["length"], result["wide"], result["cap"]),
                         (end, 1, True, 2))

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


class WalkSimulationTests(unittest.TestCase):
    def test_280_videos_per_day_stays_short_and_keeps_moving(self):
        for run_number, pause_hours in enumerate((36, 48)):
            with self.subTest(pause_hours=pause_hours):
                PUBLISHED_AT[:] = seeded_world(
                    280, NOW - timedelta(days=230), NOW + timedelta(days=30), run_number,
                )
                memory = {}
                now = NOW
                previous_regular = None
                regular_days = []
                for _ in range(10):
                    result = planned_visit("fast", memory, now, random.Random(7))
                    self.assertIsNotNone(result)
                    keyword, start, stop, probe, found, pages, exhausted, state = result
                    days = (stop - start).total_seconds() / 86400
                    self.assertLessEqual(pages, 2)
                    self.assertGreater(stop, start)
                    self.assertLessEqual(stop, now - timedelta(hours=48))
                    self.assertLessEqual(state["cursor"], now - timedelta(hours=48))
                    if probe:
                        self.assertEqual(days, 30)
                    else:
                        self.assertLessEqual(days, 1.25)
                        regular_days.append(days)
                        if previous_regular is not None:
                            self.assertNotEqual((start, stop), previous_regular)
                        previous_regular = (start, stop)
                    memory[keyword] = state
                    now += timedelta(hours=pause_hours)
                self.assertEqual(regular_days[0], 1)

    def test_20_videos_per_day_every_three_days_catches_up_without_unexplained_gaps(self):
        PUBLISHED_AT[:] = seeded_world(20, NOW - timedelta(days=230), NOW + timedelta(days=100), 20)
        memory = {}
        now = NOW
        completed_end = None
        let_go_days = 0.0
        unexplained_gaps = 0
        regular_count = 0
        for _ in range(25):
            prior = memory.get("steady")
            result = planned_visit("steady", memory, now, random.Random(9))
            self.assertIsNotNone(result)
            keyword, start, stop, probe, found, pages, exhausted, state = result
            end = now - timedelta(hours=48)
            days = (stop - start).total_seconds() / 86400
            self.assertLessEqual(pages, 5)
            self.assertLessEqual(stop, end)
            self.assertLessEqual(state["cursor"], end)
            if not probe:
                regular_count += 1
                self.assertLessEqual(days, 7)
                self.assertGreaterEqual(start, prior["cursor"])
                lag_limit = end - timedelta(days=30)
                if prior["cursor"] < lag_limit:
                    let_go_days += (lag_limit - prior["cursor"]).total_seconds() / 86400
                expected_start = max(prior["cursor"], lag_limit)
                if prior["wide"]:
                    expected_start = max(expected_start, end - timedelta(days=1.25))
                self.assertEqual(start, expected_start)
                if completed_end is not None:
                    self.assertGreaterEqual(start, completed_end)
                    gap_days = (start - completed_end).total_seconds() / 86400
                    if gap_days:
                        allowed_gap = max(0.0, (expected_start - completed_end).total_seconds() / 86400)
                        if abs(gap_days - allowed_gap) > 1e-9:
                            unexplained_gaps += 1
                if exhausted:
                    completed_end = stop
            memory[keyword] = state
            now += timedelta(days=3)
        self.assertGreater(regular_count, 20)
        self.assertEqual(let_go_days, 5)
        self.assertEqual(unexplained_gaps, 0)
        self.assertLessEqual((end - memory["steady"]["cursor"]).total_seconds(), 0)

    def test_30_videos_per_day_every_three_days_catches_up_in_about_fifteen_runs(self):
        PUBLISHED_AT[:] = seeded_world(30, NOW - timedelta(days=230), NOW + timedelta(days=100), 30)
        memory = {}
        now = NOW
        caught_up_by = None
        regular_days = []
        for run_number in range(20):
            result = planned_visit("catchup", memory, now, random.Random(12))
            self.assertIsNotNone(result)
            keyword, start, stop, probe, found, pages, exhausted, state = result
            days = (stop - start).total_seconds() / 86400
            self.assertLessEqual(pages, 5)
            self.assertLessEqual(stop, now - timedelta(hours=48))
            if probe:
                self.assertEqual(days, 30)
            else:
                regular_days.append(days)
                self.assertLessEqual(days, 5)
            memory[keyword] = state
            if state["cursor"] >= now - timedelta(hours=48) and caught_up_by is None:
                caught_up_by = run_number + 1
            now += timedelta(days=3)
        self.assertEqual(regular_days[0], 1)
        self.assertIsNotNone(caught_up_by)
        self.assertLessEqual(caught_up_by, 16)

    def test_40_videos_per_day_every_five_days_counts_let_go_days(self):
        PUBLISHED_AT[:] = seeded_world(40, NOW - timedelta(days=230), NOW + timedelta(days=150), 40)
        memory = {}
        now = NOW
        let_go_days = 0.0
        end = None
        for _ in range(25):
            prior = memory.get("lagging")
            result = planned_visit("lagging", memory, now, random.Random(13))
            self.assertIsNotNone(result)
            keyword, start, stop, probe, found, pages, exhausted, state = result
            end = now - timedelta(hours=48)
            self.assertLessEqual(pages, 5)
            self.assertLessEqual(stop, end)
            if not probe:
                self.assertLessEqual((stop - start).total_seconds(), 8 * 86400)
                self.assertGreaterEqual(start, prior["cursor"])
                lag_limit = end - timedelta(days=30)
                if prior["cursor"] < lag_limit:
                    let_go_days += (lag_limit - prior["cursor"]).total_seconds() / 86400
                self.assertEqual(start, max(prior["cursor"], lag_limit))
            memory[keyword] = state
            now += timedelta(days=5)
        self.assertEqual(let_go_days, 53)
        self.assertEqual((end - memory["lagging"]["cursor"]).total_seconds() / 86400, 27)

    def test_incomplete_multiday_splits_then_one_day_incomplete_advances(self):
        now = START + timedelta(days=8)
        end = now - timedelta(hours=48)
        first = M.plan_visits(["split"], {"split": {
            "cursor": START, "length": 3, "wide": False, "cap": 3,
        }}, {}, now)
        self.assertEqual(first[0][1:3], (START, START + timedelta(days=3)))
        split = M.cursor_after({
            "from": first[0][1], "to": first[0][2], "found": 151,
            "exhausted": False, "probe": False, "cut": False,
        })
        self.assertEqual(split, {"cursor": START, "length": 1, "wide": False, "cap": 1})

        second = M.plan_visits(["split"], {"split": split}, {}, now)
        self.assertEqual(second[0][1:3], (START, START + timedelta(days=1)))
        advanced = M.cursor_after({
            "from": second[0][1], "to": second[0][2], "found": 100,
            "exhausted": False, "probe": False, "cut": False,
        })
        self.assertEqual(advanced["cursor"], second[0][2])
        self.assertTrue(advanced["wide"])

        third = M.plan_visits(["split"], {"split": advanced}, {}, now)
        self.assertEqual(third[0][1], end - timedelta(days=M.SPLIT_DAYS))
        self.assertNotEqual(third[0][1], second[0][1])

    def test_forty_day_pause_starts_at_the_thirty_day_limit_and_counts_loss(self):
        now = START + timedelta(days=42)
        end = now - timedelta(hours=48)
        memory = {"paused": {
            "cursor": START, "length": 1, "wide": False, "cap": 8,
        }}
        visits = M.plan_visits(["paused"], memory, {}, now)
        self.assertEqual(visits[0][1], end - timedelta(days=30))
        let_go_days = (visits[0][1] - START).total_seconds() / 86400
        self.assertEqual(let_go_days, 10)


class PlannerInvariantTests(unittest.TestCase):
    def test_seeded_random_walk_invariants_over_five_hundred_runs(self):
        rng = random.Random(20261009)
        rates = [0.2, 300.0] + [rng.uniform(0.2, 300.0) for _ in range(18)]
        self.assertEqual(len(rates), 20)
        self.assertGreaterEqual(min(rates), 0.2)
        self.assertLessEqual(max(rates), 300.0)
        world_start = NOW - timedelta(days=210)
        world_stop = NOW + timedelta(days=160)
        run_count = 0
        let_go_days = 0.0
        wide_skipped_days = 0.0

        for phrase_number, rate in enumerate(rates):
            PUBLISHED_AT[:] = seeded_world(rate, world_start, world_stop, phrase_number)
            keyword = f"p{phrase_number}"
            memory = {}
            now = NOW
            previous_start = None
            same_start_runs = 0
            previous_complete_end = None
            for run_number in range(25):
                if run_number == 1:
                    pause = timedelta(hours=20)
                elif run_number == 2:
                    pause = timedelta(days=6)
                else:
                    pause = timedelta(hours=rng.uniform(20, 144))
                if run_number:
                    now += pause
                self.assertGreaterEqual(pause.total_seconds(), 20 * 3600)
                self.assertLessEqual(pause.total_seconds(), 6 * 86400)
                run_count += 1
                prior = memory.get(keyword)
                result = planned_visit(keyword, memory, now, random.Random(phrase_number + run_number))
                if result is None:
                    continue
                key, start, stop, probe, found, pages, exhausted, state = result
                end = now - timedelta(hours=48)
                days = (stop - start).total_seconds() / 86400
                self.assertLessEqual(pages, 5)
                self.assertGreater(stop, start)
                self.assertLessEqual(stop, end)
                self.assertLessEqual(state["cursor"], end)
                same_start_runs = same_start_runs + 1 if start == previous_start else 1
                self.assertLessEqual(same_start_runs, 2)
                if probe:
                    self.assertEqual((start, stop), (end - timedelta(days=30), end))
                else:
                    self.assertLessEqual(days, 8)
                    self.assertGreaterEqual(start, end - timedelta(days=30))
                    self.assertGreaterEqual(start, prior["cursor"])
                    lag_limit = end - timedelta(days=30)
                    if prior["wide"]:
                        sample_start = end - timedelta(days=1.25)
                        expected_start = max(prior["cursor"], lag_limit, sample_start)
                        wide_skipped_days += (expected_start - prior["cursor"]).total_seconds() / 86400
                    else:
                        expected_start = max(prior["cursor"], lag_limit)
                        if prior["cursor"] < lag_limit:
                            let_go_days += (lag_limit - prior["cursor"]).total_seconds() / 86400
                    self.assertEqual(start, expected_start)
                    if previous_complete_end is not None:
                        self.assertGreaterEqual(start, previous_complete_end)
                        if start > previous_complete_end:
                            gap_days = (start - previous_complete_end).total_seconds() / 86400
                            accounted_gap = (expected_start - previous_complete_end).total_seconds() / 86400
                            self.assertAlmostEqual(gap_days, accounted_gap, places=8)
                    if exhausted:
                        previous_complete_end = stop
                self.assertLessEqual(state["cap"], 8)
                memory[key] = state
                previous_start = start
        self.assertEqual(run_count, 500)
        self.assertGreater(let_go_days, 0)
        self.assertGreater(wide_skipped_days, 0)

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
