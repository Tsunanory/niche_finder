import csv
import http.client
import io
import json
import sqlite3
import tempfile
import unittest
import urllib.error
import zipfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree as ET

import finder

NOW = datetime(2026, 10, 7, 3, 0, tzinfo=timezone.utc)
ANOMALY_COLUMNS = ["score", "channel", "channel_url", "subs", "subs_first", "videos", "first_video", "age_days",
                   "subs_per_day", "found_url", "found_title", "found_hours", "first_seen", "last_seen", "times_found"]
KEYWORD_COLUMNS = ["run_at", "keyword", "found", "blacklisted", "live_or_bad", "wrong_length", "qualified",
                   "channels", "anomalies", "cut"]
NO_OP_STATS = {"keywords": 0, "skipped_keywords": 0, "videos": 0, "qualified": 0, "big": 0, "anomalies": 0,
               "new": 0, "reported": 0, "quota_hit": True, "stale": False}
V1_SCHEMA = """CREATE TABLE anomalies (
  channel_id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  subs INTEGER,
  hidden INTEGER NOT NULL,
  video_count INTEGER NOT NULL,
  first_video_at TEXT NOT NULL,
  found_video_id TEXT NOT NULL,
  found_video_title TEXT NOT NULL,
  found_video_duration INTEGER NOT NULL,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  times_found INTEGER NOT NULL DEFAULT 1
)"""

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def read_xlsx(path):
    """Sheet names with their rows as Python values (the writer's output, read back with ElementTree)."""
    with zipfile.ZipFile(path) as z:
        book = ET.fromstring(z.read("xl/workbook.xml"))
        names = [s.get("name") for s in book.find("m:sheets", NS)]
        result = []
        for i, name in enumerate(names, 1):
            rows = []
            for row in ET.fromstring(z.read("xl/worksheets/sheet%d.xml" % i)).iter("{%s}row" % NS["m"]):
                cells = []
                for c in row:
                    col = ord(c.get("r")[0]) - 65
                    cells += [None] * (col - len(cells))
                    if c.get("t") == "inlineStr":
                        cells.append(c.find("m:is/m:t", NS).text or "")
                    elif c.get("t") == "str":
                        cells.append(c.find("m:v", NS).text)
                    else:
                        text = c.find("m:v", NS).text
                        cells.append(int(text) if float(text).is_integer() else float(text))
                rows.append(cells)
            result.append((name, rows))
        return result


def http_error(code, reason):
    body = json.dumps({"error": {"code": code, "errors": [{"reason": reason}]}}).encode()
    phrase = http.HTTPStatus(code).phrase  # as on the wire; the API reason lives only in the JSON body
    return urllib.error.HTTPError("https://example.invalid", code, phrase, {}, io.BytesIO(body))


def search_page(ids, next_token=None):
    resp = {"items": [{"id": {"kind": "youtube#video", "videoId": i}} for i in ids]}
    if next_token:
        resp["nextPageToken"] = next_token
    return resp


def video(vid, channel_id, duration, live="none", title=None, channel_title=None):
    item = {"id": vid, "contentDetails": {"duration": duration},
            "snippet": {"channelId": channel_id, "title": title or vid, "liveBroadcastContent": live}}
    if channel_title:
        item["snippet"]["channelTitle"] = channel_title
    return item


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


def ago(days):
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def classify(items, blacklist=()):
    with mock.patch.object(finder, "api", FakeAPI(videos={i["id"]: i for i in items})):
        return finder.classify_videos([i["id"] for i in items], list(blacklist))


def young_channels(*specs):
    """A FakeAPI where every (name, subs, video_count, age_days) is an anomaly found by the keyword "t"."""
    return FakeAPI(
        search={("t", None): search_page(["v_" + name for name, *_ in specs])},
        videos={"v_" + name: video("v_" + name, "C_" + name, "PT2H") for name, *_ in specs},
        channels={"C_" + name: channel("C_" + name, subs, "UU_" + name, video_count=count, title=name)
                  for name, subs, count, _ in specs},
        playlists={("UU_" + name, None): page([ago(age)]) for name, _, _, age in specs})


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
            path.write_bytes("﻿# comment\r\nlofi hip hop\r\n\r\n  sleep music  \r\n".encode("utf-8"))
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


class ClassifyTest(unittest.TestCase):
    def buckets(self, items, blacklist=()):
        return {vid: v["bucket"] for vid, v in classify(items, blacklist).items()}

    def test_duration_decides_between_qualified_and_wrong_length(self):
        items = [video("v_2h", "C", "PT2H"), video("v_30m", "C", "PT30M"), video("v_5h", "C", "PT5H"),
                 video("v_1h", "C", "PT1H"), video("v_4h", "C", "PT4H"),  # the window is 1-4 h, ends included
                 video("v_59m", "C", "PT59M59S"), video("v_4h1s", "C", "PT4H1S")]
        found = classify(items)
        self.assertEqual({vid: v["bucket"] for vid, v in found.items()},
                         {"v_2h": "qualified", "v_30m": "wrong_length", "v_5h": "wrong_length", "v_1h": "qualified",
                          "v_4h": "qualified", "v_59m": "wrong_length", "v_4h1s": "wrong_length"})
        self.assertEqual(found["v_30m"], {"channel_id": "C", "title": "v_30m", "duration": 1800,
                                          "bucket": "wrong_length"})

    def test_live_items_are_classified_without_reading_a_duration(self):
        live = video("v_live", "C", "PT2H", live="live")
        del live["contentDetails"]["duration"]
        upcoming = video("v_up", "C", "P0D", live="upcoming")
        del upcoming["contentDetails"]
        with self.assertNoLogs("finder", level="INFO"):  # classified, not skipped
            found = classify([live, upcoming])
        self.assertEqual({vid: v["bucket"] for vid, v in found.items()}, {"v_live": "live_or_bad", "v_up": "live_or_bad"})
        self.assertEqual(found["v_live"], {"channel_id": "C", "title": "v_live", "duration": 0, "bucket": "live_or_bad"})

    def test_blacklist_matches_title_or_channel_title_ignoring_case(self):
        cases = [(video("v_title", "C", "PT2H", title="Rain Sounds"), ["rain"]),
                 (video("v_channel", "C", "PT2H", channel_title="Lofi Girl"), ["lofi girl"]),
                 (video("v_ru", "C", "PT2H", title="Дождь за окном"), ["дождь"]),
                 (video("v_fold", "C", "PT2H", title="Straße Mix"), ["STRASSE"]),  # casefold on both sides
                 (video("v_term2", "C", "PT2H", title="Rain Sounds"), ["jazz", "RAIN"])]
        for item, blacklist in cases:
            found = classify([item], blacklist)
            self.assertEqual(found[item["id"]]["bucket"], "blacklisted", item["id"])
            self.assertEqual(found[item["id"]]["duration"], 0)
        self.assertEqual(self.buckets([video("v_ok", "C", "PT2H", title="Calm piano")], ["rain", "jazz cafe"]),
                         {"v_ok": "qualified"})

    def test_blacklist_wins_over_live_and_needs_no_duration(self):
        live = video("v_live", "C", "P0D", live="live", title="Rain live")
        no_duration = video("v_nodur", "C", "PT2H", title="Rain")
        del no_duration["contentDetails"]
        with self.assertNoLogs("finder", level="INFO"):
            self.assertEqual(self.buckets([live, no_duration], ["rain"]),
                             {"v_live": "blacklisted", "v_nodur": "blacklisted"})

    def test_an_empty_list_makes_no_api_call(self):
        with mock.patch.object(finder, "api") as fake:
            self.assertEqual(finder.classify_videos([], ["rain"]), {})
            self.assertEqual(finder.big_channels([]), [])
        fake.assert_not_called()

    def test_ids_go_out_in_chunks_of_50(self):
        items = [video("v%03d" % n, "C", "PT2H") for n in range(120)]
        fake = FakeAPI(videos={i["id"]: i for i in items})
        with mock.patch.object(finder, "api", fake):
            found = finder.classify_videos([i["id"] for i in items], [])
        self.assertEqual(len(found), 120)
        self.assertEqual([len(p["id"].split(",")) for _, p in fake.calls], [50, 50, 20])
        self.assertEqual({(ep, p["part"]) for ep, p in fake.calls}, {("videos", "contentDetails,snippet")})


