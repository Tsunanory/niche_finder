import random
import sqlite3
import statistics
import tempfile
import unittest
import urllib.error
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import finder
from test_finder import channel as channel_item
from test_finder import http_error, page as playlist_page
from test_finder import search_page as search_page_item
from test_finder import video as video_item


T0 = datetime(2026, 10, 1, 12, tzinfo=timezone.utc)


def api_time(value):
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeYouTube:
    def __init__(self, rates, seed=7, now=T0, history_days=120, future_days=30,
                 anomalies=None, budget=100, padding=False):
        self.rng, self.seed, self.now = random.Random(seed), seed, now
        self.records, self.record_by_id = [], {}
        self.by_phrase, self.by_phrase_dates = defaultdict(list), defaultdict(list)
        self.by_phrase_day = defaultdict(list)
        self.by_channel, self.by_channel_dates, self.channel_meta = defaultdict(list), defaultdict(list), {}
        self.anomaly_channels, self.anomaly_video_ids = {}, set()
        self.padding_videos, self.query_ids = {}, {}
        self.tokens, self.token_number = {}, 0
        self.served_ids, self.search_attempts, self.search_requests = set(), Counter(), []
        self.budget, self.padding = budget, padding
        next_anomaly = 0
        for phrase_index, (phrase, rate) in enumerate(rates.items()):
            ordinary = "C%04d" % phrase_index
            self.channel_meta[ordinary] = (500, now - timedelta(days=180), "Ordinary " + phrase)
            anomaly_days = set((anomalies or {}).get(phrase, ()))
            for day in range(-history_days, future_days):
                count = int(rate) + (self.rng.random() < rate % 1)
                if day in anomaly_days:
                    count = max(count, 1)
                for item_index in range(count):
                    published = now + timedelta(days=day)
                    video_id = "v%08d" % len(self.records)
                    if day in anomaly_days and item_index == 0:
                        channel_id = "A%06d" % next_anomaly
                        next_anomaly += 1
                        title = "Anomaly " + phrase
                        self.channel_meta[channel_id] = (2500, published, title)
                        self.anomaly_channels[channel_id] = published
                        self.anomaly_video_ids.add(video_id)
                    else:
                        channel_id = ordinary
                    chance = self.rng.random()
                    hours = (self.rng.uniform(0, 3) if chance < .92 else
                             self.rng.uniform(3, 24) if chance < .99 else self.rng.uniform(24, 48))
                    row = (video_id, phrase, published, published + timedelta(hours=hours), channel_id)
                    self.records.append(row)
                    self.record_by_id[video_id] = row
                    self.by_phrase[phrase].append(row)
                    self.by_phrase_dates[phrase].append(published)
                    self.by_phrase_day[(phrase, day)].append(video_id)
                    self.by_channel[channel_id].append(row)
                    self.by_channel_dates[channel_id].append(published)

    def _offset(self, kind, signature, token):
        if token is None:
            return 0
        token_kind, token_signature, offset = self.tokens[token]
        if token_kind != kind or token_signature != signature:
            raise AssertionError("page token belongs to another query")
        return offset

    def _next_token(self, kind, signature, offset):
        self.token_number += 1
        token = "p%07d" % self.token_number
        self.tokens[token] = (kind, signature, offset)
        return token

    def __call__(self, endpoint, **params):
        if endpoint == "search":
            self.search_attempts[self.now.date()] += 1
            phrase = params["q"]
            after, before = params["publishedAfter"], params["publishedBefore"]
            call = {"q": phrase, "after": after, "before": before, "at": self.now,
                    "token": params.get("pageToken"), "ids": (), "returned_ids": (), "accepted": False}
            self.search_requests.append(call)
            if self.search_attempts[self.now.date()] > self.budget:
                raise http_error(429, "rateLimitExceeded", "defaultSearchListPerDayPerProject")
            call["accepted"] = True
            start = datetime.fromisoformat(after.replace("Z", "+00:00"))
            end = datetime.fromisoformat(before.replace("Z", "+00:00"))
            signature = (phrase, start, end)
            offset = self._offset("search", signature, params.get("pageToken"))
            dates = self.by_phrase_dates.get(phrase, [])
            rows = self.by_phrase.get(phrase, [])
            lo, hi = bisect_left(dates, start), bisect_left(dates, end)
            matches = [row[0] for row in rows[lo:hi] if row[3] <= self.now]
            shuffle_seed = self.seed + sum((i + 1) * ord(c) for i, c in enumerate(repr(signature)))
            random.Random(shuffle_seed).shuffle(matches)
            ids = matches[offset:offset + 50]
            real_ids = ids[:]
            if self.padding:
                query_id = self.query_ids.setdefault(signature, len(self.query_ids))
                first_padding = max(0, offset + len(ids) - len(matches))
                for index in range(first_padding, first_padding + 50 - len(ids)):
                    video_id = "pad%04d%08d" % (query_id, index)
                    ids.append(video_id)
                    self.padding_videos[video_id] = video_item(
                        video_id, "C_padding", "PT25M", title=str(query_id * 100000 + index),
                        channel_title=str(query_id * 100000 + index), published=api_time(start), tags=[])
            next_token = (self._next_token("search", signature, offset + 50)
                          if self.padding or offset + 50 < len(matches) else None)
            response = search_page_item(ids, next_token)
            response["pageInfo"] = {"totalResults": max(1000, len(matches)) if self.padding else len(matches),
                                     "resultsPerPage": len(ids)}
            call["ids"] = tuple(real_ids)
            call["returned_ids"] = tuple(ids)
            self.served_ids.update(real_ids)
            return response
        if endpoint == "videos":
            items = []
            for video_id in params["id"].split(","):
                row = self.record_by_id.get(video_id)
                if row and row[2] <= self.now:
                    views = max(1, int((self.now - row[2]).total_seconds() / 86400 + 1) * 100)
                    title = "Anomaly " + row[1] if video_id in self.anomaly_video_ids else row[1]
                    items.append(video_item(video_id, row[4], "PT30M", title=title,
                                            channel_title=self.channel_meta[row[4]][2], views=views,
                                            published=api_time(row[2]), tags=[]))
                elif video_id in self.padding_videos:
                    items.append(self.padding_videos[video_id])
            return {"items": items}
        if endpoint == "channels":
            ids = params.get("id", "").split(",")
            items = []
            for channel_id in ids:
                if channel_id in self.channel_meta and self.channel_meta[channel_id][1] <= self.now:
                    subs, created, title = self.channel_meta[channel_id]
                    count = bisect_right(self.by_channel_dates[channel_id], self.now)
                    items.append(channel_item(channel_id, subs, "UU" + channel_id, video_count=count,
                                              title=title, created=api_time(created)))
            return {"items": items}
        if endpoint == "playlistItems":
            playlist_id = params["playlistId"]
            channel_id = playlist_id[4:]
            dates = self.by_channel_dates.get(channel_id, [])
            rows = self.by_channel.get(channel_id, [])[:bisect_right(dates, self.now)][::-1]
            offset = self._offset("playlist", playlist_id, params.get("pageToken"))
            selected = rows[offset:offset + 50]
            next_token = self._next_token("playlist", playlist_id, offset + 50) if offset + 50 < len(rows) else None
            return playlist_page([api_time(row[2]) for row in selected], next_token,
                                 ids=[row[0] for row in selected], total=len(rows))
        if endpoint == "channelSections":
            return {"items": []}
        if endpoint == "playlists":  # no channel keeps playlists of others' videos in this world
            return {"items": []}
        raise AssertionError("unexpected endpoint " + endpoint)


