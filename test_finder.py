import http.client
import io
import json
import logging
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

finder.SEARCH_PAUSE = 0  # the 30-second pause between searches is for the real API

REPO = Path(__file__).resolve().parent  # the shipped blacklist.txt and tags_ta.txt live here (read only)
NOW = datetime(2026, 10, 7, 3, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(days=1)
PHRASE_HEADER = ["Дата поиска", "Фраза", "Найдено видео", "Чёрный список ключевиков", "Чёрный список ЦА",
                 "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий", "Прервано"]
PHRASE_WIDTHS = [17, 25, 15, 25, 19, 21, 17, 10, 10, 10, 10]
RUN_HEADER = ["Score", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Просмотры топ-видео", "Название топ-видео",
              "Дата топ-видео"]
NO_OP_STATS = {"keywords": 0, "skipped_keywords": 0, "videos": 0, "qualified": 0, "channels": 0, "anomalies": 0,
               "new": 0, "quota_hit": True, "stale": False, "table": False, "recent": False}
QUOTA_INFO = "Ничего делать не нужно: квота поиска на сегодня уже израсходована (%s), новых данных нет"
RECENT_INFO = "Ничего делать не нужно: полный поиск уже был %.1f ч назад, следующий не раньше чем через %d ч после него"
SEARCH_STOPPED = "Ничего делать не нужно: поиск остановлен на фразе %d из %d (%s), продолжаю с найденным: видео %d"
CHECKS_STOPPED = "Ничего делать не нужно: проверка каналов остановлена на %d из %d (%s), проверенные сохранены"
LOCKED = "Закройте аномалии.xlsx в Excel: таблица открыта и не обновилась; данные сохранены, следующий запуск её перепишет"
ALL_DROPPED = "Исправьте keywords.txt, blacklist.txt или tags_ta.txt: все фразы (%d) попали в чёрные списки"
COUNTER_INFO = ("Расход этого запуска: поисковых запросов %d (лимит 100 в сутки на весь проект), "
                "остальных запросов %d (лимит 10000 единиц в сутки)")
STALE_ERROR = "Проверьте интернет, ключ API и finder.log: успешного запуска не было больше 30 часов"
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
V2_SCHEMA = """CREATE TABLE anomalies (
  channel_id TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  subs INTEGER NOT NULL,
  subs_first INTEGER NOT NULL,
  video_count INTEGER NOT NULL,
  first_video_at TEXT NOT NULL,
  found_video_id TEXT NOT NULL,
  found_video_title TEXT NOT NULL,
  found_video_duration INTEGER NOT NULL,
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL,
  times_found INTEGER NOT NULL DEFAULT 1
)"""
OLD_TABLES = [(V1_SCHEMA, "INSERT INTO anomalies VALUES ('C_old_row', 'Old Row', NULL, 1, 5, '2026-09-01T00:00:00+00:00', "
                          "'v', 't', 7200, '2026-10-06T03:00:00+00:00', '2026-10-06T03:00:00+00:00', 3)"),
              (V2_SCHEMA, "INSERT INTO anomalies VALUES ('C_old_row', 'Old Row', 5000, 4000, 5, "
                          "'2026-09-01T00:00:00+00:00', 'v', 't', 7200, '2026-10-06T03:00:00+00:00', "
                          "'2026-10-06T03:00:00+00:00', 3)")]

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
                        cells.append(int(float(text)) if float(text).is_integer() else float(text))  # a score of 50 is written 50.0
                rows.append(cells)
            result.append((name, rows))
        return result


def layout(path):
    """The workbook's active tab and each sheet's column widths."""
    with zipfile.ZipFile(path) as z:
        book = ET.fromstring(z.read("xl/workbook.xml"))
        count = len(book.find("m:sheets", NS))
        sheets = [ET.fromstring(z.read("xl/worksheets/sheet%d.xml" % i)) for i in range(1, count + 1)]
    return (book.find("m:bookViews/m:workbookView", NS).get("activeTab"),
            [[float(c.get("width")) for c in s.iter("{%s}col" % NS["m"])] for s in sheets])


def padded(row, n=7):
    """A row read back from the workbook, with its empty trailing cells (not written) as None."""
    return row + [None] * (n - len(row))


def url(cid):
    return "https://www.youtube.com/channel/" + cid


def http_error(code, reason):
    body = json.dumps({"error": {"code": code, "errors": [{"reason": reason}]}}).encode()
    phrase = http.HTTPStatus(code).phrase  # as on the wire; the API reason lives only in the JSON body
    return urllib.error.HTTPError("https://example.invalid", code, phrase, {}, io.BytesIO(body))


def search_page(ids, next_token=None):
    resp = {"items": [{"id": {"kind": "youtube#video", "videoId": i}} for i in ids]}
    if next_token:
        resp["nextPageToken"] = next_token
    return resp


def video(vid, channel_id, duration, live="none", title=None, channel_title=None, views=0,
          published="2026-10-06T12:00:00Z", tags=None, language=None, audio_language=None):
    item = {"id": vid, "contentDetails": {"duration": duration}, "statistics": {"viewCount": str(views)},
            "snippet": {"channelId": channel_id, "title": title or vid, "liveBroadcastContent": live,
                        "publishedAt": published}}
    if channel_title:
        item["snippet"]["channelTitle"] = channel_title
    if tags is not None:
        item["snippet"]["tags"] = tags
    if language:
        item["snippet"]["defaultLanguage"] = language
    if audio_language:
        item["snippet"]["defaultAudioLanguage"] = audio_language
    return item


def channel(cid, subs, uploads, video_count=10, hidden=False, title=None, custom_url=None, country=None,
            language=None, created=None):
    """A channels.list item; `created` is its creation date, 10 days before NOW unless given."""
    stats = {"hiddenSubscriberCount": hidden, "videoCount": str(video_count)}
    if not hidden:
        stats["subscriberCount"] = str(subs)
    item = {"id": cid, "snippet": {"title": title or cid, "publishedAt": created or ago(10)}, "statistics": stats,
            "contentDetails": {"relatedPlaylists": {"uploads": uploads}}}
    if custom_url is not None:
        item["snippet"]["customUrl"] = custom_url
    if country is not None:
        item["snippet"]["country"] = country
    if language is not None:
        item["snippet"]["defaultLanguage"] = language
    return item


def page(dates, next_token=None, ids=None):
    """A playlistItems response: one upload per date (None = no usable date), with the given video ids."""
    items = []
    for i, d in enumerate(dates):
        details = {"videoId": ids[i] if ids else "x%d" % i}
        if d:
            details["videoPublishedAt"] = d
        items.append({"contentDetails": details})
    resp = {"items": items}
    if next_token:
        resp["nextPageToken"] = next_token
    return resp


def ago(days):
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def ta_list(*lines):
    """A black list of TA as parse_ta makes it from the rule lines behind the tags of tags_ta.txt."""
    return finder.parse_ta(list(lines))


def classify(items, blacklist=(), ta=None):
    with mock.patch.object(finder, "api", FakeAPI(videos={i["id"]: i for i in items})):
        return finder.classify_videos([i["id"] for i in items], list(blacklist), ta)


def top(items):
    with mock.patch.object(finder, "api", FakeAPI(videos={i["id"]: i for i in items})):
        return finder.top_video([i["id"] for i in items])


def young_channels(*specs):
    """A FakeAPI where every (name, subs, video_count, age_days) is an anomaly found by the keyword "t".

    Each channel has one upload, the found 2-hour video itself (0 views).
    """
    return FakeAPI(
        search={("t", None): search_page(["v_" + name for name, *_ in specs])},
        videos={"v_" + name: video("v_" + name, "C_" + name, "PT2H") for name, *_ in specs},
        channels={"C_" + name: channel("C_" + name, subs, "UU_" + name, video_count=count, title=name, created=ago(age))
                  for name, subs, count, age in specs},
        playlists={("UU_" + name, None): page([ago(age)], ids=["v_" + name]) for name, _, _, age in specs})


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

    def ids_requested(self, endpoint, part=None):
        ids = []
        for ep, params in self.calls:
            if ep == endpoint and part in (None, params.get("part")):
                ids += params["id"].split(",")
        return ids

    def playlists_requested(self):
        return [p["playlistId"] for ep, p in self.calls if ep == "playlistItems"]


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
    def setUp(self):
        finder.CALLS.clear()  # module state: it must not leak into or out of a test
        self.addCleanup(finder.CALLS.clear)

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

    def test_every_whole_answer_is_counted_per_endpoint(self):
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: io.BytesIO(b"{}")), \
                mock.patch.object(finder, "API_KEY", "k"):
            for endpoint in ("search", "videos", "videos", "channels", "videos"):
                finder.api(endpoint, id="x")
        self.assertEqual(finder.CALLS, {"search": 1, "videos": 3, "channels": 1})

    def test_a_refused_or_cut_answer_is_not_counted(self):
        class Cut(io.BytesIO):
            def read(self, *args):
                raise http.client.IncompleteRead(b"{")  # the connection dropped in the middle of the body

        attempts = [(mock.Mock(side_effect=http_error(429, "rateLimitExceeded")), urllib.error.HTTPError),
                    (mock.Mock(return_value=Cut(b"{")), http.client.IncompleteRead),
                    (mock.Mock(return_value=io.BytesIO(b'{"items": [')), ValueError)]  # not whole JSON
        for urlopen, error in attempts:
            with self.subTest(error=error.__name__), mock.patch.object(finder.urllib.request, "urlopen", urlopen), \
                    mock.patch.object(finder, "API_KEY", "k"), self.assertRaises(error):
                finder.api("search", q="x")
        self.assertEqual(finder.CALLS, {})


class ErrorReasonTest(unittest.TestCase):
    def test_reason_for_any_exception(self):
        unreadable = urllib.error.HTTPError("https://example.invalid", 502, "Bad Gateway", {}, io.BytesIO(b"<html>"))
        cases = [(http_error(403, "quotaExceeded"), "quotaExceeded"),  # the API reason from the JSON body
                 (unreadable, "502"),                                   # no usable body: the status code
                 (TimeoutError("timed out"), "TimeoutError"),           # not an HTTPError: the class name
                 (http.client.IncompleteRead(b""), "IncompleteRead")]
        for err, reason in cases:
            self.assertEqual(finder.error_reason(err), reason)

    def test_a_refusal_names_its_limit(self):  # 429 comes both for a spent day and for a burst: the limit tells which
        body = {"error": {"code": 429, "errors": [{"reason": "rateLimitExceeded"}], "details": [
            {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "RATE_LIMIT_EXCEEDED",
             "metadata": {"quota_metric": "youtube.googleapis.com/search_queries",
                          "quota_limit": "SearchQueriesPerMinutePerProject"}}]}}
        err = urllib.error.HTTPError("https://example.invalid", 429, "Too Many Requests", {},
                                     io.BytesIO(json.dumps(body).encode()))
        self.assertEqual(finder.error_reason(err), "rateLimitExceeded SearchQueriesPerMinutePerProject")

    def test_reason_can_be_asked_twice(self):  # an HTTP error body can be read only once
        err = http_error(403, "accessNotConfigured")
        self.assertEqual(finder.error_reason(err), "accessNotConfigured")
        self.assertEqual(finder.error_reason(err), "accessNotConfigured")


class ParseTaTest(unittest.TestCase):
    def test_the_three_line_kinds(self):
        ta = ta_list("страна: IN", "язык: hi", "Bollywood", "zee music")
        self.assertEqual((ta["countries"], ta["languages"]), ({"in"}, {"hi"}))
        self.assertTrue(ta["words"].search("ZEE MUSIC hits"))
        self.assertTrue(ta["words"].search("bollywood"))
        self.assertIsNone(ta["words"].search("in hi"))  # the code lines are not words

    def test_codes_are_casefolded_and_stripped_and_the_kind_ignores_case(self):
        ta = ta_list("  Страна :  PK ", "ЯЗЫК:\tUr  ", "страна: Ng")
        self.assertEqual(ta, {"countries": {"pk", "ng"}, "languages": {"ur"}, "words": None})

    def test_an_empty_code_is_ignored_and_never_matches_everything(self):
        ta = ta_list("страна:", "язык:   ", "Страна: ")
        self.assertEqual(ta, {"countries": set(), "languages": set(), "words": None})
        self.assertFalse(finder.ta_hit(ta, "A channel", [None, ""]))  # a channel with no language
        with_term = ta_list("страна:", "язык:", "hindi")
        self.assertFalse(finder.ta_hit(with_term, "A channel", [None]))
        self.assertTrue(finder.ta_hit(with_term, "Hindi songs"))  # the term next to them still works

    def test_a_line_with_another_colon_is_a_term(self):
        ta = ta_list("http://x", "note: tamil")
        self.assertEqual((ta["countries"], ta["languages"]), (set(), set()))
        self.assertTrue(finder.ta_hit(ta, "see http://x now"))
        self.assertTrue(finder.ta_hit(ta, "Note: Tamil songs"))  # the whole line is the term
        self.assertFalse(finder.ta_hit(ta, "tamil songs"))

    def test_an_empty_list_matches_nothing(self):
        self.assertEqual(finder.parse_ta([]), {"countries": set(), "languages": set(), "words": None})
        self.assertEqual(finder.NO_TA, finder.parse_ta([]))
        self.assertFalse(finder.ta_hit(finder.NO_TA, "हिंदी اردو ہے Hindi India OPM", ["hi", "en-IN", "ur"]))

    def test_a_term_without_a_letter_or_a_digit_is_ignored(self):
        self.assertIsNone(ta_list("-", "|", " . . ")["words"])  # such a term would match half of all titles
        ta = ta_list("-", "|", " . . ", "hindi")
        self.assertFalse(finder.ta_hit(ta, "Desire - Piano Cover | Relaxing . . ."))
        self.assertTrue(finder.ta_hit(ta, "Hindi songs"))  # the real term next to them still works

    def test_the_order_of_the_terms_does_not_matter(self):
        for terms in (["india", "indian"], ["indian", "india"]):
            ta = ta_list(*terms)
            self.assertTrue(finder.ta_hit(ta, "Indian Classical"), terms)
            self.assertTrue(finder.ta_hit(ta, "India"), terms)
            self.assertFalse(finder.ta_hit(ta, "Indiana"), terms)


