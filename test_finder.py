import http.client
import io
import json
import sqlite3
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import finder

NOW = datetime(2026, 10, 7, 3, 0, tzinfo=timezone.utc)


def http_error(code, reason):
    body = json.dumps({"error": {"code": code, "errors": [{"reason": reason}]}}).encode()
    phrase = http.HTTPStatus(code).phrase  # as on the wire; the API reason lives only in the JSON body
    return urllib.error.HTTPError("https://example.invalid", code, phrase, {}, io.BytesIO(body))


def search_page(ids, next_token=None):
    resp = {"items": [{"id": {"kind": "youtube#video", "videoId": i}} for i in ids]}
    if next_token:
        resp["nextPageToken"] = next_token
    return resp


def video(vid, channel_id, duration, live="none", title=None):
    return {"id": vid, "contentDetails": {"duration": duration},
            "snippet": {"channelId": channel_id, "title": title or vid, "liveBroadcastContent": live}}


def channel(cid, subs, uploads, video_count=10, hidden=False, title=None):
    stats = {"hiddenSubscriberCount": hidden, "videoCount": str(video_count)}
    if not hidden:
        stats["subscriberCount"] = str(subs)
    return {"id": cid, "snippet": {"title": title or cid}, "statistics": stats,
            "contentDetails": {"relatedPlaylists": {"uploads": uploads}}}


def page(dates, next_token=None):
    items = []
    for i, d in enumerate(dates):
        details = {"videoId": "x%d" % i}
        if d:
            details["videoPublishedAt"] = d
        items.append({"contentDetails": details})
    resp = {"items": items}
    if next_token:
        resp["nextPageToken"] = next_token
    return resp


class FakeAPI:
    """Stands in for finder.api: canned responses by endpoint, records every call.

    A response given as ("error", code, reason) raises a fresh HTTPError on every call.
    """

    def __init__(self, search=None, videos=None, channels=None, playlists=None):
        self.search = search or {}        # (q, pageToken or None) -> response
        self.videos = videos or {}        # video id -> videos.list item
        self.channels = channels or {}    # channel id -> channels.list item
        self.playlists = playlists or {}  # (playlistId, pageToken or None) -> response
        self.calls = []

    def __call__(self, endpoint, **params):
        self.calls.append((endpoint, params))
        if any(v is None for v in params.values()):
            raise AssertionError("a None param would be sent as 'None': %r" % (params,))
        if endpoint == "search":
            resp = self.search.get((params["q"], params.get("pageToken")), {"items": []})
        elif endpoint == "videos":
            resp = {"items": [self.videos[i] for i in params["id"].split(",") if i in self.videos]}
        elif endpoint == "channels":
            resp = {"items": [self.channels[i] for i in params["id"].split(",") if i in self.channels]}
        elif endpoint == "playlistItems":
            resp = self.playlists[(params["playlistId"], params.get("pageToken"))]
        else:
            raise AssertionError("unexpected endpoint " + endpoint)
        if isinstance(resp, tuple):
            raise http_error(resp[1], resp[2])
        return resp

    def ids_requested(self, endpoint):
        ids = []
        for ep, params in self.calls:
            if ep == endpoint:
                ids += params["id"].split(",")
        return ids


class ReadLinesTest(unittest.TestCase):
    def test_handles_bom_crlf_comments_and_blanks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "keywords.txt"
            path.write_bytes("\ufeff# comment\r\nlofi hip hop\r\n\r\n  sleep music  \r\n".encode("utf-8"))
            self.assertEqual(finder.read_lines(path), ["lofi hip hop", "sleep music"])


class ParseDurationTest(unittest.TestCase):
    def test_parse_duration(self):
        cases = {"PT1H": 3600, "PT1H7S": 3607, "PT1H29M56S": 5396, "PT3H5M25S": 11125,
                 "PT40M50S": 2450, "P0D": 0, "P1DT2H": 93600, "PT45S": 45, "PT4H": 14400,
                 "garbage": 0}
        for text, seconds in cases.items():
            self.assertEqual(finder.parse_duration(text), seconds, text)


