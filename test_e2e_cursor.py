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
        self.tokens, self.token_number = {}, 0
        self.served_ids = set()
        self.budget, self.search_attempts = 100, Counter()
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
        next_token = None
        if offset + 50 < len(matches):
            self.token_number += 1
            next_token = "p%07d" % self.token_number
            self.tokens[next_token] = (signature, offset + 50)
        response = search_page_item(ids, next_token)
        response["pageInfo"] = {"totalResults": len(matches), "resultsPerPage": len(ids)}
        self.served_ids.update(ids)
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