class TaHitTest(unittest.TestCase):
    def test_a_term_matches_as_a_whole_word_ignoring_case(self):
        ta = ta_list("opm", "hindi", "zee music", "t-series", "india", "desi")
        hits = ["OPM Love Songs", "#hindi", "Hindi-Songs", "HINDI", "Best of Zee Music 2026", "Hit T-Series Bhakti",
                "Songs of India!", "(desi) vibes"]
        misses = ["Music for coding and development", "Desire", "Design", "Indiana Jones", "Hindis", "Zee Musical"]
        for text in hits:
            self.assertTrue(finder.ta_hit(ta, text), text)
        for text in misses:
            self.assertFalse(finder.ta_hit(ta, text), text)

    def test_a_channels_profile_country_is_not_an_argument(self):
        with self.assertRaises(TypeError):
            finder.ta_hit(ta_list("страна: IN"), "Piano", [], country="IN")

    def test_language_tags_hit_by_language_or_by_region(self):
        both = ta_list("страна: IN", "язык: hi")
        for tag in ("hi", "HI", "hi-IN", "en-IN", "en-in"):
            self.assertTrue(finder.ta_hit(both, "Piano", [tag]), tag)
        for tag in ("en", "en-US", "pt-BR"):
            self.assertFalse(finder.ta_hit(both, "Piano", [tag]), tag)
        language_only, region_only = ta_list("язык: hi"), ta_list("страна: IN")
        self.assertTrue(finder.ta_hit(language_only, "Piano", ["hi-IN"]))   # by its language
        self.assertFalse(finder.ta_hit(language_only, "Piano", ["en-IN"]))  # a region needs its country on the list
        self.assertTrue(finder.ta_hit(region_only, "Piano", ["en-IN"]))
        self.assertFalse(finder.ta_hit(region_only, "Piano", ["hi"]))       # a language needs to be listed too
        for tags in ([None], [""], [None, ""], []):
            self.assertFalse(finder.ta_hit(both, "Piano", tags), tags)      # an empty or None tag is skipped...
        self.assertTrue(finder.ta_hit(both, "Piano", [None, "", "hi"]))     # ...and the next one still counts
        self.assertTrue(finder.ta_hit(both, "Piano", ["en", "hi-IN"]))
        self.assertFalse(finder.ta_hit(finder.NO_TA, "Piano", ["hi", "hi-IN", "en-IN"]))

    def test_scripts_count_only_while_their_country_is_listed(self):
        indic = {"Devanagari": "हिंदी गाने", "Gurmukhi": "ਪੰਜਾਬੀ ਗਾਣੇ", "Gujarati": "ગુજરાતી ગીતો",
                 "Oriya": "ଓଡ଼ିଆ ଗୀତ", "Tamil": "தமிழ் பாடல்கள்", "Telugu": "తెలుగు పాటలు",
                 "Kannada": "ಕನ್ನಡ ಹಾಡುಗಳು", "Malayalam": "മലയാളം ഗാനങ്ങൾ"}
        india, pakistan = ta_list("страна: IN"), ta_list("страна: PK")
        for name, text in indic.items():
            self.assertTrue(finder.ta_hit(india, text), name)
            self.assertFalse(finder.ta_hit(pakistan, text), name)
            self.assertFalse(finder.ta_hit(finder.NO_TA, text), name)
        urdu = "اردو گانے ہٹس"  # with the letters only Urdu has: ے and ہ
        self.assertTrue(finder.ta_hit(pakistan, urdu))
        self.assertFalse(finder.ta_hit(india, urdu))
        self.assertFalse(finder.ta_hit(finder.NO_TA, urdu))

    def test_other_scripts_hit_nothing(self):
        both = ta_list("страна: IN", "страна: PK")
        for text in ("موسيقى هادئة للنوم", "گل پرچم فارسی", "বাংলা গান", "Relaxing piano", "Тихая музыка"):
            self.assertFalse(finder.ta_hit(both, text), text)  # plain Arabic, Persian, Bengali, Latin, Cyrillic
        india = ta_list("страна: IN")
        for char in ("\u0900", "\u097f", "\u0a00", "\u0d7f"):  # the first and last letters of the Indic ranges
            self.assertTrue(finder.ta_hit(india, char), hex(ord(char)))
        for char in ("\u08ff", "\u0980", "\u09ff", "\u0d80"):  # just outside them, Bengali among them
            self.assertFalse(finder.ta_hit(india, char), hex(ord(char)))

    def test_the_om_sign_and_the_dandas_are_no_signal_but_the_letters_around_them_are(self):
        india = ta_list("страна: IN")
        for text in ("ॐ Deep Meditation Music ॐ", "বাংলা গান। আধুনিক"):  # an om sign; a Bengali title with a danda
            self.assertFalse(finder.ta_hit(india, text), text)
        for text in ("हिंदी गाने", "தமிழ் பாடல்கள்", "ॐ हिंदी"):
            self.assertTrue(finder.ta_hit(india, text), text)
        for code in (0x94f, 0x951, 0x963, 0x966):  # the code points next to 0950 and 0964-0965 stay in
            self.assertTrue(finder.ta_hit(india, chr(code)), hex(code))
        for code in (0x950, 0x964, 0x965):
            self.assertFalse(finder.ta_hit(india, chr(code)), hex(code))

    def test_only_the_letters_urdu_alone_has_count_for_pakistan(self):
        pakistan = ta_list("страна: PK")
        for code in (0x679, 0x688, 0x691, 0x6ba, 0x6c1, 0x6d2):
            self.assertTrue(finder.ta_hit(pakistan, chr(code)), hex(code))
        self.assertFalse(finder.ta_hit(pakistan, chr(0x6be)))  # plain "h" in Kurdish and Uyghur
        self.assertFalse(finder.ta_hit(pakistan, "ھونەرمەند - گۆرانی کوردی"))  # a Kurdish title


class ClassifyTest(unittest.TestCase):
    def buckets(self, items, blacklist=()):
        return {vid: v["bucket"] for vid, v in classify(items, blacklist).items()}

    def test_twenty_minutes_qualify_with_no_upper_limit(self):
        items = [video("v_20m", "C", "PT20M"), video("v_1199", "C", "PT19M59S"), video("v_3m", "C", "PT3M"),
                 video("v_2h", "C", "PT2H"), video("v_10h", "C", "PT10H")]
        found = classify(items)
        self.assertEqual({vid: v["bucket"] for vid, v in found.items()},
                         {"v_20m": "qualified", "v_1199": "too_short", "v_3m": "too_short", "v_2h": "qualified",
                          "v_10h": "qualified"})
        self.assertEqual(found["v_20m"]["duration"], 1200)
        self.assertEqual(found["v_10h"]["duration"], 36000)
        self.assertEqual(found["v_1199"], {"channel_id": "C", "title": "v_1199", "duration": 1199,
                                           "bucket": "too_short"})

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
            self.assertEqual(finder.big_channels([]), ([], set()))
        fake.assert_not_called()

    def test_ids_go_out_in_chunks_of_50(self):
        items = [video("v%03d" % n, "C", "PT2H") for n in range(120)]
        fake = FakeAPI(videos={i["id"]: i for i in items})
        with mock.patch.object(finder, "api", fake):
            found = finder.classify_videos([i["id"] for i in items], [])
        self.assertEqual(len(found), 120)
        self.assertEqual([len(p["id"].split(",")) for _, p in fake.calls], [50, 50, 20])
        self.assertEqual({(ep, p["part"]) for ep, p in fake.calls}, {("videos", "contentDetails,snippet")})


class TaClassifyTest(unittest.TestCase):
    """The black list of TA in classify_videos: bucket "ta" after the keyword list, before live and duration."""
    LINES = ("страна: IN", "язык: hi", "bollywood")

    def test_a_signal_in_the_title_channel_tags_or_languages_gives_ta(self):
        items = [video("v_title", "C", "PT2H", title="Bollywood Hits"),
                 video("v_channel", "C", "PT2H", channel_title="Bollywood Music"),
                 video("v_tag", "C", "PT2H", tags=["lofi", "BOLLYWOOD"]),
                 video("v_lang", "C", "PT2H", language="hi"),
                 video("v_region", "C", "PT2H", language="en-IN"),
                 video("v_audio", "C", "PT2H", audio_language="hi-IN"),
                 video("v_script", "C", "PT2H", title="हिंदी गाने")]
        found = classify(items, ta=ta_list(*self.LINES))
        for item in items:
            self.assertEqual(found[item["id"]], {"channel_id": "C", "title": item["snippet"]["title"], "duration": 0,
                                                 "bucket": "ta"}, item["id"])

    def test_a_video_without_a_signal_keeps_its_bucket(self):
        items = [video("v_ok", "C", "PT2H", tags=["piano"], language="en", audio_language="en-US"),
                 video("v_short", "C", "PT3M", language="de"), video("v_live", "C", "P0D", live="live")]
        found = classify(items, ta=ta_list(*self.LINES))
        self.assertEqual({vid: v["bucket"] for vid, v in found.items()},
                         {"v_ok": "qualified", "v_short": "too_short", "v_live": "live_or_bad"})

    def test_missing_or_null_tags_and_languages_are_no_signal(self):
        item = video("v", "C", "PT2H")
        item["snippet"].update({"tags": None, "defaultLanguage": None, "defaultAudioLanguage": ""})
        with self.assertNoLogs("finder", level="INFO"):
            self.assertEqual(classify([item], ta=ta_list(*self.LINES))["v"]["bucket"], "qualified")

    def test_the_keyword_list_comes_first(self):
        item = video("v", "C", "PT2H", title="Rain Bollywood", language="hi")
        self.assertEqual(classify([item], ["rain"], ta_list(*self.LINES))["v"]["bucket"], "blacklisted")

    def test_ta_wins_over_live_and_reads_no_duration(self):
        live = video("v_live", "C", "P0D", live="live", title="Bollywood live")
        no_duration = video("v_nodur", "C", "PT2H", title="Bollywood")
        del no_duration["contentDetails"]
        with self.assertNoLogs("finder", level="INFO"):  # classified, not skipped
            found = classify([live, no_duration], ta=ta_list(*self.LINES))
        self.assertEqual({vid: (v["bucket"], v["duration"]) for vid, v in found.items()},
                         {"v_live": ("ta", 0), "v_nodur": ("ta", 0)})

    def test_without_a_list_nothing_is_ta(self):
        item = video("v", "C", "PT2H", title="Bollywood Hits", tags=["bollywood"], language="hi")
        for ta in (None, finder.NO_TA, ta_list()):
            self.assertEqual(classify([item], ta=ta)["v"]["bucket"], "qualified")

    def test_a_tags_value_that_cannot_be_iterated_skips_the_item_and_logs_it(self):
        with self.assertLogs("finder", level="INFO") as logs:
            found = classify([video("v_ok", "C", "PT2H"), video("v_badtags", "C", "PT2H", tags=5)],
                             ta=ta_list(*self.LINES))
        self.assertEqual(list(found), ["v_ok"])
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.INFO, "Пропущено видео без нужных полей: 1, первые 10: v_badtags")])


class BigChannelsTest(unittest.TestCase):
    def test_candidates_have_1000_visible_subscribers_and_fewer_than_200_videos(self):
        hidden_with_count = channel("C_hidden_count", 5000, "UU6")
        hidden_with_count["statistics"]["hiddenSubscriberCount"] = True  # the flag counts, even if a number came along
        fake = FakeAPI(channels={c["id"]: c for c in [
            channel("C_999", 999, "UU1"), channel("C_1000", 1000, "UU2"),
            channel("C_hidden", None, "UU3", hidden=True), hidden_with_count,
            channel("C_199", 5000, "UU4", video_count=199), channel("C_200", 5000, "UU5", video_count=200)]})
        with mock.patch.object(finder, "api", fake):
            big, flagged = finder.big_channels(list(fake.channels))
        self.assertEqual([c["channel_id"] for c in big], ["C_1000", "C_199"])
        self.assertEqual(flagged, set())  # no list, nothing flagged
        self.assertEqual(big[0], {"channel_id": "C_1000", "title": "C_1000", "subs": 1000, "video_count": 10,
                                  "created": datetime.fromisoformat(ago(10)), "uploads": "UU2",
                                  "url": "https://www.youtube.com/channel/C_1000"})

    def test_the_link_is_the_handle_page_for_an_at_handle_else_the_channel_page(self):
        null_url = channel("C_null", 5000, "UU5")
        null_url["snippet"]["customUrl"] = None  # a JSON null, not an absent key
        fake = FakeAPI(channels={c["id"]: c for c in [
            channel("C_at", 5000, "UU1", custom_url="@relaxer"), channel("C_none", 5000, "UU2"),
            channel("C_plain", 5000, "UU3", custom_url="relaxer"), channel("C_empty", 5000, "UU4", custom_url=""),
            null_url]})
        with mock.patch.object(finder, "api", fake):
            big, _ = finder.big_channels(list(fake.channels))
        self.assertEqual({c["channel_id"]: c["url"] for c in big},
                         {"C_at": "https://www.youtube.com/@relaxer", "C_none": url("C_none"),
                          "C_plain": url("C_plain"), "C_empty": url("C_empty"), "C_null": url("C_null")})

    def test_a_flagged_channel_is_never_a_candidate_whatever_its_size(self):
        unreadable = channel("C_hi_broken", 5000, "UU5", language="hi")
        del unreadable["statistics"]  # flagged before its numbers are read: not skipped, not logged
        fake = FakeAPI(channels={c["id"]: c for c in [
            channel("C_hi", 5000, "UU1", language="hi"), channel("C_hi_10", 10, "UU2", language="hi"),
            channel("C_hi_500", 5000, "UU3", video_count=500, language="hi"),
            channel("C_hi_hidden", None, "UU4", hidden=True, language="hi"), unreadable,
            channel("C_us", 5000, "UU6", language="en-US"), channel("C_none", 5000, "UU7")]})
        with mock.patch.object(finder, "api", fake), self.assertNoLogs("finder", level="INFO"):
            big, flagged = finder.big_channels(list(fake.channels), ta_list("язык: hi"))
        self.assertEqual(flagged, {"C_hi", "C_hi_10", "C_hi_500", "C_hi_hidden", "C_hi_broken"})
        self.assertEqual([c["channel_id"] for c in big], ["C_us", "C_none"])

    def test_a_profile_country_is_no_signal(self):
        fake = FakeAPI(channels={c["id"]: c for c in [
            channel("C_in", 5000, "UU1", country="IN"), channel("C_ph", 5000, "UU2", country="PH"),
            channel("C_in_10", 10, "UU3", country="in")]})
        with mock.patch.object(finder, "api", fake):
            big, flagged = finder.big_channels(list(fake.channels), ta_list("страна: IN", "страна: PH"))
        self.assertEqual(([c["channel_id"] for c in big], flagged), (["C_in", "C_ph"], set()))

    def test_a_channel_is_also_flagged_by_its_language_or_its_title(self):
        fake = FakeAPI(channels={c["id"]: c for c in [
            channel("C_hi", 5000, "UU1", language="hi"), channel("C_region", 5000, "UU2", language="en-IN"),
            channel("C_title", 5000, "UU3", title="Bollywood Hits"),
            channel("C_en", 5000, "UU5", language="en"), channel("C_plain", 5000, "UU6")]})
        with mock.patch.object(finder, "api", fake):
            big, flagged = finder.big_channels(list(fake.channels), ta_list("страна: IN", "язык: hi", "bollywood"))
        self.assertEqual(flagged, {"C_hi", "C_region", "C_title"})
        self.assertEqual([c["channel_id"] for c in big], ["C_en", "C_plain"])

    def test_without_a_list_nothing_is_flagged(self):
        fake = FakeAPI(channels={"C_in": channel("C_in", 5000, "UU1", country="IN", language="hi", title="Bollywood")})
        for ta in (None, finder.NO_TA):
            with mock.patch.object(finder, "api", fake):
                big, flagged = finder.big_channels(["C_in"], ta)
            self.assertEqual(([c["channel_id"] for c in big], flagged), (["C_in"], set()))

    def test_a_channel_without_a_usable_snippet_is_skipped_and_logged(self):
        no_snippet = channel("C_nosnippet", 5000, "UU1")
        del no_snippet["snippet"]
        null_title = channel("C_nulltitle", 5000, "UU2")
        null_title["snippet"]["title"] = None  # the title is searched for terms: a null cannot be
        fake = FakeAPI(channels={c["id"]: c for c in [no_snippet, null_title, channel("C_ok", 5000, "UU3")]})
        with mock.patch.object(finder, "api", fake), self.assertLogs("finder", level="INFO") as logs:
            big, flagged = finder.big_channels(list(fake.channels), ta_list("bollywood"))
        self.assertEqual(([c["channel_id"] for c in big], flagged), (["C_ok"], set()))
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.INFO, "Пропущено каналов без нужных полей: 2, первые 10: C_nosnippet,C_nulltitle")])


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
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.INFO, "Пропущено видео без нужных полей: 2, первые 10: v_nodur,v_nodetails")])

    def test_missing_duration_log_names_at_most_ten_ids(self):
        items = []
        for n in range(12):
            item = video("m%02d" % n, "C%02d" % n, "PT2H")
            del item["contentDetails"]["duration"]
            items.append(item)
        with self.assertLogs("finder", level="INFO") as logs:
            self.assertEqual(classify(items), {})
        self.assertEqual(logs.records[0].getMessage(), "Пропущено видео без нужных полей: 12, первые 10: "
                         + ",".join("m%02d" % n for n in range(10)))

    def test_missing_live_flag_counts_as_not_live(self):
        item = video("v", "C", "PT2H")
        del item["snippet"]["liveBroadcastContent"]
        self.assertEqual(classify([item])["v"]["bucket"], "qualified")

    def test_channel_without_video_count_gets_zero(self):
        no_count = channel("C_nocount", 5000, "UU_nocount")
        del no_count["statistics"]["videoCount"]
        with mock.patch.object(finder, "api", FakeAPI(channels={"C_nocount": no_count})):
            big, _ = finder.big_channels(["C_nocount"])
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
            big, _ = finder.big_channels(["C_broken", "C_ok"])
        self.assertEqual([c["channel_id"] for c in big], ["C_ok"])  # the other channel in the same response survives
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.INFO, "Пропущено каналов без нужных полей: 1, первые 10: C_broken")])

    def test_channel_with_an_unreadable_count_is_skipped(self):
        bad = channel("C_bad", 5000, "UU_bad")
        bad["statistics"]["subscriberCount"] = "lots"
        fake = FakeAPI(channels={"C_bad": bad, "C_ok": channel("C_ok", 5000, "UU_ok")})
        with mock.patch.object(finder, "api", fake), self.assertLogs("finder", level="INFO") as logs:
            big, _ = finder.big_channels(["C_bad", "C_ok"])
        self.assertEqual([c["channel_id"] for c in big], ["C_ok"])
        self.assertIn("C_bad", logs.records[0].getMessage())

    def test_channel_with_null_statistics_is_skipped(self):
        null_stats = channel("C_null", 5000, "UU_null")
        null_stats["statistics"] = None  # .get on a null raises AttributeError, not TypeError
        fake = FakeAPI(channels={"C_null": null_stats, "C_ok": channel("C_ok", 5000, "UU_ok")})
        with mock.patch.object(finder, "api", fake), self.assertLogs("finder", level="INFO") as logs:
            big, _ = finder.big_channels(["C_null", "C_ok"])
        self.assertEqual([c["channel_id"] for c in big], ["C_ok"])
        self.assertIn("C_null", logs.records[0].getMessage())