class BigChannelsTest(unittest.TestCase):
    def test_candidates_have_1000_visible_subscribers_and_fewer_than_200_videos(self):
        hidden_with_count = channel("C_hidden_count", 5000, "UU6")
        hidden_with_count["statistics"]["hiddenSubscriberCount"] = True  # the flag counts, even if a number came along
        fake = FakeAPI(channels={c["id"]: c for c in [
            channel("C_999", 999, "UU1"), channel("C_1000", 1000, "UU2"),
            channel("C_hidden", None, "UU3", hidden=True), hidden_with_count,
            channel("C_199", 5000, "UU4", video_count=199), channel("C_200", 5000, "UU5", video_count=200)]})
        with mock.patch.object(finder, "api", fake):
            big = finder.big_channels(list(fake.channels))
        self.assertEqual([c["channel_id"] for c in big], ["C_1000", "C_199"])
        self.assertEqual(big[0], {"channel_id": "C_1000", "title": "C_1000", "subs": 1000, "video_count": 10,
                                  "uploads": "UU2"})  # no "hidden" key any more


class EnrichmentTest(unittest.TestCase):
    """Optional API fields can be missing in real responses; one odd item must not crash the day's run."""

    def test_videos_without_duration_are_skipped_and_logged(self):
        no_duration = video("v_nodur", "C_nodur", "PT2H")
        del no_duration["contentDetails"]["duration"]
        no_details = video("v_nodetails", "C_nodetails", "PT2H")
        del no_details["contentDetails"]
        with self.assertLogs("finder", level="INFO") as logs:
            found = classify([video("v_ok", "C_ok", "PT2H"), no_duration, no_details])
        self.assertEqual(list(found), ["v_ok"])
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
            self.assertEqual(classify(items), {})
        message = logs.records[0].getMessage()
        self.assertIn(",".join("m%02d" % n for n in range(10)), message)
        self.assertNotIn("m10", message)
        self.assertIn("12", message)

    def test_missing_live_flag_counts_as_not_live(self):
        item = video("v", "C", "PT2H")
        del item["snippet"]["liveBroadcastContent"]
        self.assertEqual(classify([item])["v"]["bucket"], "qualified")

    def test_channel_without_video_count_gets_zero(self):
        no_count = channel("C_nocount", 5000, "UU_nocount")
        del no_count["statistics"]["videoCount"]
        with mock.patch.object(finder, "api", FakeAPI(channels={"C_nocount": no_count})):
            big = finder.big_channels(["C_nocount"])
        self.assertEqual([c["video_count"] for c in big], [0])

    def test_response_without_items_key_gives_nothing(self):
        with mock.patch.object(finder, "api", lambda endpoint, **params: {"kind": "youtube#videoListResponse"}):
            self.assertEqual(finder.classify_videos(["v"], []), {})

    def test_videos_with_other_missing_or_null_fields_are_skipped(self):
        no_snippet = video("v_nosnippet", "C1", "PT2H")
        del no_snippet["snippet"]
        null_details = video("v_nulldetails", "C2", "PT2H")
        null_details["contentDetails"] = None
        null_snippet = video("v_nullsnippet", "C3", "PT2H")
        null_snippet["snippet"] = None  # a null parent raises TypeError (or AttributeError), not KeyError
        with self.assertLogs("finder", level="INFO") as logs:
            found = classify([video("v_ok", "C_ok", "PT2H"), no_snippet, null_details, null_snippet])
        self.assertEqual(list(found), ["v_ok"])
        self.assertIn("v_nosnippet,v_nulldetails,v_nullsnippet", logs.records[0].getMessage())

    def test_videos_without_channel_id_or_title_are_skipped_even_when_live(self):
        no_channel = video("v_nochannel", "C", "P0D", live="live")
        del no_channel["snippet"]["channelId"]
        no_title = video("v_notitle", "C", "PT2H")
        del no_title["snippet"]["title"]
        with self.assertLogs("finder", level="INFO") as logs:
            self.assertEqual(classify([no_channel, no_title], ["rain"]), {})
        self.assertIn("v_nochannel,v_notitle", logs.records[0].getMessage())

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


class ScoreTest(unittest.TestCase):
    def test_score_is_growth_speed_discounted_by_upload_volume(self):
        self.assertAlmostEqual(finder.score(20000, 30, 10), 210.82, places=2)
        self.assertEqual(finder.score(1000, 1, 1), 1000 / 7)  # a day-old channel counts as a week old
        self.assertEqual(finder.score(1000, 10, 100), 10.0)
        self.assertEqual(finder.score(1000, 10, 0), 100.0)  # a missing video count is 0: no division by zero


