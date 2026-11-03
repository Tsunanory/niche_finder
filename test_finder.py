import http.client
import io
import json
import logging
import math
import os
import random
import re
import sqlite3
import tempfile
import time
import unittest
import urllib.error
import zipfile
from bisect import bisect_left
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from unittest.mock import patch
from xml.etree import ElementTree as ET

import finder

finder.PAUSE = 0  # the 3-second pause before every API call is for the real API
finder.LEDGER_FILE = ""  # the quota day's count belongs to the real run: a test must not write it into the checkout (unittest does not load conftest.py)

REPO = Path(__file__).resolve().parent  # the shipped blacklist.txt and tags_ta.txt live here (read only)
NOW = datetime(2026, 10, 7, 3, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(days=1)
PHRASE_HEADER = ["Дата поиска", "Фраза", "Дата добавления", "Поисков всего", "Видео всего", "Видео с просмотрами",
                 "Просмотров в среднем", "Просмотры к норме", "key_score", "Найдено видео", "Чёрный список ключевиков",
                 "Чёрный список ЦА", "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий",
                 "Прервано", "Поисков в запуске", "Окно с", "Окно по", "Выдача целиком", "Видео в сутки",
                 "Новых аномалий", "Через обход", "Архианомалия", "Рост числа новых видео", "Новых на 100 поисков",
                 "Новых на 1000 видео", "Урожай ×", "Каналов на 100 видео"]
PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10, 10, 10, 12, 16, 16, 12, 11, 11, 10, 14, 15,
                 13, 13, 10, 13]
SUGGEST_HEADER = ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных", "Пример канала",
                  "Чаще обычного ×", "В поиске с"]
SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45, 14, 14]
ANOMALY_HEADER = ["Score", "*", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео", "Просмотры топ-видео",
                  "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через", "Дата добавления",
                  "Найден фразами", "Score по просмотрам", "Лайков на 1000 просмотров", "VPH"]
ANOMALY_WIDTHS = [9, 3, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14, 50, 14, 14, 8]
RUN_HEADER = [*ANOMALY_HEADER, "Вкладки"]  # a run's own sheet in the workbook: all its rows, and the tabs each fits
RUN_WIDTHS = [*ANOMALY_WIDTHS, 10]
HEAT_HEADER = ["Heat", "Разгон", "Охват", "Просмотры за сутки", "Стабильность"]  # the five columns after "*"
HEAT_WIDTHS = [8, 9, 9, 12, 12]
URL = 2 + len(HEAT_HEADER)  # the column of the channel's link: after Score, "*" and the Heat columns


def with_heat(columns, cells=HEAT_HEADER):
    """A header (or widths, or a row) of the columns before Heat, with the columns of Heat put in after the "*"."""
    return [*columns[:2], *cells, *columns[2:]]


def core(row):
    """A row of the workbook without the columns of Heat: the columns the older tests know."""
    return [*row[:2], *row[URL:]]


TAB_NAMES = ["Аномалии 1", "Аномалии 2", "Аномалии 3", "Аномалии 4"]
SMALL_NAME = "До монеты"  # the tab after them in the workbook
BOTS_NAME = "Стали ботами"  # the tab after the run sheets, before «Справка»
TAB_KEYS = ["anomalies_1", "anomalies_2", "anomalies_3", "anomalies_4"]
ALL_NAME, ALL_KEY = "Все каналы", "all"  # the tab of every channel found, before the four
NO_OP_STATS = {"keywords": 0, "skipped_keywords": 0, "videos": 0, "qualified": 0, "channels": 0, "anomalies": 0,
               "new": 0, "crawled": 0, "quota_hit": True, "stale": False, "table": False, "recent": False,
               "idle": False, "tabs": [0, 0, 0, 0], "banned": 0, "small": {}}
SEARCH_DAY_OVER = "Заметка: поиски на сутки кончились после %d запросов (%s): это обычный конец поиска"
SEARCH_LAST_NOTE = "Заметка: поисков %d из %d; Google дальше отказал, это норма"
TOP_UP_INFO = "Поиск перед обходом: добрано страниц %d из %d, их разберёт следующий запуск"
UNITS_GONE_END = "Единицы на сутки кончились (%s): запуск окончен, остальное сделает следующий"
QUOTA_INFO = "Ничего делать не нужно: квота поиска на сегодня уже израсходована (%s), новых данных нет"
RECENT_INFO = "Ничего делать не нужно: полный поиск уже был %.1f ч назад, следующий не раньше чем через %d ч после него"
SEARCH_STOPPED = "Ничего делать не нужно: поиск остановлен на фразе %d из %d (%s), продолжаю с найденным: видео %d"
CHECKS_STOPPED = "Ничего делать не нужно: проверка каналов остановлена на %d из %d (%s), проверенные сохранены"
SKIPPED_CHECK = "Канал не проверен: %s (%s); окна его фраз прочитаю заново, иду дальше"
LOCKED = "Закройте аномалии.xlsx в Excel: таблица открыта и не обновилась; данные сохранены, следующий запуск её перепишет"
ALL_DROPPED = "Исправьте keywords.txt, blacklist.txt или tags_ta.txt: все фразы (%d) попали в чёрные списки"
COUNTER_INFO = ("Расход этого запуска: поисковых запросов %d (лимит 100 в сутки на весь проект), "
                "остальных запросов %d (лимит 10000 единиц в сутки)")
PLAYLISTS_INFO = "Плейлисты длинных видео (UULF): прочитано %d, не найдено %d"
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
                    letters = ""
                    for char in c.get("r"):
                        if not char.isalpha():
                            break
                        letters += char
                    col = 0
                    for char in letters:
                        col = col * 26 + ord(char.upper()) - 64
                    col -= 1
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


def padded(row, n=12):
    """A row read back from the workbook, with its empty trailing cells (not written) as None."""
    return row + [None] * (n - len(row))


class ReadXlsxColumnTest(unittest.TestCase):
    def test_reads_a_two_letter_column_without_preceding_cells(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "aa.xlsx"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("xl/workbook.xml", (
                    '<workbook xmlns="%s" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                    '<sheets><sheet name="wide" sheetId="1" r:id="rId1"/></sheets></workbook>' % NS["m"]))
                z.writestr("xl/worksheets/sheet1.xml", (
                    '<worksheet xmlns="%s"><sheetData><row r="1">'
                    '<c r="AA1" t="inlineStr"><is><t>last</t></is></c>'
                    '</row></sheetData></worksheet>' % NS["m"]))
            row = read_xlsx(path)[0][1][0]
        self.assertEqual(len(row), 27)
        self.assertEqual(row[26], "last")

    def test_writer_uses_aa_for_the_27th_column(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wide.xlsx"
            finder.write_xlsx(path, [("wide", [10] * 27, [["first", *([None] * 25), "last"]])])
            with zipfile.ZipFile(path) as z:
                sheet = z.read("xl/worksheets/sheet1.xml")
        self.assertIn(b'r="AA1"', sheet)


def url(cid):
    return "https://www.youtube.com/channel/" + cid


class HTTPError(urllib.error.HTTPError):
    """An HTTPError that closes its body when it goes: newer Pythons warn about the unclosed body of a test error."""

    def __del__(self):
        self.close()


def http_error(code, reason, limit=None):
    """An HTTPError as the API sends it; `limit` is the quota_limit that Google names in the details of a refusal."""
    error = {"code": code, "errors": [{"reason": reason}]}
    if limit:
        error["details"] = [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "RATE_LIMIT_EXCEEDED",
                             "metadata": {"quota_metric": "youtube.googleapis.com/search_queries", "quota_limit": limit}}]
    body = json.dumps({"error": error}).encode()
    phrase = http.HTTPStatus(code).phrase  # as on the wire; the API reason lives only in the JSON body
    return HTTPError("https://example.invalid", code, phrase, {}, io.BytesIO(body))


def search_page(ids, next_token=None):
    resp = {"items": [{"id": {"kind": "youtube#video", "videoId": i}} for i in ids]}
    if next_token:
        resp["nextPageToken"] = next_token
    return resp


def video(vid, channel_id, duration, live="none", title=None, channel_title=None, views=0,
          published="2026-10-06T12:00:00Z", tags=None, language=None, audio_language=None, category="10", likes=None):
    """A videos.list item; `category` is its categoryId ("10" is music), left out when None; `likes` are left out when None."""
    item = {"id": vid, "contentDetails": {"duration": duration}, "statistics": {"viewCount": str(views)},
            "snippet": {"channelId": channel_id, "title": title or vid, "liveBroadcastContent": live,
                        "publishedAt": published}}
    if likes is not None:
        item["statistics"]["likeCount"] = str(likes)
    if category is not None:
        item["snippet"]["categoryId"] = category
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
            language=None, created=None, description=None, topics=None, views=None):
    """A channels.list item; `created` is its creation date, 10 days before NOW unless given. `topics` are the
    topicDetails.topicCategories (none by default: the key is absent, as for a channel YouTube has not classified);
    `views` is its total view count (absent by default)."""
    stats = {"hiddenSubscriberCount": hidden, "videoCount": str(video_count)}
    if views is not None:
        stats["viewCount"] = str(views)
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
    if description is not None:
        item["snippet"]["description"] = description
    if topics is not None:
        item["topicDetails"] = {"topicCategories": topics}
    return item


def page(dates, next_token=None, ids=None, total=None):
    """A playlistItems response: one upload per date (None = no usable date), with the given video ids; `total` is
    the pageInfo.totalResults of the whole playlist (absent when None)."""
    items = []
    for i, d in enumerate(dates):
        details = {"videoId": ids[i] if ids else "x%d" % i}
        if d:
            details["videoPublishedAt"] = d
        items.append({"contentDetails": details})
    resp = {"items": items}
    if total is not None:
        resp["pageInfo"] = {"totalResults": total, "resultsPerPage": 50}
    if next_token:
        resp["nextPageToken"] = next_token
    return resp


def ago(days):
    return (NOW - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Records(logging.Handler):
    """The records of the "finder" logger while it is in a `with`, like assertLogs, but silent when there are none."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.records = []
        self.logger = logging.getLogger("finder")

    def emit(self, record):
        self.records.append(record)

    def __enter__(self):
        self.saved = (self.logger.level, self.logger.propagate)
        self.logger.addHandler(self)
        self.logger.setLevel(logging.INFO)
        self.logger.propagate = False
        return self

    def __exit__(self, *exc):
        self.logger.removeHandler(self)
        self.logger.setLevel(self.saved[0])
        self.logger.propagate = self.saved[1]

    @property
    def lines(self):
        return [(r.levelno, r.getMessage()) for r in self.records]


def ta_list(*lines):
    """A black list of TA as parse_ta makes it from the rule lines behind the tags of tags_ta.txt."""
    return finder.parse_ta(list(lines))


def white_list(*tags):
    """A white list as run() gets it: (title, parsed rules) in priority order, from (title, rule lines) pairs."""
    return [(title, finder.parse_ta(list(lines))) for title, lines in tags]


USA = ("США", ["страна: US", "язык: en", "usa", "america"])
GERMANY = ("Германия", ["страна: DE", "язык: de", "deutsch"])
FRANCE = ("Франция", ["страна: FR", "язык: fr", "musique"])
WHITE = white_list(USA, GERMANY, FRANCE)


def classify(items, blacklist=(), ta=None):
    with mock.patch.object(finder, "api", FakeAPI(videos={i["id"]: i for i in items})):
        return finder.classify_videos([i["id"] for i in items], list(blacklist), ta)


def top(items, ta=None, white=()):
    """top_video's answer without "seen" (its own test is test_top_video_lists_seen)."""
    with mock.patch.object(finder, "api", FakeAPI(videos={i["id"]: i for i in items})):
        return {k: v for k, v in finder.top_video([i["id"] for i in items], ta, white).items() if k != "seen"}


def young_channels(*specs):
    """A FakeAPI where every (name, subs, video_count, age_days) is an anomaly found by the keyword "t".

    Each channel has one upload, the found 2-hour video itself (twice as many views as the channel has subscribers: no "*",
    and its views differ from the subscribers, so that a column built on the wrong one shows).
    """
    return FakeAPI(
        search={("t", None): search_page(["v_" + name for name, *_ in specs])},
        videos={"v_" + name: video("v_" + name, "C_" + name, "PT2H", views=2 * subs) for name, subs, *_ in specs},
        channels={"C_" + name: channel("C_" + name, subs, "UU_" + name, video_count=count, title=name, created=ago(age))
                  for name, subs, count, age in specs},
        playlists={("UULF_" + name, None): page([ago(age)], ids=["v_" + name]) for name, _, _, age in specs})


class FakeAPI:
    """Stands in for finder.api: canned responses by endpoint, records every call.

    A response given as ("error", code, reason) raises a fresh HTTPError on every call.
    """

    def __init__(self, search=None, videos=None, channels=None, playlists=None, sections=None, handles=None, owned=None):
        self.search = search or {}        # (q, pageToken or None) -> response
        self.videos = videos or {}        # video id -> videos.list item
        self.channels = channels or {}    # channel id -> channels.list item
        self.playlists = playlists or {}  # (playlistId "UULF..." or "UUSH...", pageToken or None) -> response (see page()); a Shorts one not given: 404
        self.sections = sections or {}    # channel id -> the ids it features, or ("error", code, reason); none: no sections
        self.handles = handles or {}      # casefolded "@handle" -> the channel id, or ("error", code, reason); none: not found
        self.owned = owned or {}          # channel id -> {its playlist id: the channel ids owning its videos}; none: no playlists
        self.calls = []

    def __call__(self, endpoint, **params):
        self.calls.append((endpoint, params))
        if any(v is None for v in params.values()):
            raise AssertionError("a None param would be sent as 'None': %r" % (params,))
        if endpoint == "search":
            rows = self.search.get((params["q"], None))
            if isinstance(rows, list):
                after = datetime.fromisoformat(params["publishedAfter"].replace("Z", "+00:00"))
                before = datetime.fromisoformat(params["publishedBefore"].replace("Z", "+00:00"))
                matched = [(vid, datetime.fromisoformat(published.replace("Z", "+00:00"))) for vid, published in rows
                           if after <= datetime.fromisoformat(published.replace("Z", "+00:00")) < before]
                offset = int(params.get("pageToken", "0"))
                page = matched[offset:offset + 50]
                token = str(offset + 50) if offset + 50 < len(matched) else None
                resp = search_page([vid for vid, _ in page], token)
                resp["pageInfo"] = {"totalResults": len(matched)}
            else:
                resp = self.search.get((params["q"], params.get("pageToken")), {"items": []})
        elif endpoint == "videos":
            resp = {"items": [self.videos[i] for i in params["id"].split(",") if i in self.videos]}
        elif endpoint == "channels" and "forHandle" in params:  # as the API: no match, no "items" key at all
            found = self.handles.get(params["forHandle"].casefold())
            resp = found if isinstance(found, tuple) else {"items": [{"id": found}]} if found else {}
        elif endpoint == "channels":
            resp = {"items": [self.channels[i] for i in params["id"].split(",") if i in self.channels]}
        elif endpoint == "playlists":
            resp = {"items": [{"id": pid} for pid in self.owned.get(params["channelId"], {})]}
        elif endpoint == "playlistItems" and params.get("part") == "snippet":  # a playlist's videos and their owners
            owners = next(o for lists in self.owned.values() for pid, o in lists.items() if pid == params["playlistId"])
            resp = {"items": [{"snippet": {"videoOwnerChannelId": c}} for c in owners]}
        elif endpoint == "playlistItems" and params["playlistId"].startswith("UUSH") \
                and (params["playlistId"], params.get("pageToken")) not in self.playlists:
            resp = ("error", 404, "playlistNotFound")  # the Shorts tab of a channel without Shorts, as YouTube answers
        elif endpoint == "playlistItems":
            resp = self.playlists[(params["playlistId"], params.get("pageToken"))]
        elif endpoint == "channelSections":
            featured = self.sections.get(params["channelId"], [])
            resp = featured if isinstance(featured, tuple) else {"items": [
                {"kind": "youtube#channelSection", "contentDetails": {"channels": featured}}] if featured else []}
        else:
            raise AssertionError("unexpected endpoint " + endpoint)
        if isinstance(resp, tuple):
            raise http_error(resp[1], resp[2])
        return resp

    def ids_requested(self, endpoint, part=None):
        ids = []
        for ep, params in self.calls:
            if ep == endpoint and part in (None, params.get("part")) and "id" in params:  # not a forHandle lookup
                ids += params["id"].split(",")
        return ids

    def playlists_requested(self):
        return [p["playlistId"] for ep, p in self.calls if ep == "playlistItems" and not p["playlistId"].startswith("UUSH")]

    def shorts_requested(self):
        return [p["playlistId"] for ep, p in self.calls if ep == "playlistItems" and p["playlistId"].startswith("UUSH")]

    def sections_requested(self):
        return [p["channelId"] for ep, p in self.calls if ep == "channelSections"]

    def handles_requested(self):
        return [p["forHandle"] for ep, p in self.calls if ep == "channels" and "forHandle" in p]


class DateAwareSearchFakeTest(unittest.TestCase):
    def test_search_fake_filters_half_open_dates_and_pages_at_fifty(self):
        start, stop = "2026-10-05T00:00:00Z", "2026-10-07T00:00:00Z"
        results = [("before", "2026-10-04T23:59:59Z")] + [("v%d" % n, "2026-10-06T12:00:00Z")
                                                            for n in range(51)]
        results.insert(1, ("at_start", start))
        results.append(("at_stop", stop))
        fake = FakeAPI(search={("q", None): results})
        first = fake("search", q="q", publishedAfter=start, publishedBefore=stop, maxResults=50)
        second = fake("search", q="q", publishedAfter=start, publishedBefore=stop, maxResults=50, pageToken="50")
        self.assertEqual(first, {**search_page(["at_start", *("v%d" % n for n in range(49))], "50"),
                                 "pageInfo": {"totalResults": 52}})
        self.assertEqual(second, {**search_page(["v49", "v50"]), "pageInfo": {"totalResults": 52}})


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
        for state in (finder.CALLS, finder.REFUSALS, finder.RETRIED):  # module state: it must not leak into or out of a test
            state.clear()
            self.addCleanup(state.clear)

    def refused(self, error, endpoint="search", level="ERROR"):
        """Calls api() once with urlopen raising `error`; returns (the ERROR records it logged, the error raised)."""
        with mock.patch.object(finder.urllib.request, "urlopen", mock.Mock(side_effect=error)), \
                mock.patch.object(finder, "API_KEY", "k"), self.assertLogs("finder", level=level) as logs, \
                self.assertRaises(urllib.error.HTTPError) as raised:
            finder.api(endpoint, q="x")
        return [(r.levelno, r.getMessage()) for r in logs.records], raised.exception

    def test_every_call_waits_the_pause_first_searches_included(self):  # the owner's pace: 3 s before each call
        events = []

        def fake_urlopen(request, timeout=None):
            events.append("request")
            return io.BytesIO(b"{}")

        with mock.patch.object(finder.urllib.request, "urlopen", fake_urlopen), mock.patch.object(finder, "API_KEY", "k"), \
                mock.patch.object(finder, "PAUSE", 3), \
                mock.patch.object(finder.time, "sleep", lambda seconds: events.append("sleep %s" % seconds)):
            for endpoint in ("search", "videos", "channelSections"):
                finder.api(endpoint, id="x")
        self.assertEqual(events, ["sleep 3", "request", "sleep 3", "request", "sleep 3", "request"])

    def test_a_429_is_an_error_naming_its_limit_and_is_kept_for_the_end(self):
        finder.CALLS.update({"search": 4, "videos": 7, "channels": 2})
        records, err = self.refused(http_error(429, "rateLimitExceeded", "defaultPerDayPerProject"), endpoint="videos")
        note = ("videos: HTTP 429, rateLimitExceeded defaultPerDayPerProject; до отказа запросов: "
                "поисковых 4, остальных 9; пауза 0 с")
        self.assertEqual(records, [(logging.ERROR, "Отказ API: %s. Лимит в сутки: квота на сегодня израсходована, "
                                                   "продолжайте завтра" % note)])
        self.assertEqual(finder.REFUSALS, [note])
        self.assertEqual(finder.error_reason(err), "rateLimitExceeded defaultPerDayPerProject")  # still asked
        self.assertEqual(finder.CALLS["videos"], 7)  # a refused call is no spent quota

    def test_the_end_of_the_days_searches_is_a_calm_note_and_no_refusal(self):  # owner, 2026-11-02: it scared him every day
        finder.CALLS.update({"search": 92})
        records, err = self.refused(http_error(429, "rateLimitExceeded", "defaultSearchListPerDayPerProject"), level="INFO")
        self.assertEqual(records, [(logging.INFO, SEARCH_DAY_OVER % (92, "rateLimitExceeded defaultSearchListPerDayPerProject"))])
        self.assertEqual(finder.REFUSALS, [])
        self.assertEqual(finder.error_reason(err), "rateLimitExceeded defaultSearchListPerDayPerProject")  # still asked
        self.assertEqual(finder.CALLS["search"], 92)

    def test_a_per_minute_limit_says_to_raise_the_pause(self):
        records, _ = self.refused(http_error(429, "rateLimitExceeded", "SearchQueriesPerMinutePerProject"))
        self.assertEqual(records, [(logging.ERROR, "Отказ API: search: HTTP 429, rateLimitExceeded "
                                                   "SearchQueriesPerMinutePerProject; до отказа запросов: поисковых 0, "
                                                   "остальных 0; пауза 0 с. Лимит в минуту: увеличьте PAUSE в finder.py")])

    def test_a_429_that_names_no_limit_and_a_403_quota_are_refusals_too(self):
        records, _ = self.refused(http_error(429, "rateLimitExceeded"), endpoint="videos")
        self.assertEqual(records, [(logging.ERROR, "Отказ API: videos: HTTP 429, rateLimitExceeded; до отказа запросов: "
                                                   "поисковых 0, остальных 0; пауза 0 с. Какой это лимит, ответ не сказал")])
        records, _ = self.refused(http_error(403, "quotaExceeded"), endpoint="channels")
        self.assertEqual(len(records), 1)
        self.assertIn("channels: HTTP 403, quotaExceeded", records[0][1])
        self.assertEqual(len(finder.REFUSALS), 2)

    def test_other_http_errors_are_not_refusals(self):
        for code, reason in ((404, "playlistNotFound"), (403, "accessNotConfigured"), (500, "backendError")):
            with self.subTest(code=code), mock.patch.object(finder.urllib.request, "urlopen",
                                                            mock.Mock(side_effect=http_error(code, reason))), \
                    mock.patch.object(finder, "API_KEY", "k"), self.assertNoLogs("finder", level="INFO"), \
                    self.assertRaises(urllib.error.HTTPError) as raised:
                finder.api("playlistItems", playlistId="x")
            self.assertEqual(finder.error_reason(raised.exception), reason)
        self.assertEqual(finder.REFUSALS, [])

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
        with self.assertLogs("finder", level="ERROR"):  # the 429 is loud, whatever else it is
            for urlopen, error in attempts:
                with self.subTest(error=error.__name__), mock.patch.object(finder.urllib.request, "urlopen", urlopen), \
                        mock.patch.object(finder, "API_KEY", "k"), self.assertRaises(error):
                    finder.api("search", q="x")
        self.assertEqual(finder.CALLS, {})


class ErrorReasonTest(unittest.TestCase):
    def test_reason_for_any_exception(self):
        unreadable = HTTPError("https://example.invalid", 502, "Bad Gateway", {}, io.BytesIO(b"<html>"))
        cases = [(http_error(403, "quotaExceeded"), "quotaExceeded"),  # the API reason from the JSON body
                 (unreadable, "502"),                                   # no usable body: the status code
                 (TimeoutError("timed out"), "TimeoutError"),           # not an HTTPError: the class name
                 (http.client.IncompleteRead(b""), "IncompleteRead")]
        for err, reason in cases:
            self.assertEqual(finder.error_reason(err), reason)

    def test_a_refusal_names_its_limit(self):  # the log then says which quota refused, per day or per minute
        body = {"error": {"code": 429, "errors": [{"reason": "rateLimitExceeded"}], "details": [
            {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "RATE_LIMIT_EXCEEDED",
             "metadata": {"quota_metric": "youtube.googleapis.com/search_queries",
                          "quota_limit": "SearchQueriesPerMinutePerProject"}}]}}
        err = HTTPError("https://example.invalid", 429, "Too Many Requests", {}, io.BytesIO(json.dumps(body).encode()))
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

    def test_classification_carries_views_published_text_tags_and_channel_title(self):
        item = video("v", "C", "PT2H", title="Fingerstyle", channel_title="River", views=1234,
                     published="2026-10-06T12:00:00Z", tags=["Guitar", 7])
        item["snippet"]["description"] = "Quiet set"
        fake = FakeAPI(videos={"v": item})
        with mock.patch.object(finder, "api", fake):
            result = finder.classify_videos(["v"], [])
        found = result["v"]
        self.assertEqual((found.get("published_at"), found.get("views"), found.get("text"), found.get("tags"),
                          found.get("channel_title")),
                         (datetime(2026, 10, 6, 12, tzinfo=timezone.utc), 1234,
                          "fingerstyle river quiet set guitar 7", ["Guitar", "7"], "River"))
        self.assertEqual(fake.calls[0][1]["part"], "contentDetails,snippet,statistics")

    def test_hidden_view_count_is_none(self):
        item = video("v", "C", "PT2H")
        item["statistics"].pop("viewCount")
        found = classify([item])["v"]
        self.assertIn("views", found)
        self.assertIsNone(found["views"])

    def test_twenty_minutes_qualify_with_no_upper_limit(self):
        items = [video("v_20m", "C", "PT20M"), video("v_1199", "C", "PT19M59S"), video("v_3m", "C", "PT3M"),
                 video("v_2h", "C", "PT2H"), video("v_10h", "C", "PT10H")]
        found = classify(items)
        self.assertEqual({vid: v["bucket"] for vid, v in found.items()},
                         {"v_20m": "qualified", "v_1199": "too_short", "v_3m": "too_short", "v_2h": "qualified",
                          "v_10h": "qualified"})
        self.assertEqual(found["v_20m"]["duration"], 1200)
        self.assertEqual(found["v_10h"]["duration"], 36000)
        self.assertEqual({key: found["v_1199"][key] for key in ("channel_id", "title", "duration", "bucket")},
                         {"channel_id": "C", "title": "v_1199", "duration": 1199, "bucket": "too_short"})

    def test_live_items_are_classified_without_reading_a_duration(self):
        live = video("v_live", "C", "PT2H", live="live")
        del live["contentDetails"]["duration"]
        upcoming = video("v_up", "C", "P0D", live="upcoming")
        del upcoming["contentDetails"]
        with self.assertNoLogs("finder", level="INFO"):  # classified, not skipped
            found = classify([live, upcoming])
        self.assertEqual({vid: v["bucket"] for vid, v in found.items()}, {"v_live": "live_or_bad", "v_up": "live_or_bad"})
        self.assertEqual({key: found["v_live"][key] for key in ("channel_id", "title", "duration", "bucket")},
                         {"channel_id": "C", "title": "v_live", "duration": 0, "bucket": "live_or_bad"})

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
        self.assertEqual({(ep, p["part"]) for ep, p in fake.calls},
                         {("videos", "contentDetails,snippet,statistics")})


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
            self.assertEqual({key: found[item["id"]][key] for key in ("channel_id", "title", "duration", "bucket")},
                             {"channel_id": "C", "title": item["snippet"]["title"], "duration": 0,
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
    def test_candidates_have_1000_visible_subscribers_whatever_their_video_count(self):  # videoCount counts Shorts
        hidden_with_count = channel("C_hidden_count", 5000, "UU6")
        hidden_with_count["statistics"]["hiddenSubscriberCount"] = True  # the flag counts, even if a number came along
        fake = FakeAPI(channels={c["id"]: c for c in [
            channel("C_999", 999, "UU1"), channel("C_1000", 1000, "UU2"),
            channel("C_hidden", None, "UU3", hidden=True), hidden_with_count,
            channel("C_199", 5000, "UU4", video_count=199), channel("C_5000", 5000, "UU5", video_count=5000)]})
        with mock.patch.object(finder, "api", fake):
            big, flagged = finder.big_channels(list(fake.channels))
        self.assertEqual([c["channel_id"] for c in big], ["C_1000", "C_199", "C_5000"])  # how long the Videos tab is: later
        self.assertEqual(flagged, set())  # no list, nothing flagged
        self.assertEqual(big[0], {"channel_id": "C_1000", "title": "C_1000", "subs": 1000, "video_count": 10,
                                  "created": datetime.fromisoformat(ago(10)), "uploads": "UU2",
                                  "url": "https://www.youtube.com/channel/C_1000", "white": 0, "music": True, "views": None})

    def test_big_channels_small_out_param(self):  # the channels under MIN_SUBS go to the list `small` gives, never to the big ones
        fake = FakeAPI(channels={c["id"]: c for c in [
            channel("C_999", 999, "UU1", views=30000), channel("C_1000", 1000, "UU2"),
            channel("C_hidden", None, "UU3", hidden=True), channel("C_0", 0, "UU4")]})
        small: list = []
        with mock.patch.object(finder, "api", fake):
            big, flagged = finder.big_channels(list(fake.channels), small=small)
            plain, _ = finder.big_channels(list(fake.channels))
        self.assertEqual([c["channel_id"] for c in big], ["C_1000"])
        self.assertEqual([c["channel_id"] for c in small], ["C_999", "C_0"])  # a hidden count is in neither list
        self.assertEqual(small[0], {"channel_id": "C_999", "title": "C_999", "subs": 999, "video_count": 10,
                                    "created": datetime.fromisoformat(ago(10)), "uploads": "UU1",
                                    "url": "https://www.youtube.com/channel/C_999", "white": 0, "music": True,
                                    "views": 30000})
        self.assertEqual(plain, big)  # without the param nothing changes
        self.assertEqual(flagged, set())

    def test_a_flagged_small_channel_is_in_the_flagged_set_only(self):
        fake = FakeAPI(channels={"C_hi": channel("C_hi", 50, "UU1", language="hi")})
        small: list = []
        with mock.patch.object(finder, "api", fake):
            big, flagged = finder.big_channels(["C_hi"], ta_list("язык: hi"), small=small)
        self.assertEqual((big, small, flagged), ([], [], {"C_hi"}))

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

    def test_the_white_rank_comes_from_the_title_description_language_and_profile_country(self):
        fake = FakeAPI(channels={c["id"]: c for c in [
            channel("C_country", 5000, "UU1", country="de"), channel("C_title", 5000, "UU2", title="Chansons Musique"),
            channel("C_text", 5000, "UU3", description="Music from America, with love"),
            channel("C_lang", 5000, "UU4", language="fr-CA"), channel("C_none", 5000, "UU5"),
            channel("C_first", 5000, "UU6", country="FR", title="USA"),  # the USA is above France
            channel("C_nulls", 5000, "UU7", description=None)]})
        fake.channels["C_nulls"]["snippet"]["description"] = None
        with mock.patch.object(finder, "api", fake):
            big, _ = finder.big_channels(list(fake.channels), None, WHITE)
        self.assertEqual({c["channel_id"]: c["white"] for c in big},
                         {"C_country": 1, "C_title": 2, "C_text": 0, "C_lang": 2, "C_none": 3, "C_first": 0, "C_nulls": 3})
        self.assertEqual(fake.calls[0][1]["part"], "snippet,statistics,contentDetails,topicDetails")

    def test_a_channel_counts_as_music_unless_its_topics_are_known_and_none_is_music(self):
        music, art = "https://en.wikipedia.org/wiki/Music_of_Latin_America", "https://en.wikipedia.org/wiki/Lifestyle_(sociology)"
        no_details = channel("C_nodetails", 5000, "UU1")
        null_details = channel("C_null", 5000, "UU2")
        null_details["topicDetails"] = None
        no_topics = channel("C_notopics", 5000, "UU3")
        no_topics["topicDetails"] = {"topicIds": ["/m/04rlf"]}  # a topicDetails with no categories at all
        fake = FakeAPI(channels={c["id"]: c for c in [
            no_details, null_details, no_topics, channel("C_empty", 5000, "UU4", topics=[]),
            channel("C_music", 5000, "UU5", topics=[music]), channel("C_lifestyle", 5000, "UU6", topics=[art]),
            channel("C_mixed", 5000, "UU7", topics=[art, "https://en.wikipedia.org/wiki/Pop_MUSIC"])]})
        with mock.patch.object(finder, "api", fake):
            big, _ = finder.big_channels(list(fake.channels))
        self.assertEqual({c["channel_id"]: c["music"] for c in big},
                         {"C_nodetails": True, "C_null": True, "C_notopics": True, "C_empty": True, "C_music": True,
                          "C_lifestyle": False, "C_mixed": True})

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


class ChannelViewsTest(unittest.TestCase):
    def test_the_total_views_of_a_channel_are_kept_and_a_missing_count_is_none(self):
        items = [channel("C_a", 2000, "UU_a", views=123456), channel("C_b", 2000, "UU_b")]
        with mock.patch.object(finder, "api", FakeAPI(channels={i["id"]: i for i in items})):
            big, _ = finder.big_channels([i["id"] for i in items])
        self.assertEqual({c["channel_id"]: c["views"] for c in big}, {"C_a": 123456, "C_b": None})


class WhiteRankTest(unittest.TestCase):
    def test_the_rank_is_the_index_of_the_first_tag_that_matches_and_the_length_when_none_does(self):
        cases = [("Best of USA", 0), ("Deutsch lernen", 1), ("Musique douce", 2), ("Piano for sleep", 3),
                 ("usa musique deutsch", 0), ("Musique deutsch", 1), ("USAF", 3), ("", 3)]  # a whole word, like the black list
        for text, rank in cases:
            self.assertEqual(finder.white_rank(WHITE, text), rank, text)
        self.assertEqual(finder.white_rank([], "Best of USA"), 0)  # no white list: the length is 0

    def test_a_language_tag_matches_by_its_language_or_by_its_region(self):
        cases = [(["en"], 0), (["en-GB"], 0), (["de"], 1), (["de-AT"], 1), (["pt-FR"], 2), (["fr-CA"], 2),
                 (["pt-BR"], 3), (["ja"], 3), ([None, "", "fr"], 2), ([], 3), ([None], 3)]
        for langs, rank in cases:
            self.assertEqual(finder.white_rank(WHITE, "Piano", langs), rank, langs)

    def test_the_profile_country_matches_here_unlike_the_black_list(self):
        for country, rank in (("US", 0), ("us", 0), ("DE", 1), ("de", 1), ("FR", 2), ("IN", 3), ("", 3), (None, 3), (7, 3)):
            self.assertEqual(finder.white_rank(WHITE, "Piano", country=country), rank, country)
        self.assertEqual(finder.white_rank(WHITE, "Deutsch", country="FR"), 1)  # the first tag that matches either way
        self.assertEqual(finder.white_rank(WHITE, "Piano", ["fr"], "US"), 0)

    def test_a_tag_with_nothing_but_words_never_matches_by_country(self):
        self.assertEqual(finder.white_rank(white_list(("Слова", ["usa"])), "Piano", country="US"), 1)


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
    def test_search_page_returns_ids_token_and_approximate_total_skipping_bad_items(self):
        items = [{}, {"id": None}, {"id": {"kind": "youtube#channel", "channelId": "c"}},
                 {"id": {"videoId": None}}, {"id": {"videoId": 17}}, {"id": {"videoId": ""}},
                 {"id": {"videoId": "ok"}}]
        fake = FakeAPI(search={("q", None): {"items": items, "nextPageToken": "p2",
                                             "pageInfo": {"totalResults": 17}}})
        with mock.patch.object(finder, "api", fake):
            search = getattr(finder, "search_page", lambda *args: None)
            self.assertEqual(search("q", "x", "y"), (["ok"], "p2", 17))
        self.assertEqual(fake.calls, [("search", {"part": "id", "type": "video", "videoDuration": "long",
                                                   "order": "relevance", "maxResults": 50, "publishedAfter": "x",
                                                   "publishedBefore": "y", "q": "q", "videoCategoryId": "10",
                                                   "regionCode": "US", "relevanceLanguage": "en"})])

    def test_search_page_passes_the_token_and_returns_none_when_total_is_missing(self):
        fake = FakeAPI(search={("q", "p2"): search_page(["b"])})
        with mock.patch.object(finder, "api", fake), mock.patch.object(finder.time, "sleep") as sleep:
            search = getattr(finder, "search_page", lambda *args: None)
            self.assertEqual(search("q", "x", "y", "p2"), (["b"], None, None))
        self.assertEqual(fake.calls[0][1]["pageToken"], "p2")
        sleep.assert_not_called()


class LongUploadsTest(unittest.TestCase):
    """The channel's long-form playlist ("UULF" + the rest of its uploads id), which is what the Videos tab shows."""

    def setUp(self):
        finder.LONG_PLAYLISTS.clear()  # module state: it must not leak into or out of a test
        self.addCleanup(finder.LONG_PLAYLISTS.clear)

    def read(self, fake, uploads="UU2", cutoff=None):
        with mock.patch.object(finder, "api", fake):
            return finder.long_uploads(uploads, cutoff)

    @staticmethod
    def playlist(long_id, count):
        """The pages of a playlist of `count` long videos, 50 to a page, with no totalResults."""
        pages = {}
        for start in range(0, count, 50):
            n = min(50, count - start)
            token = "t%d" % (start + 50) if start + 50 < count else None
            pages[(long_id, "t%d" % start if start else None)] = page(
                [ago(1)] * n, token, ids=["v%d" % (start + i) for i in range(n)])
        return pages

    def test_reads_the_long_form_playlist_over_pages_newest_first_with_the_dates(self):
        fake = FakeAPI(playlists={
            ("UULF2", None): page(["2026-10-01T00:00:00Z", None], "p2", ids=["a", "no_date"]),
            ("UULF2", "p2"): page(["2026-09-01T00:00:00Z"], ids=["b"]),
        })
        self.assertEqual(self.read(fake), [("a", "2026-10-01T00:00:00Z"), ("no_date", None), ("b", "2026-09-01T00:00:00Z")])
        self.assertEqual(fake.calls[0], ("playlistItems", {"part": "contentDetails", "playlistId": "UULF2", "maxResults": 50}))
        self.assertEqual(fake.calls[1][1]["pageToken"], "p2")
        self.assertEqual(finder.LONG_PLAYLISTS, {"read": 1})  # one playlist, read over two pages

    def test_the_long_playlist_id_is_the_uploads_id_with_uulf_for_uu(self):
        fake = FakeAPI(playlists={("UULFabc_DEF-123", None): page([ago(1)], ids=["a"])})
        self.assertEqual(self.read(fake, "UUabc_DEF-123"), [("a", ago(1))])

    def test_a_missing_playlist_means_no_long_videos_and_is_counted(self):
        fake = FakeAPI(playlists={("UULF3", None): ("error", 404, "playlistNotFound")})
        self.assertIsNone(self.read(fake, "UU3"))
        self.assertEqual(finder.LONG_PLAYLISTS, {"missing": 1})

    def test_other_http_errors_propagate_and_count_for_nothing(self):
        fake = FakeAPI(playlists={("UULF3", None): ("error", 503, "backendError")})
        with self.assertRaises(urllib.error.HTTPError):
            self.read(fake, "UU3")
        self.assertEqual(finder.LONG_PLAYLISTS, {})

    def test_an_empty_playlist_has_no_long_videos(self):
        self.assertIsNone(self.read(FakeAPI(playlists={("UULF5", None): {"items": []}}), "UU5"))
        self.assertEqual(finder.LONG_PLAYLISTS, {"read": 1})  # it exists: not a sign that YouTube dropped them

    def test_a_total_of_270_or_more_rejects_at_the_first_page_and_269_does_not(self):
        fake = FakeAPI(playlists={("UULF4", None): page([ago(1)], "more", ids=["a"], total=270)})
        self.assertIsNone(self.read(fake, "UU4"))
        self.assertEqual(len(fake.calls), 1)  # the rest of the playlist is not read
        fake = FakeAPI(playlists={("UULF4", None): page([ago(1)], ids=["a"], total=269)})
        self.assertEqual(self.read(fake, "UU4"), [("a", ago(1))])

    def test_only_a_whole_number_total_counts(self):
        for pageinfo in ({"totalResults": "999"}, {"totalResults": 999.0}, {"totalResults": None}, {}, None, "x", []):
            with self.subTest(pageinfo=pageinfo):
                resp = page([ago(1)], ids=["a"])
                resp["pageInfo"] = pageinfo
                self.assertEqual(self.read(FakeAPI(playlists={("UULF4", None): resp}), "UU4"), [("a", ago(1))])

    def test_reaching_270_items_without_a_total_rejects_and_269_does_not(self):
        for count, ok in ((269, True), (270, False), (300, False)):
            with self.subTest(count=count):
                fake = FakeAPI(playlists=self.playlist("UULF7", count))
                result = self.read(fake, "UU7")
                if ok:
                    self.assertEqual(len(result), count)
                else:
                    self.assertIsNone(result)
                self.assertEqual(len(fake.calls), (count + 49) // 50)  # read page by page up to the last one

    def test_the_limit_is_max_videos(self):
        with mock.patch.object(finder, "MAX_VIDEOS", 3):
            self.assertIsNone(self.read(FakeAPI(playlists={("UULF8", None): page([ago(1)] * 3)}), "UU8"))
            self.assertEqual(len(self.read(FakeAPI(playlists={("UULF8", None): page([ago(1)] * 2)}), "UU8")), 2)

    def test_with_a_cutoff_an_item_on_or_before_it_rejects_and_the_reading_stops_there(self):
        cutoff = NOW - timedelta(days=90)
        after = (cutoff + timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for date, rejected in ((ago(91), True), (ago(90), True), (after, False)):  # exactly at the cutoff is "on" it
            with self.subTest(date=date):
                fake = FakeAPI(playlists={("UULF5", None): page([ago(1), date], "more", ids=["a", "b"]),
                                          ("UULF5", "more"): page([ago(2)], ids=["c"])})
                result = self.read(fake, "UU5", cutoff)
                if rejected:
                    self.assertIsNone(result)
                    self.assertEqual(len(fake.calls), 1)  # one call rejects an old channel: page two is never read
                else:
                    self.assertEqual([vid for vid, _ in result], ["a", "b", "c"])
                    self.assertEqual(len(fake.calls), 2)

    def test_without_a_cutoff_old_dates_do_not_matter(self):
        fake = FakeAPI(playlists={("UULF5", None): page([ago(1), ago(500)], ids=["a", "b"])})
        self.assertEqual([vid for vid, _ in self.read(fake, "UU5")], ["a", "b"])

    def test_items_without_a_usable_date_are_kept_without_one_and_never_reject(self):
        resp = page([ago(1), None, ago(2)], ids=["a", "b", "c"])
        resp["items"][2]["contentDetails"]["videoPublishedAt"] = "yesterday"
        resp["items"].append({"contentDetails": {"videoId": "d", "videoPublishedAt": "2026-10-01T00:00:00"}})  # no zone
        resp["items"].append({"contentDetails": {"videoId": "e", "videoPublishedAt": None}})
        for cutoff in (None, NOW - timedelta(days=90)):
            self.assertEqual(self.read(FakeAPI(playlists={("UULF5", None): resp}), "UU5", cutoff),
                             [("a", ago(1)), ("b", None), ("c", None), ("d", None), ("e", None)])

    def test_malformed_items_are_skipped_and_ids_are_strings(self):
        resp = page([ago(1), ago(2)], ids=["a", None])  # the second item has a null video id
        resp["items"] += [{}, {"contentDetails": None}, {"contentDetails": {"videoPublishedAt": ago(3)}}, "junk"]
        result = self.read(FakeAPI(playlists={("UULF4", None): resp}), "UU4")
        self.assertEqual(result, [("a", ago(1))])
        self.assertTrue(all(isinstance(vid, str) for vid, _ in result))  # top_video joins them: a None would raise

    def test_pages_without_items_but_with_a_token_cannot_loop(self):
        endless = page([], "t")
        fake = FakeAPI(playlists={("UULF6", None): endless, ("UULF6", "t"): endless})
        self.assertIsNone(self.read(fake, "UU6"))
        self.assertEqual(len(fake.calls), finder.MAX_VIDEOS // 50 + 2)


def candidate(name, age, white=3):
    """A channel as big_channels returns it (the fields check_channel reads), `age` days old at NOW."""
    return {"channel_id": "C_" + name, "title": name, "subs": 5000, "video_count": 10, "created": NOW - timedelta(days=age),
            "uploads": "UU_" + name, "url": url("C_" + name), "white": white, "music": True}


def shorts_page(total):
    """A Shorts playlist's first page (maxResults=1) of a channel with `total` Shorts."""
    return {"items": [{"id": "s"}], "pageInfo": {"totalResults": total, "resultsPerPage": 1}}


class ShortsCountTest(unittest.TestCase):
    """shorts_count: the size of the channel's "Shorts" tab, the playlist "UUSH" + the rest of its uploads id."""

    def setUp(self):
        finder.SHORTS_PLAYLISTS.clear()  # module state: it must not leak into or out of a test
        self.addCleanup(finder.SHORTS_PLAYLISTS.clear)

    def count(self, fake, uploads="UU_x"):
        with mock.patch.object(finder, "api", fake):
            return finder.shorts_count(uploads)

    def test_it_is_the_total_of_the_shorts_playlist_read_in_one_call(self):
        fake = FakeAPI(playlists={("UUSH_x", None): shorts_page(216)})
        self.assertEqual(self.count(fake), 216)
        self.assertEqual(fake.calls, [("playlistItems", {"part": "id", "playlistId": "UUSH_x", "maxResults": 1})])

    def test_no_shorts_tab_is_zero(self):
        self.assertEqual(self.count(FakeAPI()), 0)  # a 404

    def test_it_counts_the_playlists_it_read_and_those_it_did_not_find(self):
        self.count(FakeAPI(playlists={("UUSH_x", None): shorts_page(3)}))
        self.count(FakeAPI())
        self.count(FakeAPI())
        self.assertEqual(finder.SHORTS_PLAYLISTS, {"read": 1, "missing": 2})

    def test_the_end_of_the_run_shouts_when_no_shorts_playlist_was_found_at_all(self):
        for counts, shouts in (({"missing": finder.SHORTS_MISSING_ALARM}, True),
                               ({"missing": finder.SHORTS_MISSING_ALARM - 1}, False),  # a run of few channels, most without Shorts
                               ({"missing": 500, "read": 1}, False)):
            with self.subTest(counts=counts):
                finder.SHORTS_PLAYLISTS.clear()
                finder.SHORTS_PLAYLISTS.update(counts)
                with Records() as logs:
                    finder.log_spend()
                errors = [text for level, text in logs.lines if level == logging.ERROR and "UUSH" in text]
                self.assertEqual(bool(errors), shouts)

    def test_an_answer_without_a_total_is_unknown(self):
        for answer in ({"items": []}, {"items": [], "pageInfo": {}}, {"pageInfo": {"totalResults": "7"}}):
            with self.subTest(answer=answer):
                self.assertIsNone(self.count(FakeAPI(playlists={("UUSH_x", None): answer})))

    def test_other_errors_propagate(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.count(FakeAPI(playlists={("UUSH_x", None): ("error", 503, "backendError")}))


class CheckChannelTest(unittest.TestCase):
    """check_channel: the one check of a candidate that the search stage and the crawl share."""
    CUTOFF = NOW - timedelta(days=90)

    def setUp(self):
        for counter in (finder.LONG_PLAYLISTS, finder.SHORTS_PLAYLISTS):
            counter.clear()
            self.addCleanup(counter.clear)

    @staticmethod
    def world(name, playlist, **videos):
        """A FakeAPI where channel `name` has this long playlist; u1 is a 2-hour music video, u2 a 30-minute one."""
        items = {"u1": video("u1", "C_" + name, "PT2H", views=50, title="Top"),
                 "u2": video("u2", "C_" + name, "PT30M", views=10)}
        items.update(videos)
        return FakeAPI(videos=items, playlists={("UULF_" + name, None): playlist})

    def check(self, fake, ch, ta=None, white=WHITE):
        with mock.patch.object(finder, "api", fake):
            return finder.check_channel(ch, self.CUTOFF, ta, white)

    def test_a_young_channel_is_read_without_a_cutoff_and_gives_count_oldest_top_and_rank(self):
        fake = self.world("x", page([ago(5), ago(200)], ids=["u1", "u2"]))  # a young channel may show old re-uploads
        result = self.check(fake, candidate("x", 10))
        self.assertEqual(result, {"videos": 2, "oldest": finder.stamp(datetime.fromisoformat(ago(200))), "white": 3, "shorts": 0, "bot": "",  # judged clean: "", never judged: NULL
                                  "top": {"title": "Top", "views": 50, "published_at": "2026-10-06T12:00:00Z", "median": 10, "likes": None, "white": 3,
                                          "seen": [("u1", "Top", "2026-10-06T12:00:00Z", 50, None, 7200),
                                                   ("u2", "u2", "2026-10-06T12:00:00Z", 10, None, 1800)]}})
        self.assertEqual(fake.playlists_requested(), ["UULF_x"])
        self.assertEqual(fake.shorts_requested(), ["UUSH_x"])
        self.assertEqual(fake.ids_requested("videos"), ["u1", "u2"])

    def test_the_boundary_between_young_and_old_is_exactly_90_days_after_creation(self):
        for age, cutoff_used in ((89.99, False), (90, True), (91, True)):
            with self.subTest(age=age):
                fake = self.world("x", page([ago(100)], ids=["u1"]))  # its only long video is 100 days old
                result = self.check(fake, candidate("x", age))
                self.assertEqual(result is None, cutoff_used)  # an old channel's first video must be under 90 days old

    def test_an_old_channel_passes_while_its_first_long_video_is_under_90_days_old(self):
        fake = self.world("x", page([ago(5), ago(89)], ids=["u1", "u2"]))
        result = self.check(fake, candidate("x", 400))
        self.assertEqual((result["videos"], result["oldest"]), (2, finder.stamp(datetime.fromisoformat(ago(89)))))
        self.assertEqual(result["top"]["views"], 50)

    def test_an_old_channel_whose_first_long_video_is_older_is_rejected_after_one_playlist_call(self):
        for date in (ago(90), ago(95)):  # on the cutoff or before it
            fake = self.world("x", page([ago(5), date], ids=["u1", "u2"]))
            self.assertIsNone(self.check(fake, candidate("x", 400)))
            self.assertEqual([ep for ep, _ in fake.calls], ["playlistItems"])  # no videos.list call at all

    def test_an_old_channel_with_no_dated_item_is_rejected_for_its_first_video_cannot_be_shown_recent(self):
        fake = self.world("x", page([None, None], ids=["u1", "u2"]))
        self.assertIsNone(self.check(fake, candidate("x", 400)))
        self.assertEqual([ep for ep, _ in fake.calls], ["playlistItems"])
        self.assertEqual(self.check(self.world("x", page([None], ids=["u1"])), candidate("x", 10))["oldest"], None)  # young: fine

    def test_no_long_uploads_gives_none(self):
        fake = FakeAPI(playlists={("UULF_x", None): ("error", 404, "playlistNotFound")})
        self.assertIsNone(self.check(fake, candidate("x", 10)))
        self.assertIsNone(self.check(self.world("x", {"items": []}), candidate("x", 10)))
        self.assertIsNone(self.check(self.world("x", page([ago(1)], ids=["u1"], total=270)), candidate("x", 10)))

    def test_a_hit_of_the_black_list_of_ta_on_any_long_upload_is_the_ta_answer(self):
        fake = self.world("x", page([ago(5), ago(6)], ids=["u1", "u2"]), u2=video("u2", "C_x", "PT3M", title="Hindi songs"))
        self.assertEqual(self.check(fake, candidate("x", 10), ta_list("hindi")), {"ta": True})
        self.assertEqual(self.check(fake, candidate("x", 400), ta_list("hindi")), {"ta": True})

    def test_the_rank_is_the_better_of_the_channels_and_its_uploads(self):
        fake = self.world("x", page([ago(5)], ids=["u1"]), u1=video("u1", "C_x", "PT2H", views=5, title="USA nights"))
        self.assertEqual(self.check(fake, candidate("x", 10, white=3))["white"], 0)  # the uploads say the USA
        self.assertEqual(self.check(fake, candidate("x", 10, white=0))["white"], 0)
        plain = self.world("x", page([ago(5)], ids=["u1"]))
        self.assertEqual(self.check(plain, candidate("x", 10, white=1))["white"], 1)  # the channel says Germany

    def test_a_long_upload_that_is_not_a_20_minute_music_video_gives_a_top_without_views(self):
        fake = self.world("x", page([ago(5)], ids=["u2"]), u2=video("u2", "C_x", "PT10M", views=99))
        result = self.check(fake, candidate("x", 10))
        self.assertEqual((result["videos"], result["top"]), (1, {"white": 3, "seen": [("u2", "u2", "2026-10-06T12:00:00Z", 99, None, 600)]}))
        self.assertEqual((result["shorts"], fake.shorts_requested()), (None, []))  # not saved anyway: no unit spent on it

    def test_the_shorts_are_counted_for_a_channel_with_a_top_video(self):
        fake = self.world("x", page([ago(5)], ids=["u1"]))
        fake.playlists[("UUSH_x", None)] = shorts_page(31)
        self.assertEqual(self.check(fake, candidate("x", 10))["shorts"], 31)
        self.assertEqual(self.check(fake, candidate("x", 400))["shorts"], 31)  # an old one too

    def test_the_bot_verdict_gets_the_subscribers_the_channel_views_and_the_time_of_the_check(self):
        ch = candidate("x", 10)
        ch["subs"], ch["views"] = 1000, 900
        ids = ["w%d" % n for n in range(5)]
        fake = self.world("x", page([ago(8)] * 5, ids=ids), **{i: video(i, "C_x", "PT2H", views=150, published=ago(8)) for i in ids})
        self.assertEqual(self.check(fake, ch)["bot"], "мёртвые подписчики")  # H1 needs all four
        for days, expected in ((2.5, ""), (3.5, "купленные лайки")):  # the age of a video is taken at the time of the check
            fake = self.world("x", page([ago(days)], ids=["a1"]), a1=video("a1", "C_x", "PT2H", views=1000, likes=200, published=ago(days)))
            self.assertEqual(self.check(fake, candidate("x", 10))["bot"], expected, days)

    def test_a_channel_under_1000_subscribers_needs_three_liked_videos_for_bought_likes(self):
        ch = candidate("x", 10)
        ch["subs"] = 500
        liked = {i: video(i, "C_x", "PT2H", views=100, likes=16, published=ago(5)) for i in ("a1", "a2", "a3")}
        self.assertEqual(self.check(self.world("x", page([ago(5)] * 2, ids=["a1", "a2"]), **liked), ch)["bot"], "")
        self.assertEqual(self.check(self.world("x", page([ago(5)] * 3, ids=["a1", "a2", "a3"]), **liked), ch)["bot"], "купленные лайки")

    def test_a_failed_shorts_call_leaves_the_count_unknown_and_a_refusal_propagates(self):
        fake = self.world("x", page([ago(5)], ids=["u1"]))
        for answer in (("error", 503, "backendError"), ("error", 403, "forbidden")):
            with self.subTest(answer=answer):
                fake.playlists[("UUSH_x", None)] = answer
                result = self.check(fake, candidate("x", 10))
                self.assertEqual((result["videos"], result["top"]["views"], result["shorts"]), (1, 50, None))  # still saved
        fake.playlists[("UUSH_x", None)] = ("error", 403, "quotaExceeded")
        with self.assertRaises(urllib.error.HTTPError):  # the day's units gone: the caller stops, as for any other call
            self.check(fake, candidate("x", 10))

    def test_network_errors_propagate_and_the_caller_decides(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.check(FakeAPI(playlists={("UULF_x", None): ("error", 503, "backendError")}), candidate("x", 10))
        inner = self.world("x", page([ago(1)], ids=["u1"]))

        def no_videos(endpoint, **params):
            if endpoint == "videos":
                raise http_error(503, "backendError")
            return inner(endpoint, **params)

        with self.assertRaises(urllib.error.HTTPError):
            self.check(no_videos, candidate("x", 10))


class CountTest(unittest.TestCase):
    def test_a_statistics_count_is_a_string_of_digits_and_anything_else_is_nothing(self):
        self.assertEqual([finder.count(v) for v in ("123", 45, "0", "", None, "abc", "-3", "1.5")],
                         [123, 45, 0, None, None, None, None, None])


class ScoreTest(unittest.TestCase):
    def test_subscribers_per_day_per_square_root_of_the_long_videos(self):
        self.assertAlmostEqual(finder.score(5000, 40, 10), 39.528, places=3)
        self.assertEqual(round(finder.score(5000, 40, 10), 1), 39.5)
        self.assertEqual(finder.score(2000, 20, 4), 50)
        self.assertEqual(finder.score(1000, 10, 1), 100)

    def test_a_row_from_before_v4_has_no_video_count_and_keeps_subscribers_per_day(self):
        self.assertEqual(finder.score(1000, 10, None), 100)
        self.assertEqual(finder.score(1000, 10, None), finder.score(1000, 10, 1))


class TabsTest(unittest.TestCase):
    """Which of the four anomaly tabs a snapshot belongs to: the age of the channel against the run, and its long videos."""

    def tabs(self, age, videos, seconds=0):
        """The numbers (1 to 4) of the tabs for a channel created `age` days (and `seconds`) before the run."""
        created = NOW - timedelta(days=age, seconds=seconds)
        return [n + 1 for n in finder.tabs_of(created, videos, NOW)]

    def test_the_tabs_of_a_young_channel_and_of_an_old_one_never_mix(self):
        self.assertEqual(self.tabs(10, 1), [1, 2])
        self.assertEqual(self.tabs(400, 1), [3, 4])

    def test_30_long_videos_are_in_the_few_tabs_31_only_in_the_other(self):
        self.assertEqual((self.tabs(10, 30), self.tabs(10, 31)), ([1, 2], [2]))
        self.assertEqual((self.tabs(400, 30), self.tabs(400, 31)), ([3, 4], [4]))

    def test_269_long_videos_fit_270_do_not(self):
        self.assertEqual((self.tabs(10, 269), self.tabs(10, 270)), ([2], []))
        self.assertEqual((self.tabs(400, 269), self.tabs(400, 270)), ([4], []))

    def test_created_exactly_90_days_before_the_run_is_old_a_second_later_is_young(self):
        self.assertEqual(self.tabs(90, 5), [3, 4])
        self.assertEqual(self.tabs(90, 5, seconds=-1), [1, 2])
        self.assertEqual(self.tabs(90, 5, seconds=1), [3, 4])

    def test_a_row_without_a_video_count_fits_no_tab(self):
        self.assertEqual((self.tabs(10, None), self.tabs(400, None)), ([], []))

    def test_the_tab_table_names_keys_limits_and_ages(self):
        self.assertEqual(finder.ANOMALY_TABS, (("anomalies_1", "Аномалии 1", 30, False), ("anomalies_2", "Аномалии 2", 269, False),
                                               ("anomalies_3", "Аномалии 3", 30, True), ("anomalies_4", "Аномалии 4", 269, True)))


class TopVideoTest(unittest.TestCase):
    def test_the_most_viewed_video_of_20_minutes_or_more_wins(self):
        items = [video("v_short", "C", "PT3M", views=10 ** 6), video("v_long", "C", "PT30M", views=500, title="Long"),
                 video("v_mid", "C", "PT25M", views=900, title="Mid", published="2026-09-30T08:00:00Z")]
        self.assertEqual(top(items), {"title": "Mid", "views": 900, "published_at": "2026-09-30T08:00:00Z", "median": 500, "likes": None, "white": 0})

    def test_the_20_minute_floor_is_inclusive_and_a_tie_goes_to_the_first(self):
        self.assertEqual(top([video("v_1199", "C", "PT19M59S", views=5)]), {"white": 0})
        items = [video("v_a", "C", "PT20M", views=7, title="A"), video("v_b", "C", "PT21M", views=7, title="B")]
        self.assertEqual(top(items)["title"], "A")
        self.assertEqual(top([video("v_zero", "C", "PT1H", views=0, title="Z")])["views"], 0)  # no views is still a video

    def test_no_qualifying_video_gives_a_dict_with_only_the_white_rank(self):
        self.assertEqual(top([video("v1", "C", "PT3M"), video("v2", "C", "PT10M", views=99)]), {"white": 0})
        self.assertEqual(top([]), {"white": 0})
        self.assertEqual(top([video("v1", "C", "PT3M")], white=WHITE), {"white": 3})  # no tag matched: after all of them

    def test_only_a_music_video_can_be_the_top(self):
        items = [video("v_talk", "C", "PT3H", views=9000, category="22"), video("v_none", "C", "PT3H", views=8000, category=None),
                 video("v_music", "C", "PT30M", views=10, category="10", title="Music")]
        self.assertEqual(top(items)["title"], "Music")
        self.assertEqual(top(items[:2]), {"white": 0})  # a long upload of another category (or of none) is no top video

    def test_the_white_rank_is_the_best_of_all_uploads_whatever_their_length_category_or_views(self):
        items = [video("v_top", "C", "PT2H", views=900, title="Piano", category="10"),
                 video("v_short", "C", "PT3M", title="Musique douce"),                  # France, 3rd of the list
                 video("v_talk", "C", "PT3H", title="Deutsch lernen", category="27"),   # Germany: not music, still counts
                 video("v_tags", "C", "PT1M", tags=["America"])]                        # the USA, by a tag
        best = top(items, white=WHITE)
        self.assertEqual((best["title"], best["views"], best["white"]), ("Piano", 900, 0))
        self.assertEqual(top(items[:3], white=WHITE)["white"], 1)  # without the USA tag: Germany is the best of the rest
        by_language = video("v_lang", "C", "PT1H", language="fr")
        by_audio = video("v_audio", "C", "PT1H", audio_language="de-AT")
        self.assertEqual(top([by_language], white=WHITE)["white"], 2)
        self.assertEqual(top([by_language, by_audio], white=WHITE)["white"], 1)

    def test_a_ta_hit_still_wins_over_everything(self):
        items = [video("v_ok", "C", "PT2H", views=5, title="USA piano"), video("v_hi", "C", "PT3M", title="Hindi songs")]
        self.assertEqual(top(items, ta_list("hindi"), WHITE), {"ta": True})

    def test_an_empty_list_makes_no_api_call(self):
        with mock.patch.object(finder, "api") as fake:
            self.assertEqual(finder.top_video([]), {"white": 0, "seen": []})
            self.assertEqual(finder.top_video([], None, WHITE), {"white": 3, "seen": []})
        fake.assert_not_called()

    def test_top_video_lists_seen(self):  # every upload with a view count, any length or category, in the API's order, with its likes and seconds
        no_stats = video("v_nostats", "C", "PT2H", views=5)
        del no_stats["statistics"]
        items = [video("v_short", "C", "PT3M", views=70, title="Short", published="2026-10-05T01:00:00Z", likes=3),
                 video("v_long", "C", "PT30M", views=500, title="Long", published="2026-10-04T02:00:00Z"),  # likes hidden
                 video("v_talk", "C", "PT3H", views=9, title="Talk", category="22", published="2026-10-03T03:00:00Z", likes=0),
                 no_stats]
        fake = FakeAPI(videos={i["id"]: i for i in items})
        with mock.patch.object(finder, "api", fake):
            best = finder.top_video([i["id"] for i in items])
        self.assertEqual(best["seen"], [("v_short", "Short", "2026-10-05T01:00:00Z", 70, 3, 180),
                                        ("v_long", "Long", "2026-10-04T02:00:00Z", 500, None, 1800),
                                        ("v_talk", "Talk", "2026-10-03T03:00:00Z", 9, 0, 10800)])
        self.assertEqual(best["title"], "Long")  # the rest of the answer is as before
        with mock.patch.object(finder, "api", FakeAPI(videos={"v_hi": video("v_hi", "C", "PT3M", title="Hindi")})):
            self.assertEqual(finder.top_video(["v_hi"], ta_list("hindi")), {"ta": True})  # no "seen" for a TA hit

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


class TopLikesTest(unittest.TestCase):
    def test_the_likes_are_those_of_the_top_video_and_hidden_likes_are_none(self):
        items = [video("a", "C", "PT2H", views=100, likes=7), video("b", "C", "PT2H", views=900, likes=45),
                 video("c", "C", "PT2H", views=500)]
        self.assertEqual(top(items)["likes"], 45)
        self.assertIsNone(top(items[2:])["likes"])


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


class QuotaDayTest(unittest.TestCase):
    """The search quota is refilled at midnight Pacific time (07:00 UTC in summer time, else 08:00), worked out by hand."""

    def test_summer_time_starts_on_the_second_sunday_of_march_and_ends_on_the_first_sunday_of_november(self):
        at = lambda *parts: datetime(*parts, tzinfo=timezone.utc)
        for when, hours in ((at(2026, 3, 8, 9, 59), 8), (at(2026, 3, 8, 10, 0), 7), (at(2026, 10, 10, 12, 0), 7),
                            (at(2026, 11, 1, 8, 59), 7), (at(2026, 11, 1, 9, 0), 8), (at(2026, 12, 1, 0, 0), 8),
                            (at(2027, 3, 14, 9, 59), 8), (at(2027, 3, 14, 10, 0), 7),
                            (at(2027, 11, 7, 8, 59), 7), (at(2027, 11, 7, 9, 0), 8)):
            self.assertEqual(finder.pacific_offset(when), hours, when)

    def test_the_quota_day_starts_at_the_last_midnight_pacific_time(self):
        at = lambda *parts: datetime(*parts, tzinfo=timezone.utc)
        for now, start in ((at(2026, 10, 10, 12, 0), at(2026, 10, 10, 7, 0)),
                           (at(2026, 10, 10, 6, 59), at(2026, 10, 9, 7, 0)),
                           (at(2026, 10, 10, 7, 0), at(2026, 10, 10, 7, 0)),
                           (at(2026, 12, 10, 7, 59), at(2026, 12, 9, 8, 0)),
                           (at(2026, 12, 10, 8, 0), at(2026, 12, 10, 8, 0)),
                           (at(2026, 3, 8, 7, 59), at(2026, 3, 7, 8, 0)),    # the day summer time begins has 23 hours
                           (at(2026, 3, 8, 12, 0), at(2026, 3, 8, 8, 0)),
                           (at(2026, 3, 9, 6, 59), at(2026, 3, 8, 8, 0)),
                           (at(2026, 3, 9, 7, 0), at(2026, 3, 9, 7, 0)),
                           (at(2026, 11, 1, 12, 0), at(2026, 11, 1, 7, 0)),  # the day it ends has 25
                           (at(2026, 11, 2, 7, 59), at(2026, 11, 1, 7, 0)),
                           (at(2026, 11, 2, 8, 0), at(2026, 11, 2, 8, 0))):
            self.assertEqual(finder.quota_day_start(now), start, now)

    def test_searches_today_counts_the_funnel_from_that_midnight_on(self):
        con = sqlite3.connect(":memory:")
        finder.prepare(con)
        for run_at, searches in (("2026-10-10T06:59:59+00:00", 40), ("2026-10-10T07:00:00+00:00", 30),
                                 ("2026-10-10T09:00:00+00:00", None), ("2026-10-10T10:00:00+00:00", 5)):
            con.execute("INSERT INTO funnel (run_at, keyword, found, blacklisted, ta, live_or_bad, too_short, qualified,"
                        " channels, anomalies, cut, searches) VALUES (?, 'k', 0, 0, 0, 0, 0, 0, 0, 0, 0, ?)",
                        (run_at, searches))
        self.assertEqual(finder.searches_today(con, datetime(2026, 10, 10, 12, 0, tzinfo=timezone.utc)), 35)
        self.assertEqual(finder.searches_today(con, datetime(2026, 10, 10, 6, 0, tzinfo=timezone.utc)), 75)
        con.close()


class QuotaLedgerTest(unittest.TestCase):
    """The quota day's calls by bucket, counted in LEDGER_FILE over every run and restart: the cloud's report of what is left."""
    DAY_OVER = "defaultSearchListPerDayPerProject"

    def setUp(self):
        for state in (finder.CALLS, finder.REFUSALS):
            state.clear()
            self.addCleanup(state.clear)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ledger = Path(tmp.name) / "quota_ledger.json"
        for patcher in (mock.patch.object(finder, "BASE", Path(tmp.name)), mock.patch.object(finder, "LEDGER_FILE", "quota_ledger.json"),
                        mock.patch.object(finder, "API_KEY", "k")):
            patcher.start()
            self.addCleanup(patcher.stop)
        clock = mock.patch.object(finder, "wall_now", return_value=datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc))
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def call(self, endpoint):
        with mock.patch.object(finder.urllib.request, "urlopen", return_value=io.BytesIO(b"{}")):
            finder.api(endpoint, id="x")

    def refuse(self, endpoint, error, logged=True):
        with mock.patch.object(finder.urllib.request, "urlopen", mock.Mock(side_effect=error)), \
                (self.assertLogs if logged else self.assertNoLogs)("finder", level="INFO"), \
                self.assertRaises(urllib.error.HTTPError):
            finder.api(endpoint, id="x")

    def read(self):
        return json.loads(self.ledger.read_text(encoding="utf-8"))

    def test_every_whole_answer_is_counted_in_its_bucket_with_the_limits(self):
        for endpoint in ("search", "videos", "channels", "videos"):
            self.call(endpoint)
        self.assertEqual(self.read(), {"day": "2026-11-03", "search": 1, "units": 3, "search_limit": 100, "unit_limit": 10000})

    def test_the_count_goes_on_after_a_restart_and_starts_again_at_midnight_pacific_time(self):
        self.call("videos")
        finder.CALLS.clear()  # a new process: the file keeps the day's count
        self.call("search")
        self.assertEqual((self.read()["search"], self.read()["units"]), (1, 1))
        self.clock.return_value = datetime(2026, 11, 4, 7, 59, tzinfo=timezone.utc)  # 23:59 PST: still the 3rd
        self.call("videos")
        self.assertEqual((self.read()["day"], self.read()["units"]), ("2026-11-03", 2))
        self.clock.return_value = datetime(2026, 11, 4, 8, 0, tzinfo=timezone.utc)  # midnight PST
        self.call("videos")
        self.assertEqual(self.read(), {"day": "2026-11-04", "search": 0, "units": 1, "search_limit": 100, "unit_limit": 10000})

    def test_the_day_is_the_pacific_date_in_summer_time_too(self):
        for at, day in ((datetime(2026, 10, 10, 6, 59, tzinfo=timezone.utc), "2026-10-09"),  # 23:59 PDT on the 9th
                        (datetime(2026, 10, 10, 7, 30, tzinfo=timezone.utc), "2026-10-10")):  # 00:30 PDT: with winter time it would still be the 9th
            with self.subTest(at=at):
                self.clock.return_value = at
                self.call("videos")
                self.assertEqual(self.read()["day"], day)

    def test_a_refusal_counts_nothing_and_a_spent_bucket_is_marked_with_the_count_it_ended_on(self):
        self.call("search")
        self.call("search")
        self.refuse("search", http_error(429, "rateLimitExceeded", self.DAY_OVER))
        self.call("videos")
        self.refuse("videos", http_error(403, "quotaExceeded", "defaultPerDayPerProject"))
        self.assertEqual(self.read(), {"day": "2026-11-03", "search": 2, "units": 1, "search_limit": 100,
                                       "unit_limit": 10000, "search_over": 2, "units_over": 1})

    def test_an_answer_after_a_refusal_takes_the_mark_off_that_bucket(self):  # the search top-up: Google served more
        self.call("search")
        self.refuse("search", http_error(429, "rateLimitExceeded", self.DAY_OVER))
        self.refuse("videos", http_error(403, "quotaExceeded", "defaultPerDayPerProject"))
        self.call("search")
        self.assertEqual((self.read()["search"], self.read().get("search_over"), self.read().get("units_over")), (2, None, 0))

    def test_a_per_minute_refusal_or_another_error_marks_no_bucket(self):
        self.call("search")
        self.refuse("search", http_error(429, "rateLimitExceeded", "defaultSearchListPerMinutePerProject"))
        self.refuse("videos", http_error(403, "forbidden"), logged=False)
        self.assertNotIn("search_over", self.read())
        self.assertNotIn("units_over", self.read())

    def test_a_new_day_forgets_the_marks_of_the_old_one(self):
        self.call("search")
        self.refuse("search", http_error(429, "rateLimitExceeded", self.DAY_OVER))
        self.clock.return_value = datetime(2026, 11, 4, 8, 0, tzinfo=timezone.utc)
        self.call("search")
        self.assertEqual(self.read(), {"day": "2026-11-04", "search": 1, "units": 0, "search_limit": 100, "unit_limit": 10000})

    def test_a_broken_ledger_starts_again_and_a_failed_write_never_breaks_a_call(self):
        for broken in ("not json", "[]", ""):
            with self.subTest(broken=broken):
                self.ledger.write_text(broken, encoding="utf-8")
                self.call("videos")
                self.assertEqual(self.read()["units"], 1)
        with mock.patch.object(finder.os, "replace", side_effect=OSError("disk full")):
            self.call("videos")  # the answer still comes back: the count is only a report

    def test_with_no_file_name_nothing_is_read_or_written(self):
        with mock.patch.object(finder, "LEDGER_FILE", ""), mock.patch.object(finder.Path, "write_text") as write, \
                mock.patch.object(finder.Path, "read_text") as read:
            self.call("videos")
            self.refuse("search", http_error(429, "rateLimitExceeded", self.DAY_OVER))
        write.assert_not_called()
        read.assert_not_called()
        self.assertFalse(self.ledger.exists())

    def test_the_units_refusal_that_ends_the_crawl_marks_the_bucket_too(self):  # note_refusal returns early there, after the mark
        self.call("videos")
        with mock.patch.object(finder, "IN_CRAWL", True):
            self.refuse("videos", http_error(403, "quotaExceeded", "defaultPerDayPerProject"), logged=False)
        self.assertEqual((self.read()["units"], self.read()["units_over"]), (1, 1))

    def test_a_count_that_is_no_number_starts_again_at_zero(self):
        self.ledger.write_text(json.dumps({"day": "2026-11-03", "search": "5", "units": None, "search_over": "x"}), encoding="utf-8")
        self.call("search")
        self.call("videos")
        self.assertEqual((self.read()["search"], self.read()["units"], self.read().get("search_over")), (1, 1, None))
        self.ledger.write_text(json.dumps({"day": "2026-11-03", "search": "5", "units": None}), encoding="utf-8")
        self.refuse("search", http_error(429, "rateLimitExceeded", self.DAY_OVER))
        self.assertEqual(self.read()["search_over"], 0)


class RunCase(unittest.TestCase):
    """Base of the run() tests: a temp folder and a fake API with a few channels. Has no tests of its own."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.db = self.folder / "finder.db"
        for counter in (finder.LONG_PLAYLISTS, finder.SHORTS_PLAYLISTS):  # module state, like CALLS: a run counts the playlists it reads
            counter.clear()
            self.addCleanup(counter.clear)
        for patcher in (mock.patch.object(finder.random, "shuffle", lambda seq: None),  # fixed tie order
                        mock.patch.object(finder, "CRAWL_DEPTH", 0),  # no crawl, unless a test says so
                        mock.patch.object(finder, "SMALL_DEEP_MAX", 0)):  # no deep reads of small channels, unless a test says so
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
                "v_new": video("v_new", "C_new", "PT2H", title='Rain, "Lofi" & Chill', views=5000, likes=45,  # twice as many views as subscribers: no "*"
                               published="2026-09-30T00:00:00Z"),
                "u_new_a": video("u_new_a", "C_new", "PT3M", views=10 ** 6, published="2026-08-20T10:00:00Z"),
                "v_short": video("v_short", "C_short", "PT15M", published="2026-09-30T00:00:00Z"),
                "v_live": video("v_live", "C_live", "P0D", live="live", published="2026-09-30T00:00:00Z"),
                "v_old": video("v_old", "C_old", "PT1H", published="2026-09-30T00:00:00Z"),
                "v_small": video("v_small", "C_small", "PT1H30M", published="2026-09-30T00:00:00Z"),
                "v_hidden": video("v_hidden", "C_hidden", "PT3H", published="2026-09-30T00:00:00Z"),
                "v_many": video("v_many", "C_many", "PT2H", published="2026-09-30T00:00:00Z"),
                "v_young": video("v_young", "C_young", "PT3H", views=3600, published="2026-09-25T00:00:00Z"),  # twice as many as its subscribers: no "*"
            },
            channels={
                "C_new": channel("C_new", 2500, "UU_new", video_count=12, title="New Lofi Channel",
                                 custom_url="@newlofi", created="2026-08-20T10:00:00Z", views=1234560),
                "C_old": channel("C_old", 50000, "UU_old", created="2025-01-01T00:00:00Z"),
                "C_small": channel("C_small", 500, "UU_small"),
                "C_hidden": channel("C_hidden", None, "UU_hidden", hidden=True, title="Hidden Subs Channel"),
                "C_many": channel("C_many", 8000, "UU_many", video_count=600),  # its Shorts count in the 600
                "C_young": channel("C_young", 1800, "UU_young", video_count=30, title="Young Channel",
                                   created="2026-09-01T00:00:00Z"),
            },
            playlists={  # keyed by the long-form playlist id; none for the channels that must never get this far
                ("UULF_new", None): page(["2026-09-30T00:00:00Z", "2026-08-20T10:00:00Z"], ids=["v_new", "u_new_a"]),
                ("UULF_old", None): page(["2026-10-06T00:00:00Z", "2025-01-01T00:00:00Z"]),  # its first video is old
                ("UULF_young", None): page(["2026-09-25T00:00:00Z"], ids=["v_young"]),
                ("UULF_many", None): page(["2026-10-01T00:00:00Z"], ids=["v_many"], total=270),  # 270 long videos
            },
        )

    def run_finder(self, keywords, now, blacklist=(), ta=None, white=(), banned=()):
        with mock.patch.object(finder, "api", self.fake):
            return finder.run(list(keywords), list(blacklist), self.folder, now, ta, white, list(banned))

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
        return [core(padded(r, 17 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(now))]]

    def store(self, *rows, top=10 ** 6):
        """Snapshots of the run NOW written straight to the database. A row is (channel id, subscribers, age in days,
        white tag, source) and optionally the long videos and the age in days of the first of them (NULL when left out,
        as in rows of before v4). `top`: the views of every top video (10 ** 6: no row has the "*"; with top=1 each row has
        it and is on no channel tab, whatever its age)."""
        with closing(sqlite3.connect(self.db)) as con, con:
            finder.prepare(con)
            con.execute("INSERT OR IGNORE INTO runs (run_at, complete) VALUES (?, 1)", (finder.stamp(NOW),))
            for cid, subs, age, white, source, *more in rows:
                videos, oldest = (more + [None, None])[:2]
                con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title,"
                            " top_published_at, source, white, videos, oldest_at)"
                            " VALUES (?, ?, ?, ?, ?, ?, 't', '2026-09-01T00:00:00Z', ?, ?, ?, ?)",
                            (finder.stamp(NOW), cid, url(cid), subs, finder.stamp(NOW - timedelta(days=age)), top, source,
                             white, videos, oldest and finder.stamp(NOW - timedelta(days=oldest))))

    def everything(self):
        """«Все каналы» of the workbook, without the columns of Heat (as tab() does)."""
        return [core(padded(r, 12 + len(HEAT_HEADER))) for r in dict(self.book())[ALL_NAME]]

    def tab(self, number):
        """The rows of the workbook's anomaly tab `number` (1 to 4): every channel's latest snapshot."""
        return [core(padded(r, 12 + len(HEAT_HEADER))) for r in dict(self.book())[TAB_NAMES[number - 1]]]

    def phrases(self):
        return [padded(r, 11) for r in dict(self.book())["Фразы"]]

    def searches(self):
        return [p["q"] for ep, p in self.fake.calls if ep == "search"]


def iso(at):
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def dated(ids, at):
    published = iso(at)
    return [(video_id, published) for video_id in ids]

class PageErrorFake(FakeAPI):
    """Keep FakeAPI's date filtering, but refuse one selected page until toggled off."""

    def __init__(self, *args, failed_query, failed_token, **kwargs):
        super().__init__(*args, **kwargs)
        self.failed_query = failed_query
        self.failed_token = failed_token
        self.fail = True

    def __call__(self, endpoint, **params):
        if (self.fail and endpoint == "search" and params.get("q") == self.failed_query
                and params.get("pageToken") == self.failed_token):
            self.calls.append((endpoint, params))
            raise http_error(429, "rateLimitExceeded")
        return super().__call__(endpoint, **params)

class CursorRunMatrixTests(RunCase):
    def setUp(self):
        super().setUp()
        self.push_patch = mock.patch.object(finder, "push_sheets")
        self.push_patch.start()
        self.addCleanup(self.push_patch.stop)
        finder.CALLS.clear()

    def seed_visit(self, keyword, run_at, start, stop, *, found=0, searches=1, probe=0,
                   exhausted=1, cut=0, complete=1):
        with closing(sqlite3.connect(self.db)) as con, con:
            finder.prepare(con)
            run_at_s = finder.stamp(run_at)
            con.execute("INSERT OR IGNORE INTO runs (run_at, complete) VALUES (?, ?)",
                        (run_at_s, complete))
            row = {column: 0 for column in finder.FUNNEL_COLUMNS}
            row.update({
                "run_at": run_at_s,
                "keyword": keyword,
                "found": found,
                "searches": searches,
                "window_from": finder.stamp(start),
                "window_to": finder.stamp(stop),
                "probe": probe,
                "exhausted": exhausted,
                "cut": cut,
                "core": found if exhausted and not cut else None,
                "core_anomalies": 0 if exhausted and not cut else None,
                "core_fresh": 0 if exhausted and not cut else None,
                "arch_luck": None,
            })
            con.execute(
                "INSERT INTO funnel (%s) VALUES (%s)" % (
                    ", ".join(finder.FUNNEL_COLUMNS),
                    ", ".join("?" for _ in finder.FUNNEL_COLUMNS)),
                tuple(row[column] for column in finder.FUNNEL_COLUMNS))

    def seed_snapshot(self, channel_id, run_at, created, oldest):
        with closing(sqlite3.connect(self.db)) as con, con:
            finder.prepare(con)
            run_at_s = finder.stamp(run_at)
            con.execute("INSERT OR IGNORE INTO runs (run_at, complete) VALUES (?, 1)", (run_at_s,))
            con.execute(
                "INSERT OR REPLACE INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, "
                "top_title, top_published_at, source, white, videos, oldest_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (run_at_s, channel_id, url(channel_id), 2500, finder.stamp(created), 100,
                 "stored", finder.stamp(oldest), finder.FROM_SEARCH, None, 1, finder.stamp(oldest)))

    def search_calls(self):
        return [params for endpoint, params in self.fake.calls if endpoint == "search"]

    def latest_visit(self, keyword):
        return self.query("SELECT * FROM funnel WHERE keyword = ? ORDER BY run_at DESC LIMIT 1", keyword)[0]

    def graph_fake(self, search):
        seed_video_at = NOW - timedelta(days=4)
        child_video_at = NOW - timedelta(days=2)
        seed_channel = channel(
            "C_seed", 2500, "UU_seed", created=iso(NOW - timedelta(days=10)))
        child_channel = channel(
            "C_child", 2100, "UU_child", created=iso(NOW - timedelta(days=10)))
        videos = {
            "v_seed": video("v_seed", "C_seed", "PT1H", title="calm rain",
                                    published=iso(seed_video_at), views=100),
            "u_seed": video("u_seed", "C_seed", "PT1H", title="seed long mix",
                                    published=iso(seed_video_at), views=100),
            "u_child": video("u_child", "C_child", "PT1H", title="child long mix",
                                     published=iso(child_video_at), views=80),
        }
        return FakeAPI(
            search=search,
            videos=videos,
            channels={"C_seed": seed_channel, "C_child": child_channel},
            playlists={
                ("UULF_seed", None): page([iso(seed_video_at)], ids=["u_seed"]),
                ("UULF_child", None): page([iso(child_video_at)], ids=["u_child"]),
            },
            sections={"C_seed": ["C_child"]})

    def test_new_probe_uses_thirty_days_and_two_pages_then_retries_daywise(self):
        initial_start = NOW - timedelta(days=32)
        ids = ["probe_%03d" % n for n in range(125)]
        self.fake = FakeAPI(search={("fresh", None): dated(
            ids, NOW - timedelta(days=31) + timedelta(hours=12))})

        self.run_finder(["fresh"], NOW)

        first_calls = self.search_calls()
        first = self.latest_visit("fresh")
        self.assertEqual(len(first_calls), 2)
        self.assertEqual([call.get("pageToken") for call in first_calls], [None, "50"])
        self.assertEqual(first_calls[0]["publishedAfter"], iso(initial_start))
        self.assertEqual(first_calls[0]["publishedBefore"], iso(NOW - timedelta(days=2)))
        self.assertEqual((first["probe"], first["searches"], first["found"], first["exhausted"]),
                         (1, 2, 100, 0))
        self.assertEqual(first["window_from"], finder.stamp(initial_start))
        self.assertEqual(first["window_to"], finder.stamp(NOW - timedelta(days=2)))

        retry_at = NOW + timedelta(days=1)
        retry_end = retry_at - timedelta(days=2)
        retry_start = max(initial_start, retry_end - timedelta(days=30))
        self.fake.calls.clear()
        self.run_finder(["fresh"], retry_at)

        retry_calls = self.search_calls()
        retry = self.latest_visit("fresh")
        self.assertEqual(len(retry_calls), 2)
        self.assertEqual([call.get("pageToken") for call in retry_calls], [None, "50"])
        self.assertEqual(retry_calls[0]["publishedAfter"], iso(retry_start))
        self.assertEqual(retry_calls[0]["publishedBefore"], iso(retry_start + timedelta(days=1)))
        self.assertEqual((retry["probe"], retry["searches"], retry["window_from"], retry["window_to"]),
                         (0, 2, finder.stamp(retry_start), finder.stamp(retry_start + timedelta(days=1))))

    def test_catch_up_windows_are_at_most_eight_days_and_adjacent(self):
        self.seed_visit("mid", NOW - timedelta(days=1),
                        NOW - timedelta(days=20), NOW - timedelta(days=10))
        self.fake = FakeAPI(search={("mid", None): []})

        self.run_finder(["mid"], NOW)
        first = self.latest_visit("mid")
        first_start = finder.datetime.fromisoformat(first["window_from"])
        first_stop = finder.datetime.fromisoformat(first["window_to"])
        self.assertEqual((first_stop - first_start).total_seconds() / 86400, 8)

        self.run_finder(["mid"], NOW + timedelta(days=7))
        second = self.latest_visit("mid")
        second_start = finder.datetime.fromisoformat(second["window_from"])
        second_stop = finder.datetime.fromisoformat(second["window_to"])
        self.assertEqual(second_start, first_stop)
        self.assertLessEqual((second_stop - second_start).total_seconds() / 86400, 8)

    def test_quiet_phrase_waits_for_its_seven_day_window(self):
        self.seed_visit("quiet", NOW - timedelta(days=1),
                        NOW - timedelta(days=9), NOW - timedelta(days=8))
        self.fake = FakeAPI(search={("quiet", None): []})

        early = self.run_finder(["quiet"], NOW)
        self.assertTrue(early["idle"])
        self.assertEqual(self.search_calls(), [])

        due_at = NOW + timedelta(days=1)
        due = self.run_finder(["quiet"], due_at)
        visit = self.latest_visit("quiet")
        self.assertFalse(due["idle"])
        self.assertEqual(len(self.search_calls()), 1)
        self.assertEqual(visit["window_from"], finder.stamp(NOW - timedelta(days=8)))
        self.assertEqual(visit["window_to"], finder.stamp(due_at - timedelta(days=2)))

    def test_wide_phrase_gets_newest_day_then_a_second_page_only_below_eighty(self):
        ids = ["wide_%03d" % n for n in range(125)]
        published = NOW - timedelta(days=2) - timedelta(hours=12)
        self.seed_visit("wide", NOW - timedelta(days=1),
                        NOW - timedelta(days=4), NOW - timedelta(days=3),
                        found=50, exhausted=1)
        self.fake = FakeAPI(search={("wide", None): dated(ids, published)})
        self.run_finder(["wide"], NOW)

        calls = self.search_calls()
        row = self.latest_visit("wide")
        self.assertEqual(len(calls), 2)
        self.assertEqual([call.get("pageToken") for call in calls], [None, "50"])
        self.assertEqual(calls[0]["publishedAfter"], iso(NOW - timedelta(days=3)))
        self.assertEqual(calls[0]["publishedBefore"], iso(NOW - timedelta(days=2)))
        self.assertEqual((row["searches"], row["head_found"], row["found"], row["exhausted"]),
                         (2, 50, 100, 0))


    def test_wide_second_page_stops_when_this_run_reaches_eighty_in_the_pacific_day(self):
        ids = ["wide_%03d" % n for n in range(125)]
        published = NOW - timedelta(days=2) - timedelta(hours=12)
        self.seed_visit("wide", NOW - timedelta(days=3),
                        NOW - timedelta(days=4), NOW - timedelta(days=3),
                        found=50, exhausted=1)
        spent_at = NOW - timedelta(hours=1)  # NOW is 20:00 Pacific time (Oct 6): the day began at 07:00 UTC on Oct 6
        self.seed_visit("spent", spent_at, NOW - timedelta(days=10),
                        NOW - timedelta(days=9), searches=79, complete=0)  # an incomplete run: the 20 hour pause is not on
        self.fake = FakeAPI(search={("wide", None): dated(ids, published)})

        self.run_finder(["wide"], NOW)

        calls = self.search_calls()
        row = self.latest_visit("wide")
        self.assertEqual(len(calls), 1)
        self.assertNotIn("pageToken", calls[0])
        self.assertEqual(row["searches"], 1)

    def test_searches_before_the_last_midnight_pacific_time_are_a_new_quota_day_not_a_rolling_one(self):
        ids = ["wide_%03d" % n for n in range(125)]
        published = NOW - timedelta(days=2) - timedelta(hours=12)
        self.seed_visit("wide", NOW - timedelta(days=3),
                        NOW - timedelta(days=4), NOW - timedelta(days=3),
                        found=50, exhausted=1)
        self.seed_visit("spent", NOW - timedelta(hours=23), NOW - timedelta(days=10),
                        NOW - timedelta(days=9), searches=79)  # 04:00 UTC on Oct 6: before 07:00, yesterday's quota
        self.fake = FakeAPI(search={("wide", None): dated(ids, published)})

        self.run_finder(["wide"], NOW)

        self.assertEqual([call.get("pageToken") for call in self.search_calls()], [None, "50"])

    def test_the_last_24_hours_count_again_when_the_pacific_day_is_off(self):
        ids = ["wide_%03d" % n for n in range(125)]
        published = NOW - timedelta(days=2) - timedelta(hours=12)
        self.seed_visit("wide", NOW - timedelta(days=3),
                        NOW - timedelta(days=4), NOW - timedelta(days=3),
                        found=50, exhausted=1)
        self.seed_visit("spent", NOW - timedelta(hours=23), NOW - timedelta(days=10),
                        NOW - timedelta(days=9), searches=79)
        self.fake = FakeAPI(search={("wide", None): dated(ids, published)})

        with mock.patch.object(finder, "PACIFIC_QUOTA_DAY", False), self.assertLogs("finder", level="INFO") as logs:
            self.run_finder(["wide"], NOW)

        self.assertEqual([call.get("pageToken") for call in self.search_calls()], [None])
        self.assertFalse([r for r in logs.records if r.getMessage().startswith("Квота поиска, сутки по Тихому океану")])

    def test_the_log_says_how_many_searches_are_left_and_when_the_quota_comes_back(self):
        self.seed_visit("spent", NOW - timedelta(hours=1), NOW - timedelta(days=10),
                        NOW - timedelta(days=9), searches=10)
        self.fake = FakeAPI(search={("a", None): search_page(["v_new"], "a2"), ("a", "a2"): search_page(["v_young"])})

        with self.assertLogs("finder", level="INFO") as logs:
            self.run_finder(["a"], NOW)

        line = [r.getMessage() for r in logs.records if r.getMessage().startswith("Квота поиска, сутки по Тихому океану")]
        self.assertEqual(len(line), 1)
        self.assertIn("потрачено 10, в этом 2, остаток по журналу 88 из 100; сброс в", line[0])
        self.assertTrue(line[0].endswith("через 4.0 ч"))  # NOW is 03:00 UTC: the reset is at 07:00 UTC, midnight Pacific time

    def test_a_refused_search_is_not_counted_as_spent(self):
        self.fake = FakeAPI(search={("a", None): search_page(["v_new"], "a2"), ("a", "a2"): ("error", 429, "rateLimitExceeded")})

        with self.assertLogs("finder", level="INFO") as logs:
            self.run_finder(["a"], NOW)

        self.assertIn("потрачено поисков 1 из 100", [r.getMessage() for r in logs.records if r.getMessage().startswith("Поиск:")][0])

    def test_search_budget_is_one_hundred_and_budget_use_is_not_a_quota_error(self):
        keywords = ["budget_%03d" % n for n in range(finder.SEARCH_BUDGET + 1)]
        self.fake = FakeAPI(search={(keyword, None): [] for keyword in keywords})

        stats = self.run_finder(keywords, NOW)

        self.assertEqual(len(self.search_calls()), finder.SEARCH_BUDGET)
        self.assertEqual(stats["keywords"], finder.SEARCH_BUDGET)
        self.assertFalse(stats["quota_hit"])
        self.assertTrue(stats["table"])
        run = self.query("SELECT complete FROM runs WHERE run_at = ?", finder.stamp(NOW))[0]
        self.assertEqual(run["complete"], 1)
        saved = {row["keyword"] for row in self.query("SELECT keyword FROM funnel WHERE run_at = ?",
                                                       finder.stamp(NOW))}
        self.assertEqual(len(saved), finder.SEARCH_BUDGET)
        self.assertNotIn(keywords[-1], saved)

    def test_twenty_hour_pause_holds_but_a_new_phrase_overrides_it(self):
        recent = NOW - timedelta(hours=1)
        self.seed_visit("quiet", recent, NOW - timedelta(days=9),
                        NOW - timedelta(days=8))
        self.fake = FakeAPI(search={("new", None): []})

        paused = self.run_finder(["quiet"], NOW)
        self.assertTrue(paused["recent"])
        self.assertEqual(self.search_calls(), [])

        self.fake.calls.clear()
        bypassed = self.run_finder(["quiet", "new"], NOW)
        self.assertFalse(bypassed["recent"])
        self.assertEqual([call["q"] for call in self.search_calls()], ["new"])
        self.assertEqual(self.latest_visit("new")["probe"], 1)

    def test_idle_run_rechecks_known_channels_crawls_writes_table_and_completes(self):
        self.seed_visit("quiet", NOW - timedelta(days=1),
                        NOW - timedelta(days=9), NOW - timedelta(days=8))
        self.seed_snapshot("C_seed", NOW - timedelta(days=3),
                           NOW - timedelta(days=10), NOW - timedelta(days=4))
        self.fake = self.graph_fake(search={})
        now = NOW

        with mock.patch.object(finder, "CRAWL_DEPTH", 1):
            stats = self.run_finder(["quiet"], now)

        self.assertTrue(stats["idle"])
        self.assertTrue(stats["table"])
        self.assertEqual(self.search_calls(), [])
        self.assertIn("C_seed", self.fake.ids_requested("channels"))
        self.assertIn("C_seed", self.fake.sections_requested())
        self.assertEqual(stats["crawled"], 1)
        run = self.query("SELECT complete FROM runs WHERE run_at = ?", finder.stamp(now))[0]
        self.assertEqual(run["complete"], 1)

    def test_429_on_third_search_preserves_prior_rows_and_retries_the_new_probe(self):
        self.fake = FakeAPI(search={
            ("a", None): [],
            ("b", None): [],
            ("c", None): ("error", 429, "rateLimitExceeded"),
        })

        first_stats = self.run_finder(["a", "b", "c"], NOW)
        first_calls = self.search_calls()
        self.assertEqual([call["q"] for call in first_calls], ["a", "b", "c", "c"])  # c once more before the crawl: a refusal costs nothing
        self.assertTrue(first_stats["quota_hit"])
        self.assertEqual(first_stats["keywords"], 2)
        first_rows = {row["keyword"]: row for row in self.query(
            "SELECT * FROM funnel WHERE run_at = ?", finder.stamp(NOW))}
        self.assertEqual(set(first_rows), {"a", "b"})
        self.assertEqual([first_rows[k]["cut"] for k in ("a", "b")], [0, 0])
        self.assertEqual(self.query("SELECT complete FROM runs WHERE run_at = ?",
                                    finder.stamp(NOW))[0]["complete"], 0)

        retry_at = NOW + timedelta(days=1)
        self.fake.search[("c", None)] = []
        self.fake.calls.clear()
        self.run_finder(["a", "b", "c"], retry_at)
        retry = self.latest_visit("c")
        retry_start = retry_at - timedelta(days=32)
        self.assertEqual([call["q"] for call in self.search_calls()], ["c"])
        self.assertEqual(retry["probe"], 1)
        self.assertEqual(retry["window_from"], finder.stamp(retry_start))

    def test_429_on_probe_page_two_marks_cut_and_retries_from_probe_start(self):
        ids = ["cut_%03d" % n for n in range(101)]
        published = NOW - timedelta(days=31) + timedelta(hours=12)
        self.fake = PageErrorFake(
            search={("probe", None): dated(ids, published)},
            failed_query="probe", failed_token="50")

        first_stats = self.run_finder(["probe"], NOW)
        first = self.latest_visit("probe")
        original_start = NOW - timedelta(days=32)
        self.assertTrue(first_stats["quota_hit"])
        self.assertEqual(len(self.search_calls()), 2)
        self.assertEqual((first["probe"], first["cut"], first["searches"], first["found"]), (1, 1, 1, 50))
        self.assertEqual(first["window_from"], finder.stamp(original_start))
        self.assertIsNone(first["core"])

        retry_at = NOW + timedelta(days=1)
        expected_start = max(original_start, retry_at - timedelta(days=32))
        self.fake.fail = False
        self.fake.calls.clear()
        retry_stats = self.run_finder(["probe"], retry_at)
        retry_calls = self.search_calls()
        retry = self.latest_visit("probe")
        self.assertFalse(retry_stats["quota_hit"])
        self.assertEqual([call.get("pageToken") for call in retry_calls], [None, "50"])
        self.assertEqual(retry_calls[0]["publishedAfter"], iso(expected_start))
        self.assertEqual(retry_calls[0]["publishedBefore"], iso(expected_start + timedelta(days=1)))
        self.assertEqual((retry["probe"], retry["cut"], retry["searches"], retry["window_from"]),
                         (0, 0, 2, finder.stamp(expected_start)))

    def test_arch_anomaly_is_flagged_sorted_first_and_logged(self):
        arch_at = NOW - timedelta(days=7)
        other_at = NOW - timedelta(days=6)
        self.fake = FakeAPI(
            search={
                ("lofi", None): dated(["v_arch"], arch_at),
                ("jazz", None): dated(["v_other"], other_at),
            },
            videos={
                "v_arch": video("v_arch", "C_arch", "PT1H", title="lofi ambient",
                                        published=iso(arch_at), views=120),
                "u_arch": video("u_arch", "C_arch", "PT1H", title="archive long mix",
                                        published=iso(arch_at), views=100),
                "v_other": video("v_other", "C_small", "PT1H", title="jazz piano",
                                         published=iso(other_at), views=90),
            },
            channels={
                "C_arch": channel("C_arch", 2500, "UU_arch", created=iso(NOW - timedelta(days=10))),
                "C_small": channel("C_small", 500, "UU_small", created=iso(NOW - timedelta(days=10))),
            },
            playlists={("UULF_arch", None): page([iso(arch_at)], ids=["u_arch"])})

        with self.assertLogs("finder", level="INFO") as logs:
            self.run_finder(["lofi", "jazz"], NOW)

        phrase_sheet = dict(self.book())["Фразы"]
        run_label = finder.label(finder.stamp(NOW))
        active = [row + [None] * (len(finder.PHRASE_HEAD) - len(row))
                  for row in phrase_sheet[1:] if row[0] == run_label]
        arch_col = finder.PHRASE_HEAD.index("Архианомалия")
        self.assertEqual([row[1] for row in active], ["lofi", "jazz"])
        self.assertEqual([len(row) for row in active], [31, 31])
        self.assertTrue(active[0][arch_col])
        self.assertFalse(active[1][arch_col])
        stored = {row["keyword"]: row for row in self.query(
            "SELECT * FROM funnel WHERE run_at = ?", finder.stamp(NOW))}
        self.assertEqual(stored["lofi"]["arch"], 1)
        self.assertIsNotNone(stored["lofi"]["arch_luck"])
        self.assertEqual(stored["jazz"]["arch"], 0)
        message = "\n".join(record.getMessage() for record in logs.records)
        self.assertIn("Архианомалии этого запуска", message)
        self.assertIn("lofi", message)

    def test_shared_search_root_gives_each_phrase_half_of_one_crawl_discovery(self):
        self.fake = self.graph_fake(search={
            ("phrase one", None): dated(["v_seed"], NOW - timedelta(days=4)),
            ("phrase two", None): dated(["v_seed"], NOW - timedelta(days=4)),
        })
        captured = []
        crawl = finder.crawl

        def record_seeds(con, seeds, *args):
            seeds = list(seeds)
            captured.extend(seeds)
            return crawl(con, seeds, *args)

        with mock.patch.object(finder, "CRAWL_DEPTH", 1), mock.patch.object(
                finder, "crawl", side_effect=record_seeds):
            stats = self.run_finder(["phrase one", "phrase two"], NOW)

        self.assertEqual(stats["crawled"], 1)
        self.assertEqual(len(captured), 1)
        self.assertEqual(set(captured[0][4]), {"phrase one", "phrase two"})
        credit = {row["keyword"]: row["crawl_anomalies"] for row in self.query(
            "SELECT keyword, crawl_anomalies FROM funnel WHERE run_at = ?", finder.stamp(NOW))}
        self.assertEqual(credit, {"phrase one": 0.5, "phrase two": 0.5})


class RunTest(RunCase):
    def test_two_successful_empty_searches_are_saved_when_the_third_hits_quota(self):
        self.fake.search = {("a", None): search_page([]), ("b", None): search_page([]),
                            ("c", None): ("error", 429, "rateLimitExceeded")}

        stats = self.run_finder(["a", "b", "c"], NOW)

        rows = (self.query("SELECT keyword, searches, probe, window_from, window_to FROM funnel ORDER BY keyword")
                if self.db.exists() else [])
        self.assertEqual([r["keyword"] for r in rows], ["a", "b"])
        self.assertTrue(all(r["searches"] == 1 and r["probe"] == 1 and r["window_from"] and r["window_to"] for r in rows))
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 0}])
        self.assertEqual((stats["keywords"], stats["videos"], stats["quota_hit"]), (2, 0, True))
        self.assertFalse((self.folder / "last_ok.txt").exists())

    def test_each_saved_channel_has_its_shorts_counted(self):
        self.fake.playlists[("UUSH_new", None)] = shorts_page(7)
        self.run_finder(["a"], NOW)
        snaps = self.snapshots()
        self.assertEqual((snaps["C_new"]["shorts"], snaps["C_young"]["shorts"]), (7, 0))  # C_young has no Shorts tab
        self.assertEqual(sorted(self.fake.shorts_requested()), ["UUSH_new", "UUSH_young"])  # none for the rejected ones

    def test_previously_stored_historical_channel_is_not_fresh_when_search_finds_it_again(self):
        previous = NOW - timedelta(days=100)
        with closing(sqlite3.connect(self.db)) as con, con:
            finder.prepare(con)
            con.execute("INSERT INTO runs VALUES (?, 1)", (finder.stamp(previous),))
            con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title, "
                         "top_published_at, source, white, videos, oldest_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (finder.stamp(previous), "C_hist", url("C_hist"), 3000, finder.stamp(NOW - timedelta(days=1000)),
                          500, "song", finder.stamp(NOW - timedelta(days=131)), "поиск", None, 2,
                          finder.stamp(NOW - timedelta(days=130))))
        self.fake.search = {("t", None): [("v_hist", ago(10))]}
        self.fake.videos["v_hist"] = video("v_hist", "C_hist", "PT2H", views=500, published=ago(10))
        self.fake.channels["C_hist"] = channel("C_hist", 3000, "UU_hist", created=ago(1000))
        self.fake.playlists[("UULF_hist", None)] = page([ago(10)], ids=["v_hist"])

        stats = self.run_finder(["t"], NOW)

        row = self.query("SELECT * FROM funnel WHERE run_at = ?", finder.stamp(NOW))[0]
        self.assertEqual((stats["new"], row["core_fresh"], row["arch"], row["core"]), (0, 0, 0, 1))

    def test_stores_a_run_a_snapshot_per_anomaly_and_a_funnel_row_per_phrase(self):
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a", "b"], NOW)

        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.WARNING, SEARCH_STOPPED % (2, 2, "quotaExceeded", 8))])
        self.assertEqual(stats, {"keywords": 1, "skipped_keywords": 0, "videos": 8, "qualified": 6, "channels": 4,
                                 "anomalies": 2, "new": 2, "crawled": 0, "quota_hit": True, "stale": False,
                                 "table": True, "recent": False, "idle": False, "tabs": [2, 2, 0, 0], "banned": 0,
                                 "small": {"watched": 1, "rising": 0, "deep": 0}})  # C_small is under MIN_SUBS: kept apart
        run_at = finder.stamp(NOW)
        self.assertEqual(self.query("SELECT * FROM runs"), [{"run_at": run_at, "complete": 0}])  # "b" failed
        snaps = self.snapshots()
        self.assertEqual(set(snaps), {"C_new", "C_young"})  # not the old, small, hidden-subscriber or 270-video ones
        self.assertEqual(snaps["C_new"], {
            "run_at": run_at, "channel_id": "C_new", "url": "https://www.youtube.com/@newlofi", "subs": 2500,
            "first_video_at": "2026-08-20T10:00:00+00:00", "top_views": 5000, "top_title": 'Rain, "Lofi" & Chill',
            "top_published_at": "2026-09-30T00:00:00Z", "source": "поиск", "white": None,  # the 3-minute upload never
            "videos": 2, "oldest_at": "2026-08-20T10:00:00+00:00", "median_views": 5000,  # becomes the top, but is counted
            "channel_views": 1234560, "top_likes": 45, "shorts": 0, "bot": ""})
        self.assertEqual(snaps["C_young"], {
            "run_at": run_at, "channel_id": "C_young", "url": url("C_young"), "subs": 1800,
            "first_video_at": "2026-09-01T00:00:00+00:00", "top_views": 3600, "top_title": "v_young",
            "top_published_at": "2026-09-25T00:00:00Z", "source": "поиск", "white": None,
            "videos": 1, "oldest_at": "2026-09-25T00:00:00+00:00", "median_views": 3600,
            "channel_views": None, "top_likes": None, "shorts": 0, "bot": ""})
        # "b" failed before it found anything, so only "a" has a funnel row
        self.assertEqual(self.query("SELECT run_at, keyword, found, blacklisted, ta, live_or_bad, too_short, qualified, channels, anomalies, cut FROM funnel"), [{
            "run_at": run_at, "keyword": "a", "found": 8, "blacklisted": 0, "ta": 0, "live_or_bad": 1,
            "too_short": 1, "qualified": 6, "channels": 4, "anomalies": 2, "cut": 0}])

        # short and live videos never reach channels.list; hidden and small channels stop right after it
        self.assertEqual(set(self.fake.ids_requested("channels")),
                         {"C_new", "C_old", "C_small", "C_hidden", "C_many", "C_young"})
        # old and young alike have their long playlist read (the Shorts-counting videoCount filters nobody):
        # C_old's first long video is a year old and C_many has 270 long videos, so both stop right there
        self.assertEqual(set(self.fake.playlists_requested()), {"UULF_new", "UULF_young", "UULF_old", "UULF_many"})
        # the top video is read for the channels that passed, from their own long uploads
        self.assertEqual(self.fake.ids_requested("videos", "contentDetails,statistics,snippet"),
                         ["v_new", "u_new_a", "v_young"])

        # search parameters are exactly the spec's, the music category included
        first_search = next(p for ep, p in self.fake.calls if ep == "search")
        self.assertEqual(first_search["publishedAfter"], "2026-09-05T03:00:00Z")
        expected = {"part": "id", "type": "video", "videoDuration": "long", "order": "relevance",
                    "maxResults": "50", "q": "a", "videoCategoryId": "10",
                    "regionCode": "US", "relevanceLanguage": "en"}
        for name, value in expected.items():
            self.assertEqual(str(first_search[name]), value, name)
        self.assertEqual(first_search["publishedBefore"], "2026-10-05T03:00:00Z")
        self.assertEqual(set(first_search), set(expected) | {"publishedAfter", "publishedBefore"})

    def test_a_channel_without_a_20_minute_music_upload_gets_no_row_in_the_search_stage_either(self):
        self.fake.playlists[("UULF_young", None)] = page(["2026-09-01T00:00:00Z"], ids=["u_young_short"])
        self.fake.videos["u_young_short"] = video("u_young_short", "C_young", "PT19M59S", views=5000)
        stats = self.run_finder(["a"], NOW)
        self.assertEqual(set(self.snapshots()), {"C_new"})  # the crawl's rule: no top video, no row
        self.assertEqual((stats["channels"], stats["anomalies"]), (4, 1))
        self.assertEqual([r[2] for r in self.sheet(NOW)[1:]], ["https://www.youtube.com/@newlofi"])

    def test_a_channel_whose_top_video_has_a_black_list_term_in_its_title_gets_no_row_but_the_others_do(self):
        self.fake.playlists[("UULF_young", None)] = page(["2026-09-01T00:00:00Z", "2026-09-02T00:00:00Z"],
                                                         ids=["v_young", "u_rain"])
        self.fake.videos["u_rain"] = video("u_rain", "C_young", "PT2H", views=9000, title="Rain Sounds")  # the top
        stats = self.run_finder(["a"], NOW, blacklist=["rain sounds"])  # v_young itself is clean
        self.assertEqual(set(self.snapshots()), {"C_new"})
        self.assertEqual((stats["channels"], stats["anomalies"]), (4, 1))

    def test_a_null_upload_id_never_aborts_the_run(self):
        self.fake.playlists[("UULF_new", None)]["items"].append(
            {"contentDetails": {"videoId": None, "videoPublishedAt": "2026-09-25T00:00:00Z"}})
        stats = self.run_finder(["a"], NOW)
        self.assertEqual(stats["anomalies"], 2)
        row = self.snapshots()["C_new"]  # the channel still gets its snapshot, from its other uploads
        self.assertEqual((row["first_video_at"], row["top_views"]), ("2026-08-20T10:00:00+00:00", 5000))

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
                self.assertEqual(tables, {"runs", "snapshots", "funnel", "video_views", "suggest_hits", "crawled", "finds", "auto_keys",
                                  "small", "small_videos", "small_finds", "small_out"})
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
        self.fake.search = {("a", None): search_page([])}
        self.run_finder(["a"], NOW)
        endless = search_page(["v_new"], "t")
        self.fake.search = {("a", None): endless, ("a", "t"): endless}
        self.fake.calls.clear()
        stats = self.run_finder(["a"], NOW + timedelta(days=7))
        self.assertEqual(len(self.searches()), 5)
        self.assertEqual((stats["quota_hit"], self.funnel()["a"]["probe"]), (False, 0))
        self.assertEqual(self.funnel()["a"]["searches"], 5)

    def test_every_due_phrase_gets_its_first_page_before_any_phrase_gets_a_second(self):
        self.fake.search = {("a", None): search_page(["v_new"], "a2"),
                            ("a", "a2"): search_page(["v_young"]), ("b", None): search_page(["v_new"])}
        stats = self.run_finder(["a", "b"], NOW)
        calls = [p for ep, p in self.fake.calls if ep == "search"]
        self.assertEqual([p["q"] for p in calls], ["a", "b", "a"])
        self.assertEqual({(p["publishedAfter"], p["publishedBefore"]) for p in calls},
                         {("2026-09-05T03:00:00Z", "2026-10-05T03:00:00Z")})
        self.assertFalse(stats["quota_hit"])
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})
        self.assertEqual({k: r["found"] for k, r in self.funnel().items()}, {"a": 2, "b": 1})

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
        self.assertEqual(stats["keywords"], 3)  # all three had their first page: the second page of d is what failed
        rows = self.funnel()
        self.assertEqual(sorted(rows), ["a", "c", "d"])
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
        self.assertEqual(self.searches(), ["a"])  # b raised on its first page, c never searched, a's second page is not tried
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

    def test_a_channel_whose_check_fails_is_skipped_and_the_others_are_checked(self):
        self.fake.playlists[("UULF_old", None)] = ("error", 503, "backendError")  # 2nd of the 4 big channels
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW)
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.WARNING, SKIPPED_CHECK % ("https://www.youtube.com/channel/C_old", "backendError"))])
        self.assertEqual((stats["channels"], stats["anomalies"]), (4, 2))
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})  # the 3rd and 4th are checked after the error
        self.assertEqual(self.fake.playlists_requested(), ["UULF_new", "UULF_old", "UULF_many", "UULF_young"])
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 0}])

    def test_only_the_phrases_of_a_skipped_channel_are_read_again(self):
        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page(["v_young"])}
        self.fake.playlists[("UULF_new", None)] = ("error", 503, "backendError")
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a", "b"], NOW)
        self.assertEqual(list(self.funnel()), ["b"])  # the probe of "a" holds the skipped channel: it leaves no row
        self.assertEqual(set(self.snapshots()), {"C_young"})
        self.fake.playlists[("UULF_new", None)] = page(["2026-09-30T00:00:00Z", "2026-08-20T10:00:00Z"], ids=["v_new", "u_new_a"])
        self.fake.calls.clear()
        self.run_finder(["a", "b"], NOW + timedelta(hours=1))
        self.assertEqual(self.searches(), ["a"])  # "b" was done
        self.assertEqual(set(self.snapshots(NOW + timedelta(hours=1))), {"C_new", "C_young"})

    def run_seven(self, failing, code=503, reason="backendError"):
        """Seven young channels A to G; the long-video playlist of each channel in `failing` answers with an error."""
        self.fake = young_channels(*[(name, 2000, 10, 20) for name in "ABCDEFG"])
        for name in failing:
            self.fake.playlists[("UULF_" + name, None)] = ("error", code, reason)
        with self.assertLogs("finder", level="WARNING") as logs:
            self.run_finder(["t"], NOW)
        return [r.getMessage() for r in logs.records]

    def test_five_failed_checks_in_a_row_stop_the_checks(self):
        self.assertEqual(self.run_seven("ABCDE")[-1], CHECKS_STOPPED % (5, 7, "backendError"))
        self.assertEqual(self.fake.playlists_requested(), ["UULF_" + name for name in "ABCDE"])

    def test_a_good_check_between_failures_resets_the_count(self):
        messages = self.run_seven("ABCEF")  # D is fine: never five failures in a row
        self.assertEqual(len(messages), 5)
        self.assertFalse(any(message.startswith("Ничего делать не нужно: проверка") for message in messages))
        self.assertEqual(len(self.fake.playlists_requested()), 7)

    def test_a_refusal_stops_the_checks_at_once(self):
        self.assertEqual(self.run_seven("B", 429, "rateLimitExceeded")[-1], CHECKS_STOPPED % (2, 7, "rateLimitExceeded"))
        self.assertEqual(self.fake.playlists_requested(), ["UULF_A", "UULF_B"])

    def test_a_network_error_in_top_video_skips_that_channel_too(self):
        self.fake = young_channels(("A", 2000, 10, 20), ("B", 3000, 10, 20), ("C", 4000, 10, 20))
        inner = self.fake

        def flaky(endpoint, **params):
            if endpoint == "videos" and "statistics" in params["part"] and params["id"] == "v_B":
                raise http_error(503, "backendError")
            return inner(endpoint, **params)

        with mock.patch.object(finder, "api", flaky), self.assertLogs("finder", level="WARNING") as logs:
            stats = finder.run(["t"], [], self.folder, NOW)
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.WARNING, SKIPPED_CHECK % ("https://www.youtube.com/channel/C_B", "backendError"))])
        self.assertEqual((stats["channels"], stats["anomalies"]), (3, 2))
        self.assertEqual(set(self.snapshots()), {"C_A", "C_C"})  # B has none; C is checked after it
        self.assertEqual(inner.playlists_requested(), ["UULF_A", "UULF_B", "UULF_C"])
        self.assertTrue((self.folder / "last_ok.txt").exists())

    def test_malformed_api_items_never_abort_the_run(self):
        self.fake.search[("a", None)] = search_page(["v_new", "v_junk", "v_j2", "v_old", "v_young"])
        self.fake.videos["v_junk"] = {"id": "v_junk"}  # no snippet, no contentDetails
        self.fake.videos["v_j2"] = video("v_j2", "C_j2", "PT2H")
        self.fake.channels["C_j2"] = {"id": "C_j2", "snippet": {"title": "No stats"}}  # no statistics or contentDetails
        self.fake.playlists[("UULF_new", None)]["items"].append({})  # a playlist item without contentDetails
        with self.assertLogs("finder", level="INFO"):
            stats = self.run_finder(["a"], NOW)
        self.assertEqual((stats["videos"], stats["qualified"], stats["channels"], stats["anomalies"]), (5, 4, 3, 2))
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})
        # the skipped video still counts as found, under live_or_bad
        row = self.funnel()["a"]
        self.assertEqual([row[k] for k in ("found", "blacklisted", "live_or_bad", "too_short", "qualified", "channels",
                                           "anomalies", "cut")], [5, 0, 1, 0, 4, 3, 2, 0])


class FillShortsTest(RunCase):
    """fill_shorts: the Shorts count of each channel whose latest snapshot lacks it (rows of before 2026-10-16, and of the
    channels no run checks again), one unit each, read once; run() does it before the crawl."""
    OLD, NEW = NOW - timedelta(days=30), NOW - timedelta(days=2)

    @staticmethod
    def ucid(letter):
        return "UC" + letter * 22

    def store(self, at, letter, shorts=None):
        with closing(sqlite3.connect(self.db)) as con, con:
            finder.prepare(con)
            con.execute("INSERT OR IGNORE INTO runs VALUES (?, 1)", (finder.stamp(at),))
            con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title, "
                        "top_published_at, source, white, videos, oldest_at, shorts) VALUES (?, ?, ?, 3000, ?, 500, 'song', ?, "
                        "'поиск', NULL, 5, ?, ?)",
                        (finder.stamp(at), self.ucid(letter), url(self.ucid(letter)), finder.stamp(NOW - timedelta(days=1000)),
                         finder.stamp(NOW - timedelta(days=300)), finder.stamp(NOW - timedelta(days=300)), shorts))

    def shorts(self):
        return {(r["run_at"], r["channel_id"][2]): r["shorts"] for r in self.query("SELECT run_at, channel_id, shorts FROM snapshots")}

    def fill(self):
        with mock.patch.object(finder, "api", self.fake), Records() as logs, closing(sqlite3.connect(self.db)) as con:
            filled = finder.fill_shorts(con)
        return filled, logs.lines

    def test_the_latest_snapshot_without_a_count_is_filled_and_the_others_are_left_alone(self):
        self.store(self.OLD, "a")
        self.store(self.NEW, "a")             # a's latest: filled
        self.store(self.NEW, "b", shorts=3)   # has its count: no call
        self.store(self.OLD, "c")             # c's only one: filled with 0 (no Shorts tab)
        self.fake.playlists[("UUSH" + "a" * 22, None)] = shorts_page(40)
        filled, logs = self.fill()
        old, new = finder.stamp(self.OLD), finder.stamp(self.NEW)
        self.assertEqual(self.shorts(), {(old, "a"): None, (new, "a"): 40, (new, "b"): 3, (old, "c"): 0})
        self.assertEqual(sorted(self.fake.shorts_requested()), ["UUSH" + "a" * 22, "UUSH" + "c" * 22])
        self.assertEqual(filled, 2)
        self.assertIn((logging.INFO, "Шортсы: прочитано у 2 каналов из 2, у которых их числа не было"), logs)
        self.assertEqual(self.fill()[0], 0)  # read once
        self.assertEqual(len(self.fake.shorts_requested()), 2)

    def test_a_refusal_stops_it_and_the_rest_waits_for_the_next_run(self):
        for letter in "abc":
            self.store(self.NEW, letter)
        for letter in "abc":
            self.fake.playlists[("UUSH" + letter * 22, None)] = ("error", 403, "quotaExceeded")
        filled, logs = self.fill()
        self.assertEqual((filled, len(self.fake.shorts_requested())), (0, 1))
        self.assertEqual(set(self.shorts().values()), {None})
        self.assertTrue(any(level == logging.WARNING and text.startswith("Шортсы: чтение остановлено") for level, text in logs))

    def test_one_failed_channel_is_skipped_and_the_others_are_read(self):
        for letter in "abc":
            self.store(self.NEW, letter)
        self.fake.playlists[("UUSH" + "a" * 22, None)] = ("error", 503, "backendError")
        filled, _ = self.fill()
        new = finder.stamp(self.NEW)
        self.assertEqual(filled, 2)
        self.assertEqual(self.shorts(), {(new, "a"): None, (new, "b"): 0, (new, "c"): 0})

    def test_it_stops_after_so_many_failures_in_a_row_and_a_success_starts_the_count_again(self):
        for letter in "abcdefgh":
            self.store(self.NEW, letter)
        for letter in "ab" + "defgh":  # c succeeds between: the streak is d..h
            self.fake.playlists[("UUSH" + letter * 22, None)] = ("error", 503, "backendError")
        with mock.patch.object(finder, "CRAWL_ERRORS_IN_A_ROW", 4):
            filled, logs = self.fill()
        self.assertEqual(filled, 1)
        self.assertEqual(len(self.fake.shorts_requested()), 7)  # a, b, c, then d, e, f, g: the 4th in a row stops it; h waits
        self.assertTrue(any(text.startswith("Шортсы: чтение остановлено") for _, text in logs))

    def test_an_answer_without_a_total_is_not_written_and_is_asked_again_next_time(self):
        self.store(self.NEW, "a")
        self.fake.playlists[("UUSH" + "a" * 22, None)] = {"items": []}
        self.assertEqual(self.fill()[0], 0)
        self.assertEqual(set(self.shorts().values()), {None})
        self.fill()
        self.assertEqual(len(self.fake.shorts_requested()), 2)

    def test_the_run_fills_before_the_crawl_spends_the_units(self):
        self.store(self.OLD, "h")
        self.fake.playlists[("UUSH" + "h" * 22, None)] = shorts_page(12)
        self.fake.playlists[("UULF" + "h" * 22, None)] = ("error", 404, "playlistNotFound")  # fill_bots follows fill_shorts: nothing to judge
        seen = []

        def crawl(con, *args, **kwargs):
            seen.append(con.execute("SELECT shorts FROM snapshots WHERE channel_id = ?", (self.ucid("h"),)).fetchone()[0])
            return 0

        with mock.patch.object(finder, "CRAWL_DEPTH", 4), mock.patch.object(finder, "crawl", crawl):
            self.run_finder(["a"], NOW)
        self.assertEqual(seen, [12])

    def test_the_run_fills_a_channel_it_does_not_check_again(self):
        self.store(self.OLD, "h")  # old, its first long video 300 days ago: no recheck takes it
        self.fake.playlists[("UUSH" + "h" * 22, None)] = shorts_page(12)
        self.fake.playlists[("UULF" + "h" * 22, None)] = ("error", 404, "playlistNotFound")  # fill_bots follows fill_shorts: nothing to judge
        self.run_finder(["a"], NOW)
        self.assertEqual(self.shorts()[(finder.stamp(self.OLD), "h")], 12)


class FillBotsTest(RunCase):
    """fill_bots: the bot verdict of each channel whose latest snapshot has none (rows of before 2026-10-23, and of the
    channels no run checks again), read once from all its long videos; run() does it after fill_shorts."""
    OLD, NEW = NOW - timedelta(days=30), NOW - timedelta(days=2)

    @staticmethod
    def ucid(letter):
        return "UC" + letter * 22

    def store(self, at, letter, bot=None, subs=3000, views=None):
        with closing(sqlite3.connect(self.db)) as con, con:
            finder.prepare(con)
            con.execute("INSERT OR IGNORE INTO runs VALUES (?, 1)", (finder.stamp(at),))
            con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title, "
                        "top_published_at, source, white, videos, oldest_at, channel_views, bot) VALUES (?, ?, ?, ?, ?, 500, 'song', ?, "
                        "'поиск', NULL, 5, ?, ?, ?)",
                        (finder.stamp(at), self.ucid(letter), url(self.ucid(letter)), subs, finder.stamp(NOW - timedelta(days=1000)),
                         finder.stamp(NOW - timedelta(days=300)), finder.stamp(NOW - timedelta(days=300)), views, bot))

    def upload(self, letter, likes, views=1000, days=10, name=None):
        """Channel `letter` has one 2-hour music upload `days` old (`name` ids it; the default is the channel's own)."""
        vid = name or "v_" + letter
        self.fake.videos[vid] = video(vid, self.ucid(letter), "PT2H", views=views, likes=likes, published=ago(days))
        self.fake.playlists.setdefault(("UULF" + letter * 22, None), page([], ids=[]))["items"].append(
            {"contentDetails": {"videoId": vid, "videoPublishedAt": ago(days)}})

    def verdicts(self):
        return {(r["run_at"], r["channel_id"][2]): r["bot"] for r in self.query("SELECT run_at, channel_id, bot FROM snapshots")}

    def fill(self):
        with mock.patch.object(finder, "api", self.fake), Records() as logs, closing(sqlite3.connect(self.db)) as con:
            filled = finder.fill_bots(con, NOW)
        return filled, logs.lines

    def test_the_latest_snapshot_without_a_verdict_is_judged_and_the_others_are_left_alone(self):
        self.store(self.OLD, "a")
        self.store(self.NEW, "a")                              # a's latest: judged (20 % likes: bought)
        self.store(self.NEW, "b", bot="")                      # has its verdict: no call
        self.store(self.NEW, "c", bot="мёртвые подписчики")    # has one: no call
        self.store(self.NEW, "d")                              # clean
        self.store(self.OLD, "e")                              # no long videos at all: nothing to judge, so ""
        self.upload("a", likes=200)
        self.upload("d", likes=50)
        self.fake.playlists[("UULF" + "e" * 22, None)] = ("error", 404, "playlistNotFound")
        filled, logs = self.fill()
        old, new = finder.stamp(self.OLD), finder.stamp(self.NEW)
        self.assertEqual(self.verdicts(), {(old, "a"): None, (new, "a"): "купленные лайки", (new, "b"): "", (new, "c"): "мёртвые подписчики",
                                           (new, "d"): "", (old, "e"): ""})
        self.assertEqual(sorted(self.fake.playlists_requested()), ["UULF" + letter * 22 for letter in "ade"])
        self.assertEqual(sorted(self.fake.ids_requested("videos")), ["v_a", "v_d"])  # no videos call for a channel with none
        self.assertEqual(filled, 3)
        self.assertIn((logging.INFO, "Боты: проверено каналов 3 из 3, пойманы 1"), logs)
        self.assertEqual(self.fill()[0], 0)  # judged once
        self.assertEqual(len(self.fake.playlists_requested()), 3)

    def test_the_verdict_uses_the_subscribers_and_the_channel_views_of_the_snapshot(self):
        self.store(self.NEW, "h", subs=1000, views=900)
        self.store(self.NEW, "k", subs=999, views=900)         # under 1000 subscribers: no dead-subscribers rule
        for letter in "hk":
            for n in range(5):
                self.upload(letter, likes=None, views=150, days=8, name="v%s%d" % (letter, n))
        self.fill()
        self.assertEqual(self.verdicts(), {(finder.stamp(self.NEW), "h"): "мёртвые подписчики", (finder.stamp(self.NEW), "k"): ""})

    def test_all_the_long_videos_are_read_also_those_older_than_90_days(self):
        self.store(self.NEW, "h", subs=1000, views=900)
        for n in range(5):
            self.upload("h", likes=None, views=150, days=200, name="v%d" % n)
        self.fill()
        self.assertEqual(self.verdicts(), {(finder.stamp(self.NEW), "h"): "мёртвые подписчики"})

    def test_the_age_of_a_video_is_taken_at_now(self):
        self.store(self.NEW, "a")
        self.store(self.NEW, "b")
        self.upload("a", likes=200, views=1000, days=2.5)
        self.upload("b", likes=200, views=1000, days=3.5)
        self.fill()
        new = finder.stamp(self.NEW)
        self.assertEqual(self.verdicts(), {(new, "a"): "", (new, "b"): "купленные лайки"})

    def test_a_channel_it_cannot_judge_keeps_the_old_rule_and_is_never_cleared_by_it(self):
        """No playlist (404), 270 videos (too many to read), or no upload of 20 minutes: nothing to judge, so a channel with
        under MIN_VIEWS_PER_SUB views a subscriber, which the old rule hid, stays hidden."""
        for letter, views in (("a", 149_999), ("b", 150_000), ("c", None), ("d", 149_999), ("e", 149_999), ("f", 150_000)):
            self.store(self.NEW, letter, subs=3000, views=views)
        for letter in "ab":
            self.fake.playlists[("UULF" + letter * 22, None)] = ("error", 404, "playlistNotFound")
        self.fake.playlists[("UULF" + "c" * 22, None)] = {"items": []}
        self.upload("d", likes=None)
        self.fake.videos["v_d"]["contentDetails"]["duration"] = "PT10M"  # its only long-form upload is a ten-minute one
        self.fake.playlists[("UULF" + "e" * 22, None)] = page([ago(1)], ids=["x"], total=finder.MAX_VIDEOS)
        self.upload("f", likes=None)
        self.fake.videos["v_f"]["contentDetails"]["duration"] = "PT10M"
        self.store(self.NEW, "g", subs=3000, views=149_999)  # its only upload is exactly 20 minutes: judged by the rules
        self.upload("g", likes=None)
        self.fake.videos["v_g"]["contentDetails"]["duration"] = "PT20M"
        self.fill()
        new = finder.stamp(self.NEW)
        self.assertEqual(self.verdicts(), {(new, "a"): "мало просмотров на подписчика", (new, "b"): "", (new, "c"): "", (new, "g"): "",
                                           (new, "d"): "мало просмотров на подписчика", (new, "e"): "мало просмотров на подписчика",
                                           (new, "f"): ""})  # exactly 50 a subscriber stays; no count is no reason

    def test_a_refusal_stops_it_keeps_what_it_wrote_and_the_rest_waits_for_the_next_run(self):
        for letter in "abc":
            self.store(self.NEW, letter)
        self.upload("a", likes=200)
        self.fake.playlists[("UULF" + "b" * 22, None)] = ("error", 403, "quotaExceeded")
        filled, logs = self.fill()
        self.assertEqual(filled, 1)
        self.assertEqual(self.verdicts(), {(finder.stamp(self.NEW), "a"): "купленные лайки", (finder.stamp(self.NEW), "b"): None,
                                           (finder.stamp(self.NEW), "c"): None})
        self.assertEqual(len(self.fake.playlists_requested()), 2)  # c was not asked
        self.assertTrue(any(level == logging.WARNING and text.startswith("Боты: чтение остановлено") for level, text in logs))

    def test_one_failed_channel_is_skipped_and_the_others_are_judged(self):
        for letter in "abc":
            self.store(self.NEW, letter)
        self.upload("a", likes=50)
        self.upload("c", likes=50)
        self.fake.playlists[("UULF" + "b" * 22, None)] = ("error", 503, "backendError")
        filled, _ = self.fill()
        new = finder.stamp(self.NEW)
        self.assertEqual((filled, self.verdicts()), (2, {(new, "a"): "", (new, "b"): None, (new, "c"): ""}))

    def test_it_stops_after_so_many_failures_in_a_row_and_a_success_starts_the_count_again(self):
        for letter in "abcdefgh":
            self.store(self.NEW, letter)
        self.upload("c", likes=50)
        for letter in "abdefgh":  # c succeeds between: the streak is d..h
            self.fake.playlists[("UULF" + letter * 22, None)] = ("error", 503, "backendError")
        with mock.patch.object(finder, "CRAWL_ERRORS_IN_A_ROW", 4):
            filled, logs = self.fill()
        self.assertEqual(filled, 1)
        self.assertEqual(len(self.fake.playlists_requested()), 7)  # a, b, c, then d, e, f, g: the 4th in a row stops it; h waits
        self.assertTrue(any(text.startswith("Боты: чтение остановлено") for _, text in logs))

    def test_the_run_judges_after_the_shorts_and_before_the_crawl(self):
        order = []
        with mock.patch.object(finder, "fill_shorts", lambda con: order.append("shorts") or 0), \
                mock.patch.object(finder, "fill_bots", lambda con, now: order.append(("bots", now)) or 0), \
                mock.patch.object(finder, "CRAWL_DEPTH", 4), \
                mock.patch.object(finder, "crawl", lambda *args, **kwargs: order.append("crawl") or 0):
            self.run_finder(["a"], NOW)
        self.assertEqual(order, ["shorts", ("bots", NOW), "crawl"])

    def test_the_run_judges_a_stored_channel_no_run_checks_again_and_does_not_read_the_ones_it_just_checked(self):
        self.store(self.OLD, "h")  # old, its first long video 300 days ago: no recheck takes it
        self.upload("h", likes=200)
        self.fake.playlists[("UUSH" + "h" * 22, None)] = shorts_page(0)
        self.run_finder(["a"], NOW)
        self.assertEqual(self.verdicts()[(finder.stamp(self.OLD), "h")], "купленные лайки")
        self.assertEqual({cid: row["bot"] for cid, row in self.snapshots().items()}, {"C_new": "", "C_young": ""})
        self.assertEqual(self.fake.playlists_requested().count("UULF_new"), 1)  # judged by the run's own check, not read twice


class TaRunTest(RunCase):
    """The black list of TA in run(): its funnel column, the channels it flags and the phrases it keeps unsearched."""
    # India listed and C_new tagged en-IN: v_new is "ta", so 8 found = 0 + 1 + 1 + 1 + 5 and only C_old, C_many, C_young remain
    FLAGGED_ROW = {"run_at": finder.stamp(NOW), "keyword": "a", "found": 8, "blacklisted": 0, "ta": 1, "live_or_bad": 1,
                   "too_short": 1, "qualified": 5, "channels": 3, "anomalies": 1, "cut": 0}

    def test_a_qualified_video_of_a_channel_flagged_by_its_language_region_becomes_ta(self):
        self.fake.channels["C_new"]["snippet"]["defaultLanguage"] = "en-IN"
        stats = self.run_finder(["a"], NOW, ta=ta_list("страна: IN"))
        self.assertEqual(self.query("SELECT run_at, keyword, found, blacklisted, ta, live_or_bad, too_short, qualified, channels, anomalies, cut FROM funnel"), [self.FLAGGED_ROW])
        row = self.funnel()["a"]
        buckets = ("blacklisted", "ta", "live_or_bad", "too_short", "qualified")
        self.assertEqual(row["found"], sum(row[k] for k in buckets))  # the funnel adds up
        self.assertEqual(stats, {"keywords": 1, "skipped_keywords": 0, "videos": 8, "qualified": 5, "channels": 3,
                                 "anomalies": 1, "new": 1, "crawled": 0, "quota_hit": False, "stale": False,
                                 "table": True, "recent": False, "idle": False, "tabs": [1, 1, 0, 0], "banned": 0,
                                 "small": {"watched": 1, "rising": 0, "deep": 0}})
        self.assertEqual(set(self.snapshots()), {"C_young"})  # C_new is flagged: no snapshot
        self.assertEqual(set(self.fake.playlists_requested()), {"UULF_young", "UULF_old", "UULF_many"})  # not C_new's

    def test_a_channel_with_any_upload_that_hits_the_list_is_removed_even_when_the_found_video_does_not(self):
        self.fake.playlists[("UULF_young", None)] = page(["2026-09-01T00:00:00Z", "2026-09-02T00:00:00Z"],
                                                       ids=["v_young", "u_hi"])
        self.fake.videos["u_hi"] = video("u_hi", "C_young", "PT3M", title="90s Old Hindi Songs")  # short: still counts
        stats = self.run_finder(["a"], NOW, ta=ta_list("hindi"))
        self.assertEqual(set(self.snapshots()), {"C_new"})
        row = self.funnel()["a"]
        self.assertEqual([row[k] for k in ("found", "blacklisted", "ta", "live_or_bad", "too_short", "qualified",
                                           "channels", "anomalies")], [8, 0, 1, 1, 1, 5, 3, 1])  # v_young goes with it
        self.assertEqual((stats["qualified"], stats["channels"], stats["anomalies"]), (5, 3, 1))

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
        self.assertEqual((row["ta"], row["qualified"], row["channels"], row["anomalies"]), (0, 6, 4, 2))
        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})

    def test_a_video_flagged_on_its_own_takes_no_further_part(self):
        self.fake.videos["v_old"]["snippet"]["defaultLanguage"] = "hi"
        self.run_finder(["a"], NOW, ta=ta_list("язык: hi"))
        row = self.funnel()["a"]
        self.assertEqual((row["ta"], row["qualified"], row["channels"], row["anomalies"]), (1, 5, 3, 2))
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
        self.assertEqual([r[2] for r in self.sheet(LATER)[1:]], [url("C_young")])
        self.assertEqual(set(self.snapshots(NOW)), {"C_new", "C_young"})
        self.assertEqual(self.sheet(NOW), old_sheet)  # an earlier sheet keeps its history

    def test_a_ta_hit_on_one_video_removes_its_channel_and_its_other_videos_too(self):
        self.fake = FakeAPI(
            search={("t", None): search_page(["v_ta", "v_ok"])},
            videos={"v_ta": video("v_ta", "C_x", "PT2H", title="OPM Love Songs Nonstop"),
                    "v_ok": video("v_ok", "C_x", "PT2H", title="Love Songs 70s 80s 90s Nonstop")},
            channels={"C_x": channel("C_x", 3000, "UU_x")},  # no country: only the title of one video says where from
            playlists={("UULF_x", None): page(["2026-09-20T00:00:00Z"], ids=["v_ok"])})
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
                                           "channels", "anomalies")], [9, 0, 2, 1, 1, 5, 3, 1])  # v_young goes with it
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
            playlists={("UULF_x", None): page(["2026-09-20T00:00:00Z"], ids=["v_ok"])})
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
        self.assertEqual({key: self.funnel()["a"][key] for key in self.FLAGGED_ROW}, self.FLAGGED_ROW)


class RefreshTest(RunCase):
    """Every working run checks again the stored channels that are still young (or old with a recent first long
    video), so each run sheet is complete."""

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
        self.assertEqual(self.snapshots(NOW)["C_new"]["top_views"], 5000)
        # subscribers, age, long videos, views; the score divides by the root of the videos, so C_young leads now
        self.assertEqual([r[3:7] for r in self.sheet(LATER)[1:]], [[1800, 37, 1, 3600], [3100, 48, 2, 1500]])
        self.assertEqual([r[3:7] for r in self.sheet(NOW)[1:]], [[1800, 36, 1, 3600], [2500, 47, 2, 5000]])

    def test_a_stored_channel_old_by_creation_and_by_its_first_long_video_is_not_requested(self):
        self.run_finder(["a"], NOW)
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute("UPDATE snapshots SET first_video_at = '2026-07-01T00:00:00+00:00',"
                        " oldest_at = '2026-07-02T00:00:00+00:00' WHERE channel_id = 'C_new'")
        self.fake.calls.clear()
        stats = self.run_finder(["nothing"], NOW + timedelta(hours=21))  # 98 days after its creation
        # not C_new: too old to look at; C_small, kept by the first run as a small channel, is measured again
        self.assertEqual(self.fake.ids_requested("channels"), ["C_young", "C_small"])
        self.assertEqual((stats["channels"], stats["anomalies"]), (1, 1))
        self.assertEqual(set(self.snapshots(NOW + timedelta(hours=21))), {"C_young"})

    def test_a_null_upload_id_of_a_stored_channel_does_not_fail_every_later_run(self):
        self.run_finder(["a"], NOW)
        self.fake.playlists[("UULF_new", None)]["items"].append(
            {"contentDetails": {"videoId": None, "videoPublishedAt": "2026-09-25T00:00:00Z"}})
        self.fake.search[("e", None)] = search_page(["v_young"])  # C_new is only re-checked
        stats = self.run_finder(["e"], LATER)
        self.assertEqual((stats["channels"], stats["anomalies"]), (2, 2))
        self.assertEqual(self.snapshots(LATER)["C_new"]["top_views"], 5000)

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


class CursorWorkbookContractTest(unittest.TestCase):
    def test_phrase_sheet_has_31_cells_first_seen_dates_and_the_newest_active_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            db = folder / "finder.db"
            oldest, older, latest = NOW - timedelta(days=3), NOW - timedelta(days=2), NOW
            with closing(sqlite3.connect(db)) as con, con:
                finder.prepare(con)
                columns = {row[1] for row in con.execute("PRAGMA table_info(funnel)")}
                con.execute("INSERT INTO funnel (run_at, keyword, found, blacklisted, ta, live_or_bad, too_short, "
                             "qualified, channels, anomalies, cut) VALUES (?, ?, 0, 0, 0, 0, 0, 0, 0, 0, 0)",
                             (finder.stamp(oldest), "x"))

                def add_visit(at, keyword):
                    start = finder.stamp(at)
                    values = {
                        "run_at": start, "keyword": keyword, "found": 0, "blacklisted": 0, "ta": 0,
                        "live_or_bad": 0, "too_short": 0, "qualified": 0, "channels": 0, "anomalies": 0,
                        "cut": 0, "searches": 1, "window_from": start,
                        "window_to": finder.stamp(at + timedelta(days=1)), "probe": 0, "exhausted": 1,
                        "let_go": 0.0, "on_topic": 0, "views_n": 0, "views_sum": 0, "ratio_n": 0,
                        "ratio_sum": 0.0, "new_anomalies": 0.0, "crawl_anomalies": 0.0, "core": 0,
                        "core_anomalies": 0, "core_fresh": 0, "arch": 0, "arch_luck": None,
                        "head_found": 0, "head_new": 0, "deep_new": 0,
                    }
                    row = {key: value for key, value in values.items() if key in columns}
                    names = list(row)
                    con.execute("INSERT INTO funnel (%s) VALUES (%s)" % (
                        ", ".join(names), ", ".join("?" for _ in names)), tuple(row.values()))

                add_visit(older, "x")
                add_visit(older, "quiet")
                add_visit(latest, "x")
                add_visit(latest, "y")
            with mock.patch.object(finder, "write_xlsx") as write_xlsx:
                self.assertTrue(finder.write_table(folder))
                write_xlsx.assert_called_once()
                sheets = write_xlsx.call_args.args[1]

        name, widths, rows = sheets[0]

        self.assertEqual(name, "Фразы")
        self.assertEqual(len(finder.PHRASE_HEAD), 31)
        self.assertEqual(widths, finder.PHRASE_WIDTHS)
        self.assertTrue(all(len(row) == 31 for row in rows))
        newest = {row[1]: row for row in rows[1:] if row[0] == finder.label(finder.stamp(latest))}
        self.assertEqual(set(newest), {"quiet", "x", "y"})
        self.assertEqual(newest["x"][2], finder.label(finder.stamp(oldest))[:10])
        self.assertEqual(newest["quiet"][2], finder.label(finder.stamp(older))[:10])
        self.assertEqual(newest["y"][2], finder.label(finder.stamp(latest))[:10])
        self.assertEqual(newest["x"][3], 2)  # the pre-cursor row sets the first date, but not cursor totals
        self.assertEqual(newest["quiet"][3], 1)

    def test_write_table_uses_phrase_sheet_of(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with closing(sqlite3.connect(folder / "finder.db")) as con, con:
                finder.prepare(con)
            phrase_sheet = ("Фразы", [10], [["delegated"]])
            with mock.patch.object(finder, "phrase_sheet_of", return_value=phrase_sheet) as phrase_sheet_of:
                self.assertTrue(finder.write_table(folder))
            phrase_sheet_of.assert_called_once()
            self.assertEqual(read_xlsx(folder / finder.TABLE)[0][1], [["delegated"]])


class AddedDateWorkbookTest(unittest.TestCase):
    @staticmethod
    def add_snapshot(con, at, channel_id):
        run_at = finder.stamp(at)
        con.execute("INSERT OR IGNORE INTO runs (run_at, complete) VALUES (?, 1)", (run_at,))
        first_video = finder.stamp(at - timedelta(days=10))
        values = {
            "run_at": run_at, "channel_id": channel_id, "url": url(channel_id), "subs": 2500,
            "first_video_at": first_video, "top_views": 1000, "top_title": "song",
            "top_published_at": first_video, "source": finder.FROM_SEARCH, "white": None,
            "videos": 1, "oldest_at": first_video,
        }
        columns = {row[1] for row in con.execute("PRAGMA table_info(snapshots)")}
        row = {key: value for key, value in values.items() if key in columns}
        names = list(row)
        con.execute("INSERT INTO snapshots (%s) VALUES (%s)" % (
            ", ".join(names), ", ".join("?" for _ in names)), tuple(row.values()))

    def test_three_runs_keep_each_channels_first_local_date_on_tabs_and_run_sheets(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            instants = [NOW + timedelta(days=day) for day in range(3)]
            with closing(sqlite3.connect(folder / "finder.db")) as con, con:
                finder.prepare(con)
                for at in instants:
                    self.add_snapshot(con, at, "C_repeat")
                self.add_snapshot(con, instants[-1], "C_new")

            self.assertTrue(finder.write_table(folder))
            book = dict(read_xlsx(folder / finder.TABLE))
            for tab_name in TAB_NAMES:
                rows = book[tab_name]
                self.assertEqual(rows[0], finder.ANOMALY_HEAD)
                # the empty last cells («Найден фразами», the two of views and likes) are not written
                self.assertTrue(all(len(finder.ANOMALY_HEAD) - 3 <= len(row) <= len(finder.ANOMALY_HEAD) for row in rows))
                for row in map(core, rows[1:]):
                    expected_at = instants[0] if row[2] == url("C_repeat") else instants[-1]
                    self.assertEqual(row[11], finder.label(finder.stamp(expected_at))[:10], tab_name)

            for at in instants:
                sheet = book[finder.label(finder.stamp(at))]
                self.assertEqual(sheet[0], [*finder.ANOMALY_HEAD, "Вкладки"])
                by_url = {row[2]: row for row in map(core, sheet[1:])}
                self.assertEqual(by_url[url("C_repeat")][11], finder.label(finder.stamp(instants[0]))[:10])
                if at == instants[-1]:
                    self.assertEqual(by_url[url("C_new")][11], finder.label(finder.stamp(instants[-1]))[:10])

    def test_a_pre_v4_snapshot_still_gets_its_added_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            at = NOW - timedelta(days=5)
            run_at, first_video = finder.stamp(at), finder.stamp(at - timedelta(days=10))
            with closing(sqlite3.connect(folder / "finder.db")) as con, con:
                con.execute("CREATE TABLE runs (run_at TEXT PRIMARY KEY, complete INTEGER NOT NULL)")
                con.execute("INSERT INTO runs VALUES (?, 1)", (run_at,))
                con.execute("""CREATE TABLE snapshots (
                    run_at TEXT NOT NULL, channel_id TEXT NOT NULL, url TEXT NOT NULL, subs INTEGER NOT NULL,
                    first_video_at TEXT NOT NULL, top_views INTEGER, top_title TEXT, top_published_at TEXT,
                    source TEXT, white TEXT, PRIMARY KEY (run_at, channel_id))""")
                con.execute("INSERT INTO snapshots VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (run_at, "C_old", url("C_old"), 2500, first_video, 1000, "song", first_video,
                             finder.FROM_SEARCH, None))

            self.assertTrue(finder.write_table(folder))
            rows = dict(read_xlsx(folder / finder.TABLE))[finder.label(run_at)]
            self.assertEqual(rows[0], [*finder.ANOMALY_HEAD, "Вкладки"])
            self.assertEqual(core(rows[1])[11], finder.label(run_at)[:10])


class WorkbookTest(RunCase):
    def test_sheets_put_suggestions_after_phrases_then_tabs_and_open_on_the_first_tab(self):
        self.run_finder(["a"], NOW)
        self.run_finder(["a"], LATER)
        book = self.book()
        self.assertEqual([name for name, _ in book],
                         ["Фразы", "Подсказки", ALL_NAME, *TAB_NAMES, SMALL_NAME, finder.label(finder.stamp(LATER)), finder.label(finder.stamp(NOW)), BOTS_NAME, "Справка"])
        self.assertEqual([rows[0] for _, rows in book],
                         [PHRASE_HEADER, SUGGEST_HEADER, *[with_heat(ANOMALY_HEADER)] * 5, finder.SMALL_HEAD, with_heat(RUN_HEADER), with_heat(RUN_HEADER), finder.BOTS_HEAD, finder.HELP_HEAD])
        active, widths = layout(self.folder / finder.TABLE)
        self.assertEqual(active, "2")  # «Все каналы»
        heat_widths = lambda widths: with_heat(widths, HEAT_WIDTHS)
        self.assertEqual(widths, [PHRASE_WIDTHS, SUGGEST_WIDTHS, *[heat_widths(ANOMALY_WIDTHS)] * 5, finder.SMALL_WIDTHS, heat_widths(RUN_WIDTHS), heat_widths(RUN_WIDTHS), finder.BOTS_WIDTHS, finder.HELP_WIDTHS])

    def test_a_workbook_without_any_run_opens_on_the_phrases(self):
        with closing(sqlite3.connect(self.db)) as con:
            con.executescript(finder.SCHEMA)
        self.assertTrue(finder.write_table(self.folder))
        self.assertEqual(self.book(), [("Фразы", [PHRASE_HEADER]), ("Подсказки", [SUGGEST_HEADER]), ("Справка", finder.help_sheet()[2])])
        self.assertEqual(layout(self.folder / finder.TABLE)[0], "0")

    def test_a_run_sheet_has_the_exact_values_and_the_link_is_a_hyperlink(self):
        self.run_finder(["a"], NOW)
        # both have twice as many top views as subscribers: no star, and a column built on the subscribers would show
        young = [50, None, url("C_young"), 1800, 36, 1, 3600, "v_young", "2026-09-25", None, "поиск", finder.label(finder.stamp(NOW))[:10],
                 "a (0.27 видео в сутки, архианомалия)", None, None, 12.4]  # 1800 / 36 / sqrt(1); 3600 views / 291 hours = 12.37 VPH
        new = [37.6, None, "https://www.youtube.com/@newlofi", 2500, 47, 2, 5000, 'Rain, "Lofi" & Chill', "2026-09-30",
               None, "поиск", finder.label(finder.stamp(NOW))[:10],
               "a (0.27 видео в сутки, архианомалия)", 18573.7, 9, 29.2]  # 2500 / 47 / sqrt(2) = 37.61: the two long videos count;
        # 1234560 views / 47 / sqrt(2) = 18573.7 (no bot rule hits); 45 likes on 5000 views = 9 in a thousand; 5000 views / 171 hours = 29.24 VPH
        self.assertEqual(self.sheet(NOW), [RUN_HEADER, [*young, "1, 2"], [*new, "1, 2"]])
        for number, rows in ((1, [young, new]), (2, [young, new]), (3, []), (4, [])):  # both are young: tabs 1 and 2
            self.assertEqual([padded(r, 16) for r in self.tab(number)], [ANOMALY_HEADER, *rows], number)
        self.assertEqual([padded(r, 16) for r in self.everything()], [ANOMALY_HEADER, young, new])  # every channel found
        with zipfile.ZipFile(self.folder / finder.TABLE) as z:
            sheet = ET.fromstring(z.read("xl/worksheets/sheet9.xml"))  # the phrases, suggestions, «Все каналы», four tabs, «До монеты», then the run
        link = sheet.find(".//m:c[@r='%s3']" % chr(65 + URL), NS)  # the url comes after the columns of Heat
        self.assertEqual(link.find("m:f", NS).text, 'HYPERLINK("https://www.youtube.com/@newlofi")')

    def test_rows_are_sorted_by_score_not_by_subscribers(self):
        # found in the opposite of their final order; subscribers alone would put P first
        self.fake = young_channels(("P", 3000, 10, 60), ("R", 1500, 10, 8), ("Q", 2000, 10, 10))
        self.run_finder(["t"], NOW)
        rows = self.sheet(NOW)[1:]
        self.assertEqual([r[2] for r in rows], [url("C_Q"), url("C_R"), url("C_P")])
        self.assertEqual([r[0] for r in rows], [200, 187.5, 50])

    def test_equal_scores_rank_by_subscribers(self):
        self.fake = young_channels(("Small", 1000, 1, 10), ("Big", 2000, 4, 20))  # both score exactly 100
        self.run_finder(["t"], NOW)
        rows = self.sheet(NOW)[1:]
        self.assertEqual([(r[0], r[2]) for r in rows], [(100, url("C_Big")), (100, url("C_Small"))])

    def test_the_score_is_sorted_by_its_exact_value_and_shown_with_one_decimal(self):
        self.fake = young_channels(("Exact", 5000, 10, 50), ("Higher", 3001, 10, 30), ("Third", 1000, 10, 3))
        self.run_finder(["t"], NOW)
        rows = self.sheet(NOW)[1:]
        # 333.33, 100.033, 100.0: the last two both show 100.0, but the exact order stands (more subscribers do not win)
        self.assertEqual([(r[0], r[2]) for r in rows],
                         [(333.3, url("C_Third")), (100, url("C_Higher")), (100, url("C_Exact"))])

    def test_a_young_channels_age_counts_from_its_creation_an_old_ones_from_its_first_long_video(self):
        self.fake = young_channels(("Fresh", 3000, 2, 30), ("Bought", 9000, 2, 30))  # one upload each, 30 days old
        self.fake.channels["C_Bought"]["snippet"]["publishedAt"] = ago(400)  # an old channel with new uploads only
        self.fake.channels["C_Fresh"]["snippet"]["publishedAt"] = ago(60)  # its upload is 30 days old: not its age
        stats = self.run_finder(["t"], NOW)
        self.assertEqual((stats["channels"], stats["anomalies"], stats["tabs"]), (2, 2, [1, 1, 1, 1]))
        fresh = [50, None, url("C_Fresh"), 3000, 60, 1]  # 3000 subscribers / 60 days since it was created
        bought = [300, None, url("C_Bought"), 9000, 30, 1]  # 9000 / 30 days since its first long video
        self.assertEqual([r[:6] for r in self.sheet(NOW)[1:]], [bought, fresh])
        self.assertEqual([r[16] for r in self.sheet(NOW)[1:]], ["3, 4", "1, 2"])  # young and old never mix
        self.assertEqual([[r[:6] for r in self.tab(n)[1:]] for n in (1, 2, 3, 4)], [[fresh], [fresh], [bought], [bought]])

    def test_a_channel_under_a_day_old_is_one_day_old_and_scores_its_subscribers(self):
        self.fake = young_channels(("Hours", 1400, 2, 5 / 24))  # created 5 hours ago
        self.run_finder(["t"], NOW)
        self.assertEqual(self.sheet(NOW)[1][:5], [1400, None, url("C_Hours"), 1400, 1])

    def test_a_creation_after_the_run_because_the_clock_runs_behind_is_one_day_old(self):
        self.fake = young_channels(("Ahead", 1400, 2, -2 / 24))  # created 2 hours after `now`
        self.run_finder(["t"], NOW)
        self.assertEqual(self.sheet(NOW)[1][:5], [1400, None, url("C_Ahead"), 1400, 1])

    def test_a_title_that_looks_like_a_formula_stays_text(self):
        self.fake.videos["v_new"]["snippet"]["title"] = '=HYPERLINK("x")'
        self.fake.videos["v_young"]["snippet"]["title"] = "@evil"
        self.fake.search[("-lofi", None)] = search_page(["v_new", "v_young"])
        self.run_finder(["-lofi"], NOW)
        self.assertEqual([r[7] for r in self.sheet(NOW)[1:]], ["@evil", '=HYPERLINK("x")'])  # C_young scores higher
        self.assertEqual(self.phrases()[1][1], "-lofi")
        with zipfile.ZipFile(self.folder / finder.TABLE) as z:
            for number in range(3, 10):  # «Все каналы», the four tabs, «До монеты» and the run
                self.assertNotIn(b"<f>=", z.read("xl/worksheets/sheet%d.xml" % number))

    def test_only_the_newest_runs_get_a_sheet_but_the_phrases_keep_every_run(self):
        later2 = NOW + timedelta(days=14)
        with mock.patch.object(finder, "MAX_RUN_SHEETS", 2):
            for now in (NOW, (NOW + timedelta(days=7)), later2):
                self.run_finder(["a"], now)
        book = self.book()
        self.assertEqual([name for name, _ in book],
                         ["Фразы", "Подсказки", ALL_NAME, *TAB_NAMES, SMALL_NAME, finder.label(finder.stamp(later2)), finder.label(finder.stamp((NOW + timedelta(days=7)))), BOTS_NAME, "Справка"])
        self.assertEqual(len(book[0][1]), 1 + 3)  # the header and one phrase row per run
        self.assertEqual(len(self.query("SELECT * FROM runs")), 3)  # the database keeps all of them

    def test_two_runs_with_the_same_label_give_one_sheet_the_newer(self):
        self.fake.search[("a", None)] = search_page(["v_new", "v_young"])  # one page: "a" is read to the end in the first pass
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a", "b"], NOW)  # "b" hits the spent quota: an incomplete run, so another may follow
        self.fake.channels["C_new"] = channel("C_new", 2600, "UU_new", video_count=12, custom_url="@newlofi")
        self.fake.videos["v_new"]["statistics"]["viewCount"] = "2600"  # as many views as subscribers: no "*"
        half_a_minute = NOW + timedelta(seconds=30)
        self.run_finder(["a"], half_a_minute)
        book = self.book()
        self.assertEqual([name for name, _ in book], ["Фразы", "Подсказки", ALL_NAME, *TAB_NAMES, SMALL_NAME, finder.label(finder.stamp(NOW)), BOTS_NAME, "Справка"])
        self.assertEqual({r[URL]: r[URL + 1] for r in book[8][1][1:]}["https://www.youtube.com/@newlofi"], 2600)  # the newer run's
        self.assertEqual({r[URL]: r[URL + 1] for r in book[2][1][1:]}["https://www.youtube.com/@newlofi"], 2600)  # and that of «Все каналы»
        self.assertEqual({r[URL]: r[URL + 1] for r in book[3][1][1:]}["https://www.youtube.com/@newlofi"], 2600)  # and its tab's
        self.assertEqual(len(book[0][1]), 1 + 1)  # both runs are in the phrases

    def test_phrase_rows_show_latest_visits_active_phrases_and_cut_history(self):
        self.fake.search[("d", None)] = search_page(["v_new", "v_old"], "d2")
        self.fake.search[("d", "d2")] = ("error", 429, "rateLimitExceeded")  # the second page fails
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a", "d"], NOW)
        self.run_finder(["a"], (NOW + timedelta(days=7)))
        now_label, later_label = finder.label(finder.stamp(NOW)), finder.label(finder.stamp((NOW + timedelta(days=7))))
        self.assertEqual([self.phrases()[0], *[r[:2] + r[9:18] for r in self.phrases()[1:]]], [PHRASE_HEADER,
                                          [later_label, "a", 8, 0, 0, 1, 1, 6, 4, 2, None],
                                          [later_label, "d", *[None] * 9],
                                      [now_label, "a", 8, 0, 0, 1, 1, 6, 4, 2, None],
                                          [now_label, "d", 2, 0, 0, 0, 0, 2, 2, 1, "да"]])

    def test_a_phrase_row_has_the_ta_count_right_after_the_keyword_black_list(self):
        self.fake.videos["v_old"]["snippet"]["title"] = "Rain Sounds"  # the keyword list
        self.fake.videos["v_small"]["snippet"]["defaultLanguage"] = "hi"  # TA by itself
        self.fake.channels["C_new"]["snippet"]["defaultLanguage"] = "en-IN"  # TA through its channel
        self.run_finder(["a"], NOW, blacklist=["sounds"], ta=ta_list("страна: IN", "язык: hi"))
        # of 8 found: 1 keyword list, 2 TA, 1 live, 1 short, 3 qualified (of them C_young and C_many are candidates)
        row = [finder.label(finder.stamp(NOW)), "a", 8, 1, 2, 1, 1, 3, 2, 1, None]
        self.assertEqual([self.phrases()[0], *[r[:2] + r[9:18] for r in self.phrases()[1:]]], [PHRASE_HEADER, row])
        self.assertEqual(layout(self.folder / finder.TABLE)[1][0], PHRASE_WIDTHS)


class FeaturedChannelsTest(unittest.TestCase):
    def featured(self, response, channel="C_me"):
        with mock.patch.object(finder, "api", return_value=response) as fake:
            ids = finder.featured_channels(channel)
        fake.assert_called_once_with("channelSections", part="contentDetails", channelId=channel)
        return ids

    def test_the_ids_of_every_section_in_order_each_once_and_never_the_channel_itself(self):
        response = {"items": [{"contentDetails": {"channels": ["A", "B", "C_me"]}},
                              {"contentDetails": {"playlists": ["P1"]}},  # a section of playlists: no channels
                              {"contentDetails": {"channels": ["B", "D"]}}]}
        self.assertEqual(self.featured(response), ["A", "B", "D"])

    def test_nothing_featured_gives_an_empty_list(self):
        for response in ({"items": []}, {}, {"items": [{"contentDetails": {}}]}):
            self.assertEqual(self.featured(response), [])

    def test_malformed_items_are_skipped_and_the_rest_still_count(self):
        response = {"items": [{}, "junk", {"contentDetails": None}, {"contentDetails": {"channels": None}},
                              {"contentDetails": {"channels": 5}}, {"contentDetails": {"channels": [None, "", "A"]}}]}
        with self.assertNoLogs("finder", level="INFO"):
            self.assertEqual(self.featured(response), ["A"])

    def test_a_channel_that_is_not_found_features_nobody_and_other_errors_propagate(self):
        with mock.patch.object(finder, "api", FakeAPI(sections={"C_me": ("error", 404, "channelNotFound")})):
            self.assertEqual(finder.featured_channels("C_me"), [])
        with mock.patch.object(finder, "api", FakeAPI(sections={"C_me": ("error", 503, "backendError")})), \
                self.assertRaises(urllib.error.HTTPError):
            finder.featured_channels("C_me")


LIFESTYLE = "https://en.wikipedia.org/wiki/Lifestyle_(sociology)"
CRAWL_DONE = "Обход закончен: открыто каналов %d, аномалий %d, пропущено из-за ошибок %d, остановка: %s"
QUEUE_EMPTY = "в очереди ничего не осталось"
UNITS_GONE = "единицы за сутки кончились (%s)"  # the crawl's normal end: a 403 quotaExceeded
CRAWL_PROGRESS = "Обход: открыто каналов %d, в очереди %d, аномалий %d, потрачено единиц %d"


class ChannelKeyTest(unittest.TestCase):
    ID = "UCabcdefghijklmnopqrstuv"
    ODD_ID = "UC" + "aB3_-" * 4 + "xy"  # underscores and hyphens belong to an id

    def test_every_way_to_write_a_handle_gives_the_same_casefolded_key(self):
        for entry in ("https://www.youtube.com/@GagaTimerHymes", "http://youtube.com/@gagatimerhymes",
                      "www.youtube.com/@GAGATIMERHYMES", "m.youtube.com/@gagatimerhymes", "youtube.com/@gagatimerhymes",
                      "https://m.youtube.com/@gagatimerhymes/videos", "https://www.youtube.com/@gagatimerhymes/",
                      "https://www.youtube.com/@gagatimerhymes?si=x4#top", "https://www.youtube.com/%40GagaTimerHymes",
                      "HTTPS://WWW.YOUTUBE.COM/@gagatimerhymes", "@GagaTimerHymes", "%40gagatimerhymes",
                      "  @gagatimerhymes \n"):
            self.assertEqual(finder.channel_key(entry), "@gagatimerhymes", entry)

    def test_a_handle_may_have_dots_hyphens_underscores_and_letters_of_other_scripts(self):
        self.assertEqual(finder.channel_key("@Old.Songs-1_x"), "@old.songs-1_x")
        self.assertEqual(finder.channel_key("https://www.youtube.com/@Дождь"), "@дождь")
        self.assertEqual(finder.channel_key("https://www.youtube.com/@%D0%94%D0%BE%D0%B6%D0%B4%D1%8C"), "@дождь")

    def test_a_channel_id_is_kept_as_it_is_in_a_url_or_bare(self):
        for cid in (self.ID, self.ODD_ID):
            for entry in (cid, " %s " % cid, "https://www.youtube.com/channel/" + cid, "youtube.com/channel/%s/videos" % cid,
                          "https://m.youtube.com/channel/%s?x=1" % cid, "www.youtube.com/channel/%s/" % cid):
                self.assertEqual(finder.channel_key(entry), cid, entry)

    def test_anything_else_is_not_a_channel(self):
        for entry in ("", "   ", "# a note", "gagatimerhymes", "@", "@@x", "@two words", "@x/videos",
                      "https://example.com/@x", "https://youtube.com.evil.com/@x", "https://evilyoutube.com/@x",
                      "https://music.youtube.com/@x", "https://www.youtube.com/", "https://www.youtube.com/watch?v=abc",
                      "https://www.youtube.com/c/Name", "https://www.youtube.com/user/Name",
                      "https://www.youtube.com/channel/UCshort", "https://www.youtube.com/channel/" + self.ID + "w",
                      "https://www.youtube.com/" + self.ID, "channel/" + self.ID, "UCshort", self.ID + "w",
                      self.ID.lower(), "UC" + "a" * 21):  # 21 characters after the UC
            self.assertIsNone(finder.channel_key(entry), entry)


class ResolveChannelsTest(unittest.TestCase):
    ID = ChannelKeyTest.ID

    def resolve(self, entries, fake=None):
        fake = fake or FakeAPI()
        with mock.patch.object(finder, "api", fake), Records() as logs:
            ids = finder.resolve_channels(entries)
        return ids, fake, logs.lines

    def test_an_id_is_taken_as_it_is_and_costs_no_call(self):
        ids, fake, lines = self.resolve([self.ID, "https://www.youtube.com/channel/" + self.ID, ChannelKeyTest.ODD_ID])
        self.assertEqual(ids, {self.ID, ChannelKeyTest.ODD_ID})
        self.assertEqual((fake.calls, lines), ([], []))

    def test_no_entry_or_only_entries_that_are_no_channel_make_no_call_and_no_noise(self):
        for entries in ([], ["gagatimerhymes", "# a note", "https://www.youtube.com/watch?v=x"]):
            ids, fake, lines = self.resolve(entries)
            self.assertEqual((ids, fake.calls, lines), (set(), [], []), entries)  # load_lists has named them already

    def test_each_handle_is_looked_up_once_however_it_is_written(self):
        fake = FakeAPI(handles={"@gaga": "UC_gaga"})
        ids, fake, lines = self.resolve(["https://www.youtube.com/@Gaga", "@GAGA", "youtube.com/@gaga/videos", self.ID], fake)
        self.assertEqual(ids, {"UC_gaga", self.ID})
        self.assertEqual(fake.calls, [("channels", {"part": "id", "forHandle": "@gaga"})])  # one unit
        self.assertEqual(lines, [])

    def test_a_handle_that_no_channel_has_is_a_warning_and_the_others_are_still_looked_up(self):
        fake = FakeAPI(handles={"@here": "UC_here"})
        ids, fake, lines = self.resolve(["@nobody", "@here"], fake)
        self.assertEqual(ids, {"UC_here"})
        self.assertEqual(lines, [(logging.WARNING, "Канал из чёрного списка каналов не найден: @nobody")])

    def test_an_empty_or_malformed_answer_means_not_found(self):
        for answer in ({}, {"items": []}, {"items": None}, {"items": [{}]}, {"items": [None]}, {"items": "x"}):
            with self.subTest(answer=answer), mock.patch.object(finder, "api", lambda endpoint, **params: answer), \
                    Records() as logs:
                self.assertEqual(finder.resolve_channels(["@gaga"]), set())
            self.assertEqual(logs.lines, [(logging.WARNING, "Канал из чёрного списка каналов не найден: @gaga")])

    def test_a_network_error_skips_that_entry_with_a_warning_naming_the_reason(self):
        fake = FakeAPI(handles={"@down": ("error", 500, "backendError"), "@up": "UC_up"})
        ids, fake, lines = self.resolve(["@down", "@up"], fake)
        self.assertEqual(ids, {"UC_up"})
        self.assertEqual(fake.handles_requested(), ["@down", "@up"])
        self.assertEqual(lines, [(logging.WARNING, "Канал из чёрного списка каналов не проверен: @down (backendError); "
                                                   "в этом запуске он не исключён")])
        with mock.patch.object(finder, "api", side_effect=TimeoutError("timed out")), Records() as logs:
            self.assertEqual(finder.resolve_channels(["@slow"]), set())
        self.assertEqual(logs.lines, [(logging.WARNING, "Канал из чёрного списка каналов не проверен: @slow (TimeoutError); "
                                                        "в этом запуске он не исключён")])


class CrawlCreditTest(unittest.TestCase):
    def test_new_crawl_anomaly_credits_each_origin_phrase_equally(self):
        finder.CALLS.clear()
        self.addCleanup(finder.CALLS.clear)
        fake = FakeAPI(
            channels={"C_kid": channel("C_kid", 3000, "UU_kid")},
            videos={"u_kid": video("u_kid", "C_kid", "PT2H", views=500)},
            playlists={("UULF_kid", None): page([ago(10)], ids=["u_kid"])},
            sections={"C_seed": ["C_kid"]})
        credit = finder.Counter()
        with closing(sqlite3.connect(":memory:")) as con:
            finder.prepare(con)
            with mock.patch.object(finder, "api", fake):
                try:
                    saved = finder.crawl(con, [("C_seed", url("C_seed"), 0, True, ("x", "y"))], set(), [],
                                         finder.NO_TA, [], NOW - timedelta(days=90), finder.stamp(NOW), credit)
                except (TypeError, ValueError):
                    saved = None
        self.assertEqual(saved, 1)
        self.assertEqual(credit, {"x": 0.5, "y": 0.5})

    def test_a_previously_stored_crawl_anomaly_is_checked_but_gets_no_new_credit(self):
        finder.CALLS.clear()
        self.addCleanup(finder.CALLS.clear)
        fake = FakeAPI(
            channels={"C_old": channel("C_old", 3000, "UU_old"), "C_new": channel("C_new", 3000, "UU_new")},
            videos={"u_old": video("u_old", "C_old", "PT2H", views=500),
                    "u_new": video("u_new", "C_new", "PT2H", views=500)},
            playlists={("UULF_old", None): page([ago(10)], ids=["u_old"]),
                       ("UULF_new", None): page([ago(10)], ids=["u_new"])},
            sections={"C_seed": ["C_old", "C_new"]})
        credit = finder.Counter()
        previous = finder.stamp(NOW - timedelta(days=5))
        with closing(sqlite3.connect(":memory:")) as con:
            finder.prepare(con)
            con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title, "
                         "top_published_at, source, white, videos, oldest_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (previous, "C_old", url("C_old"), 3000, ago(10), 500, "song", ago(10), "поиск", None, 1, ago(10)))
            with mock.patch.object(finder, "api", fake):
                saved = finder.crawl(con, [("C_seed", url("C_seed"), 0, True, ("x", "y"))], set(), [],
                                     finder.NO_TA, [], NOW - timedelta(days=90), finder.stamp(NOW), credit)

        self.assertEqual(saved, 2)
        self.assertEqual(credit, {"x": 0.5, "y": 0.5})
        self.assertCountEqual(fake.sections_requested(), ["C_seed", "C_old", "C_new"])


class PlaylistCrawlTest(unittest.TestCase):
    """A channel whose featured links bring nothing new is walked through its playlists: the owners of their videos are
    checked like featured channels. What was read, and when, is remembered: it is read again after REVISIT_DAYS."""

    def setUp(self):
        finder.CALLS.clear()
        self.addCleanup(finder.CALLS.clear)
        self.fake = FakeAPI(channels={"C_kid": channel("C_kid", 3000, "UU_kid")},
                            videos={"u_kid": video("u_kid", "C_kid", "PT2H", views=500)},
                            playlists={("UULF_kid", None): page([ago(10)], ids=["u_kid"])},
                            owned={"C_seed": {"PL_mix": ["C_kid", "C_seed"]}})
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        finder.prepare(con)
        self.con = con

    def counted(self, endpoint, **params):
        answer = self.fake(endpoint, **params)
        finder.CALLS[endpoint] += 1  # the crawl's budget reads it, as api() fills it
        return answer

    def crawl(self, when):
        self.fake.calls.clear()
        finder.CALLS.clear()
        with mock.patch.object(finder, "api", self.counted):
            return finder.crawl(self.con, [("C_seed", url("C_seed"), 0, True, ("x",))], set(), [], finder.NO_TA, [],
                                when - timedelta(days=90), finder.stamp(when))

    def read(self, endpoint):
        return [p["channelId"] for ep, p in self.fake.calls if ep == endpoint]

    def test_no_new_featured_links_reads_the_playlists_and_remembers_it(self):
        self.assertEqual(self.crawl(NOW), 1)
        self.assertEqual(self.con.execute("SELECT source FROM snapshots WHERE channel_id = 'C_kid'").fetchone()[0],
                         url("C_seed"))
        self.assertEqual(self.read("channelSections"), ["C_seed", "C_kid"])
        self.assertEqual(self.read("playlists"), ["C_seed", "C_kid"])
        self.assertEqual(self.con.execute("SELECT links_at, playlists_at FROM crawled WHERE channel_id = 'C_seed'")
                         .fetchone(), (finder.stamp(NOW), finder.stamp(NOW)))

        self.assertEqual(self.crawl(NOW + timedelta(days=1)), 0)  # all read a day ago: not a single call
        self.assertEqual(self.fake.calls, [])

        later = NOW + timedelta(days=finder.REVISIT_DAYS + 1)
        self.crawl(later)  # due again; the kid comes back from the table, not from the seed's links
        self.assertCountEqual(self.read("channelSections"), ["C_seed", "C_kid"])
        self.assertCountEqual(self.read("playlists"), ["C_seed", "C_kid"])
        self.assertEqual(self.fake.ids_requested("channels"), [])  # the kid is known: not checked again as new

    def test_new_featured_links_leave_the_playlists_for_later(self):
        self.fake.sections["C_seed"] = ["C_kid"]
        self.crawl(NOW)
        self.assertNotIn("C_seed", self.read("playlists"))
        self.assertEqual(self.con.execute("SELECT links_at, playlists_at FROM crawled WHERE channel_id = 'C_seed'")
                         .fetchone(), (finder.stamp(NOW), None))
        self.crawl(NOW + timedelta(days=1))  # links fresh, playlists never read: now the playlists
        self.assertEqual(self.read("channelSections"), [])
        self.assertEqual(self.read("playlists"), ["C_seed"])

    def test_an_unreached_channel_waits_in_the_table_for_the_next_run(self):
        self.fake.sections["C_seed"] = ["C_kid"]
        self.fake.sections["C_kid"] = ("error", 403, "quotaExceeded")  # the seed's links, then the day's units are gone
        self.crawl(NOW)
        self.assertEqual(self.con.execute("SELECT links_at FROM crawled WHERE channel_id = 'C_kid'").fetchone(), (None,))


class PlaylistChannelsTest(unittest.TestCase):
    """playlist_channels(): at most PLAYLIST_CAP playlists of a channel are read."""

    def read(self, cap):
        fake = FakeAPI(owned={"C_me": {"PL%d" % n: ["A%d" % n] for n in range(1, 11)}})
        with mock.patch.object(finder, "PLAYLIST_CAP", cap), mock.patch.object(finder, "api", fake):
            return finder.playlist_channels("C_me"), fake.playlists_requested()

    def test_it_reads_the_first_playlist_cap_playlists_and_no_more(self):
        self.assertEqual(finder.PLAYLIST_CAP, 6)
        ids, read = self.read(finder.PLAYLIST_CAP)
        self.assertEqual(read, ["PL%d" % n for n in range(1, 7)])
        self.assertEqual(ids, ["A%d" % n for n in range(1, 7)])

    def test_zero_reads_them_all(self):
        ids, read = self.read(0)
        self.assertEqual((len(read), len(ids)), (10, 10))


class CrawlTest(RunCase):
    """The walk through "featured channels" after the search. C_seed is found by the search phrase "t": a young
    channel with one 2-hour music upload. add() makes the others; sections say who features whom."""

    def setUp(self):
        super().setUp()
        for patcher in (mock.patch.object(finder, "CRAWL_DEPTH", 4),):
            patcher.start()
            self.addCleanup(patcher.stop)
        finder.CALLS.clear()  # the crawl's budget reads it; the counted() wrapper below fills it as api() does
        self.addCleanup(finder.CALLS.clear)
        self.fake = FakeAPI(search={("t", None): search_page(["u_seed"])})
        self.raise_on = {}  # (endpoint, channel id or playlist id) -> an exception to raise on that call
        self.add("seed")

    def add(self, name, subs=2000, age=20, views=2000, duration="PT2H", category="10", video_title=None, **channel_kwargs):
        """Channel C_<name>, `age` days old, with one upload u_<name> (views: by default as many as the subscribers, so no "*")."""
        self.fake.channels["C_" + name] = channel("C_" + name, subs, "UU_" + name, title=channel_kwargs.pop("title", name),
                                                  created=ago(age), **channel_kwargs)
        self.fake.videos["u_" + name] = video("u_" + name, "C_" + name, duration, views=views, category=category,
                                              title=video_title or "song " + name)
        self.fake.playlists[("UULF_" + name, None)] = page([ago(age)], ids=["u_" + name])

    def feature(self, parent, *kids):
        self.fake.sections["C_" + parent] = ["C_" + k for k in kids]

    def chain(self, length):
        """seed features K1, K1 features K2, and so on: young music channels."""
        parent = "seed"
        for n in range(1, length + 1):
            self.add("K%d" % n)
            self.feature(parent, "K%d" % n)
            parent = "K%d" % n

    def counted(self, endpoint, **params):
        for key in (params.get("channelId"), params.get("playlistId")):
            if (endpoint, key) in self.raise_on:  # an error that is not an HTTP one: the fake only raises those
                raise self.raise_on[(endpoint, key)]
        answer = self.fake(endpoint, **params)
        finder.CALLS[endpoint] += 1  # only a whole answer counts, as in api()
        return answer

    def run_finder(self, keywords=("t",), now=NOW, blacklist=(), ta=None, white=(), banned=()):
        with mock.patch.object(finder, "api", self.counted), Records() as logs:
            stats = finder.run(list(keywords), list(blacklist), self.folder, now, ta, white, list(banned))
        self.logs = logs.lines
        return stats

    def crawl_logs(self):
        return [text for _, text in self.logs if text.startswith("Обход")]

    def sources(self, now=NOW):
        return {cid: row["source"] for cid, row in self.snapshots(now).items()}

    def test_a_young_music_channel_featured_by_a_found_channel_is_saved_with_its_parent_as_the_source(self):
        self.add("kid", subs=3000, age=30, views=800)
        self.fake.channels["C_kid"]["statistics"]["viewCount"] = "9000"
        self.fake.videos["u_kid"]["statistics"]["likeCount"] = "12"
        self.fake.playlists[("UUSH_kid", None)] = shorts_page(4)
        self.feature("seed", "kid")
        stats = self.run_finder()
        self.assertEqual((stats["anomalies"], stats["crawled"], stats["table"]), (1, 1, True))
        snaps = self.snapshots()
        self.assertEqual(set(snaps), {"C_seed", "C_kid"})
        self.assertEqual(snaps["C_kid"], {
            "run_at": finder.stamp(NOW), "channel_id": "C_kid", "url": url("C_kid"), "subs": 3000,
            "first_video_at": finder.stamp(datetime.fromisoformat(ago(30))), "top_views": 800, "top_title": "song kid",
            "top_published_at": "2026-10-06T12:00:00Z", "source": url("C_seed"), "white": None, "videos": 1,
            "oldest_at": finder.stamp(datetime.fromisoformat(ago(30))), "median_views": 800,
            "channel_views": 9000, "top_likes": 12, "shorts": 4, "bot": ""})
        self.assertEqual(snaps["C_seed"]["source"], "поиск")
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 1, 0, QUEUE_EMPTY)])  # the seed and the kid were opened
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])
        self.assertEqual(self.funnel()["t"]["anomalies"], 1)  # the funnel is the search's: the crawl has no row in it

    def test_a_crawled_channel_with_bought_likes_is_saved_with_the_reason(self):
        self.add("kid", subs=3000, age=30, views=1000)
        self.add("fine", subs=3000, age=30, views=1000)
        for name, likes in (("kid", 300), ("fine", 100)):
            self.fake.videos["u_" + name]["statistics"]["likeCount"] = str(likes)
            self.fake.videos["u_" + name]["snippet"]["publishedAt"] = "2026-09-30T00:00:00Z"  # old enough for the likes to count
        self.feature("seed", "kid", "fine")
        self.run_finder()
        self.assertEqual({cid: row["bot"] for cid, row in self.snapshots().items()},
                         {"C_seed": "", "C_kid": "купленные лайки", "C_fine": ""})

    def test_a_refusal_in_the_middle_of_the_kids_leaves_the_channel_due_for_the_next_run(self):
        for name in ("K1", "K2", "K3"):
            self.add(name)
        self.feature("seed", "K1", "K2", "K3")
        self.raise_on[("playlistItems", "UULF_K2")] = http_error(429, "rateLimitExceeded")  # K2's check is refused
        self.run_finder()
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1"})
        self.assertEqual(self.query("SELECT links_at FROM crawled WHERE channel_id = 'C_seed'"), [{"links_at": None}])
        self.raise_on.clear()
        later = NOW + timedelta(hours=21)
        self.run_finder(now=later)
        self.assertEqual(set(self.snapshots(later)), {"C_seed", "C_K1", "C_K2", "C_K3"})  # the kids were not given up for 14 days

    def test_the_run_sheet_shows_the_crawled_channel_with_its_source_as_a_link(self):
        self.add("kid", subs=3000, age=30)
        self.feature("seed", "kid")
        self.run_finder()
        rows = self.sheet(NOW)
        self.assertEqual([r[2:4] for r in rows[1:]], [[url("C_kid"), 3000], [url("C_seed"), 2000]])  # both score 100
        self.assertEqual([r[10] for r in rows[1:]], [url("C_seed"), "поиск"])

    def test_channels_that_do_not_qualify_are_not_saved_and_only_the_fit_ones_are_walked_on(self):
        names = ["bl_title", "bl_old", "ta_lang", "ta_upload", "bl_top", "non_music", "no_uploads", "short_only", "old",
                 "ok", "topic_other"]
        self.add("bl_title", title="Rain Sounds Station")
        self.add("bl_old", age=200, title="Rain Radio")                  # old, but the title is on the black list
        self.add("ta_lang", language="hi")                              # flagged by its language
        self.add("ta_upload", video_title="Hindi Songs Nonstop")        # flagged by an upload
        self.add("bl_top", video_title="Rain Piano")                    # its top video's title is on the black list
        self.add("non_music", category="22")                            # a 2-hour upload, but not music
        self.add("no_uploads")
        self.fake.playlists[("UULF_no_uploads", None)] = ("error", 404, "playlistNotFound")
        self.add("short_only", duration="PT10M")                        # no 20-minute upload
        self.add("old", age=200)                                        # not an anomaly, but a place to walk on from
        self.add("ok")
        self.add("topic_other", topics=[LIFESTYLE])                     # a lifestyle channel: saved, not walked on from
        for name in names:
            self.add("x_" + name)
            self.feature(name, "x_" + name)
        self.feature("seed", *names)
        stats = self.run_finder(blacklist=["rain"], ta=ta_list("язык: hi", "hindi"))
        saved = {"C_seed", "C_ok", "C_topic_other", "C_x_ok", "C_x_non_music", "C_x_short_only", "C_x_old"}
        self.assertEqual(set(self.snapshots()), saved)
        self.assertEqual(stats["crawled"], 6)
        opened = self.fake.sections_requested()
        self.assertEqual(len(opened), len(set(opened)))
        self.assertEqual(set(opened), {"C_seed", "C_ok", "C_non_music", "C_short_only", "C_old", "C_x_ok", "C_x_non_music",
                                       "C_x_short_only", "C_x_old"})  # not the skipped, not the lifestyle one
        for name in ("bl_title", "bl_old", "ta_lang", "ta_upload", "bl_top", "no_uploads", "topic_other"):
            self.assertNotIn("C_x_" + name, self.fake.ids_requested("channels"), name)  # whom they feature is never looked at

    def add_old(self, name, first=40, **kwargs):
        """Channel C_<name>, created 400 days ago, with two long uploads: one 5 days old and its first, `first` days old."""
        self.add(name, age=400, **kwargs)
        self.fake.playlists[("UULF_" + name, None)] = page([ago(5), ago(first)], ids=["u_" + name, "w_" + name])
        self.fake.videos["w_" + name] = video("w_" + name, "C_" + name, "PT30M", views=1)

    def test_an_old_kid_with_a_recent_first_long_video_is_saved_for_the_old_tabs_and_walked_on(self):
        self.add_old("oldkid", subs=3000, views=3000)  # no "*": an old channel stays on its tabs
        self.add("grandkid")
        self.feature("seed", "oldkid")
        self.feature("oldkid", "grandkid")
        stats = self.run_finder()
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_oldkid", "C_grandkid"})
        row = self.snapshots()["C_oldkid"]
        self.assertEqual((row["source"], row["videos"], row["first_video_at"], row["oldest_at"]),
                         (url("C_seed"), 2, finder.stamp(datetime.fromisoformat(ago(400))),
                          finder.stamp(datetime.fromisoformat(ago(40)))))
        self.assertEqual((stats["crawled"], stats["tabs"]), (2, [2, 2, 1, 1]))  # the seed and the grandkid are young
        self.assertEqual([r[:6] for r in self.tab(3)[1:]],
                         [[round(3000 / 40 / 2 ** 0.5, 1), None, url("C_oldkid"), 3000, 40, 2]])
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_oldkid", "C_grandkid"])

    def test_an_old_kid_that_does_not_fit_or_whose_check_fails_is_not_saved_but_still_walked_on(self):
        self.add_old("stale", first=120)  # its first long video is too old
        self.add_old("flaky")
        self.fake.playlists[("UULF_flaky", None)] = ("error", 503, "backendError")
        self.add("after_stale")
        self.add("after_flaky")
        self.feature("seed", "stale", "flaky")
        self.feature("stale", "after_stale")
        self.feature("flaky", "after_flaky")
        stats = self.run_finder()
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_after_stale", "C_after_flaky"})
        self.assertEqual(stats["crawled"], 2)
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (5, 2, 1, QUEUE_EMPTY)])  # one failed check, counted and skipped

    def test_an_old_kid_with_a_hit_of_the_black_list_of_ta_or_a_black_listed_top_title_stops_both_saving_and_walking(self):
        self.add_old("ta_old", video_title="Hindi songs")
        self.add_old("bl_old", video_title="Rain Piano")
        for name in ("ta_old", "bl_old"):
            self.add("x_" + name)
            self.feature(name, "x_" + name)
        self.feature("seed", "ta_old", "bl_old")
        stats = self.run_finder(blacklist=["rain"], ta=ta_list("hindi"))
        self.assertEqual((set(self.snapshots()), stats["crawled"]), ({"C_seed"}, 0))
        self.assertEqual(self.fake.sections_requested(), ["C_seed"])
        self.assertNotIn("C_x_ta_old", self.fake.ids_requested("channels"))
        self.assertNotIn("C_x_bl_old", self.fake.ids_requested("channels"))

    def test_failed_checks_of_old_kids_count_towards_the_five_in_a_row_like_those_of_young_ones(self):
        names = ["K%d" % n for n in range(1, 7)]
        for name in names:
            self.add_old(name)
            self.fake.playlists[("UULF_" + name, None)] = ("error", 503, "backendError")
        self.feature("seed", *names)
        self.run_finder()
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (1, 0, 5, "5 ошибок подряд (backendError)")])

    def test_the_seeds_are_the_candidates_of_the_main_stage_young_ones_first_and_not_the_flagged_ones(self):
        self.fake.search[("t", None)] = search_page(["u_seed", "u_old", "u_small", "u_flag"])
        self.add("old", age=200, subs=5000)
        self.add("small", subs=500)
        self.add("flag", language="hi")
        self.run_finder(ta=ta_list("язык: hi"))
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_old"])  # not too small, not flagged
        self.assertEqual(set(self.snapshots()), {"C_seed"})

    def test_the_seeds_are_ranked_by_the_better_of_the_channel_and_its_uploads_and_flagged_ones_are_left_out(self):
        self.fake.search[("t", None)] = search_page(["u_seed", "u_P", "u_U", "u_O", "u_H"])
        self.add("P")                                           # plain
        self.add("U", video_title="USA nights")                 # a plain channel with a USA upload
        self.add("O", age=200, country="DE")                    # old, Germany by its profile country
        self.add("H")                                           # the found video is clean, another upload is Hindi
        self.fake.playlists[("UULF_H", None)] = page([ago(20), ago(21)], ids=["u_H", "x_H"])
        self.fake.videos["x_H"] = video("x_H", "C_H", "PT3M", title="Hindi mix")
        self.run_finder(white=WHITE, ta=ta_list("hindi"))
        self.assertEqual(self.fake.sections_requested(), ["C_U", "C_O", "C_seed", "C_P"])  # not C_H: one upload is TA
        self.assertNotIn("C_H", self.snapshots())

    def test_a_duplicate_row_is_ignored_not_an_error(self):
        self.add("kid")
        self.feature("seed", "kid")
        with closing(sqlite3.connect(self.db)) as con:
            finder.prepare(con)
            with con:
                con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at) VALUES (?, 'C_kid', 'u', 1, 'f')",
                            (finder.stamp(NOW),))
            with mock.patch.object(finder, "api", self.counted):
                saved = finder.crawl(con, [("C_seed", url("C_seed"), 0, True, ("x",))], set(), [], finder.NO_TA, [],
                                     NOW - timedelta(days=90), finder.stamp(NOW))
            self.assertEqual(saved, 0)
            self.assertEqual(con.execute("SELECT url FROM snapshots").fetchall(), [("u",)])

    def test_white_listed_channels_are_opened_first_then_young_ones_then_the_old_ones(self):
        self.add("A", age=200, subs=2500)                                   # plain, old
        self.add("B", subs=2500)                                            # plain, young
        self.add("C", subs=3000, title="USA Piano")                         # the USA, young
        self.add("D", age=200, country="FR")                                # France by the profile country, old
        self.add("G", subs=2000, description="America nights")              # the USA, one step further
        self.feature("seed", "A", "B", "C", "D")
        self.feature("C", "G")
        stats = self.run_finder(white=WHITE)
        # G comes from C and is one step deeper, but the USA outranks France; B (young) outranks A (old)
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_C", "C_G", "C_D", "C_B", "C_A"])
        snaps = self.snapshots()
        self.assertEqual({cid: row["white"] for cid, row in snaps.items()},
                         {"C_seed": None, "C_B": None, "C_C": "США", "C_G": "США"})
        self.assertEqual(stats["crawled"], 3)
        self.assertEqual([r[2] for r in self.sheet(NOW)[1:]], [url("C_C"), url("C_G"), url("C_B"), url("C_seed")])

    def test_among_equal_ranks_a_channel_that_was_an_anomaly_is_opened_before_a_young_plain_one(self):
        self.fake.search[("t", None)] = search_page(["u_seed", "u_S", "u_P"])
        self.add_old("S", subs=3000)                                        # old, first long video 40 days ago: an anomaly
        self.add("P")                                                       # young, but no long video: not an anomaly
        self.fake.playlists[("UULF_P", None)] = ("error", 404, "playlistNotFound")
        self.run_finder()
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_S", "C_P"])  # P is young, yet S was an anomaly

    def test_crawl_heat_off_keeps_the_plain_order(self):
        self.fake.search[("t", None)] = search_page(["u_seed", "u_S", "u_P"])
        self.add_old("S", subs=3000)
        self.add("P")
        self.fake.playlists[("UULF_P", None)] = ("error", 404, "playlistNotFound")
        with mock.patch.object(finder, "CRAWL_HEAT", False):
            self.run_finder()
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_P", "C_S"])  # young P before old S, as before

    def test_a_channel_an_anomaly_links_to_goes_before_a_plain_seed_that_is_nearer_the_search(self):
        self.fake.search[("t", None)] = search_page(["u_seed", "u_Q"])
        self.add("Q", age=200)                                              # a plain seed of the search
        self.add("A", age=200)                                              # featured by the anomaly C_seed, one step out
        self.feature("seed", "A")
        self.run_finder()
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_A", "C_Q"])
        self.assertEqual(self.query("SELECT parent FROM crawled WHERE channel_id = 'C_A'"), [{"parent": "C_seed"}])
        self.assertEqual(self.query("SELECT parent FROM crawled WHERE channel_id = 'C_Q'"), [{"parent": None}])

    def test_the_kids_of_an_anomaly_the_walk_has_just_found_are_hot_too(self):
        self.add("P1", age=200, title="USA Piano")                          # plain, the USA: opened before A1
        self.add("A1")                                                      # young: an anomaly the walk finds
        self.add("kidP", age=200)
        self.add("kidA", age=200)
        self.feature("seed", "P1", "A1")
        self.feature("P1", "kidP")
        self.feature("A1", "kidA")
        self.run_finder(white=WHITE)
        # kidP was queued first, but it is a kid of a plain channel; kidA is a kid of the anomaly A1
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_P1", "C_A1", "C_kidA", "C_kidP"])

    def test_the_log_counts_what_was_opened_and_found_by_nearness_to_an_anomaly(self):
        self.add("K")                                                       # a young anomaly the seed features
        self.add("O", age=200)                                              # a plain old channel it features too
        self.feature("seed", "K", "O")
        self.run_finder()
        line = next(text for _, text in self.logs if text.startswith("Очередь обхода"))
        self.assertEqual(line, "Очередь обхода по близости к аномалиям (сами, их ссылки, прочие): "
                               "открыто 2/1/0, проверено каналов 2/0/0, находок 1/0/0")

    def test_a_queued_channel_comes_back_from_the_table_with_its_parent_and_its_heat(self):
        fake = FakeAPI()
        with closing(sqlite3.connect(":memory:")) as con:
            finder.prepare(con)
            con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at) VALUES (?, 'C_hot', 'u', 1, 'f')",
                        (finder.stamp(NOW),))
            for name, parent in (("C_plain", None), ("C_kid", "C_hot")):  # the plain one was queued first
                con.execute("INSERT INTO crawled (channel_id, url, rank, young, parent) VALUES (?, ?, 3, 0, ?)",
                            (name, url(name), parent))
            with mock.patch.object(finder, "api", fake):
                finder.crawl(con, [], set(), [], finder.NO_TA, [], NOW - timedelta(days=90), finder.stamp(NOW))
        self.assertEqual(fake.sections_requested(), ["C_kid", "C_plain"])

    def test_the_white_rank_of_a_young_channel_is_the_better_of_its_own_and_its_uploads(self):
        self.add("T", video_title="Musique douce")                          # France, by its top video only
        self.add("U", title="USA", video_title="Musique douce")             # the USA by its title beats France
        self.add("V", video_title="Deutsch")                                # Germany
        self.feature("seed", "T", "U", "V")
        self.run_finder(white=WHITE)
        self.assertEqual({cid: row["white"] for cid, row in self.snapshots().items() if cid != "C_seed"},
                         {"C_T": "Франция", "C_U": "США", "C_V": "Германия"})
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_U", "C_V", "C_T"])

    def test_among_equals_the_shallower_channel_is_opened_first(self):
        for name in ("A", "B", "X"):
            self.add(name, age=200)
        self.feature("seed", "A", "B")
        self.feature("A", "X")
        self.run_finder()
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_A", "C_B", "C_X"])

    def test_the_crawl_goes_as_many_steps_as_crawl_depth(self):
        self.chain(6)
        for depth, kids in ((4, 4), (2, 2), (1, 1), (0, 0)):
            with self.subTest(depth=depth), mock.patch.object(finder, "CRAWL_DEPTH", depth):
                self.db.unlink(missing_ok=True)
                self.fake.calls.clear()
                stats = self.run_finder()
                self.assertEqual(sorted(set(self.snapshots()) - {"C_seed"}), ["C_K%d" % n for n in range(1, kids + 1)])
                self.assertEqual(stats["crawled"], kids)
                # the channels one step out are opened while there is a step left after them
                self.assertEqual(self.fake.sections_requested(), (["C_seed"] + ["C_K%d" % n for n in range(1, kids)])[:depth])

    def test_with_the_crawl_off_there_is_no_walk_and_no_early_push(self):
        self.chain(2)
        with mock.patch.object(finder, "CRAWL_DEPTH", 0), mock.patch.object(finder, "push_sheets") as push:
            stats = self.run_finder()
        self.assertEqual((stats["crawled"], self.fake.sections_requested(), push.call_count), (0, [], 1))
        self.assertEqual(self.crawl_logs(), [])

    def test_a_refusal_mid_crawl_stops_it_at_once_keeping_what_was_found_and_the_run_still_finishes(self):
        for code, reason in ((429, "rateLimitExceeded"), (403, "quotaExceeded")):
            with self.subTest(reason=reason):
                self.db.unlink(missing_ok=True)
                self.fake.calls.clear()
                for name in ("K1", "K2", "K3"):
                    self.add(name)
                self.feature("seed", "K1", "K2")
                self.fake.sections["C_K1"] = ("error", code, reason)  # opening K1 is refused
                self.feature("K2", "K3")
                stats = self.run_finder()
                self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1", "C_K2"})  # the seed's kids were saved before
                self.assertEqual((stats["crawled"], stats["table"]), (2, True))
                self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_K1"])  # K2 is never opened
                why = reason if code == 429 else UNITS_GONE % reason
                self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (1, 2, 0, why)])  # K1 was not opened: it failed
                self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])
                self.assertTrue((self.folder / "last_ok.txt").exists())
                self.assertEqual(len(self.sheet(NOW)), 4)  # the sheet has them all

    def test_a_refusal_on_a_childs_uploads_stops_the_walk_but_the_earlier_child_of_the_node_stays(self):
        for code, reason in ((429, "rateLimitExceeded"), (403, "quotaExceeded")):
            with self.subTest(reason=reason):
                self.db.unlink(missing_ok=True)
                for name in ("K1", "K2", "K3"):
                    self.add(name)
                self.feature("seed", "K1", "K2", "K3")
                self.fake.playlists[("UULF_K2", None)] = ("error", code, reason)
                stats = self.run_finder()
                self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1"})  # K3 is never looked at
                why = reason if code == 429 else UNITS_GONE % reason
                self.assertEqual((stats["crawled"], self.crawl_logs()), (1, [CRAWL_DONE % (1, 1, 0, why)]))

    def test_an_error_that_is_no_refusal_skips_just_that_channel_and_the_walk_goes_on(self):
        for name in ("K1", "K2", "K3", "L1"):
            self.add(name)
        self.feature("seed", "K1", "K2", "K3")
        self.feature("K3", "L1")
        self.fake.playlists[("UULF_K2", None)] = ("error", 403, "playlistForbidden")  # a private uploads playlist
        self.fake.sections["C_K1"] = ("error", 503, "backendError")                 # opening K1 fails
        stats = self.run_finder()
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1", "C_K3", "C_L1"})  # no K2: its uploads were unreadable
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_K1", "C_K3", "C_L1"])  # K2 was never queued
        self.assertEqual((stats["crawled"], self.crawl_logs()), (3, [CRAWL_DONE % (3, 3, 2, QUEUE_EMPTY)]))

    def test_a_timeout_is_skipped_like_any_other_error_that_is_no_refusal(self):
        for name in ("K1", "K2"):
            self.add(name)
        self.feature("seed", "K1", "K2")
        self.feature("K2", "seed")
        self.raise_on[("channelSections", "C_K1")] = TimeoutError("timed out")
        stats = self.run_finder()
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1", "C_K2"})
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_K2"])  # K1 was skipped, K2 opened
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 2, 1, QUEUE_EMPTY)])

    def test_a_channels_list_that_fails_skips_the_node_and_its_kids_stay_seen(self):
        for name in ("K1", "K2", "L1"):
            self.add(name)
        self.feature("seed", "K1", "K2")
        self.feature("K2", "L1")
        self.feature("K1", "L1")  # both show L1: K1 is opened first, its attempt fails, and L1 stays seen for K2
        asked = []
        real = self.counted

        def flaky(endpoint, **params):
            if endpoint == "channels":
                asked.append(params["id"])
                if params["id"] == "C_L1":
                    raise http_error(503, "backendError")
            return real(endpoint, **params)

        self.counted = flaky
        self.run_finder()
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1", "C_K2"})  # L1 is lost to the failed call
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_K1", "C_K2"])
        self.assertEqual(asked, ["C_seed", "C_K1,C_K2", "C_L1"])  # L1 is asked about once, though two channels show it
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 2, 1, QUEUE_EMPTY)])  # K1's opening failed: it is skipped

    def test_five_failures_in_a_row_to_open_channels_stop_the_walk(self):
        names = ["K%d" % n for n in range(1, 7)]
        for name in names:
            self.add(name)
            self.fake.sections["C_" + name] = ("error", 503, "backendError")
        self.feature("seed", *names)
        stats = self.run_finder()
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_K1", "C_K2", "C_K3", "C_K4", "C_K5"])  # not K6
        self.assertEqual(set(self.snapshots()), {"C_seed"} | {"C_" + n for n in names})
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (1, 6, 5, "5 ошибок подряд (backendError)")])
        self.assertEqual((stats["table"], self.query("SELECT complete FROM runs")), (True, [{"complete": 1}]))

    def test_five_failures_in_a_row_to_check_channels_stop_the_walk_mid_node(self):
        names = ["K%d" % n for n in range(1, 7)]
        for name in names:
            self.add(name)
            self.fake.playlists[("UULF_" + name, None)] = ("error", 503, "backendError")
        self.feature("seed", *names)
        self.run_finder()
        self.assertEqual(set(self.snapshots()), {"C_seed"})
        self.assertNotIn("UULF_K6", self.fake.playlists_requested())  # K1 to K5 failed; K6 was not even looked at
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (1, 0, 5, "5 ошибок подряд (backendError)")])

    def test_a_success_between_failures_starts_the_count_again(self):
        names = ["K%d" % n for n in range(1, 10)]
        for name in names:
            self.add(name)
        self.feature("seed", *names)
        for name in names:  # four failures, one success (K5), four failures
            if name != "K5":
                self.fake.playlists[("UULF_" + name, None)] = ("error", 503, "backendError")
        stats = self.run_finder()
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K5"})
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 1, 8, QUEUE_EMPTY)])  # the seed and K5 were opened
        self.assertEqual(stats["crawled"], 1)

    def test_a_good_node_ends_a_streak_of_failed_nodes(self):
        names = ["K%d" % n for n in range(1, 10)]
        for name in names:
            self.add(name)
        self.feature("seed", *names)
        for name in names:  # K1 to K4 fail to open, K5 opens, K6 to K9 fail to open
            if name != "K5":
                self.fake.sections["C_" + name] = ("error", 503, "backendError")
        self.run_finder()
        self.assertEqual(len(self.fake.sections_requested()), 1 + 9)
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 9, 8, QUEUE_EMPTY)])

    def test_a_channel_is_asked_about_once_whoever_features_it(self):
        for name in ("K1", "K2", "K3"):
            self.add(name)
        self.feature("seed", "K1", "K2", "seed")  # a channel may feature itself
        self.feature("K1", "K2", "K3", "seed")
        self.feature("K2", "K3", "K1")
        self.feature("K3", "K1", "seed")
        stats = self.run_finder()
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_K1", "C_K2", "C_K3"])
        asked = self.fake.ids_requested("channels")
        self.assertEqual(sorted(asked), ["C_K1", "C_K2", "C_K3", "C_seed"])  # the seed from the main stage, none twice
        self.assertEqual(stats["crawled"], 3)

    def test_what_the_main_stage_looked_at_is_not_asked_about_again(self):
        self.fake.search[("t", None)] = search_page(["u_seed", "u_found_old", "u_found_flag", "u_found_small"])
        self.add("found_old", age=200)
        self.add("found_flag", language="hi")
        self.add("found_small", subs=500)
        self.add("K1")
        self.feature("seed", "K1")
        self.feature("K1", "found_old", "found_flag", "found_small", "seed")
        self.run_finder(ta=ta_list("язык: hi"))
        asked = self.fake.ids_requested("channels")
        self.assertEqual(len(asked), len(set(asked)), asked)  # nothing twice
        self.assertEqual(sorted(asked), ["C_K1", "C_found_flag", "C_found_old", "C_found_small", "C_seed"])
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1"})

    def test_a_stored_channel_is_not_asked_about_again_by_the_crawl(self):
        self.add("K1")
        self.feature("seed", "K1")
        self.run_finder()
        self.fake.search[("t", None)] = search_page([])  # the next run finds nothing, but knows both channels
        self.fake.calls.clear()
        stats = self.run_finder(now=LATER)
        self.assertEqual(sorted(self.fake.ids_requested("channels")), ["C_K1", "C_seed"])  # once each, by the main stage
        self.assertEqual((stats["anomalies"], stats["crawled"]), (2, 0))
        self.assertEqual(self.fake.sections_requested(), [])  # both were read a day ago: not again for REVISIT_DAYS

    def test_a_stored_channel_keeps_its_source_but_one_the_search_finds_now_is_from_the_search(self):
        self.add("K1")
        self.add("K2")
        self.feature("seed", "K1", "K2")
        self.run_finder()
        self.assertEqual(self.sources(), {"C_seed": "поиск", "C_K1": url("C_seed"), "C_K2": url("C_seed")})
        self.fake.search[("t", None)] = search_page(["u_K2"])  # the next run finds K2 itself
        self.run_finder(now=(NOW + timedelta(days=7)))
        self.assertEqual(self.sources((NOW + timedelta(days=7))), {"C_seed": "поиск", "C_K1": url("C_seed"), "C_K2": "поиск"})
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute("UPDATE snapshots SET source = NULL")  # rows of before the crawl
        self.run_finder(now=NOW + timedelta(days=14))
        self.assertEqual(set(self.sources(NOW + timedelta(days=14)).values()), {"поиск"})

    SPENT = "Поиск ничего не дал: квота поиска израсходована (rateLimitExceeded); проверяю известные каналы и обхожу рекомендованные"

    def test_a_spent_search_quota_still_re_checks_the_known_channels_and_crawls_from_them(self):
        self.run_finder()  # the search works: C_seed is stored
        self.add("kid", subs=3000, age=30, views=3000)
        self.feature("seed", "kid")  # since then the seed features a new channel
        self.fake.search[("t", None)] = ("error", 429, "rateLimitExceeded")  # the day's searches are gone
        self.fake.calls.clear()
        later = NOW + timedelta(days=finder.REVISIT_DAYS + 1)  # the seed's links are due again
        stats = self.run_finder(now=later)
        self.assertEqual([m for lvl, m in self.logs if lvl == logging.WARNING], [self.SPENT])
        self.assertEqual(stats, {"keywords": 0, "skipped_keywords": 0, "videos": 0, "qualified": 0, "channels": 1,
                                 "anomalies": 1, "new": 0, "crawled": 1, "quota_hit": True, "stale": True,
                                 "table": True, "recent": False, "idle": False, "tabs": [2, 2, 0, 0], "banned": 0,
                                 "small": {"watched": 0, "rising": 0, "deep": 0}})
        self.assertEqual(self.searches(), ["t", "t"])  # the one search that was refused, and once more before the crawl
        self.assertEqual(self.sources(later), {"C_seed": "поиск", "C_kid": url("C_seed")})
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_kid"])  # the crawl starts from the known channel
        self.assertEqual(self.query("SELECT run_at, complete FROM runs ORDER BY run_at"),
                         [{"run_at": finder.stamp(NOW), "complete": 1}, {"run_at": finder.stamp(later), "complete": 0}])
        self.assertEqual(self.query("SELECT * FROM funnel WHERE run_at = ?", finder.stamp(later)), [])
        self.assertEqual(len(self.sheet(later)), 3)  # the header, the seed and the kid
        self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp(NOW))  # no search succeeded
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 1, 0, QUEUE_EMPTY)])

    def test_after_a_spent_search_quota_the_stale_alarm_still_counts_from_the_last_real_run(self):
        self.run_finder()
        self.fake.search[("t", None)] = ("error", 429, "rateLimitExceeded")
        (self.folder / "last_ok.txt").write_text(finder.stamp((NOW + timedelta(days=7)) - timedelta(hours=31)), encoding="utf-8")
        stats = self.run_finder(now=(NOW + timedelta(days=7)))
        self.assertEqual((stats["stale"], stats["quota_hit"], stats["keywords"]), (True, True, 0))
        self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), finder.stamp((NOW + timedelta(days=7)) - timedelta(hours=31)))

    def test_a_spent_search_quota_with_nothing_young_in_the_database_is_the_quiet_no_op_as_before(self):
        self.fake.search[("t", None)] = ("error", 429, "rateLimitExceeded")
        stats = self.run_finder()  # no database at all
        self.assertEqual(stats, NO_OP_STATS)
        self.assertEqual([p.name for p in self.folder.iterdir()], ["last_ok.txt"])
        self.assertEqual(self.logs, [(logging.INFO, QUOTA_INFO % "rateLimitExceeded")])
        self.assertEqual(self.fake.sections_requested(), [])
        self.fake.search[("t", None)] = search_page(["u_seed"])
        self.db.unlink(missing_ok=True)
        self.run_finder()
        with closing(sqlite3.connect(self.db)) as con, con:  # only old channels are stored, by creation and first video
            con.execute("UPDATE snapshots SET first_video_at = '2026-01-01T00:00:00+00:00',"
                        " oldest_at = '2026-01-02T00:00:00+00:00'")
        self.fake.search[("t", None)] = ("error", 429, "rateLimitExceeded")
        before = self.query("SELECT * FROM runs")
        stats = self.run_finder(now=(NOW + timedelta(days=7)))
        self.assertEqual(stats, dict(NO_OP_STATS, table=True, stale=True))
        self.assertEqual(self.query("SELECT * FROM runs"), before)
        self.assertEqual(self.crawl_logs(), [])

    def test_a_spent_search_quota_with_the_crawl_off_is_the_quiet_no_op_even_with_a_young_channel_stored(self):
        self.run_finder()
        self.fake.search[("t", None)] = ("error", 429, "rateLimitExceeded")
        with mock.patch.object(finder, "CRAWL_DEPTH", 0):
            stats = self.run_finder(now=(NOW + timedelta(days=7)))
        self.assertEqual(stats, dict(NO_OP_STATS, table=True, stale=True))
        self.assertEqual(self.logs, [(logging.INFO, QUOTA_INFO % "rateLimitExceeded")])

    def test_a_search_error_that_is_not_a_spent_quota_stays_loud_even_with_a_young_channel_stored(self):
        self.run_finder()
        self.fake.search[("t", None)] = ("error", 403, "accessNotConfigured")
        with self.assertRaises(urllib.error.HTTPError):
            self.run_finder(now=(NOW + timedelta(days=7)))

    def test_progress_is_logged_every_50_opened_channels(self):
        names = ["K%03d" % n for n in range(100)]
        for name in names:
            self.add(name)
        self.feature("seed", *names)
        with mock.patch.object(finder, "CRAWL_DEPTH", 2):
            stats = self.run_finder()
        self.assertEqual(stats["crawled"], 100)
        # the 4 units of the main stage, then per opened channel: 1 (its sections) and, for the seed, 2 channels.list
        # calls (100 kids in chunks of 50), 100 uploads and 100 top videos; a kid features nobody, so its playlists: 1 more
        seed_node = 1 + 2 + 100 + 100
        progress = [t for t in self.crawl_logs() if t.startswith("Обход:")]
        self.assertEqual(progress, [CRAWL_PROGRESS % (50, 51, 100, 4 + seed_node + 49 * 2),
                                    CRAWL_PROGRESS % (100, 1, 100, 4 + seed_node + 99 * 2)])
        self.assertEqual(self.crawl_logs()[-1], CRAWL_DONE % (101, 100, 0, QUEUE_EMPTY))

    def test_the_crawl_stops_when_its_minutes_are_up_and_the_queue_waits_for_the_next_run(self):
        self.chain(6)
        clock = mock.Mock()
        clock.monotonic.side_effect = finder.itertools.count(0, 60)  # the crawl starts at 0 s; each look at the clock is a minute on
        with mock.patch.object(finder, "CRAWL_MINUTES", 3), mock.patch.object(finder, "time", clock):
            stats = self.run_finder()
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_K1"])  # looks at 60 s and 120 s open; 180 s is the end
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 2, 0, "вышло время: 3 мин")])
        self.assertEqual(stats["crawled"], 2)
        waiting = self.query("SELECT channel_id FROM crawled WHERE links_at IS NULL ORDER BY channel_id")
        self.assertEqual(waiting, [{"channel_id": "C_K2"}])  # found and queued, never opened

    def test_the_crawl_stops_after_crawl_dry_opened_channels_in_a_row_without_an_anomaly(self):
        names = ["O%d" % n for n in range(1, 6)]
        for name in names:
            self.add(name, age=200)  # old, first long video old: walked on from, never an anomaly
        self.feature("seed", *names)
        with mock.patch.object(finder, "CRAWL_DRY", 3):
            self.run_finder()
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_O1", "C_O2"])
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (3, 0, 0, "каналов подряд без аномалий: 3")])

    def test_a_new_anomaly_starts_the_dry_count_again(self):
        self.add("Y")  # young: an anomaly, and young channels are opened first
        for name in ("O1", "O2", "O3"):
            self.add(name, age=200)
        self.feature("seed", "O1", "Y", "O2", "O3")
        with mock.patch.object(finder, "CRAWL_DRY", 2):
            self.run_finder()
        # the seed finds Y; then Y and O1 are two dry channels, and the third look at the count ends it
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_Y", "C_O1"])
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (3, 1, 0, "каналов подряд без аномалий: 2")])

    def test_zero_turns_both_new_stops_off(self):
        names = ["O%d" % n for n in range(1, 8)]
        for name in names:
            self.add(name, age=200)
        self.feature("seed", *names)
        clock = mock.Mock()
        clock.monotonic.side_effect = finder.itertools.count(0, 3600)  # an hour per look
        with (mock.patch.object(finder, "CRAWL_DRY", 0), mock.patch.object(finder, "CRAWL_MINUTES", 0),
              mock.patch.object(finder, "time", clock)):
            self.run_finder()
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (8, 0, 0, QUEUE_EMPTY)])

    def test_the_table_is_pushed_before_the_crawl_and_again_after_it(self):
        self.add("kid")
        self.feature("seed", "kid")
        pushed = []
        def capture(sheets):
            pushed.append(([row[URL] for row in sheets[2][2][1:]], sheets[1]))

        with mock.patch.object(finder, "push_sheets", capture):
            self.run_finder()
        self.assertEqual([channels for channels, _ in pushed], [[url("C_seed")], [url("C_kid"), url("C_seed")]])
        self.assertTrue(all(sheet[0] == "Подсказки" and sheet[1] == finder.SUGGEST_WIDTHS
                            and sheet[2][0] == finder.SUGGEST_HEAD for _, sheet in pushed))

    def test_a_run_that_found_no_channel_neither_crawls_nor_pushes_early(self):
        self.fake.search[("t", None)] = search_page([])
        with mock.patch.object(finder, "push_sheets") as push:
            stats = self.run_finder()
        self.assertEqual((stats["crawled"], self.fake.sections_requested(), push.call_count), (0, [], 1))
        self.assertEqual(self.crawl_logs(), [])

    def test_a_banned_featured_channel_is_neither_checked_nor_walked_from(self):
        for name in ("bad", "good", "deep"):
            self.add(name, subs=3000, age=30)
        self.feature("seed", "bad", "good")
        self.feature("bad", "deep")  # only the banned channel features it
        self.fake.handles["@badone"] = "C_bad"
        stats = self.run_finder(banned=["https://www.youtube.com/@BadOne"])
        self.assertEqual((stats["banned"], stats["crawled"]), (1, 1))
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_good"})
        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_good"])  # C_bad is never opened, C_deep never met
        self.assertEqual(sorted(self.fake.ids_requested("channels", "snippet,statistics,contentDetails,topicDetails")),
                         ["C_good", "C_seed"])
        self.assertNotIn("UULF_bad", self.fake.playlists_requested())
        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 1, 0, QUEUE_EMPTY)])  # the seed and C_good were opened

    def test_a_banned_channel_is_not_a_seed_even_when_the_search_found_it(self):
        self.add("kid", subs=3000, age=30)
        self.feature("seed", "kid")
        self.fake.handles["@seedone"] = "C_seed"
        stats = self.run_finder(banned=["@seedone"])
        self.assertEqual((stats["banned"], stats["channels"], stats["anomalies"], stats["crawled"]), (1, 0, 0, 0))
        self.assertEqual((self.fake.sections_requested(), set(self.snapshots())), ([], set()))  # nobody to walk from


class BannedRunTest(RunCase):
    """The black list of channels in the main stage of run(): `banned` holds the raw entries, a handle is looked up."""
    BAN_NEW = ["https://www.youtube.com/@NewLofi"]

    def setUp(self):
        super().setUp()
        self.fake.handles["@newlofi"] = "C_new"

    def test_a_banned_channel_the_search_found_is_not_saved_and_its_videos_count_as_black_listed(self):
        stats = self.run_finder(["a"], NOW, banned=self.BAN_NEW)
        self.assertEqual(set(self.snapshots()), {"C_young"})
        self.assertEqual((stats["banned"], stats["qualified"], stats["channels"], stats["anomalies"]), (1, 5, 3, 1))
        row = self.funnel()["a"]  # v_new is black-listed now, the other seven are as before
        self.assertEqual((row["found"], row["blacklisted"], row["ta"], row["live_or_bad"], row["too_short"],
                          row["qualified"], row["channels"], row["anomalies"]), (8, 1, 0, 1, 1, 5, 3, 1))
        self.assertEqual(self.phrases()[1][10], 1)  # «Чёрный список ключевиков»
        self.assertEqual([r[2] for r in self.sheet(NOW)[1:]], [url("C_young")])
        self.assertEqual(self.fake.handles_requested(), ["@newlofi"])
        self.assertNotIn("C_new", self.fake.ids_requested("channels"))  # not even looked at
        self.assertNotIn("UULF_new", self.fake.playlists_requested())

    def test_the_handles_are_looked_up_right_after_the_search_stage(self):
        self.run_finder(["a"], NOW, banned=self.BAN_NEW)
        after_search = [(ep, "forHandle" in params) for ep, params in self.fake.calls if ep != "search"]
        self.assertEqual(after_search[:2], [("channels", True), ("videos", False)])

    def test_every_video_of_a_banned_channel_is_black_listed_whatever_else_it_is(self):
        self.fake.handles.update({"@shorty": "C_short", "@liveone": "C_live", "@smallone": "C_small"})
        self.fake.videos["v_small"]["snippet"]["defaultLanguage"] = "hi"  # a video of the black list of TA, too
        self.run_finder(["a"], NOW, ta=ta_list("язык: hi"), banned=["@shorty", "@liveone", "@smallone"])
        row = self.funnel()["a"]  # a too short one, a live one and one of the TA are black-listed instead
        self.assertEqual((row["found"], row["blacklisted"], row["ta"], row["live_or_bad"], row["too_short"]), (8, 3, 0, 0, 0))
        self.assertEqual(row["found"], sum(row[k] for k in ("blacklisted", "ta", "live_or_bad", "too_short", "qualified")))

    def test_a_banned_channel_that_is_stored_is_not_checked_again_but_its_old_snapshot_stays(self):
        self.run_finder(["a"], NOW)
        self.fake.search[("e", None)] = search_page([])
        self.fake.calls.clear()
        stats = self.run_finder(["e"], LATER, banned=self.BAN_NEW)
        self.assertEqual(self.fake.ids_requested("channels"), ["C_young", "C_small"])  # C_small, kept by the first run, is measured again
        self.assertNotIn("UULF_new", self.fake.playlists_requested())
        self.assertEqual((stats["banned"], stats["anomalies"], set(self.snapshots(LATER))), (1, 1, {"C_young"}))
        self.assertEqual(set(self.snapshots(NOW)), {"C_new", "C_young"})  # the earlier run's snapshot is not touched
        self.assertEqual([r[2] for r in self.tab(1)[1:]], [url("C_young")])

    def test_a_handle_that_no_channel_has_bans_nothing_and_is_a_warning(self):
        self.fake.handles.clear()
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW, banned=self.BAN_NEW)
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.WARNING, "Канал из чёрного списка каналов не найден: @newlofi")])
        self.assertEqual((stats["banned"], set(self.snapshots())), (0, {"C_new", "C_young"}))

    def test_a_handle_that_cannot_be_looked_up_is_a_warning_and_the_run_still_completes(self):
        self.fake.handles["@newlofi"] = ("error", 500, "backendError")
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW, banned=self.BAN_NEW)
        self.assertEqual([r.getMessage() for r in logs.records],
                         ["Канал из чёрного списка каналов не проверен: @newlofi (backendError); в этом запуске он не исключён"])
        self.assertEqual((stats["banned"], set(self.snapshots())), (0, {"C_new", "C_young"}))
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])

    def test_without_any_entry_there_is_no_lookup(self):
        self.run_finder(["a"], NOW)
        self.assertEqual(self.fake.handles_requested(), [])


class HeatTest(RunCase):
    """The Heat columns after the "*" (finder.heat_cells): Heat, Разгон, Охват, Просмотры за сутки. Score never moves."""

    T = datetime(2026, 10, 9, 12, tzinfo=timezone.utc)
    TOP = "2026-09-20T00:00:00Z"

    def cells(self, trail=(), subs=2000, age=40, views=50000, published=TOP, median=None):
        """heat_cells of a channel of `age` days with `subs`, a top video of `views` and uploads of `median` views;
        trail: (hours ago, subs, views)."""
        snapshot = {"subs": subs, "age": age, "top_views": views, "top_published_at": published, "median_views": median}
        trail = [(self.T - timedelta(hours=h), s, v, self.TOP) for h, s, v in trail]
        return finder.heat_cells(snapshot, self.T, trail)

    def test_the_columns_and_their_widths_agree(self):
        self.assertEqual(len(finder.ANOMALY_HEAD), len(finder.ANOMALY_WIDTHS))
        self.assertEqual(finder.ANOMALY_HEAD[1:URL], ["*", *HEAT_HEADER])
        self.assertEqual(finder.ANOMALY_WIDTHS[2:URL], HEAT_WIDTHS)
        self.assertEqual(finder.HEAT_HEAD, HEAT_HEADER)

    def test_without_an_earlier_snapshot_only_the_reach_counts(self):
        self.assertEqual(self.cells(), [1.0, None, 25.0, None, None])  # 50 000 views / 2000 subscribers = the norm
        self.assertEqual(self.cells(views=None), [None] * 5)  # no top video known: nothing to say
        self.assertEqual(self.cells([(10, 1900, 40000)]), [1.0, None, 25.0, None, None])  # 10 hours old: too fresh

    def test_a_channel_as_fast_as_ever_has_a_razgon_of_one(self):
        # 50 subscribers a day for 40 days; 100 gained in the 2 days since the baseline: 1.0. The top video: 5000 views a day
        self.assertEqual(self.cells([(48, 1900, 40000)]), [1.0, 1.0, 25.0, 5000.0, None])

    def test_a_faster_channel_has_a_razgon_above_one_and_heat_multiplies_it(self):
        self.assertEqual(self.cells([(48, 1600, 40000)]), [3.0, 3.0, 25.0, 5000.0, None])  # (400 + 50) / (50 * (2 + 1))
        self.assertEqual(self.cells([(48, 1600, 40000)], views=10 ** 7)[0], 12.0)  # reach 5000: capped at 4, times 3

    def test_a_short_span_is_pulled_to_one_and_lost_subscribers_do_not_count_below_zero(self):
        self.assertEqual(self.cells([(24, 2000, 49000)])[1], 0.5)   # no gain in a day: 50 / (50 * 2)
        self.assertEqual(self.cells([(24, 2100, 49000)])[1], 0.5)   # 100 lost count as none

    def test_a_cheap_top_video_pulls_heat_to_the_floor(self):
        self.assertEqual(self.cells(views=10), [0.25, None, 0.005, None, None])  # old subscribers: reach 0.005
        self.assertEqual(self.cells([(48, 1600, 5)], views=10)[0], 0.75)   # 0.25 for the reach times 3 for the pace

    def test_the_baseline_is_the_oldest_snapshot_between_20_hours_and_7_days(self):
        trail = [(300, 100, 1), (100, 1800, 30000), (30, 1950, 45000), (5, 1990, 49000)]
        # 300 h is older than 7 days, 5 h is too fresh: 100 h it is, 200 gained in 4.1667 days
        self.assertEqual(self.cells(trail)[1], 0.968)  # (200 + 50) / (50 * (4.1667 + 1))
        self.assertEqual(self.cells(trail)[3], 4800.0)  # 20 000 views in 4.1667 days

    def test_stability_is_the_median_over_the_top_and_empty_without_a_median(self):
        self.assertEqual(self.cells(median=10000)[4], 0.2)     # one hit carries the channel: 10 000 of 50 000
        self.assertEqual(self.cells(median=50000)[4], 1.0)     # every upload pulls like the top one
        self.assertEqual(self.cells(median=0)[4], 0.0)
        self.assertEqual(self.cells(views=0, median=0)[4], None)  # no views at all: nothing to divide

    def test_a_new_top_video_has_no_pace(self):
        snapshot = {"subs": 2000, "age": 40, "top_views": 50000, "top_published_at": "2026-10-01T00:00:00Z"}
        trail = [(self.T - timedelta(hours=48), 1900, 40000, self.TOP)]
        self.assertEqual(finder.heat_cells(snapshot, self.T, trail)[3], None)

    def test_the_constants_switch_the_trend_and_the_cap_off(self):
        with mock.patch.object(finder, "HEAT_DAYS", 0):
            self.assertEqual(self.cells([(48, 1600, 40000)]), [1.0, None, 25.0, None, None])
        with mock.patch.object(finder, "HEAT_CAP", 1.0):
            self.assertEqual(self.cells([(48, 1600, 40000)], views=10 ** 7)[0], 1.0)

    def test_the_sheets_show_heat_after_the_star_and_score_is_untouched(self):
        with closing(sqlite3.connect(self.db)) as con, con:
            finder.prepare(con)
            for hours, subs, views in ((26, 1900, 40000), (0, 2000, 50000)):
                at = NOW - timedelta(hours=hours)
                con.execute("INSERT INTO runs (run_at, complete) VALUES (?, 1)", (finder.stamp(at),))
                con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title,"
                            " top_published_at, source, white, videos, oldest_at) VALUES (?, 'C_h', ?, ?, ?, ?, 't', ?, ?, NULL, 1, ?)",
                            (finder.stamp(at), url("C_h"), subs, finder.stamp(NOW - timedelta(days=40)), views,
                             "2026-09-01T00:00:00Z", finder.FROM_SEARCH, finder.stamp(NOW - timedelta(days=40))))
        self.assertTrue(finder.write_table(self.folder))
        book = dict(self.book())
        head, row = book[TAB_NAMES[0]][0], book[TAB_NAMES[0]][1]
        self.assertEqual(head[:URL], ["Score", "*", *HEAT_HEADER])
        self.assertEqual(row[:2], [50, None])  # 2000 / 40: the score is what it was
        lifetime = 2000 / 40
        momentum = (100 + lifetime) / (lifetime * (26 / 24 + 1))
        self.assertEqual(row[2:URL], [float("%.3g" % momentum), float("%.3g" % momentum), 25.0, float("%.3g" % (10000 / (26 / 24))), None])  # no median stored
        self.assertEqual(book[finder.label(finder.stamp(NOW))][1][2:URL], row[2:URL])  # the run's own sheet agrees
        older = book[finder.label(finder.stamp(NOW - timedelta(hours=26)))][1]
        self.assertEqual(older[2:URL], [0.842, None, 21.1, None, None])  # as of that run, nothing earlier: no trend, 40 000 / 1900 views a subscriber


def upload(views, likes=None, days=10, duration=3600):
    """One item of top_video's "seen": a video of `views` and `likes` that came out `days` days before NOW and lasts `duration` seconds."""
    when = finder.stamp(NOW - timedelta(days=days))
    return ("v", "t", when, views, likes, duration)


class BotReasonTest(unittest.TestCase):
    """bot_reason: the rules H1 (dead subscribers), H2 (bought likes) and H3 (bought views), read from the uploads."""

    def reason(self, seen, subs=5000, views=None):
        seen = [(str(n), *item[1:]) for n, item in enumerate(seen)]  # every upload gets its own id
        return finder.bot_reason(subs, views, seen, NOW)

    def test_h2a_one_video_with_1000_views_and_more_than_15_percent_likes(self):
        self.assertEqual(self.reason([upload(1000, 151, 3)]), "купленные лайки")
        self.assertIsNone(self.reason([upload(1000, 150, 3)]))      # exactly 15 %: not more
        self.assertIsNone(self.reason([upload(999, 151, 3)]))       # under 1000 views one video is no proof
        self.assertIsNone(self.reason([upload(1000, 151, 2.99)]))   # under 3 days old: the likes have not settled
        self.assertEqual(self.reason([upload(1000, 151, 3)], subs=500), "купленные лайки")  # any size of channel

    def test_h2b_two_videos_with_100_views_and_more_than_15_percent_likes_three_for_a_small_channel(self):
        two = [upload(100, 16, 3), upload(100, 16, 4)]
        self.assertEqual(self.reason(two, subs=1000), "купленные лайки")
        self.assertIsNone(self.reason(two, subs=999))                                     # a small channel needs three
        self.assertEqual(self.reason([*two, upload(100, 16, 5)], subs=999), "купленные лайки")
        self.assertIsNone(self.reason(two[:1], subs=1000))
        self.assertIsNone(self.reason([upload(100, 15, 3), upload(100, 15, 4)], subs=1000))   # 15 % exactly
        self.assertIsNone(self.reason([upload(99, 16, 3), upload(99, 16, 4)], subs=1000))     # under 100 views
        self.assertIsNone(self.reason([upload(100, 16, 3), upload(100, 16, 2.9)], subs=1000))  # one is under 3 days

    def test_h2c_likes_at_least_twice_the_views_from_10_likes(self):
        self.assertEqual(self.reason([upload(5, 10, 3)]), "купленные лайки")
        self.assertIsNone(self.reason([upload(4, 9, 3)]))          # under 10 likes
        self.assertIsNone(self.reason([upload(6, 11, 3)]))         # less than twice the views
        self.assertIsNone(self.reason([upload(5, 10, 2.9)]))

    def test_h3_half_of_the_views_and_20000_of_them_sit_on_big_old_videos_without_likes(self):
        cold = lambda days: [upload(5000, 4, days)] * 4
        self.assertEqual(self.reason(cold(8)), "купленные просмотры")
        self.assertIsNone(self.reason(cold(6)))                                   # under 7 days old
        self.assertIsNone(self.reason(cold(8)[:3]))                               # 15000 views: under 20000
        self.assertIsNone(self.reason([upload(5000, 5, 8)] * 4))  # 1 like in 1000: not under
        self.assertIsNone(self.reason([upload(4999, 0, 8)] * 4))  # under 5000 views each
        warm = upload(40000, 4000, 8)                                              # a healthy video holds most of the views
        self.assertIsNone(self.reason([*cold(8), warm]))
        self.assertEqual(self.reason([*cold(8), upload(20000, 100, 8)]), "купленные просмотры")  # exactly a half
        self.assertIsNone(self.reason([upload(5000, None, 8)] * 4))  # hidden likes are skipped

    def test_h1_subscribers_who_do_not_watch(self):
        old = lambda *views: [upload(v, None, 7) for v in views]
        self.assertEqual(self.reason(old(150, 150, 150, 150, 150), subs=1000, views=900), "мёртвые подписчики")
        self.assertIsNone(self.reason(old(150, 150, 150, 150, 150), subs=999, views=900))   # a channel under 1000 never gets H1
        self.assertIsNone(self.reason(old(150, 150, 150, 150, 10000), subs=1000, views=900))   # the best video: 10 times the subscribers
        self.assertEqual(self.reason(old(150, 150, 150, 150, 9999), subs=1000, views=900), "мёртвые подписчики")
        self.assertIsNone(self.reason(old(150, 150, 150, 150), subs=1000, views=900))        # four old videos only
        self.assertIsNone(self.reason([*old(150, 150, 150, 150), upload(150, None, 1)], subs=1000, views=900))  # the fifth is new
        self.assertIsNone(self.reason(old(200, 200, 200, 200, 200), subs=1000, views=900))   # median: 20 % exactly
        self.assertEqual(self.reason(old(199, 199, 199, 199, 199), subs=1000, views=900), "мёртвые подписчики")
        self.assertIsNone(self.reason(old(150, 150, 150, 150, 150), subs=1000, views=None))   # no channel views
        self.assertEqual(self.reason(old(150, 150, 150, 150, 150), subs=1000, views=1500), "мёртвые подписчики")  # twice the listed views
        self.assertIsNone(self.reason(old(150, 150, 150, 150, 150), subs=1000, views=1501))   # views from elsewhere (Shorts, deleted videos)
        self.assertIsNone(self.reason([upload(150, None, 6.99)] * 5, subs=1000, views=900))

    def test_what_cannot_be_judged_is_ignored(self):
        liked = upload(1000, 500, 3)
        self.assertIsNone(self.reason([upload(1000, 500, 3, duration=1199)]))                 # under 20 minutes
        self.assertEqual(self.reason([upload(1000, 500, 3, duration=1200)]), "купленные лайки")
        self.assertIsNone(self.reason([(liked[0], "t", "not a date", *liked[3:])]))            # an unreadable date
        self.assertIsNone(self.reason([(liked[0], "t", None, *liked[3:])]))
        self.assertIsNone(self.reason([(liked[0], "t", "2026-10-04T00:00:00", *liked[3:])]))   # no time zone
        self.assertIsNone(self.reason([upload(1000, None, 3)]))                                # hidden likes
        self.assertIsNone(self.reason([]))

    def test_the_first_rule_that_hits_names_it(self):
        cold = [upload(5000, 4, 8)] * 4
        self.assertEqual(self.reason([*cold, upload(1000, 200, 8)]), "купленные лайки")  # H2 before H3
        self.assertEqual(self.reason([*[upload(150, None, 8)] * 5, upload(1000, 200, 8)], subs=1000, views=2000), "купленные лайки")  # and before H1
        self.assertEqual(self.reason([*cold, *[upload(150, None, 8)] * 5], subs=1000, views=21000), "купленные просмотры")  # H3 before H1

    def test_h1_and_h3_count_every_listed_upload_the_shorter_ones_too(self):
        # Soft Music, 1040 subscribers: 26 videos of 20+ minutes hold 5074 views (the median 45), 6 shorter ones 5686; the channel 10721
        long = [upload(v, None, 8) for v in (*[10] * 12, 45, 45, *[400] * 11, 464)]
        short = [*[upload(948, None, 8, duration=600)] * 5, upload(946, None, 8, duration=600)]
        self.assertEqual(sum(item[3] for item in long), 5074)
        self.assertEqual(self.reason([*long, *short], subs=1040, views=10721), "мёртвые подписчики")  # 10721 is under twice the 10760 listed
        self.assertIsNone(self.reason(long, subs=1040, views=10721))  # the views of the Shorts are not listed here: over twice the 5074
        cold = [upload(5000, 4, 8)] * 4
        self.assertIsNone(self.reason([*cold, upload(30000, 100, 8, duration=600)]))  # a shorter video holds 60 % of the listed views
        self.assertEqual(self.reason([*cold, upload(20000, 100, 8, duration=600)]), "купленные просмотры")  # exactly a half

    def test_h3_boundaries(self):
        cold = [upload(5000, 4, 8)] * 4
        self.assertEqual(self.reason([upload(5000, 4, 7)] * 4), "купленные просмотры")                 # exactly 7 days old
        self.assertIsNone(self.reason([upload(4999, 0, 8)] * 5))                                       # under 5000 views each
        self.assertIsNone(self.reason([upload(19999, 0, 8)]))                                          # 19999 are under 20000
        self.assertIsNone(self.reason([*cold, upload(20001, 100, 8)]))                                 # a half of the listed views, less one
        self.assertIsNone(self.reason([*cold, upload(100000, 5000, 1)]))                               # a young hit counts in the share
        self.assertEqual(self.reason([upload(10000, 9, 8)] * 2), "купленные просмотры")                # 9 in 10000: under 1 in 1000

    def test_h1_median_of_an_even_count_and_young_videos(self):
        old = lambda *views: [upload(v, None, 7) for v in views]
        self.assertIsNone(self.reason(old(100, 100, 100, 300, 300, 300), subs=1000, views=1500))        # (100 + 300) / 2 = 200: not under
        self.assertEqual(self.reason(old(100, 100, 100, 250, 300, 300), subs=1000, views=1500), "мёртвые подписчики")  # 175
        self.assertEqual(self.reason([*old(150, 150, 150, 150, 150), *[upload(400, None, 1)] * 6], subs=1000, views=900),
                         "мёртвые подписчики")                                                          # young videos are not in the median
        self.assertIsNone(self.reason([*old(150, 150, 150, 150, 150), upload(50000, None, 1)], subs=1000, views=900))  # a young hit is the best


class LeftOutBotTest(unittest.TestCase):
    """left_out and the bot verdict: a reason hides, "" (judged clean) shows, NULL (never judged) goes by the old rule of
    MIN_VIEWS_PER_SUB views per subscriber, until fill_bots has read the channel. Under BOT_VIEWS_PER_SUB views a subscriber and
    the "*" (more subscribers than top-video views) hide a channel whatever the verdict and whatever its age (owner, 2026-10-26)."""

    @staticmethod
    def hidden(bot="absent", views=1000, subs=100, top=10 ** 6, age=10):
        s = {"run_at": finder.stamp(NOW), "first_video_at": finder.stamp(NOW - timedelta(days=age)), "shorts": 0, "videos": 5,
             "top_views": top, "subs": subs, "channel_views": views}
        if bot != "absent":
            s["bot"] = bot
        return finder.left_out(s)

    def test_a_reason_hides_the_channel_whatever_its_views(self):
        self.assertTrue(self.hidden("купленные лайки", views=10 ** 9))

    def test_a_clean_verdict_shows_the_channel_with_enough_views(self):
        self.assertFalse(self.hidden("", views=1000))

    def test_no_verdict_goes_by_the_old_rule(self):
        self.assertEqual(finder.MIN_VIEWS_PER_SUB, 50)
        self.assertTrue(self.hidden(None, views=4999, subs=100))
        self.assertFalse(self.hidden(None, views=5000, subs=100))   # exactly 50 a subscriber stays
        self.assertFalse(self.hidden(None, views=None))             # an unknown count is no reason
        self.assertTrue(self.hidden(views=4999, subs=100))          # a dict that carries no verdict at all is a never-judged one

    def test_under_10_views_a_subscriber_hides_a_channel_whatever_its_verdict(self):
        self.assertEqual(finder.BOT_VIEWS_PER_SUB, 10)
        for bot in ("", True, False, None, "absent"):
            with self.subTest(bot=bot):
                self.assertTrue(self.hidden(bot, views=999, subs=100))    # 9.99 a subscriber
        self.assertFalse(self.hidden("", views=1000, subs=100))           # exactly 10 stays
        self.assertFalse(self.hidden(False, views=1000, subs=100))
        self.assertFalse(self.hidden("", views=None))                     # an unknown count is no reason

    def test_the_star_hides_a_channel_of_any_age(self):
        self.assertTrue(self.hidden("", top=99, subs=100, age=10))        # young (until 2026-10-26 only old channels were hidden)
        self.assertTrue(self.hidden("", top=99, subs=100, age=89))
        self.assertTrue(self.hidden("", top=99, subs=100, age=90))
        self.assertTrue(self.hidden("", top=99, subs=100, age=400))
        self.assertFalse(self.hidden("", top=100, subs=100, age=10))      # as many views as subscribers: no star
        self.assertFalse(self.hidden("", top=None, age=400))              # unknown views: no star

    def test_a_dict_without_channel_views_is_no_bot(self):
        self.assertFalse(finder.left_out({"run_at": finder.stamp(NOW), "first_video_at": finder.stamp(NOW), "shorts": 0, "videos": 5,
                                          "top_views": 100, "subs": 100}))

    def live(self, subs, views, top, age=10):
        """A channel of the live Sheet of 2026-10-26 that the rules of 2026-10-23 let through: judged clean ("")."""
        return self.hidden("", views=views, subs=subs, top=top, age=age)

    def test_live_countrygoldradiochannel_one_video_with_5_views_is_hidden(self):
        self.assertTrue(self.live(1240, 5, 5))

    def test_live_gratia25_1_point_1_views_a_subscriber_is_hidden(self):
        self.assertTrue(self.live(30500, 33550, 40000))                   # the top video holds more than the subscribers: only the views rule

    def test_live_nyjmusical_4_point_1_views_a_subscriber_is_hidden(self):
        self.assertTrue(self.live(1020, 4182, 3000))

    def test_live_quietsorrowmusic_6_point_9_views_a_subscriber_is_hidden(self):
        self.assertTrue(self.live(1390, 9591, 5000))

    def test_live_nvnation_z7c_9_point_3_views_a_subscriber_is_hidden(self):
        self.assertTrue(self.live(3350, 31155, 10000))

    def test_live_outlawrapnationoutlaw_best_video_of_1037_views_for_1730_subscribers_is_hidden_young_or_old(self):
        for age in (10, 200):
            self.assertTrue(self.live(1730, 30000, 1037, age=age), age)  # 17 views a subscriber: only the star rule

    def test_the_four_real_channels_of_the_review_of_2026_10_22_stay(self):
        for per_sub in (11, 20, 39):                                       # 11 to 39 views a subscriber, the best video above the subscribers
            self.assertFalse(self.live(2000, 2000 * per_sub, 5000), per_sub)


class BotBatchTest(unittest.TestCase):
    """bot_batch: subscribers who arrive in a batch, with hardly any views behind them, between two measures 48 hours or more apart."""

    @staticmethod
    def trail(*points):
        """(hours before NOW, subscribers, channel views, long videos) as the (time, ...) measures bot_batch reads, oldest first."""
        return [(NOW - timedelta(hours=h), subs, views, videos[0] if videos else None) for h, subs, views, *videos in points]

    def hit(self, *points, min_subs=50):
        return finder.bot_batch(self.trail(*points), min_subs)

    def test_60_subscribers_on_1000_views_over_48_hours_is_a_batch(self):
        self.assertTrue(self.hit((48, 1000, 50000, 10), (0, 1060, 51000, 10)))
        self.assertFalse(self.hit((48, 1000, 50000, 10), (0, 1060, 51300, 10)))   # 5 per 100 views is the line: 60 on 1300 is under it
        self.assertTrue(self.hit((48, 1000, 50000, 10), (0, 1060, 51200, 10)))    # 60 on 1200: exactly 5 per 100
        self.assertFalse(self.hit((47, 1000, 50000, 10), (0, 1060, 51000, 10)))   # 47 hours is too close
        self.assertFalse(self.hit((48, 1000, 50000, 10), (0, 1049, 50000, 10)))   # under 50 subscribers

    def test_views_that_fell_and_videos_that_were_deleted_are_no_batch(self):
        self.assertFalse(self.hit((48, 1000, 50000, 10), (0, 1060, 49000, 10)))   # the counter fell
        self.assertTrue(self.hit((48, 1000, 50000, 10), (0, 1060, 50000, 10)))    # not moved: 60 subscribers for nothing
        self.assertFalse(self.hit((48, 1000, 50000, 10), (0, 1060, 51000, 9)))    # a video less
        self.assertTrue(self.hit((48, 1000, 50000, 10), (0, 1060, 51000, 11)))
        self.assertTrue(self.hit((48, 1000, 50000, None), (0, 1060, 51000, 9)))   # unknown counts do not rule it out
        self.assertFalse(self.hit((48, 1000, None), (0, 1060, 51000)))             # views unknown: no judgement
        self.assertFalse(self.hit((48, 1000, 50000), (0, 1060, None)))

    def test_the_rounding_of_the_api_sets_the_step(self):
        # 12,300 subscribers: YouTube shows 3 digits, so a step of 100; 5 steps = 500
        self.assertFalse(self.hit((48, 12300, 100000, 50), (0, 12799, 100000, 50)))
        self.assertTrue(self.hit((48, 12300, 100000, 50), (0, 12800, 100000, 50)))
        self.assertFalse(self.hit((48, 999, 1000), (0, 1048, 1000)))   # 49 over 999
        self.assertTrue(self.hit((48, 999, 1000), (0, 1049, 1000)))    # base 999: no rounding yet, the floor of 50 holds

    def test_a_small_channel_needs_30(self):
        points = ((48, 400, 10000), (0, 430, 10400))
        self.assertTrue(self.hit(*points, min_subs=30))
        self.assertFalse(self.hit(*points, min_subs=50))
        self.assertFalse(self.hit((48, 400, 10000), (0, 429, 10000), min_subs=30))

    def test_the_base_is_the_newest_measure_that_is_48_hours_old(self):
        # against the 100 h measure +60 on +500 would be a batch, against the 50 h one it is +30
        self.assertFalse(self.hit((100, 1000, 50000), (50, 1030, 50000), (24, 1040, 50200), (0, 1060, 50500)))
        self.assertTrue(self.hit((100, 1000, 50000), (50, 1030, 50000), (0, 1100, 50500)))   # +70 on +500 over 50 hours

    def test_any_measure_of_the_last_60_days_may_be_the_hit(self):
        self.assertTrue(self.hit((1100, 1000, 50000), (1052, 1060, 51000), (0, 1060, 51000)))   # 46 days back: still held against it
        self.assertFalse(self.hit((2500, 1000, 50000), (2452, 1060, 51000), (0, 1060, 51000)))  # 102 days back
        self.assertFalse(self.hit((2500, 1000, 50000)))
        self.assertFalse(finder.bot_batch([], 50))

    def test_a_measure_exactly_60_days_before_the_newest_still_counts(self):
        self.assertTrue(self.hit((62 * 24, 1000, 50000), (60 * 24, 1060, 51000), (0, 1060, 51000)))

    def test_subscribers_that_fell_are_no_batch(self):
        self.assertFalse(self.hit((48, 1000, 50000, 10), (0, 940, 50000, 10)))

    def test_the_step_of_the_rounding_comes_from_the_older_count(self):
        # 99,900 subscribers have a step of 100: 5 steps = 500, whatever digits the new count has
        self.assertTrue(self.hit((48, 99900, 100000, 50), (0, 100400, 100000, 50)))
        self.assertFalse(self.hit((48, 99900, 100000, 50), (0, 100399, 100000, 50)))


class BotRuleTest(unittest.TestCase):
    """bot_rule: the verdict on ONE measure (a snapshot or a `small` row): None = clean, "?" = unknown, else the rule's name."""

    STAR = "подписчиков больше, чем просмотров у лучшего видео («*»)"

    @staticmethod
    def rule(subs=1000, views=20000, top=5000, bot="", batch=False):
        return finder.bot_rule({"subs": subs, "channel_views": views, "top_views": top, "bot": bot}, batch)

    def test_the_rows_own_rule_comes_first(self):
        self.assertEqual(self.rule(bot="купленные лайки", views=1, top=1, batch=True), "купленные лайки")
        self.assertEqual(self.rule(bot="мало просмотров на подписчика", top=1), "мало просмотров на подписчика")

    def test_then_the_views_the_star_and_the_batch_in_that_order(self):
        self.assertEqual(self.rule(views=9999, top=1, batch=True), "мало просмотров на подписчика")
        self.assertEqual(self.rule(top=999, batch=True), self.STAR)
        self.assertEqual(self.rule(batch=True), "подписчики пачкой")
        self.assertIsNone(self.rule())

    def test_the_edges_are_10_views_a_subscriber_and_as_many_top_views_as_subscribers(self):
        self.assertEqual(self.rule(views=9999), "мало просмотров на подписчика")
        self.assertIsNone(self.rule(views=10000))
        self.assertEqual(self.rule(top=999), self.STAR)
        self.assertIsNone(self.rule(top=1000))

    def test_an_empty_or_missing_rule_of_the_row_is_no_verdict(self):
        self.assertIsNone(self.rule(bot=""))
        self.assertEqual(self.rule(bot=None, views=50000), "?")  # never judged: H1-H3 never ran on it, so it is unknown ...
        self.assertEqual(self.rule(bot=None, views=100), "мало просмотров на подписчика")  # ... but the views, the star and the batch still catch it
        self.assertEqual(self.rule(bot=None, views=100000, top=1), self.STAR)
        self.assertEqual(self.rule(bot=None, views=100000, batch=True), "подписчики пачкой")

    def test_a_row_no_rule_has_judged_goes_by_the_old_50_views_a_subscriber_as_the_tabs_do(self):
        self.assertEqual(self.rule(bot=None, views=49999), "мало просмотров на подписчика")
        self.assertIsNone(self.rule(bot="", views=49999))  # judged clean: only the 10 a subscriber of every row

    def test_unknown_top_views_are_no_star(self):
        self.assertIsNone(self.rule(top=None))

    def test_a_row_with_unknown_channel_views_that_nothing_else_catches_is_unknown_not_clean(self):
        self.assertEqual(self.rule(views=None), "?")
        self.assertEqual(self.rule(views=None, top=None), "?")  # nothing known at all: still unknown
        self.assertEqual(self.rule(views=None, top=1), self.STAR)
        self.assertEqual(self.rule(views=None, batch=True), "подписчики пачкой")
        self.assertEqual(self.rule(views=None, bot="купленные лайки"), "купленные лайки")


class BotsSheetTest(unittest.TestCase):
    """bots_sheet: the tab «Стали ботами», worked out from the history of `snapshots` and `small`: channels that were clean at
    one measure and caught at a later one."""

    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.addCleanup(self.con.close)
        finder.prepare(self.con)

    @staticmethod
    def cid(name):
        return "UC" + name * 22

    @staticmethod
    def at(days):
        return finder.stamp(NOW - timedelta(days=days))

    def day(self, days):
        return finder.label(self.at(days))[:10]

    def snap(self, name, days, subs, views=50000, top=10 ** 6, bot="", videos=5):
        """A snapshot of channel `name`, `days` days before NOW; clean unless `views`, `top` or `bot` say otherwise."""
        self.con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, videos, channel_views, bot)"
                         " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (self.at(days), self.cid(name), url(self.cid(name)), subs, self.at(20), top, videos, views, bot))

    def small(self, name, days, subs, views=50000, top=None, bot=None, videos=None):
        """A `small` row (a deep read has `videos`, `top` and a `bot` verdict; a plain measure has none of them)."""
        self.con.execute("INSERT INTO small (run_at, channel_id, url, subs, channel_views, created, videos, top_views, bot)"
                         " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (self.at(days), self.cid(name), url(self.cid(name)), subs, views, self.at(20), videos, top, bot))

    def sheet(self, banned=()):
        return finder.bots_sheet(self.con, finder.banned_test(banned))

    def rows(self, banned=()):
        return self.sheet(banned)[2][1:]

    def test_the_tab_has_its_name_widths_and_the_approved_header(self):
        self.assertEqual(self.sheet(), ("Стали ботами", finder.BOTS_WIDTHS, [finder.BOTS_HEAD]))
        self.assertEqual(finder.BOTS_HEAD, ["Ссылка на канал", "Когда был нормальным", "Когда стал ботом", "Какое правило поймало",
                                            "Подписчики тогда", "Подписчики сейчас"])
        self.assertEqual(finder.BOTS_WIDTHS, [45, 16, 16, 40, 14, 14])
        self.assertEqual(finder.BOTS_TAB, ("bots", "Стали ботами"))

    def test_a_channel_clean_then_caught_is_listed_with_the_dates_the_rule_and_the_subscribers_then_and_now(self):
        self.snap("A", 5, 1500, views=50000)
        self.snap("A", 3, 1600, views=60000)        # the last clean measure (the views grow with the subscribers: no batch)
        self.snap("A", 1, 1700, views=8000)         # 4.7 views a subscriber: caught
        self.snap("A", 0, 1750, views=8500)
        self.assertEqual(self.rows(), [[url(self.cid("A")), self.day(3), self.day(1), "мало просмотров на подписчика", 1600, 1750]])

    def test_each_rule_is_named_the_row_s_own_the_views_the_star_and_the_batch(self):
        self.snap("B", 4, 1500)
        self.snap("B", 1, 1500, bot="мёртвые подписчики")
        self.snap("S", 4, 1500)
        self.snap("S", 1, 1500, top=1499)
        self.snap("P", 4, 1000, views=50000)
        self.snap("P", 1, 1060, views=51000)        # 60 subscribers on 1000 views in 3 days
        self.assertEqual({r[0]: r[3] for r in self.rows()},
                         {url(self.cid("B")): "мёртвые подписчики",
                          url(self.cid("S")): "подписчиков больше, чем просмотров у лучшего видео («*»)",
                          url(self.cid("P")): "подписчики пачкой"})

    def test_a_measure_the_old_50_rule_hid_was_not_normal(self):
        self.snap("H", 4, 1000, views=30000, bot=None)  # never judged, 30 views a subscriber: hidden by the old rule then
        self.snap("H", 1, 1000, views=30000, bot="купленные лайки")
        self.assertEqual(self.rows(), [])

    def test_a_snapshot_no_rule_has_judged_is_never_the_last_normal_one(self):
        # the cloud DB: every snapshot before 2026-10-23 has bot NULL and fill_bots judges only the latest one; nothing about
        # the channel changed, so it was not "normal until the day it was caught"
        for days in (8, 6, 4, 2):
            self.snap("N", days, 1500, views=100000, bot=None)
        self.snap("N", 0, 1500, views=100000, bot="купленные лайки")   # the same numbers, now judged
        self.assertEqual(self.rows(), [])
        self.snap("N", 9, 1500)                          # a judged clean one before them: that is the last normal measure
        self.assertEqual(self.rows(), [[url(self.cid("N")), self.day(9), self.day(0), "купленные лайки", 1500, 1500]])

    def test_a_small_row_whose_videos_were_not_read_is_unknown_not_normal(self):
        self.small("M", 4, 300, views=20000)  # a plain measure: no top views, so the «*» could not be seen
        self.small("M", 1, 310, views=21000, top=200, bot="", videos=3)
        self.assertEqual(self.rows(), [])

    def test_a_channel_caught_from_its_first_measure_was_never_normal_and_is_not_listed(self):
        for days in (5, 3, 1):
            self.snap("B", days, 1500, bot="купленные лайки")
        self.assertEqual(self.rows(), [])

    def test_a_channel_that_turned_clean_again_stays_listed(self):
        self.snap("C", 6, 1500)
        self.snap("C", 4, 1500, bot="купленные лайки")
        self.snap("C", 0, 1500)                      # clean once more: the history does not change
        self.assertEqual(self.rows(), [[url(self.cid("C")), self.day(6), self.day(4), "купленные лайки", 1500, 1500]])

    def test_the_first_catch_after_a_clean_measure_counts_not_a_later_one(self):
        self.snap("C", 8, 1500, bot="купленные лайки")
        self.snap("C", 6, 1400)
        self.snap("C", 5, 1450)
        self.snap("C", 3, 1480, top=100)
        self.snap("C", 2, 1490)
        self.snap("C", 1, 1500, bot="мёртвые подписчики")
        self.assertEqual(self.rows(), [[url(self.cid("C")), self.day(5), self.day(3),
                                        "подписчиков больше, чем просмотров у лучшего видео («*»)", 1450, 1500]])

    def test_a_measure_with_unknown_channel_views_is_not_a_clean_one(self):
        self.snap("D", 5, 1500, views=None)
        self.snap("D", 1, 1500, bot="купленные лайки")
        self.assertEqual(self.rows(), [])
        self.snap("D", 6, 1500)                     # an earlier clean one: listed, with the last CLEAN date, not the unknown one
        self.assertEqual(self.rows(), [[url(self.cid("D")), self.day(6), self.day(1), "купленные лайки", 1500, 1500]])

    def test_a_small_channel_is_listed_from_its_small_rows(self):
        self.small("E", 4, 200, videos=3, top=900, bot="")   # deep reads: only a measure whose videos were read can be normal
        self.small("E", 2, 230, views=5000, videos=3, top=900, bot="")
        self.small("E", 0, 260, views=1000, videos=3, top=900, bot="")   # 3.8 views a subscriber: caught on the deep read
        self.assertEqual(self.rows(), [[url(self.cid("E")), self.day(2), self.day(0), "мало просмотров на подписчика", 230, 260]])

    def test_a_small_channel_needs_a_batch_of_30_not_50(self):
        self.small("F", 3, 400, views=10000, videos=3, top=5000, bot="")
        self.small("F", 1, 430, views=10100, videos=3, top=5000, bot="")  # 30 subscribers on 100 views
        self.snap("G", 3, 400, views=10000)
        self.snap("G", 1, 430, views=10100)          # the same on a snapshot: under 50
        self.assertEqual([r[0] for r in self.rows()], [url(self.cid("F"))])
        self.assertEqual(self.rows()[0][3], "подписчики пачкой")

    def test_a_batch_is_judged_inside_one_table_as_the_tabs_hide(self):
        self.small("T", 4, 900, views=20000, videos=3, top=5000, bot="")
        self.snap("T", 1, 1100, views=20300)         # +200 subscribers on +300 views since the small row: a batch only if the two tables were one trail
        self.assertEqual(self.rows(), [])

    def test_a_batch_with_a_video_gone_or_with_unknown_views_is_no_batch(self):
        self.snap("V", 8, 1000, views=50000, videos=10)
        self.snap("V", 1, 1060, views=51000, videos=9)   # 60 subscribers on 1000 views, but a long video was deleted
        self.snap("W", 8, 1000, views=50000, videos=10)
        self.snap("W", 1, 1060, views=51000, videos=10)  # the same without the deleted video
        self.snap("X", 8, 1000, views=50000)
        self.snap("X", 4, 1000, views=None)
        self.snap("X", 1, 1060, views=None)              # unknown views are not 0 views
        self.assertEqual([r[0] for r in self.rows()], [url(self.cid("W"))])

    def test_the_dates_are_the_local_days_of_the_owner_not_the_utc_ones(self):
        self.addCleanup(time.tzset)                      # after the environment is back
        for days_back, bot in ((6, ""), (5, "купленные лайки")):
            when = datetime(2026, 10, 7 - days_back + 1, 20, 30, tzinfo=timezone.utc)  # 20:30 UTC is already the next day at UTC+7
            self.snap("L", (NOW - when) / timedelta(days=1), 1500, bot=bot)
        self.assertEqual(self.con.execute("SELECT run_at FROM snapshots ORDER BY run_at").fetchone()[0][:10], "2026-10-02")
        with mock.patch.dict(os.environ, {"TZ": "Asia/Saigon"}):
            time.tzset()
            self.assertEqual(self.rows(), [[url(self.cid("L")), "2026-10-03", "2026-10-04", "купленные лайки", 1500, 1500]])

    def test_a_ban_by_handle_is_checked_against_the_link_of_the_newest_measure(self):
        self.snap("A", 3, 1500)
        self.snap("A", 1, 1500, bot="купленные лайки")
        self.con.execute("UPDATE snapshots SET url = 'https://www.youtube.com/@Lofi' WHERE run_at = ?", (self.at(1),))  # the older link has no handle
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.rows(banned=["@lofi"]), [])

    def test_a_channel_that_grew_from_small_to_big_is_one_history(self):
        self.small("H", 4, 900, views=20000, videos=3, top=5000, bot="")
        self.snap("H", 1, 1100, views=800)           # a snapshot now, 0.7 views a subscriber
        self.assertEqual(self.rows(), [[url(self.cid("H")), self.day(4), self.day(1), "мало просмотров на подписчика", 900, 1100]])

    def test_a_banned_channel_is_left_out(self):
        for name in "AB":
            self.snap(name, 3, 1500)
            self.snap(name, 1, 1500, bot="купленные лайки")
        self.assertEqual([r[0] for r in self.rows(banned=[self.cid("A")])], [url(self.cid("B"))])
        self.assertEqual([r[0] for r in self.rows(banned=["https://www.youtube.com/channel/" + self.cid("B")])], [url(self.cid("A"))])

    def test_the_rows_are_sorted_by_the_day_the_channel_became_a_bot_newest_first_then_by_link(self):
        for name, caught in (("Q", 2), ("P", 2), ("R", 1), ("S", 3)):
            self.snap(name, 6, 1500)
            self.snap(name, caught, 1500, bot="купленные лайки")
        self.assertEqual([r[0] for r in self.rows()], [url(self.cid(n)) for n in "RPQS"])

    def test_the_rows_are_read_in_the_order_of_the_runs_not_of_the_inserts(self):
        self.snap("A", 1, 1700, views=8000)          # a merge of databases may insert the newest row first
        self.snap("A", 3, 1600, views=60000)
        self.snap("A", 0, 1750, views=8500)
        self.assertEqual(self.rows(), [[url(self.cid("A")), self.day(3), self.day(1), "мало просмотров на подписчика", 1600, 1750]])

    def test_the_link_is_the_one_of_the_newest_measure(self):
        self.snap("A", 3, 1500)
        self.snap("A", 1, 1500, bot="купленные лайки")
        self.con.execute("UPDATE snapshots SET url = 'https://www.youtube.com/@new' WHERE run_at = ?", (self.at(1),))
        self.assertEqual(self.rows()[0][0], "https://www.youtube.com/@new")


class SmallMathTest(unittest.TestCase):
    """The pure functions behind the tab «До монеты»: a small channel's age, growth, the rising rule and the leader video."""

    def growth(self, trail, subs=140, views=9000, age=20):
        """small_growth at NOW; trail: (age of the measure, subs, views)."""
        return finder.small_growth([(NOW - d, s, v) for d, s, v in trail], NOW, subs, views, age)

    def test_age_counts_from_creation_and_an_old_channel_from_its_first_long_video(self):
        at = lambda days: finder.stamp(NOW - timedelta(days=days))
        self.assertEqual(finder.small_age(at(20), None, NOW), 20)
        self.assertEqual(finder.small_age(at(20), at(5), NOW), 20)    # young: the first video does not matter
        self.assertEqual(finder.small_age(at(100), at(30), NOW), 30)  # old (90 days or more): from its first long video
        self.assertEqual(finder.small_age(at(100), None, NOW), 100)   # old, first video unknown yet: from creation
        self.assertEqual(finder.small_age(finder.stamp(NOW - timedelta(hours=5)), None, NOW), 1)

    def test_growth_over_the_pace_of_the_channel(self):
        # 40 subscribers in 2 days = 20 a day; its own pace 140 / 20 = 7 a day. Views: 4000 in 2 days = 2000 a day; pace 9000 / 20 = 450
        trail = [(timedelta(days=2), 100, 5000)]
        self.assertEqual(self.growth(trail), (20.0, 2.86, 2000, 4.44))
        self.assertTrue(finder.small_rising(self.growth(trail)))
        self.assertEqual(self.growth(trail + [(timedelta(0), 140, 9000)]), (20.0, 2.86, 2000, 4.44))  # the current measure is never its own baseline

    def test_the_baseline_is_the_oldest_measure_between_20_hours_and_7_days(self):
        self.assertIsNone(self.growth([(timedelta(hours=19), 100, 5000)]))  # too fresh
        self.assertIsNone(self.growth([]))
        self.assertIsNotNone(self.growth([(timedelta(hours=20), 100, 5000)]))
        self.assertIsNone(self.growth([(timedelta(days=8), 100, 5000)]))  # too old
        trail = [(timedelta(days=8), 1, 1), (timedelta(days=6), 80, 3000), (timedelta(days=2), 120, 7000)]
        self.assertEqual(self.growth(trail)[:2], (10.0, 1.43))  # 60 in 6 days against the pace of 7

    def test_losing_views_is_no_gain_and_missing_views_leave_the_views_empty(self):
        trail = [(timedelta(days=2), 100, 5000)]
        self.assertEqual(self.growth(trail, views=4000), (20.0, 2.86, 0, 0.0))  # YouTube took spam views away
        self.assertEqual(self.growth(trail, subs=90)[:2], (0.0, 0.0))            # lost subscribers: not below 0
        self.assertEqual(self.growth(trail, views=None), (20.0, 2.86, None, None))
        self.assertEqual(self.growth([(timedelta(days=2), 100, None)]), (20.0, 2.86, None, None))
        self.assertTrue(finder.small_rising(self.growth(trail, views=None)))  # the subscribers rule works alone

    def test_no_pace_no_rise(self):
        self.assertEqual(self.growth([(timedelta(days=1), 0, 0)], subs=0, views=0), (0.0, None, 0, None))
        self.assertEqual(self.growth([(timedelta(days=1), 0, 0)], subs=3, views=0)[2:], (0, None))

    def test_rising_needs_a_floor_and_a_rise_by_subscribers_or_by_views(self):
        rising = finder.small_rising
        self.assertFalse(rising(None))
        self.assertTrue(rising((5.0, 2.0, None, None)))      # exactly on both limits
        self.assertFalse(rising((4.9, 9.0, 0, 0.0)))         # too few a day
        self.assertFalse(rising((9.0, 1.9, 0, 0.0)))         # not fast for its own pace
        self.assertFalse(rising((0.0, None, None, None)))
        self.assertTrue(rising((0.0, None, 250, 2.0)))       # the views alone
        self.assertFalse(rising((0.0, None, 249, 9.0)))
        self.assertFalse(rising((0.0, 0.0, 900, 1.9)))
        with mock.patch.object(finder, "SMALL_MIN_SUBS_A_DAY", 3):
            self.assertTrue(rising((3.0, 2.0, None, None)))

    def test_leader_is_the_video_with_the_most_views_gained_a_day(self):
        rows = [(NOW - timedelta(days=1), "A", "Tit A", "2026-10-01T00:00:00Z", 100),
                (NOW, "A", "Tit A", "2026-10-01T00:00:00Z", 700),                                   # +600 in a day
                (NOW, "B", "Tit B", finder.stamp(NOW - timedelta(hours=12)), 200)]                  # new: 200 in half a day = 400
        self.assertEqual(finder.small_leader(rows), ("A", "Tit A", "2026-10-01", 600))
        rows[2] = (NOW, "B", "Tit B", finder.stamp(NOW - timedelta(hours=12)), 400)                  # 800 a day: B takes over
        self.assertEqual(finder.small_leader(rows), ("B", "Tit B", finder.stamp(NOW - timedelta(hours=12))[:10], 800))

    def test_leader_reads_only_the_newest_read_and_the_oldest_base_in_the_window(self):
        old = "2026-09-01T00:00:00Z"
        rows = [(NOW - timedelta(days=9), "X", "gone", old, 1),
                (NOW - timedelta(days=8), "Z", "Tit Z", old, 10 ** 6),   # not in the newest read: ignored
                (NOW - timedelta(days=3), "A", "Tit A", old, 100),
                (NOW - timedelta(days=1), "A", "Tit A", old, 400),
                (NOW - timedelta(hours=5), "A", "Tit A", old, 650),      # too fresh to be a base
                (NOW, "A", "Tit A", old, 700),                           # 600 in 3 days from the oldest base: 200 a day
                (NOW, "X", "gone", old, 5000)]                           # first read 9 days ago: no base, 5000 views over 36 days: 138 a day
        self.assertEqual(finder.small_leader(rows), ("A", "Tit A", "2026-09-01", 200))
        self.assertEqual(finder.small_leader([(NOW, "X", "gone", "2026-09-01T03:00:00Z", 9000)]), ("X", "gone", "2026-09-01", 250))  # 9000 views / 36 days

    def test_leader_rules_for_odd_rows(self):
        new = lambda minutes: finder.stamp(NOW - timedelta(minutes=minutes))
        self.assertIsNone(finder.small_leader([]))
        self.assertIsNone(finder.small_leader([(NOW, "A", "t", "not a date", 100), (NOW, "B", "t", None, 100)]))  # unreadable dates are skipped
        bad = [(NOW - timedelta(days=1), "A", "t", None, 100), (NOW, "A", "t", None, 700)]  # a base read does not save an unreadable date
        self.assertIsNone(finder.small_leader(bad))
        self.assertEqual(finder.small_leader([*bad, (NOW, "B", "t", new(60 * 24), 50)])[0], "B")
        self.assertEqual(finder.small_leader([(NOW, "A", "t", new(1), 10)])[3], 240)  # a video under an hour old counts as an hour old: 10 / (1/24)
        tie = [(NOW, "A", "first", new(60 * 24), 100), (NOW, "B", "second", new(60 * 24), 100)]
        self.assertEqual(finder.small_leader(tie)[0], "A")  # the first of a tie
        down = [(NOW - timedelta(days=1), "A", "t", new(60 * 48), 500), (NOW, "A", "t", new(60 * 48), 300)]
        self.assertIsNone(finder.small_leader(down))        # views taken away: no negative rate, and a rate of 0 is no leader

    def test_two_flat_videos_have_no_leader(self):
        old = "2026-09-01T00:00:00Z"
        flat = [(NOW - timedelta(days=1), "A", "t", old, 100), (NOW, "A", "t", old, 100), (NOW, "B", "t", old, 0)]  # A gained nothing, B has no views
        self.assertIsNone(finder.small_leader(flat))
        self.assertEqual(finder.small_leader([*flat, (NOW, "C", "t", old, 40)])[0], "C")  # one view or more a day is a leader


class SmallRunTest(RunCase):
    """run() keeps the channels under MIN_SUBS (found by the phrase, then watched) in `small`, never in `snapshots`,
    measures them again every run, and reads the long videos of up to SMALL_DEEP_MAX of them."""

    def setUp(self):
        super().setUp()
        self.fake = FakeAPI(search={("t", None): search_page([])})

    def add(self, name, subs=500, views=30000, created=None, dates=(5, 2)):
        """A channel with two long videos: v_<name> (the one the phrase finds, 700 views) and w_<name> (300 views)."""
        cid = "C_" + name
        self.fake.channels[cid] = channel(cid, subs, "UU_" + name, title=name, views=views, created=created)
        self.fake.videos["v_" + name] = video("v_" + name, cid, "PT1H30M", views=700, published=ago(dates[0]))
        self.fake.videos["w_" + name] = video("w_" + name, cid, "PT1H", views=300, title="second " + name, published=ago(dates[1]))
        self.fake.playlists[("UULF_" + name, None)] = page([ago(d) for d in dates], ids=["v_" + name, "w_" + name])

    def find(self, *names, phrase="t"):
        """What the phrase finds from now on (a phrase that was searched is searched again only days later)."""
        self.fake.search[(phrase, None)] = search_page(["v_" + name for name in names])

    def grow(self, name, subs, views):
        self.fake.channels["C_" + name]["statistics"].update(subscriberCount=str(subs), viewCount=str(views))

    def small(self, where="1"):
        return self.query("SELECT * FROM small WHERE %s ORDER BY run_at, channel_id" % where)

    def read(self, now, deep=1, phrases=("t",), **kwargs):
        """One run at `now` that may read the long videos of `deep` small channels; returns the playlists it asked for."""
        self.fake.calls.clear()
        with mock.patch.object(finder, "SMALL_DEEP_MAX", deep):
            self.run_finder(phrases, now, **kwargs)
        return self.fake.playlists_requested()

    def test_small_channel_stored_not_snapshotted(self):
        self.add("small")
        self.find("small")
        stats = self.run_finder(["t"], NOW)
        self.assertEqual(self.small(), [{
            "run_at": finder.stamp(NOW), "channel_id": "C_small", "url": url("C_small"), "title": "small", "subs": 500,
            "channel_views": 30000, "created": finder.stamp(datetime.fromisoformat(ago(10))), "videos": None,
            "oldest_at": None, "shorts": None, "top_views": None, "top_published_at": None, "bot": None}])
        self.assertEqual(self.query("SELECT * FROM snapshots"), [])  # a snapshot would count as an anomaly everywhere
        self.assertEqual(self.query("SELECT run_at, channel_id, keyword FROM small_finds"),
                         [{"run_at": finder.stamp(NOW), "channel_id": "C_small", "keyword": "t"}])
        self.assertEqual(stats["small"], {"watched": 1, "rising": 0, "deep": 0})
        self.assertEqual(self.fake.playlists_requested(), [])  # SMALL_DEEP_MAX is 0 here

    def test_small_channel_remeasured_next_run(self):
        self.add("small")
        self.find("small")
        self.run_finder(["t"], NOW)
        self.find()  # the phrase finds nothing any more
        self.grow("small", 560, 60000)
        self.fake.calls.clear()
        stats = self.run_finder(["t"], LATER)
        self.assertEqual(self.fake.ids_requested("channels"), ["C_small"])
        self.assertEqual([(r["run_at"], r["subs"], r["channel_views"]) for r in self.small()],
                         [(finder.stamp(NOW), 500, 30000), (finder.stamp(LATER), 560, 60000)])
        self.assertEqual(self.query("SELECT run_at FROM small_finds"), [{"run_at": finder.stamp(NOW)}])  # run 2: no phrase found it
        self.assertEqual(stats["small"], {"watched": 1, "rising": 1, "deep": 0})  # 30000 views a day against its pace of 5454

    def test_a_channel_with_a_snapshot_never_goes_to_small(self):
        self.add("x", subs=1200)
        self.find("x")
        self.run_finder(["t"], NOW)
        self.assertEqual((set(self.snapshots()), self.small()), ({"C_x"}, []))
        self.grow("x", 900, 40000)  # fewer than 1000 now, and it is checked again as a stored channel
        stats = self.run_finder(["t"], LATER)
        self.assertEqual((self.small(), stats["small"]), ([], {"watched": 0, "rising": 0, "deep": 0}))

    def test_deep_read_rising_first_and_capped(self):
        self.add("rise")
        self.add("flat")
        self.find("flat", "rise")  # the flat one comes first in the answer of channels.list
        self.run_finder(["t"], NOW)
        self.find()
        self.grow("rise", 560, 60000)  # 30000 views a day over a pace of 5454: rising
        self.grow("flat", 505, 30100)  # 100 views and 5 subscribers a day: not
        with self.assertLogs("finder", level="INFO") as logs:
            asked = self.read(LATER, deep=1)
        self.assertEqual(asked, ["UULF_rise"])
        self.assertIn("До монеты: под наблюдением 2, растут 1, видео прочитаны у 1", [r.getMessage() for r in logs.records])
        row = self.small("run_at = '%s' AND channel_id = 'C_rise'" % finder.stamp(LATER))[0]
        self.assertEqual((row["videos"], row["oldest_at"], row["shorts"], row["top_views"], row["top_published_at"]),
                         (2, finder.stamp(datetime.fromisoformat(ago(5))), 0, 700, ago(5)))
        self.assertEqual(self.query("SELECT run_at, channel_id, video_id, title, published_at, views FROM small_videos ORDER BY video_id"),
                         [{"run_at": finder.stamp(LATER), "channel_id": "C_rise", "video_id": "v_rise", "title": "v_rise",
                           "published_at": ago(5), "views": 700},
                          {"run_at": finder.stamp(LATER), "channel_id": "C_rise", "video_id": "w_rise", "title": "second rise",
                           "published_at": ago(2), "views": 300}])
        self.assertIsNone(self.small("channel_id = 'C_flat' AND run_at = '%s'" % finder.stamp(LATER))[0]["videos"])

    def test_deep_read_keeps_the_likes_and_seconds_of_each_video_and_the_bot_reason_of_the_channel(self):
        self.add("liked")
        self.add("plain")
        self.fake.videos["v_liked"]["statistics"].update(viewCount="700", likeCount="1400")  # twice the views, 5 days old
        self.find("liked", "plain")
        self.read(NOW, deep=5)
        self.assertEqual([(r["channel_id"], r["bot"]) for r in self.small()], [("C_liked", "купленные лайки"), ("C_plain", "")])
        self.assertEqual(self.query("SELECT video_id, likes, duration FROM small_videos ORDER BY video_id"),
                         [{"video_id": "v_liked", "likes": 1400, "duration": 5400}, {"video_id": "v_plain", "likes": None, "duration": 5400},
                          {"video_id": "w_liked", "likes": None, "duration": 3600}, {"video_id": "w_plain", "likes": None, "duration": 3600}])
        self.assertEqual(self.query("SELECT * FROM small_out"), [])  # a bot is not put out: it is measured again and hidden for BOT_DAYS

    def test_deep_read_goes_to_the_newest_found_unread_channel_then_to_the_longest_unread_one(self):
        self.add("a")
        self.add("b")
        self.find("a")
        self.read(NOW, deep=0)
        self.find("b", phrase="u")  # a new phrase, so that the second run searches
        self.read(LATER, deep=0, phrases=("t", "u"))
        self.find(phrase="u")
        day = lambda n: NOW + timedelta(days=n)
        # neither was read: b was found later, so b; then a is the only unread one; then b (read a day ago) before a (read just now)
        self.assertEqual([self.read(day(n)) for n in (2, 3, 4)], [["UULF_b"], ["UULF_a"], ["UULF_b"]])

    def test_deep_read_old_channel_goes_out(self):
        self.add("old", created=ago(300), dates=(5, 250))  # created 300 days ago, its first long video is 250 days old
        self.find("old")
        self.assertEqual(self.read(NOW), ["UULF_old"])
        self.assertEqual(self.query("SELECT * FROM small_out"),
                         [{"channel_id": "C_old", "run_at": finder.stamp(NOW), "why": "не подходит"}])
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM small_videos"), [{"n": 0}])
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(finder.small_watch(con, NOW - timedelta(days=finder.MAX_AGE_DAYS), NOW), [])
        self.find()
        self.fake.calls.clear()
        stats = self.run_finder(["t"], LATER)
        self.assertEqual((self.fake.ids_requested("channels"), stats["small"]["watched"]), ([], 0))  # not asked about any more

    def test_deep_read_sends_ta_and_black_listed_channels_out(self):
        self.add("ta")
        self.add("bl")
        self.fake.videos["w_ta"] = video("w_ta", "C_ta", "PT1H", views=300, language="hi", published=ago(2))
        self.fake.videos["w_bl"] = video("w_bl", "C_bl", "PT1H", views=900, title="XMAS mix", published=ago(2))  # the top video
        self.find("ta", "bl")
        self.read(NOW, deep=5, ta=ta_list("язык: hi"), blacklist=["xmas"])
        self.assertEqual(self.query("SELECT channel_id, why FROM small_out ORDER BY channel_id"),
                         [{"channel_id": "C_bl", "why": "чёрный список"}, {"channel_id": "C_ta", "why": "ЦА"}])
        self.assertEqual(len(self.small()), 2)  # both were measured; no video of either is kept
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM small_videos"), [{"n": 0}])

    def test_deep_read_refusal_keeps_rows(self):
        for name in "abc":
            self.add(name)
        self.find("a", "b", "c")
        self.fake.playlists[("UULF_b", None)] = ("error", 403, "quotaExceeded")
        with self.assertLogs("finder", level="WARNING") as logs:
            asked = self.read(NOW, deep=5)
        self.assertEqual(asked, ["UULF_a", "UULF_b"])  # the refusal of the second read stops the reads: c is not asked about
        self.assertEqual([r["channel_id"] for r in self.small()], ["C_a", "C_b", "C_c"])  # the run's rows stay
        self.assertEqual([r["videos"] for r in self.small()], [2, None, None])  # the read before the refusal is kept
        self.assertEqual({r["video_id"] for r in self.query("SELECT video_id FROM small_videos")}, {"v_a", "w_a"})
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])  # and the run goes on to the end
        self.assertTrue((self.folder / "last_ok.txt").exists())
        self.assertTrue(any(r.levelno == logging.WARNING and "До монеты" in r.getMessage() for r in logs.records))

    def test_one_failed_read_skips_the_channel_and_errors_in_a_row_stop_the_reads(self):
        for name in "abc":
            self.add(name)
        self.find("a", "b", "c")
        self.fake.playlists[("UULF_a", None)] = ("error", 500, "backendError")
        self.fake.playlists[("UULF_b", None)] = ("error", 500, "backendError")
        with mock.patch.object(finder, "CRAWL_ERRORS_IN_A_ROW", 3), self.assertLogs("finder", level="WARNING") as logs:
            self.assertEqual(self.read(NOW, deep=5), ["UULF_a", "UULF_b", "UULF_c"])  # two failures: skipped, c is read
        self.assertEqual([r.getMessage() for r in logs.records],
                         ["До монеты: видео канала не прочитаны: %s (backendError); иду дальше" % url(c) for c in ("C_a", "C_b")])
        self.assertEqual({r["video_id"] for r in self.query("SELECT video_id FROM small_videos")}, {"v_c", "w_c"})
        self.assertEqual(self.query("SELECT * FROM small_out"), [])  # a failed read puts nothing out
        with mock.patch.object(finder, "CRAWL_ERRORS_IN_A_ROW", 2), self.assertLogs("finder", level="WARNING") as logs:
            self.assertEqual(self.read(LATER, deep=5), ["UULF_a", "UULF_b"])  # still unread, before c; two errors stop it
        self.assertIn("До монеты: чтение видео остановлено (backendError), прочитано у 0 каналов", logs.records[-1].getMessage())

    def test_only_errors_in_a_row_stop_the_reads(self):
        for name in "abcde":
            self.add(name)
        self.find("a", "b", "c", "d", "e")
        for name in "acd":
            self.fake.playlists[("UULF_" + name, None)] = ("error", 500, "backendError")
        with mock.patch.object(finder, "CRAWL_ERRORS_IN_A_ROW", 2), self.assertLogs("finder", level="WARNING"):
            # a fails, b is read (the count starts again), c and d fail in a row: that stops it before e
            self.assertEqual(self.read(NOW, deep=9), ["UULF_a", "UULF_b", "UULF_c", "UULF_d"])
        self.assertEqual({r["channel_id"] for r in self.query("SELECT channel_id FROM small_videos")}, {"C_b"})

    def test_a_put_out_channel_found_again_is_not_stored_or_read(self):
        self.add("old", created=ago(300), dates=(5, 250))
        self.find("old")
        self.assertEqual(self.read(NOW), ["UULF_old"])
        self.find("old", phrase="u")  # a new phrase searches again and finds it again
        self.assertEqual(self.read(LATER, deep=5, phrases=("t", "u")), [])
        self.assertEqual([r["run_at"] for r in self.small()], [finder.stamp(NOW)])  # no new row
        self.assertEqual(self.query("SELECT run_at FROM small_finds"), [{"run_at": finder.stamp(NOW)}])

    def test_small_turns_big(self):
        self.add("kid")
        self.find("kid")
        self.run_finder(["t"], NOW)
        self.find()
        self.grow("kid", 1200, 90000)
        stats = self.run_finder(["t"], LATER)
        self.assertEqual([r["run_at"] for r in self.small()], [finder.stamp(NOW)])  # no new row of `small`
        self.assertEqual(set(self.snapshots(LATER)), {"C_kid"})  # it went the way of the anomalies
        self.assertEqual(stats["small"], {"watched": 0, "rising": 0, "deep": 0})
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(finder.small_watch(con, NOW - timedelta(days=finder.MAX_AGE_DAYS), NOW), [])

    def test_a_watched_channel_over_1000_that_is_no_anomaly_leaves_the_watch_list(self):
        self.add("kid")
        self.add("err")
        self.find("kid", "err")
        self.run_finder(["t"], NOW)
        self.find()
        for name in ("kid", "err"):
            self.grow(name, 1200, 90000)
        self.fake.videos["w_kid"] = video("w_kid", "C_kid", "PT1H", views=900, title="XMAS mix", published=ago(2))  # the top video is black-listed
        self.fake.playlists[("UULF_err", None)] = ("error", 500, "backendError")  # not checked this time: it may still turn out an anomaly
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["t"], LATER, blacklist=["xmas"])
        self.assertEqual(self.snapshots(LATER), {})
        self.assertEqual(self.query("SELECT * FROM small_out"),
                         [{"channel_id": "C_kid", "run_at": finder.stamp(LATER), "why": "больше 1000"}])
        with closing(sqlite3.connect(self.db)) as con:
            self.assertEqual(finder.small_watch(con, LATER - timedelta(days=finder.MAX_AGE_DAYS), LATER), ["C_err"])

    def test_an_old_channel_that_nobody_read_is_watched_for_a_week_only(self):
        for name in ("a", "b", "c"):
            self.add(name, created=ago(300), dates=(5, 250))
        self.find("a", "b", "c")
        self.run_finder(["t"], NOW)  # SMALL_DEEP_MAX is 0: nobody reads their videos
        self.find()
        day = lambda n: NOW + timedelta(days=n)
        self.assertEqual(self.run_finder(["t"], day(1))["small"]["watched"], 3)
        self.assertEqual(self.run_finder(["t"], day(8))["small"]["watched"], 0)  # a week without a recent first video: dropped, nothing is asked
        self.assertEqual(self.fake.ids_requested("channels")[-3:], ["C_a", "C_b", "C_c"])  # the last time (day 1)

    def test_deep_read_takes_an_old_unread_channel_before_a_young_unread_one(self):
        self.add("young")
        self.add("old", created=ago(300), dates=(5, 250))
        self.find("young", "old")  # the young one comes first in the answer of channels.list
        self.assertEqual(self.read(NOW, deep=1), ["UULF_old"])  # one call usually sends an old channel out

    def test_a_channel_read_less_than_20_hours_ago_is_not_read_again(self):
        self.add("a")
        self.find("a")
        with mock.patch.object(finder, "RUN_EVERY_HOURS", 0):  # as the cloud restarts a run that crashed
            self.assertEqual(self.read(NOW, deep=5), ["UULF_a"])
            self.assertEqual(self.read(NOW + timedelta(hours=3), deep=5), [])  # 3 hours: nothing new to learn for about 3 units
            self.assertEqual(self.read(NOW + timedelta(hours=20), deep=5), ["UULF_a"])  # 20 hours after the read: due again
        self.assertEqual(len(self.small()), 3)  # every run still measures it

    def test_a_crash_while_a_title_is_stored_skips_that_channel_and_the_run_goes_on(self):
        self.add("big", subs=2000)
        self.add("bad")
        self.add("good")
        self.fake.videos["w_bad"] = video("w_bad", "C_bad", "PT1H", views=300, title="mix \ud83c", published=ago(2))  # sqlite cannot store a lone surrogate
        self.find("big", "bad", "good")
        with mock.patch.object(finder, "SMALL_DEEP_MAX", 5), mock.patch.object(finder, "fill_shorts", wraps=finder.fill_shorts) as shorts, \
                self.assertLogs("finder", level="ERROR") as logs:
            stats = self.run_finder(["t"], NOW)
        self.assertEqual([r.getMessage() for r in logs.records], ["До монеты: сбой на канале %s, иду дальше" % url("C_bad")])
        shorts.assert_called_once()  # the rest of the run (fill_shorts, the crawl, the push) was reached
        self.assertTrue(stats["table"])
        self.assertEqual(set(self.snapshots()), {"C_big"})
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])
        self.assertEqual({r["channel_id"] for r in self.query("SELECT channel_id FROM small_videos")}, {"C_good"})  # bad: nothing kept
        self.assertEqual([(r["channel_id"], r["videos"]) for r in self.small()], [("C_bad", None), ("C_good", 2)])
        self.assertEqual(stats["small"], {"watched": 2, "rising": 0, "deep": 1})

    def test_a_crash_in_the_small_channels_never_stops_the_run(self):
        self.add("big", subs=2000)
        self.find("big")
        with mock.patch.object(finder, "measure_small", side_effect=RuntimeError("boom")), self.assertLogs("finder", level="ERROR") as logs:
            stats = self.run_finder(["t"], NOW)
        self.assertEqual([r.getMessage() for r in logs.records], ["До монеты: сбой, прогон идёт дальше"])
        self.assertEqual((stats["small"], stats["anomalies"], bool(stats["table"])), ({}, 1, True))

    def test_the_workbook_tab_shows_a_rising_channel_with_its_leader_video_as_a_link(self):
        self.add("rise")
        self.find("rise")
        self.read(NOW)  # run 1 reads its videos: v_rise has 700 views
        self.find()
        self.grow("rise", 560, 60000)  # 30000 views a day over a pace of 60000 / 11 = 5454: rising
        self.fake.videos["v_rise"]["statistics"]["viewCount"] = "2700"  # +2000 a day since the first read
        self.read(LATER)
        rows = dict(self.book())[SMALL_NAME]
        # score 560 / 11 days / sqrt(2 videos) = 36.0; 60 subscribers a day over a pace of 560 / 11 = 50.9
        self.assertEqual(rows, [finder.SMALL_HEAD,
                                [36.0, url("C_rise"), 560, 60.0, 1.18, 30000, 5.5, 11, 2, "v_rise", ago(5)[:10], 2000, 107, "t",
                                 finder.label(finder.stamp(NOW))[:10]]])
        with zipfile.ZipFile(self.folder / finder.TABLE) as z:
            sheet = ET.fromstring(z.read("xl/worksheets/sheet8.xml"))  # the phrases, suggestions, «Все каналы», four tabs, then this one
        self.assertEqual(sheet.find(".//m:c[@r='J2']/m:f", NS).text, 'HYPERLINK("https://www.youtube.com/watch?v=v_rise","v_rise")')

    def test_small_watch_lists_young_unlisted_small_channels_by_first_seen(self):
        self.store(("C_big", 3000, 10, None, "поиск"))
        at = lambda days: finder.stamp(NOW - timedelta(days=days))
        # (first seen, channel, created, oldest_at of its later row)
        channels = [(20, "C_young", 20, None), (15, "C_old_first_video_long_ago", 200, at(120)),
                    (10, "C_old_unread", 200, None), (8, "C_old_recent_video", 200, at(30)),
                    (100, "C_old_unread_for_100_days", 200, None), (5, "C_out", 20, None), (5, "C_big", 20, None)]
        with closing(sqlite3.connect(self.db)) as con, con:
            for seen, cid, created, oldest in channels:
                for days, oldest_at in ((seen, None), (1, oldest)):
                    con.execute("INSERT INTO small (run_at, channel_id, url, subs, created, oldest_at) VALUES (?, ?, ?, 5, ?, ?)",
                                (at(days), cid, url(cid), at(created), oldest_at))
            con.execute("INSERT INTO small_out VALUES ('C_out', ?, 'ЦА')", (at(1),))
            # C_old_unread was first seen 10 days ago and nobody has seen its first video in all that time: dropped after a week
            self.assertEqual(finder.small_watch(con, NOW - timedelta(days=90), NOW), ["C_young", "C_old_recent_video"])
            con.execute("UPDATE small SET run_at = ? WHERE channel_id = 'C_old_unread' AND run_at = ?", (at(6), at(10)))  # seen 6 days ago instead
            self.assertEqual(finder.small_watch(con, NOW - timedelta(days=90), NOW), ["C_young", "C_old_recent_video", "C_old_unread"])


class LinkCellTest(unittest.TestCase):
    """A cell that shows a text and opens an address: a HYPERLINK formula in the Google Sheet and in the workbook."""

    def setUp(self):
        self.LINK = finder.Link("https://www.youtube.com/watch?v=V1", 'He said "hi" & <left>')

    def test_the_google_sheet_gets_a_formula_with_the_quotes_doubled_in_the_address_and_in_the_text(self):
        self.assertEqual(finder.sheets_cell(self.LINK),
                         '=HYPERLINK("https://www.youtube.com/watch?v=V1";"He said ""hi"" & <left>")')
        self.assertEqual(finder.sheets_cell(self.LINK, "General"), finder.sheets_cell(self.LINK, "0.0"))
        self.assertEqual(finder.sheets_cell(finder.Link('https://x.y/"q', "t")), '=HYPERLINK("https://x.y/""q";"t")')
        self.assertEqual(finder.sheets_cell(self.LINK, "@"), 'He said "hi" & <left>')  # a text column keeps what it is given, as ever

    def test_the_workbook_gets_the_formula_and_the_text_as_its_value(self):
        cell = ET.fromstring(finder.xlsx_cell("B2", self.LINK))
        self.assertEqual((cell.get("r"), cell.get("t")), ("B2", "str"))
        self.assertEqual(cell.find("f").text, 'HYPERLINK("https://www.youtube.com/watch?v=V1","He said ""hi"" & <left>")')
        self.assertEqual(cell.find("v").text, 'He said "hi" & <left>')

    def test_the_sheet_splits_the_arguments_with_the_separator_of_its_locale_and_the_workbook_with_a_comma(self):
        """The live Sheet is ru_RU: a "," there gave #ERROR!. The xlsx formula grammar is English whatever the locale."""
        self.assertEqual(finder.SHEET_ARG_SEP, ";")
        link = finder.Link("https://x.y/a", "t")
        self.assertEqual(finder.sheets_cell(link), '=HYPERLINK("https://x.y/a";"t")')
        self.assertEqual(ET.fromstring(finder.xlsx_cell("A1", link)).find("f").text, 'HYPERLINK("https://x.y/a","t")')
        with mock.patch.object(finder, "SHEET_ARG_SEP", ","):  # the constant is the only place the Sheet's separator lives
            self.assertEqual(finder.sheets_cell(link), '=HYPERLINK("https://x.y/a","t")')

    def test_a_link_survives_write_xlsx(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.xlsx"
            finder.write_xlsx(path, [("S", [10], [["h"], [self.LINK]])])
            self.assertEqual(read_xlsx(path), [("S", [["h"], ['He said "hi" & <left>']])])


class SmallSheetTest(unittest.TestCase):
    """small_sheet: the tab «До монеты», worked out from the tables `small`, `small_videos`, `small_finds` and `small_out`."""

    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.addCleanup(self.con.close)
        finder.prepare(self.con)

    @staticmethod
    def cid(name):
        return "UC" + name * 22

    @staticmethod
    def at(days):
        return finder.stamp(NOW - timedelta(days=days))

    def measure(self, name, days, subs, views, created=10, deep=None, shorts=0, top=700, bot=None):
        """A row of `small`: channel `name` seen `days` days before NOW, created `created` days before NOW; `deep`: its long
        videos, when the run read them (then `shorts` and the views of the `top` video are those the read found, and `bot`
        is the rule that hit)."""
        self.con.execute("INSERT INTO small (run_at, channel_id, url, title, subs, channel_views, created, videos, oldest_at, shorts,"
                         " top_views, top_published_at, bot) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (self.at(days), self.cid(name), url(self.cid(name)), name, subs, views, self.at(created), deep,
                          deep and self.at(created - 1), deep and shorts, deep and top, deep and self.at(5), bot))

    def video(self, name, days, vid, views, published):
        self.con.execute("INSERT INTO small_videos (run_at, channel_id, video_id, title, published_at, views) VALUES (?, ?, ?, ?, ?, ?)",
                         (self.at(days), self.cid(name), vid, "Tit " + vid, self.at(published), views))

    def sheet(self, banned=()):
        return finder.small_sheet(self.con, finder.banned_test(banned))

    def links(self, banned=()):
        return [row[1] for row in self.sheet(banned)[2][1:]]

    def fill(self):
        """A: rises and has its videos read today; J: rises, its videos were read yesterday; B: flat; C: a bot (its read found
        bought likes); D: now a snapshot; E: put out; F: banned; G: measured once; H: not measured in the newest run; U: rises,
        but no run has read its videos."""
        self.measure("A", 1, 100, 5000)
        self.measure("A", 0, 140, 9000, deep=3)
        self.video("A", 1, "V1", 100, 5)
        self.video("A", 0, "V1", 700, 5)
        self.video("A", 0, "V2", 200, 0.5)  # new: 200 views in half a day = 400 a day
        self.con.executemany("INSERT INTO small_finds VALUES (?, ?, ?)", [(self.at(1), self.cid("A"), "lofi"),
                                                                           (self.at(1), self.cid("A"), "chill"),
                                                                           (self.at(0), self.cid("A"), "lofi")])
        self.measure("J", 1, 100, 5000, deep=4)
        self.measure("J", 0, 140, 9000)  # a run that did not read its videos: the read of the day before still tells
        self.video("J", 1, "V3", 300, 3)
        self.measure("B", 1, 100, 5000)
        self.measure("B", 0, 101, 5100)
        self.measure("C", 1, 60, 1000)
        self.measure("C", 0, 100, 2000, deep=3, bot="купленные лайки")
        for name, videos in (("D", 3), ("E", 3), ("F", 2)):
            self.measure(name, 1, 100, 5000)
            self.measure(name, 0, 140, 9000, deep=videos)
        self.measure("U", 1, 100, 5000)
        self.measure("U", 0, 140, 9000)
        self.con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at) VALUES (?, ?, ?, 1200, ?)",
                         (self.at(0), self.cid("D"), url(self.cid("D")), self.at(10)))
        self.con.execute("INSERT INTO small_out VALUES (?, ?, 'ЦА')", (self.cid("E"), self.at(0)))
        self.measure("G", 0, 140, 9000)
        self.measure("H", 2, 100, 5000)
        self.measure("H", 1, 140, 9000)

    def test_only_the_channels_that_rise_stand_on_it_with_every_cell_worked_out(self):
        self.fill()
        name, widths, rows = self.sheet(banned=[self.cid("F")])
        self.assertEqual((name, widths, rows[0]), ("До монеты", finder.SMALL_WIDTHS, finder.SMALL_HEAD))
        # A: age 10, score 140 / 10 / sqrt(3) = 8.1; +40 subscribers over a pace of 14 a day, +4000 views over 900; V1 gains 600 a day
        # J: score 140 / 10 / sqrt(4) = 7.0; its videos are those of yesterday's read: V3 had 300 views in the 2 days since it came out
        self.assertEqual(rows[1:], [
            [8.1, url(self.cid("A")), 140, 40.0, 2.86, 4000, 4.44, 10, 3,
             finder.Link("https://www.youtube.com/watch?v=V1", "Tit V1"), self.at(5)[:10], 600, 64, "chill, lofi",
             finder.label(self.at(1))[:10]],
            [7.0, url(self.cid("J")), 140, 40.0, 2.86, 4000, 4.44, 10, 4,
             finder.Link("https://www.youtube.com/watch?v=V3", "Tit V3"), self.at(3)[:10], 150, 64, "",
             finder.label(self.at(1))[:10]]])
        self.assertEqual(len(finder.SMALL_HEAD), 15)

    def test_a_flat_channel_a_bot_a_snapshotted_one_a_put_out_one_a_banned_one_and_one_measure_are_not_on_it(self):
        self.fill()
        self.assertEqual(self.links(), [url(self.cid(n)) for n in "FAJ"])  # F is on it unless banned (and first: 2 videos); H was not measured today, U never read
        self.assertEqual(self.links(banned=[self.cid("F")]), [url(self.cid(n)) for n in "AJ"])

    def test_no_channel_rises_the_tab_is_its_header_only_even_without_any_small_row(self):
        self.assertEqual(self.sheet(), ("До монеты", finder.SMALL_WIDTHS, [finder.SMALL_HEAD]))
        self.measure("B", 1, 100, 5000)
        self.measure("B", 0, 101, 5100)
        self.measure("G", 0, 140, 9000)
        self.assertEqual(self.sheet()[2], [finder.SMALL_HEAD])

    def test_a_channel_without_views_is_ranked_by_subscribers_and_has_empty_views_cells(self):
        self.measure("N", 1, 100, None)
        self.measure("N", 0, 140, None, deep=2)
        row = self.sheet()[2][1]
        self.assertEqual(row[2:9], [140, 40.0, 2.86, None, None, 10, 2])
        self.assertEqual((row[9:12], row[12]), ([None, None, None], None))  # no leader video, no views per subscriber

    def test_a_channel_with_no_subscribers_does_not_divide_by_zero(self):
        self.measure("Z", 1, 0, 1000)
        self.measure("Z", 0, 0, 3000, deep=2)  # 2000 views a day over a pace of 300: the views rule alone
        row = self.sheet()[2][1]
        self.assertEqual((row[0], row[2], row[5], row[12]), (0.0, 0, 2000, None))

    def test_the_rows_are_sorted_by_score_then_by_subscribers(self):
        for name, subs, created in (("R", 300, 20), ("Q", 100, 5), ("P", 200, 10)):  # scores 15, 20, 20
            self.measure(name, 1, subs - 40, 5000, created=created)
            self.measure(name, 0, subs, 20000, created=created, deep=1)
        self.assertEqual(self.links(), [url(self.cid(n)) for n in "PQR"])

    def test_the_help_says_that_only_channels_with_read_videos_stand_on_it_and_names_the_rules_of_the_owner(self):
        help = finder.COLUMN_HELP["small"]
        self.assertIn("Канал, чьи видео ещё ни разу не читались, на вкладку не попадает.", help["Всего видео"][1])
        self.assertEqual(help["Всего видео"][2], "Всегда заполнено.")
        self.assertEqual(help["Видео-лидер прироста"][2], "Пусто, если ни одно длинное видео канала не набрало просмотров с прошлого чтения.")
        how = help["Просмотров на подписчика"][1]
        self.assertIn("Каналов, где Shorts больше, чем видео, тоже нет.", how)
        self.assertTrue(how.endswith(
            " Меньше 10 просмотров канала на подписчика — канал не показывается (BOT_VIEWS_PER_SUB=10, решение владельца 26.10.2026)."
            " Канала со «*» нет на вкладках, в любом возрасте (решение владельца 26.10.2026; до этого только старые): "
            "у него подписчиков больше, чем просмотров у лучшего видео."))

    def test_a_rising_channel_whose_videos_no_run_has_read_is_not_on_it(self):
        self.measure("U", 1, 100, 5000)
        self.measure("U", 0, 140, 9000)
        self.assertEqual(self.sheet()[2], [finder.SMALL_HEAD])  # the read of its videos is the only check of TA, titles, a first video, 270+
        self.con.execute("UPDATE small SET videos = 2 WHERE channel_id = ? AND run_at = ?", (self.cid("U"), self.at(1)))  # read yesterday
        self.assertEqual(self.links(), [url(self.cid("U"))])

    def test_a_bot_rule_hides_a_rising_channel_for_60_days_and_a_batch_of_subscribers_on_few_views_hides_it_too(self):
        # T: 30 subscribers on 400 views in 2 days (7.5 per 100 views); T2 the same on 4000 views; W: flagged 61 days ago, F: flagged yesterday
        for name, views in (("T", 400), ("T2", 4000)):
            self.measure(name, 2, 100, 10000, created=40)
            self.measure(name, 0, 130, 10000 + views, created=40, deep=2)
        self.measure("W", 61, 100, 5000, bot="купленные лайки", deep=1)
        self.measure("F", 1, 100, 5000, bot="купленные лайки", deep=1)
        self.measure("W", 1, 100, 5000)
        for name in "WF":
            self.measure(name, 0, 140, 9000, deep=2)
        self.assertEqual(sorted(self.links()), sorted(url(self.cid(n)) for n in ("T2", "W")))

    def test_the_old_rule_of_50_views_per_subscriber_does_not_stand_in_for_a_small_channel(self):
        """A deep read always judges a small channel (its bot is a reason or ""); a row with none (NULL) is no verdict, and no stopgap."""
        for name, bot in (("N", None), ("C", "")):
            self.measure(name, 1, 100, 1000)
            self.measure(name, 0, 140, 1400, deep=3, bot=bot)  # 10 views a subscriber
        self.assertEqual(sorted(self.links()), sorted(url(self.cid(n)) for n in "NC"))

    def test_a_batch_of_subscribers_needs_30_for_a_small_channel_and_no_video_gone(self):
        self.measure("U", 2, 100, 10000, created=40)
        self.measure("U", 0, 129, 10000, created=40, deep=2)  # 29 subscribers on no views: under 30
        self.measure("V", 3, 100, 10000, created=40, deep=3)
        self.measure("V", 0, 140, 10300, created=40, deep=2)  # 40 on 300 views is a batch, but a video is gone: the views went with it
        self.assertEqual(sorted(self.links()), sorted(url(self.cid(n)) for n in "UV"))

    def test_a_flag_holds_to_the_day_60_after_the_row_that_caught_the_channel(self):
        for name, flagged in (("P", 45), ("Q", 60), ("R", 61)):
            self.measure(name, flagged, 100, 5000, bot="купленные лайки", deep=1)
            self.measure(name, 1, 100, 5000)
            self.measure(name, 0, 140, 9000, deep=2)
        self.assertEqual(self.links(), [url(self.cid("R"))])

    def test_the_rows_are_read_by_the_time_of_the_run_not_by_the_order_they_were_inserted(self):
        self.measure("A", 0, 140, 9000, deep=3)  # a merge of databases may insert the newest row first
        self.measure("A", 1, 100, 5000)
        self.assertEqual(self.links(), [url(self.cid("A"))])

    def test_the_rules_of_the_owner_hide_too_many_shorts_and_the_star_at_any_age(self):
        # S: 3 Shorts and 2 long videos; K: 2 and 2 (not more); O: created 100 days ago, top video of 100 views for 140 subscribers: the "*";
        # Y: the same, created 10 days ago (the star hides a young channel too since 2026-10-26); L: an old one with 700 views
        for name, created, shorts, top in (("S", 10, 3, 700), ("K", 10, 2, 700), ("O", 100, 0, 100), ("Y", 10, 0, 100), ("L", 100, 0, 700)):
            self.measure(name, 1, 100, 5000, created=created)
            self.measure(name, 0, 140, 9000, created=created, deep=2, shorts=shorts, top=top)
        self.assertEqual(self.links(), [url(self.cid(n)) for n in "KL"])

    def test_the_star_is_judged_at_the_deep_read_not_on_the_subscribers_of_a_later_row(self):
        # X: read 12 hours ago with 290 subscribers and a top video of 300 views (no star then); 310 subscribers now, rising
        # S: read just now with 290 subscribers and a top video of 280 views: the star
        for name, top in (("X", 300), ("S", 280)):
            self.measure(name, 1, 150, 5000)
            self.measure(name, 0.5, 290, 8000, deep=2, top=top)
        self.measure("X", 0, 310, 9000)
        self.measure("S", 0, 290, 9000)
        self.assertEqual(self.links(), [url(self.cid("X"))])

    def test_fewer_than_10_views_a_subscriber_hide_a_rising_channel_too(self):
        for name, views in (("V", 1399), ("W", 1400)):  # 9.99 and exactly 10 a subscriber
            self.measure(name, 1, 100, 1000)
            self.measure(name, 0, 140, views, deep=2)
        self.assertEqual(self.links(), [url(self.cid("W"))])


class ExtraRunTest(RunCase):
    """run() checks the channels of EXTRA_FILE as if its phrases found them, walks from them before the rest, and puts
    the file away once the run is saved."""

    add, find, small = SmallRunTest.add, SmallRunTest.find, SmallRunTest.small

    def setUp(self):
        super().setUp()
        self.fake = FakeAPI(search={("t", None): search_page([])})

    def test_listed_channels_are_checked_walked_first_and_the_file_put_away(self):
        big = "UC" + "big" * 7 + "1"  # an anomaly no phrase finds, listed by its id (a real id has this form)
        self.fake.channels[big] = channel(big, 2000, "UU_big", title="big", views=30000)
        self.fake.videos["v_big"] = video("v_big", big, "PT1H30M", views=700, published=ago(5))
        self.fake.playlists[("UULF_big", None)] = page([ago(5)], ids=["v_big"])
        self.add("tiny", subs=300)    # under 1000: a small channel to watch, listed by its handle
        self.add("other", subs=2000)  # the phrase finds this one
        self.find("other")
        self.fake.handles = {"@tinyhandle": "C_tiny"}
        (self.folder / finder.EXTRA_FILE).write_text(
            big + " курс: Буддийский трот\n# a comment\n\nhttps://www.youtube.com/@TinyHandle\n@nobody\n", encoding="utf-8")
        with mock.patch.object(finder, "CRAWL_DEPTH", 1):
            self.run_finder(["t"], NOW)
        self.assertEqual({r["channel_id"]: r["source"] for r in self.query("SELECT channel_id, source FROM snapshots")},
                         {big: "курс: Буддийский трот", "C_other": finder.FROM_SEARCH})
        self.assertEqual([r["channel_id"] for r in self.small()], ["C_tiny"])
        self.assertEqual(self.fake.sections_requested(), [big, "C_tiny", "C_other"])  # the listed ones first, small too
        self.assertFalse((self.folder / finder.EXTRA_FILE).exists())
        self.assertTrue((self.folder / (finder.EXTRA_FILE + ".done")).exists())

    def test_no_file_no_change(self):
        self.add("other", subs=2000)
        self.find("other")
        self.run_finder(["t"], NOW)
        self.assertEqual([r["channel_id"] for r in self.query("SELECT channel_id FROM snapshots")], ["C_other"])
        self.assertEqual([ep for ep, p in self.fake.calls if "forHandle" in p], [])


class BotRunTest(RunCase):
    """run() stores the bot rule that hit a channel in its snapshot, keeps the channel off the tabs, and logs a falling views counter."""

    def test_a_snapshot_keeps_the_rule_that_hit_and_the_channel_is_on_no_tab(self):
        self.fake.videos["v_new"]["statistics"].update(viewCount="1000", likeCount="200")  # 20 % likes on a video a week old
        stats = self.run_finder(["a"], NOW)
        self.assertEqual({cid: row["bot"] for cid, row in self.snapshots().items()}, {"C_new": "купленные лайки", "C_young": ""})
        self.assertEqual(stats["tabs"], [1, 1, 0, 0])  # the status of the run counts what the tabs show
        self.assertEqual([r[2] for r in self.everything()[1:]], [url("C_young")])
        self.assertEqual([[r[2] for r in self.tab(n)[1:]] for n in (1, 2, 3, 4)], [[url("C_young")], [url("C_young")], [], []])
        self.assertEqual({r[2] for r in self.sheet(NOW)[1:]}, {"https://www.youtube.com/@newlofi", url("C_young")})  # the run sheet keeps every row

    def drop(self, to, videos=2, was=None):
        """Run 1 as it is (C_new has `was` views when given); run 2 a day later, when C_new has `to` views and `videos` long
        videos; the lines about the counter."""
        if was is not None:
            self.fake.channels["C_new"]["statistics"]["viewCount"] = str(was)
        self.run_finder(["a"], NOW)
        self.fake.channels["C_new"]["statistics"]["viewCount"] = str(to)
        if videos == 1:
            self.fake.playlists[("UULF_new", None)] = page(["2026-09-30T00:00:00Z"], ids=["v_new"])
        with Records() as logs:
            self.run_finder(["a"], LATER)
        return [text for _, text in logs.lines if text.startswith("Счётчик")]

    def test_a_views_counter_that_falls_is_logged_with_both_numbers(self):
        self.assertEqual(self.drop(1234560 - 12346),   # 1 % of 1234560 is 12345.6
                         ["Счётчик просмотров упал: https://www.youtube.com/@newlofi, было 1234560, стало 1222214 (YouTube снимает накрутку?)"])

    def test_a_fall_under_one_percent_is_not_logged(self):
        self.assertEqual(self.drop(1234560 - 12345), [])

    def test_a_fall_with_a_deleted_video_is_not_logged(self):
        self.assertEqual(self.drop(1234560 - 12346, videos=1), [])  # the views went with the video

    def test_a_small_counter_needs_a_fall_of_500(self):
        self.assertEqual(len(self.drop(19500, was=20000)), 1)

    def test_a_fall_of_499_is_not_logged(self):
        self.assertEqual(self.drop(19501, was=20000), [])

    def test_the_counter_is_compared_with_the_latest_snapshot_not_the_first(self):
        self.drop(1234560 - 12346)  # run 2 logged the fall and left the counter at 1222214
        with Records() as logs:
            self.run_finder(["a"], NOW + timedelta(days=2))  # run 3: no fall against run 2, though 1 % under run 1
        self.assertEqual([t for _, t in logs.lines if t.startswith("Счётчик")], [])


class StarTest(RunCase):
    """The column "*" right after the score: more subscribers than the top video has views."""

    def stored(self):
        self.store(("C_less", 1000, 10, None, None, 1), ("C_equal", 1000, 10, None, None, 1),
                   ("C_more", 1000, 10, None, None, 1), ("C_none", 1000, 10, None, None, 1))
        with closing(sqlite3.connect(self.db)) as con, con:
            for cid, views in (("C_less", 999), ("C_equal", 1000), ("C_more", 5000), ("C_none", None)):
                con.execute("UPDATE snapshots SET top_views = ? WHERE channel_id = ?", (views, cid))
        finder.write_table(self.folder)

    def test_a_star_only_when_the_views_are_below_the_subscribers_and_known(self):
        self.stored()
        stars = {r[2]: r[1] for r in self.sheet(NOW)[1:]}
        self.assertEqual(stars, {url("C_less"): "*", url("C_equal"): None, url("C_more"): None, url("C_none"): None})
        self.assertEqual({r[0] for r in self.sheet(NOW)[1:]}, {100})  # the score is still a plain number

    def test_the_four_tabs_and_the_archive_sheets_all_have_it_right_after_the_score(self):
        self.stored()
        stars = {url("C_less"): "*", url("C_equal"): None, url("C_more"): None, url("C_none"): None}
        for tab in (self.everything(), self.tab(1), self.tab(2)):  # a starred channel is on no tab (owner, 2026-10-26): the column stays, always empty
            self.assertEqual(tab[0][:3], ["Score", "*", "Ссылка на канал"])
            self.assertEqual({r[2]: r[1] for r in tab[1:]}, {link: star for link, star in stars.items() if link != url("C_less")})
        with closing(sqlite3.connect(self.db)) as con, con:  # an older run keeps its own sheet
            con.execute("UPDATE snapshots SET run_at = ?", (finder.stamp(NOW - timedelta(days=1)),))
            con.execute("UPDATE runs SET run_at = ?", (finder.stamp(NOW - timedelta(days=1)),))
        self.store(("C_new_run", 1000, 10, None, None, 1))
        finder.write_table(self.folder)
        older = [core(padded(r, 16 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(NOW - timedelta(days=1)))]]
        self.assertEqual(older[0][:3], ["Score", "*", "Ссылка на канал"])
        self.assertEqual({r[2]: r[1] for r in older[1:]}, stars)
        widths = layout(self.folder / finder.TABLE)[1]
        self.assertEqual([w[:2] + w[URL:URL + 1] for w in widths[2:7] + widths[8:-2]], [[9, 3, 45]] * 7)  # «Все каналы», four tabs and two run sheets (no «До монеты», «Стали ботами», «Справка»)

    def test_the_google_sheet_gets_the_star_column_in_the_same_place(self):
        self.stored()
        sent = []
        with mock.patch.object(finder, "SHEETS_URL", "https://x.invalid/exec"), mock.patch.object(finder, "SHEETS_TOKEN", "T"), \
                mock.patch.object(finder, "read_sheet_links", return_value={}), \
                mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: sent.append(request) or io.BytesIO(b"ok 2")):
            finder.write_table(self.folder, push=True)
        tab = json.loads(sent[1].data)["sheets"][1]  # the second call writes the second tab, «Все каналы» (the first is «До монеты»)
        self.assertEqual(core(tab["rows"][0])[:3], ["Score", "*", "Ссылка на канал"])
        self.assertEqual({r[2]: r[1] for r in map(core, tab["rows"][1:])},
                         {'=HYPERLINK("%s")' % url(c): "" for c in ("C_equal", "C_more", "C_none")})  # C_less has the star: on no tab
        self.assertEqual(core(tab["widths"])[:3], [9, 3, 45])


class WhiteRunTest(RunCase):
    """The white list in the main stage of run(): each snapshot keeps the tag, the sheet puts the white list first."""

    def test_a_snapshot_keeps_the_tag_the_channel_or_its_uploads_matched_and_the_sheet_orders_by_it(self):
        self.fake.channels["C_new"]["snippet"]["title"] = "Deutsch Lofi"          # Germany, by the channel
        self.fake.channels["C_new"]["statistics"]["subscriberCount"] = "9000"    # and the higher score of the two
        self.fake.videos["v_young"]["snippet"]["title"] = "USA nights"           # the USA, by its upload (v_young is its only one)
        self.fake.search[("a", "n2")] = search_page([])
        stats = self.run_finder(["a"], NOW, white=WHITE)
        self.assertEqual({cid: row["white"] for cid, row in self.snapshots().items()},
                         {"C_new": "Германия", "C_young": "США"})
        self.assertEqual(stats["crawled"], 0)
        self.assertEqual([(r[2], r[9]) for r in self.sheet(NOW)[1:]],
                         [(url("C_young"), "США"), ("https://www.youtube.com/@newlofi", "Германия")])  # score alone puts C_new first

    def test_without_a_white_list_there_is_no_tag_and_the_order_is_the_score_order(self):
        self.run_finder(["a"], NOW)
        self.assertEqual({row["white"] for row in self.snapshots().values()}, {None})
        self.assertEqual([r[2] for r in self.sheet(NOW)[1:]], [url("C_young"), "https://www.youtube.com/@newlofi"])

    def test_the_workbook_rebuilt_by_a_skipped_run_keeps_the_white_first_order(self):
        self.fake.channels["C_young"]["snippet"]["description"] = "Made in the USA"
        self.run_finder(["a"], NOW, white=WHITE)
        order = [r[2] for r in self.sheet(NOW)[1:]]
        self.assertEqual(order[0], url("C_young"))
        (self.folder / finder.TABLE).unlink()
        with self.assertLogs("finder", level="INFO"):
            self.assertTrue(self.run_finder(["a"], NOW + timedelta(hours=19), white=WHITE)["recent"])
        self.assertEqual([r[2] for r in self.sheet(NOW)[1:]], order)


class WhiteSheetTest(RunCase):
    """The two new columns of a run sheet and its white-list-first order, from snapshots written straight to the database."""

    def test_the_white_list_comes_first_in_its_own_order_then_score_then_subscribers(self):
        self.store(("C_plain_fast", 9000, 10, None, None),        # score 900: the best, but no tag
                   ("C_fr", 1000, 10, "Франция", None),            # score 100
                   ("C_us_slow", 1000, 50, "США", None),          # score 20
                   ("C_de", 2000, 10, "Германия", None),          # score 200
                   ("C_us_fast", 5000, 10, "США", None),          # score 500
                   ("C_gone_tag", 8000, 10, "Испания", None),     # a tag that is no longer on the list: with the untagged
                   ("C_plain_big", 4000, 4, None, None),          # score 1000
                   ("C_us_tie", 2000, 100, "США", None))          # score 20, more subscribers than C_us_slow
        self.assertTrue(finder.write_table(self.folder, white_order=["США", "Германия", "Франция"]))
        rows = self.sheet(NOW)[1:]
        self.assertEqual([r[2] for r in rows], [url(c) for c in (
            "C_us_fast", "C_us_tie", "C_us_slow", "C_de", "C_fr", "C_plain_big", "C_plain_fast", "C_gone_tag")])
        self.assertEqual([r[9] for r in rows], ["США", "США", "США", "Германия", "Франция", None, None, "Испания"])

    def test_without_a_white_order_the_rows_are_in_score_order_as_before(self):
        self.store(("C_a", 1000, 10, "США", None), ("C_b", 3000, 10, None, None))
        finder.write_table(self.folder)
        self.assertEqual([r[2] for r in self.sheet(NOW)[1:]], [url("C_b"), url("C_a")])

    def test_the_source_column_says_search_for_null_and_keeps_a_url_as_a_link(self):
        parent = "https://www.youtube.com/@parent"
        self.store(("C_old_row", 3000, 10, None, None), ("C_search", 2000, 10, None, "поиск"), ("C_crawl", 1000, 10, "США", parent))
        finder.write_table(self.folder, white_order=["США"])
        rows = self.sheet(NOW)
        self.assertEqual(RUN_HEADER[9:11], ["Белый список ЦА", "Найден через"])
        self.assertEqual([(r[2], r[9], r[10]) for r in rows[1:]],
                         [(url("C_crawl"), "США", parent), (url("C_old_row"), None, "поиск"), (url("C_search"), None, "поиск")])
        with zipfile.ZipFile(self.folder / finder.TABLE) as z:
            sheet = ET.fromstring(z.read("xl/worksheets/sheet9.xml"))  # the phrases, suggestions, «Все каналы», four tabs, «До монеты», then the run
        source = chr(65 + 10 + len(HEAT_HEADER))  # the column "Найден через"
        link = sheet.find(".//m:c[@r='%s2']" % source, NS)  # the crawled channel comes first
        self.assertEqual((link.get("t"), link.find("m:f", NS).text), ("str", 'HYPERLINK("%s")' % parent))
        self.assertEqual(sheet.find(".//m:c[@r='%s3']/m:is/m:t" % source, NS).text, "поиск")  # plain text, not a link
        self.assertEqual(layout(self.folder / finder.TABLE)[1][8], with_heat(RUN_WIDTHS, HEAT_WIDTHS))

    def test_the_google_sheet_gets_the_same_columns_and_order(self):
        parent = "https://www.youtube.com/@parent"
        self.store(("C_a", 3000, 10, None, None, 1), ("C_b", 1000, 10, "Германия", parent, 1))
        sent = []
        with mock.patch.object(finder, "SHEETS_URL", "https://x.invalid/exec"), mock.patch.object(finder, "SHEETS_TOKEN", "T"), \
                mock.patch.object(finder, "read_sheet_links", return_value={}), \
                mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: sent.append(request) or io.BytesIO(b"ok 2")):
            finder.write_table(self.folder, push=True, white_order=["США", "Германия"])
        run = json.loads(sent[1].data)["sheets"][1]  # the second call writes the second tab, «Все каналы» (the first is «До монеты»)
        self.assertEqual((run["name"], run["widths"]), (ALL_NAME, with_heat(ANOMALY_WIDTHS, HEAT_WIDTHS)))
        self.assertEqual(run["rows"][0], with_heat(ANOMALY_HEADER))
        self.assertEqual([(r[2], r[9], r[10]) for r in map(core, run["rows"][1:])],
                         [('=HYPERLINK("%s")' % url("C_b"), "Германия", '=HYPERLINK("%s")' % parent),
                          ('=HYPERLINK("%s")' % url("C_a"), "", "поиск")])


class TabSheetTest(RunCase):
    """Which snapshots land on which anomaly tab, from snapshots written straight to the database."""

    def urls(self, number):
        return [r[2] for r in self.tab(number)[1:]]

    def test_the_four_tabs_at_the_limits_of_the_long_video_count(self):
        young = (10, None)  # (age in days, age of the first long video: only an old channel's counts)
        old = (400, 20)
        self.store(*[(name, 1000, *when[:1], None, None, videos, when[1])
                     for name, videos, when in (("y30", 30, young), ("y31", 31, young), ("y269", 269, young),
                                                ("y270", 270, young), ("o30", 30, old), ("o31", 31, old),
                                                ("o269", 269, old), ("o270", 270, old))], top=10 ** 6)  # no "*": the old ones stay
        finder.write_table(self.folder)
        self.assertEqual([self.urls(n) for n in (1, 2, 3, 4)], [
            [url("y30")], [url(c) for c in ("y30", "y31", "y269")], [url("o30")], [url(c) for c in ("o30", "o31", "o269")]])
        self.assertEqual({r[2]: r[16] for r in self.sheet(NOW)[1:]},  # the run's own sheet has them all, and says where
                         {url("y30"): "1, 2", url("y31"): "2", url("y269"): "2", url("y270"): None,
                          url("o30"): "3, 4", url("o31"): "4", url("o269"): "4", url("o270"): None})

    def test_90_days_after_creation_is_old_and_a_second_less_is_young(self):
        self.store(("C_90", 1000, 90, None, None, 5, 10), ("C_89", 1000, 90 - 1 / 86400, None, None, 5, 10), top=10 ** 6)
        finder.write_table(self.folder)
        self.assertEqual([self.urls(n) for n in (1, 2, 3, 4)],
                         [[url("C_89")], [url("C_89")], [url("C_90")], [url("C_90")]])

    def test_the_age_is_the_creation_of_a_young_channel_and_the_first_long_video_of_an_old_one(self):
        self.store(("C_young", 2000, 20, None, None, 4, 5), ("C_old", 2000, 400, None, None, 4, 20), top=10 ** 6)  # first video 5 / 20 days ago
        finder.write_table(self.folder)
        young, old = [50, None, url("C_young"), 2000, 20, 4], [50, None, url("C_old"), 2000, 20, 4]  # 2000 / 20 / sqrt(4)
        self.assertEqual([[r[:6] for r in self.tab(n)[1:]] for n in (1, 2, 3, 4)], [[young], [young], [old], [old]])

    def test_the_score_is_subscribers_per_day_per_root_of_the_long_videos(self):
        self.store(("C_f", 5000, 40, None, None, 10))
        finder.write_table(self.folder)
        self.assertEqual(self.tab(1)[1][:6], [39.5, None, url("C_f"), 5000, 40, 10])  # 5000 / 40 / sqrt(10) = 39.53

    def test_a_row_without_a_video_count_is_on_no_tab_and_keeps_subscribers_per_day_on_its_run_sheet(self):
        self.store(("C_before_v4", 3000, 10, None, None), ("C_v4", 3000, 10, None, None, 4))
        finder.write_table(self.folder)
        self.assertEqual([self.urls(n) for n in (1, 2, 3, 4)], [[url("C_v4")], [url("C_v4")], [], []])
        rows = {r[2]: r for r in self.sheet(NOW)[1:]}
        self.assertEqual(rows[url("C_before_v4")][:6], [300, None, url("C_before_v4"), 3000, 10, None])  # 3000 / 10
        self.assertEqual(rows[url("C_before_v4")][12], None)
        self.assertEqual(rows[url("C_v4")][:6], [150, None, url("C_v4"), 3000, 10, 4])  # 3000 / 10 / sqrt(4)

    def test_a_tab_lists_the_white_list_first_then_by_score_like_the_run_sheet(self):
        self.store(("C_plain", 9000, 10, None, None, 1), ("C_de", 1000, 10, "Германия", None, 1),
                   ("C_us_slow", 500, 10, "США", None, 1), ("C_us_fast", 3000, 10, "США", None, 1))
        finder.write_table(self.folder, white_order=["США", "Германия"])
        order = [url(c) for c in ("C_us_fast", "C_us_slow", "C_de", "C_plain")]
        self.assertEqual(self.urls(1), order)
        self.assertEqual(self.urls(2), order)
        self.assertEqual([r[2] for r in self.sheet(NOW)[1:]], order)

    def test_the_tabs_show_every_channels_latest_snapshot_not_only_the_newest_runs(self):
        self.store(("C_old_run", 1000, 10, None, None, 1))
        with closing(sqlite3.connect(self.db)) as con, con:
            con.execute("UPDATE snapshots SET run_at = ?", (finder.stamp(NOW - timedelta(days=1)),))
            con.execute("UPDATE runs SET run_at = ?", (finder.stamp(NOW - timedelta(days=1)),))
        self.store(("C_new_run", 2000, 10, None, None, 1))
        finder.write_table(self.folder)
        both = [url("C_new_run"), url("C_old_run")]  # the older run's channel stays: the newest run did not check it
        self.assertEqual([self.urls(n) for n in (1, 2, 3, 4)], [both, both, [], []])
        book = dict(self.book())
        self.assertEqual([r[URL] for r in book[finder.label(finder.stamp(NOW - timedelta(days=1)))][1:]], [url("C_old_run")])


class OldChannelTest(RunCase):
    """The search stage checks an old channel (created 90 days ago or more) too: it fits while its first long video is
    under 90 days old, and then belongs to the tabs 3 and 4, with its age counted from that video."""

    def setUp(self):
        super().setUp()
        self.fake = young_channels(("Y", 2000, 10, 20), ("O", 4000, 10, 400))
        # O was created 400 days ago and has two long videos, 5 and 60 days old; the search finds the newer one
        self.fake.playlists[("UULF_O", None)] = page([ago(5), ago(60)], ids=["v_O", "w_O"])
        self.fake.videos["w_O"] = video("w_O", "C_O", "PT30M", views=4000)  # as many views as subscribers: no "*", it stays
        self.fake.videos["v_O"]["statistics"]["viewCount"] = "100"  # the found video has fewer views than w_O, which leads

    def test_an_old_channel_with_a_recent_first_long_video_is_saved_for_the_old_tabs(self):
        stats = self.run_finder(["t"], NOW)
        self.assertEqual((stats["channels"], stats["anomalies"], stats["tabs"]), (2, 2, [1, 1, 1, 1]))
        row = self.snapshots()["C_O"]
        self.assertEqual((row["first_video_at"], row["videos"], row["oldest_at"], row["source"]),
                         (finder.stamp(datetime.fromisoformat(ago(400))), 2, finder.stamp(datetime.fromisoformat(ago(60))), "поиск"))
        old = [47.1, None, url("C_O"), 4000, 60, 2, 4000, "w_O", "2026-10-06", None, "поиск", finder.label(finder.stamp(NOW))[:10],
               "t (0.067 видео в сутки, архианомалия)", None, None, 266.7]  # 4000 / 60 days / sqrt(2); w_O leads; 4000 views / 15 hours
        self.assertEqual([self.tab(n)[1:] for n in (3, 4)], [[old], [old]])
        self.assertEqual([r[2] for r in self.tab(1)[1:]], [url("C_Y")])  # young and old never mix
        self.assertEqual(self.funnel()["t"]["anomalies"], 2)

    def test_an_old_channel_with_the_star_is_saved_but_counted_on_no_tab(self):
        self.fake.videos["w_O"] = video("w_O", "C_O", "PT30M", views=10)  # 10 views, 4000 subscribers: the "*"
        stats = self.run_finder(["t"], NOW)
        self.assertEqual((stats["anomalies"], stats["tabs"]), (2, [1, 1, 0, 0]))
        self.assertIn("C_O", self.snapshots())
        self.assertEqual([self.tab(n)[1:] for n in (3, 4)], [[], []])

    def test_an_old_channel_whose_first_long_video_is_older_than_90_days_costs_one_playlist_call(self):
        self.fake.playlists[("UULF_O", None)] = page([ago(5), ago(120)], "more", ids=["v_O", "w_O"])
        stats = self.run_finder(["t"], NOW)
        self.assertEqual((set(self.snapshots()), stats["tabs"]), ({"C_Y"}, [1, 1, 0, 0]))
        self.assertEqual(self.fake.playlists_requested(), ["UULF_Y", "UULF_O"])  # the second page of O is never asked for
        self.assertEqual(self.fake.ids_requested("videos", "contentDetails,statistics,snippet"), ["v_Y"])

    def test_an_old_channel_with_270_long_videos_is_rejected_by_its_total(self):
        self.fake.playlists[("UULF_O", None)] = page([ago(5), ago(60)], "more", ids=["v_O", "w_O"], total=270)
        self.run_finder(["t"], NOW)
        self.assertEqual(set(self.snapshots()), {"C_Y"})
        self.assertEqual(self.fake.playlists_requested(), ["UULF_Y", "UULF_O"])

    def test_an_old_channel_with_a_hit_of_the_black_list_of_ta_is_flagged_like_a_young_one(self):
        self.fake.videos["w_O"] = video("w_O", "C_O", "PT30M", title="Hindi songs")
        self.run_finder(["t"], NOW, ta=ta_list("hindi"))
        self.assertEqual(set(self.snapshots()), {"C_Y"})

    def test_a_stored_old_channel_is_checked_again_until_its_first_long_video_is_90_days_old(self):
        self.run_finder(["t"], NOW)
        self.fake.search[("t", None)] = search_page([])  # nothing is found any more: the known channels carry the run
        self.fake.calls.clear()
        stats = self.run_finder(["t"], LATER)
        self.assertEqual(sorted(self.fake.ids_requested("channels")), ["C_O", "C_Y"])
        self.assertEqual((set(self.snapshots(LATER)), stats["tabs"]), ({"C_Y", "C_O"}, [1, 1, 1, 1]))
        self.assertEqual(self.snapshots(LATER)["C_O"]["oldest_at"], finder.stamp(datetime.fromisoformat(ago(60))))
        self.fake.calls.clear()
        later = NOW + timedelta(days=40)  # its first long video is now 100 days old: it was not asked about
        self.run_finder(["t"], later)
        self.assertEqual(self.fake.ids_requested("channels"), ["C_Y"])  # (20 + 40 days: the young one still is)
        self.assertEqual(set(self.snapshots(later)), {"C_Y"})

    def test_a_stored_old_channel_alone_lets_a_spent_search_quota_carry_on_with_the_known_channels(self):
        self.run_finder(["t"], NOW)
        with closing(sqlite3.connect(self.db)) as con, con:  # the young one is gone: only an old channel is stored
            con.execute("DELETE FROM snapshots WHERE channel_id = 'C_Y'")
        self.fake.search[("t", None)] = ("error", 429, "rateLimitExceeded")
        with mock.patch.object(finder, "CRAWL_DEPTH", 4), self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["t"], (NOW + timedelta(days=7)))
        self.assertTrue(stats["quota_hit"])
        self.assertIn("проверяю известные каналы", logs.records[0].getMessage())  # not the quiet no-op
        self.assertEqual(set(self.snapshots((NOW + timedelta(days=7)))), {"C_O"})


class PrepareTest(unittest.TestCase):
    OLD_FUNNEL = """CREATE TABLE funnel (
  run_at TEXT NOT NULL, keyword TEXT NOT NULL, found INTEGER NOT NULL, blacklisted INTEGER NOT NULL,
  ta INTEGER NOT NULL, live_or_bad INTEGER NOT NULL, too_short INTEGER NOT NULL, qualified INTEGER NOT NULL,
  channels INTEGER NOT NULL, anomalies INTEGER NOT NULL, cut INTEGER NOT NULL,
  PRIMARY KEY (run_at, keyword))"""
    NEW_FUNNEL = ["searches", "window_from", "window_to", "probe", "exhausted", "let_go", "on_topic", "views_n",
                  "views_sum", "ratio_n", "ratio_sum", "new_anomalies", "crawl_anomalies", "core",
                  "core_anomalies", "core_fresh", "arch", "arch_luck", "head_found", "head_new", "deep_new"]
    OLD_SNAPSHOTS = """CREATE TABLE snapshots (
  run_at TEXT NOT NULL, channel_id TEXT NOT NULL, url TEXT NOT NULL, subs INTEGER NOT NULL,
  first_video_at TEXT NOT NULL, top_views INTEGER, top_title TEXT, top_published_at TEXT,
  PRIMARY KEY (run_at, channel_id))"""
    ROW = "INSERT INTO snapshots VALUES ('2026-10-06T03:00:00+00:00', 'C_old', 'https://x', 5000, '2026-09-01T00:00:00+00:00', 7, 't', 'p')"
    LATE = ["source", "white", "videos", "oldest_at", "median_views", "channel_views", "top_likes", "shorts", "bot"]  # the columns that came after the first layout, in this order

    def columns(self, con):
        return [r[1] for r in con.execute("PRAGMA table_info(snapshots)")]

    def test_a_fresh_database_has_the_late_columns_at_the_end_of_snapshots(self):
        with closing(sqlite3.connect(":memory:")) as con:
            finder.prepare(con)
            self.assertEqual(self.columns(con)[-len(self.LATE):], self.LATE)
            self.assertEqual({r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")},
                             {"runs", "snapshots", "funnel", "video_views", "suggest_hits", "crawled", "finds", "auto_keys",
                              "small", "small_videos", "small_finds", "small_out"})
            self.assertEqual({r[1]: r[2] for r in con.execute("PRAGMA table_info(snapshots)")}["videos"], "INTEGER")

    def test_prepare_creates_small_tables(self):
        columns = {"small": ["run_at", "channel_id", "url", "title", "subs", "channel_views", "created", "videos", "oldest_at",
                             "shorts", "top_views", "top_published_at", "bot"],
                   "small_videos": ["run_at", "channel_id", "video_id", "title", "published_at", "views", "likes", "duration"],
                   "small_finds": ["run_at", "channel_id", "keyword"],
                   "small_out": ["channel_id", "run_at", "why"]}
        keys = {"small": ["run_at", "channel_id"], "small_videos": ["run_at", "video_id"],
                "small_finds": ["run_at", "channel_id", "keyword"], "small_out": ["channel_id"]}
        with closing(sqlite3.connect(":memory:")) as con:
            finder.prepare(con)
            finder.prepare(con)  # a second time changes nothing
            for table, names in columns.items():
                info = list(con.execute("PRAGMA table_info(%s)" % table))
                self.assertEqual([r[1] for r in info], names, table)
                self.assertEqual([r[1] for r in sorted((r for r in info if r[5]), key=lambda r: r[5])], keys[table], table)
            notnull = {t: {r[1] for r in con.execute("PRAGMA table_info(%s)" % t) if r[3]} for t in columns}
            self.assertEqual(notnull["small"], {"run_at", "channel_id", "url", "subs", "created"})
            self.assertEqual(notnull["small_videos"], {"run_at", "channel_id", "video_id", "views"})
            self.assertEqual(notnull["small_out"], {"run_at", "why"})  # a TEXT primary key allows NULL in SQLite; as written in the plan

    def test_prepare_indexes_the_per_channel_lookups_of_the_small_tables(self):
        with closing(sqlite3.connect(":memory:")) as con:
            finder.prepare(con)
            finder.prepare(con)  # twice: the index exists already
            for table, index in (("small_videos", "small_videos_channel"), ("small_finds", "small_finds_channel")):
                self.assertEqual([r[2] for r in con.execute("PRAGMA index_info(%s)" % index)], ["channel_id", "run_at"], index)
                self.assertIn(index, [r[1] for r in con.execute("PRAGMA index_list(%s)" % table)])

    def test_merge_tables_include_small(self):
        for table in ("small", "small_videos", "small_finds", "small_out"):
            self.assertIn(table, finder.MERGE_TABLES)

    def test_base_funnel_migrates_once_and_keeps_old_rows(self):
        with closing(sqlite3.connect(":memory:")) as con:
            con.execute(self.OLD_FUNNEL)
            old_row = ("2026-10-06T03:00:00+00:00", "x", 5, 1, 0, 0, 0, 4, 2, 1, 0)
            con.execute("INSERT INTO funnel VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", old_row)
            finder.prepare(con)
            finder.prepare(con)
            columns = [r[1] for r in con.execute("PRAGMA table_info(funnel)")]
            self.assertEqual(len(columns), 32)
            self.assertEqual(columns[-len(self.NEW_FUNNEL):], self.NEW_FUNNEL)
            self.assertEqual(con.execute("SELECT * FROM funnel").fetchone(), old_row + (None,) * 21)
            self.assertEqual([r[1] for r in con.execute("PRAGMA table_info(video_views)")],
                             ["run_at", "video_id", "age", "views", "full"])

    def test_an_old_snapshots_table_gets_every_late_column_and_keeps_its_rows(self):
        with closing(sqlite3.connect(":memory:")) as con:
            con.execute(self.OLD_SNAPSHOTS)
            con.execute(self.ROW)
            finder.prepare(con)
            finder.prepare(con)  # a second time finds nothing to add
            self.assertEqual(self.columns(con)[-len(self.LATE):], self.LATE)
            self.assertEqual(con.execute("SELECT channel_id, subs, top_views, source, white, videos, oldest_at FROM snapshots").fetchall(),
                             [("C_old", 5000, 7, None, None, None, None)])
            self.assertEqual({r[1]: r[2] for r in con.execute("PRAGMA table_info(snapshots)")}["videos"], "INTEGER")

    def test_the_database_of_v3_gets_the_two_columns_of_v4(self):
        with closing(sqlite3.connect(":memory:")) as con:
            con.execute(self.OLD_SNAPSHOTS)
            con.execute("ALTER TABLE snapshots ADD COLUMN source TEXT")
            con.execute("ALTER TABLE snapshots ADD COLUMN white TEXT")
            con.execute(self.ROW.replace("'p')", "'p', 'поиск', 'США')"))
            finder.prepare(con)
            self.assertEqual(self.columns(con)[-len(self.LATE):], self.LATE)
            self.assertEqual(con.execute("SELECT source, white, videos, oldest_at FROM snapshots").fetchall(),
                             [("поиск", "США", None, None)])

    def test_a_table_that_has_only_some_of_them_gets_the_others(self):
        for have in self.LATE:
            with self.subTest(have=have), closing(sqlite3.connect(":memory:")) as con:
                con.execute(self.OLD_SNAPSHOTS)
                con.execute("ALTER TABLE snapshots ADD COLUMN %s TEXT" % have)
                finder.prepare(con)
                self.assertEqual(sorted(self.columns(con)[-len(self.LATE):]), sorted(self.LATE))
                self.assertEqual(self.columns(con).count(have), 1)

    def test_small_tables_of_an_older_layout_get_bot_likes_and_duration_and_keep_their_rows(self):
        with closing(sqlite3.connect(":memory:")) as con:
            con.execute("CREATE TABLE small (run_at TEXT NOT NULL, channel_id TEXT NOT NULL, url TEXT NOT NULL, title TEXT, subs INTEGER NOT NULL,"
                        " channel_views INTEGER, created TEXT NOT NULL, videos INTEGER, oldest_at TEXT, shorts INTEGER, top_views INTEGER,"
                        " top_published_at TEXT, PRIMARY KEY (run_at, channel_id))")
            con.execute("CREATE TABLE small_videos (run_at TEXT NOT NULL, channel_id TEXT NOT NULL, video_id TEXT NOT NULL, title TEXT,"
                        " published_at TEXT, views INTEGER NOT NULL, PRIMARY KEY (run_at, video_id))")
            con.execute("INSERT INTO small VALUES ('r', 'C_s', 'https://x', 't', 5, 9, 'c', NULL, NULL, NULL, NULL, NULL)")
            con.execute("INSERT INTO small_videos VALUES ('r', 'C_s', 'v', 't', 'p', 7)")
            finder.prepare(con)
            finder.prepare(con)  # a second time finds nothing to add
            self.assertEqual([r[1] for r in con.execute("PRAGMA table_info(small)")][-1], "bot")
            self.assertEqual([r[1] for r in con.execute("PRAGMA table_info(small_videos)")][-2:], ["likes", "duration"])
            self.assertEqual(con.execute("SELECT channel_id, subs, bot FROM small").fetchall(), [("C_s", 5, None)])
            self.assertEqual(con.execute("SELECT video_id, views, likes, duration FROM small_videos").fetchall(), [("v", 7, None, None)])

    def test_an_old_crawled_table_gets_the_parent_column_and_keeps_its_rows(self):
        with closing(sqlite3.connect(":memory:")) as con:
            con.execute("CREATE TABLE crawled (channel_id TEXT PRIMARY KEY, url TEXT NOT NULL, rank INTEGER NOT NULL,"
                        " young INTEGER NOT NULL, links_at TEXT, playlists_at TEXT)")
            con.execute("INSERT INTO crawled VALUES ('C_old', 'https://x', 0, 1, '2026-10-06T03:00:00+00:00', NULL)")
            finder.prepare(con)
            finder.prepare(con)  # a second time finds nothing to add
            self.assertEqual([r[1] for r in con.execute("PRAGMA table_info(crawled)")][-1], "parent")
            self.assertEqual(con.execute("SELECT channel_id, links_at, parent FROM crawled").fetchall(),
                             [("C_old", "2026-10-06T03:00:00+00:00", None)])

    def test_a_workbook_rebuild_prepares_an_old_database_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with closing(sqlite3.connect(folder / "finder.db")) as con, con:
                con.execute("CREATE TABLE runs (run_at TEXT PRIMARY KEY, complete INTEGER NOT NULL)")
                con.execute("INSERT INTO runs VALUES ('2026-10-06T03:00:00+00:00', 1)")
                con.execute(self.OLD_SNAPSHOTS)
                con.execute(self.ROW.replace("+00:00', 7,", "+00:00', 7000,"))  # more views than subscribers: no "*" (a starred channel is on no tab)
            self.assertTrue(finder.write_table(folder))
            book = dict(read_xlsx(folder / finder.TABLE))
            sheet = book[finder.label("2026-10-06T03:00:00+00:00")]
            # NULL source: the search; NULL videos: counted as 1, so the score stays subscribers per day; no tab fits
            self.assertEqual(padded(core(padded(sheet[1], 17 + len(HEAT_HEADER))), 17), [142.9, None, "https://x", 5000, 35, None, 7000, "t", "p", None, "поиск", finder.label("2026-10-06T03:00:00+00:00")[:10], None, None, None, None, None])  # "p" is no date: no VPH
            self.assertEqual([len(book[name]) for name in TAB_NAMES], [1, 1, 1, 1])  # the four tabs hold only a header
            self.assertEqual(len(book[ALL_NAME]), 2)  # «Все каналы» holds the channel all the same
            self.assertEqual(padded(core(padded(book[ALL_NAME][1], 17 + len(HEAT_HEADER))), 17), padded(core(padded(sheet[1], 17 + len(HEAT_HEADER))), 17))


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
                "v_ok": video("v_ok", "C_ok", "PT2H", views=3000),  # as many views as subscribers: no "*"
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
                ("UULF_ok", None): page(["2026-09-20T00:00:00Z"], ids=["v_ok"]),
                ("UULF_old", None): page(["2026-10-01T00:00:00Z", "2025-05-05T00:00:00Z"]),
                ("UULF_many", None): page(["2026-10-01T00:00:00Z"], total=500),  # too many long videos
            },
        )

    def test_every_keyword_gets_a_row_that_adds_up(self):
        stats = self.run_finder(["x", "y"], NOW, blacklist=self.BLACKLIST)
        # x: ok+old+small qualify, rain is blacklisted, live and gone are live_or_bad, short is too_short
        # y: ok (also found by x) + long + many + hidden qualify, girl is blacklisted
        label = finder.label(finder.stamp(NOW))
        self.assertEqual([self.phrases()[0], *sorted((r[:2] + r[9:18] for r in self.phrases()[1:]), key=lambda r: r[1])], [PHRASE_HEADER,
                                          [label, "x", 7, 1, 0, 2, 1, 3, 2, 1, None],
                                          [label, "y", 5, 1, 0, 0, 0, 4, 2, 1, None]])  # C_many is a candidate too
        for row in self.phrases()[1:]:  # found = blacklisted + ta + live_or_bad + too_short + qualified
            self.assertEqual(row[9], sum(row[10:15]))
        self.assertEqual(stats, {"keywords": 2, "skipped_keywords": 0, "videos": 11, "qualified": 6, "channels": 3,
                                 "anomalies": 1, "new": 1, "crawled": 0, "quota_hit": False, "stale": False,
                                 "table": True, "recent": False, "idle": False, "tabs": [1, 1, 0, 0], "banned": 0,
                                 "small": {"watched": 1, "rising": 0, "deep": 0}})  # C_small
        self.assertEqual(set(self.snapshots()), {"C_ok"})

    def test_blacklisted_videos_take_no_further_part(self):
        self.run_finder(["x", "y"], NOW, blacklist=self.BLACKLIST)
        requested = self.fake.ids_requested("channels")
        self.assertEqual(sorted(requested), ["C_hidden", "C_long", "C_many", "C_ok", "C_old", "C_small"])
        for gone in ("C_rain", "C_girl", "C_live", "C_short"):
            self.assertNotIn(gone, requested)
        videos = self.fake.ids_requested("videos", "contentDetails,snippet")
        self.assertEqual(len(videos), len(set(videos)))  # v_ok is found twice but looked up once

    def test_a_phrase_that_found_nothing_gets_a_row_on_each_due_visit(self):
        self.run_finder(["x", "nothing"], NOW, blacklist=self.BLACKLIST)
        self.run_finder(["x", "nothing"], (NOW + timedelta(days=7)), blacklist=self.BLACKLIST)
        now_label, later_label = finder.label(finder.stamp(NOW)), finder.label(finder.stamp((NOW + timedelta(days=7))))
        rows = self.phrases()[1:]
        self.assertEqual([(r[0], r[1]) for r in rows],
                         [(later_label, "nothing"), (later_label, "x"), (now_label, "x"), (now_label, "nothing")])
        self.assertEqual(rows[0][9:18], [0, 0, 0, 0, 0, 0, 0, 0, None])  # an empty cell is not written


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
        stats, _ = self.no_op((NOW + timedelta(days=7)))
        self.assertEqual(stats, dict(NO_OP_STATS, table=True, stale=True))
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

    def test_quota_after_a_successful_empty_phrase_saves_its_progress(self):
        with self.assertLogs("finder", level="INFO"):
            stats = self.run_finder(["nothing", "b"], NOW)
        self.assertEqual(stats, dict(NO_OP_STATS, keywords=1, table=True, small={"watched": 0, "rising": 0, "deep": 0}))
        self.assertEqual(self.query("SELECT keyword, searches FROM funnel"), [{"keyword": "nothing", "searches": 1}])
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 0}])
        self.assertEqual(self.snapshots(), {})

    def test_stale_after_more_than_30_hours_without_a_successful_run(self):
        for hours, stale in ((31, True), (30, False), (29, False)):
            with self.subTest(hours=hours):
                old = finder.stamp(NOW - timedelta(hours=hours))
                (self.folder / "last_ok.txt").write_text(old, encoding="utf-8")
                stats, _ = self.no_op()
                self.assertEqual(stats, dict(NO_OP_STATS, stale=stale))
                self.assertEqual((self.folder / "last_ok.txt").read_text(encoding="utf-8"), old)  # a no-op is no success

    def test_the_black_list_of_channels_is_not_looked_up_by_a_quiet_no_op(self):
        self.fake.handles["@newlofi"] = "C_new"
        with self.assertLogs("finder", level="INFO"):
            stats = self.run_finder(["a"], NOW, banned=["@newlofi"])
        self.assertEqual(stats, NO_OP_STATS)
        self.assertEqual([ep for ep, _ in self.fake.calls], ["search"])  # no lookup: nothing was to be done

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

    def test_a_try_19_hours_after_a_complete_run_looks_up_no_banned_channel_either(self):
        self.run_finder(["a"], NOW)
        self.fake.calls.clear()
        with self.assertLogs("finder", level="INFO"):
            stats = self.run_finder(["a"], NOW + timedelta(hours=19), banned=["@newlofi"])
        self.assertEqual((stats["recent"], stats["banned"], self.fake.calls), (True, 0, []))

    def test_a_try_21_hours_after_a_complete_run_rechecks_without_searching_a_quiet_phrase(self):
        self.run_finder(["a"], NOW)
        self.fake.calls.clear()
        stats = self.run_finder(["a"], NOW + timedelta(hours=21))
        self.assertFalse(stats["recent"])
        self.assertTrue(stats["idle"])
        self.assertEqual((stats["keywords"], stats["anomalies"]), (0, 2))
        self.assertEqual(self.searches(), [])
        self.assertEqual(self.complete_flags(), [1, 1])

    def test_the_pause_ends_at_exactly_20_hours(self):
        self.run_finder(["a"], NOW)
        self.fake.calls.clear()
        stats = self.run_finder(["a"], NOW + timedelta(hours=20))
        self.assertFalse(stats["recent"])
        self.assertTrue(stats["idle"])
        self.assertEqual(self.searches(), [])
        self.assertEqual(self.complete_flags(), [1, 1])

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
        self.assertEqual(self.searches(), ["d", "d"])
        self.assertEqual(self.complete_flags(), [0, 1])

    def test_a_search_error_on_a_phrase_that_found_nothing_also_makes_the_run_incomplete(self):
        self.fake.search[("a", None)] = search_page(["v_new"])  # one page: "a" is read to the end in the first pass
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a", "b"], NOW)
        self.assertEqual(({r["cut"] for r in self.query("SELECT cut FROM funnel")}, self.complete_flags()), ({0}, [0]))
        self.fake.search[("b", None)] = search_page([])
        self.fake.calls.clear()
        stats = self.run_finder(["a", "b"], NOW + timedelta(hours=1))
        self.assertFalse(stats["recent"])
        self.assertEqual(self.searches(), ["b"])
        self.assertEqual(self.complete_flags(), [0, 1])

    def test_a_run_whose_channel_checks_stopped_on_a_network_error_is_incomplete(self):
        healthy = self.fake.playlists[("UULF_young", None)]
        self.fake.playlists[("UULF_young", None)] = ("error", 503, "backendError")
        with self.assertLogs("finder", level="WARNING"):
            self.run_finder(["a"], NOW)
        self.assertEqual(self.complete_flags(), [0])
        self.fake.playlists[("UULF_young", None)] = healthy
        self.fake.calls.clear()
        stats = self.run_finder(["a"], NOW + timedelta(hours=2))
        self.assertFalse(stats["recent"])
        self.assertEqual((self.searches(), stats["anomalies"]), (["a", "a"], 2))
        self.assertEqual(self.complete_flags(), [0, 1])

    def test_the_quota_no_op_writes_no_run_and_is_not_a_recent_skip(self):
        self.run_finder(["a"], NOW)
        self.fake.search[("a", None)] = ("error", 429, "rateLimitExceeded")
        with self.assertLogs("finder", level="INFO") as logs:
            stats = self.run_finder(["a"], NOW + timedelta(days=7))
        self.assertEqual(stats, dict(NO_OP_STATS, table=True, stale=True))
        self.assertEqual([r.getMessage() for r in logs.records], [QUOTA_INFO % "rateLimitExceeded"])
        self.assertEqual(self.complete_flags(), [1])


class FirstPassTest(RunCase):
    """FIRST_PASS_PAGES: every due phrase gets its first page before any phrase gets a second."""

    def two_pages(self, *names):
        self.fake.search = {}
        for name in names:
            self.fake.search[(name, None)] = search_page(["v_new"], name + "2")
            self.fake.search[(name, name + "2")] = search_page(["v_young"])

    def test_a_small_budget_buys_a_first_page_for_every_phrase_not_two_for_the_first(self):
        self.two_pages("a", "b", "c")
        with mock.patch.object(finder, "SEARCH_BUDGET", 3):
            stats = self.run_finder(["a", "b", "c"], NOW)
        self.assertEqual(self.searches(), ["a", "b", "c"])
        self.assertEqual({k: r["searches"] for k, r in self.funnel().items()}, {"a": 1, "b": 1, "c": 1})
        self.assertEqual(stats["keywords"], 3)

    def test_what_the_first_pass_leaves_goes_to_second_pages_in_the_order_of_the_queue(self):
        self.two_pages("a", "b", "c")
        with mock.patch.object(finder, "SEARCH_BUDGET", 5):
            self.run_finder(["a", "b", "c"], NOW)
        self.assertEqual(self.searches(), ["a", "b", "c", "a", "b"])
        self.assertEqual({k: r["searches"] for k, r in self.funnel().items()}, {"a": 2, "b": 2, "c": 1})

    def test_a_phrase_that_ended_on_its_first_page_takes_no_second(self):
        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page(["v_new"], "b2"),
                            ("b", "b2"): search_page(["v_young"])}
        self.run_finder(["a", "b"], NOW)
        self.assertEqual(self.searches(), ["a", "b", "b"])
        self.assertEqual(self.funnel()["a"]["exhausted"], 1)

    def test_five_first_pass_pages_bring_back_the_old_order(self):
        self.two_pages("a", "b")
        with mock.patch.object(finder, "FIRST_PASS_PAGES", 5):
            self.run_finder(["a", "b"], NOW)
        self.assertEqual(self.searches(), ["a", "a", "b", "b"])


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
        self.assertEqual((stats["table"], stats["idle"], stats["anomalies"], stats["quota_hit"]), (True, True, 2, False))
        self.assertEqual([name for name, _ in self.book()], ["Фразы", "Подсказки", ALL_NAME, *TAB_NAMES, SMALL_NAME, finder.label(finder.stamp(LATER)), finder.label(finder.stamp(NOW)), BOTS_NAME, "Справка"])


class MainTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        (self.tmp / ".env").write_text("YT_API_KEY=k\n", encoding="utf-8")
        (self.tmp / "keywords.txt").write_text("lofi\n", encoding="utf-8")
        for state in (finder.CALLS, finder.REFUSALS, finder.LONG_PLAYLISTS, finder.SHORTS_PLAYLISTS):  # module state: main() reads it
            state.clear()
            self.addCleanup(state.clear)
        for patcher in (mock.patch.object(finder, "BASE", self.tmp),
                        mock.patch.object(finder, "API_KEY", None),  # main() sets it; restored afterwards
                        mock.patch.object(finder, "SHEETS_URL", None),
                        mock.patch.object(finder, "SHEETS_TOKEN", None),
                        mock.patch.object(finder.logging, "basicConfig"),  # no handlers leak into other tests
                        mock.patch.object(finder.logging, "FileHandler")):  # and no log file is left open
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(finder, "start_sync")  # a test run must not start a real sync process
        self.start_sync = patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(finder, "run_on_new_code")  # nor move a checkout and restart the test process
        self.run_on_new_code = patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_run_takes_new_code_before_it_starts_the_sync(self):
        """A run on new code starts the sync of that code (finder.run_on_new_code restarts the process on it)."""
        seen = []
        self.run_on_new_code.side_effect = lambda: seen.append("code")
        self.start_sync.side_effect = lambda: seen.append("sync")
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "run", side_effect=lambda *a, **k: seen.append("run") or stats), \
                self.assertLogs("finder", level="INFO"):
            finder.main()
        self.assertEqual(seen, ["code", "sync", "run"])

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
                         [(logging.INFO, QUOTA_INFO % "rateLimitExceeded"), (logging.INFO, COUNTER_INFO % (0, 0)),
                          (logging.INFO, SEARCH_LAST_NOTE % (0, 100))])  # no ERROR, no summary line
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), [".env", "keywords.txt", "last_ok.txt"])

    def test_a_recent_complete_run_is_skipped_with_exit_code_0(self):
        now = datetime.now(timezone.utc)
        with mock.patch.object(finder, "api", FakeAPI()):
            finder.run(["lofi"], [], self.tmp, now - timedelta(hours=3))
        finder.CALLS.clear()
        with mock.patch.object(finder, "api") as api, self.assertLogs("finder", level="INFO") as logs:
            finder.main()
        api.assert_not_called()
        messages = [r.getMessage() for r in logs.records]
        self.assertEqual(messages[0], RECENT_INFO % (3.0, 20))
        self.assertEqual(messages[-1], COUNTER_INFO % (0, 0))
        self.assertTrue(any(message.startswith("Итоги 1") for message in messages))

    def test_a_stale_no_op_is_a_failure(self):
        old = datetime.now(timezone.utc) - timedelta(hours=31)
        (self.tmp / "last_ok.txt").write_text(finder.stamp(old), encoding="utf-8")
        with mock.patch.object(finder, "api", side_effect=http_error(429, "rateLimitExceeded")):
            records = self.main_exits(level="INFO")
        self.assertEqual(records, [(logging.INFO, QUOTA_INFO % "rateLimitExceeded"), (logging.INFO, COUNTER_INFO % (0, 0)),
                                   (logging.INFO, SEARCH_LAST_NOTE % (0, 100)), (logging.ERROR, STALE_ERROR)])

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
                stats = dict(NO_OP_STATS, keywords=2, quota_hit=False, anomalies=3, new=1, crawled=2, channels=4,
                             videos=50, qualified=7, table=table, tabs=[3, 3, 1, 2])
                with mock.patch.object(finder, "run", return_value=stats), \
                        self.assertLogs("finder", level="INFO") as logs:
                    finder.main()  # exit code 0
                summary = (first + ": аномалий 3 (новых 1), обход добавил 2; каналов 4, видео 50, подошло 7, фраз 2; "
                                   "на вкладках 1/2/3/4: 3/3/1/2")
                self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                                 [(logging.INFO, summary), (logging.INFO, COUNTER_INFO % (0, 0))])  # the spend line is last

    def test_the_calls_this_run_spent_are_logged_after_the_summary_as_the_last_line(self):
        finder.CALLS.update({"search": 2, "videos": 3, "channels": 1})
        stats = dict(NO_OP_STATS, keywords=2, quota_hit=False, table=True)
        with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO") as logs:
            finder.main()
        messages = [r.getMessage() for r in logs.records]
        self.assertEqual(len(messages), 2)
        self.assertTrue(messages[0].startswith("Откройте аномалии.xlsx"))
        self.assertEqual(messages[1], COUNTER_INFO % (2, 4))  # 2 searches, and 3 + 1 other calls

    def test_a_run_that_only_crawled_still_prints_the_summary_and_is_no_failure(self):
        stats = dict(NO_OP_STATS, keywords=0, quota_hit=True, anomalies=1, crawled=3, channels=1, table=True,
                     tabs=[1, 1, 0, 0])
        with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO") as logs:
            finder.main()  # exit code 0: a spent search quota is no failure
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.INFO, "Откройте аномалии.xlsx: аномалий 1 (новых 0), обход добавил 3; "
                                         "каналов 1, видео 0, подошло 0, фраз 0; на вкладках 1/2/3/4: 1/1/0/0"),
                          (logging.INFO, COUNTER_INFO % (0, 0)), (logging.INFO, SEARCH_LAST_NOTE % (0, 100))])

    def test_the_calls_this_run_spent_are_logged_before_the_failure_exit_of_a_stale_run(self):
        finder.CALLS.update({"search": 2, "videos": 3, "channels": 1})
        with mock.patch.object(finder, "run", return_value=dict(NO_OP_STATS, stale=True)):
            records = self.main_exits(level="INFO")
        self.assertEqual(records, [(logging.INFO, COUNTER_INFO % (2, 4)), (logging.INFO, SEARCH_LAST_NOTE % (2, 100)),
                                   (logging.ERROR, STALE_ERROR)])

    def test_the_calls_this_run_spent_are_logged_before_the_failure_message_when_run_raises(self):
        finder.CALLS.update({"search": 2, "videos": 3, "channels": 1})
        with mock.patch.object(finder, "run", side_effect=http_error(503, "backendError")):
            records = self.main_exits(level="INFO")  # the exit code is still 1
        self.assertEqual(records, [(logging.INFO, COUNTER_INFO % (2, 4)),
                                   (logging.ERROR, "Посмотрите причину ниже: запуск не удался (backendError)")])

    def test_a_run_refused_for_the_days_units_ends_in_one_line_without_a_traceback(self):
        """The cloud watchdog may start a run after the crawl spent the day's units: the refusal line says it all."""
        for limit, traceback in (("defaultPerDayPerProject", False), (None, False), ("DefaultPerMinutePerProject", True)):
            with self.subTest(limit=limit), \
                    mock.patch.object(finder, "run", side_effect=http_error(403, "quotaExceeded", limit)), \
                    self.assertLogs("finder", level="INFO") as logs, self.assertRaises(SystemExit) as raised:
                finder.main()
            reason = finder.error_reason(http_error(403, "quotaExceeded", limit))
            last = ((logging.ERROR, "Посмотрите причину ниже: запуск не удался (%s)" % reason) if traceback
                    else (logging.WARNING, UNITS_GONE_END % reason))
            self.assertEqual(raised.exception.code, 1)
            self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records], [(logging.INFO, COUNTER_INFO % (0, 0)), last])
            self.assertEqual(bool(logs.records[-1].exc_info), traceback)

    def test_the_refusals_of_the_run_are_the_last_lines_of_a_run_and_come_right_after_the_spend_line_on_every_exit(self):
        finder.REFUSALS.extend(["search: HTTP 429, rateLimitExceeded defaultSearchListPerDayPerProject; "
                                "до отказа запросов: поисковых 100, остальных 40; пауза 3 с",
                                "videos: HTTP 403, quotaExceeded; до отказа запросов: поисковых 100, остальных 900; пауза 3 с"])
        repeated = (logging.ERROR, "Были отказы API за этот запуск (2): " + "; ".join(finder.REFUSALS))
        stats = dict(NO_OP_STATS, keywords=2, quota_hit=False, table=True)
        with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO") as logs:
            finder.main()  # a finished run: the summary, the spend line, and the refusals as the very last line
        lines = [(r.levelno, r.getMessage()) for r in logs.records]
        self.assertTrue(lines[0][1].startswith("Откройте аномалии.xlsx"))
        self.assertEqual(lines[1:], [(logging.INFO, COUNTER_INFO % (0, 0)), repeated])
        with mock.patch.object(finder, "run", return_value=dict(NO_OP_STATS, stale=True)):  # a stale no-op
            self.assertEqual(self.main_exits(level="INFO"),
                             [(logging.INFO, COUNTER_INFO % (0, 0)), repeated, (logging.ERROR, STALE_ERROR)])
        with mock.patch.object(finder, "run", side_effect=http_error(503, "backendError")):  # a run that raised
            self.assertEqual(self.main_exits(level="INFO"),
                             [(logging.INFO, COUNTER_INFO % (0, 0)), repeated,
                              (logging.ERROR, "Посмотрите причину ниже: запуск не удался (backendError)")])

    def test_a_run_whose_searches_ended_on_the_day_limit_ends_on_the_calm_note(self):
        finder.CALLS.update({"search": 92})
        stats = dict(NO_OP_STATS, keywords=2, table=True)
        with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO") as logs:
            finder.main()
        self.assertEqual((logs.records[-1].levelno, logs.records[-1].getMessage()), (logging.INFO, SEARCH_LAST_NOTE % (92, 100)))

    def test_a_loud_refusal_stays_the_very_last_line_with_no_calm_note(self):
        finder.REFUSALS.append("search: HTTP 429, rateLimitExceeded; до отказа запросов: поисковых 5, остальных 0; пауза 3 с")
        stats = dict(NO_OP_STATS, keywords=2, table=True)
        with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO") as logs:
            finder.main()
        self.assertEqual(logs.records[-1].levelno, logging.ERROR)
        self.assertFalse(any(r.getMessage().startswith("Заметка") for r in logs.records))

    def test_the_long_playlists_of_the_run_are_counted_right_after_the_spend_line(self):
        finder.LONG_PLAYLISTS.update({"read": 248, "missing": 3})
        stats = dict(NO_OP_STATS, keywords=2, quota_hit=False, table=True)
        with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO") as logs:
            finder.main()
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records][1:],
                         [(logging.INFO, COUNTER_INFO % (0, 0)), (logging.INFO, PLAYLISTS_INFO % (248, 3))])

    def test_none_read_and_five_missing_long_playlists_is_an_error_that_names_the_playlists(self):
        stats = dict(NO_OP_STATS, keywords=2, quota_hit=False, table=True)
        for counts, loud in (({"missing": 5}, True), ({"missing": 4}, False), ({"read": 1, "missing": 50}, False), ({}, False)):
            with self.subTest(counts=counts):
                finder.LONG_PLAYLISTS.clear()
                finder.LONG_PLAYLISTS.update(counts)
                with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO") as logs:
                    finder.main()
                errors = [r.getMessage() for r in logs.records if r.levelno == logging.ERROR]
                if loud:
                    self.assertEqual(len(errors), 1)
                    self.assertTrue(errors[0].startswith("YouTube, похоже, убрал плейлисты длинных видео (UULF)"), errors[0])
                    self.assertIn("не найдено 5", errors[0])
                else:
                    self.assertEqual(errors, [])

    def test_the_lost_playlists_alarm_comes_before_the_refusals_which_stay_the_very_last_line(self):
        finder.LONG_PLAYLISTS.update({"missing": 7})
        finder.REFUSALS.append("videos: HTTP 403, quotaExceeded; до отказа запросов: поисковых 100, остальных 900; пауза 3 с")
        stats = dict(NO_OP_STATS, keywords=2, quota_hit=False, table=True)
        with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO") as logs:
            finder.main()
        lines = [(r.levelno, r.getMessage()) for r in logs.records]
        self.assertEqual([level for level, _ in lines], [logging.INFO, logging.INFO, logging.INFO, logging.ERROR, logging.ERROR])
        self.assertIn("убрал плейлисты длинных видео", lines[3][1])
        self.assertTrue(lines[4][1].startswith("Были отказы API за этот запуск (1)"))

    def test_the_blacklist_files_are_optional(self):
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "run", return_value=stats) as run, self.assertLogs("finder", level="INFO"):
            finder.main()  # there is no blacklist.txt and no tags_ta.txt in the folder
        self.assertEqual(run.call_args.args[:3], (["lofi"], [], self.tmp))
        self.assertIsInstance(run.call_args.args[3], datetime)
        self.assertEqual(len(run.call_args.args), 5)
        self.assertEqual(run.call_args.args[4], finder.NO_TA)  # no tags, no rules: an empty black list of TA
        self.assertEqual(run.call_args.kwargs, {"white": [], "banned": []})  # an empty white list, no banned channels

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

    def test_the_white_tags_reach_run_as_the_white_keyword_in_priority_order(self):
        (self.tmp / "tags_white.txt").write_text("# white\n[США]\nстрана: US\nusa\n[Германия]\nстрана: DE\nязык: de\n",
                                                 encoding="utf-8")
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "run", return_value=stats) as run, self.assertLogs("finder", level="INFO"):
            finder.main()  # no Sheet: every white tag is on, in file order
        self.assertEqual(len(run.call_args.args), 5)
        white = run.call_args.kwargs["white"]
        self.assertEqual([title for title, _ in white], ["США", "Германия"])
        self.assertEqual((white[0][1]["countries"], white[1][1]["languages"]), ({"us"}, {"de"}))
        self.assertTrue(white[0][1]["words"].search("Best of USA"))

    def test_the_white_column_of_the_sheet_picks_and_orders_the_tags(self):
        (self.tmp / ".env").write_text("YT_API_KEY=k\nSHEETS_WEBHOOK_URL=https://x.invalid/exec\n"
                                       "SHEETS_WEBHOOK_TOKEN=tok\n", encoding="utf-8")
        (self.tmp / "tags_white.txt").write_text("[США]\nстрана: US\n[Германия]\nстрана: DE\n[Франция]\nстрана: FR\n",
                                                 encoding="utf-8")
        answer = json.dumps({"keywords": ["lofi"], "white": ["франция", "США"]}).encode()
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: io.BytesIO(answer)), \
                mock.patch.object(finder, "run", return_value=stats) as run, \
                self.assertLogs("finder", level="INFO"):
            finder.main()
        self.assertEqual([title for title, _ in run.call_args.kwargs["white"]], ["Франция", "США"])  # Germany is off

    def test_the_sheet_address_and_token_are_read_from_env(self):
        (self.tmp / ".env").write_text("YT_API_KEY=k\nSHEETS_WEBHOOK_URL='https://script.google.com/x/exec'\n"
                                       'SHEETS_WEBHOOK_TOKEN="tok"\n', encoding="utf-8")
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: io.BytesIO(b"{}")), \
                mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO"):
            finder.main()  # the address is only read here: no request may leave the machine
        self.assertEqual((finder.SHEETS_URL, finder.SHEETS_TOKEN), ("https://script.google.com/x/exec", "tok"))

    def test_a_run_starts_the_live_sync_before_it_searches(self):
        """So every channel the run finds reaches the Sheet within minutes, with no extra step on the machine."""
        (self.tmp / ".env").write_text("YT_API_KEY=k\nSHEETS_WEBHOOK_URL=https://script.google.com/x/exec\nSHEETS_WEBHOOK_TOKEN=t\n",
                                       encoding="utf-8")
        seen = []
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        self.start_sync.side_effect = lambda: seen.append((finder.SHEETS_URL, finder.SHEETS_TOKEN))
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: io.BytesIO(b"{}")), \
                mock.patch.object(finder, "run", side_effect=lambda *a, **k: seen.append("run") or stats), \
                self.assertLogs("finder", level="INFO"):
            finder.main()
        self.assertEqual(seen, [("https://script.google.com/x/exec", "t"), "run"])  # started once, after the address is read, before the search

    def test_the_sheet_id_comes_from_the_env_line_for_the_run_too(self):
        """The run's push reads the Sheet before it writes (finder.push_allowed), so it needs the Sheet the sync has."""
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "SHEET_ID", "DEFAULT"), mock.patch.object(finder, "run", return_value=stats), \
                self.assertLogs("finder", level="INFO"):
            finder.main()
            self.assertEqual(finder.SHEET_ID, "DEFAULT")  # no line: the Sheet the code knows
            (self.tmp / ".env").write_text("YT_API_KEY=k\nSHEETS_ID=OTHER\n", encoding="utf-8")
            finder.main()
            self.assertEqual(finder.SHEET_ID, "OTHER")

    def test_the_black_list_of_channels_file_reaches_run_as_the_banned_entries(self):
        (self.tmp / "blacklist_channels.txt").write_text("\ufeff# nursery rhymes\nhttps://www.youtube.com/@gagatimerhymes\n",
                                                        encoding="utf-8")
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder, "run", return_value=stats) as run, self.assertLogs("finder", level="INFO"):
            finder.main()
        self.assertEqual(run.call_args.kwargs["banned"], ["https://www.youtube.com/@gagatimerhymes"])

    def test_the_channel_column_of_the_sheet_reaches_run_as_the_banned_entries(self):
        (self.tmp / ".env").write_text("YT_API_KEY=k\nSHEETS_WEBHOOK_URL=https://x.invalid/exec\n"
                                       "SHEETS_WEBHOOK_TOKEN=tok\n", encoding="utf-8")
        (self.tmp / "blacklist_channels.txt").write_text("@from.the.file\n", encoding="utf-8")
        answer = json.dumps({"keywords": ["lofi"], "channels": [" @a.b ", "# a note", ""]}).encode()
        stats = dict(NO_OP_STATS, keywords=1, quota_hit=False)
        with mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: io.BytesIO(answer)), \
                mock.patch.object(finder, "run", return_value=stats) as run, \
                self.assertLogs("finder", level="INFO"):
            finder.main()
        self.assertEqual(run.call_args.kwargs["banned"], ["@a.b"])  # the Sheet wins over the file

    def test_the_summary_counts_the_banned_channels_only_when_there_were_some(self):
        for banned, extra in ((1, ", каналов из чёрного списка 1"), (0, "")):
            with self.subTest(banned=banned):
                stats = dict(NO_OP_STATS, keywords=2, quota_hit=False, anomalies=3, new=1, crawled=2, channels=4,
                             videos=50, qualified=7, table=True, tabs=[3, 3, 1, 2], banned=banned)
                with mock.patch.object(finder, "run", return_value=stats), self.assertLogs("finder", level="INFO") as logs:
                    finder.main()
                self.assertEqual(logs.records[0].getMessage(),
                                 "Откройте аномалии.xlsx: аномалий 3 (новых 1), обход добавил 2; каналов 4, видео 50, "
                                 "подошло 7, фраз 2%s; на вкладках 1/2/3/4: 3/3/1/2" % extra)


class ScorecardLogContractTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / ".env").write_text("YT_API_KEY=k\n", encoding="utf-8")
        (self.folder / "keywords.txt").write_text("lofi\n", encoding="utf-8")
        for state in (finder.CALLS, finder.REFUSALS, finder.LONG_PLAYLISTS, finder.SHORTS_PLAYLISTS):
            state.clear()
            self.addCleanup(state.clear)
        for patcher in (mock.patch.object(finder, "BASE", self.folder),
                        mock.patch.object(finder, "API_KEY", None),
                        mock.patch.object(finder, "SHEETS_URL", None),
                        mock.patch.object(finder, "SHEETS_TOKEN", None),
                        mock.patch.object(finder.logging, "basicConfig"),
                        mock.patch.object(finder.logging, "FileHandler")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_missing_database_is_a_silent_no_op_and_does_not_create_it(self):
        database = self.folder / "finder.db"
        with mock.patch.object(finder.log, "info") as info, mock.patch.object(finder.log, "warning") as warning:
            finder.log_scorecard()
        self.assertFalse(database.exists())
        info.assert_not_called()
        warning.assert_not_called()

    def test_scorecard_failure_is_a_warning_and_does_not_escape(self):
        with closing(sqlite3.connect(self.folder / "finder.db")) as con, con:
            finder.prepare(con)
        with (mock.patch.object(finder, "scorecard", side_effect=RuntimeError("scorecard failed")),
              self.assertLogs("finder", level="WARNING") as logs):
            finder.log_scorecard()
        self.assertEqual([record.getMessage() for record in logs.records],
                         ["Итоги не посчитаны: scorecard failed"])

    def test_main_logs_scorecard_lines(self):
        with closing(sqlite3.connect(self.folder / "finder.db")) as con, con:
            finder.prepare(con)
        stats = {"keywords": 1, "skipped_keywords": 0, "videos": 0, "qualified": 0, "channels": 0,
                 "anomalies": 0, "new": 0, "crawled": 0, "quota_hit": False, "stale": False,
                 "table": True, "recent": False, "idle": False, "tabs": [0, 0, 0, 0], "banned": 0}
        with (mock.patch.object(finder, "run", return_value=stats),
              mock.patch.object(finder, "scorecard", return_value=["Итоги 1. scorecard marker"]),
              self.assertLogs("finder", level="INFO") as logs):
            finder.main()
        self.assertIn("Итоги 1. scorecard marker", [record.getMessage() for record in logs.records])

    def test_idle_main_run_is_not_an_error_exit(self):
        stats = dict(NO_OP_STATS, quota_hit=False, stale=False, recent=False, idle=True)
        with mock.patch.object(finder, "run", return_value=stats) as run, self.assertLogs("finder", level="INFO"):
            finder.main()
        run.assert_called_once()
        self.assertFalse((self.folder / "finder.db").exists())


class ShippedFilesTest(unittest.TestCase):
    """The real blacklist.txt and tags_ta.txt of the repo folder: read only, no network."""

    @staticmethod
    def shipped_ta():
        library = finder.read_tags(REPO / finder.TAGS_FILE)
        rules, unknown = finder.expand_tags([title for title, _ in library.values()], library)
        assert rules and not unknown
        return finder.parse_ta(rules)

    def test_the_keyword_blacklist_accepts_an_empty_or_populated_list(self):
        terms = finder.read_lines(finder.BASE / "blacklist.txt")
        self.assertIsInstance(terms, list)
        self.assertTrue(all(isinstance(term, str) for term in terms))

    def test_an_explicit_keyword_blacklist_still_drops_a_video(self):
        found = classify([video("v", "C", "PT2H", title="ASMR music")], ["asmr"])
        self.assertEqual(found["v"]["bucket"], "blacklisted")

    def test_the_white_list_is_five_blocks_in_priority_order(self):
        library = finder.read_tags(REPO / finder.WHITE_TAGS_FILE)
        self.assertEqual([title for title, _ in library.values()], ["США", "Германия", "Франция", "South Korea", "Japan"])
        white = white_list(*library.values())
        self.assertEqual([(rules["countries"], rules["languages"]) for _, rules in white],
                         [({"us"}, {"en"}), ({"de"}, {"de"}), ({"fr"}, {"fr"}), ({"kr"}, {"ko"}), ({"jp"}, {"ja"})])
        self.assertEqual(finder.read_tags(REPO / finder.WHITE_TAGS_FILE)["сша"][1][:2], ["страна: US", "язык: en"])
        cases = [("America the Beautiful, Piano Americana", 0), ("Entspannungsmusik zum Einschlafen", 1),
                 ("Schlager und Volksmusik Deutschland", 1), ("Musique relaxante pour dormir", 2),
                 ("Chansons Françaises", 2), ("Détente et sommeil", 2), ("한국 노래 모음", 3), ("日本 音楽 BGM", 4), ("Japanese lofi", 4), ("Relaxing Piano", 5)]
        for title, rank in cases:
            self.assertEqual(finder.white_rank(white, title), rank, title)
        self.assertEqual(finder.white_rank(white, "Piano", ["de-AT"]), 1)
        self.assertEqual(finder.white_rank(white, "Piano", country="FR"), 2)
        self.assertEqual(finder.white_rank(white, "Piano", ["ko"]), 3)
        self.assertEqual(finder.white_rank(white, "Piano", country="KR"), 3)
        self.assertEqual(finder.white_rank(white, "Piano", ["ja"]), 4)
        self.assertEqual(finder.white_rank(white, "Piano", country="JP"), 4)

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

    def test_the_black_list_of_channels_has_the_nursery_rhymes_channel_first_and_every_entry_is_understood(self):
        entries = finder.read_lines(REPO / finder.CHANNELS_FILE)
        keys = [finder.channel_key(entry) for entry in entries]
        self.assertEqual(entries[0], "https://www.youtube.com/@gagatimerhymes")
        self.assertEqual(keys[0], "@gagatimerhymes")
        self.assertNotIn(None, keys)  # a typo in the shipped file would be a warning on every run
        self.assertEqual(finder.file_lists(REPO, {}, {})["channels"], entries)  # the fallback of the Sheet's column E

    def test_the_apps_script_has_the_columns_of_the_lists_in_the_order_of_list_keys(self):
        script = (REPO / "sheets_webhook.gs").read_text(encoding="utf-8")
        keys = re.search(r"const LISTS_KEYS = \[(.*?)\];", script).group(1)
        self.assertEqual(re.findall(r"'(\w+)'", keys), list(finder.LIST_KEYS))
        head = re.search(r"const LISTS_HEAD = \[(.*?)\];", script).group(1)
        self.assertEqual(len(re.findall(r"'[^']+'", head)), len(finder.LIST_KEYS))
        self.assertIn("'Чёрный список каналов'", head)


class SheetsCellTest(unittest.TestCase):
    def test_a_link_is_a_formula_and_text_that_would_run_as_one_stays_text(self):
        cases = [(None, ""), (7, 7), (53.2, 53.2), ("plain", "plain"),
                 ("https://x.y/@a", '=HYPERLINK("https://x.y/@a")'),
                 ('=IMPORTXML("u")', "'" + '=IMPORTXML("u")'), ("-- lofi --", "'-- lofi --"), ("+1", "'+1"),
                 ("@home", "'@home")]
        for value, cell in cases:
            self.assertEqual(finder.sheets_cell(value), cell)

    def test_a_text_column_is_left_as_it_is(self):
        for value in ("https://x.y/@a", "=1+1", "-- lofi --", "+1", "@home", "plain", 7):
            self.assertEqual(finder.sheets_cell(value, "@"), value)
        self.assertEqual(finder.sheets_cell(None, "@"), "")


def one_push(bodies):
    """The calls of one push put back into the list of tabs the Sheet ends up with. A push sends one tab a call and keeps
    the others in their places, so each call must hold exactly one written tab."""
    for body in bodies:
        assert len([t for t in body["sheets"] if t["mode"] != "keep"]) == 1, body["sheets"]
    written = {t["key"]: t for body in bodies for t in body["sheets"] if t["mode"] != "keep"}
    return {**bodies[0], "sheets": [written.get(t["key"], t) for t in bodies[0]["sheets"]]}


PUSH_CALLS = len(finder.SHEET_TABS) - 1  # a push writes every tab but "Списки", one call each


class SheetsPushTest(RunCase):
    URL = "https://script.google.com/macros/s/ID/exec"
    FAILED = "Google-таблица не обновилась (%s): данные сохранены, следующий запуск её допишет"

    def setUp(self):
        super().setUp()
        self.sent = []
        self.answer = b"ok 2"
        finder.WARNED_COLUMNS.clear()
        finder.WARNED_COLUMNS.add(("Подсказки", "В поиске с"))  # the pending column is said once a process: not in the logs these tests count
        self.addCleanup(finder.WARNED_COLUMNS.clear)
        for patcher in (mock.patch.object(finder, "SHEETS_URL", self.URL),
                        mock.patch.object(finder, "SHEETS_TOKEN", "TOK"),
                        mock.patch.object(finder, "read_sheet_links", return_value={}),  # the run's push reads the Sheet first: an empty one
                        mock.patch.object(finder.urllib.request, "urlopen", self.fake_urlopen)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def fake_urlopen(self, request, timeout=None):
        self.sent.append((request, timeout))
        if isinstance(self.answer, Exception):
            raise self.answer
        return io.BytesIO(self.answer)

    def test_a_run_is_pushed_as_the_four_tabs_then_the_lists_then_the_phrases_and_suggestions(self):
        self.fake.videos["v_new"]["snippet"]["tags"] = ["western gothic", "gothic"]
        self.fake.videos["v_young"]["snippet"]["tags"] = ["western gothic", "gothic"]
        with self.assertLogs("finder", level="INFO") as logs:
            self.assertTrue(self.run_finder(["a", "music gothic"], NOW, blacklist=["music"])["table"])
        self.assertEqual([r.getMessage() for r in logs.records if r.getMessage().startswith("Подсказки:")],
                         ["Подсказки: western gothic (2/2, 100%); видео с пригодными тегами: 2/6 (33%)"])
        self.assertEqual(self.query("SELECT term, channel_id, anomaly FROM suggest_hits ORDER BY term, channel_id"),
                         [{"term": "gothic", "channel_id": "C_new", "anomaly": 1},
                          {"term": "gothic", "channel_id": "C_young", "anomaly": 1},
                          {"term": "western gothic", "channel_id": "C_new", "anomaly": 1},
                          {"term": "western gothic", "channel_id": "C_young", "anomaly": 1}])
        self.assertEqual(len(self.sent), PUSH_CALLS)  # one call a tab
        for request, timeout in self.sent:
            self.assertEqual((request.full_url, request.get_method(), request.get_header("Content-type")),
                             (self.URL, "POST", "application/json"))
            self.assertEqual(timeout, finder.SHEETS_TIMEOUT)
        self.assertEqual(finder.SHEETS_TIMEOUT, 400)  # longer than the 6 minutes the script may run
        calls = [json.loads(request.data) for request, _ in self.sent]
        self.assertEqual([c["token"] for c in calls], ["TOK"] * PUSH_CALLS)
        self.assertEqual([[t["key"] for t in c["sheets"] if t["mode"] != "keep"] for c in calls],
                         [[key] for key, _ in finder.SHEET_TABS if key != "lists"])  # one written tab a call, in tab order
        self.assertTrue(all([t["key"] for t in c["sheets"]] == [key for key, _ in finder.SHEET_TABS] for c in calls))  # the others kept
        payload = one_push(calls)
        small, *tabs, lists, phrases, suggestions, help_tab, bots = payload["sheets"]  # «До монеты», the channel tabs, lists, phrases, suggestions, help, «Стали ботами»
        self.assertEqual((small["key"], small["name"], small["mode"], small["rows"]),
                         ("small", "До монеты", "replace", [finder.SMALL_HEAD]))  # the first tab; no small channel rises: its header only
        self.assertEqual({k: v for k, v in lists.items() if k != "notes"},
                         {"key": "lists", "name": "Списки", "mode": "keep"})  # only its place and its notes: the content is theirs
        self.assertEqual((bots["key"], bots["name"], bots["mode"], bots["rows"]),
                         ("bots", "Стали ботами", "replace", [finder.BOTS_HEAD]))  # the last tab but the status one; no channel turned bot: its header only
        self.assertEqual((help_tab["key"], help_tab["name"], help_tab["mode"], help_tab["rows"][0]),
                         ("help", "Справка", "replace", finder.HELP_HEAD))
        self.assertEqual((phrases["key"], phrases["name"], phrases["mode"], phrases["rows"][0]),
                         ("phrases", "Фразы", "replace", PHRASE_HEADER))
        self.assertEqual((suggestions["key"], suggestions["name"], suggestions["mode"], suggestions["widths"], suggestions["rows"][0]),
                         ("suggest", "Подсказки", "replace", SUGGEST_WIDTHS[:-1], SUGGEST_HEADER[:-1]))  # «В поиске с» waits for the owner
        self.assertEqual(suggestions["rows"], [SUGGEST_HEADER[:-1], ["western gothic", finder.label(finder.stamp(NOW))[:10],
                                                                      2, 2, "100%", '=HYPERLINK("https://www.youtube.com/@newlofi")', 1.0]])
        self.assertEqual([(t["key"], t["name"], t["mode"], t["widths"], t["rows"][0]) for t in tabs],
                         [(key, name, "replace", with_heat(ANOMALY_WIDTHS, HEAT_WIDTHS), with_heat(ANOMALY_HEADER))
                          for key, name in zip([ALL_KEY, *TAB_KEYS], [ALL_NAME, *TAB_NAMES])])
        self.assertNotIn("Аномалии", [t["name"] for t in payload["sheets"]])  # the old single tab is gone
        young = with_heat([50, "", '=HYPERLINK("%s")' % url("C_young"), 1800, 36, 1, 3600, "v_young", "2026-09-25", "", "поиск", finder.label(finder.stamp(NOW))[:10],
                          "a (0.27 видео в сутки, архианомалия)", "", "", 12.4], [0.25, "", 2.0, "", 1.0])  # a first sight has no trend; the reach 3600 / 1800 is 2, far below the norm
        new = with_heat([37.6, "", '=HYPERLINK("https://www.youtube.com/@newlofi")', 2500, 47, 2, 5000, 'Rain, "Lofi" & Chill',
                         "2026-09-30", "", "поиск", finder.label(finder.stamp(NOW))[:10],
                         "a (0.27 видео в сутки, архианомалия)", 18573.7, 9.0, 29.2], [0.25, "", 2.0, "", 1.0])
        self.assertEqual([t["rows"][1:] for t in tabs], [[young, new], [young, new], [young, new], [], []])  # both are young: all channels, tabs 1 and 2

    def test_older_runs_stay_in_the_workbook_only_and_the_tabs_show_every_channels_latest(self):
        with self.assertLogs("finder", level="INFO") as logs:
            self.run_finder(["a"], NOW)
            self.fake.search[("e", None)] = search_page(["v_new"])
            self.fake.channels["C_young"]["statistics"]["subscriberCount"] = "900"  # no longer big enough
            self.run_finder(["e"], LATER)
        suggestion_logs = [r.getMessage() for r in logs.records if r.getMessage().startswith("Подсказки:")]
        self.assertEqual(len(suggestion_logs), 2)
        self.assertTrue(all(message.startswith("Подсказки: нет;") for message in suggestion_logs))
        newest = one_push([json.loads(request.data) for request, _ in self.sent[-PUSH_CALLS:]])["sheets"]
        self.assertEqual([(t["key"], t["name"], t["mode"]) for t in newest],
                         [("small", "До монеты", "replace"),
                          *[(key, name, "replace") for key, name in zip([ALL_KEY, *TAB_KEYS], [ALL_NAME, *TAB_NAMES])],
                          ("lists", "Списки", "keep"), ("phrases", "Фразы", "replace"), ("suggest", "Подсказки", "replace"),
                          ("help", "Справка", "replace"), ("bots", "Стали ботами", "replace")])
        self.assertEqual([[r[URL] for r in t["rows"][1:]] for t in newest[1:6]],  # C_young is no longer big, but its last snapshot stays
                         [['=HYPERLINK("%s")' % url("C_young"), '=HYPERLINK("https://www.youtube.com/@newlofi")']] * 3 + [[], []])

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
        self.assertEqual(len(self.sent), PUSH_CALLS)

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

    def test_columns_that_do_not_match_name_the_tabs_and_not_the_token(self):
        self.answer = b"columns anomalies_1,suggest"
        with self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW)
        self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
                         [(logging.WARNING, "Google-таблица: у вкладок anomalies_1, suggest не совпали списки колонок, "
                                            "в таблицу ничего не записано")])
        self.assertTrue(stats["table"])

    def test_a_workbook_open_in_excel_does_not_stop_the_push(self):
        with mock.patch.object(finder.os, "replace", side_effect=PermissionError), \
                self.assertLogs("finder", level="WARNING") as logs:
            stats = self.run_finder(["a"], NOW)
        self.assertEqual([r.getMessage() for r in logs.records], [LOCKED])
        self.assertFalse(stats["table"])
        self.assertEqual(len(self.sent), PUSH_CALLS)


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
    WHITE_LIBRARY = "[США]\nстрана: US\nusa\n\n[Германия]\nстрана: DE\ndeutsch\n\n[Франция]\nстрана: FR\nmusique\n"
    KEYWORDS = "# phrases\nrelax\n\nold songs\n"
    BLACKLIST = "ambient\n# stems\nдожд\n"
    CHANNELS = "# nursery rhymes\n@gagatimerhymes\n\nUCabcdefghijklmnopqrstuv\n"
    FILE_CHANNELS = ["@gagatimerhymes", "UCabcdefghijklmnopqrstuv"]
    SHEET_CHANNELS = ["https://www.youtube.com/@Sheet.Chan", "# a note", ""]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for name, text in (("keywords.txt", self.KEYWORDS), ("blacklist.txt", self.BLACKLIST),
                           ("tags_ta.txt", self.LIBRARY), ("tags_white.txt", self.WHITE_LIBRARY),
                           ("blacklist_channels.txt", self.CHANNELS)):
            (self.folder / name).write_text(text, encoding="utf-8")
        self.sent = []
        self.answer = self.sheet(["relax", "lofi"], ["rain", 7], ["Индия", "вьетнамцы"], ["франция", "США"],
                                 self.SHEET_CHANNELS)
        for patcher in (mock.patch.object(finder, "SHEETS_URL", self.URL),
                        mock.patch.object(finder, "SHEETS_TOKEN", "TOK"),
                        mock.patch.object(finder.urllib.request, "urlopen", self.fake_urlopen)):
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def sheet(keywords, blacklist, ta, white=None, channels=None):
        """The answer of the script; one from before the white list has no "white" (white=None), one from before the
        black list of channels no "channels"."""
        lists = {"keywords": keywords, "blacklist": blacklist, "ta": ta}
        if white is not None:
            lists["white"] = white
        if channels is not None:
            lists["channels"] = channels
        return json.dumps(lists).encode()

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
                                 "ta": ["страна: IN", "hindi", "страна: VN", "nguyen"],
                                 "white": [("США", ["страна: US", "usa"]), ("Германия", ["страна: DE", "deutsch"]),
                                           ("Франция", ["страна: FR", "musique"])],  # every white tag is on, in file order
                                 "channels": self.FILE_CHANNELS})
        self.assertEqual(self.sent, [])
        self.assertFalse((self.folder / finder.LISTS_CACHE).exists())

    def test_the_sheet_wins_comments_and_blank_cells_go_and_tags_are_unrolled(self):
        lists, logs = self.load()
        self.assertEqual(lists, {"keywords": ["relax", "lofi"], "blacklist": ["rain", "7"],
                                 "ta": ["страна: IN", "hindi", "страна: VN", "nguyen"],
                                 "white": [("Франция", ["страна: FR", "musique"]), ("США", ["страна: US", "usa"])],
                                 "channels": ["https://www.youtube.com/@Sheet.Chan"]})
        self.assertEqual(logs, [(logging.INFO, "Списки из вкладки «Списки»: фраз 2, чёрный список 2, тегов ЦА 2, "
                                               "тегов белого списка 2")])
        self.assertEqual(self.cache(), {"keywords": ["relax", "lofi"], "blacklist": ["rain", "7"],
                                        "ta": ["Индия", "вьетнамцы"], "white": ["франция", "США"],  # tags, not rules
                                        "channels": ["https://www.youtube.com/@Sheet.Chan"]})

    def test_the_request_seeds_a_new_tab_from_the_files_and_offers_the_tags(self):
        self.load()
        self.assertEqual(self.sent, [{"token": "TOK", "lists": [
            {"key": "keywords", "lines": ["relax", "old songs"]},  # the comment and the blank line are not sent
            {"key": "blacklist", "lines": ["ambient", "дожд"]},
            {"key": "ta", "lines": ["Индия", "Вьетнамцы"], "choices": ["Индия", "Вьетнамцы"]},
            {"key": "white", "lines": ["США", "Германия", "Франция"], "choices": ["США", "Германия", "Франция"]},
            {"key": "channels", "lines": ["'@gagatimerhymes", "UCabcdefghijklmnopqrstuv"]}]}])  # no choices: free entries

    def test_the_last_good_read_seeds_a_tab_that_was_deleted(self):
        self.load()
        self.sent.clear()
        self.load()
        self.assertEqual([(x["key"], x["lines"]) for x in self.sent[0]["lists"]],
                         [("keywords", ["relax", "lofi"]), ("blacklist", ["rain", "7"]),
                          ("ta", ["Индия", "вьетнамцы"]), ("white", ["франция", "США"]),
                          ("channels", ['=HYPERLINK("https://www.youtube.com/@Sheet.Chan")'])])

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
        self.answer = self.sheet([], [], ["Индия"], [])
        lists, logs = self.load(level="WARNING")
        self.assertEqual(lists, {"keywords": ["relax", "old songs"], "blacklist": [], "ta": ["страна: IN", "hindi"],
                                 "white": [], "channels": self.FILE_CHANNELS})  # an emptied white column: no priority
        self.assertEqual(logs, [(logging.WARNING, "На вкладке «Списки» нет ни одной фразы: беру прежние")])
        self.assertEqual(self.cache()["blacklist"], [])

    def test_a_tag_without_a_breakdown_is_named_and_does_nothing(self):
        self.answer = self.sheet(["relax"], [], ["Индия", "Тайцы"], ["США", "Испания"])
        lists, logs = self.load(level="WARNING")
        self.assertEqual(lists["ta"], ["страна: IN", "hindi"])
        self.assertEqual(lists["white"], [("США", ["страна: US", "usa"])])
        self.assertEqual(logs, [(logging.WARNING, "Теги ЦА без разбора не действуют: Тайцы. Опишите их в tags_ta.txt"),
                                (logging.WARNING, "Теги белого списка без разбора не действуют: Испания. "
                                                  "Опишите их в tags_white.txt")])

    def test_the_white_list_keeps_the_order_of_the_column_and_names_each_tag_once(self):
        self.answer = self.sheet(["relax"], [], [], ["Франция", " америка ", "сша", "США", "германия", "Франция"])
        lists, logs = self.load(level="WARNING")
        self.assertEqual([title for title, _ in lists["white"]], ["Франция", "США", "Германия"])
        self.assertEqual(logs, [(logging.WARNING, "Теги белого списка без разбора не действуют: америка. "
                                                  "Опишите их в tags_white.txt")])

    def test_a_deployment_from_before_the_white_list_leaves_the_white_list_as_it_was(self):
        self.answer = self.sheet(["relax", "lofi"], ["rain"], ["Индия"])  # three columns only
        lists, _ = self.load()
        self.assertEqual([title for title, _ in lists["white"]], ["США", "Германия", "Франция"])  # the files: all on
        self.assertEqual(self.cache()["white"], ["США", "Германия", "Франция"])
        self.assertEqual(lists["keywords"], ["relax", "lofi"])  # the other columns are read as ever
        self.answer = self.sheet(["relax"], [], [], ["Германия"])  # the Sheet is redeployed: its own column counts
        self.assertEqual([title for title, _ in self.load()[0]["white"]], ["Германия"])
        self.answer = self.sheet(["relax"], [], [])  # ...and a redeployment back keeps the last read, not the files
        self.assertEqual([title for title, _ in self.load()[0]["white"]], ["Германия"])

    def test_a_cache_from_before_the_white_list_still_works_and_the_files_fill_the_gap(self):
        (self.folder / finder.LISTS_CACHE).write_text(json.dumps(
            {"keywords": ["old"], "blacklist": ["x"], "ta": ["Индия"]}), encoding="utf-8")
        self.answer = TimeoutError("timed out")  # the Sheet cannot be read: the cache and the files are all there is
        lists, _ = self.load(level="WARNING")
        self.assertEqual((lists["keywords"], lists["blacklist"], lists["ta"]), (["old"], ["x"], ["страна: IN", "hindi"]))
        self.assertEqual([title for title, _ in lists["white"]], ["США", "Германия", "Франция"])
        self.answer = self.sheet(["relax"], [], ["Индия"])
        self.load()
        self.assertEqual(self.sent[-1]["lists"][3], {"key": "white", "lines": ["США", "Германия", "Франция"],
                                                      "choices": ["США", "Германия", "Франция"]})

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

    def test_a_deployment_from_before_the_black_list_of_channels_leaves_the_channels_as_they_were(self):
        self.answer = self.sheet(["relax", "lofi"], ["rain"], ["Индия"], ["США"])  # four columns only
        lists, _ = self.load()
        self.assertEqual(lists["channels"], self.FILE_CHANNELS)  # the file: the Sheet has not said
        self.assertEqual(self.cache()["channels"], self.FILE_CHANNELS)
        self.assertEqual(lists["keywords"], ["relax", "lofi"])  # the other columns are read as ever
        self.answer = self.sheet(["relax"], [], [], ["США"], ["@only.one"])  # the Sheet is redeployed: its column counts
        self.assertEqual(self.load()[0]["channels"], ["@only.one"])
        self.answer = self.sheet(["relax"], [], [], ["США"])  # ...and a redeployment back keeps the last read
        self.assertEqual(self.load()[0]["channels"], ["@only.one"])

    def test_an_emptied_channel_column_is_an_empty_list_not_the_file(self):
        self.answer = self.sheet(["relax"], [], [], [], [])
        self.assertEqual(self.load()[0]["channels"], [])
        self.assertEqual(self.cache()["channels"], [])

    def test_a_cache_from_before_the_black_list_of_channels_still_works_and_the_file_fills_the_gap(self):
        (self.folder / finder.LISTS_CACHE).write_text(json.dumps(
            {"keywords": ["old"], "blacklist": ["x"], "ta": ["Индия"], "white": ["Германия"]}), encoding="utf-8")
        self.answer = TimeoutError("timed out")  # the Sheet cannot be read: the cache and the files are all there is
        lists, _ = self.load(level="WARNING")
        self.assertEqual((lists["keywords"], [t for t, _ in lists["white"]], lists["channels"]),
                         (["old"], ["Германия"], self.FILE_CHANNELS))
        self.answer = self.sheet(["relax"], [], ["Индия"])
        self.load()
        self.assertEqual(self.sent[-1]["lists"][4], {"key": "channels", "lines": ["'@gagatimerhymes", "UCabcdefghijklmnopqrstuv"]})

    def test_an_entry_that_is_no_channel_is_named_in_a_warning_and_still_handed_on(self):
        entries = ["gagatimerhymes", "https://www.youtube.com/@ok", "https://www.youtube.com/watch?v=x"]
        self.answer = self.sheet(["relax"], [], [], [], entries)
        lists, logs = self.load(level="WARNING")
        self.assertEqual(lists["channels"], entries)  # raw: run() skips what resolve_channels does not understand
        self.assertEqual(logs, [(logging.WARNING, "Не понял запись чёрного списка каналов: gagatimerhymes"),
                                (logging.WARNING, "Не понял запись чёрного списка каналов: https://www.youtube.com/watch?v=x")])

    def test_the_file_of_channels_has_comments_and_blank_lines_dropped_and_is_optional(self):
        with mock.patch.object(finder, "SHEETS_URL", None):
            self.assertEqual(finder.load_lists(self.folder)["channels"], self.FILE_CHANNELS)
            (self.folder / "blacklist_channels.txt").unlink()
            self.assertEqual(finder.load_lists(self.folder)["channels"], [])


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


# --- search cursor ---
M = finder

PLANNER_UTC = timezone.utc
PLANNER_START = datetime(2026, 10, 1, tzinfo=PLANNER_UTC)
PLANNER_NOW = datetime(2026, 10, 9, 12, tzinfo=PLANNER_UTC)
PLANNER_END = PLANNER_NOW - timedelta(hours=48)
PLANNER_PUBLISHED_AT = []


def planner_videos_in(a, b):
    return bisect_left(PLANNER_PUBLISHED_AT, b) - bisect_left(PLANNER_PUBLISHED_AT, a)


def planner_seeded_world(rate, start, stop, seed):
    rng = random.Random(seed)
    step = timedelta(days=1 / rate)
    stamp = start + timedelta(seconds=rng.random() * step.total_seconds())
    times = []
    while stamp < stop:
        times.append(stamp)
        stamp += step
    return times


def planner_planned_visit(keyword, memory, now, rng):
    visits = M.plan_visits([keyword], memory, {}, now, rng)
    if not visits:
        return None
    keyword, start, stop, probe = visits[0]
    prior = memory.get(keyword)
    days = (stop - start).total_seconds() / 86400
    pages = M.pages_wanted(days, probe, prior["wide"] if prior else False)
    found = planner_videos_in(start, stop)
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
            "from": PLANNER_START, "to": PLANNER_START + timedelta(days=1), "found": 30,
            "exhausted": True, "probe": False, "cut": False,
        })
        self.assertEqual(result["cursor"], PLANNER_START + timedelta(days=1))

    def test_sampled_and_cut_probes_return_to_their_start(self):
        for cut in (False, True):
            with self.subTest(cut=cut):
                result = M.cursor_after({
                    "from": PLANNER_START, "to": PLANNER_START + timedelta(days=30), "found": 100,
                    "exhausted": False, "probe": True, "cut": cut,
                })
                self.assertEqual(result, {"cursor": PLANNER_START, "length": 1, "wide": False, "cap": 1})

    def test_completed_probe_moves_cursor_to_its_end(self):
        end = PLANNER_START + timedelta(days=30)
        result = M.cursor_after({
            "from": PLANNER_START, "to": end, "found": 10,
            "exhausted": True, "probe": True, "cut": False,
        })
        self.assertEqual(result["cursor"], end)

    def test_incomplete_multiday_window_restarts_one_day_at_a_time(self):
        result = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START + timedelta(days=3), "found": 200,
            "exhausted": False, "probe": False, "cut": False,
        })
        self.assertEqual(result, {"cursor": PLANNER_START, "length": 1, "wide": False, "cap": 1})

    def test_cut_retries_the_same_positive_span(self):
        end = PLANNER_START + timedelta(days=2)
        result = M.cursor_after({
            "from": PLANNER_START, "to": end, "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        self.assertEqual(result, {"cursor": PLANNER_START, "length": 2, "wide": False, "cap": 2})

    def test_empty_cut_has_a_minimum_retry_cap(self):
        result = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START, "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        self.assertEqual(result["cap"], 1)

    def test_empty_cut_can_retry_a_nonempty_window(self):
        memory = {"empty": M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START, "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })}
        visits = M.plan_visits(["empty"], memory, {}, PLANNER_START + timedelta(days=3))
        self.assertGreater(visits[0][2], visits[0][1])

    def test_negative_cut_has_a_minimum_retry_cap(self):
        result = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START - timedelta(hours=1), "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        self.assertEqual(result["cap"], 1)

    def test_twenty_hour_cut_keeps_its_original_cap(self):
        result = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START + timedelta(hours=20), "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        self.assertAlmostEqual(result["cap"], 20 / 24)

    def test_split_boundary_is_stable_with_one_millisecond_offsets(self):
        short = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START + timedelta(days=1.25) - timedelta(milliseconds=1),
            "found": 50, "exhausted": False, "probe": False, "cut": False,
        })
        long = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START + timedelta(days=1.25) + timedelta(milliseconds=1),
            "found": 50, "exhausted": False, "probe": False, "cut": False,
        })
        self.assertEqual(short["cursor"], PLANNER_START + timedelta(days=1.25) - timedelta(milliseconds=1))
        self.assertEqual((short["cap"], short["wide"]), (2, True))
        self.assertEqual((long["cursor"], long["cap"], long["wide"]), (PLANNER_START, 1, False))

    def test_incomplete_window_at_split_boundary_advances_as_wide(self):
        end = PLANNER_START + timedelta(days=M.SPLIT_DAYS)
        result = M.cursor_after({
            "from": PLANNER_START, "to": end, "found": 50,
            "exhausted": False, "probe": False, "cut": False,
        })
        self.assertEqual((result["cursor"], result["length"], result["wide"], result["cap"]),
                         (end, 1, True, 2))

    def test_cut_length_rounding_is_stable_with_one_millisecond_offsets(self):
        short = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START + timedelta(days=2) - timedelta(milliseconds=1), "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        long = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START + timedelta(days=2) + timedelta(milliseconds=1), "found": 10,
            "exhausted": False, "probe": False, "cut": True,
        })
        self.assertEqual(short["length"], 2)
        self.assertEqual(long["length"], 3)

    def test_catch_up_cap_targets_about_one_hundred_fifty_videos(self):
        result = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START + timedelta(days=4), "found": 100,
            "exhausted": True, "probe": False, "cut": False,
        })
        self.assertEqual(result["cap"], 6)
        self.assertGreaterEqual(result["cap"], 2)
        self.assertLessEqual(result["cap"], 8)

    def test_empty_window_uses_a_week_and_eight_day_cap(self):
        result = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START + timedelta(days=7), "found": 0,
            "exhausted": True, "probe": False, "cut": False,
        })
        self.assertEqual(result["length"], 7)
        self.assertEqual(result["cap"], 8)

    def test_full_one_day_window_is_wide_but_zero_day_window_is_not(self):
        full = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START + timedelta(days=1), "found": 45,
            "exhausted": True, "probe": False, "cut": False,
        })
        empty = M.cursor_after({
            "from": PLANNER_START, "to": PLANNER_START, "found": 45,
            "exhausted": False, "probe": False, "cut": False,
        })
        self.assertTrue(full["wide"])
        self.assertFalse(empty["wide"])

    def test_one_day_rates_44_and_45_split_narrow_from_wide(self):
        def wide_for(found):
            return M.cursor_after({
                "from": PLANNER_START, "to": PLANNER_START + timedelta(days=1), "found": found,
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
                    "from": PLANNER_START, "to": PLANNER_START + timedelta(days=days), "found": found,
                    "exhausted": True, "probe": False, "cut": False,
                })
                self.assertEqual(result["wide"], expected)

    def test_complete_multiday_window_uses_daily_wide_threshold(self):
        for found, expected in ((135, True), (132, False)):
            with self.subTest(found=found):
                result = M.cursor_after({
                    "from": PLANNER_START, "to": PLANNER_START + timedelta(days=3), "found": found,
                    "exhausted": True, "probe": False, "cut": False,
                })
                self.assertEqual(result["wide"], expected)


class PlanVisitsTests(unittest.TestCase):
    def test_new_phrase_gets_one_thirty_day_probe(self):
        visits = M.plan_visits(["new"], {}, {}, PLANNER_NOW)
        self.assertEqual(visits, [("new", PLANNER_END - timedelta(days=30), PLANNER_END, True)])

    def test_duplicate_phrase_is_planned_once(self):
        visits = M.plan_visits(["new", "new"], {}, {}, PLANNER_NOW)
        self.assertEqual(len(visits), 1)
        self.assertEqual(visits[0][0], "new")

    def test_due_slack_skips_nineteen_hours_and_fifty_nine_minutes(self):
        memory = {"late": {
            "cursor": PLANNER_END - timedelta(hours=19, minutes=59), "length": 1,
            "wide": False, "cap": 1,
        }}
        self.assertEqual(M.plan_visits(["late"], memory, {}, PLANNER_NOW), [])

    def test_due_slack_includes_exactly_twenty_hours(self):
        memory = {"due": {
            "cursor": PLANNER_END - timedelta(hours=20), "length": 1,
            "wide": False, "cap": 1,
        }}
        visits = M.plan_visits(["due"], memory, {}, PLANNER_NOW)
        self.assertEqual(visits, [("due", PLANNER_END - timedelta(hours=20), PLANNER_END, False)])

    def test_due_slack_boundary_is_stable_with_one_millisecond_offsets(self):
        for waited, expected_count in (
            (timedelta(hours=20) - timedelta(milliseconds=1), 0),
            (timedelta(hours=20) + timedelta(milliseconds=1), 1),
        ):
            with self.subTest(waited=waited):
                memory = {"phrase": {
                    "cursor": PLANNER_END - waited, "length": 1, "wide": False, "cap": 1,
                }}
                self.assertEqual(len(M.plan_visits(["phrase"], memory, {}, PLANNER_NOW)), expected_count)

    def test_history_is_cut_to_thirty_days_and_window_respects_cap(self):
        old = {"cursor": PLANNER_END - timedelta(days=100), "length": 1, "wide": False, "cap": 2.5}
        visits = M.plan_visits(["old"], {"old": old}, {}, PLANNER_NOW)
        self.assertEqual(visits[0][1], PLANNER_END - timedelta(days=30))
        self.assertLessEqual((visits[0][2] - visits[0][1]).total_seconds(), 2.5 * 86400)
        self.assertLessEqual(visits[0][2], PLANNER_END)

    def test_wide_phrase_moves_to_the_newest_split_window(self):
        memory = {"wide": {
            "cursor": PLANNER_END - timedelta(days=10), "length": 1,
            "wide": True, "cap": 3,
        }}
        visits = M.plan_visits(["wide"], memory, {}, PLANNER_NOW)
        self.assertEqual(visits[0][1], PLANNER_END - timedelta(days=1.25))
        self.assertEqual(visits[0][2], PLANNER_END)

    def test_waited_days_are_multiplied_by_weight(self):
        memory = {
            "short": {"cursor": PLANNER_END - timedelta(days=2), "length": 1, "wide": False, "cap": 1},
            "weighted": {"cursor": PLANNER_END - timedelta(days=1), "length": 1, "wide": False, "cap": 1},
        }
        visits = M.plan_visits(["short", "weighted"], memory, {"short": 0.5, "weighted": 2}, PLANNER_NOW)
        self.assertEqual([visit[0] for visit in visits], ["weighted", "short"])

    def test_wide_phrase_priority_uses_its_actual_wait(self):
        memory = {
            "wide": {"cursor": PLANNER_END - timedelta(days=10), "length": 1, "wide": True, "cap": 3},
            "narrow": {"cursor": PLANNER_END - timedelta(days=2), "length": 1, "wide": False, "cap": 1},
        }
        visits = M.plan_visits(["wide", "narrow"], memory, {}, PLANNER_NOW)
        self.assertEqual([visit[0] for visit in visits], ["wide", "narrow"])
        self.assertEqual(visits[0][1], PLANNER_END - timedelta(days=1.25))

    def test_thirty_day_window_clamp_preserves_relative_queue_wait(self):
        memory = {
            "older": {"cursor": PLANNER_END - timedelta(days=60), "length": 1, "wide": False, "cap": 1},
            "less_old": {"cursor": PLANNER_END - timedelta(days=40), "length": 1, "wide": False, "cap": 1},
        }
        visits = M.plan_visits(["older", "less_old"], memory, {}, PLANNER_NOW, random.Random(1))
        self.assertEqual([visit[0] for visit in visits], ["older", "less_old"])
        self.assertEqual([visit[1] for visit in visits], [PLANNER_END - timedelta(days=30)] * 2)


class WalkSimulationTests(unittest.TestCase):
    def test_280_videos_per_day_stays_short_and_keeps_moving(self):
        for run_number, pause_hours in enumerate((36, 48)):
            with self.subTest(pause_hours=pause_hours):
                PLANNER_PUBLISHED_AT[:] = planner_seeded_world(
                    280, PLANNER_NOW - timedelta(days=230), PLANNER_NOW + timedelta(days=30), run_number,
                )
                memory = {}
                now = PLANNER_NOW
                previous_regular = None
                regular_days = []
                for _ in range(10):
                    result = planner_planned_visit("fast", memory, now, random.Random(7))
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
        PLANNER_PUBLISHED_AT[:] = planner_seeded_world(20, PLANNER_NOW - timedelta(days=230), PLANNER_NOW + timedelta(days=100), 20)
        memory = {}
        now = PLANNER_NOW
        completed_end = None
        let_go_days = 0.0
        unexplained_gaps = 0
        regular_count = 0
        for _ in range(25):
            prior = memory.get("steady")
            result = planner_planned_visit("steady", memory, now, random.Random(9))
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
        PLANNER_PUBLISHED_AT[:] = planner_seeded_world(30, PLANNER_NOW - timedelta(days=230), PLANNER_NOW + timedelta(days=100), 30)
        memory = {}
        now = PLANNER_NOW
        caught_up_by = None
        regular_days = []
        for run_number in range(20):
            result = planner_planned_visit("catchup", memory, now, random.Random(12))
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
        PLANNER_PUBLISHED_AT[:] = planner_seeded_world(40, PLANNER_NOW - timedelta(days=230), PLANNER_NOW + timedelta(days=150), 40)
        memory = {}
        now = PLANNER_NOW
        let_go_days = 0.0
        end = None
        for _ in range(25):
            prior = memory.get("lagging")
            result = planner_planned_visit("lagging", memory, now, random.Random(13))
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
        now = PLANNER_START + timedelta(days=8)
        end = now - timedelta(hours=48)
        first = M.plan_visits(["split"], {"split": {
            "cursor": PLANNER_START, "length": 3, "wide": False, "cap": 3,
        }}, {}, now)
        self.assertEqual(first[0][1:3], (PLANNER_START, PLANNER_START + timedelta(days=3)))
        split = M.cursor_after({
            "from": first[0][1], "to": first[0][2], "found": 151,
            "exhausted": False, "probe": False, "cut": False,
        })
        self.assertEqual(split, {"cursor": PLANNER_START, "length": 1, "wide": False, "cap": 1})

        second = M.plan_visits(["split"], {"split": split}, {}, now)
        self.assertEqual(second[0][1:3], (PLANNER_START, PLANNER_START + timedelta(days=1)))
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
        now = PLANNER_START + timedelta(days=42)
        end = now - timedelta(hours=48)
        memory = {"paused": {
            "cursor": PLANNER_START, "length": 1, "wide": False, "cap": 8,
        }}
        visits = M.plan_visits(["paused"], memory, {}, now)
        self.assertEqual(visits[0][1], end - timedelta(days=30))
        let_go_days = (visits[0][1] - PLANNER_START).total_seconds() / 86400
        self.assertEqual(let_go_days, 10)


class PlannerInvariantTests(unittest.TestCase):
    def test_seeded_random_walk_invariants_over_five_hundred_runs(self):
        rng = random.Random(20261009)
        rates = [0.2, 300.0] + [rng.uniform(0.2, 300.0) for _ in range(18)]
        self.assertEqual(len(rates), 20)
        self.assertGreaterEqual(min(rates), 0.2)
        self.assertLessEqual(max(rates), 300.0)
        world_start = PLANNER_NOW - timedelta(days=210)
        world_stop = PLANNER_NOW + timedelta(days=160)
        run_count = 0
        let_go_days = 0.0
        wide_skipped_days = 0.0

        for phrase_number, rate in enumerate(rates):
            PLANNER_PUBLISHED_AT[:] = planner_seeded_world(rate, world_start, world_stop, phrase_number)
            keyword = f"p{phrase_number}"
            memory = {}
            now = PLANNER_NOW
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
                result = planner_planned_visit(keyword, memory, now, random.Random(phrase_number + run_number))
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
        visits = M.plan_visits(keywords, {}, {}, PLANNER_NOW, random.Random(41))
        self.assertEqual([visit[0] for visit in visits], ["beta", "epsilon", "alpha", "gamma", "delta"])

    def test_future_cursor_is_skipped_and_never_emits_a_future_window(self):
        future = {"cursor": PLANNER_END + timedelta(days=4), "length": 1, "wide": False, "cap": 2}
        visits = M.plan_visits(["future", "new"], {"future": future}, {}, PLANNER_NOW)
        self.assertEqual([visit[0] for visit in visits], ["new"])
        self.assertTrue(all(visit[2] <= PLANNER_END for visit in visits))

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

BOOK_NOW = datetime(2026, 10, 9, 12, tzinfo=timezone.utc)


def book_add_row(con, run_at, keyword, **cells):
    row = dict(run_at=finder.stamp(run_at), keyword=keyword, found=0,
               blacklisted=0, ta=0, live_or_bad=0, too_short=0,
               qualified=0, channels=0, anomalies=0, cut=0)
    if "window_from" in cells:
        row.update(searches=1, probe=0, exhausted=1, let_go=0, on_topic=0,
                   views_n=0, views_sum=0, ratio_n=0, ratio_sum=0,
                   new_anomalies=0, crawl_anomalies=0, core=None,
                   core_anomalies=0, core_fresh=0, arch=0,
                   arch_luck=None, head_found=0, head_new=0, deep_new=0)
    row.update(cells)
    for key in ("window_from", "window_to"):
        if isinstance(row.get(key), datetime):
            row[key] = finder.stamp(row[key])
    con.execute("INSERT INTO funnel (%s) VALUES (%s)" %
                (", ".join(row), ", ".join("?" for _ in row)), tuple(row.values()))


class FindsTest(unittest.TestCase):
    """finds_of / finds_cell: which phrases found an anomaly channel, for the column «Найден фразами»."""

    def test_finds_of_takes_the_flag_and_the_videos_a_day_from_the_visit_of_the_phrase(self):
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        finder.prepare(con)
        start = BOOK_NOW - timedelta(days=2)
        book_add_row(con, BOOK_NOW, "banjo", window_from=start, window_to=BOOK_NOW, core=3, arch=1)
        book_add_row(con, BOOK_NOW, "wide", window_from=start, window_to=BOOK_NOW, core=None)  # not read to the end
        at = finder.stamp(BOOK_NOW)
        con.executemany("INSERT INTO finds VALUES (?, ?, ?)", [(at, "C1", "banjo"), (at, "C1", "wide"), (at, "C1", "gone")])

        self.assertEqual(finder.finds_of(con), {"C1": [(at, "banjo", True, 1.5), (at, "gone", False, None),
                                                       (at, "wide", False, None)]})

    def test_the_cell_names_the_flagged_phrases_first_then_the_smallest_sets_and_at_most_three(self):
        found = [("1", "wide", False, None), ("1", "busy", False, 40.0), ("1", "quiet", False, 0.5),
                 ("1", "tiny", False, 0.04), ("1", "banjo", True, 1.5)]
        self.assertEqual(finder.finds_cell(found, "9"),
                         "banjo (1.5 видео в сутки, архианомалия), tiny (0.04 видео в сутки), quiet (0.5 видео в сутки)")
        self.assertEqual(finder.finds_cell(found[:1], "9"), "wide")  # nothing known about its set: just the phrase
        self.assertEqual(finder.finds_cell([], "9"), "")
        self.assertEqual(finder.finds_cell([("1", "crowd", False, 99.6), ("2", "mob", False, 120.0)], "9"),
                         "crowd (100 видео в сутки), mob (120 видео в сутки)")  # never "1e+02"

    def test_a_later_visit_replaces_an_earlier_one_and_a_run_sheet_sees_only_the_runs_up_to_it(self):
        found = [("1", "banjo", False, 9.0), ("3", "banjo", True, 1.5), ("3", "fiddle", False, 2.0)]
        self.assertEqual(finder.finds_cell(found, "2"), "banjo (9 видео в сутки)")
        self.assertEqual(finder.finds_cell(found, "3"), "banjo (1.5 видео в сутки, архианомалия), fiddle (2 видео в сутки)")


    def test_a_tag_written_without_spaces_is_the_phrase_it_spells(self):
        con = database()
        self.addCleanup(con.close)
        for term in ("outlawcountry", "dark_country", "outlawcountry music", "red dirt"):
            hit(con, "2026-10-09T12:00:00+00:00", term, "a1", 1)
            hit(con, "2026-10-09T12:00:00+00:00", term, "a2", 1)

        got = M.suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), ["Outlaw Country", "dark country"],
                          lambda term: False)

        self.assertEqual({r["term"] for r in got}, {"outlawcountry music", "red dirt"})

class FindsRunTest(RunCase):
    def test_a_run_remembers_the_phrase_of_each_anomaly_and_shows_it_in_its_sheet_and_tabs(self):
        self.run_finder(["a"], NOW)
        self.assertEqual({(r["channel_id"], r["keyword"]) for r in self.query("SELECT * FROM finds")},
                         {("C_new", "a"), ("C_young", "a")})
        cell = "a (0.27 видео в сутки, архианомалия)"  # 8 videos in its 30-day probe, flagged: small, with a fresh anomaly
        self.assertEqual({r[2]: r[12] for r in self.sheet(NOW)[1:]}, {url("C_young"): cell, "https://www.youtube.com/@newlofi": cell})
        self.assertEqual([r[12] for r in self.tab(1)[1:]], [cell, cell])

    def test_a_later_run_adds_its_phrase_to_the_channel_and_leaves_the_older_sheet_alone(self):
        self.run_finder(["a"], NOW)
        before = [r[12] for r in self.sheet(NOW)[1:]]
        self.fake.search[("e", None)] = search_page(["v_new"])
        self.run_finder(["e"], LATER)
        self.assertEqual([r[12] for r in self.sheet(NOW)[1:]], before)
        newest = {r[2]: r[12] for r in self.sheet(LATER)[1:]}
        self.assertEqual(newest["https://www.youtube.com/@newlofi"],
                         "a (0.27 видео в сутки, архианомалия), e (0.033 видео в сутки)")
        self.assertEqual(newest[url("C_young")], "a (0.27 видео в сутки, архианомалия)")  # the later run did not find it


class MigrationTest(unittest.TestCase):
    def test_old_rows_survive_idempotent_migration_with_empty_new_cells(self):
        con = sqlite3.connect(":memory:")
        self.addCleanup(con.close)
        finder.prepare(con)
        book_add_row(con, BOOK_NOW, "old phrase", found=12, qualified=8, cut=1)
        M.prepare(con)
        M.prepare(con)
        columns = {r[1] for r in con.execute("PRAGMA table_info(funnel)")}
        self.assertEqual(len(columns), 32)
        self.assertNotIn("total_est", columns)
        self.assertTrue({name for name, _ in M.FUNNEL_V5} <= columns)
        values = con.execute("SELECT %s FROM funnel" % ", ".join(n for n, _ in M.FUNNEL_V5)).fetchone()
        self.assertTrue(all(v is None for v in values))
        self.assertEqual(M.phrase_rows(con), ([], {}))
        name, widths, rows = M.phrase_sheet_of(con)
        self.assertEqual((name, len(widths), rows[0]), ("Фразы", 31, M.PHRASE_HEAD))
        self.assertEqual(len(rows[1]), 31)
        self.assertEqual(rows[1][:3], [finder.label(finder.stamp(BOOK_NOW)), "old phrase", finder.label(finder.stamp(BOOK_NOW))[:10]])
        self.assertEqual(rows[1][3:9], [None] * 6)
        self.assertEqual(rows[1][9:18], [12, 0, 0, 0, 0, 8, 0, 0, "да"])
        self.assertEqual(rows[1][18:], [None] * 13)
        con.execute("INSERT INTO video_views VALUES (?, ?, ?, ?, ?)", (finder.stamp(BOOK_NOW), "v", 2.5, 100, 1))
        M.prepare(con)
        self.assertEqual(tuple(con.execute("SELECT age, views, full FROM video_views").fetchone()), (2.5, 100, 1))


class BookTest(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.addCleanup(self.con.close)
        M.prepare(self.con)

    def test_running_totals_keep_per_visit_copies_and_count_only_known_sizes(self):
        old = BOOK_NOW - timedelta(days=5)
        book_add_row(self.con, BOOK_NOW, "a", window_from=BOOK_NOW - timedelta(days=2), window_to=BOOK_NOW,
                searches=2, found=100, exhausted=0, views_n=1, views_sum=900,
                ratio_n=1, ratio_sum=3)
        book_add_row(self.con, old, "b", window_from=old - timedelta(days=1), window_to=old,
                found=7, core=7)
        book_add_row(self.con, old, "a", window_from=old - timedelta(days=3), window_to=old,
                found=12, core=6, views_n=2, views_sum=301, ratio_n=2, ratio_sum=3)
        rows, last = M.phrase_rows(self.con)
        self.assertEqual([(r["run_at"], r["keyword"]) for r in rows],
                         [(finder.stamp(old), "a"), (finder.stamp(old), "b"), (finder.stamp(BOOK_NOW), "a")])
        self.assertEqual(rows[0]["t"], dict(run_at=finder.stamp(old), searches=1, found=12,
                         views_n=2, views_sum=301, ratio_n=2, ratio_sum=3,
                         ex_found=6, ex_days=3, best=4, new=0))
        self.assertEqual(last["a"], dict(run_at=finder.stamp(BOOK_NOW), searches=3, found=112,
                         views_n=3, views_sum=1201, ratio_n=3, ratio_sum=6,
                         ex_found=6, ex_days=3, best=50, new=0))
        self.assertEqual(last["b"]["found"], 7)
        self.assertEqual(M.phrase_rows(self.con, until=finder.stamp(old))[1]["a"], rows[0]["t"])
        last["a"]["found"] = 999
        self.assertEqual(rows[-1]["t"]["found"], 112)

    def test_typical_rate_uses_active_known_phrase_median_including_boundary(self):
        last = {
            "a": dict(run_at=finder.stamp(BOOK_NOW), ex_found=2, ex_days=1),
            "b": dict(run_at=finder.stamp(BOOK_NOW - timedelta(days=30)), ex_found=12, ex_days=2),
            "stale": dict(run_at=finder.stamp(BOOK_NOW - timedelta(days=30, seconds=1)), ex_found=999, ex_days=1),
            "unknown": dict(run_at=finder.stamp(BOOK_NOW), ex_found=0, ex_days=0),
        }
        self.assertEqual(M.typical_rate(last), 4)
        self.assertEqual(M.typical_rate({}), 0.0)
        self.assertEqual(M.typical_rate({"unknown": last["unknown"]}), 0.0)

    def test_memory_uses_newest_visit_and_cumulative_score_weights(self):
        for run, end, found, core, exhausted, probe, cut in [
            (BOOK_NOW - timedelta(days=3), BOOK_NOW - timedelta(days=5), 20, 20, 1, 0, 0),
            (BOOK_NOW, BOOK_NOW - timedelta(days=2), 45, None, 0, 0, 1),
        ]:
            book_add_row(self.con, run, "a", window_from=end - timedelta(days=1), window_to=end,
                    found=found, core=core, exhausted=exhausted, probe=probe, cut=cut,
                    ratio_n=5, ratio_sum=10)
        book_add_row(self.con, BOOK_NOW, "b", window_from=BOOK_NOW - timedelta(days=32),
                window_to=BOOK_NOW - timedelta(days=2), found=3, core=3, probe=1)
        book_add_row(self.con, BOOK_NOW, "legacy")
        rows, last = M.phrase_rows(self.con)
        memory, weights = M.search_memory(self.con)
        self.assertEqual(set(memory), {"a", "b"})
        self.assertEqual(M.visit_of(rows[-2]), {
            "from": BOOK_NOW - timedelta(days=3), "to": BOOK_NOW - timedelta(days=2),
            "found": 45, "exhausted": False, "probe": False, "cut": True})
        for keyword in ("a", "b"):
            row = next(r for r in reversed(rows) if r["keyword"] == keyword)
            self.assertEqual(memory[keyword], M.cursor_after(M.visit_of(row)))
            self.assertAlmostEqual(weights[keyword], M.weight_of(M.key_score(last[keyword], M.typical_rate(last))))
        self.assertEqual(memory["a"]["cursor"], BOOK_NOW - timedelta(days=3))
        self.assertFalse(memory["a"]["wide"])
        self.assertEqual(memory["b"]["length"], 7)

    def test_sheet_keeps_first_added_date_and_active_unsearched_totals(self):
        old = BOOK_NOW - timedelta(days=40)
        previous = BOOK_NOW - timedelta(days=30)
        book_add_row(self.con, old, "quiet")
        book_add_row(self.con, previous, "quiet", window_from=previous - timedelta(days=7),
                window_to=previous, found=9, core=9, views_n=2, views_sum=301)
        stale = previous - timedelta(seconds=1)
        book_add_row(self.con, stale, "stale", window_from=stale - timedelta(days=1), window_to=stale)
        book_add_row(self.con, BOOK_NOW, "current", window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW, found=1, core=1)
        name, widths, table = M.phrase_sheet_of(self.con)
        self.assertEqual((name, widths, table[0]), ("Фразы", M.PHRASE_WIDTHS, M.PHRASE_HEAD))
        self.assertTrue(all(len(r) == 31 for r in table))
        latest = {r[1]: r for r in table[1:] if r[0] == finder.label(finder.stamp(BOOK_NOW))}
        self.assertEqual(set(latest), {"current", "quiet"})
        quiet = latest["quiet"]
        self.assertEqual(quiet[2], finder.label(finder.stamp(old))[:10])
        self.assertEqual(quiet[3:8], [1, 9, 2, 150, None])
        self.assertEqual(quiet[9:19], [None] * 9 + [0])
        self.assertEqual({r[2] for r in table[1:] if r[1] == "quiet"}, {quiet[2]})
        self.assertIsNone(latest["current"][6])

    def test_latest_sheet_includes_active_legacy_only_phrases(self):
        first = BOOK_NOW - timedelta(days=30)
        book_add_row(self.con, first, "legacy", found=17)
        book_add_row(self.con, first - timedelta(seconds=1), "stale legacy", found=99)
        book_add_row(self.con, BOOK_NOW, "new", window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW)
        latest = {r[1]: r for r in M.phrase_sheet_of(self.con)[2][1:]
                  if r[0] == finder.label(finder.stamp(BOOK_NOW))}
        self.assertEqual(set(latest), {"new", "legacy"})
        row = latest["legacy"]
        self.assertEqual(len(row), 31)
        self.assertEqual(row[2], finder.label(finder.stamp(first))[:10])
        # Totals start at v5, so no v5 visits mean zero, not 17 old videos.
        self.assertEqual(row[3:9], [0, 0, 0, None, None, 1.0])
        self.assertEqual(row[18], 0)
        self.assertEqual(row[26], "")
        self.assertEqual(row[27:], [None, None, None, None])  # no new anomalies in the list: no "Урожай ×"

    def test_sheet_sorts_raw_run_time_then_arch_luck_score_and_phrase(self):
        common = dict(window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW, found=4,
                      core=4, ratio_n=10, ratio_sum=10)
        for phrase, fields in [
            ("plain-b", {}), ("arch-b", dict(arch=1, arch_luck=.1)),
            ("strong", dict(ratio_sum=30)), ("arch-a", dict(arch=1, arch_luck=.01)),
            ("plain-a", {}),
        ]:
            book_add_row(self.con, BOOK_NOW, phrase, **(common | fields))
        book_add_row(self.con, BOOK_NOW - timedelta(days=1), "old", **(common | dict(arch=1, arch_luck=0)))
        # Equal display labels cannot collapse runs or change their chronological order.
        with patch.object(M, "label", return_value="2026-10-09 00.00"):
            table = M.phrase_sheet_of(self.con)[2]
        self.assertEqual([r[1] for r in table[1:]],
                         ["arch-a", "arch-b", "strong", "old", "plain-a", "plain-b", "old"])
        self.assertEqual([table[1][25], table[2][25]], ["да (случайно в 1%)", "да (случайно в 10%)"])

    def test_sheet_reports_completeness_and_renamed_growth(self):
        for i in range(4):
            end = BOOK_NOW - timedelta(days=21 - 7 * i)
            book_add_row(self.con, end, "growing", window_from=end - timedelta(days=7), window_to=end,
                    found=14 if i < 2 else 28, core=14 if i < 2 else 28)
        book_add_row(self.con, BOOK_NOW, "topic", window_from=BOOK_NOW - timedelta(days=2), window_to=BOOK_NOW,
                found=50, core=6, exhausted=0)
        book_add_row(self.con, BOOK_NOW, "sample", window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW,
                found=50, exhausted=0)
        table = M.phrase_sheet_of(self.con)[2]
        latest = {r[1]: r for r in table[1:] if r[0] == finder.label(finder.stamp(BOOK_NOW))}
        self.assertEqual(table[0][26], "Рост числа новых видео")
        self.assertEqual(latest["growing"][21:23], ["да", 4.0])
        self.assertEqual(latest["growing"][26], 2.0)
        self.assertEqual(latest["topic"][21:23], ["по теме", 3.0])
        self.assertEqual(latest["sample"][21:23], ["нет", None])
        self.assertEqual(latest["sample"][26], "")

    def test_yield_cells_are_per_search_per_video_and_a_smoothed_multiplier(self):
        t = {"new": 3.0, "searches": 4, "found": 200}
        # 75 per 100 searches, 15 per 1000 videos; (3 + 5 * 0.5) / (4 + 5) = 0.611 a search over the list's 0.5 = 1.22
        self.assertEqual(M.yield_cells(t, 0.5), [75.0, 15.0, 1.22])
        self.assertEqual(M.yield_cells({"new": 0.0, "searches": 0, "found": 0}, 0.5), [None, None, 1.0])  # nothing known: average
        self.assertEqual(M.yield_cells(t, 0.0), [75.0, 15.0, None])  # the list has found nothing yet: no multiplier
        with patch.object(M, "YIELD_PRIOR_SEARCHES", 0):
            self.assertEqual(M.yield_cells(t, 0.5)[2], 1.5)  # the raw yield: 0.75 over 0.5
            self.assertEqual(M.yield_cells({"new": 0.0, "searches": 0, "found": 0}, 0.5), [None, None, None])  # nothing searched: no division

    def test_running_totals_add_up_new_anomalies_of_the_search_and_of_the_crawl(self):
        old = BOOK_NOW - timedelta(days=5)
        book_add_row(self.con, old, "a", window_from=old - timedelta(days=3), window_to=old, new_anomalies=1.5, crawl_anomalies=0.5)
        book_add_row(self.con, BOOK_NOW, "a", window_from=BOOK_NOW - timedelta(days=2), window_to=BOOK_NOW, new_anomalies=None)
        rows, last = M.phrase_rows(self.con)
        self.assertEqual([r["t"]["new"] for r in rows], [2.0, 2.0])
        self.assertEqual(last["a"]["new"], 2.0)

    def test_the_sheet_ends_with_the_yield_of_the_phrase_and_the_channels_of_the_visit(self):
        for keyword, searches, found, new in (("rich", 2, 100, 4.0), ("poor", 2, 100, 0.0)):
            book_add_row(self.con, BOOK_NOW, keyword, window_from=BOOK_NOW - timedelta(days=2), window_to=BOOK_NOW,
                         searches=searches, found=found, qualified=80, channels=20, new_anomalies=new)
        table = M.phrase_sheet_of(self.con)[2]
        self.assertEqual(table[0][27:], ["Новых на 100 поисков", "Новых на 1000 видео", "Урожай ×", "Каналов на 100 видео"])
        rows = {r[1]: r for r in table[1:]}
        # the list found 4 in 4 searches: 1.0 a search. rich: (4 + 5) / (2 + 5) = 1.29; poor: 5 / 7 = 0.71
        self.assertEqual(rows["rich"][27:], [200.0, 40.0, 1.29, 25.0])
        self.assertEqual(rows["poor"][27:], [0.0, 0.0, 0.71, 25.0])

    def test_old_cumulative_cells_stay_fixed_when_typical_rate_changes(self):
        old = BOOK_NOW - timedelta(days=1)
        book_add_row(self.con, old, "a", window_from=old - timedelta(days=1), window_to=old,
                found=2, core=2, views_n=3, views_sum=601, ratio_n=3, ratio_sum=9)
        before = M.phrase_sheet_of(self.con)[2][1]
        book_add_row(self.con, BOOK_NOW, "b", window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW,
                found=100, core=100)
        after = next(r for r in M.phrase_sheet_of(self.con)[2][1:]
                     if r[:2] == before[:2])
        self.assertEqual(after[:8], before[:8])
        self.assertEqual(after[9:], before[9:])
        self.assertNotEqual(after[8], before[8])

    def test_scorecard_empty_and_legacy_only_are_silent(self):
        self.assertEqual(M.scorecard(self.con), [])
        self.assertEqual(M.channel_lines(self.con, BOOK_NOW), (None, None))
        book_add_row(self.con, BOOK_NOW, "legacy")
        self.assertEqual(M.scorecard(self.con), [])

    def test_scorecard_uses_only_rows_with_known_topic_counts(self):
        for keyword, found, on_topic in [("known", 10, 8), ("unknown", 5, None)]:
            book_add_row(self.con, BOOK_NOW, keyword, window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW,
                    found=found, on_topic=on_topic)
        line = next(s for s in M.scorecard(self.con) if s.startswith("Итоги 5."))
        self.assertEqual(line, "Итоги 5. В этом запуске все слова фразы есть у 80% найденных видео; меньше всего у: known (80%)")

    def test_nullable_v5_metrics_do_not_break_scorecard_or_sheet(self):
        cells = {key: None for key, _ in M.FUNNEL_V5}
        cells.update(window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW)
        book_add_row(self.con, BOOK_NOW, "nullable", found=5, **cells)
        lines = M.scorecard(self.con)
        self.assertEqual([int(s.split('.')[0].split()[-1]) for s in lines], [1, 2, 3, 4])
        self.assertIn("последние 7 суток 0, на 100 поисков 0.0 (поисков 0)", lines[0])
        self.assertEqual(M.phrase_rows(self.con)[1]["nullable"]["searches"], 0)
        row = M.phrase_sheet_of(self.con)[2][1]
        self.assertEqual(len(row), 31)
        self.assertEqual(row[18], 0)

    def test_incomplete_window_is_displayed_as_legacy_and_not_scored(self):
        book_add_row(self.con, BOOK_NOW, "partial", window_from=BOOK_NOW - timedelta(days=1), window_to=None)
        self.assertEqual(M.phrase_rows(self.con), ([], {}))
        self.assertEqual(M.scorecard(self.con), [])
        row = M.phrase_sheet_of(self.con)[2][1]
        self.assertEqual(len(row), 31)
        self.assertEqual(row[3:9], [None] * 6)
        self.assertEqual(row[18:], [None] * 13)
    def test_scorecard_reports_numeric_week_month_windows_flags_and_pages(self):
        end = BOOK_NOW - timedelta(days=2)
        for phrase, days, cells in [
            ("narrow", 2, dict(found=10, core=10, new_anomalies=2, crawl_anomalies=1,
                               core_fresh=1, arch=1, arch_luck=.1, on_topic=8)),
            ("topic", 3, dict(found=60, core=6, searches=2, exhausted=0, new_anomalies=1,
                              crawl_anomalies=1, let_go=2.5, core_fresh=1, on_topic=6,
                              head_found=50, head_new=1, deep_new=1)),
            ("sample", 1, dict(found=100, searches=2, exhausted=0, new_anomalies=4,
                               on_topic=20, head_found=50, head_new=3, deep_new=1)),
            ("retry", 4, dict(found=40, exhausted=0, let_go=1)),
            ("probe", 30, dict(found=1, core=1, probe=1, new_anomalies=99, on_topic=1)),
        ]:
            book_add_row(self.con, BOOK_NOW, phrase, window_from=end - timedelta(days=days), window_to=end, **cells)
        prior = BOOK_NOW - timedelta(days=8)
        book_add_row(self.con, prior, "prior", window_from=prior - timedelta(days=4),
                window_to=prior - timedelta(days=2), found=10, core=10, searches=2, new_anomalies=2)
        stale = BOOK_NOW - timedelta(days=31)
        book_add_row(self.con, stale, "stale", window_from=stale - timedelta(days=1), window_to=stale,
                found=999, new_anomalies=999)
        lines = M.scorecard(self.con)
        self.assertEqual([int(s.split('.')[0].split()[-1]) for s in lines], [1, 2, 3, 4, 5, 9])
        self.assertIn("последние 7 суток 9, на 100 поисков 150.0 (поисков 6)", lines[0])
        self.assertIn("7 суток до них 2, на 100 поисков 100.0 (поисков 2)", lines[0])
        self.assertIn("87.5 против 28.6; на 100 поисков 140.0 против 133.3; находок всего 7 против 4", lines[1])
        self.assertIn("Окна за 7 суток (5): кончились по словам Google 2; по теме, оценка 1; выборка (окно в сутки не дочитано) 1; недочитано и взято заново 1", lines[2])
        self.assertIn("пропущено суток (пауза дольше 30 суток) 3.5; отстают больше чем на сутки: 3 фраз; больше всех retry, на 3", lines[2])
        self.assertIn("Малых выдач за 28 суток 4, из них со свежей аномалией 2, архианомалий 1 (25% малых)", lines[3])
        self.assertIn("у 17% найденных видео; меньше всего у: retry (0%), topic (10%), sample (20%)", lines[4])
        self.assertIn("(2 окон): первая страница: видео 100, новых аномалий 4 (40.0 на 1000); вторая и дальше: видео 60, новых аномалий 2 (33.3 на 1000)", lines[5])

    def test_scorecard_names_the_phrases_that_took_many_searches_without_a_new_anomaly(self):
        for days_ago, searches in ((1, 5), (3, 4), (6, 3)):
            at = BOOK_NOW - timedelta(days=days_ago)
            for phrase, own, crawl in (("dead", 0, 0), ("alive", 0, 0.5), ("few", 0, 0)):
                book_add_row(self.con, at, phrase, window_from=at - timedelta(days=1), window_to=at,
                        searches=searches - (1 if phrase == "few" else 0), new_anomalies=own,
                        crawl_anomalies=crawl if days_ago == 6 else 0)
        old = BOOK_NOW - timedelta(days=40)  # outside the last ACTIVE_DAYS days
        book_add_row(self.con, old, "dead", window_from=old - timedelta(days=1), window_to=old, searches=50, new_anomalies=9)
        line = next(s for s in M.scorecard(self.con) if s.startswith("Итоги 10."))
        self.assertEqual(line, "Итоги 10. Фразы, на которые за 30 суток ушло 12 поисков и больше без единой новой аномалии: "
                               "dead (12); на них 12 поисков из 33 (убирать ли их из списка, решаете вы)")
        with mock.patch.object(M, "DEAD_SEARCHES", 0):
            self.assertFalse(any(s.startswith("Итоги 10.") for s in M.scorecard(self.con)))

    def test_scorecard_compares_thirds_only_after_nine_historical_phrases(self):
        old = BOOK_NOW - timedelta(days=14)
        for i in range(8):
            book_add_row(self.con, old, "p%d" % i, window_from=old - timedelta(days=1), window_to=old,
                    found=10, core=10)
        book_add_row(self.con, BOOK_NOW, "p0", window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW,
                found=100, core=100, new_anomalies=1)
        self.assertFalse(any(s.startswith("Итоги 6.") for s in M.scorecard(self.con)))
        book_add_row(self.con, old, "p8", window_from=old - timedelta(days=1), window_to=old,
                found=10, core=10)
        for i in range(1, 9):
            book_add_row(self.con, BOOK_NOW, "p%d" % i, window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW,
                    found=100, core=100, new_anomalies=3 if i == 8 else 0)
        line = next(s for s in M.scorecard(self.con) if s.startswith("Итоги 6."))
        self.assertIn("верхняя треть фраз (3) дала 10.0, нижняя (3) 3.3", line)
        self.assertIn("находок в обеих третях 4", line)

    def test_channel_lines_use_first_source_latest_subscribers_and_age_bounds(self):
        for channel, age, first_subs, latest_subs, top, source in [
            ("grown", 28, 1000, 1300, 1000, finder.FROM_SEARCH),
            ("star", 14, 1000, 1299, 999, "https://example.test/seed"),
            ("unknown_top", 20, 1000, 1500, None, None),
            ("not_revisited", 20, 1000, None, 1000, finder.FROM_SEARCH),
            ("too_old", 29, 1000, 2000, 1000, finder.FROM_SEARCH),
            ("too_young", 13, 1000, 2000, 1000, "https://example.test/seed"),
        ]:
            first = finder.stamp(BOOK_NOW - timedelta(days=age))
            self.con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, source) VALUES (?, ?, ?, ?, ?, ?, ?)",
                             (first, channel, "https://example.test/" + channel, first_subs, first, top, source))
            if latest_subs is not None:
                self.con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, source) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                 (finder.stamp(BOOK_NOW), channel, "https://example.test/" + channel, latest_subs, first, 9999, finder.FROM_SEARCH))
        self.assertEqual(M.channel_lines(self.con, BOOK_NOW), ((3, 2, 2), (3, 2, 40.0)))
        book_add_row(self.con, BOOK_NOW, "current", window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW)
        lines = M.scorecard(self.con)
        self.assertIn("Итоги 7. Каналы-находки, впервые увиденные 14-28 суток назад: 3; у 2 подписчиков стало больше на 30% и более; без «*» при первой встрече 2", lines)
        self.assertIn("Итоги 8. Каналы-находки за 28 суток, впервые увиденные: поиском 3, обходом 2 (доля обхода 40%)", lines)

    def test_reach_counts_split_the_channels_by_the_reach_at_the_first_sight_and_count_who_grew(self):
        for channel, age, first_subs, views, latest_subs in [   # the reach is the views of the top video per subscriber
            ("hot_grown", 20, 1000, 30000, 1500), ("hot_flat", 20, 1000, 25000, 1100),
            ("cold_grown", 20, 1000, 24000, 1300), ("cold_flat", 20, 1000, 100, 1000),
            ("unknown_top", 20, 1000, None, 2000), ("not_revisited", 20, 1000, 90000, None),
            ("too_old", 29, 1000, 90000, 2000), ("too_young", 13, 1000, 90000, 2000),
        ]:
            first = finder.stamp(BOOK_NOW - timedelta(days=age))
            self.con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views) VALUES (?, ?, ?, ?, ?, ?)",
                             (first, channel, "https://example.test/" + channel, first_subs, first, views))
            if latest_subs is not None:
                self.con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views) VALUES (?, ?, ?, ?, ?, ?)",
                                 (finder.stamp(BOOK_NOW), channel, "https://example.test/" + channel, latest_subs, first, 1))
        self.assertEqual(M.reach_counts(self.con, BOOK_NOW), (2, 1, 2, 1))  # 25 or more per subscriber is hot; 1300 of 1000 grew
        book_add_row(self.con, BOOK_NOW, "current", window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW)
        line = next(s for s in M.scorecard(self.con) if s.startswith("Итоги 11."))
        self.assertIn("от 25 просмотров на подписчика 2, у 1 подписчиков стало больше на 30% и более; меньше 2, у 1", line)
        with patch.object(M, "REACH_NORM", 10 ** 9):  # nothing is hot: the other group alone is still shown
            self.assertEqual(M.reach_counts(self.con, BOOK_NOW), (0, 0, 4, 2))

    def test_reach_counts_are_none_without_a_channel_seen_again(self):
        self.assertIsNone(M.reach_counts(self.con, BOOK_NOW))
        self.assertFalse(any(s.startswith("Итоги 11.") for s in M.scorecard(self.con)))

def database():
    con = sqlite3.connect(":memory:")
    con.execute(M.SUGGEST_SQL)
    con.execute(M.AUTO_SQL)
    con.execute("""CREATE TABLE snapshots (
        run_at TEXT NOT NULL, channel_id TEXT NOT NULL, url TEXT NOT NULL,
        PRIMARY KEY (run_at, channel_id))""")
    return con


def hit(con, run_at, term, channel_id, anomaly):
    con.execute("INSERT INTO suggest_hits VALUES (?, ?, ?, ?)", (run_at, term, channel_id, anomaly))


class CandidateTermsTests(unittest.TestCase):
    def test_normalizes_valid_tags_and_drops_noise(self):
        got = M.candidate_terms({
            "channel_title": "My Channel",
            "tags": [
                "“#WESTERN   Gothic!”", "dark americana", "тёмная америка", "country music", "abc",
                "x" * 40, "dark outlaw country ambient",
                "my   channel", "ab", "x" * 41, "dark outlaw country ambient music",
                "music mix", "the and", "123456", "2024",
            ],
        })

        self.assertEqual(got, {"western gothic", "dark americana", "тёмная америка", "country music", "abc",
                               "x" * 40, "dark outlaw country ambient"})
        self.assertEqual(M.candidate_terms({"channel_title": "My Channel"}), set())


class SuggestRowsTests(unittest.TestCase):
    def test_keeps_only_qualified_channels_for_terms_seeded_by_anomalies(self):
        videos = {
            **{f"a{i}": {"channel_id": "anomaly", "bucket": "qualified", "tags": ["#Western Gothic"]}
               for i in range(5)},
            "ordinary": {"channel_id": "ordinary", "bucket": "qualified", "tags": ["western gothic"]},
            "ordinary_only": {"channel_id": "ordinary_only", "bucket": "qualified", "tags": ["country music"]},
            "too_short": {"channel_id": "too_short", "bucket": "too_short", "tags": ["western gothic"]},
        }
        run_at = "2026-10-01T12:00:00+00:00"

        got = M.suggest_rows(videos, {"anomaly"}, run_at)

        self.assertEqual(got, [
            (run_at, "western gothic", "anomaly", 1),
            (run_at, "western gothic", "ordinary", 0),
        ])


class SuggestionsTests(unittest.TestCase):
    def test_counts_distinct_channels_in_the_inclusive_14_day_window(self):
        con = database()
        self.addCleanup(con.close)
        for row in (
            ("2026-09-25T12:00:00+00:00", "western gothic", "a1", 1),
            ("2026-10-01T12:00:00+00:00", "western gothic", "a1", 0),
            ("2026-10-02T12:00:00+00:00", "western gothic", "a2", 1),
            ("2026-10-02T12:00:00+00:00", "western gothic", "o1", 0),
            ("2026-10-03T12:00:00+00:00", "western gothic", "o1", 0),
            ("2026-10-02T12:00:00+00:00", "single anomaly", "a3", 1),
            ("2026-10-10T12:00:00+00:00", "future term", "a4", 1),
            ("2026-10-10T12:00:00+00:00", "future term", "a5", 1),
            ("2026-09-24T12:00:00+00:00", "old term", "a6", 1),
            ("2026-09-24T12:00:00+00:00", "old term", "a7", 1),
        ):
            hit(con, *row)

        got = M.suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), [], lambda term: False)

        self.assertEqual([(r["term"], r["anomaly_channels"], r["channels"], r["share"]) for r in got], [
            ("western gothic", 2, 3, 2 / 3),
        ])

    def test_filters_existing_phrase_substrings_and_blocked_terms_directionally(self):
        con = database()
        self.addCleanup(con.close)
        for term in ("country", "outlaw country", "dark outlaw country", "blocked style"):
            hit(con, "2026-10-09T12:00:00+00:00", term, "a1", 1)
            hit(con, "2026-10-09T12:00:00+00:00", term, "a2", 1)

        got = M.suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), ["OUTLAW COUNTRY"],
                          lambda term: term == "blocked style")

        self.assertEqual({r["term"] for r in got}, {"dark outlaw country"})

    def test_ranks_by_lift_then_count_then_term_and_limits_to_twenty(self):
        con = database()
        self.addCleanup(con.close)
        run_at = "2026-10-09T12:00:00+00:00"
        for channel_id in ("a1", "a2", "a3"):
            hit(con, run_at, "high", channel_id, 1)
        hit(con, run_at, "high", "ordinary", 0)
        for term in ("full", "alpha", "beta", *(f"term {i:02d}" for i in range(18))):
            hit(con, run_at, term, "a1", 1)
            hit(con, run_at, term, "a2", 1)
        for channel_id in ("a1", "a2"):
            hit(con, run_at, "lower", channel_id, 1)
        hit(con, run_at, "lower", "o1", 0)
        hit(con, run_at, "lower", "o2", 0)

        got = M.suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)

        self.assertEqual(len(got), 20)
        # 2 of 2 (lift 1.17) edges out 3 of 4 (1.14) at ten pseudo-channels; 2 of 4 is the usual 1.0
        self.assertEqual([r["term"] for r in got[:4]], ["alpha", "beta", "full", "term 00"])
        self.assertEqual(got[-1]["term"], "term 16")
        self.assertEqual([round(r["lift"], 2) for r in got[:1]], [1.17])

    def test_sorts_same_anomaly_count_by_share_then_term(self):
        con = database()
        self.addCleanup(con.close)
        run_at = "2026-10-09T12:00:00+00:00"
        for term in ("z more share", "alpha", "beta", "z less share"):
            hit(con, run_at, term, "a1", 1)
            hit(con, run_at, term, "a2", 1)
        for term in ("alpha", "beta", "z less share"):
            hit(con, run_at, term, "o1", 0)
            hit(con, run_at, term, "o2", 0)

        got = M.suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)

        self.assertEqual([r["term"] for r in got], ["z more share", "alpha", "beta", "z less share"])

    def test_a_wide_tag_does_not_outrank_a_narrow_one_with_a_high_share(self):
        con = database()
        self.addCleanup(con.close)
        run_at = "2026-10-09T12:00:00+00:00"
        for channel_id in ("a1", "a2", "a3", "a4", "a5"):
            hit(con, run_at, "wide", channel_id, 1)
        for i in range(80):
            hit(con, run_at, "wide", f"o{i}", 0)
        for channel_id in ("a1", "a2", "a3", "a4"):
            hit(con, run_at, "narrow", channel_id, 1)
        for channel_id in ("n1", "n2", "n3"):
            hit(con, run_at, "narrow", channel_id, 0)

        got = M.suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)
        self.assertEqual([(r["term"], r["anomaly_channels"], r["channels"]) for r in got],
                         [("narrow", 4, 7), ("wide", 5, 85)])  # 5 of 85 is barely above the usual 5.7 %: lift 1.0
        self.assertEqual([round(r["lift"], 1) for r in got], [4.7, 1.0])
        with patch.object(M, "SUGGEST_BY_LIFT", False):  # the old order: the most anomaly channels first
            again = M.suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)
        self.assertEqual([r["term"] for r in again], ["wide", "narrow"])

    def test_added_uses_oldest_hit_on_the_retained_30_day_boundary(self):
        con = database()
        self.addCleanup(con.close)
        for row in (
            ("2026-09-08T12:00:00+00:00", "western gothic", "stale", 1),
            ("2026-09-09T12:00:00+00:00", "western gothic", "first", 0),
            ("2026-10-08T12:00:00+00:00", "western gothic", "a1", 1),
            ("2026-10-09T12:00:00+00:00", "western gothic", "a2", 1),
            ("2026-10-10T12:00:00+00:00", "western gothic", "future", 1),
        ):
            hit(con, *row)

        with patch("finder.label", side_effect=lambda run_at: datetime.fromisoformat(run_at)
                   .astimezone(timezone(timedelta(hours=14))).strftime("%Y-%m-%d %H.%M")):
            got = M.suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), [], lambda term: False)

        self.assertEqual(got[0]["added"], "2026-09-10")

    def test_added_stays_the_same_on_a_later_day_while_the_hit_is_retained(self):
        con = database()
        self.addCleanup(con.close)
        for row in (
            ("2026-09-19T12:00:00+00:00", "western gothic", "first", 0),
            ("2026-10-08T12:00:00+00:00", "western gothic", "a1", 1),
            ("2026-10-09T12:00:00+00:00", "western gothic", "a2", 1),
        ):
            hit(con, *row)

        with patch("finder.label", side_effect=lambda run_at: datetime.fromisoformat(run_at)
                   .astimezone(timezone(timedelta(hours=14))).strftime("%Y-%m-%d %H.%M")):
            first = M.suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), [], lambda term: False)
            later = M.suggestions(con, datetime.fromisoformat("2026-10-10T12:00:00+00:00"), [], lambda term: False)

        self.assertEqual(first[0]["added"], "2026-09-20")
        self.assertEqual(later[0]["added"], "2026-09-20")

    def test_example_uses_latest_snapshot_for_a_recent_anomaly_channel(self):
        con = database()
        self.addCleanup(con.close)
        hit(con, "2026-10-08T12:00:00+00:00", "western gothic", "a1", 1)
        hit(con, "2026-10-09T12:00:00+00:00", "western gothic", "a2", 1)
        con.executemany("INSERT INTO snapshots VALUES (?, ?, ?)", [
            ("2026-10-04T12:00:00+00:00", "a1", "https://example.test/a1-old"),
            ("2026-10-05T12:00:00+00:00", "a1", "https://example.test/a1-new"),
            ("2026-10-05T12:00:00+00:00", "a2", "https://example.test/a2-new"),
            ("2026-10-10T12:00:00+00:00", "a2", "https://example.test/future"),
            ("2026-10-08T12:00:00+00:00", "other", "https://example.test/other"),
        ])

        got = M.suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), [], lambda term: False)

        self.assertEqual(got[0]["example_url"], "https://example.test/a1-new")


class SuggestionSpellingTest(unittest.TestCase):
    """G2 (a tag that spells a phrase without spaces is not offered) x the Unicode forms a tag can come in."""

    def test_a_tag_in_another_unicode_form_of_an_existing_phrase_is_not_offered(self):
        con = database()
        self.addCleanup(con.close)
        run_at = "2026-10-09T12:00:00+00:00"
        tags = ("cafe\u0301 lofi", "caf\u00e9 lofi", "\uff4c\uff4f\uff46\uff49 beats", "red dirt")  # decomposed, composed, full-width
        for tag in tags:
            for channel in ("a1", "a2"):
                hit(con, run_at, tag, channel, 1)
        got = finder.suggestions(con, datetime.fromisoformat(run_at), ["caf\u00e9 lofi", "lofi beats"], lambda term: False)
        self.assertEqual([row["term"] for row in got], ["red dirt"])

    def test_with_the_squash_off_a_tag_without_spaces_is_offered_again(self):
        con = database()
        self.addCleanup(con.close)
        run_at = "2026-10-09T12:00:00+00:00"
        for tag in ("outlawcountry", "outlaw"):
            for channel in ("a1", "a2"):
                hit(con, run_at, tag, channel, 1)
        args = (con, datetime.fromisoformat(run_at), ["outlaw country"], lambda term: False)
        self.assertEqual(finder.suggestions(*args), [])
        with mock.patch.object(finder, "SUGGEST_SQUASH", False):
            got = finder.suggestions(*args)
        self.assertEqual([row["term"] for row in got], ["outlawcountry"])  # "outlaw" is still a part of the phrase


class SuggestSheetTests(unittest.TestCase):
    def test_writes_date_after_term_and_formats_share_as_percent(self):
        con = database()
        self.addCleanup(con.close)
        run_at = "2026-10-09T12:00:00+00:00"
        hit(con, run_at, "western gothic", "a1", 1)
        hit(con, run_at, "western gothic", "a2", 1)
        hit(con, run_at, "western gothic", "ordinary", 0)

        with patch("finder.label", side_effect=lambda value: datetime.fromisoformat(value)
                   .astimezone(timezone(timedelta(hours=14))).strftime("%Y-%m-%d %H.%M")):
            got = M.suggest_sheet_of(con, datetime.fromisoformat(run_at), [], lambda term: False)

        self.assertEqual(got, (
            "Подсказки",
            [32, 14, 18, 13, 15, 45, 14, 14],
            [
                ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных",
                 "Пример канала", "Чаще обычного ×", "В поиске с"],
                ["western gothic", "2026-10-10", 2, 3, "67%", "", 1.0, ""],  # the only tag: as often as the usual share
            ],
        ))
        self.assertLessEqual(len(got[2]) - 1, 20)

    def test_empty_hits_return_only_the_header(self):
        con = database()
        self.addCleanup(con.close)

        got = M.suggest_sheet_of(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), [], lambda term: False)

        self.assertEqual(got, (
            "Подсказки",
            [32, 14, 18, 13, 15, 45, 14, 14],
            [["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных",
              "Пример канала", "Чаще обычного ×", "В поиске с"]],
        ))


class RealisticSuggestionsTests(unittest.TestCase):
    def test_suggests_only_shared_anomaly_tags_in_a_realistic_run(self):
        run_at = "2026-10-09T12:00:00+00:00"
        videos = {
            **{f"anomaly_video_{i}": {
                "channel_id": f"anomaly_{i}", "bucket": "qualified", "tags": ["western gothic", "dark americana"],
                "channel_title": f"Anomaly {i}",
            } for i in range(3)},
            **{f"ordinary_video_{i}": {
                "channel_id": f"ordinary_{i}", "bucket": "qualified", "tags": ["relaxing music", "country music"],
                "channel_title": f"Ordinary {i}",
            } for i in range(20)},
        }
        qualified = [video for video in videos.values() if video["bucket"] == "qualified"]
        without_tags = [video for video in qualified if not video.get("tags")]
        self.assertEqual((len(qualified), len(without_tags)), (23, 0))
        con = database()
        self.addCleanup(con.close)
        con.executemany("INSERT INTO suggest_hits VALUES (?, ?, ?, ?)",
                        M.suggest_rows(videos, {f"anomaly_{i}" for i in range(3)}, run_at))

        with patch("finder.label", side_effect=lambda value: datetime.fromisoformat(value)
                   .astimezone(timezone(timedelta(hours=14))).strftime("%Y-%m-%d %H.%M")):
            got = M.suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)

        self.assertEqual([row["term"] for row in got], ["dark americana", "western gothic"])
        self.assertEqual([(row["anomaly_channels"], row["channels"], row["share"]) for row in got],
                         [(3, 3, 1.0), (3, 3, 1.0)])

    def test_qualified_videos_with_missing_or_empty_tags_add_no_rows(self):
        videos = {
            "missing": {"channel_id": "a1", "bucket": "qualified"},
            "empty": {"channel_id": "a2", "bucket": "qualified", "tags": []},
        }
        no_tag_count = sum(not video.get("tags") for video in videos.values())

        got = M.suggest_rows(videos, {"a1", "a2"}, "2026-10-09T12:00:00+00:00")

        self.assertEqual((len(videos), no_tag_count), (2, 2))
        self.assertEqual(got, [])


class ApiRetryTest(unittest.TestCase):
    """api() repeats a call that failed for a reason that may pass; a search is paid for, so it is never repeated."""

    def setUp(self):
        for state in (finder.CALLS, finder.REFUSALS, finder.RETRIED):
            state.clear()
            self.addCleanup(state.clear)

    def call(self, endpoint, *outcomes):
        """api(endpoint) with urlopen giving `outcomes` one after another (an exception is raised, bytes are the body).
        Returns (the answer or the exception, the number of requests made)."""
        urlopen = mock.Mock(side_effect=[o if isinstance(o, BaseException) else io.BytesIO(o) for o in outcomes])
        with mock.patch.object(finder.urllib.request, "urlopen", urlopen), mock.patch.object(finder, "API_KEY", "k"):
            try:
                result = finder.api(endpoint, id="x")
            except Exception as err:
                result = err
        return result, urlopen.call_count

    def test_a_failure_that_may_pass_is_repeated_and_the_answer_comes_through(self):
        for error in (http_error(503, "backendError"), http_error(500, "backendError"), TimeoutError("timed out"),
                      ConnectionResetError(), http.client.IncompleteRead(b"{"), urllib.error.URLError("dns")):
            with self.subTest(error=type(error).__name__):
                result, requests = self.call("videos", error, b'{"items": [1]}')
                self.assertEqual((result, requests), ({"items": [1]}, 2))
        self.assertEqual(finder.CALLS, {"videos": 6})  # only whole answers count
        self.assertEqual(finder.RETRIED, {"videos": 6})

    def test_it_gives_up_after_RETRIES_repeats_and_raises_the_last_error(self):
        error = http_error(503, "backendError")
        result, requests = self.call("channels", *[error] * (finder.RETRIES + 1))
        self.assertIs(result, error)
        self.assertEqual((requests, finder.CALLS), (finder.RETRIES + 1, {}))

    def test_a_repeat_waits_longer_than_the_first_try(self):
        waits = []
        with mock.patch.object(finder, "PAUSE", 3), mock.patch.object(finder.time, "sleep", waits.append):
            self.call("videos", TimeoutError(), TimeoutError(), b"{}")
        self.assertEqual(waits, [3, 6, 9])

    def test_a_search_a_refusal_and_a_client_error_are_never_repeated(self):
        for endpoint, error in (("search", http_error(503, "backendError")), ("search", TimeoutError()),
                                ("videos", http_error(429, "rateLimitExceeded")), ("videos", http_error(403, "quotaExceeded")),
                                ("videos", http_error(404, "notFound")), ("videos", http_error(400, "badRequest"))):
            with self.subTest(endpoint=endpoint, error=repr(error)[:40]), Records():
                result, requests = self.call(endpoint, error, b"{}")
            self.assertEqual((result, requests), (error, 1))
        self.assertEqual(finder.RETRIED, {})

    def test_a_whole_answer_that_is_not_json_is_a_network_error_not_a_crash(self):
        result, requests = self.call("videos", b"<html>sign in to the wifi</html>", b'{"items": []}')
        self.assertEqual((result, requests), ({"items": []}, 2))  # a portal page may pass
        result, requests = self.call("search", b"<html>sign in</html>")
        self.assertIsInstance(result, finder.NETWORK_ERRORS)  # every caller that survives a dropped connection survives it
        self.assertIsInstance(result, ValueError)
        self.assertEqual(requests, 1)

    def test_the_retries_can_be_turned_off(self):
        with mock.patch.object(finder, "RETRIES", 0):
            result, requests = self.call("videos", TimeoutError(), b"{}")
        self.assertIsInstance(result, TimeoutError)
        self.assertEqual(requests, 1)

    def test_the_repeats_are_said_once_at_the_end_of_the_run(self):
        finder.RETRIED.update({"videos": 2, "playlistItems": 1})
        with self.assertLogs("finder", level="INFO") as logs:
            finder.log_spend()
        self.assertIn("Повторов запроса после сбоя: 3 (playlistItems 1, videos 2)", [r.getMessage() for r in logs.records])


class ResumeSearchTest(RunCase):
    """The pages a run paid for are kept on disk, so a run that dies before it saves them does not buy them twice."""

    def search_then_die(self, error, now=NOW, keywords=("a",)):
        """run() whose videos.list fails with `error`: the run dies after its search stage."""
        inner = self.fake

        def broken(endpoint, **params):
            if endpoint == "videos":
                raise error
            return inner(endpoint, **params)

        with mock.patch.object(finder, "api", broken), self.assertRaises(Exception):
            finder.run(list(keywords), [], self.folder, now)

    def test_a_run_that_dies_after_its_searches_does_not_search_again(self):
        self.fake.search = {("a", None): search_page(["v_new", "v_young"]), ("b", None): search_page(["v_old"])}
        self.search_then_die(http_error(503, "backendError"), keywords=("a", "b"))
        self.assertEqual(self.searches(), ["a", "b"])
        self.assertFalse(self.db.exists() and self.query("SELECT * FROM funnel"))  # nothing was saved
        later = NOW + timedelta(hours=1)
        self.fake.calls.clear()
        stats = self.run_finder(["a", "b"], later)
        self.assertEqual(self.searches(), [])  # not one paid search again
        self.assertEqual((stats["keywords"], stats["videos"], stats["anomalies"]), (2, 3, 2))
        self.assertEqual(set(self.snapshots(later)), {"C_new", "C_young"})
        rows = {r["keyword"]: r for r in self.query("SELECT * FROM funnel")}
        self.assertEqual({k: (r["found"], r["searches"], r["probe"]) for k, r in rows.items()}, {"a": (2, 1, 1), "b": (1, 1, 1)})
        self.assertEqual(rows["a"]["window_to"], finder.stamp(NOW - timedelta(hours=finder.INDEX_LAG_HOURS)))  # the window of the dead run
        self.assertFalse((self.folder / finder.PENDING_FILE).exists())  # saved: nothing left to resume

    def test_the_second_pages_of_the_second_pass_are_kept_too(self):
        self.fake.search = {("a", None): search_page(["v_new"], "a2"), ("a", "a2"): search_page(["v_young"])}
        self.search_then_die(http_error(503, "backendError"))
        kept = json.loads((self.folder / finder.PENDING_FILE).read_text(encoding="utf-8"))
        self.assertEqual((kept["a"]["pages"], kept["a"]["ids"]), (2, ["v_new", "v_young"]))  # the page bought after the first pass
        self.fake.calls.clear()
        self.run_finder(["a"], NOW + timedelta(hours=1))
        self.assertEqual(self.searches(), [])

    def test_a_refusal_in_the_next_stage_loses_nothing_either(self):
        self.fake.search = {("a", None): search_page(["v_new"])}
        self.search_then_die(http_error(403, "quotaExceeded"))
        self.fake.calls.clear()
        self.run_finder(["a"], NOW + timedelta(hours=1))
        self.assertEqual(self.searches(), [])
        self.assertEqual(self.funnel()["a"]["found"], 1)

    def test_the_resumed_pages_count_against_the_budget_of_the_run(self):
        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page([])}
        self.search_then_die(http_error(503, "backendError"))
        self.fake.calls.clear()
        with mock.patch.object(finder, "SEARCH_BUDGET", 1):
            self.run_finder(["a", "b"], NOW + timedelta(hours=1))
        self.assertEqual(self.searches(), [])  # the one search of the budget is the dead run's page of "a"

    def test_a_phrase_that_left_the_list_is_not_resumed_and_the_file_goes(self):
        self.fake.search = {("a", None): search_page(["v_new"]), ("c", None): search_page([])}
        self.search_then_die(http_error(503, "backendError"))
        self.fake.calls.clear()
        self.run_finder(["c"], NOW + timedelta(hours=1))
        self.assertEqual(self.searches(), ["c"])
        self.assertEqual(list(self.funnel()), ["c"])
        self.assertFalse((self.folder / finder.PENDING_FILE).exists())

    def test_an_unreadable_file_is_ignored_and_a_run_that_found_nothing_leaves_none(self):
        (self.folder / finder.PENDING_FILE).write_text("{not json", encoding="utf-8")
        self.fake.search = {("a", None): search_page([])}
        stats = self.run_finder(["a"], NOW)
        self.assertEqual((self.searches(), stats["keywords"]), (["a"], 1))
        self.assertFalse((self.folder / finder.PENDING_FILE).exists())

    def test_the_pages_of_the_phrases_read_before_a_crash_in_the_search_stage_are_kept(self):
        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page(["v_young"])}
        inner = self.fake

        def dies_on_b(endpoint, **params):
            if endpoint == "search" and params["q"] == "b":
                raise RuntimeError("the lid is closed")
            return inner(endpoint, **params)

        with mock.patch.object(finder, "api", dies_on_b), self.assertRaises(RuntimeError):
            finder.run(["a", "b"], [], self.folder, NOW)
        self.fake.calls.clear()
        self.run_finder(["a", "b"], NOW + timedelta(hours=1))
        self.assertEqual(self.searches(), ["b"])  # "a" was paid for
        self.assertEqual({k: r["found"] for k, r in self.funnel().items()}, {"a": 1, "b": 1})

    def test_the_file_can_be_turned_off(self):
        self.fake.search = {("a", None): search_page(["v_new"])}
        with mock.patch.object(finder, "PENDING_FILE", ""):
            self.search_then_die(http_error(503, "backendError"))
            self.fake.calls.clear()
            self.run_finder(["a"], NOW + timedelta(hours=1))
        self.assertEqual(self.searches(), ["a"])

    def run_while_the_file_is_held(self, now):
        """Windows: a virus scanner or a sync client can hold pending_search.json, and its .tmp, for a moment."""
        unlink = Path.unlink

        def held(path, *args, **kwargs):
            if path.name.startswith(finder.PENDING_FILE):
                raise PermissionError(13, "The process cannot access the file")
            return unlink(path, *args, **kwargs)

        with mock.patch.object(Path, "unlink", held):
            return self.run_finder(["a"], now)

    def test_a_file_held_by_another_process_does_not_kill_the_run(self):
        self.fake.search = {("a", None): search_page(["v_new"])}
        stats = self.run_while_the_file_is_held(NOW)
        self.assertEqual((stats["keywords"], self.funnel()["a"]["found"]), (1, 1))  # the run is saved
        self.assertTrue((self.folder / finder.PENDING_FILE).exists())  # the file it could not delete

    def test_a_file_left_by_a_saved_run_is_not_read_again(self):
        self.fake.search = {("a", None): search_page(["v_new"])}
        self.run_while_the_file_is_held(NOW)
        first = self.funnel()["a"]
        self.fake.calls.clear()
        self.run_finder(["a"], NOW + timedelta(days=8))  # the next window is due: the probe found one video in 30 days
        self.assertEqual(self.searches(), ["a"])  # a new window, not the saved one again
        newest = self.query("SELECT * FROM funnel WHERE keyword = 'a' ORDER BY run_at DESC LIMIT 1")[0]
        self.assertGreaterEqual(newest["window_from"], first["window_to"])  # the phrase went on, not back

    def test_a_file_left_by_a_saved_run_that_resumed_it_is_not_read_again_either(self):
        self.fake.search = {("a", None): search_page(["v_new"])}
        self.search_then_die(http_error(503, "backendError"))
        self.run_while_the_file_is_held(NOW + timedelta(hours=1))  # saves the pages of the dead run; the file stays
        first = self.funnel()["a"]
        self.fake.calls.clear()
        self.run_finder(["a"], NOW + timedelta(days=8))
        self.assertEqual(self.searches(), ["a"])
        newest = self.query("SELECT * FROM funnel WHERE keyword = 'a' ORDER BY run_at DESC LIMIT 1")[0]
        self.assertGreaterEqual(newest["window_from"], first["window_to"])


class TopUpSearchTest(RunCase):
    """Google may serve more searches hours after its refusal (2026-10-09: 9 more, 3.8 hours after the refusal at 87), so the
    run tries what is left of the budget before the crawl. The pages wait in PENDING_FILE for the next run."""

    LATER = NOW + timedelta(hours=5)

    def setUp(self):
        super().setUp()
        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page(["v_young"]),
                            ("c", None): search_page(["v_old"])}

    def refuse(self, *attempts):
        """The search calls numbered `attempts` (from 1) are refused, by the limit of the day's searches."""
        inner, count = self.fake, []

        def fake(endpoint, **params):
            if endpoint == "search":
                count.append(1)
                if len(count) in attempts:
                    inner.calls.append((endpoint, params))
                    raise http_error(429, "rateLimitExceeded", "defaultSearchListPerDayPerProject")
            return inner(endpoint, **params)

        fake.calls = inner.calls
        self.fake = fake

    def run_later(self, keywords=("a", "b", "c")):
        with mock.patch.object(finder, "wall_now", return_value=self.LATER), self.assertLogs("finder", level="INFO") as logs:
            self.run_finder(list(keywords), NOW)
        return [r.getMessage() for r in logs.records]

    def kept(self):
        return json.loads((self.folder / finder.PENDING_FILE).read_text(encoding="utf-8"))

    def test_a_refused_search_is_tried_again_and_the_pages_wait_for_the_next_run(self):
        self.refuse(2)
        lines = self.run_later()
        first, refused, *rest = self.searches()
        self.assertEqual(list(self.funnel()), [first])  # this run saved what it read before the refusal
        self.assertEqual(rest[0], refused)  # the refused phrase goes first
        self.assertEqual(sorted(self.kept()), sorted(rest))
        self.assertEqual({v["pages"] for v in self.kept().values()}, {1})
        self.assertEqual({v["at"] for v in self.kept().values()}, {finder.stamp(self.LATER)})
        self.assertIn(TOP_UP_INFO % (2, 99), lines)
        self.fake.calls.clear()
        self.run_finder(["a", "b", "c"], NOW + timedelta(days=1))
        self.assertEqual([q for q in self.searches() if q in rest], [])  # not bought twice
        self.assertLessEqual(set(rest), set(self.funnel()))  # read as if bought now
        self.assertFalse((self.folder / finder.PENDING_FILE).exists())

    def test_a_second_refusal_ends_the_try_at_once_and_leaves_no_file(self):
        self.refuse(2, 3)
        lines = self.run_later()
        self.assertEqual(len(self.searches()), 3)
        self.assertFalse((self.folder / finder.PENDING_FILE).exists())
        self.assertIn(TOP_UP_INFO % (0, 99), lines)

    def test_it_never_buys_more_than_the_budget_left(self):
        self.refuse(2)
        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
            lines = self.run_later()
        self.assertEqual(len(self.kept()), 1)
        self.assertIn(TOP_UP_INFO % (1, 1), lines)

    def test_the_searches_of_an_earlier_run_of_the_quota_day_are_no_budget_left(self):
        self.run_finder(["a"], NOW)
        self.fake.calls.clear()
        self.refuse(2)
        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
            self.run_finder(["b", "c"], NOW + timedelta(hours=1))
        self.assertEqual(len(self.searches()), 2)  # the one that passed and the refused one, no third
        self.assertFalse((self.folder / finder.PENDING_FILE).exists())

    def test_a_run_nobody_refused_buys_nothing_more(self):
        lines = self.run_later()
        self.assertEqual(len(self.searches()), 3)
        self.assertFalse((self.folder / finder.PENDING_FILE).exists())
        self.assertFalse(any(line.startswith("Поиск перед обходом") for line in lines))


class ResumedPagesBudgetTest(RunCase):
    """W1 (pending_search.json) x Q5 (the quota day is a Pacific day): pages a dead run bought count against the budget
    of the run that uses them only while they belong to the same quota day."""

    def die_after_the_searches(self, keywords, now=NOW):
        inner = self.fake

        def broken(endpoint, **params):
            if endpoint == "videos":
                raise http_error(503, "backendError")
            return inner(endpoint, **params)

        with mock.patch.object(finder, "api", broken), self.assertRaises(Exception):
            finder.run(list(keywords), [], self.folder, now)

    def setUp(self):
        super().setUp()
        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page(["v_young"]),
                            ("c", None): search_page([])}

    def test_pages_bought_on_the_same_quota_day_are_charged_to_the_run_that_uses_them(self):
        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
            self.die_after_the_searches(("a", "b"))
        self.fake.calls.clear()
        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
            self.run_finder(["a", "b", "c"], NOW + timedelta(hours=1))
        self.assertEqual(self.searches(), [])  # the day's two searches are the dead run's: none left for "c"

    def test_pages_bought_on_an_earlier_quota_day_cost_the_new_day_nothing(self):
        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
            self.die_after_the_searches(("a", "b"))
        self.fake.calls.clear()
        later = NOW + timedelta(days=1)  # 03:00 UTC: the next day in Pacific time too (the day turns at 07:00 UTC)
        self.assertNotEqual(finder.quota_day_start(later), finder.quota_day_start(NOW))
        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
            self.run_finder(["a", "b", "c"], later)
        self.assertEqual(self.searches(), ["c"])  # the budget of the new day is whole

    def test_with_the_rolling_day_the_pages_count_for_24_hours(self):
        for hours, expected in ((23, []), (25, ["c"])):
            with self.subTest(hours=hours):
                self.tearDown_folder()
                with mock.patch.object(finder, "PACIFIC_QUOTA_DAY", False), mock.patch.object(finder, "SEARCH_BUDGET", 2):
                    self.die_after_the_searches(("a", "b"))
                    self.fake.calls.clear()
                    self.run_finder(["a", "b", "c"], NOW + timedelta(hours=hours))
                self.assertEqual(self.searches(), expected)

    def tearDown_folder(self):
        """A clean folder for the next sub test."""
        for path in self.folder.iterdir():
            path.unlink()

    def test_a_file_of_an_older_version_without_the_time_counts_as_today(self):
        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
            self.die_after_the_searches(("a", "b"))
        path = self.folder / finder.PENDING_FILE
        data = json.loads(path.read_text(encoding="utf-8"))
        for visit in data.values():
            del visit["at"]
        path.write_text(json.dumps(data), encoding="utf-8")
        self.fake.calls.clear()
        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
            self.run_finder(["a", "b", "c"], NOW + timedelta(days=1))
        self.assertEqual(self.searches(), [])  # unknown: the safe side

    def test_a_phrase_searched_by_the_resumed_run_carries_its_own_time_into_the_file(self):
        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
            self.die_after_the_searches(("a", "b"))
        later = NOW + timedelta(days=1)
        inner = self.fake

        def dies_after_c(endpoint, **params):
            if endpoint == "videos":
                raise http_error(503, "backendError")
            return inner(endpoint, **params)

        with mock.patch.object(finder, "api", dies_after_c), mock.patch.object(finder, "SEARCH_BUDGET", 3), \
                self.assertRaises(Exception):
            finder.run(["a", "b", "c"], [], self.folder, later)
        data = json.loads((self.folder / finder.PENDING_FILE).read_text(encoding="utf-8"))
        self.assertEqual({k: v["at"] for k, v in data.items()},
                         {"a": finder.stamp(NOW), "b": finder.stamp(NOW), "c": finder.stamp(later)})


if __name__ == "__main__":
    unittest.main()