class SearchTest(unittest.TestCase):
    def test_items_without_a_video_id_are_skipped(self):
        items = [{}, {"id": None}, {"id": {"kind": "youtube#channel", "channelId": "c"}}, {"id": {"videoId": "ok"}}]
        with mock.patch.object(finder, "api", FakeAPI(search={("q", None): {"items": items}})):
            self.assertEqual(list(finder.search_video_ids("q", "x", "y")), ["ok"])

    def test_every_search_page_waits_the_pause_first(self):  # a burst of searches got a 429 on 2026-10-08
        fake = FakeAPI(search={("q", None): search_page(["a"], "p2"), ("q", "p2"): search_page(["b"])})
        with mock.patch.object(finder, "api", fake), mock.patch.object(finder, "SEARCH_PAUSE", 30), \
                mock.patch.object(finder.time, "sleep") as sleep:
            self.assertEqual(list(finder.search_video_ids("q", "x", "y")), ["a", "b"])
        self.assertEqual(sleep.call_args_list, [mock.call(30), mock.call(30)])


class ChannelUploadsTest(unittest.TestCase):
    def test_returns_the_video_ids_over_two_pages_in_playlist_order(self):
        fake = FakeAPI(playlists={
            ("UU2", None): page(["2026-10-01T00:00:00Z", None], "p2", ids=["a", "no_date"]),
            ("UU2", "p2"): page(["2025-01-01T00:00:00Z"], ids=["b"]),  # dates do not matter any more
        })
        with mock.patch.object(finder, "api", fake):
            self.assertEqual(finder.channel_uploads("UU2"), ["a", "no_date", "b"])
        self.assertEqual(fake.calls[0], ("playlistItems", {"part": "contentDetails", "playlistId": "UU2", "maxResults": 50}))
        self.assertEqual(fake.calls[1][1]["pageToken"], "p2")

    def test_missing_playlist_is_not_an_anomaly(self):
        fake = FakeAPI(playlists={("UU3", None): ("error", 404, "playlistNotFound")})
        with mock.patch.object(finder, "api", fake):
            self.assertIsNone(finder.channel_uploads("UU3"))

    def test_other_http_errors_propagate(self):
        fake = FakeAPI(playlists={("UU3", None): ("error", 503, "backendError")})
        with mock.patch.object(finder, "api", fake), self.assertRaises(urllib.error.HTTPError):
            finder.channel_uploads("UU3")

    def test_malformed_items_are_ignored_and_ids_are_strings(self):
        resp = page([None, None], ids=["a", None])
        resp["items"] += [{}, {"contentDetails": None}, {"contentDetails": {"videoPublishedAt": "2026-08-01T00:00:00Z"}}]
        with mock.patch.object(finder, "api", FakeAPI(playlists={("UU4", None): resp})):
            ids = finder.channel_uploads("UU4")
        self.assertEqual(ids[0], "a")
        self.assertEqual(len(ids), 2)  # the item without a video id is dropped
        self.assertTrue(all(isinstance(i, str) for i in ids))  # top_video joins them: a None would raise TypeError

    def test_no_uploads_gives_none(self):
        with mock.patch.object(finder, "api", FakeAPI(playlists={("UU5", None): {"items": []}})):
            self.assertIsNone(finder.channel_uploads("UU5"))

    def test_the_page_cap_gives_none(self):
        endless = page(["2026-10-01T00:00:00Z"], "t")
        fake = FakeAPI(playlists={("UU6", None): endless, ("UU6", "t"): endless})
        with mock.patch.object(finder, "api", fake), mock.patch.object(finder, "MAX_PLAYLIST_PAGES", 3):
            self.assertIsNone(finder.channel_uploads("UU6"))
        self.assertEqual(len(fake.calls), 3)


class TopVideoTest(unittest.TestCase):
    def test_the_most_viewed_video_of_20_minutes_or_more_wins(self):
        items = [video("v_short", "C", "PT3M", views=10 ** 6), video("v_long", "C", "PT30M", views=500, title="Long"),
                 video("v_mid", "C", "PT25M", views=900, title="Mid", published="2026-09-30T08:00:00Z")]
        self.assertEqual(top(items), {"title": "Mid", "views": 900, "published_at": "2026-09-30T08:00:00Z"})

    def test_the_20_minute_floor_is_inclusive_and_a_tie_goes_to_the_first(self):
        self.assertIsNone(top([video("v_1199", "C", "PT19M59S", views=5)]))
        items = [video("v_a", "C", "PT20M", views=7, title="A"), video("v_b", "C", "PT21M", views=7, title="B")]
        self.assertEqual(top(items)["title"], "A")
        self.assertEqual(top([video("v_zero", "C", "PT1H", views=0, title="Z")])["views"], 0)  # no views is still a video

    def test_no_qualifying_video_gives_none(self):
        self.assertIsNone(top([video("v1", "C", "PT3M"), video("v2", "C", "PT10M", views=99)]))
        self.assertIsNone(top([]))

    def test_an_empty_list_makes_no_api_call(self):
        with mock.patch.object(finder, "api") as fake:
            self.assertIsNone(finder.top_video([]))
        fake.assert_not_called()

    def test_ids_go_out_in_chunks_of_50_and_the_best_of_all_chunks_wins(self):
        items = [video("v%03d" % n, "C", "PT2H", views=n) for n in range(120)]
        fake = FakeAPI(videos={i["id"]: i for i in items})
        with mock.patch.object(finder, "api", fake):
            best = finder.top_video([i["id"] for i in items])
        self.assertEqual(best["views"], 119)  # in the last chunk
        self.assertEqual([len(p["id"].split(",")) for _, p in fake.calls], [50, 50, 20])
        self.assertEqual({(ep, p["part"]) for ep, p in fake.calls}, {("videos", "contentDetails,statistics,snippet")})

    def test_a_malformed_item_is_skipped_silently(self):
        no_stats = video("v_nostats", "C", "PT2H", views=10 ** 6)
        del no_stats["statistics"]
        bad_views = video("v_badviews", "C", "PT2H")
        bad_views["statistics"]["viewCount"] = "lots"
        no_published = video("v_nopub", "C", "PT2H", views=10 ** 6)
        del no_published["snippet"]["publishedAt"]
        null_details = video("v_null", "C", "PT2H", views=10 ** 6)
        null_details["contentDetails"] = None
        no_duration = video("v_nodur", "C", "PT2H", views=10 ** 6)
        del no_duration["contentDetails"]["duration"]
        with self.assertNoLogs("finder", level="INFO"):
            best = top([no_stats, bad_views, no_published, null_details, no_duration,
                        video("v_ok", "C", "PT2H", views=500, title="Ok")])
        self.assertEqual(best["title"], "Ok")

    def test_network_errors_propagate(self):
        with mock.patch.object(finder, "api", side_effect=http_error(503, "backendError")), \
                self.assertRaises(urllib.error.HTTPError):
            finder.top_video(["v1"])


class AgeAndLabelTest(unittest.TestCase):
    def test_age_is_whole_days_and_at_least_one(self):
        first = datetime(2026, 8, 20, 10, 0, tzinfo=timezone.utc)
        self.assertEqual(finder.age_days(first, NOW), 47)  # 47 days and 17 hours
        self.assertEqual(finder.age_days(NOW - timedelta(days=2), NOW), 2)
        self.assertEqual(finder.age_days(NOW - timedelta(hours=5), NOW), 1)  # under a day
        self.assertEqual(finder.age_days(NOW, NOW), 1)
        self.assertEqual(finder.age_days(NOW + timedelta(hours=2), NOW), 1)  # the PC clock runs behind

    def test_label_is_the_runs_local_start_to_the_minute(self):
        label = finder.label(finder.stamp(NOW))
        self.assertRegex(label, r"^\d{4}-\d\d-\d\d \d\d\.\d\d$")
        self.assertEqual(label, NOW.astimezone().strftime("%Y-%m-%d %H.%M"))
        self.assertEqual(finder.label("2026-10-07T03:00:59+00:00"), label)  # seconds are dropped


class LogLevelNamesTest(unittest.TestCase):
    def test_level_names_are_russian(self):
        self.assertEqual([logging.getLevelName(n) for n in (logging.INFO, logging.WARNING, logging.ERROR)],
                         ["ИНФО", "ВНИМАНИЕ", "ОШИБКА"])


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
        for patcher in (mock.patch.object(finder.random, "shuffle", lambda seq: None),  # fixed keyword order
                        mock.patch.object(finder, "SEARCH_DAYS", 1)):  # one 24-hour window, unless a test says more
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
                "v_new": video("v_new", "C_new", "PT2H", title='Rain, "Lofi" & Chill', views=900,
                               published="2026-09-30T00:00:00Z"),
                "u_new_a": video("u_new_a", "C_new", "PT3M", views=10 ** 6, published="2026-08-20T10:00:00Z"),
                "v_short": video("v_short", "C_short", "PT15M"),
                "v_live": video("v_live", "C_live", "P0D", live="live"),
                "v_old": video("v_old", "C_old", "PT1H"),
                "v_small": video("v_small", "C_small", "PT1H30M"),
                "v_hidden": video("v_hidden", "C_hidden", "PT3H"),
                "v_many": video("v_many", "C_many", "PT2H"),
                "v_young": video("v_young", "C_young", "PT3H", views=77, published="2026-09-01T00:00:00Z"),
            },
            channels={
                "C_new": channel("C_new", 2500, "UU_new", video_count=12, title="New Lofi Channel",
                                 custom_url="@newlofi", created="2026-08-20T10:00:00Z"),
                "C_old": channel("C_old", 50000, "UU_old", created="2025-01-01T00:00:00Z"),
                "C_small": channel("C_small", 500, "UU_small"),
                "C_hidden": channel("C_hidden", None, "UU_hidden", hidden=True, title="Hidden Subs Channel"),
                "C_many": channel("C_many", 8000, "UU_many", video_count=200),
                "C_young": channel("C_young", 1800, "UU_young", video_count=30, title="Young Channel",
                                   created="2026-09-01T00:00:00Z"),
            },
            playlists={  # no playlist for the channels that must never get this far
                ("UU_new", None): page(["2026-09-30T00:00:00Z", "2026-08-20T10:00:00Z"], ids=["v_new", "u_new_a"]),
                ("UU_old", None): page(["2026-10-06T00:00:00Z", "2025-01-01T00:00:00Z"]),
                ("UU_young", None): page(["2026-09-01T00:00:00Z"], ids=["v_young"]),
            },
        )

    def run_finder(self, keywords, now, blacklist=(), ta=None):
        with mock.patch.object(finder, "api", self.fake):
            return finder.run(list(keywords), list(blacklist), self.folder, now, ta)

    def query(self, sql, *args):
        with closing(sqlite3.connect(self.db)) as con:
            con.row_factory = sqlite3.Row
            return [dict(r) for r in con.execute(sql, args)]

    def snapshots(self, now=NOW):
        return {r["channel_id"]: r for r in self.query("SELECT * FROM snapshots WHERE run_at = ?", finder.stamp(now))}

    def funnel(self):
        return {r["keyword"]: r for r in self.query("SELECT * FROM funnel")}

    def book(self):
        return read_xlsx(self.folder / finder.TABLE)

    def sheet(self, now):
        return [padded(r) for r in dict(self.book())[finder.label(finder.stamp(now))]]

    def phrases(self):
        return [padded(r, 11) for r in dict(self.book())["Фразы"]]

    def searches(self):
        return [p["q"] for ep, p in self.fake.calls if ep == "search"]


