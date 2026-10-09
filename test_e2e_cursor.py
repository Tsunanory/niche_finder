import math
import random
import statistics
import tempfile
import unittest
import urllib.error
from collections import Counter, defaultdict
from contextlib import closing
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
    def __init__(self, rates, seed=7, now=T0, history_days=120, future_days=30):
        self.rng = random.Random(seed)
        self.seed, self.now = seed, now
        self.records, self.by_phrase_day = [], defaultdict(list)
        self.real_ids, self.padding_videos, self.query_ids = set(), {}, {}
        self.tokens, self.token_number = {}, 0
        self.served_ids = set()
        self.budget, self.padding, self.search_attempts = 100, False, Counter()
        for phrase, rate in rates.items():
            for day in range(-history_days, future_days):
                count = int(rate) + (self.rng.random() < rate % 1)
                for _ in range(count):
                    published = now + timedelta(days=day)
                    video_id = "v%07d" % len(self.records)
                    chance = self.rng.random()
                    hours = (self.rng.uniform(0, 3) if chance < .92 else
                             self.rng.uniform(3, 24) if chance < .99 else self.rng.uniform(24, 48))
                    row = (video_id, phrase, published, published + timedelta(hours=hours))
                    self.records.append(row)
                    self.real_ids.add(video_id)
                    self.by_phrase_day[(phrase, day)].append(video_id)

    def __call__(self, endpoint, **params):
        if endpoint != "search":
            raise AssertionError("unexpected endpoint " + endpoint)
        self.search_attempts[self.now.date()] += 1
        if self.search_attempts[self.now.date()] > self.budget:
            raise http_error(429, "rateLimitExceeded", "defaultSearchListPerDayPerProject")
        phrase = params["q"]
        start = datetime.fromisoformat(params["publishedAfter"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(params["publishedBefore"].replace("Z", "+00:00"))
        signature = (phrase, start, end)
        token = params.get("pageToken")
        if token is None:
            offset = 0
        else:
            token_signature, offset = self.tokens[token]
            if token_signature != signature:
                raise AssertionError("page token belongs to another query")
        matches = [row[0] for row in self.records
                   if row[1] == phrase and start <= row[2] < end and row[3] <= self.now]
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
        next_token = None
        if self.padding or offset + 50 < len(matches):
            self.token_number += 1
            next_token = "p%07d" % self.token_number
            self.tokens[next_token] = (signature, offset + 50)
        response = search_page_item(ids, next_token)
        response["pageInfo"] = {"totalResults": max(1000, len(matches)) if self.padding else len(matches),
                                 "resultsPerPage": len(ids)}
        self.served_ids.update(real_ids)
        return response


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
        self.assertEqual(len(first["items"]), 50)
        self.assertEqual(len(second["items"]), 3)
        self.assertNotIn("nextPageToken", second)
        self.assertEqual(first["pageInfo"]["totalResults"], 53)
        self.assertEqual(first["items"], again["items"])

    def test_index_delay_hides_a_fresh_video_until_it_is_indexed(self):
        world = FakeYouTube({"ambient": 1}, seed=7, now=T0, history_days=0, future_days=1)
        video_id, _, published, indexed = world.records[0]
        params = {"q": "ambient", "publishedAfter": api_time(published),
                  "publishedBefore": api_time(published + timedelta(days=1))}

        world.now = published
        hidden = world("search", **params)
        world.now = published + timedelta(hours=48)
        visible = world("search", **params)

        self.assertGreater(indexed, published)
        self.assertEqual(hidden["items"], [])
        self.assertEqual([item["id"]["videoId"] for item in visible["items"]], [video_id])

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