class FakeYouTubeTest(unittest.TestCase):
    def test_search_returns_exact_window_in_50_item_pages(self):
        world = FakeYouTube({"ambient": 53, "decoy": 1}, seed=7, now=T0,
                            history_days=5, future_days=0)
        start = T0 - timedelta(days=4)
        end = start + timedelta(days=1)
        params = {"q": "ambient", "publishedAfter": api_time(start), "publishedBefore": api_time(end)}

        first = world("search", **params)
        second = world("search", **params, pageToken=first["nextPageToken"])
        again = world("search", **params)
        got = [item["id"]["videoId"] for response in (first, second) for item in response["items"]]

        self.assertEqual(set(got), set(world.by_phrase_day[("ambient", -4)]))
        self.assertEqual(len(got), len(set(got)))
        self.assertEqual(len(first["items"]), 50)
        self.assertEqual(len(second["items"]), 3)
        self.assertNotIn("nextPageToken", second)
        self.assertEqual(first["pageInfo"]["totalResults"], 53)
        self.assertEqual(first["items"], again["items"])

    def test_index_delay_hides_a_fresh_video_until_it_is_indexed(self):
        world = FakeYouTube({"ambient": 1}, seed=7, now=T0, history_days=0, future_days=1)
        video_id, _, published, indexed, _ = world.records[0]
        params = {"q": "ambient", "publishedAfter": api_time(published),
                  "publishedBefore": api_time(published + timedelta(days=1))}

        world.now = published
        hidden = world("search", **params)
        world.now = indexed - timedelta(microseconds=1)
        almost = world("search", **params)
        world.now = indexed
        visible = world("search", **params)

        self.assertGreater(indexed, published)
        self.assertEqual(hidden["items"], [])
        self.assertEqual(almost["items"], [])
        self.assertEqual([item["id"]["videoId"] for item in visible["items"]], [video_id])

        tiers = FakeYouTube({"ambient": 1000}, seed=7, now=T0, history_days=0, future_days=1)
        delays = [(row[3] - row[2]).total_seconds() / 3600 for row in tiers.records]
        self.assertTrue(all(0 <= hours <= 48 for hours in delays))
        self.assertGreater(sum(hours < 3 for hours in delays) / len(delays), .90)
        self.assertGreater(sum(3 <= hours < 24 for hours in delays) / len(delays), .05)
        self.assertGreater(sum(24 <= hours <= 48 for hours in delays) / len(delays), .005)

    def test_search_budget_refuses_the_first_attempt_past_the_limit(self):
        world = FakeYouTube({"ambient": 1}, now=T0, history_days=3, future_days=0)
        world.budget = 2
        params = {"q": "ambient", "publishedAfter": api_time(T0 - timedelta(days=2)),
                  "publishedBefore": api_time(T0 - timedelta(days=1))}
        world("search", **params)
        world("search", **params)

        with self.assertRaises(urllib.error.HTTPError) as refused:
            world("search", **params)

        self.assertEqual(refused.exception.code, 429)
        self.assertEqual(world.search_attempts[T0.date()], 3)
        world.now = T0 + timedelta(days=1)
        world("search", **params)
        self.assertEqual(world.search_attempts[world.now.date()], 1)

    def test_padding_keeps_returning_unrelated_results(self):
        world = FakeYouTube({"ambient": 1}, now=T0, history_days=4, future_days=0)
        world.padding = True
        start = T0 - timedelta(days=3)
        params = {"q": "ambient", "publishedAfter": api_time(start),
                  "publishedBefore": api_time(start + timedelta(days=1))}
        responses = []
        token = None
        for _ in range(3):
            response = world("search", **params, **({"pageToken": token} if token else {}))
            responses.append(response)
            token = response.get("nextPageToken")

        real_ids = set(world.by_phrase_day[("ambient", -3)])
        returned = [item["id"]["videoId"] for response in responses for item in response["items"]]
        padding_ids = [video_id for video_id in returned if video_id not in real_ids]
        self.assertEqual([len(response["items"]) for response in responses], [50, 50, 50])
        self.assertEqual(returned[0], next(iter(real_ids)))
        self.assertTrue(all("nextPageToken" in response for response in responses))
        self.assertEqual(len(set(padding_ids)), 149)
        self.assertTrue(all(video_id in world.padding_videos for video_id in padding_ids))
        self.assertGreater(responses[0]["pageInfo"]["totalResults"], 50)

    def test_finder_parses_fake_videos_channels_and_long_uploads(self):
        world = FakeYouTube({"ambient": 1}, seed=7, now=T0, history_days=10, future_days=0,
                            anomalies={"ambient": [-7]})
        video_id = world.by_phrase_day[("ambient", -7)][0]
        channel_id = world.record_by_id[video_id][4]

        with mock.patch.object(finder, "api", world):
            classified = finder.classify_videos([video_id], [])
            big, flagged = finder.big_channels([channel_id])
            uploads = finder.long_uploads(big[0]["uploads"])

        self.assertEqual(classified[video_id]["bucket"], "qualified")
        self.assertEqual(flagged, set())
        self.assertEqual(big[0]["subs"], 2500)
        self.assertEqual(uploads, [(video_id, api_time(T0 - timedelta(days=7)))])

        future = FakeYouTube({"ambient": 1}, seed=7, now=T0, history_days=0, future_days=2,
                             anomalies={"ambient": [1]})
        future_id = future.by_phrase_day[("ambient", 1)][0]
        future_channel = future.record_by_id[future_id][4]
        with mock.patch.object(finder, "api", future):
            self.assertEqual(finder.classify_videos([future_id], []), {})
            self.assertEqual(future("channels", id=future_channel)["items"], [])
            playlist_before = finder.long_uploads("UU" + future_channel)
        self.assertIsNone(playlist_before)
        future.now = future.record_by_id[future_id][2]
        with mock.patch.object(finder, "api", future):
            self.assertEqual(finder.classify_videos([future_id], {})[future_id]["bucket"], "qualified")
            channel_after = future("channels", id=future_channel)["items"][0]
            playlist_after = finder.long_uploads("UU" + future_channel)
        self.assertEqual(channel_after["statistics"]["videoCount"], "1")
        self.assertEqual(playlist_after, [(future_id, api_time(future.record_by_id[future_id][2]))])
        future.now += timedelta(days=1)
        with mock.patch.object(finder, "api", future):
            views_after_a_day = int(future("videos", id=future_id)["items"][0]["statistics"]["viewCount"])
        self.assertGreater(views_after_a_day, 100)