class RunTest(RunCase):
    def test_stores_a_run_a_snapshot_per_anomaly_and_a_funnel_row_per_phrase(self):
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a", "b"], NOW)

        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.WARNING, SEARCH_STOPPED % (2, 2, "quotaExceeded", 8))])
        self.assertEqual(stats, {"keywords": 1, "skipped_keywords": 0, "videos": 8, "qualified": 6, "channels": 3,
                                 "anomalies": 2, "new": 2, "quota_hit": True, "stale": False, "table": True,
                                 "recent": False})
        run_at = finder.stamp(NOW)
        self.assertEqual(self.query("SELECT * FROM runs"), [{"run_at": run_at, "complete": 0}])  # "b" failed
        snaps = self.snapshots()
        self.assertEqual(set(snaps), {"C_new", "C_young"})  # not the old, small, hidden-subscriber or 200-video ones
        self.assertEqual(snaps["C_new"], {
            "run_at": run_at, "channel_id": "C_new", "url": "https://www.youtube.com/@newlofi", "subs": 2500,
            "first_video_at": "2026-08-20T10:00:00+00:00", "top_views": 900, "top_title": 'Rain, "Lofi" & Chill',
            "top_published_at": "2026-09-30T00:00:00Z"})  # the 3-minute upload with 10**6 views never counts
        self.assertEqual(snaps["C_young"], {
            "run_at": run_at, "channel_id": "C_young", "url": url("C_young"), "subs": 1800,
            "first_video_at": "2026-09-01T00:00:00+00:00", "top_views": 77, "top_title": "v_young",
            "top_published_at": "2026-09-01T00:00:00Z"})
        # "b" failed before it found anything, so only "a" has a funnel row
        self.assertEqual(self.query("SELECT * FROM funnel"), [{
            "run_at": run_at, "keyword": "a", "found": 8, "blacklisted": 0, "ta": 0, "live_or_bad": 1,
            "too_short": 1, "qualified": 6, "channels": 3, "anomalies": 2, "cut": 0}])

        # short and live videos never reach channels.list; hidden, small and 200-video channels stop right after it
        self.assertEqual(set(self.fake.ids_requested("channels")),
                         {"C_new", "C_old", "C_small", "C_hidden", "C_many", "C_young"})
        # a channel created 90 or more days ago (C_old) is dropped before its uploads are read
        self.assertEqual(set(self.fake.playlists_requested()), {"UU_new", "UU_young"})
        # the top video is read for the channels that passed, from their own uploads
        self.assertEqual(self.fake.ids_requested("videos", "contentDetails,statistics,snippet"),
                         ["v_new", "u_new_a", "v_young"])

        # search parameters are exactly the spec's, the music category included
        first_search = next(p for ep, p in self.fake.calls if ep == "search")
        self.assertEqual(first_search["publishedAfter"], "2026-10-06T03:00:00Z")
        expected = {"part": "id", "type": "video", "videoDuration": "long", "order": "relevance",
                    "maxResults": "50", "q": "a", "videoCategoryId": "10",
                    "regionCode": "US", "relevanceLanguage": "en"}
        for name, value in expected.items():
            self.assertEqual(str(first_search[name]), value, name)
        self.assertEqual(first_search["publishedBefore"], "2026-10-07T03:00:00Z")
        self.assertEqual(set(first_search), set(expected) | {"publishedAfter", "publishedBefore"})

    def test_a_channel_without_a_20_minute_upload_keeps_its_row_with_empty_top_cells(self):
        self.fake.playlists[("UU_young", None)] = page(["2026-09-01T00:00:00Z"], ids=["u_young_short"])
        self.fake.videos["u_young_short"] = video("u_young_short", "C_young", "PT19M59S", views=5000)
        self.run_finder(["a"], NOW)
        row = self.snapshots()["C_young"]
        self.assertEqual((row["top_views"], row["top_title"], row["top_published_at"]), (None, None, None))
        self.assertEqual(self.sheet(NOW)[2], [50, url("C_young"), 1800, 36, None, None, None])

    def test_a_null_upload_id_never_aborts_the_run(self):
        self.fake.playlists[("UU_new", None)]["items"].append(
            {"contentDetails": {"videoId": None, "videoPublishedAt": "2026-09-25T00:00:00Z"}})
        stats = self.run_finder(["a"], NOW)
        self.assertEqual(stats["anomalies"], 2)
        row = self.snapshots()["C_new"]  # the channel still gets its snapshot, from its other uploads
        self.assertEqual((row["first_video_at"], row["top_views"]), ("2026-08-20T10:00:00+00:00", 900))

    def test_a_run_writes_the_database_the_workbook_and_last_ok_and_nothing_else(self):
        self.run_finder(["a"], NOW)
        self.assertEqual({p.name for p in self.folder.iterdir()}, {"finder.db", "last_ok.txt", "аномалии.xlsx"})
        self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp(NOW))

    def test_a_database_with_an_older_anomalies_table_loses_it_and_works(self):
        for schema, row in OLD_TABLES:
            with self.subTest(schema=schema[:40]):
                self.db.unlink(missing_ok=True)
                with closing(sqlite3.connect(self.db)) as con, con:
                    con.execute(schema)
                    con.execute(row)
                self.run_finder(["a"], NOW)
                tables = {r["name"] for r in self.query("SELECT name FROM sqlite_master WHERE type = 'table'")}
                self.assertEqual(tables, {"runs", "snapshots", "funnel"})
                self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})  # the old row is gone, not migrated

    def test_a_blacklisted_keyword_is_never_searched(self):
        stats = self.run_finder(["a", "Rain Sounds"], NOW, blacklist=["rain"])
        self.assertEqual(stats["skipped_keywords"], 1)
        self.assertEqual(stats["keywords"], 1)
        self.assertEqual(set(self.searches()), {"a"})  # no search call with the blacklisted q
        self.assertEqual([r[1] for r in self.phrases()[1:]], ["a"])

    def test_a_blacklist_term_matches_inside_a_phrase_ignoring_case(self):
        stats = self.run_finder(["a", "best JAZZ CAFE mix", "cafe jazz"], NOW, blacklist=["jazz cafe"])
        self.assertEqual(stats["skipped_keywords"], 1)
        self.assertEqual(set(self.searches()), {"a", "cafe jazz"})  # the same words in another order are fine

    def test_all_keywords_blacklisted_is_an_error(self):
        with self.assertLogs("finder", level="ERROR") as logs:
            stats = self.run_finder(["rain", "Rain Sounds"], NOW, blacklist=["rain"])
        self.assertEqual(stats, dict(NO_OP_STATS, skipped_keywords=2, quota_hit=False))
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records], [(logging.ERROR, ALL_DROPPED % 2)])
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(list(self.folder.iterdir()), [])  # nothing is written

    def test_search_pages_are_capped_at_five(self):
        endless = search_page(["v_new"], "t")
        self.fake.search = {("a", None): endless, ("a", "t"): endless}
        self.run_finder(["a"], NOW)
        self.assertEqual(len(self.searches()), 5)

    def test_the_search_sweeps_back_day_by_day_every_phrase_each_day_until_the_bucket_is_spent(self):
        finder.SEARCH_DAYS = 3  # undone by the RunCase patcher
        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page(["v_young"])}
        windows = []

        def spend(endpoint, **params):
            if endpoint == "search":
                windows.append((params["q"], params["publishedAfter"], params["publishedBefore"]))
                if len(windows) == 5:
                    raise http_error(429, "rateLimitExceeded")  # the bucket ends on day 3, phrase a
            return self.fake(endpoint, **params)

        with mock.patch.object(finder, "api", spend), self.assertLogs("finder", level="WARNING"):
            stats = finder.run(["a", "b"], [], self.folder, NOW)
        self.assertEqual(windows, [("a", "2026-10-06T03:00:00Z", "2026-10-07T03:00:00Z"),
                                   ("b", "2026-10-06T03:00:00Z", "2026-10-07T03:00:00Z"),
                                   ("a", "2026-10-05T03:00:00Z", "2026-10-06T03:00:00Z"),
                                   ("b", "2026-10-05T03:00:00Z", "2026-10-06T03:00:00Z"),
                                   ("a", "2026-10-04T03:00:00Z", "2026-10-05T03:00:00Z")])
        self.assertTrue(stats["quota_hit"])
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})  # what the spent bucket found is stored
        self.assertEqual({k: r["found"] for k, r in self.funnel().items()}, {"a": 1, "b": 1})  # a video once per phrase

    def run_with_search_error_on_b(self, error):
        """Keywords a, b, c where searching b raises `error`. Returns (stats, the warnings' texts)."""

        def flaky(endpoint, **params):
            if endpoint == "search" and params["q"] == "b":
                raise error
            return self.fake(endpoint, **params)

        with mock.patch.object(finder, "api", flaky), self.assertLogs("finder", level="WARNING") as logs:
            stats = finder.run(["a", "b", "c"], [], self.folder, NOW)
        self.assertEqual({r.levelno for r in logs.records}, {logging.WARNING})
        return stats, [r.getMessage() for r in logs.records]

    def test_search_stops_at_an_error_on_a_middle_keyword(self):
        self.fake.search[("c", None)] = search_page(["v_c"])
        with self.assertLogs("finder", level="WARNING"):
            stats = self.run_finder(["a", "b", "c"], NOW)
        self.assertNotIn("c", self.searches())
        self.assertTrue(stats["quota_hit"])
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})  # what "a" found is still stored
        self.assertEqual(list(self.funnel()), ["a"])  # b found nothing, c never ran

    def test_a_keyword_cut_in_the_middle_is_marked_cut(self):
        self.fake.search[("d", None)] = search_page(["v_new", "v_old"], "d2")
        self.fake.search[("d", "d2")] = ("error", 429, "rateLimitExceeded")  # the second page fails
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a", "d", "c"], NOW)
        self.assertEqual([r.getMessage() for r in logs.records], [SEARCH_STOPPED % (2, 3, "rateLimitExceeded", 8)])
        self.assertTrue(stats["quota_hit"])
        self.assertEqual(stats["keywords"], 2)
        rows = self.funnel()
        self.assertEqual(list(rows), ["a", "d"])  # c was never searched
        self.assertEqual((rows["a"]["cut"], rows["d"]["cut"]), (0, 1))
        self.assertEqual(rows["d"]["found"], 2)  # what the first page returned still counts

    def test_error_before_anything_was_collected_raises(self):
        self.fake.search[("b", None)] = ("error", 403, "accessNotConfigured")  # not a spent quota: stays loud
        with self.assertRaises(urllib.error.HTTPError):
            self.run_finder(["b", "a"], NOW)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_rate_limit_mid_run_keeps_collected_results(self):
        stats, messages = self.run_with_search_error_on_b(http_error(429, "rateLimitExceeded"))
        self.assertEqual(messages, [SEARCH_STOPPED % (2, 3, "rateLimitExceeded", 8)])
        self.assertTrue(stats["quota_hit"])  # an exhausted search bucket answers 429 rateLimitExceeded, not "quota"
        self.assertEqual(self.searches(), ["a", "a"])  # b raised, c never searched
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})

    def test_other_http_errors_mid_run_are_not_quota(self):
        stats, messages = self.run_with_search_error_on_b(http_error(500, "backendError"))
        self.assertEqual(messages, [SEARCH_STOPPED % (2, 3, "backendError", 8)])
        self.assertFalse(stats["quota_hit"])
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})

    def test_network_error_mid_run_keeps_collected_results(self):
        stats, messages = self.run_with_search_error_on_b(TimeoutError("timed out"))
        self.assertEqual(messages, [SEARCH_STOPPED % (2, 3, "TimeoutError", 8)])
        self.assertFalse(stats["quota_hit"])
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})

    def test_truncated_response_mid_run_keeps_collected_results(self):  # HTTPException, not an OSError
        stats, messages = self.run_with_search_error_on_b(http.client.IncompleteRead(b"{"))
        self.assertEqual(messages, [SEARCH_STOPPED % (2, 3, "IncompleteRead", 8)])
        self.assertFalse(stats["quota_hit"])
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})

    def test_channel_checks_stop_at_an_error_and_keep_confirmed_anomalies(self):
        self.fake.channels["C_old"]["snippet"]["publishedAt"] = ago(10)  # young here, so its uploads are read
        self.fake.playlists[("UU_old", None)] = ("error", 503, "backendError")  # 2nd of the 3 big channels
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW)
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.WARNING, CHECKS_STOPPED % (2, 3, "backendError"))])
        self.assertEqual((stats["channels"], stats["anomalies"]), (3, 1))
        self.assertEqual(set(self.snapshots()), {"C_new"})  # the one confirmed before the error is stored
        self.assertEqual([r[1] for r in self.sheet(NOW)[1:]], ["https://www.youtube.com/@newlofi"])
        self.assertEqual(self.fake.playlists_requested(), ["UU_new", "UU_old"])  # the 3rd channel is never requested
        self.assertEqual(self.query("SELECT run_at FROM runs"), [{"run_at": finder.stamp(NOW)}])

    def test_a_network_error_in_top_video_stops_the_checks_too(self):
        self.fake = young_channels(("A", 2000, 10, 20), ("B", 3000, 10, 20), ("C", 4000, 10, 20))
        inner = self.fake

        def flaky(endpoint, **params):
            if endpoint == "videos" and "statistics" in params["part"] and params["id"] == "v_B":
                raise http_error(503, "backendError")
            return inner(endpoint, **params)

        with mock.patch.object(finder, "api", flaky), self.assertLogs("finder", level="WARNING") as logs:
            stats = finder.run(["t"], [], self.folder, NOW)
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.WARNING, CHECKS_STOPPED % (2, 3, "backendError"))])
        self.assertEqual((stats["channels"], stats["anomalies"]), (3, 1))
        self.assertEqual(set(self.snapshots()), {"C_A"})  # confirmed before the error: kept; B has none; C never checked
        self.assertEqual(inner.playlists_requested(), ["UU_A", "UU_B"])
        self.assertTrue((self.folder / "last_ok.txt").exists())

    def test_malformed_api_items_never_abort_the_run(self):
        self.fake.search[("a", None)] = search_page(["v_new", "v_junk", "v_j2", "v_old", "v_young"])
        self.fake.videos["v_junk"] = {"id": "v_junk"}  # no snippet, no contentDetails
        self.fake.videos["v_j2"] = video("v_j2", "C_j2", "PT2H")
        self.fake.channels["C_j2"] = {"id": "C_j2", "snippet": {"title": "No stats"}}  # no statistics or contentDetails
        self.fake.playlists[("UU_new", None)]["items"].append({})  # a playlist item without contentDetails
        with self.assertLogs("finder", level="INFO"):
            stats = self.run_finder(["a"], NOW)
        self.assertEqual((stats["videos"], stats["qualified"], stats["channels"], stats["anomalies"]), (5, 4, 3, 2))
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})
        # the skipped video still counts as found, under live_or_bad
        row = self.funnel()["a"]
        self.assertEqual([row[k] for k in ("found", "blacklisted", "live_or_bad", "too_short", "qualified", "channels",
                                           "anomalies", "cut")], [5, 0, 1, 0, 4, 3, 2, 0])