class ApiTest(unittest.TestCase):
    def test_key_is_sent_only_in_the_header(self):
        sent = []

        def fake_urlopen(request, timeout=None):
            sent.append(request)
            return io.BytesIO(b"{}")

        with mock.patch.object(finder.urllib.request, "urlopen", fake_urlopen), \
                mock.patch.object(finder, "API_KEY", "SECRETKEY"):
            self.assertEqual(finder.api("videos", id="x"), {})
        self.assertEqual(sent[0].get_header("X-goog-api-key"), "SECRETKEY")  # urllib capitalizes header names
        self.assertNotIn("SECRETKEY", sent[0].full_url)


class ErrorReasonTest(unittest.TestCase):
    def test_reason_for_any_exception(self):
        unreadable = urllib.error.HTTPError("https://example.invalid", 502, "Bad Gateway", {}, io.BytesIO(b"<html>"))
        cases = [(http_error(403, "quotaExceeded"), "quotaExceeded"),  # the API reason from the JSON body
                 (unreadable, "502"),                                   # no usable body: the status code
                 (TimeoutError("timed out"), "TimeoutError"),           # not an HTTPError: the class name
                 (http.client.IncompleteRead(b""), "IncompleteRead")]
        for err, reason in cases:
            self.assertEqual(finder.error_reason(err), reason)

    def test_reason_can_be_asked_twice(self):  # an HTTP error body can be read only once
        err = http_error(403, "accessNotConfigured")
        self.assertEqual(finder.error_reason(err), "accessNotConfigured")
        self.assertEqual(finder.error_reason(err), "accessNotConfigured")


class EnrichmentTest(unittest.TestCase):
    """Optional API fields can be missing in real responses; one odd item must not crash the day's run."""

    def long_videos(self, items):
        with mock.patch.object(finder, "api", FakeAPI(videos={i["id"]: i for i in items})):
            return finder.long_videos([i["id"] for i in items])

    def test_videos_without_duration_are_skipped_and_logged(self):
        no_duration = video("v_nodur", "C_nodur", "PT2H")
        del no_duration["contentDetails"]["duration"]
        no_details = video("v_nodetails", "C_nodetails", "PT2H")
        del no_details["contentDetails"]
        with self.assertLogs("finder", level="INFO") as logs:
            found = self.long_videos([video("v_ok", "C_ok", "PT2H"), no_duration, no_details])
        self.assertEqual(list(found), ["C_ok"])
        self.assertEqual([r.levelname for r in logs.records], ["INFO"])
        message = logs.records[0].getMessage()
        self.assertIn("v_nodur,v_nodetails", message)  # the skipped ids, comma-joined, in order
        self.assertIn("2", message)  # and their count
        self.assertTrue(message.isascii())

    def test_missing_duration_log_names_at_most_ten_ids(self):
        items = []
        for n in range(12):
            item = video("m%02d" % n, "C%02d" % n, "PT2H")
            del item["contentDetails"]["duration"]
            items.append(item)
        with self.assertLogs("finder", level="INFO") as logs:
            self.assertEqual(self.long_videos(items), {})
        message = logs.records[0].getMessage()
        self.assertIn(",".join("m%02d" % n for n in range(10)), message)
        self.assertNotIn("m10", message)
        self.assertIn("12", message)

    def test_missing_live_flag_counts_as_not_live(self):
        item = video("v", "C", "PT2H")
        del item["snippet"]["liveBroadcastContent"]
        self.assertEqual(list(self.long_videos([item])), ["C"])

    def test_channel_without_video_count_gets_zero(self):
        no_count = channel("C_nocount", 5000, "UU_nocount")
        del no_count["statistics"]["videoCount"]
        with mock.patch.object(finder, "api", FakeAPI(channels={"C_nocount": no_count})):
            big = finder.big_channels(["C_nocount"])
        self.assertEqual([c["video_count"] for c in big], [0])

    def test_response_without_items_key_gives_nothing(self):
        with mock.patch.object(finder, "api", lambda endpoint, **params: {"kind": "youtube#videoListResponse"}):
            self.assertEqual(finder.long_videos(["v"]), {})

    def test_videos_with_other_missing_or_null_fields_are_skipped(self):
        no_snippet = video("v_nosnippet", "C1", "PT2H")
        del no_snippet["snippet"]
        null_details = video("v_nulldetails", "C2", "PT2H")
        null_details["contentDetails"] = None
        null_snippet = video("v_nullsnippet", "C3", "PT2H")
        null_snippet["snippet"] = None  # .get on a null raises AttributeError, not TypeError
        with self.assertLogs("finder", level="INFO") as logs:
            found = self.long_videos([video("v_ok", "C_ok", "PT2H"), no_snippet, null_details, null_snippet])
        self.assertEqual(list(found), ["C_ok"])
        self.assertIn("v_nosnippet,v_nulldetails,v_nullsnippet", logs.records[0].getMessage())

    def test_channel_with_missing_fields_is_skipped_and_logged(self):
        broken = channel("C_broken", 5000, "UU_broken")
        del broken["contentDetails"]
        fake = FakeAPI(channels={"C_broken": broken, "C_ok": channel("C_ok", 5000, "UU_ok")})
        with mock.patch.object(finder, "api", fake), self.assertLogs("finder", level="INFO") as logs:
            big = finder.big_channels(["C_broken", "C_ok"])
        self.assertEqual([c["channel_id"] for c in big], ["C_ok"])  # the other channel in the same response survives
        self.assertEqual([r.levelname for r in logs.records], ["INFO"])
        self.assertIn("C_broken", logs.records[0].getMessage())
        self.assertTrue(logs.records[0].getMessage().isascii())

    def test_channel_with_an_unreadable_count_is_skipped(self):
        bad = channel("C_bad", 5000, "UU_bad")
        bad["statistics"]["subscriberCount"] = "lots"
        fake = FakeAPI(channels={"C_bad": bad, "C_ok": channel("C_ok", 5000, "UU_ok")})
        with mock.patch.object(finder, "api", fake), self.assertLogs("finder", level="INFO") as logs:
            big = finder.big_channels(["C_bad", "C_ok"])
        self.assertEqual([c["channel_id"] for c in big], ["C_ok"])
        self.assertIn("C_bad", logs.records[0].getMessage())

    def test_channel_with_null_statistics_is_skipped(self):
        null_stats = channel("C_null", 5000, "UU_null")
        null_stats["statistics"] = None  # .get on a null raises AttributeError, not TypeError
        fake = FakeAPI(channels={"C_null": null_stats, "C_ok": channel("C_ok", 5000, "UU_ok")})
        with mock.patch.object(finder, "api", fake), self.assertLogs("finder", level="INFO") as logs:
            big = finder.big_channels(["C_null", "C_ok"])
        self.assertEqual([c["channel_id"] for c in big], ["C_ok"])
        self.assertIn("C_null", logs.records[0].getMessage())