NEEDS_CURSOR = unittest.skipUnless(
    hasattr(finder, "search_page") and hasattr(finder, "plan_visits"),
    "needs the search cursor build (T0 + T7)",
)


@contextmanager
def simulated_runs(rates, days, *, anomalies=None, budget=100, padding=False,
                   world_seed=7, planner_seed=7):
    world = FakeYouTube(rates, seed=world_seed, now=T0, history_days=120,
                        future_days=days + 1, anomalies=anomalies, budget=budget, padding=padding)
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        planner_rng = random.Random(planner_seed)
        with (
            mock.patch.multiple(finder, api=world, PAUSE=0, SHEETS_URL=None, SHEETS_TOKEN=None,
                                CALLS=Counter(), REFUSALS=[], LONG_PLAYLISTS=Counter(), SHORTS_PLAYLISTS=Counter()),
            mock.patch.object(finder.random, "shuffle", planner_rng.shuffle),
            mock.patch.object(finder.urllib.request, "urlopen",
                             side_effect=AssertionError("unexpected network access")),
        ):
            results = []
            for day in range(days):
                now = T0 + timedelta(days=day)
                world.now = now
                results.append(finder.run(list(rates), [], folder, now))
            if not (folder / "finder.db").is_file() or not (folder / finder.TABLE).is_file():
                raise AssertionError("finder.run did not write its local database and workbook")
            yield world, folder, results