class TaRunTest(RunCase):
    """The black list of TA in run(): its funnel column, the channels it flags and the phrases it keeps unsearched."""
    # India listed and C_new tagged en-IN: v_new is "ta", so 8 found = 0 + 1 + 1 + 1 + 5 and only C_old, C_young remain
    FLAGGED_ROW = {"run_at": finder.stamp(NOW), "keyword": "a", "found": 8, "blacklisted": 0, "ta": 1, "live_or_bad": 1,
                   "too_short": 1, "qualified": 5, "channels": 2, "anomalies": 1, "cut": 0}

    def test_a_qualified_video_of_a_channel_flagged_by_its_language_region_becomes_ta(self):
        self.fake.channels["C_new"]["snippet"]["defaultLanguage"] = "en-IN"
        stats = self.run_finder(["a"], NOW, ta=ta_list("страна: IN"))
        self.assertEqual(self.query("SELECT * FROM funnel"), [self.FLAGGED_ROW])
        row = self.funnel()["a"]
        buckets = ("blacklisted", "ta", "live_or_bad", "too_short", "qualified")
        self.assertEqual(row["found"], sum(row[k] for k in buckets))  # the funnel adds up
        self.assertEqual(stats, {"keywords": 1, "skipped_keywords": 0, "videos": 8, "qualified": 5, "channels": 2,
                                 "anomalies": 1, "new": 1, "quota_hit": False, "stale": False, "table": True,
                                 "recent": False})
        self.assertEqual(set(self.snapshots()), {"C_young"})  # C_new is flagged: no snapshot
        self.assertEqual(set(self.fake.playlists_requested()), {"UU_young"})  # its uploads are never read

    def test_a_channel_with_any_upload_that_hits_the_list_is_removed_even_when_the_found_video_does_not(self):
        self.fake.playlists[("UU_young", None)] = page(["2026-09-01T00:00:00Z", "2026-09-02T00:00:00Z"],
                                                       ids=["v_young", "u_hi"])
        self.fake.videos["u_hi"] = video("u_hi", "C_young", "PT3M", title="90s Old Hindi Songs")  # short: still counts
        stats = self.run_finder(["a"], NOW, ta=ta_list("hindi"))
        self.assertEqual(set(self.snapshots()), {"C_new"})
        row = self.funnel()["a"]
        self.assertEqual([row[k] for k in ("found", "blacklisted", "ta", "live_or_bad", "too_short", "qualified",
                                           "channels", "anomalies")], [8, 0, 1, 1, 1, 5, 2, 1])  # v_young goes with it
        self.assertEqual((stats["qualified"], stats["channels"], stats["anomalies"]), (5, 2, 1))

    def test_a_stored_channel_whose_upload_now_hits_the_list_leaves_the_newest_sheet(self):
        self.run_finder(["a"], NOW)  # before the list: C_new and C_young are stored
        self.fake.videos["v_young"]["snippet"]["defaultAudioLanguage"] = "hi"
        self.fake.search[("e", None)] = search_page(["v_new"])  # this run does not find C_young again
        self.run_finder(["e"], LATER, ta=ta_list("язык: hi"))
        self.assertEqual(set(self.snapshots(LATER)), {"C_new"})

    def test_a_profile_country_alone_flags_nothing_and_the_channel_gets_its_snapshot(self):
        self.fake.channels["C_new"]["snippet"]["country"] = "IN"
        self.fake.channels["C_young"]["snippet"]["country"] = "PH"
        self.run_finder(["a"], NOW, ta=ta_list("страна: IN", "страна: PH"))
        row = self.funnel()["a"]
        self.assertEqual((row["ta"], row["qualified"], row["channels"], row["anomalies"]), (0, 6, 3, 2))
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})

    def test_a_video_flagged_on_its_own_takes_no_further_part(self):
        self.fake.videos["v_old"]["snippet"]["defaultLanguage"] = "hi"
        self.run_finder(["a"], NOW, ta=ta_list("язык: hi"))
        row = self.funnel()["a"]
        self.assertEqual((row["ta"], row["qualified"], row["channels"], row["anomalies"]), (1, 5, 2, 2))
        self.assertNotIn("C_old", self.fake.ids_requested("channels"))  # like a video of the keyword list

    def test_a_stored_channel_that_is_flagged_now_gets_no_snapshot_and_its_old_sheet_stays(self):
        self.run_finder(["a"], NOW)  # before the list: C_new and C_young are stored
        old_sheet = self.sheet(NOW)
        self.fake.channels["C_new"]["snippet"]["defaultLanguage"] = "en-IN"
        self.fake.search[("e", None)] = search_page(["v_young"])  # this run finds only C_young again
        self.fake.calls.clear()
        stats = self.run_finder(["e"], LATER, ta=ta_list("страна: IN"))
        self.assertIn("C_new", self.fake.ids_requested("channels"))  # looked at as a stored channel, then flagged
        self.assertEqual(set(self.snapshots(LATER)), {"C_young"})
        self.assertEqual((stats["channels"], stats["anomalies"], stats["new"]), (1, 1, 0))
        self.assertEqual([r[1] for r in self.sheet(LATER)[1:]], [url("C_young")])
        self.assertEqual(set(self.snapshots(NOW)), {"C_new", "C_young"})
        self.assertEqual(self.sheet(NOW), old_sheet)  # an earlier sheet keeps its history

    def test_a_ta_hit_on_one_video_removes_its_channel_and_its_other_videos_too(self):
        self.fake = FakeAPI(
            search={("t", None): search_page(["v_ta", "v_ok"])},
            videos={"v_ta": video("v_ta", "C_x", "PT2H", title="OPM Love Songs Nonstop"),
                    "v_ok": video("v_ok", "C_x", "PT2H", title="Love Songs 70s 80s 90s Nonstop")},
            channels={"C_x": channel("C_x", 3000, "UU_x")},  # no country: only the title of one video says where from
            playlists={("UU_x", None): page(["2026-09-20T00:00:00Z"], ids=["v_ok"])})
        stats = self.run_finder(["t"], NOW, ta=ta_list("opm"))
        row = self.funnel()["t"]
        self.assertEqual([row[k] for k in ("found", "blacklisted", "ta", "live_or_bad", "too_short", "qualified",
                                           "channels", "anomalies")], [2, 0, 2, 0, 0, 0, 0, 0])
        self.assertEqual((stats["qualified"], stats["channels"], stats["anomalies"]), (0, 0, 0))
        self.assertEqual(self.snapshots(), {})
        self.assertEqual(self.fake.ids_requested("channels"), [])  # its channel is not even looked at

    def test_only_the_channel_of_the_hit_is_removed_and_the_funnel_still_adds_up(self):
        self.fake.search[("a", "n2")] = search_page(["v_new", "v_young_ta"])
        self.fake.videos["v_young_ta"] = video("v_young_ta", "C_young", "PT25M", title="OPM Nonstop")
        self.run_finder(["a"], NOW, ta=ta_list("opm"))
        row = self.funnel()["a"]
        self.assertEqual([row[k] for k in ("found", "blacklisted", "ta", "live_or_bad", "too_short", "qualified",
                                           "channels", "anomalies")], [9, 0, 2, 1, 1, 5, 2, 1])  # v_young goes with it
        buckets = ("blacklisted", "ta", "live_or_bad", "too_short", "qualified")
        self.assertEqual(row["found"], sum(row[k] for k in buckets))  # found = the sum of its buckets
        self.assertEqual(set(self.snapshots()), {"C_new"})  # the other channels are as before
        self.assertNotIn("C_young", self.fake.ids_requested("channels"))

    def test_a_stored_channel_whose_new_video_hits_the_list_gets_no_snapshot_and_its_old_sheet_stays(self):
        self.fake = FakeAPI(
            search={("t", None): search_page(["v_ok"]), ("u", None): search_page(["v_ta"])},
            videos={"v_ok": video("v_ok", "C_x", "PT2H", title="Love Songs 70s 80s 90s Nonstop"),
                    "v_ta": video("v_ta", "C_x", "PT2H", title="OPM Love Songs Nonstop")},
            channels={"C_x": channel("C_x", 3000, "UU_x")},
            playlists={("UU_x", None): page(["2026-09-20T00:00:00Z"], ids=["v_ok"])})
        ta = ta_list("opm")
        self.run_finder(["t"], NOW, ta=ta)  # clean on its first run: stored
        self.assertEqual(set(self.snapshots(NOW)), {"C_x"})
        old_sheet = self.sheet(NOW)
        later = NOW + timedelta(hours=21)
        self.fake.calls.clear()
        stats = self.run_finder(["u"], later, ta=ta)  # this run finds only its video with the TA word
        self.assertEqual(self.snapshots(later), {})
        self.assertEqual((stats["channels"], stats["anomalies"]), (0, 0))
        self.assertEqual(self.sheet(later), [RUN_HEADER])
        self.assertEqual(self.fake.ids_requested("channels"), [])  # not even looked at as a stored channel
        self.assertEqual(self.sheet(NOW), old_sheet)  # the earlier sheet keeps its history

    def test_a_phrase_with_a_ta_term_is_not_searched(self):
        stats = self.run_finder(["a", "Hindi Songs", "Indiana mix"], NOW, ta=ta_list("hindi", "india"))
        self.assertEqual((stats["skipped_keywords"], stats["keywords"]), (1, 2))
        self.assertEqual(set(self.searches()), {"a", "Indiana mix"})  # a term is a whole word: Indiana stays
        self.assertEqual(sorted(r[1] for r in self.phrases()[1:]), ["Indiana mix", "a"])

    def test_country_and_language_lines_do_not_apply_to_phrases(self):
        stats = self.run_finder(["in", "hi"], NOW, ta=ta_list("страна: IN", "язык: hi"))
        self.assertEqual((stats["skipped_keywords"], sorted(self.searches())), (0, ["hi", "in"]))

    def test_every_phrase_dropped_by_the_two_lists_is_the_all_dropped_error(self):
        for keywords, blacklist in ((["rain", "Hindi Songs"], ["rain"]), (["Hindi Songs", "hindi mix"], [])):
            with self.subTest(keywords=keywords):
                with self.assertLogs("finder", level="ERROR") as logs:
                    stats = self.run_finder(keywords, NOW, blacklist=blacklist, ta=ta_list("hindi"))
                self.assertEqual(stats, dict(NO_OP_STATS, skipped_keywords=2, quota_hit=False))
                self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                                 [(logging.ERROR, ALL_DROPPED % 2)])
                self.assertEqual(self.fake.calls, [])
                self.assertEqual(list(self.folder.iterdir()), [])  # nothing is written

    def test_no_list_and_an_empty_list_behave_alike(self):
        results = []
        for ta in (None, finder.NO_TA, ta_list()):
            self.db.unlink(missing_ok=True)
            results.append((self.run_finder(["a"], NOW, ta=ta), self.query("SELECT * FROM funnel"), self.snapshots()))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0], results[2])
        self.assertEqual({r["ta"] for r in results[0][1]}, {0})

    def test_a_database_whose_ta_column_was_added_at_the_end_still_gets_every_value_in_its_place(self):
        old = finder.SCHEMA.replace("  ta INTEGER NOT NULL,\n", "")  # the funnel table of v2.1
        self.assertNotEqual(old, finder.SCHEMA)
        with closing(sqlite3.connect(self.db)) as con, con:
            con.executescript(old)
            con.execute("ALTER TABLE funnel ADD COLUMN ta INTEGER NOT NULL DEFAULT 0")  # a database migrated by hand
        self.fake.channels["C_new"]["snippet"]["defaultLanguage"] = "en-IN"
        self.run_finder(["a"], NOW, ta=ta_list("страна: IN"))
        self.assertEqual(self.funnel()["a"], self.FLAGGED_ROW)


class RefreshTest(RunCase):
    """Every working run checks again the stored channels that are still young, so each run sheet is complete."""

    def test_a_stored_channel_the_search_did_not_find_gets_a_snapshot_with_the_new_numbers(self):
        self.run_finder(["a"], NOW)
        self.fake.search[("e", None)] = search_page(["v_young"])  # this run finds only C_young
        self.fake.channels["C_new"] = channel("C_new", 3100, "UU_new", video_count=12, custom_url="@newlofi",
                                              created="2026-08-20T10:00:00Z")
        self.fake.videos["v_new"]["statistics"]["viewCount"] = "1500"
        self.fake.calls.clear()
        stats = self.run_finder(["e"], LATER)

        self.assertIn("C_new", self.fake.ids_requested("channels"))
        self.assertEqual((stats["channels"], stats["anomalies"], stats["new"]), (2, 2, 0))  # none of them is new
        later = self.snapshots(LATER)
        self.assertEqual((later["C_new"]["subs"], later["C_new"]["top_views"]), (3100, 1500))
        self.assertEqual(self.snapshots(NOW)["C_new"]["subs"], 2500)  # the earlier snapshot is not touched
        self.assertEqual(self.snapshots(NOW)["C_new"]["top_views"], 900)
        self.assertEqual([r[2:5] for r in self.sheet(LATER)[1:]], [[3100, 48, 1500], [1800, 37, 77]])
        self.assertEqual([r[2:5] for r in self.sheet(NOW)[1:]], [[2500, 47, 900], [1800, 36, 77]])

    def test_a_stored_channel_created_90_days_ago_is_not_requested(self):
        self.run_finder(["a"], NOW)
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute("UPDATE snapshots SET first_video_at = '2026-07-01T00:00:00+00:00' WHERE channel_id = 'C_new'")
        self.fake.calls.clear()
        stats = self.run_finder(["nothing"], NOW + timedelta(hours=21))  # 98 days after its creation
        self.assertEqual(self.fake.ids_requested("channels"), ["C_young"])  # not C_new: it is too old to look at
        self.assertEqual((stats["channels"], stats["anomalies"]), (1, 1))
        self.assertEqual(set(self.snapshots(NOW + timedelta(hours=21))), {"C_young"})

    def test_a_null_upload_id_of_a_stored_channel_does_not_fail_every_later_run(self):
        self.run_finder(["a"], NOW)
        self.fake.playlists[("UU_new", None)]["items"].append(
            {"contentDetails": {"videoId": None, "videoPublishedAt": "2026-09-25T00:00:00Z"}})
        self.fake.search[("e", None)] = search_page(["v_young"])  # C_new is only re-checked
        stats = self.run_finder(["e"], LATER)
        self.assertEqual((stats["channels"], stats["anomalies"]), (2, 2))
        self.assertEqual(self.snapshots(LATER)["C_new"]["top_views"], 900)

    def test_a_stored_channel_that_now_hides_its_subscribers_gets_no_snapshot(self):
        self.run_finder(["a"], NOW)
        self.fake.channels["C_new"] = channel("C_new", None, "UU_new", hidden=True)
        stats = self.run_finder(["nothing"], LATER)
        self.assertEqual((stats["channels"], stats["anomalies"]), (1, 1))
        self.assertEqual(set(self.snapshots(LATER)), {"C_young"})
        self.assertEqual(set(self.snapshots(NOW)), {"C_new", "C_young"})  # the earlier snapshot stays

    def test_a_run_that_finds_nothing_and_knows_no_channel_makes_only_its_search_calls(self):
        stats = self.run_finder(["nothing"], NOW)
        self.assertEqual([ep for ep, _ in self.fake.calls], ["search"])
        self.assertEqual((stats["keywords"], stats["channels"], stats["anomalies"], stats["table"]), (1, 0, 0, True))
        self.assertEqual(self.sheet(NOW), [RUN_HEADER])  # an empty run still gets its sheet