class SearchTest(unittest.TestCase):
    def test_items_without_a_video_id_are_skipped(self):
        items = [{}, {"id": None}, {"id": {"kind": "youtube#channel", "channelId": "c"}}, {"id": {"videoId": "ok"}}]
        with mock.patch.object(finder, "api", FakeAPI(search={("q", None): {"items": items}})):
            self.assertEqual(list(finder.search_video_ids("q", "x")), ["ok"])


class OldestUploadTest(unittest.TestCase):
    cutoff = NOW - timedelta(days=90)

    def test_stops_paging_at_first_old_video(self):
        fake = FakeAPI(playlists={
            ("UU1", None): page(["2026-10-01T00:00:00Z", "2026-09-01T00:00:00Z"], "p2"),
            ("UU1", "p2"): page(["2026-08-01T00:00:00Z", "2026-05-01T00:00:00Z"], "p3"),
        })
        with mock.patch.object(finder, "api", fake):
            self.assertIsNone(finder.oldest_upload("UU1", self.cutoff))
        self.assertEqual(len(fake.calls), 2)  # page p3 is never requested

    def test_returns_oldest_date_when_all_uploads_are_young(self):
        fake = FakeAPI(playlists={
            ("UU2", None): page(["2026-10-01T00:00:00Z", None], "p2"),
            ("UU2", "p2"): page(["2026-08-20T10:00:00Z", "2026-09-15T00:00:00Z"]),
        })
        with mock.patch.object(finder, "api", fake):
            first = finder.oldest_upload("UU2", self.cutoff)
        self.assertEqual(first, datetime(2026, 8, 20, 10, 0, tzinfo=timezone.utc))
        self.assertEqual(str(fake.calls[0][1]["maxResults"]), "50")

    def test_missing_playlist_is_not_an_anomaly(self):
        fake = FakeAPI(playlists={("UU3", None): ("error", 404, "playlistNotFound")})
        with mock.patch.object(finder, "api", fake):
            self.assertIsNone(finder.oldest_upload("UU3", self.cutoff))

    def test_items_without_a_usable_date_are_ignored(self):
        resp = page(["2026-10-01T00:00:00Z", "2026-08-20T10:00:00Z"])
        resp["items"] += [{}, {"contentDetails": None}, {"contentDetails": {"videoPublishedAt": "yesterday"}}]
        with mock.patch.object(finder, "api", FakeAPI(playlists={("UU4", None): resp})):
            first = finder.oldest_upload("UU4", self.cutoff)
        self.assertEqual(first, datetime(2026, 8, 20, 10, 0, tzinfo=timezone.utc))  # from the usable items only


class RunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "finder.db"
        self.report = Path(tmp.name) / "report.html"
        patcher = mock.patch.object(finder.random, "shuffle", lambda seq: None)  # fixed keyword order
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fake = FakeAPI(
            search={
                ("a", None): search_page(["v_new", "v_short", "v_live", "v_old", "v_small", "v_hidden"], "n2"),
                ("a", "n2"): search_page(["v_new"]),
                ("b", None): ("error", 403, "quotaExceeded"),
            },
            videos={
                "v_new": video("v_new", "C_new", "PT2H", title="Rain <Lofi> & Chill"),
                "v_short": video("v_short", "C_short", "PT40M50S"),
                "v_live": video("v_live", "C_live", "P0D", live="live"),
                "v_old": video("v_old", "C_old", "PT1H"),
                "v_small": video("v_small", "C_small", "PT1H30M"),
                "v_hidden": video("v_hidden", "C_hidden", "PT3H"),
            },
            channels={
                "C_new": channel("C_new", 2500, "UU_new", video_count=12, title="New Lofi Channel"),
                "C_old": channel("C_old", 50000, "UU_old"),
                "C_small": channel("C_small", 500, "UU_small"),
                "C_hidden": channel("C_hidden", None, "UU_hidden", hidden=True, title="Hidden Subs Channel"),
            },
            playlists={
                ("UU_new", None): page(["2026-09-30T00:00:00Z", "2026-08-20T10:00:00Z"]),
                ("UU_old", None): page(["2026-10-06T00:00:00Z", "2025-01-01T00:00:00Z"]),
                ("UU_hidden", None): page(["2026-09-01T00:00:00Z"]),
            },
        )

    def run_finder(self, keywords, now):
        with mock.patch.object(finder, "api", self.fake):
            return finder.run(keywords, self.db, self.report, now)

    def rows(self):
        con = sqlite3.connect(self.db)
        con.row_factory = sqlite3.Row
        try:
            return {r["channel_id"]: dict(r) for r in con.execute("SELECT * FROM anomalies")}
        finally:
            con.close()

    def test_finds_stores_and_reports_anomalies(self):
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a", "b"], NOW)

        self.assertIn("quota", " ".join(logs.output).lower())
        self.assertEqual(stats["anomalies"], 2)
        self.assertEqual(stats["new"], 2)
        self.assertEqual(stats["reported"], 2)
        self.assertTrue(stats["quota_hit"])
        rows = self.rows()
        self.assertEqual(set(rows), {"C_new", "C_hidden"})
        self.assertEqual(rows["C_new"]["subs"], 2500)
        self.assertEqual(rows["C_new"]["video_count"], 12)
        self.assertEqual(rows["C_new"]["found_video_id"], "v_new")
        self.assertEqual(rows["C_new"]["found_video_duration"], 7200)
        self.assertEqual(rows["C_new"]["times_found"], 1)
        self.assertTrue(rows["C_new"]["first_video_at"].startswith("2026-08-20T10:00:00"))
        self.assertIsNone(rows["C_hidden"]["subs"])
        self.assertEqual(rows["C_hidden"]["hidden"], 1)

        # short, live and small-channel videos never reach the later steps
        self.assertNotIn("C_short", self.fake.ids_requested("channels"))
        self.assertNotIn("C_live", self.fake.ids_requested("channels"))
        playlists = {p["playlistId"] for ep, p in self.fake.calls if ep == "playlistItems"}
        self.assertEqual(playlists, {"UU_new", "UU_old", "UU_hidden"})

        # search parameters are exactly the spec's
        first_search = next(p for ep, p in self.fake.calls if ep == "search")
        self.assertEqual(first_search["publishedAfter"], "2026-10-06T03:00:00Z")
        expected = {"part": "id", "type": "video", "videoDuration": "long",
                    "order": "relevance", "maxResults": "50", "q": "a"}
        for name, value in expected.items():
            self.assertEqual(str(first_search[name]), value, name)
        self.assertNotIn("videoCategoryId", first_search)

        html = self.report.read_text(encoding="utf-8")
        self.assertIn("Rain &lt;Lofi&gt; &amp; Chill", html)
        self.assertIn("https://www.youtube.com/channel/C_new", html)
        self.assertIn("NEW", html)
        self.assertIn("hidden", html)
        self.assertNotIn("C_old", html)
        self.assertLess(html.index("New Lofi Channel"), html.index("Hidden Subs Channel"))

    def test_second_run_counts_refinds_and_keeps_first_seen(self):
        self.run_finder(["a"], NOW)
        first_seen = self.rows()["C_new"]["first_seen"]
        stats = self.run_finder(["a"], NOW + timedelta(days=1))
        row = self.rows()["C_new"]
        self.assertEqual(row["times_found"], 2)
        self.assertEqual(row["first_seen"], first_seen)
        self.assertEqual(stats["new"], 0)
        self.assertFalse(stats["quota_hit"])

    def test_rows_not_refreshed_for_30_days_are_deleted(self):
        self.run_finder(["a"], NOW)
        before = len(self.fake.calls)
        stats = self.run_finder(["nothing"], NOW + timedelta(days=31))
        self.assertEqual(self.rows(), {})
        self.assertEqual(stats["reported"], 0)
        self.assertEqual([ep for ep, _ in self.fake.calls[before:]], ["search"])  # no empty enrichment calls

    def test_new_badge_means_first_seen_in_the_last_20_hours(self):
        self.run_finder(["a"], NOW)  # C_new and C_hidden are first seen here
        stats = self.run_finder(["a"], NOW + timedelta(hours=2))  # a later run of the day finds nothing new ...
        html = self.report.read_text(encoding="utf-8")
        self.assertEqual(stats["new"], 0)  # the per-run figure keeps its meaning
        self.assertIn("2 anomalies, 2 new", html)  # ... yet the report keeps the badges of the main run
        self.assertEqual(html.count('<span class="badge">NEW</span>'), 2)
        self.run_finder(["a"], NOW + timedelta(hours=21))
        html = self.report.read_text(encoding="utf-8")
        self.assertIn("2 anomalies, 0 new", html)
        self.assertNotIn("NEW", html)
        self.assertNotIn('class="new"', html)

    def test_new_window_ends_exactly_20_hours_after_first_seen(self):
        self.run_finder(["a"], NOW)
        self.run_finder(["a"], NOW + timedelta(hours=20) - timedelta(seconds=1))
        self.assertIn("2 anomalies, 2 new", self.report.read_text(encoding="utf-8"))
        self.run_finder(["a"], NOW + timedelta(hours=20))
        self.assertIn("2 anomalies, 0 new", self.report.read_text(encoding="utf-8"))

    def test_a_days_tries_keep_its_badges_and_the_next_day_drops_them(self):
        self.run_finder(["a"], NOW)  # the 12:00 main run
        for hours in (2, 4, 6, 8):  # the 14:00 to 20:00 tries of the same day
            self.run_finder(["a"], NOW + timedelta(hours=hours))
            self.assertIn("2 anomalies, 2 new", self.report.read_text(encoding="utf-8"))
        for jitter in (-300, 0, 300):  # the next day's main run, a few minutes either side of 24 h later
            self.run_finder(["a"], NOW + timedelta(hours=24, seconds=jitter))
            self.assertIn("2 anomalies, 0 new", self.report.read_text(encoding="utf-8"))

    def test_header_counts_the_badged_rows_not_this_runs_inserts(self):
        self.run_finder(["a"], NOW)
        self.fake.search[("a", "n2")] = search_page(["v_new", "v_fresh"])  # a channel that only appears later
        self.fake.videos["v_fresh"] = video("v_fresh", "C_fresh", "PT2H")
        self.fake.channels["C_fresh"] = channel("C_fresh", 4000, "UU_fresh", title="Fresh Channel")
        self.fake.playlists[("UU_fresh", None)] = page(["2026-10-05T00:00:00Z"])
        stats = self.run_finder(["a"], NOW + timedelta(hours=21))
        html = self.report.read_text(encoding="utf-8")
        self.assertEqual(stats["new"], 1)
        self.assertIn("3 anomalies, 1 new", html)
        badged = [line for line in html.split("\n") if 'class="new"' in line]
        self.assertEqual(len(badged), 1)
        self.assertIn("Fresh Channel", badged[0])

    def searches(self):
        return [p["q"] for ep, p in self.fake.calls if ep == "search"]

    def run_with_search_error_on_b(self, error):
        """Keywords a, b, c where searching b raises `error`. Returns (stats, log text)."""

        def flaky(endpoint, **params):
            if endpoint == "search" and params["q"] == "b":
                raise error
            return self.fake(endpoint, **params)

        with mock.patch.object(finder, "api", flaky), self.assertLogs("finder", level="WARNING") as logs:
            stats = finder.run(["a", "b", "c"], self.db, self.report, NOW)
        return stats, " ".join(logs.output)

    def test_search_pages_are_capped_at_five(self):
        endless = search_page(["v_new"], "t")
        self.fake.search = {("a", None): endless, ("a", "t"): endless}
        self.run_finder(["a"], NOW)
        self.assertEqual(len(self.searches()), 5)

    def test_search_stops_at_an_error_on_a_middle_keyword(self):
        self.fake.search[("c", None)] = search_page(["v_c"])
        with self.assertLogs("finder", level="WARNING"):
            stats = self.run_finder(["a", "b", "c"], NOW)
        self.assertNotIn("c", self.searches())
        self.assertTrue(stats["quota_hit"])
        self.assertEqual(set(self.rows()), {"C_new", "C_hidden"})  # what "a" found is still stored

    def test_error_before_anything_was_collected_raises(self):
        self.fake.search[("b", None)] = ("error", 403, "accessNotConfigured")  # not a spent quota: stays loud
        with self.assertRaises(urllib.error.HTTPError):
            self.run_finder(["b", "a"], NOW)

    def test_quota_already_used_up_is_a_quiet_no_op(self):
        self.fake.search[("a", None)] = ("error", 429, "rateLimitExceeded")  # how the exhausted bucket answers
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW)
        self.assertEqual(stats, {"videos": 0, "long": 0, "big": 0, "anomalies": 0, "new": 0, "reported": 0,
                                 "quota_hit": True})
        self.assertEqual([r.levelname for r in logs.records], ["WARNING"])
        self.assertIn("quota", logs.output[0].lower())
        self.assertTrue(logs.output[0].isascii())
        self.assertEqual([ep for ep, _ in self.fake.calls], ["search"])  # nothing after the failed search
        self.assertFalse(self.db.exists())
        self.assertFalse(self.report.exists())

    def test_quota_no_op_leaves_yesterdays_report_alone(self):
        self.report.write_text("yesterday's report, NEW badges and all", encoding="utf-8")
        self.fake.search[("a", None)] = ("error", 429, "rateLimitExceeded")
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a"], NOW)
        self.assertEqual(self.report.read_text(encoding="utf-8"), "yesterday's report, NEW badges and all")
        self.assertFalse(self.db.exists())

    def test_quota_exceeded_403_on_the_first_search_is_also_a_no_op(self):
        with self.assertLogs("finder", level="WARNING"):
            stats = self.run_finder(["b"], NOW)  # "b" answers 403 quotaExceeded
        self.assertTrue(stats["quota_hit"])
        self.assertEqual(stats["videos"], 0)
        self.assertFalse(self.db.exists())

    def test_rate_limit_mid_run_keeps_collected_results(self):
        stats, text = self.run_with_search_error_on_b(http_error(429, "rateLimitExceeded"))
        self.assertIn("2 of 3", text)
        self.assertIn("rateLimitExceeded", text)
        self.assertTrue(text.isascii())
        self.assertTrue(stats["quota_hit"])  # an exhausted search bucket answers 429 rateLimitExceeded, not "quota"
        self.assertEqual(self.searches(), ["a", "a"])  # b raised, c never searched
        self.assertEqual(set(self.rows()), {"C_new", "C_hidden"})

    def test_other_http_errors_mid_run_are_not_quota(self):
        stats, text = self.run_with_search_error_on_b(http_error(500, "backendError"))
        self.assertIn("backendError", text)
        self.assertFalse(stats["quota_hit"])
        self.assertEqual(set(self.rows()), {"C_new", "C_hidden"})

    def test_network_error_mid_run_keeps_collected_results(self):
        stats, text = self.run_with_search_error_on_b(TimeoutError("timed out"))
        self.assertIn("2 of 3", text)
        self.assertIn("TimeoutError", text)
        self.assertFalse(stats["quota_hit"])
        self.assertEqual(set(self.rows()), {"C_new", "C_hidden"})

    def test_truncated_response_mid_run_keeps_collected_results(self):  # HTTPException, not an OSError
        stats, text = self.run_with_search_error_on_b(http.client.IncompleteRead(b"{"))
        self.assertIn("IncompleteRead", text)
        self.assertFalse(stats["quota_hit"])
        self.assertEqual(set(self.rows()), {"C_new", "C_hidden"})

    def test_channel_checks_stop_at_an_error_and_keep_confirmed_anomalies(self):
        self.fake.playlists[("UU_old", None)] = ("error", 503, "backendError")  # 2nd of the 3 big channels
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW)
        self.assertIn("channel checks stopped at 2 of 3 (backendError)", " ".join(logs.output))
        self.assertEqual((stats["big"], stats["anomalies"]), (3, 1))
        self.assertEqual(set(self.rows()), {"C_new"})  # the one confirmed before the error is stored
        self.assertIn("New Lofi Channel", self.report.read_text(encoding="utf-8"))
        playlists = [p["playlistId"] for ep, p in self.fake.calls if ep == "playlistItems"]
        self.assertEqual(playlists, ["UU_new", "UU_old"])  # the 3rd channel is never requested

    def test_malformed_api_items_never_abort_the_run(self):
        self.fake.search[("a", None)] = search_page(["v_new", "v_junk", "v_j2", "v_old", "v_hidden"])
        self.fake.videos["v_junk"] = {"id": "v_junk"}  # no snippet, no contentDetails
        self.fake.videos["v_j2"] = video("v_j2", "C_j2", "PT2H")
        self.fake.channels["C_j2"] = {"id": "C_j2", "snippet": {"title": "No stats"}}  # no statistics or contentDetails
        self.fake.playlists[("UU_new", None)]["items"].append({})  # a playlist item without contentDetails
        with self.assertLogs("finder", level="INFO"):
            stats = self.run_finder(["a"], NOW)
        self.assertEqual((stats["videos"], stats["long"], stats["big"], stats["anomalies"]), (5, 4, 3, 2))
        self.assertEqual(set(self.rows()), {"C_new", "C_hidden"})