def db_rows(folder, sql, params=()):
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        return con.execute(sql, params).fetchall()


@NEEDS_CURSOR
class CursorEndToEndTest(unittest.TestCase):
    def test_daily_search_budget_holds_and_settles_below_ninety(self):
        rates = {f"wide{i}": 250 for i in range(4)}
        rates.update({f"big{i}": 60 for i in range(14)})
        rates.update({f"mid{i}": 13 for i in range(20)})
        rates.update({f"quiet{i}": 0.5 for i in range(30)})
        self.assertEqual(len(rates), 68)

        with simulated_runs(rates, 30) as (world, _, _):
            self.assertLessEqual(max(world.search_attempts.values()), 100)
            self.assertGreaterEqual(world.search_attempts[T0.date()], 90)
            late_mean = statistics.mean(
                world.search_attempts[(T0 + timedelta(days=day)).date()] for day in range(15, 30)
            )
            print("mean searches from day 16: %.1f" % late_mean)
            self.assertGreater(late_mean, 0)
            self.assertLess(late_mean, 90)

    def test_search_windows_do_not_overlap_across_runs_or_requests(self):
        rates = {"wide": 250, "big": 60, "mid": 13, "quiet": 0.5}
        with simulated_runs(rates, 18) as (world, folder, _):
            rows = db_rows(
                folder,
                "SELECT run_at, keyword, window_from, window_to, probe, cut, exhausted, head_found "
                "FROM funnel ORDER BY keyword, run_at",
            )
            saved = [{"run_at": datetime.fromisoformat(r[0]), "phrase": r[1],
                      "start": datetime.fromisoformat(r[2]), "end": datetime.fromisoformat(r[3]),
                      "probe": bool(r[4]), "cut": bool(r[5]), "exhausted": bool(r[6]),
                      "head": r[7] or 0} for r in rows]
            request_windows = {}
            for call in world.search_requests:
                key = (call["q"], call["at"], call["after"], call["before"])
                window = request_windows.setdefault(
                    key, {"run_at": call["at"], "phrase": call["q"],
                          "start": datetime.fromisoformat(call["after"].replace("Z", "+00:00")),
                          "end": datetime.fromisoformat(call["before"].replace("Z", "+00:00")),
                          "probe": False, "cut": False, "exhausted": False, "head": 0},
                )
                if call["token"] is None:
                    window["head"] = len(call["ids"])
                    window["probe"] = (window["end"] - window["start"]).days >= 29

            self.assertEqual(
                {(r["phrase"], r["run_at"], r["start"], r["end"]) for r in saved},
                {(r["phrase"], r["run_at"], r["start"], r["end"]) for r in request_windows.values()},
            )
            self.assertEqual({window["phrase"] for window in saved}, set(rates))
            self.assertEqual({window["phrase"] for window in request_windows.values()}, set(rates))
            for phrase in rates:
                self.assertTrue(any(window["phrase"] == phrase and not window["probe"] for window in saved),
                                phrase)
                self.assertTrue(any(window["phrase"] == phrase and not window["probe"]
                                    for window in request_windows.values()), phrase)
            self._assert_no_overlaps(saved)
            self._assert_no_overlaps(list(request_windows.values()))

    def _assert_no_overlaps(self, windows):
        by_phrase = defaultdict(list)
        for window in windows:
            by_phrase[window["phrase"]].append(window)
        for phrase, visits in by_phrase.items():
            visits.sort(key=lambda visit: visit["run_at"])
            for i, previous in enumerate(visits):
                for current in visits[i + 1:]:
                    overlap = current["start"] < previous["end"] and previous["start"] < current["end"]
                    if not overlap:
                        continue
                    probe_restart = (
                        previous["probe"] and not previous["exhausted"]
                        and previous["start"] <= current["start"]
                    )
                    retry = (previous["cut"] and previous["start"] == current["start"]
                             and previous["end"] == current["end"])
                    self.assertTrue(
                        probe_restart or retry,
                        "%s reread overlapping windows %s..%s and %s..%s" % (
                            phrase, previous["start"], previous["end"], current["start"], current["end"]),
                    )

    def test_quiet_and_mid_videos_from_days_two_to_twenty_are_found_by_day_thirty(self):
        rates = {"quiet": 0.5, "mid": 13}
        with simulated_runs(rates, 30) as (world, _, _):
            start, end = T0 + timedelta(days=2), T0 + timedelta(days=20, seconds=1)
            for phrase in rates:
                expected = {row[0] for row in world.by_phrase[phrase] if start <= row[2] < end}
                self.assertTrue(expected, phrase)
                self.assertGreaterEqual(len(expected & world.served_ids) / len(expected), 0.95, phrase)

    def test_quiet_phrase_visits_space_out_after_probe(self):
        with simulated_runs({"quiet": 0.5}, 45) as (_, folder, _):
            rows = db_rows(
                folder,
                "SELECT run_at, probe, exhausted, searches FROM funnel WHERE keyword = 'quiet' ORDER BY run_at",
            )
            self.assertTrue(rows[0][1])
            self.assertTrue(rows[0][2])
            visits = [
                datetime.fromisoformat(row[0])
                for index, row in enumerate(rows)
                if index == 0 or row[3] > 0
            ]
            self.assertGreaterEqual(len(visits) - 1, 4)
            gaps = [(later - earlier).total_seconds() / 86400 for earlier, later in zip(visits, visits[1:])]
            self.assertTrue(all(4 <= gap <= 8 for gap in gaps), gaps)

    def test_quiet_and_mid_anomalies_are_snapshotted_within_ten_days(self):
        rates = {"quiet": 0.5, "mid": 13}
        anomalies = {"quiet": [2, 10], "mid": [2, 10]}
        with simulated_runs(rates, 30, anomalies=anomalies) as (world, folder, _):
            first_seen = dict(db_rows(
                folder, "SELECT channel_id, MIN(run_at) FROM snapshots GROUP BY channel_id",
            ))
            expected = {}
            for video_id in world.anomaly_video_ids:
                row = world.record_by_id[video_id]
                expected[row[4]] = min(row[2], expected.get(row[4], row[2]))
            self.assertEqual(len(expected), 4)
            self.assertEqual(set(expected), set(first_seen))
            for channel_id, published in expected.items():
                observed = datetime.fromisoformat(first_seen[channel_id])
                self.assertGreaterEqual(observed, published)
                self.assertLessEqual(observed - published, timedelta(days=10))

    def test_two_fresh_anomalies_flag_a_quiet_phrase_as_arch_anomaly(self):
        anomalies = {"quiet": [-8, -5]}
        with simulated_runs({"quiet": 1}, 2, anomalies=anomalies) as (world, folder, _):
            self.assertEqual(len(world.anomaly_channels), 2)
            snapshots = db_rows(folder, "SELECT channel_id FROM snapshots")
            self.assertTrue(set(world.anomaly_channels).issubset({row[0] for row in snapshots}))
            flagged = db_rows(
                folder, "SELECT core, core_anomalies FROM funnel WHERE keyword = 'quiet' AND arch = 1",
            )
            self.assertTrue(any(
                core is not None and core <= 50 and core_anomalies >= 1
                for core, core_anomalies in flagged
            ))

    def test_quota_cut_probe_retries_without_losing_the_historical_cohort(self):
        rates = {f"mid{i:02}": 13 for i in range(14)}
        rates.update({"quiet": 0.5, "target": 13})
        # This cohort is already indexable at T0; the live day-2-to-20 cohort is checked separately through day 30.
        # The extra time there covers the 48-hour index lag and quiet phrase cadence.
        with simulated_runs(rates, 20, budget=30, planner_seed=93) as (world, folder, _):
            first_day = [call for call in world.search_requests if call["at"] == T0]
            self.assertEqual(len(first_day), 31)
            self.assertEqual(sum(call["accepted"] for call in first_day), 30)
            # every phrase has its first page before any phrase has a second one; the refusal comes on a second page
            self.assertEqual(sorted(call["q"] for call in first_day[:len(rates)]), sorted(rates))
            self.assertTrue(all(call["token"] is None for call in first_day[:len(rates)]))
            self.assertTrue(all(call["token"] is not None for call in first_day[len(rates):]))
            self.assertFalse(first_day[30]["accepted"])
            self.assertEqual(world.search_attempts[T0.date()], 31)
            quota_row = db_rows(
                folder,
                "SELECT probe, cut FROM funnel WHERE run_at = ? AND keyword = ?",
                (finder.stamp(T0), first_day[30]["q"]),
            )
            self.assertEqual(quota_row, [(1, 1)])
            self.assertEqual(db_rows(folder, "SELECT complete FROM runs WHERE run_at = ?", (finder.stamp(T0),)),
                             [(0,)])

            # T0 is day 1; 20 daily runs end at T0+19, after the full prehistory is indexable.
            start, end = T0 - timedelta(days=20), T0 - timedelta(days=2)
            for phrase in rates:
                expected = {row[0] for row in world.by_phrase[phrase] if start <= row[2] < end}
                self.assertTrue(expected, phrase)
                self.assertGreaterEqual(len(expected & world.served_ids) / len(expected), 0.95, phrase)

    def test_padding_is_bounded_and_quiet_topic_estimates_remain_known(self):
        rates = {f"quiet{i}": 0.5 for i in range(5)}
        with simulated_runs(rates, 1, padding=True) as (world, folder, _):
            requests = [call for call in world.search_requests if call["at"] == T0]
            self.assertLessEqual(len(requests), 100)
            for phrase in rates:
                pages = [call for call in requests if call["q"] == phrase]
                returned = [video_id for call in pages for video_id in call["returned_ids"]]
                on_topic = [video_id for video_id in returned if video_id in world.record_by_id]
                self.assertGreaterEqual(len(returned), 40)
                self.assertTrue(on_topic)
                self.assertLessEqual(sum(video_id in world.record_by_id for video_id in returned[-20:]), 1)
                self.assertLessEqual(len(pages), finder.MAX_SEARCH_PAGES)
            cores = db_rows(folder, "SELECT core FROM funnel WHERE run_at = ?", (finder.stamp(T0),))
            self.assertGreater(sum(core is not None for (core,) in cores), len(rates) / 2)