class WorkbookTest(RunCase):
    def test_sheets_are_the_phrases_then_the_runs_newest_first_and_it_opens_on_the_newest(self):
        self.run_finder(["a"], NOW)
        self.run_finder(["a"], LATER)
        book = self.book()
        self.assertEqual([name for name, _ in book],
                         ["Фразы", finder.label(finder.stamp(LATER)), finder.label(finder.stamp(NOW))])
        self.assertEqual([rows[0] for _, rows in book], [PHRASE_HEADER, RUN_HEADER, RUN_HEADER])
        active, widths = layout(self.folder / finder.TABLE)
        self.assertEqual(active, "1")
        self.assertEqual(widths, [PHRASE_WIDTHS, [9, 45, 13, 14, 20, 60, 15], [9, 45, 13, 14, 20, 60, 15]])

    def test_a_workbook_without_any_run_opens_on_the_phrases(self):
        with closing(sqlite3.connect(self.db)) as con:
            con.executescript(finder.SCHEMA)
        self.assertTrue(finder.write_table(self.folder))
        self.assertEqual(self.book(), [("Фразы", [PHRASE_HEADER])])
        self.assertEqual(layout(self.folder / finder.TABLE)[0], "0")

    def test_a_run_sheet_has_the_exact_values_and_the_link_is_a_hyperlink(self):
        self.run_finder(["a"], NOW)
        self.assertEqual(self.sheet(NOW), [
            RUN_HEADER,
            [53.2, "https://www.youtube.com/@newlofi", 2500, 47, 900, 'Rain, "Lofi" & Chill', "2026-09-30"],
            [50, url("C_young"), 1800, 36, 77, "v_young", "2026-09-01"]])  # 2500/47 = 53.19, 1800/36 = 50
        with zipfile.ZipFile(self.folder / finder.TABLE) as z:
            sheet = ET.fromstring(z.read("xl/worksheets/sheet2.xml"))
        link = sheet.find(".//m:c[@r='B2']", NS)
        self.assertEqual(link.find("m:f", NS).text, 'HYPERLINK("https://www.youtube.com/@newlofi")')

    def test_rows_are_sorted_by_score_not_by_subscribers(self):
        # found in the opposite of their final order; subscribers alone would put P first
        self.fake = young_channels(("P", 3000, 10, 60), ("R", 1500, 10, 8), ("Q", 2000, 10, 10))
        self.run_finder(["t"], NOW)
        rows = self.sheet(NOW)[1:]
        self.assertEqual([r[1] for r in rows], [url("C_Q"), url("C_R"), url("C_P")])
        self.assertEqual([r[0] for r in rows], [200, 187.5, 50])

    def test_equal_scores_rank_by_subscribers(self):
        self.fake = young_channels(("Small", 1000, 1, 10), ("Big", 2000, 4, 20))  # both score exactly 100
        self.run_finder(["t"], NOW)
        rows = self.sheet(NOW)[1:]
        self.assertEqual([(r[0], r[1]) for r in rows], [(100, url("C_Big")), (100, url("C_Small"))])

    def test_the_score_is_sorted_by_its_exact_value_and_shown_with_one_decimal(self):
        self.fake = young_channels(("Exact", 5000, 10, 50), ("Higher", 3001, 10, 30), ("Third", 1000, 10, 3))
        self.run_finder(["t"], NOW)
        rows = self.sheet(NOW)[1:]
        # 333.33, 100.033, 100.0: the last two both show 100.0, but the exact order stands (more subscribers do not win)
        self.assertEqual([(r[0], r[1]) for r in rows],
                         [(333.3, url("C_Third")), (100, url("C_Higher")), (100, url("C_Exact"))])

    def test_the_age_counts_from_the_channel_creation_not_from_its_uploads(self):
        self.fake = young_channels(("Fresh", 3000, 2, 30), ("Bought", 9000, 2, 30))
        self.fake.channels["C_Bought"]["snippet"]["publishedAt"] = ago(400)  # an old channel with new uploads only
        self.fake.channels["C_Fresh"]["snippet"]["publishedAt"] = ago(60)  # its upload is 30 days old
        stats = self.run_finder(["t"], NOW)
        self.assertEqual((stats["channels"], stats["anomalies"]), (2, 1))
        self.assertEqual(self.sheet(NOW)[1][:4], [50, url("C_Fresh"), 3000, 60])  # 3000 subscribers / 60 days

    def test_a_channel_under_a_day_old_is_one_day_old_and_scores_its_subscribers(self):
        self.fake = young_channels(("Hours", 1400, 2, 5 / 24))  # created 5 hours ago
        self.run_finder(["t"], NOW)
        self.assertEqual(self.sheet(NOW)[1][:4], [1400, url("C_Hours"), 1400, 1])

    def test_a_creation_after_the_run_because_the_clock_runs_behind_is_one_day_old(self):
        self.fake = young_channels(("Ahead", 1400, 2, -2 / 24))  # created 2 hours after `now`
        self.run_finder(["t"], NOW)
        self.assertEqual(self.sheet(NOW)[1][:4], [1400, url("C_Ahead"), 1400, 1])

    def test_a_title_that_looks_like_a_formula_stays_text(self):
        self.fake.videos["v_new"]["snippet"]["title"] = '=HYPERLINK("x")'
        self.fake.videos["v_young"]["snippet"]["title"] = "@evil"
        self.fake.search[("-lofi", None)] = search_page(["v_new", "v_young"])
        self.run_finder(["-lofi"], NOW)
        self.assertEqual([r[5] for r in self.sheet(NOW)[1:]], ['=HYPERLINK("x")', "@evil"])
        self.assertEqual(self.phrases()[1][1], "-lofi")
        with zipfile.ZipFile(self.folder / finder.TABLE) as z:
            self.assertNotIn(b"<f>=", z.read("xl/worksheets/sheet2.xml"))

    def test_only_the_newest_runs_get_a_sheet_but_the_phrases_keep_every_run(self):
        later2 = NOW + timedelta(days=2)
        with mock.patch.object(finder, "MAX_RUN_SHEETS", 2):
            for now in (NOW, LATER, later2):
                self.run_finder(["a"], now)
        book = self.book()
        self.assertEqual([name for name, _ in book],
                         ["Фразы", finder.label(finder.stamp(later2)), finder.label(finder.stamp(LATER))])
        self.assertEqual(len(book[0][1]), 1 + 3)  # the header and one phrase row per run
        self.assertEqual(len(self.query("SELECT * FROM runs")), 3)  # the database keeps all of them

    def test_two_runs_with_the_same_label_give_one_sheet_the_newer(self):
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a", "b"], NOW)  # "b" hits the spent quota: an incomplete run, so another may follow
        self.fake.channels["C_new"] = channel("C_new", 2600, "UU_new", video_count=12, custom_url="@newlofi")
        half_a_minute = NOW + timedelta(seconds=30)
        self.run_finder(["a"], half_a_minute)
        book = self.book()
        self.assertEqual([name for name, _ in book], ["Фразы", finder.label(finder.stamp(NOW))])
        self.assertEqual(book[1][1][1][2], 2600)  # the newer run's numbers
        self.assertEqual(len(book[0][1]), 1 + 2)  # both runs are in the phrases

    def test_phrase_rows_come_newest_run_first_then_by_phrase_and_a_cut_phrase_says_yes(self):
        self.fake.search[("d", None)] = search_page(["v_new", "v_old"], "d2")
        self.fake.search[("d", "d2")] = ("error", 429, "rateLimitExceeded")  # the second page fails
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a", "d", "c"], NOW)
        self.run_finder(["a"], LATER)
        now_label, later_label = finder.label(finder.stamp(NOW)), finder.label(finder.stamp(LATER))
        self.assertEqual(self.phrases(), [PHRASE_HEADER,
                                          [later_label, "a", 8, 0, 0, 1, 1, 6, 3, 2, None],
                                          [now_label, "a", 8, 0, 0, 1, 1, 6, 3, 2, None],
                                          [now_label, "d", 2, 0, 0, 0, 0, 2, 2, 1, "да"]])

    def test_a_phrase_row_has_the_ta_count_right_after_the_keyword_black_list(self):
        self.fake.videos["v_old"]["snippet"]["title"] = "Rain Sounds"  # the keyword list
        self.fake.videos["v_small"]["snippet"]["defaultLanguage"] = "hi"  # TA by itself
        self.fake.channels["C_new"]["snippet"]["defaultLanguage"] = "en-IN"  # TA through its channel
        self.run_finder(["a"], NOW, blacklist=["sounds"], ta=ta_list("страна: IN", "язык: hi"))
        # of 8 found: 1 keyword list, 2 TA, 1 live, 1 short, 3 qualified (of them only C_young is a candidate)
        row = [finder.label(finder.stamp(NOW)), "a", 8, 1, 2, 1, 1, 3, 1, 1, None]
        self.assertEqual(self.phrases(), [PHRASE_HEADER, row])
        self.assertEqual(layout(self.folder / finder.TABLE)[1][0], PHRASE_WIDTHS)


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
                "v_short": video("v_short", "C_short", "PT19M"),
                "v_small": video("v_small", "C_small", "PT3H"),
                "v_long": video("v_long", "C_long", "PT10H"),  # no upper limit
                "v_girl": video("v_girl", "C_girl", "PT2H", channel_title="Lofi Girl"),
                "v_many": video("v_many", "C_many", "PT2H"),
                "v_hidden": video("v_hidden", "C_hidden", "PT2H"),
            },
            channels={
                "C_ok": channel("C_ok", 3000, "UU_ok"),
                "C_old": channel("C_old", 9000, "UU_old", created="2025-05-05T00:00:00Z"),
                "C_small": channel("C_small", 100, "UU_small"),
                "C_many": channel("C_many", 9000, "UU_many", video_count=500),
                "C_hidden": channel("C_hidden", None, "UU_hidden", hidden=True),
            },
            playlists={
                ("UU_ok", None): page(["2026-09-20T00:00:00Z"], ids=["v_ok"]),
                ("UU_old", None): page(["2026-10-01T00:00:00Z", "2025-05-05T00:00:00Z"]),
            },
        )

    def test_every_keyword_gets_a_row_that_adds_up(self):
        stats = self.run_finder(["x", "y"], NOW, blacklist=self.BLACKLIST)
        # x: ok+old+small qualify, rain is blacklisted, live and gone are live_or_bad, short is too_short
        # y: ok (also found by x) + long + many + hidden qualify, girl is blacklisted
        label = finder.label(finder.stamp(NOW))
        self.assertEqual(self.phrases(), [PHRASE_HEADER,
                                          [label, "x", 7, 1, 0, 2, 1, 3, 2, 1, None],
                                          [label, "y", 5, 1, 0, 0, 0, 4, 1, 1, None]])
        for row in self.phrases()[1:]:  # found = blacklisted + ta + live_or_bad + too_short + qualified
            self.assertEqual(row[2], sum(row[3:8]))
        self.assertEqual(stats, {"keywords": 2, "skipped_keywords": 0, "videos": 11, "qualified": 6, "channels": 2,
                                 "anomalies": 1, "new": 1, "quota_hit": False, "stale": False, "table": True,
                                 "recent": False})
        self.assertEqual(set(self.snapshots()), {"C_ok"})

    def test_blacklisted_videos_take_no_further_part(self):
        self.run_finder(["x", "y"], NOW, blacklist=self.BLACKLIST)
        requested = self.fake.ids_requested("channels")
        self.assertEqual(sorted(requested), ["C_hidden", "C_long", "C_many", "C_ok", "C_old", "C_small"])
        for gone in ("C_rain", "C_girl", "C_live", "C_short"):
            self.assertNotIn(gone, requested)
        videos = self.fake.ids_requested("videos", "contentDetails,snippet")
        self.assertEqual(len(videos), len(set(videos)))  # v_ok is found twice but looked up once

    def test_a_phrase_that_found_nothing_still_gets_its_row_in_every_run(self):
        self.run_finder(["x", "nothing"], NOW, blacklist=self.BLACKLIST)
        self.run_finder(["x", "nothing"], LATER, blacklist=self.BLACKLIST)
        now_label, later_label = finder.label(finder.stamp(NOW)), finder.label(finder.stamp(LATER))
        rows = self.phrases()[1:]
        self.assertEqual([(r[0], r[1]) for r in rows],
                         [(later_label, "nothing"), (later_label, "x"), (now_label, "nothing"), (now_label, "x")])
        self.assertEqual(rows[0][2:], [0, 0, 0, 0, 0, 0, 0, 0, None])  # an empty cell is not written


class NoOpTest(RunCase):
    """A spent quota before anything was collected is a quiet no-op: the database is not touched."""

    def setUp(self):
        super().setUp()
        self.fake.search[("a", None)] = ("error", 429, "rateLimitExceeded")  # how the exhausted bucket answers

    def no_op(self, now=NOW):
        with self.assertLogs("finder", level="INFO") as logs:
            return self.run_finder(["a"], now), logs

    def dump(self):
        return [self.query("SELECT * FROM %s ORDER BY 1" % table) for table in ("runs", "snapshots", "funnel")]

    def test_quota_already_used_up_is_a_quiet_no_op_in_an_empty_folder(self):
        stats, logs = self.no_op()
        self.assertEqual(stats, NO_OP_STATS)
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.INFO, QUOTA_INFO % "rateLimitExceeded")])
        self.assertEqual([ep for ep, _ in self.fake.calls], ["search"])  # nothing after the failed search
        self.assertEqual([p.name for p in self.folder.iterdir()], ["last_ok.txt"])  # no finder.db, no workbook
        self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp(NOW))  # clock started

    def test_no_op_leaves_the_database_alone_and_rebuilds_the_workbook(self):
        self.fake.search[("a", None)] = search_page(["v_new"])
        self.run_finder(["a"], NOW)  # a working run first
        before, book = self.dump(), self.book()
        (self.folder / finder.TABLE).unlink()
        self.fake.search[("a", None)] = ("error", 429, "rateLimitExceeded")
        self.fake.calls.clear()
        stats, _ = self.no_op(LATER)
        self.assertEqual(stats, dict(NO_OP_STATS, table=True))
        self.assertEqual([ep for ep, _ in self.fake.calls], ["search"])
        self.assertEqual(self.dump(), before)
        self.assertEqual(self.book(), book)  # the workbook is back, from the database
        self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp(NOW))  # no success

    def test_quota_exceeded_403_on_the_first_search_is_also_a_no_op(self):
        with self.assertLogs("finder", level="INFO"):
            stats = self.run_finder(["b"], NOW)  # "b" answers 403 quotaExceeded
        self.assertTrue(stats["quota_hit"])
        self.assertEqual(stats["videos"], 0)
        self.assertFalse(self.db.exists())

    def test_quota_after_keywords_that_found_nothing_is_still_a_no_op(self):
        with self.assertLogs("finder", level="INFO"):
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


class RecentRunTest(RunCase):
    """At most one complete run per 20 hours; an incomplete run does not count, so the next try carries on."""

    def complete_flags(self):
        return [r["complete"] for r in self.query("SELECT complete FROM runs ORDER BY run_at")]

    def test_a_try_19_hours_after_a_complete_run_does_nothing_but_rebuild_the_workbook(self):
        self.run_finder(["a"], NOW)
        self.assertEqual(self.complete_flags(), [1])
        book = self.book()
        (self.folder / finder.TABLE).unlink()
        self.fake.calls.clear()
        with self.assertLogs("finder", level="INFO") as logs:
            stats = self.run_finder(["a"], NOW + timedelta(hours=19))
        self.assertEqual(self.fake.calls, [])  # no API call at all
        self.assertEqual(stats, dict(NO_OP_STATS, quota_hit=False, recent=True, table=True))
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.INFO, RECENT_INFO % (19.0, 20))])
        self.assertEqual(self.book(), book)  # rebuilt from the database
        self.assertEqual(self.complete_flags(), [1])  # no new run
        self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp(NOW))

    def test_a_try_21_hours_after_a_complete_run_is_a_normal_working_run(self):
        self.run_finder(["a"], NOW)
        self.fake.calls.clear()
        stats = self.run_finder(["a"], NOW + timedelta(hours=21))
        self.assertFalse(stats["recent"])
        self.assertEqual((stats["keywords"], stats["anomalies"]), (1, 2))
        self.assertEqual(self.searches(), ["a", "a"])
        self.assertEqual(self.complete_flags(), [1, 1])

    def test_the_pause_ends_at_exactly_20_hours(self):
        self.run_finder(["a"], NOW)
        self.fake.calls.clear()
        self.assertFalse(self.run_finder(["a"], NOW + timedelta(hours=20))["recent"])
        self.assertTrue(self.searches())

    def test_a_run_with_a_cut_phrase_is_incomplete_and_the_next_try_searches_again(self):
        self.fake.search[("d", None)] = search_page(["v_new", "v_old"], "d2")
        self.fake.search[("d", "d2")] = ("error", 429, "rateLimitExceeded")  # the second page fails
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a", "d"], NOW)
        self.assertEqual((self.funnel()["d"]["cut"], self.complete_flags()), (1, [0]))
        self.fake.search[("d", "d2")] = search_page([])  # the quota is back
        self.fake.calls.clear()
        stats = self.run_finder(["a", "d"], NOW + timedelta(hours=2))
        self.assertFalse(stats["recent"])
        self.assertEqual(self.searches(), ["a", "a", "d", "d"])
        self.assertEqual(self.complete_flags(), [0, 1])

    def test_a_search_error_on_a_phrase_that_found_nothing_also_makes_the_run_incomplete(self):
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a", "b"], NOW)  # "b" fails before it finds anything: deleted, not "cut"
        self.assertEqual(({r["cut"] for r in self.query("SELECT cut FROM funnel")}, self.complete_flags()), ({0}, [0]))
        self.fake.calls.clear()
        stats = self.run_finder(["a"], NOW + timedelta(hours=2))
        self.assertFalse(stats["recent"])
        self.assertEqual(self.searches(), ["a", "a"])
        self.assertEqual(self.complete_flags(), [0, 1])

    def test_a_run_whose_channel_checks_stopped_on_a_network_error_is_incomplete(self):
        healthy = self.fake.playlists[("UU_young", None)]
        self.fake.playlists[("UU_young", None)] = ("error", 503, "backendError")
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a"], NOW)
        self.assertEqual(self.complete_flags(), [0])
        self.fake.playlists[("UU_young", None)] = healthy
        self.fake.calls.clear()
        stats = self.run_finder(["a"], NOW + timedelta(hours=2))
        self.assertFalse(stats["recent"])
        self.assertEqual((self.searches(), stats["anomalies"]), (["a", "a"], 2))
        self.assertEqual(self.complete_flags(), [0, 1])

    def test_the_quota_no_op_writes_no_run_and_is_not_a_recent_skip(self):
        self.run_finder(["a"], NOW)
        self.fake.search[("a", None)] = ("error", 429, "rateLimitExceeded")
        with self.assertLogs("finder", level="INFO") as logs:
            stats = self.run_finder(["a"], NOW + timedelta(hours=21))
        self.assertEqual(stats, dict(NO_OP_STATS, table=True))
        self.assertEqual([r.getMessage() for r in logs.records], [QUOTA_INFO % "rateLimitExceeded"])
        self.assertEqual(self.complete_flags(), [1])