class MainTest(unittest.TestCase):
    def test_failure_log_names_the_api_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text("YT_API_KEY=k\n", encoding="utf-8")
            (Path(tmp) / "keywords.txt").write_text("lofi\n", encoding="utf-8")
            with (mock.patch.object(finder, "BASE", Path(tmp)),
                  mock.patch.object(finder, "API_KEY", None),  # main() sets it; restored afterwards
                  mock.patch.object(finder, "api", side_effect=http_error(403, "accessNotConfigured")),
                  mock.patch.object(finder.logging, "basicConfig"),  # no handlers leak into other tests
                  mock.patch.object(finder.logging, "FileHandler"),  # and no log file is left open
                  self.assertLogs("finder", level="ERROR") as logs,
                  self.assertRaises(SystemExit) as raised):
                finder.main()
        self.assertEqual(raised.exception.code, 1)
        self.assertIn("accessNotConfigured", " ".join(logs.output))

    def test_quota_already_used_up_is_not_a_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text("YT_API_KEY=k\n", encoding="utf-8")
            (Path(tmp) / "keywords.txt").write_text("lofi\n", encoding="utf-8")
            with (mock.patch.object(finder, "BASE", Path(tmp)),
                  mock.patch.object(finder, "API_KEY", None),
                  mock.patch.object(finder, "api", side_effect=http_error(429, "rateLimitExceeded")),
                  mock.patch.object(finder.logging, "basicConfig"),
                  mock.patch.object(finder.logging, "FileHandler"),
                  self.assertLogs("finder", level="WARNING") as logs):
                finder.main()  # returns normally: exit code 0, so a scheduled re-run is harmless
            self.assertEqual([r.levelname for r in logs.records], ["WARNING"])  # no ERROR, no traceback
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), [".env", "keywords.txt"])  # nothing written


if __name__ == "__main__":
    unittest.main()