class CellTest(unittest.TestCase):
    def test_a_text_that_starts_a_formula_gets_a_leading_quote(self):
        for text in ('=HYPERLINK("x")', "+1", "-1", "@a", "\tx", "\rx"):
            self.assertEqual(finder.cell(text), "'" + text)
        self.assertEqual(finder.cell("Normal"), "Normal")
        self.assertEqual(finder.cell(""), "")
        self.assertEqual(finder.cell(12), "12")


class HoursSinceOkTest(unittest.TestCase):
    def test_a_missing_file_starts_the_clock_and_an_existing_one_is_measured(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(finder.hours_since_ok(folder, NOW), 0.0)
            self.assertEqual((folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp(NOW))
            self.assertEqual(finder.hours_since_ok(folder, NOW + timedelta(hours=5, minutes=30)), 5.5)  # file not rewritten


class RunCase(unittest.TestCase):
    """Base of the run() tests: a temp folder and a fake API with a few channels. Has no tests of its own."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = self.folder / "finder.db"
        patcher = mock.patch.object(finder.random, "shuffle", lambda seq: None)  # fixed keyword order
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fake = FakeAPI(
            search={
                ("a", None): search_page(["v_new", "v_short", "v_live", "v_old", "v_small", "v_hidden", "v_many",
                                          "v_young"], "n2"),
                ("a", "n2"): search_page(["v_new"]),
                ("b", None): ("error", 403, "quotaExceeded"),
            },
            videos={
                "v_new": video("v_new", "C_new", "PT2H", title='Rain, "Lofi" & Chill'),
                "v_short": video("v_short", "C_short", "PT40M50S"),
                "v_live": video("v_live", "C_live", "P0D", live="live"),
                "v_old": video("v_old", "C_old", "PT1H"),
                "v_small": video("v_small", "C_small", "PT1H30M"),
                "v_hidden": video("v_hidden", "C_hidden", "PT3H"),
                "v_many": video("v_many", "C_many", "PT2H"),
                "v_young": video("v_young", "C_young", "PT3H"),
            },
            channels={
                "C_new": channel("C_new", 2500, "UU_new", video_count=12, title="New Lofi Channel"),
                "C_old": channel("C_old", 50000, "UU_old"),
                "C_small": channel("C_small", 500, "UU_small"),
                "C_hidden": channel("C_hidden", None, "UU_hidden", hidden=True, title="Hidden Subs Channel"),
                "C_many": channel("C_many", 8000, "UU_many", video_count=200),
                "C_young": channel("C_young", 1800, "UU_young", video_count=30, title="Young Channel"),
            },
            playlists={  # no playlist for the channels that must never get this far
                ("UU_new", None): page(["2026-09-30T00:00:00Z", "2026-08-20T10:00:00Z"]),
                ("UU_old", None): page(["2026-10-06T00:00:00Z", "2025-01-01T00:00:00Z"]),
                ("UU_young", None): page(["2026-09-01T00:00:00Z"]),
            },
        )

    def run_finder(self, keywords, now, blacklist=()):
        with mock.patch.object(finder, "api", self.fake):
            return finder.run(list(keywords), list(blacklist), self.folder, now)

    def rows(self):
        con = sqlite3.connect(self.db)
        con.row_factory = sqlite3.Row
        try:
            return {r["channel_id"]: dict(r) for r in con.execute("SELECT * FROM anomalies")}
        finally:
            con.close()

    def table(self, name):
        with (self.folder / name).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    def searches(self):
        return [p["q"] for ep, p in self.fake.calls if ep == "search"]


class RunTest(RunCase):
    def test_finds_stores_and_tables_anomalies(self):
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a", "b"], NOW)

        self.assertIn("quota", " ".join(logs.output).lower())
        self.assertEqual(stats, {"keywords": 1, "skipped_keywords": 0, "videos": 8, "qualified": 6, "big": 3,
                                 "anomalies": 2, "new": 2, "reported": 2, "quota_hit": True, "stale": False})
        rows = self.rows()
        self.assertEqual(set(rows), {"C_new", "C_young"})  # not the old, small, hidden-subscriber or 200-video ones
        self.assertEqual(rows["C_new"]["subs"], 2500)
        self.assertEqual(rows["C_new"]["subs_first"], 2500)
        self.assertEqual(rows["C_new"]["video_count"], 12)
        self.assertEqual(rows["C_new"]["found_video_id"], "v_new")
        self.assertEqual(rows["C_new"]["found_video_duration"], 7200)
        self.assertEqual(rows["C_new"]["times_found"], 1)
        self.assertTrue(rows["C_new"]["first_video_at"].startswith("2026-08-20T10:00:00"))

        # short and live videos never reach channels.list; hidden, small and 200-video channels stop right after it
        requested = self.fake.ids_requested("channels")
        self.assertEqual(set(requested), {"C_new", "C_old", "C_small", "C_hidden", "C_many", "C_young"})
        playlists = {p["playlistId"] for ep, p in self.fake.calls if ep == "playlistItems"}
        self.assertEqual(playlists, {"UU_new", "UU_old", "UU_young"})

        # search parameters are exactly the spec's, the music category included
        first_search = next(p for ep, p in self.fake.calls if ep == "search")
        self.assertEqual(first_search["publishedAfter"], "2026-10-06T03:00:00Z")
        expected = {"part": "id", "type": "video", "videoDuration": "long", "order": "relevance",
                    "maxResults": "50", "q": "a", "videoCategoryId": "10"}
        for name, value in expected.items():
            self.assertEqual(str(first_search[name]), value, name)
        self.assertEqual(set(first_search), set(expected) | {"publishedAfter"})

        # "b" failed before it found anything, so only "a" has a funnel row
        self.assertEqual(self.table("keywords.csv"),
                         [dict(zip(KEYWORD_COLUMNS, ["2026-10-07 03:00", "a", "8", "0", "1", "1", "6", "3", "2", ""]))])

    def test_the_first_qualified_video_of_a_channel_is_the_one_kept(self):
        self.fake.search[("a", None)] = search_page(["v_new2", "v_new"])  # both are in C_new; v_new2 comes first
        self.fake.videos["v_new2"] = video("v_new2", "C_new", "PT3H", title="Second")
        self.run_finder(["a"], NOW)
        row = self.rows()["C_new"]
        self.assertEqual((row["found_video_id"], row["found_video_title"], row["found_video_duration"]),
                         ("v_new2", "Second", 10800))

    def test_a_run_writes_the_database_two_tables_and_last_ok_but_no_html_report(self):
        self.run_finder(["a"], NOW)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),
                         ["anomalies.csv", "finder.db", "keywords.csv", "last_ok.txt"])  # no report.html

    def test_rows_not_refreshed_for_30_days_are_deleted(self):
        self.run_finder(["a"], NOW)
        self.assertEqual(len(self.table("anomalies.csv")), 2)
        before = len(self.fake.calls)
        stats = self.run_finder(["nothing"], NOW + timedelta(days=31))
        self.assertEqual(self.rows(), {})
        self.assertEqual(self.table("anomalies.csv"), [])  # rewritten: only the header is left
        self.assertEqual(stats["reported"], 0)
        self.assertEqual([ep for ep, _ in self.fake.calls[before:]], ["search"])  # no empty enrichment calls

    def test_a_stored_channel_older_than_90_days_is_not_in_the_csv(self):
        self.run_finder(["a"], NOW)
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute("UPDATE anomalies SET first_video_at = '2026-07-01T00:00:00+00:00' WHERE channel_id = 'C_new'")
        stats = self.run_finder(["nothing"], NOW + timedelta(hours=1))  # 98 days after that first video
        self.assertEqual([r["channel"] for r in self.table("anomalies.csv")], ["Young Channel"])
        self.assertEqual(stats["reported"], 1)
        self.assertIn("C_new", self.rows())  # still stored, only left out of the table

    def test_a_v1_database_is_replaced_by_the_new_table(self):
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute(V1_SCHEMA)
            con.execute("INSERT INTO anomalies VALUES ('C_v1', 'Old Row', NULL, 1, 5, '2026-09-01T00:00:00+00:00', "
                        "'v', 't', 7200, ?, ?, 3)", (finder.stamp(NOW), finder.stamp(NOW)))
        self.run_finder(["a"], NOW)
        self.assertEqual(set(self.rows()), {"C_new", "C_young"})  # the v1 row is gone, not migrated
        self.assertEqual(self.rows()["C_new"]["subs_first"], 2500)
        with closing(sqlite3.connect(self.db)) as con:
            columns = [r[1] for r in con.execute("PRAGMA table_info(anomalies)")]
        self.assertIn("subs_first", columns)
        self.assertNotIn("hidden", columns)
        self.assertEqual([r["channel"] for r in self.table("anomalies.csv")], ["New Lofi Channel", "Young Channel"])

    def test_a_blacklisted_keyword_is_never_searched(self):
        stats = self.run_finder(["a", "Rain Sounds"], NOW, blacklist=["rain"])
        self.assertEqual(stats["skipped_keywords"], 1)
        self.assertEqual(stats["keywords"], 1)
        self.assertEqual(set(self.searches()), {"a"})  # no search call with the blacklisted q
        self.assertEqual([r["keyword"] for r in self.table("keywords.csv")], ["a"])

    def test_a_blacklist_term_matches_inside_a_phrase_ignoring_case(self):
        stats = self.run_finder(["a", "best JAZZ CAFE mix", "cafe jazz"], NOW, blacklist=["jazz cafe"])
        self.assertEqual(stats["skipped_keywords"], 1)
        self.assertEqual(set(self.searches()), {"a", "cafe jazz"})  # the same words in another order are fine

    def test_all_keywords_blacklisted_is_an_error(self):
        with self.assertLogs("finder", level="ERROR") as logs:
            stats = self.run_finder(["rain", "Rain Sounds"], NOW, blacklist=["rain"])
        self.assertEqual(stats, dict(NO_OP_STATS, skipped_keywords=2, quota_hit=False))
        self.assertEqual(len(logs.records), 1)
        self.assertTrue(logs.output[0].isascii())
        self.assertNotIn("rain", logs.output[0].lower())  # counts only, never the phrases
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_search_pages_are_capped_at_five(self):
        endless = search_page(["v_new"], "t")
        self.fake.search = {("a", None): endless, ("a", "t"): endless}
        self.run_finder(["a"], NOW)
        self.assertEqual(len(self.searches()), 5)

    def run_with_search_error_on_b(self, error):
        """Keywords a, b, c where searching b raises `error`. Returns (stats, log text)."""

        def flaky(endpoint, **params):
            if endpoint == "search" and params["q"] == "b":
                raise error
            return self.fake(endpoint, **params)

        with mock.patch.object(finder, "api", flaky), self.assertLogs("finder", level="WARNING") as logs:
            stats = finder.run(["a", "b", "c"], [], self.folder, NOW)
        return stats, " ".join(logs.output)

    def test_search_stops_at_an_error_on_a_middle_keyword(self):
        self.fake.search[("c", None)] = search_page(["v_c"])
        with self.assertLogs("finder", level="WARNING"):
            stats = self.run_finder(["a", "b", "c"], NOW)
        self.assertNotIn("c", self.searches())
        self.assertTrue(stats["quota_hit"])
        self.assertEqual(set(self.rows()), {"C_new", "C_young"})  # what "a" found is still stored
        self.assertEqual([r["keyword"] for r in self.table("keywords.csv")], ["a"])  # b found nothing, c never ran

    def test_a_keyword_cut_in_the_middle_is_marked_cut(self):
        self.fake.search[("d", None)] = search_page(["v_new", "v_old"], "d2")
        self.fake.search[("d", "d2")] = ("error", 429, "rateLimitExceeded")  # the second page fails
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a", "d", "c"], NOW)
        self.assertIn("2 of 3", " ".join(logs.output))
        self.assertTrue(stats["quota_hit"])
        self.assertEqual(stats["keywords"], 2)
        rows = {r["keyword"]: r for r in self.table("keywords.csv")}
        self.assertEqual(list(rows), ["a", "d"])  # c was never searched
        self.assertEqual((rows["a"]["cut"], rows["d"]["cut"]), ("", "cut"))
        self.assertEqual(rows["d"]["found"], "2")  # what the first page returned still counts

    def test_error_before_anything_was_collected_raises(self):
        self.fake.search[("b", None)] = ("error", 403, "accessNotConfigured")  # not a spent quota: stays loud
        with self.assertRaises(urllib.error.HTTPError):
            self.run_finder(["b", "a"], NOW)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_rate_limit_mid_run_keeps_collected_results(self):
        stats, text = self.run_with_search_error_on_b(http_error(429, "rateLimitExceeded"))
        self.assertIn("2 of 3", text)
        self.assertIn("rateLimitExceeded", text)
        self.assertTrue(text.isascii())
        self.assertTrue(stats["quota_hit"])  # an exhausted search bucket answers 429 rateLimitExceeded, not "quota"
        self.assertEqual(self.searches(), ["a", "a"])  # b raised, c never searched
        self.assertEqual(set(self.rows()), {"C_new", "C_young"})

    def test_other_http_errors_mid_run_are_not_quota(self):
        stats, text = self.run_with_search_error_on_b(http_error(500, "backendError"))
        self.assertIn("backendError", text)
        self.assertFalse(stats["quota_hit"])
        self.assertEqual(set(self.rows()), {"C_new", "C_young"})

    def test_network_error_mid_run_keeps_collected_results(self):
        stats, text = self.run_with_search_error_on_b(TimeoutError("timed out"))
        self.assertIn("2 of 3", text)
        self.assertIn("TimeoutError", text)
        self.assertFalse(stats["quota_hit"])
        self.assertEqual(set(self.rows()), {"C_new", "C_young"})

    def test_truncated_response_mid_run_keeps_collected_results(self):  # HTTPException, not an OSError
        stats, text = self.run_with_search_error_on_b(http.client.IncompleteRead(b"{"))
        self.assertIn("IncompleteRead", text)
        self.assertFalse(stats["quota_hit"])
        self.assertEqual(set(self.rows()), {"C_new", "C_young"})

    def test_channel_checks_stop_at_an_error_and_keep_confirmed_anomalies(self):
        self.fake.playlists[("UU_old", None)] = ("error", 503, "backendError")  # 2nd of the 3 big channels
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW)
        self.assertIn("channel checks stopped at 2 of 3 (backendError)", " ".join(logs.output))
        self.assertEqual((stats["big"], stats["anomalies"]), (3, 1))
        self.assertEqual(set(self.rows()), {"C_new"})  # the one confirmed before the error is stored
        self.assertEqual([r["channel"] for r in self.table("anomalies.csv")], ["New Lofi Channel"])
        playlists = [p["playlistId"] for ep, p in self.fake.calls if ep == "playlistItems"]
        self.assertEqual(playlists, ["UU_new", "UU_old"])  # the 3rd channel is never requested

    def test_malformed_api_items_never_abort_the_run(self):
        self.fake.search[("a", None)] = search_page(["v_new", "v_junk", "v_j2", "v_old", "v_young"])
        self.fake.videos["v_junk"] = {"id": "v_junk"}  # no snippet, no contentDetails
        self.fake.videos["v_j2"] = video("v_j2", "C_j2", "PT2H")
        self.fake.channels["C_j2"] = {"id": "C_j2", "snippet": {"title": "No stats"}}  # no statistics or contentDetails
        self.fake.playlists[("UU_new", None)]["items"].append({})  # a playlist item without contentDetails
        with self.assertLogs("finder", level="INFO"):
            stats = self.run_finder(["a"], NOW)
        self.assertEqual((stats["videos"], stats["qualified"], stats["big"], stats["anomalies"]), (5, 4, 3, 2))
        self.assertEqual(set(self.rows()), {"C_new", "C_young"})
        # the skipped video still counts as found, under live_or_bad
        row = self.table("keywords.csv")[0]
        self.assertEqual([row[k] for k in KEYWORD_COLUMNS[2:]], ["5", "0", "1", "0", "4", "3", "2", ""])


class TableTest(RunCase):
    def test_anomalies_csv_has_the_exact_columns_and_formats(self):
        self.fake.channels["C_new"] = channel("C_new", 2500, "UU_new", video_count=12, title="Новый канал")
        self.run_finder(["a"], NOW)
        raw = (self.folder / "anomalies.csv").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))  # the BOM makes Excel show Cyrillic
        self.assertEqual(raw.decode("utf-8-sig").splitlines()[0], ",".join(ANOMALY_COLUMNS))
        self.assertEqual(self.table("anomalies.csv")[0], {
            "score": "15.4", "channel": "Новый канал", "channel_url": "https://www.youtube.com/channel/C_new",
            "subs": "2500", "subs_first": "2500", "videos": "12", "first_video": "2026-08-20", "age_days": "47",
            "subs_per_day": "53.2", "found_url": "https://www.youtube.com/watch?v=v_new",
            "found_title": 'Rain, "Lofi" & Chill', "found_hours": "2:00",
            "first_seen": "2026-10-07 03:00", "last_seen": "2026-10-07 03:00", "times_found": "1"})

    def test_found_hours_shows_hours_and_minutes(self):
        self.fake.videos["v_new"] = video("v_new", "C_new", "PT3H5M25S", title="Long")
        self.run_finder(["a"], NOW)
        self.assertEqual(self.table("anomalies.csv")[0]["found_hours"], "3:05")

    def test_rows_are_sorted_by_score_not_by_subscribers(self):
        # found in the opposite of their final order; subscribers alone would put P first
        self.fake = young_channels(("P", 3000, 10, 60), ("R", 1500, 10, 8), ("Q", 2000, 10, 10))
        self.run_finder(["t"], NOW)
        shown = self.table("anomalies.csv")
        self.assertEqual([r["channel"] for r in shown], ["Q", "R", "P"])  # 63.2, 59.3, 15.8
        for r in shown:
            self.assertEqual(r["score"], "%.1f" % finder.score(int(r["subs"]), int(r["age_days"]), int(r["videos"])))
        self.assertEqual([r["score"] for r in shown], ["63.2", "59.3", "15.8"])

    def test_a_channel_from_today_is_one_day_old(self):
        self.fake = young_channels(("Today", 1400, 2, 0))
        self.run_finder(["t"], NOW)
        row = self.table("anomalies.csv")[0]
        self.assertEqual((row["age_days"], row["subs_per_day"], row["score"]), ("1", "1400.0", "141.4"))  # 1400 / 7 / sqrt(2)

    def test_a_channel_with_many_videos_ranks_below_an_equal_one_with_few(self):
        self.fake = young_channels(("Busy", 1200, 100, 20), ("Calm", 1200, 4, 20))  # Busy is found first
        self.run_finder(["t"], NOW)
        self.assertEqual([(r["channel"], r["score"]) for r in self.table("anomalies.csv")],
                         [("Calm", "30.0"), ("Busy", "6.0")])

    def test_equal_scores_rank_by_subscribers(self):
        self.fake = young_channels(("Small", 1000, 1, 10), ("Big", 2000, 4, 10))  # both score exactly 100.0
        self.run_finder(["t"], NOW)
        self.assertEqual([(r["channel"], r["score"]) for r in self.table("anomalies.csv")],
                         [("Big", "100.0"), ("Small", "100.0")])

    def test_a_later_run_updates_subs_but_keeps_subs_first_and_first_seen(self):
        self.run_finder(["a"], NOW)
        self.assertEqual(self.rows()["C_new"]["subs"], 2500)
        self.fake.channels["C_new"] = channel("C_new", 3100, "UU_new", video_count=12, title="New Lofi Channel")
        self.fake.search[("a", "n2")] = search_page(["v_new", "v_fresh"])  # and a channel that only turns up now
        self.fake.videos["v_fresh"] = video("v_fresh", "C_fresh", "PT2H")
        self.fake.channels["C_fresh"] = channel("C_fresh", 4000, "UU_fresh", title="Fresh Channel")
        self.fake.playlists[("UU_fresh", None)] = page(["2026-10-05T00:00:00Z"])
        later = NOW + timedelta(days=1)
        stats = self.run_finder(["a"], later)

        row = self.rows()["C_new"]
        self.assertEqual((row["subs"], row["subs_first"], row["times_found"]), (3100, 2500, 2))
        self.assertEqual((row["first_seen"], row["last_seen"]), (finder.stamp(NOW), finder.stamp(later)))
        self.assertEqual((stats["anomalies"], stats["new"], stats["reported"]), (3, 1, 3))
        self.assertFalse(stats["quota_hit"])
        shown = {r["channel"]: r for r in self.table("anomalies.csv")}  # rewritten: three rows, not five
        self.assertEqual(len(shown), 3)
        self.assertEqual((shown["New Lofi Channel"]["subs"], shown["New Lofi Channel"]["subs_first"]), ("3100", "2500"))
        self.assertEqual((shown["New Lofi Channel"]["times_found"], shown["Fresh Channel"]["times_found"]), ("2", "1"))
        self.assertEqual(shown["New Lofi Channel"]["first_seen"], "2026-10-07 03:00")
        self.assertEqual(shown["New Lofi Channel"]["last_seen"], "2026-10-08 03:00")

    def test_text_cells_cannot_start_a_formula(self):
        self.fake.channels["C_new"] = channel("C_new", 2500, "UU_new", video_count=12, title='=HYPERLINK("x")')
        self.fake.videos["v_new"]["snippet"]["title"] = "@evil"
        self.fake.search[("-lofi", None)] = search_page(["v_new"])
        self.run_finder(["-lofi"], NOW)
        shown = self.table("anomalies.csv")[0]
        self.assertEqual(shown["channel"], '\'=HYPERLINK("x")')
        self.assertEqual(shown["found_title"], "'@evil")
        self.assertEqual(self.table("keywords.csv")[0]["keyword"], "'-lofi")
        self.assertEqual(self.rows()["C_new"]["title"], '=HYPERLINK("x")')  # the database keeps the real title


class FunnelTest(RunCase):
    BLACKLIST = ["rain", "lofi girl"]

    def setUp(self):
        super().setUp()
        self.fake = FakeAPI(
            search={
                ("x", None): search_page(["v_ok", "v_old", "v_rain", "v_live", "v_short", "v_gone", "v_small"]),
                ("y", None): search_page(["v_ok", "v_long", "v_girl", "v_many", "v_hidden"]),
            },
            videos={  # v_gone is missing: the API did not return it (deleted or private)
                "v_ok": video("v_ok", "C_ok", "PT2H"),
                "v_old": video("v_old", "C_old", "PT1H"),
                "v_rain": video("v_rain", "C_rain", "PT2H", title="Rain Sounds 2 Hours"),
                "v_live": video("v_live", "C_live", "P0D", live="upcoming"),
                "v_short": video("v_short", "C_short", "PT30M"),
                "v_small": video("v_small", "C_small", "PT3H"),
                "v_long": video("v_long", "C_long", "PT5H"),
                "v_girl": video("v_girl", "C_girl", "PT2H", channel_title="Lofi Girl"),
                "v_many": video("v_many", "C_many", "PT2H"),
                "v_hidden": video("v_hidden", "C_hidden", "PT2H"),
            },
            channels={
                "C_ok": channel("C_ok", 3000, "UU_ok"),
                "C_old": channel("C_old", 9000, "UU_old"),
                "C_small": channel("C_small", 100, "UU_small"),
                "C_many": channel("C_many", 9000, "UU_many", video_count=500),
                "C_hidden": channel("C_hidden", None, "UU_hidden", hidden=True),
            },
            playlists={
                ("UU_ok", None): page(["2026-09-20T00:00:00Z"]),
                ("UU_old", None): page(["2026-10-01T00:00:00Z", "2025-05-05T00:00:00Z"]),
            },
        )

    def test_every_keyword_gets_a_row_that_adds_up(self):
        stats = self.run_finder(["x", "y"], NOW, blacklist=self.BLACKLIST)
        # x: ok+old+small qualify, rain is blacklisted, live and gone are live_or_bad, short is wrong_length
        # y: ok (also found by x) + many + hidden qualify, girl is blacklisted, long is wrong_length
        self.assertEqual(self.table("keywords.csv"), [
            dict(zip(KEYWORD_COLUMNS, ["2026-10-07 03:00", "x", "7", "1", "2", "1", "3", "2", "1", ""])),
            dict(zip(KEYWORD_COLUMNS, ["2026-10-07 03:00", "y", "5", "1", "0", "1", "3", "1", "1", ""]))])
        for row in self.table("keywords.csv"):
            self.assertEqual(int(row["found"]), sum(int(row[b]) for b in KEYWORD_COLUMNS[3:7]))
        self.assertEqual(stats, {"keywords": 2, "skipped_keywords": 0, "videos": 11, "qualified": 5, "big": 2,
                                 "anomalies": 1, "new": 1, "reported": 1, "quota_hit": False, "stale": False})
        self.assertEqual([r["channel"] for r in self.table("anomalies.csv")], ["C_ok"])

    def test_blacklisted_videos_take_no_further_part(self):
        self.run_finder(["x", "y"], NOW, blacklist=self.BLACKLIST)
        requested = self.fake.ids_requested("channels")
        self.assertEqual(sorted(requested), ["C_hidden", "C_many", "C_ok", "C_old", "C_small"])
        for gone in ("C_rain", "C_girl", "C_live", "C_short", "C_long"):
            self.assertNotIn(gone, requested)
        videos = self.fake.ids_requested("videos")
        self.assertEqual(len(videos), len(set(videos)))  # v_ok is found twice but looked up once

    def test_the_header_and_the_byte_order_mark_are_written_once(self):
        self.run_finder(["x", "nothing"], NOW, blacklist=self.BLACKLIST)
        self.run_finder(["x", "nothing"], NOW + timedelta(days=1), blacklist=self.BLACKLIST)
        raw = (self.folder / "keywords.csv").read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(raw.count(b"\xef\xbb\xbf"), 1)
        lines = raw.decode("utf-8-sig").splitlines()
        self.assertEqual(lines[0], ",".join(KEYWORD_COLUMNS))
        self.assertEqual(sum(line.startswith("run_at,") for line in lines), 1)
        rows = self.table("keywords.csv")
        self.assertEqual([(r["run_at"], r["keyword"]) for r in rows],
                         [("2026-10-07 03:00", "x"), ("2026-10-07 03:00", "nothing"),
                          ("2026-10-08 03:00", "x"), ("2026-10-08 03:00", "nothing")])
        self.assertEqual(rows[1]["found"], "0")  # a phrase that found nothing still gets its row


class NoOpTest(RunCase):
    """A spent quota before anything was collected is a quiet no-op: nothing is written but last_ok.txt."""

    def setUp(self):
        super().setUp()
        self.fake.search[("a", None)] = ("error", 429, "rateLimitExceeded")  # how the exhausted bucket answers

    def no_op(self, now=NOW):
        with self.assertLogs("finder", level="WARNING") as logs:
            return self.run_finder(["a"], now), logs

    def test_quota_already_used_up_is_a_quiet_no_op(self):
        stats, logs = self.no_op()
        self.assertEqual(stats, NO_OP_STATS)
        self.assertEqual([r.levelname for r in logs.records], ["WARNING"])
        self.assertIn("quota", logs.output[0].lower())
        self.assertTrue(logs.output[0].isascii())
        self.assertEqual([ep for ep, _ in self.fake.calls], ["search"])  # nothing after the failed search
        self.assertEqual([p.name for p in self.folder.iterdir()], ["last_ok.txt"])  # no finder.db, no CSV
        self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp(NOW))  # clock started

    def test_no_op_leaves_yesterdays_tables_alone(self):
        for name in ("anomalies.csv", "keywords.csv"):
            (self.folder / name).write_text("yesterday's " + name, encoding="utf-8")
        self.no_op()
        for name in ("anomalies.csv", "keywords.csv"):
            self.assertEqual((self.folder / name).read_text(encoding="utf-8"), "yesterday's " + name)
        self.assertFalse(self.db.exists())

    def test_quota_exceeded_403_on_the_first_search_is_also_a_no_op(self):
        with self.assertLogs("finder", level="WARNING"):
            stats = self.run_finder(["b"], NOW)  # "b" answers 403 quotaExceeded
        self.assertTrue(stats["quota_hit"])
        self.assertEqual(stats["videos"], 0)
        self.assertFalse(self.db.exists())

    def test_quota_after_keywords_that_found_nothing_is_still_a_no_op(self):
        with self.assertLogs("finder", level="WARNING"):
            stats = self.run_finder(["nothing", "b"], NOW)  # "nothing" finds no videos, then "b" meets the spent quota
        self.assertEqual(stats, NO_OP_STATS)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["last_ok.txt"])

    def test_stale_after_more_than_30_hours_without_a_successful_run(self):
        for hours, stale in ((31, True), (30, False), (29, False)):
            with self.subTest(hours=hours):
                old = finder.stamp(NOW - timedelta(hours=hours))
                (self.folder / "last_ok.txt").write_text(old, encoding="utf-8")
                stats, _ = self.no_op()
                self.assertEqual(stats, dict(NO_OP_STATS, stale=stale))
                self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), old)  # a no-op is no success

    def test_a_successful_run_writes_last_ok(self):
        self.fake.search[("a", None)] = search_page(["v_new"])  # this time the search works
        (self.folder / "last_ok.txt").write_text(finder.stamp(NOW - timedelta(hours=40)), encoding="utf-8")
        stats = self.run_finder(["a"], NOW)
        self.assertFalse(stats["stale"])
        self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp(NOW))


class MainTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        (self.tmp / ".env").write_text("YT_API_KEY=k\n", encoding="utf-8")
        (self.tmp / "keywords.txt").write_text("lofi\n", encoding="utf-8")
        for patcher in (mock.patch.object(finder, "BASE", self.tmp),
                        mock.patch.object(finder, "API_KEY", None),  # main() sets it; restored afterwards
                        mock.patch.object(finder.logging, "basicConfig"),  # no handlers leak into other tests
                        mock.patch.object(finder.logging, "FileHandler")):  # and no log file is left open
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_failure_log_names_the_api_reason(self):
        with (mock.patch.object(finder, "api", side_effect=http_error(403, "accessNotConfigured")),
              self.assertLogs("finder", level="ERROR") as logs,
              self.assertRaises(SystemExit) as raised):
            finder.main()
        self.assertEqual(raised.exception.code, 1)
        self.assertIn("accessNotConfigured", " ".join(logs.output))

    def test_quota_already_used_up_is_not_a_failure(self):
        with (mock.patch.object(finder, "api", side_effect=http_error(429, "rateLimitExceeded")),
              self.assertLogs("finder", level="WARNING") as logs):
            finder.main()  # returns normally: exit code 0, so a scheduled re-run is harmless
        self.assertEqual([r.levelname for r in logs.records], ["WARNING"])  # no ERROR, no traceback
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), [".env", "keywords.txt", "last_ok.txt"])

    def test_a_stale_no_op_is_a_failure(self):
        old = datetime.now(timezone.utc) - timedelta(hours=31)
        (self.tmp / "last_ok.txt").write_text(finder.stamp(old), encoding="utf-8")
        with (mock.patch.object(finder, "api", side_effect=http_error(429, "rateLimitExceeded")),
              self.assertLogs("finder", level="WARNING") as logs,
              self.assertRaises(SystemExit) as raised):
            finder.main()
        self.assertEqual(raised.exception.code, 1)
        errors = [r.getMessage() for r in logs.records if r.levelname == "ERROR"]
        self.assertEqual(len(errors), 1)
        self.assertIn("no successful run", errors[0])
        self.assertTrue(errors[0].isascii())

    def test_all_keywords_blacklisted_is_a_failure(self):
        (self.tmp / "blacklist.txt").write_text("# terms\nLOFI\n", encoding="utf-8")
        with (mock.patch.object(finder, "api") as api,
              self.assertLogs("finder", level="ERROR") as logs,
              self.assertRaises(SystemExit) as raised):
            finder.main()
        self.assertEqual(raised.exception.code, 1)
        api.assert_not_called()
        self.assertEqual(len(logs.records), 1)  # run()'s own line, not the "run failed" traceback of main()
        self.assertNotIn("run failed", logs.output[0])

    def test_the_blacklist_file_is_optional(self):
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "run", return_value=stats) as run, self.assertLogs("finder", level="INFO") as logs:
            finder.main()  # there is no blacklist.txt in the folder
        self.assertEqual(run.call_args.args[:3], (["lofi"], [], self.tmp))
        self.assertIsInstance(run.call_args.args[3], datetime)
        self.assertEqual([r.getMessage() for r in logs.records if r.levelname == "INFO"][0][:15], "done: keywords=")

    def test_the_blacklist_file_is_passed_to_run(self):
        (self.tmp / "blacklist.txt").write_text("﻿# terms\nRain\n\n  jazz cafe  \n", encoding="utf-8")
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "run", return_value=stats) as run:
            finder.main()
        self.assertEqual(run.call_args.args[1], ["Rain", "jazz cafe"])


class XlsxTest(unittest.TestCase):
    SHEETS = [("Фразы", [10, 20], [["Фраза", "Найдено"], ["relax", 250]]),
              ("2026-10-07 12.00", [9, 45, 13],
               [["Score", "Ссылка на канал", "Подписчики"], [512.3, "https://www.youtube.com/@x", 5123], [12, None, 1200]])]

    def parts(self, path):
        with zipfile.ZipFile(path) as z:
            return {n: ET.fromstring(z.read(n)) for n in z.namelist()}

    def test_round_trip_keeps_names_order_and_typed_cells(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.xlsx"
            finder.write_xlsx(path, self.SHEETS)
            self.assertEqual(read_xlsx(path), [
                ("Фразы", [["Фраза", "Найдено"], ["relax", 250]]),
                ("2026-10-07 12.00", [["Score", "Ссылка на канал", "Подписчики"],
                                      [512.3, "https://www.youtube.com/@x", 5123], [12, None, 1200]])])

    def test_every_part_is_well_formed_and_the_package_is_complete(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.xlsx"
            finder.write_xlsx(path, self.SHEETS)
            parts = self.parts(path)  # ET.fromstring raises on malformed XML
        ct = "{http://schemas.openxmlformats.org/package/2006/content-types}Override"
        self.assertEqual({o.get("PartName") for o in parts["[Content_Types].xml"].iter(ct)},
                         {"/xl/workbook.xml", "/xl/worksheets/sheet1.xml", "/xl/worksheets/sheet2.xml"})
        rel = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"
        self.assertEqual([r.get("Target") for r in parts["xl/_rels/workbook.xml.rels"].iter(rel)],
                         ["worksheets/sheet1.xml", "worksheets/sheet2.xml"])
        self.assertEqual([r.get("Target") for r in parts["_rels/.rels"].iter(rel)], ["xl/workbook.xml"])

    def test_active_sheet_frozen_header_and_widths(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.xlsx"
            finder.write_xlsx(path, self.SHEETS, active=1)
            parts = self.parts(path)
        self.assertEqual(parts["xl/workbook.xml"].find("m:bookViews/m:workbookView", NS).get("activeTab"), "1")
        sheets = [parts["xl/worksheets/sheet%d.xml" % i] for i in (1, 2)]
        self.assertEqual([s.find("m:sheetViews/m:sheetView", NS).get("tabSelected") for s in sheets], [None, "1"])
        self.assertEqual([s.find("m:sheetViews/m:sheetView/m:pane", NS).get("ySplit") for s in sheets], ["1", "1"])
        self.assertEqual([[c.get("width") for c in s.iter("{%s}col" % NS["m"])] for s in sheets],
                         [["10", "20"], ["9", "45", "13"]])

    def test_a_link_cell_is_a_hyperlink_formula_with_the_url_cached(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.xlsx"
            finder.write_xlsx(path, self.SHEETS)
            cell = self.parts(path)["xl/worksheets/sheet2.xml"].find(".//m:c[@r='B2']", NS)
        self.assertEqual(cell.get("t"), "str")
        self.assertEqual(cell.find("m:f", NS).text, 'HYPERLINK("https://www.youtube.com/@x")')
        self.assertEqual(cell.find("m:v", NS).text, "https://www.youtube.com/@x")

    def test_text_is_escaped_and_control_characters_and_lone_surrogates_are_removed(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.xlsx"
            finder.write_xlsx(path, [('a <b> & "c" \x07\x0b end ', [10], [["h"], [" pad "]])])
            self.assertEqual(read_xlsx(path), [('a <b> & "c"  end ', [["h"], [" pad "]])])
            finder.write_xlsx(path, [("x\ud800y", [10], [["h"]])])
            self.assertEqual(read_xlsx(path), [("xy", [["h"]])])

    def test_writing_twice_replaces_the_file_and_leaves_no_tmp(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.xlsx"
            finder.write_xlsx(path, [("one", [10], [["h"]])])
            finder.write_xlsx(path, [("two", [10], [["h"]])])
            self.assertEqual(read_xlsx(path), [("two", [["h"]])])
            self.assertEqual([p.name for p in Path(d).iterdir()], ["a.xlsx"])

    def test_a_locked_file_raises_and_stays_unchanged_with_no_tmp(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "a.xlsx"
            finder.write_xlsx(path, [("old", [10], [["h"]])])
            with mock.patch("finder.os.replace", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    finder.write_xlsx(path, [("new", [10], [["h"]])])
            self.assertEqual(read_xlsx(path), [("old", [["h"]])])
            self.assertEqual([p.name for p in Path(d).iterdir()], ["a.xlsx"])


if __name__ == "__main__":
    unittest.main()