class ExcelLockTest(RunCase):
    def test_a_workbook_open_in_excel_is_a_warning_and_the_next_run_catches_up(self):
        with mock.patch.object(finder.os, "replace", side_effect=PermissionError), \
                self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW)  # returns normally: no exception
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records], [(logging.WARNING, LOCKED)])
        self.assertFalse(stats["table"])
        self.assertEqual(self.query("SELECT run_at FROM runs"), [{"run_at": finder.stamp(NOW)}])  # the data is saved
        self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp(NOW))
        self.assertEqual({p.name for p in self.folder.iterdir()}, {"finder.db", "last_ok.txt"})  # no half-written file

        self.fake.search[("a", None)] = ("error", 429, "rateLimitExceeded")  # the next run: Excel is closed, quota gone
        with self.assertLogs("finder", level="INFO"):
            stats = self.run_finder(["a"], LATER)
        self.assertEqual(stats, dict(NO_OP_STATS, table=True))
        self.assertEqual([name for name, _ in self.book()], ["Фразы", finder.label(finder.stamp(NOW))])


class MainTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        (self.tmp / ".env").write_text("YT_API_KEY=k\n", encoding="utf-8")
        (self.tmp / "keywords.txt").write_text("lofi\n", encoding="utf-8")
        finder.CALLS.clear()  # module state: main() reads it, and a test may fill it
        self.addCleanup(finder.CALLS.clear)
        for patcher in (mock.patch.object(finder, "BASE", self.tmp),
                        mock.patch.object(finder, "API_KEY", None),  # main() sets it; restored afterwards
                        mock.patch.object(finder, "SHEETS_URL", None),
                        mock.patch.object(finder, "SHEETS_TOKEN", None),
                        mock.patch.object(finder.logging, "basicConfig"),  # no handlers leak into other tests
                        mock.patch.object(finder.logging, "FileHandler")):  # and no log file is left open
            patcher.start()
            self.addCleanup(patcher.stop)

    def main_exits(self, level="ERROR"):
        """Runs main() expecting exit code 1; returns the (level number, text) of what it logged."""
        with self.assertLogs("finder", level=level) as logs, self.assertRaises(SystemExit) as raised:
            finder.main()
        self.assertEqual(raised.exception.code, 1)
        return [(r.levelno, r.getMessage()) for r in logs.records]

    def test_a_missing_key_says_where_to_put_it(self):
        (self.tmp / ".env").write_text("# no key here\n", encoding="utf-8")
        self.assertEqual(self.main_exits(), [(logging.ERROR, "Впишите ключ в %s строкой YT_API_KEY=...: ключа нет"
                                              % (self.tmp / ".env"))])

    def test_an_empty_keywords_file_says_where_to_put_the_phrases(self):
        (self.tmp / "keywords.txt").write_text("# only a comment\n", encoding="utf-8")
        self.assertEqual(self.main_exits(), [(logging.ERROR, "Впишите фразы в %s, по одной в строке: файл пуст"
                                              % (self.tmp / "keywords.txt"))])

    def test_failure_log_names_the_api_reason(self):
        with mock.patch.object(finder, "api", side_effect=http_error(403, "accessNotConfigured")):
            records = self.main_exits()
        self.assertEqual(records, [(logging.ERROR, "Посмотрите причину ниже: запуск не удался (accessNotConfigured)")])

    def test_quota_already_used_up_is_not_a_failure(self):
        with (mock.patch.object(finder, "api", side_effect=http_error(429, "rateLimitExceeded")),
              self.assertLogs("finder", level="INFO") as logs):
            finder.main()  # returns normally: exit code 0, so a scheduled re-run is harmless
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.INFO, QUOTA_INFO % "rateLimitExceeded"),
                          (logging.INFO, COUNTER_INFO % (0, 0))])  # no ERROR, no summary line
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), [".env", "keywords.txt", "last_ok.txt"])

    def test_a_recent_complete_run_is_skipped_with_exit_code_0(self):
        now = datetime.now(timezone.utc)
        with closing(sqlite3.connect(self.tmp / "finder.db")) as con, con:
            con.executescript(finder.SCHEMA)
            con.execute("INSERT INTO runs VALUES (?, 1)", (finder.stamp(now - timedelta(hours=3)),))
        with mock.patch.object(finder, "api") as api, self.assertLogs("finder", level="INFO") as logs:
            finder.main()  # returns normally; no "open the table" line either
        api.assert_not_called()
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.INFO, RECENT_INFO % (3.0, 20)), (logging.INFO, COUNTER_INFO % (0, 0))])

    def test_a_stale_no_op_is_a_failure(self):
        old = datetime.now(timezone.utc) - timedelta(hours=31)
        (self.tmp / "last_ok.txt").write_text(finder.stamp(old), encoding="utf-8")
        with mock.patch.object(finder, "api", side_effect=http_error(429, "rateLimitExceeded")):
            records = self.main_exits(level="INFO")
        self.assertEqual(records, [(logging.INFO, QUOTA_INFO % "rateLimitExceeded"),
                                   (logging.INFO, COUNTER_INFO % (0, 0)), (logging.ERROR, STALE_ERROR)])

    def test_all_keywords_blacklisted_is_a_failure(self):
        (self.tmp / "blacklist.txt").write_text("# terms\nLOFI\n", encoding="utf-8")
        with mock.patch.object(finder, "api") as api:
            records = self.main_exits()
        api.assert_not_called()
        # run()'s own line only, not the "run failed" traceback of main()
        self.assertEqual(records, [(logging.ERROR, ALL_DROPPED % 1)])

    def test_all_keywords_on_the_ta_list_is_a_failure(self):
        (self.tmp / "tags_ta.txt").write_text("# TA\n[Индия]\nстрана: IN\nlofi\n", encoding="utf-8")
        with mock.patch.object(finder, "api") as api:
            records = self.main_exits()
        api.assert_not_called()
        self.assertEqual(records, [(logging.ERROR, ALL_DROPPED % 1)])

    def test_the_last_line_says_what_to_open_or_close(self):
        for table, first in ((True, "Откройте аномалии.xlsx"), (False, "Закройте аномалии.xlsx в Excel")):
            with self.subTest(table=table):
                stats = dict(NO_OP_STATS, keywords=2, quota_hit=False, anomalies=3, new=1, channels=4, videos=50,
                             qualified=7, table=table)
                with mock.patch.object(finder, "run", return_value=stats), \
                        self.assertLogs("finder", level="INFO") as logs:
                    finder.main()  # exit code 0
                summary = first + ": аномалий 3 (новых 1); каналов 4, видео 50, подошло 7, фраз 2"
                self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                                 [(logging.INFO, COUNTER_INFO % (0, 0)), (logging.INFO, summary)])

    def test_the_calls_this_run_spent_are_logged_right_after_the_run_before_the_summary(self):
        finder.CALLS.update({"search": 2, "videos": 3, "channels": 1})
        stats = dict(NO_OP_STATS, keywords=2, quota_hit=False, table=True)
        with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO") as logs:
            finder.main()
        messages = [r.getMessage() for r in logs.records]
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0], COUNTER_INFO % (2, 4))  # 2 searches, and 3 + 1 other calls
        self.assertTrue(messages[1].startswith("Откройте аномалии.xlsx"))  # the summary comes after it

    def test_the_calls_this_run_spent_are_logged_before_the_failure_exit_of_a_stale_run(self):
        finder.CALLS.update({"search": 2, "videos": 3, "channels": 1})
        with mock.patch.object(finder, "run", return_value=dict(NO_OP_STATS, stale=True)):
            records = self.main_exits(level="INFO")
        self.assertEqual(records, [(logging.INFO, COUNTER_INFO % (2, 4)), (logging.ERROR, STALE_ERROR)])

    def test_the_calls_this_run_spent_are_logged_before_the_failure_message_when_run_raises(self):
        finder.CALLS.update({"search": 2, "videos": 3, "channels": 1})
        with mock.patch.object(finder, "run", side_effect=http_error(503, "backendError")):
            records = self.main_exits(level="INFO")  # the exit code is still 1
        self.assertEqual(records, [(logging.INFO, COUNTER_INFO % (2, 4)),
                                   (logging.ERROR, "Посмотрите причину ниже: запуск не удался (backendError)")])

    def test_the_blacklist_files_are_optional(self):
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "run", return_value=stats) as run, self.assertLogs("finder", level="INFO"):
            finder.main()  # there is no blacklist.txt and no tags_ta.txt in the folder
        self.assertEqual(run.call_args.args[:3], (["lofi"], [], self.tmp))
        self.assertIsInstance(run.call_args.args[3], datetime)
        self.assertEqual(len(run.call_args.args), 5)
        self.assertEqual(run.call_args.args[4], finder.NO_TA)  # no tags, no rules: an empty black list of TA

    def test_the_blacklist_file_is_passed_to_run(self):
        (self.tmp / "blacklist.txt").write_text("﻿# terms\nRain\n\n  jazz cafe  \n", encoding="utf-8")
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "run", return_value=stats) as run, self.assertLogs("finder", level="INFO"):
            finder.main()
        self.assertEqual(run.call_args.args[1], ["Rain", "jazz cafe"])

    def test_the_rules_behind_the_tags_are_parsed_and_passed_to_run_as_the_fifth_argument(self):
        (self.tmp / "tags_ta.txt").write_text("\ufeff# TA\n[Индия]\nстрана: in\n\nЯЗЫК: HI\nBollywood\n", encoding="utf-8")
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "run", return_value=stats) as run, self.assertLogs("finder", level="INFO"):
            finder.main()
        self.assertEqual(len(run.call_args.args), 5)
        ta = run.call_args.args[4]
        self.assertEqual((ta["countries"], ta["languages"]), ({"in"}, {"hi"}))
        self.assertTrue(ta["words"].search("Best of BOLLYWOOD"))

    def test_the_lists_of_the_sheet_are_read_before_the_phrases(self):
        (self.tmp / ".env").write_text("YT_API_KEY=k\nSHEETS_WEBHOOK_URL=https://x.invalid/exec\n"
                                       "SHEETS_WEBHOOK_TOKEN=tok\n", encoding="utf-8")
        answer = json.dumps({"keywords": ["lofi 2", "jazz"], "blacklist": ["rain"]}).encode()
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: io.BytesIO(answer)), \
                mock.patch.object(finder, "run", return_value=stats) as run, \
                self.assertLogs("finder", level="INFO"):
            finder.main()
        self.assertEqual(run.call_args.args[:3], (["lofi 2", "jazz"], ["rain"], self.tmp))

    def test_the_tags_of_the_sheet_reach_run_as_parsed_rules(self):
        (self.tmp / ".env").write_text("YT_API_KEY=k\nSHEETS_WEBHOOK_URL=https://x.invalid/exec\n"
                                       "SHEETS_WEBHOOK_TOKEN=tok\n", encoding="utf-8")
        (self.tmp / "tags_ta.txt").write_text("[Индия]\nстрана: IN\nязык: hi\nBollywood\n[Нигерия]\nстрана: NG\n",
                                              encoding="utf-8")
        answer = json.dumps({"keywords": ["lofi"], "ta": ["индия "]}).encode()  # case and spacing do not matter
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: io.BytesIO(answer)), \
                mock.patch.object(finder, "run", return_value=stats) as run, \
                self.assertLogs("finder", level="INFO"):
            finder.main()
        ta = run.call_args.args[4]  # Nigeria is in the tag file but not in the Sheet: not on
        self.assertEqual((ta["countries"], ta["languages"]), ({"in"}, {"hi"}))
        self.assertTrue(ta["words"].search("Best of BOLLYWOOD"))

    def test_the_sheet_address_and_token_are_read_from_env(self):
        (self.tmp / ".env").write_text("YT_API_KEY=k\nSHEETS_WEBHOOK_URL='https://script.google.com/x/exec'\n"
                                       'SHEETS_WEBHOOK_TOKEN="tok"\n', encoding="utf-8")
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO"):
            finder.main()
        self.assertEqual((finder.SHEETS_URL, finder.SHEETS_TOKEN), ("https://script.google.com/x/exec", "tok"))


class ShippedFilesTest(unittest.TestCase):
    """The real blacklist.txt and tags_ta.txt of the repo folder: read only, no network."""

    @staticmethod
    def shipped_ta():
        library = finder.read_tags(REPO / finder.TAGS_FILE)
        rules, unknown = finder.expand_tags([title for title, _ in library.values()], library)
        assert rules and not unknown
        return finder.parse_ta(rules)

    def test_the_keyword_blacklist_has_asmr_next_to_the_older_terms(self):
        terms = finder.read_lines(REPO / "blacklist.txt")
        wanted = {"ambient", "камины", "дождь", "jazz cafe", "lofi girl", "ASMR", "камин", "дожд"}
        self.assertEqual(wanted - set(terms), set())
        self.assertEqual(classify([video("v", "C", "PT2H", title="Relaxing Asmr Sounds")], terms)["v"]["bucket"],
                         "blacklisted")

    def test_the_ta_blacklist_names_the_five_countries_and_their_languages(self):
        ta = self.shipped_ta()
        self.assertEqual(ta["countries"], {"in", "pk", "id", "ph", "ng"})
        self.assertLessEqual({"hi", "ur", "id", "fil", "yo"}, ta["languages"])

    def test_titles_of_the_listed_audiences_hit_and_ordinary_ones_do_not(self):
        ta = self.shipped_ta()
        hits = ["Hindi Songs ❤️ 90’s Old Hindi Songs 💘 90s Hits Hindi Songs 💚 Udit Narayan, Alka Yagnik, Kumar Sanu",
                "OPM Love Songs Of All Time🌿Masarap Balikan | Nonstop Medley | OPM Nostalgia Medley 70s 80s 90s",
                "Hindi Purane Geet | Filmy Gaane | 90's Old Hits | 90s Evergreen Songs",
                "OPM Memory Lane 🌙 Slow Rock Pinoy Love Songs ❤️ 70s 80s 90s Classics",
                "Lagu Pop Indonesia Terbaik", "Naija Afrobeats Mix 2026", "हिंदी गाने",
                "Mohd Rafi Hits | Old Hindi Songs", "#hindisongs Mix", "Sholawat Nabi Terbaru",
                "Wizkid Davido Burna Boy Mix"]
        misses = ["Relaxing Piano Music for Stress Relief & Sleep", "Music for coding and development",
                  "Best Love Songs of the 70s 80s 90s 💕 🌹Greatest Romantic Oldies Ever", "Desire - Piano Cover",
                  "Indiana Jones Theme Piano", "Native American Indian Flute Music for Relaxation",
                  "Sonidos de lagos para dormir", "ॐ Deep Meditation Music ॐ"]
        for title in hits:
            self.assertTrue(finder.ta_hit(ta, title), title)
        for title in misses:
            self.assertFalse(finder.ta_hit(ta, title), title)


class SheetsCellTest(unittest.TestCase):
    def test_a_link_is_a_formula_and_text_that_would_run_as_one_stays_text(self):
        cases = [(None, ""), (7, 7), (53.2, 53.2), ("plain", "plain"),
                 ("https://x.y/@a", '=HYPERLINK("https://x.y/@a")'),
                 ('=IMPORTXML("u")', "'" + '=IMPORTXML("u")'), ("-- lofi --", "'-- lofi --"), ("+1", "'+1"),
                 ("@home", "'@home")]
        for value, cell in cases:
            self.assertEqual(finder.sheets_cell(value), cell)


class SheetsPushTest(RunCase):
    URL = "https://script.google.com/macros/s/ID/exec"
    FAILED = "Google-таблица не обновилась (%s): данные сохранены, следующий запуск её допишет"

    def setUp(self):
        super().setUp()
        self.sent = []
        self.answer = b"ok 2"
        for patcher in (mock.patch.object(finder, "SHEETS_URL", self.URL),
                        mock.patch.object(finder, "SHEETS_TOKEN", "TOK"),
                        mock.patch.object(finder.urllib.request, "urlopen", self.fake_urlopen)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def fake_urlopen(self, request, timeout=None):
        self.sent.append((request, timeout))
        if isinstance(self.answer, Exception):
            raise self.answer
        return io.BytesIO(self.answer)

    def test_a_run_is_pushed_as_the_newest_run_in_anomalies_then_the_lists_then_the_phrases(self):
        self.assertTrue(self.run_finder(["a"], NOW)["table"])
        (request, timeout), = self.sent
        self.assertEqual((request.full_url, request.get_method(), request.get_header("Content-type")),
                         (self.URL, "POST", "application/json"))
        self.assertEqual(timeout, finder.SHEETS_TIMEOUT)
        payload = json.loads(request.data)
        self.assertEqual(payload["token"], "TOK")
        run, lists, phrases = payload["sheets"]  # the newest run, the tab people edit, the phrases
        self.assertEqual(lists, {"name": "Списки", "mode": "keep"})  # only its place is set: the content is theirs
        self.assertEqual((phrases["name"], phrases["mode"], phrases["rows"][0]), ("Фразы", "replace", PHRASE_HEADER))
        self.assertEqual((run["name"], run["mode"], run["widths"]), ("Аномалии", "replace", [9, 45, 13, 14, 20, 60, 15]))
        self.assertEqual(run["rows"], [
            RUN_HEADER,
            [53.2, '=HYPERLINK("https://www.youtube.com/@newlofi")', 2500, 47, 900, 'Rain, "Lofi" & Chill', "2026-09-30"],
            [50, '=HYPERLINK("%s")' % url("C_young"), 1800, 36, 77, "v_young", "2026-09-01"]])

    def test_older_runs_stay_in_the_workbook_only_and_anomalies_shows_the_newest(self):
        self.run_finder(["a"], NOW)
        self.fake.search[("e", None)] = search_page(["v_new"])
        self.fake.channels["C_young"]["statistics"]["subscriberCount"] = "900"  # no longer big enough
        self.run_finder(["e"], LATER)
        newest = json.loads(self.sent[-1][0].data)["sheets"]
        self.assertEqual([(t["name"], t["mode"]) for t in newest],
                         [("Аномалии", "replace"), ("Списки", "keep"), ("Фразы", "replace")])
        self.assertEqual([r[1] for r in newest[0]["rows"][1:]], ['=HYPERLINK("https://www.youtube.com/@newlofi")'])

    def test_without_an_address_and_token_nothing_is_sent(self):
        for name in ("SHEETS_URL", "SHEETS_TOKEN"):
            with self.subTest(missing=name), mock.patch.object(finder, name, None):
                finder.push_sheets([("Фразы", [10], [["h"]])])
                finder.load_lists(self.folder)
        self.assertEqual(self.sent, [])

    def test_only_a_real_run_pushes_not_a_skipped_one(self):
        self.run_finder(["a"], NOW)
        with self.assertLogs("finder", level="INFO"):
            self.assertTrue(self.run_finder(["a"], NOW + timedelta(hours=1))["recent"])
        self.assertEqual(len(self.sent), 1)

    def test_a_failed_push_is_a_warning_and_the_run_is_still_saved(self):
        self.answer = TimeoutError("timed out")
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW)
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.WARNING, self.FAILED % "TimeoutError")])
        self.assertTrue(stats["table"])
        self.assertEqual(self.query("SELECT run_at FROM runs"), [{"run_at": finder.stamp(NOW)}])
        self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp(NOW))

    def test_a_refusal_names_the_answer_and_never_the_token_or_address(self):
        self.answer = b"forbidden"
        with self.assertLogs("finder", level="WARNING") as logs:
            self.run_finder(["a"], NOW)
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.WARNING, "Google-таблица не обновилась (ответ: forbidden): "
                                            "проверьте токен и адрес в .env")])

    def test_a_workbook_open_in_excel_does_not_stop_the_push(self):
        with mock.patch.object(finder.os, "replace", side_effect=PermissionError), \
                self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW)
        self.assertEqual([r.getMessage() for r in logs.records], [LOCKED])
        self.assertFalse(stats["table"])
        self.assertEqual(len(self.sent), 1)


class TagsTest(unittest.TestCase):
    LIBRARY = """# comment
stray line before any block

[Индия]
страна: IN
# a comment inside
hindi

[ Вьетнамцы ]
страна: VN
nguyen
[]
dropped: the empty title ends the block
[Индия]
hindi
bollywood
"""

    def library(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "tags.txt").write_text(self.LIBRARY, encoding="utf-8")
            return finder.read_tags(Path(d) / "tags.txt")

    def test_blocks_are_read_by_title_and_a_repeated_title_goes_on(self):
        self.assertEqual(self.library(), {"индия": ("Индия", ["страна: IN", "hindi", "hindi", "bollywood"]),
                                          "вьетнамцы": ("Вьетнамцы", ["страна: VN", "nguyen"])})

    def test_a_missing_file_has_no_tags(self):
        self.assertEqual(finder.read_tags(Path("/nonexistent/tags.txt")), {})

    def test_tags_unroll_in_order_once_and_the_unknown_are_named_as_typed(self):
        rules, unknown = finder.expand_tags(["вьетнамцы", "  ИНДИЯ ", "Тайцы", "Индия"], self.library())
        self.assertEqual(rules, ["страна: VN", "nguyen", "страна: IN", "hindi", "bollywood"])
        self.assertEqual(unknown, ["Тайцы"])

    def test_yo_and_ye_are_the_same_letter_for_people(self):
        self.assertEqual(finder.tag_key("  Чёрные   Списки "), finder.tag_key("черные списки"))

    def test_the_shipped_breakdown_covers_the_five_countries_of_the_old_list(self):
        library = finder.read_tags(finder.BASE / finder.TAGS_FILE)
        titles = [title for title, _ in library.values()]
        self.assertEqual(titles, ["Индия", "Пакистан", "Индонезия", "Филиппины", "Нигерия"])
        rules, unknown = finder.expand_tags(titles, library)
        self.assertEqual(unknown, [])
        self.assertEqual(len(rules), 153)  # 155 lines, "язык: pa" and "punjabi" are in two blocks
        self.assertTrue({"страна: IN", "страна: PK", "страна: ID", "страна: PH", "страна: NG"} <= set(rules))
        self.assertFalse([r for r in rules if r.startswith(("#", "["))])


class ListsTest(unittest.TestCase):
    URL = "https://script.google.com/macros/s/ID/exec"
    LIBRARY = "[Индия]\nстрана: IN\nhindi\n\n[Вьетнамцы]\nстрана: VN\nnguyen\n"
    KEYWORDS = "# phrases\nrelax\n\nold songs\n"
    BLACKLIST = "ambient\n# stems\nдожд\n"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for name, text in (("keywords.txt", self.KEYWORDS), ("blacklist.txt", self.BLACKLIST),
                           ("tags_ta.txt", self.LIBRARY)):
            (self.folder / name).write_text(text, encoding="utf-8")
        self.sent = []
        self.answer = self.sheet(["relax", "lofi"], ["rain", 7], ["Индия", "вьетнамцы"])
        for patcher in (mock.patch.object(finder, "SHEETS_URL", self.URL),
                        mock.patch.object(finder, "SHEETS_TOKEN", "TOK"),
                        mock.patch.object(finder.urllib.request, "urlopen", self.fake_urlopen)):
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def sheet(keywords, blacklist, ta):
        return json.dumps({"keywords": keywords, "blacklist": blacklist, "ta": ta}).encode()

    def fake_urlopen(self, request, timeout=None):
        self.sent.append(json.loads(request.data))
        if isinstance(self.answer, Exception):
            raise self.answer
        return io.BytesIO(self.answer)

    def cache(self):
        return json.loads((self.folder / finder.LISTS_CACHE).read_text(encoding="utf-8"))

    def load(self, level="INFO"):
        with self.assertLogs("finder", level=level) as logs:
            lists = finder.load_lists(self.folder)
        return lists, [(r.levelno, r.getMessage()) for r in logs.records]

    def test_without_a_sheet_the_files_are_read_and_every_tag_is_on(self):
        with mock.patch.object(finder, "SHEETS_URL", None):
            lists = finder.load_lists(self.folder)
        self.assertEqual(lists, {"keywords": ["relax", "old songs"], "blacklist": ["ambient", "дожд"],
                                 "ta": ["страна: IN", "hindi", "страна: VN", "nguyen"]})
        self.assertEqual(self.sent, [])
        self.assertFalse((self.folder / finder.LISTS_CACHE).exists())

    def test_the_sheet_wins_comments_and_blank_cells_go_and_tags_are_unrolled(self):
        lists, logs = self.load()
        self.assertEqual(lists, {"keywords": ["relax", "lofi"], "blacklist": ["rain", "7"],
                                 "ta": ["страна: IN", "hindi", "страна: VN", "nguyen"]})
        self.assertEqual(logs, [(logging.INFO, "Списки из вкладки «Списки»: фраз 2, чёрный список 2, тегов ЦА 2")])
        self.assertEqual(self.cache(), {"keywords": ["relax", "lofi"], "blacklist": ["rain", "7"],
                                        "ta": ["Индия", "вьетнамцы"]})  # tags, not rules

    def test_the_request_seeds_a_new_tab_from_the_files_and_offers_the_tags(self):
        self.load()
        self.assertEqual(self.sent, [{"token": "TOK", "lists": [
            {"key": "keywords", "lines": ["relax", "old songs"]},  # the comment and the blank line are not sent
            {"key": "blacklist", "lines": ["ambient", "дожд"]},
            {"key": "ta", "lines": ["Индия", "Вьетнамцы"], "choices": ["Индия", "Вьетнамцы"]}]}])

    def test_the_last_good_read_seeds_a_tab_that_was_deleted(self):
        self.load()
        self.sent.clear()
        self.load()
        self.assertEqual([(x["key"], x["lines"]) for x in self.sent[0]["lists"]],
                         [("keywords", ["relax", "lofi"]), ("blacklist", ["rain", "7"]),
                          ("ta", ["Индия", "вьетнамцы"])])

    def test_an_unreachable_sheet_falls_back_to_the_last_good_read_then_to_the_files(self):
        self.load()
        self.answer = TimeoutError("timed out")
        lists, logs = self.load(level="WARNING")
        self.assertEqual(lists["keywords"], ["relax", "lofi"])
        self.assertEqual(logs, [(logging.WARNING, "Списки из Google-таблицы не прочитаны (TimeoutError): беру прежние")])
        (self.folder / finder.LISTS_CACHE).unlink()
        lists, _ = self.load(level="WARNING")
        self.assertEqual(lists["keywords"], ["relax", "old songs"])

    def test_an_answer_that_is_not_a_set_of_lists_is_a_warning_and_the_files_stay(self):
        for answer, shown in ((b"forbidden", "forbidden"), (b"[]", "[]"), (b"", "пусто")):
            with self.subTest(answer=answer):
                self.answer = answer
                lists, logs = self.load(level="WARNING")
                self.assertEqual(logs, [(logging.WARNING, "Списки из Google-таблицы не прочитаны (ответ: %s): "
                                                          "проверьте токен и адрес в .env" % shown)])
                self.assertEqual(lists["keywords"], ["relax", "old songs"])
        self.assertFalse((self.folder / finder.LISTS_CACHE).exists())

    def test_an_empty_phrase_column_keeps_the_previous_phrases_but_an_empty_black_list_is_empty(self):
        self.answer = self.sheet([], [], ["Индия"])
        lists, logs = self.load(level="WARNING")
        self.assertEqual(lists, {"keywords": ["relax", "old songs"], "blacklist": [], "ta": ["страна: IN", "hindi"]})
        self.assertEqual(logs, [(logging.WARNING, "На вкладке «Списки» нет ни одной фразы: беру прежние")])
        self.assertEqual(self.cache()["blacklist"], [])

    def test_a_tag_without_a_breakdown_is_named_and_does_nothing(self):
        self.answer = self.sheet(["relax"], [], ["Индия", "Тайцы"])
        lists, logs = self.load(level="WARNING")
        self.assertEqual(lists["ta"], ["страна: IN", "hindi"])
        self.assertEqual(logs, [(logging.WARNING, "Теги ЦА без разбора не действуют: Тайцы. Опишите их в tags_ta.txt")])

    def test_a_cache_that_cannot_be_written_is_a_warning_and_the_lists_still_load(self):
        real = Path.write_text

        def write_text(path, *args, **kwargs):
            if path.name == finder.LISTS_CACHE:
                raise PermissionError
            return real(path, *args, **kwargs)

        with mock.patch.object(Path, "write_text", write_text):
            lists, logs = self.load(level="WARNING")
        self.assertEqual(lists["keywords"], ["relax", "lofi"])
        self.assertEqual(logs, [(logging.WARNING, "Не удалось записать lists_cache.json (PermissionError): "
                                                  "при сбое таблицы возьму файлы")])

    def test_a_broken_cache_is_ignored(self):
        for text in ("{not json", "[]", '{"keywords": 5}', "\xff"):
            with self.subTest(text=text):
                (self.folder / finder.LISTS_CACHE).write_bytes(text.encode("latin-1"))
                self.sent.clear()
                self.load()
                self.assertEqual(self.sent[0]["lists"][0]["lines"], ["relax", "old songs"])  # seeded from the files


class XlsxTest(unittest.TestCase):
    SHEETS =[("Фразы", [10, 20], [["Фраза", "Найдено"], ["relax", 250]]),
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
