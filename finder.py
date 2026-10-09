"""Daily YouTube anomaly finder: music channels that already post videos of 20 minutes or longer, young ones (created
under 90 days ago) and old ones whose first long video is under 90 days old, ranked by subscribers per day per root of
their long videos, in four tabs by age and by how many long videos they have.

- Inputs: the API key in `.env` next to this script, as a line `YT_API_KEY=...`; search phrases in `keywords.txt`
  (one per line, `#` starts a comment); optional `blacklist.txt` (same format): a phrase containing one of its terms
  is not searched, a video whose title or channel name contains one is dropped and only counted.
- Pace: PAUSE (3 seconds) before every API call, searches included (the owner's pace). The one place every call goes
  through is `api()`.
- Search: every phrase in 24-hour windows going back day by day (up to 90 days), newest first, until the 100 daily
  searches of the project are spent.
- Long videos: what YouTube's "Videos" tab shows. Shorts never count, live streams neither. They are read from the
  channel's long-form playlist ("UULF" + the rest of its uploads playlist's id, undocumented), whose size is the
  channel's count of long videos: a channel with 270 or more does not fit. An old channel is rejected by one call, at
  the first long video that is 90 days old or older.
- Anomaly: a channel with 1000+ visible subscribers, not on the black list of TA, whose most viewed long video of 20+
  minutes in the music category (its "top video") does not have a black-listed word in its title, and that is young,
  or old with its first long video under 90 days old. The search stage and the crawl check a channel the same way.
- Score: subscribers / age in days / the square root of the long videos. The age is the channel's creation for a young
  channel and the date of its first long video for an old one (at least 1 day). A row of before v4 has no count of long
  videos and counts as 1. The column "*" right after it holds a "*" when the channel has more subscribers than its top
  video has views: its subscribers are most likely old, not earned by the new videos.
- Tabs: "Аномалии 1" young channels with at most 30 long videos, "Аномалии 2" young ones with under 270, "Аномалии 3"
  old ones with at most 30, "Аномалии 4" old ones with under 270; so a young channel with 30 videos is on 1 and 2.
  Each tab shows the newest run's channels that fit it. A channel is old when it was created 90 or more days before
  the run.
- Crawl: after the search, the "featured channels" graph (channelSections.list, one unit per channel, no search quota)
  is walked outward from the channels the search found, CRAWL_DEPTH steps far and while the run has spent fewer than
  UNITS_PER_RUN non-search units. Channels it meets that fit as above are saved as anomalies too, with the channel
  that features them as their source ("Найден через"); a channel that does not fit is only walked on from (not when
  it hits the black list of TA or its top video's title is black-listed, nor when a young channel has no long videos).
  The white list of TA decides the order of the walk: its channels are opened first. A channel that fails
  with an error is skipped and counted; only a refusal (below) or 5 errors in a row stop the walk.
  When the day's search quota is already spent and the database holds a channel to check again, the run does not
  stop: it checks the known channels again (young ones, and old ones with a recent first long video) and crawls
  from them.
- Loud refusals: a 429 or a quota error from the API is logged as an ERROR at once, naming the limit that refused
  (per minute: raise PAUSE; per day: the day's quota is spent), and repeated at the very end of the run. When none
  of the long-video playlists could be read and 5 or more were missing, that is an ERROR too: YouTube may have dropped
  them.
- Black list of TA (countries, languages and words of India, Pakistan, Indonesia, the Philippines and Nigeria): a
  phrase containing one of its words is not searched, a video or channel it matches is dropped and counted in the
  column "Чёрный список ЦА"; a channel any of whose long videos matches it is dropped too.
- White list of TA (the USA first, then Germany, France): it removes nothing, it ranks. A channel's rank is the first
  tag, in the order of the list, that its title, description, language or profile country, or one of its long videos,
  matches; the crawl opens the best ranks first, and a tab lists them first, with the tag in the column
  "Белый список ЦА".
- Black list of channels (`blacklist_channels.txt`, or the fifth column of the tab "Списки"): a channel on it, written
  as its url, `@handle` or id, never becomes an anomaly and is never walked from. Each handle is turned into the
  channel id once per run (one unit, right after the search stage); then the videos of such a channel count in the
  column "Чёрный список ключевиков", it is not checked again, and the crawl takes it for seen.
- Lists in a shared Google Sheet: with the lines `SHEETS_WEBHOOK_URL=...` and `SHEETS_WEBHOOK_TOKEN=...` in `.env`
  (see `sheets_webhook.gs`) every run mirrors its workbook there (the four tabs "Аномалии 1" to "Аномалии 4" = the
  newest run, then "Списки" and "Фразы"; the older runs stay in the workbook only; the table is pushed once after the
  search and again after the crawl) and reads the phrases, their black list, the tags of the black and the white
  list of TA and the black list of channels from the tab "Списки" (the files are then only the fallback). The script
  finds each tab by a permanent key sent with it, so the tabs may be renamed. A tag such as "Индия" is a human word;
  what it stands for (countries, languages, words; format in the file) is in `tags_ta.txt` and `tags_white.txt` and is
  unrolled behind the scenes into rules. The order of the white column is the priority.
- Outputs: `аномалии.xlsx` (sheet "Фразы" with the per-phrase funnel, the four tabs of the newest run, then one sheet
  per run, newest first, with all its channels, each with its subscribers, age, long videos, score, most viewed 20+
  minute music video as of that run, white-list tag, source and the tabs it is on), `finder.db` (every run's
  snapshots), `finder.log` (with the API calls each run spent), `last_ok.txt` (the last successful run, for the
  30-hour alarm).
- A complete run (no search or channel-check error) is done at most once per 20 hours; an incomplete one does not
  count, so the next scheduled try carries on. The crawl comes after the run is saved and does not change that.
- The last lines of a run are its summary (with the channels per tab), the API calls it spent and the long-video
  playlists it read, and, if there were any, the refusals again.
- It calls no LLM, only the YouTube Data API.
"""
import heapq
import http.client
import itertools
import json
import logging
import math
import os
import random
import re
import sqlite3
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

BASE = Path(__file__).resolve().parent
MIN_SUBS = 1000
MAX_VIDEOS = 270  # long videos (those of the "Videos" tab): a channel with this many or more does not fit
FEW_VIDEOS = 30  # the tabs 1 and 3 hold the channels with at most this many
MAX_AGE_DAYS = 90
MIN_DURATION = 1200  # 20 minutes; there is no upper limit
MUSIC_CATEGORY = "10"
SEARCH_BUDGET = 100        # search.list calls per run: the project's daily limit
INDEX_LAG_HOURS = 48       # a window ends this long before the run: YouTube indexes late (not measured; the safe side)
FIRST_WINDOW_DAYS = 30     # the window of a phrase never searched: the probe
PROBE_PAGES = 2            # the probe reads at most this many pages: a sample when the phrase is wider
MIN_WINDOW_DAYS = 1        # a later window holds about PAGE_FILL videos and is this many whole days ...
MAX_WINDOW_DAYS = 7        # ... from 1 to 7
MAX_SEARCH_PAGES = 5       # pages a window longer than a day may take to be read to the end
PAGE_FILL = 30             # videos a window should hold: 60 % of a page, the rest is room for bursts
CATCH_UP_VIDEOS = 150      # a phrase that is behind reads windows of about this many videos (3 pages) ...
MAX_CATCH_UP_DAYS = 8      # ... and of at most this many days
MAX_LAG_DAYS = 30          # no phrase is read from further back than this (the depth of the probe): older days are let go
DUE_SLACK_HOURS = 4        # runs are at least RUN_EVERY_HOURS (20) apart, not 24: a window is due 4 hours early
SPLIT_DAYS = 1.25          # a longer window that was not read to the end is searched again from its start, short
WIDE_FOUND = 45            # a one-day window with this many videos, or not read to the end, marks a wide phrase
DEEP_PAGES = 2             # a wide phrase gets a page 2 when the budget allows (it also measures what page 1 misses) ...
DEEP_MAX, DEEP_UNTIL = 15, 80   # ... at most this many such searches a run, and only while the last 24 hours (this run included) hold fewer than DEEP_UNTIL
NEW_PRIORITY = 3.0         # a never-searched phrase ranks like one that has waited 3 days
WEIGHT_MIN, WEIGHT_MAX = 0.5, 2.0   # the order of the queue moves at most so much by key_score
SMALL_PER_DAY, SMALL_VIDEOS = 5, 50   # a small result set (archanomaly): at most this many videos a day, and this many in all
ARCH_CHANCE = 1.0          # archanomaly needs "by luck, at the usual rate, so many anomalies in a set this small" to happen in at most this share of cases: 1.0 = no such test
ARCH_PRIOR_RATE, ARCH_PRIOR_VIDEOS = 0.05, 100   # the usual rate (anomaly channels a video) starts as 0.05 worth 100 videos, then follows the data
ARCH_BASE_MIN = 0.01       # ... and is never taken lower than this
AGE_EDGES = (3, 5, 9, 16)  # days: the age classes of the views norm
MIN_REF = 30               # videos an age class needs before it has a norm
VIEW_CAP = 10              # one video counts at most 10 times the median of its age class
K_VIEWS, K_DAYS = 10, 3    # key_score: pseudo-videos at the norm, pseudo-days at the typical rate
MIN_SCORED = 3             # videos with a norm a phrase needs before its key_score leaves 1.00
SCORE_MAX = 10.0
FUNNEL_V5 = (("searches", "INTEGER"), ("window_from", "TEXT"), ("window_to", "TEXT"), ("probe", "INTEGER"),
             ("exhausted", "INTEGER"), ("let_go", "REAL"), ("on_topic", "INTEGER"),
             ("views_n", "INTEGER"), ("views_sum", "INTEGER"), ("ratio_n", "INTEGER"), ("ratio_sum", "REAL"),
             ("new_anomalies", "REAL"), ("crawl_anomalies", "REAL"), ("core", "INTEGER"), ("core_anomalies", "INTEGER"),
             ("core_fresh", "INTEGER"), ("arch", "INTEGER"), ("arch_luck", "REAL"), ("head_found", "INTEGER"),
             ("head_new", "INTEGER"), ("deep_new", "INTEGER"))
PHRASE_HEAD = ["Дата поиска", "Фраза", "Дата добавления", "Поисков всего", "Видео всего", "Видео с просмотрами", "Просмотров в среднем",
               "Просмотры к норме", "key_score", "Найдено видео", "Чёрный список ключевиков", "Чёрный список ЦА",
               "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий", "Прервано",
               "Поисков в запуске", "Окно с", "Окно по", "Выдача целиком", "Видео в сутки", "Новых аномалий",
               "Через обход", "Архианомалия", "Рост числа новых видео"]
PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10, 10, 10, 12, 16, 16, 12, 11, 11, 10, 14, 15]
ACTIVE_DAYS = 30           # the typical figures count the phrases visited in the last 30 days
NARROW_PER_DAY = 10        # the scorecard calls a phrase narrow at this many videos a day or fewer
API_TIME = "%Y-%m-%dT%H:%M:%SZ"
PAUSE = 3  # seconds before every API call, searches included (the owner's pace)
CRAWL_DEPTH = 4  # steps of "featured channels" away from the found channels; 0 turns the crawl off
UNITS_PER_RUN = 8000  # of the 10,000 daily non-search units: the crawl stops once the run has spent this many
CRAWL_ERRORS_IN_A_ROW = 5  # the crawl skips a channel that fails with an error, and stops after this many in a row
FROM_SEARCH = "поиск"  # the source of a channel the search phrases found (the other source is a channel's url)
MAX_RUN_SHEETS = 90
STALE_HOURS = 30  # no successful run for longer than this is an error
RUN_EVERY_HOURS = 20  # at most one complete run per this many hours: the daily scheduler retries must not all search
TABLE = "аномалии.xlsx"
API_KEY: str | None = None  # set by main()
SHEETS_URL: str | None = None  # the shared Google Sheet's Apps Script web app and its token: both optional, set by main()
SHEETS_TOKEN: str | None = None
SHEETS_TIMEOUT = 300  # the script rewrites every missing tab, which can take a while on the first push
ANOMALY_TABS = (  # (key, name, most long videos, old): the Sheet finds a tab by its key, so people may rename it
    ("anomalies_1", "Аномалии 1", FEW_VIDEOS, False), ("anomalies_2", "Аномалии 2", MAX_VIDEOS - 1, False),
    ("anomalies_3", "Аномалии 3", FEW_VIDEOS, True), ("anomalies_4", "Аномалии 4", MAX_VIDEOS - 1, True))
LISTS_TAB = "Списки"  # the tab people edit: columns A to E, the phrases, their black list, both lists of TA, channels
LIST_KEYS = ("keywords", "blacklist", "ta", "white", "channels")  # in the column order; "ta" and "white" hold tag names
CHANNELS_FILE = "blacklist_channels.txt"  # the black list of channels (urls, @handles or ids), the fallback of column E
TAGS_FILE = "tags_ta.txt"  # what each tag of the black list of TA stands for: its countries, languages and words
WHITE_TAGS_FILE = "tags_white.txt"  # the same for the white list of TA, whose tags are in priority order
LISTS_CACHE = "lists_cache.json"  # the lists of the last good read of the tab, for when it cannot be read
CALLS = Counter()  # API answers that came back whole, by endpoint; per process, so one scheduled run is one count
LONG_PLAYLISTS = Counter()  # long-video playlists of this process: "read" (they exist) and "missing" (a 404)
REFUSALS: list[str] = []  # a note for every 429 or spent quota of this process, repeated at the end of the run
log = logging.getLogger("finder")
logging.addLevelName(logging.INFO, "ИНФО")
logging.addLevelName(logging.WARNING, "ВНИМАНИЕ")
logging.addLevelName(logging.ERROR, "ОШИБКА")

NETWORK_ERRORS = (OSError, http.client.HTTPException)  # HTTPError, timeouts, dropped or truncated responses
BAD_ITEM = (KeyError, TypeError, ValueError, AttributeError)  # a malformed API item is skipped, never fatal
# (AttributeError: .get() on a null parent, where subscripting would raise TypeError)
DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")
SCHEMA = """DROP TABLE IF EXISTS anomalies;
CREATE TABLE IF NOT EXISTS runs (run_at TEXT PRIMARY KEY, complete INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots (
  run_at TEXT NOT NULL,
  channel_id TEXT NOT NULL,
  url TEXT NOT NULL,
  subs INTEGER NOT NULL,
  first_video_at TEXT NOT NULL,  -- the channel's creation (its oldest upload until 2026-10-08): a young channel's age
  top_views INTEGER,
  top_title TEXT,
  top_published_at TEXT,
  source TEXT,  -- FROM_SEARCH, or the url of the channel that features this one; NULL in rows of before the crawl
  white TEXT,  -- the title of the white-list tag it matched, or NULL
  videos INTEGER,  -- its long videos (the "Videos" tab: no Shorts, no live streams); NULL in rows of before v4
  oldest_at TEXT,  -- the date of its first long video: an old channel's age; NULL in rows of before v4
  PRIMARY KEY (run_at, channel_id)
);
CREATE TABLE IF NOT EXISTS funnel (
  run_at TEXT NOT NULL,
  keyword TEXT NOT NULL,
  found INTEGER NOT NULL,
  blacklisted INTEGER NOT NULL,
  ta INTEGER NOT NULL,
  live_or_bad INTEGER NOT NULL,
  too_short INTEGER NOT NULL,
  qualified INTEGER NOT NULL,
  channels INTEGER NOT NULL,
  anomalies INTEGER NOT NULL,
  cut INTEGER NOT NULL,
  PRIMARY KEY (run_at, keyword)
);
CREATE TABLE IF NOT EXISTS video_views (run_at TEXT NOT NULL, video_id TEXT NOT NULL, age REAL NOT NULL, views INTEGER NOT NULL,
  full INTEGER NOT NULL, PRIMARY KEY (run_at, video_id));
"""


def prepare(con: sqlite3.Connection) -> None:
    """Create the tables, and give a snapshots table of an older layout the columns it lacks, keeping its rows."""
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(snapshots)")}
    for column, kind in (("source", "TEXT"), ("white", "TEXT"), ("videos", "INTEGER"), ("oldest_at", "TEXT")):
        if column not in have:
            con.execute("ALTER TABLE snapshots ADD COLUMN %s %s" % (column, kind))
    have = {r[1] for r in con.execute("PRAGMA table_info(funnel)")}
    for column, kind in FUNNEL_V5:
        if column not in have:
            con.execute("ALTER TABLE funnel ADD COLUMN %s %s" % (column, kind))


def read_lines(path: Path) -> list[str]:
    lines = [line.strip() for line in path.read_text(encoding="utf-8-sig").splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


def parse_duration(iso: str) -> int:
    m = DURATION.fullmatch(iso)
    if not m:
        return 0
    days, hours, minutes, seconds = (int(g or 0) for g in m.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds


def stamp(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def age_days(since: datetime, now: datetime) -> int:
    """Whole days since the channel's creation, at least 1: a younger channel (or a PC clock that runs behind) is 1."""
    return max(1, (now - since).days)


def score(subs: int, age: int, videos: int | None) -> float:
    """Subscribers per day of age per square root of the long videos; a row of before v4 has no count (NULL): 1."""
    return subs / age / math.sqrt(videos or 1)


def utc(text) -> datetime | None:
    """An API timestamp as an aware datetime; None when it is missing, unreadable or has no time zone."""
    try:
        when = datetime.fromisoformat(text)
    except BAD_ITEM:
        return None
    return when if when.tzinfo else None


def is_old(created: datetime, run_time: datetime) -> bool:
    """True for a channel created MAX_AGE_DAYS or more before the run: its age counts from its first long video."""
    return created <= run_time - timedelta(days=MAX_AGE_DAYS)


def tabs_of(created: datetime, videos: int | None, run_time: datetime) -> list[int]:
    """The indexes in ANOMALY_TABS of the tabs a snapshot belongs to: an old channel only to the old tabs, a young one
    only to the young, and only while its long videos are at most the tab's limit. A row of before v4 (no count) fits
    none."""
    old = is_old(created, run_time)
    return [n for n, (_, _, most, wants_old) in enumerate(ANOMALY_TABS)
            if wants_old == old and videos is not None and videos <= most]


def label(run_at: str) -> str:
    """A run's name in the workbook: its start in the PC's local time, which is the owner's wall clock."""
    return datetime.fromisoformat(run_at).astimezone().strftime("%Y-%m-%d %H.%M")


XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")  # not allowed in XML 1.0
MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def xml_text(value) -> str:
    return escape(XML_BAD.sub("", str(value)), {'"': "&quot;"})


def xlsx_cell(ref: str, value) -> str:
    """One cell: a number, a clickable https link, or text (inline, so it is never run as a formula)."""
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)):
        return '<c r="%s"><v>%s</v></c>' % (ref, value)
    text = xml_text(value)
    if text.startswith("https://"):
        formula = xml_text('HYPERLINK("%s")' % str(value).replace('"', '""'))
        return '<c r="%s" t="str"><f>%s</f><v>%s</v></c>' % (ref, formula, text)
    return '<c r="%s" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, text)


def write_xlsx(path: Path, sheets: list[tuple[str, list[float], list[list]]], active: int = 0) -> None:
    """A minimal Excel workbook: per sheet (name, column widths, rows), the first row frozen as the header.

    Written to a temporary file first: a PermissionError (the file is open in Excel) leaves the old file intact.
    """
    numbers = range(1, len(sheets) + 1)
    types = (XML_HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/xl/workbook.xml" '
             'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
             + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" '
                       'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i
                       for i in numbers) + "</Types>")
    root_rels = (XML_HEAD + '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" '
                 'Target="xl/workbook.xml"/></Relationships>' % (PKG_NS, REL_NS))
    book = (XML_HEAD + '<workbook xmlns="%s" xmlns:r="%s"><bookViews><workbookView activeTab="%d"/></bookViews>'
            '<sheets>%s</sheets></workbook>'
            % (MAIN_NS, REL_NS, active, "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (xml_text(name), i, i)
                                                for i, (name, _, _) in zip(numbers, sheets))))
    book_rels = (XML_HEAD + '<Relationships xmlns="%s">%s</Relationships>'
                 % (PKG_NS, "".join('<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>'
                                    % (i, REL_NS, i) for i in numbers)))
    tmp = path.with_name(path.name + ".tmp")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", types)
            z.writestr("_rels/.rels", root_rels)
            z.writestr("xl/workbook.xml", book)
            z.writestr("xl/_rels/workbook.xml.rels", book_rels)
            for i, (_, widths, rows) in zip(numbers, sheets):
                cols = "".join('<col min="%d" max="%d" width="%s" customWidth="1"/>' % (c, c, w)
                               for c, w in enumerate(widths, 1))
                data = "".join('<row r="%d">%s</row>' % (r, "".join(xlsx_cell("%s%d" % (chr(65 + c), r), v)
                                                                    for c, v in enumerate(row)))
                               for r, row in enumerate(rows, 1))  # ponytail: columns A-Z only, the tables use 12
                selected = ' tabSelected="1"' if i - 1 == active else ""
                z.writestr("xl/worksheets/sheet%d.xml" % i,
                           XML_HEAD + '<worksheet xmlns="%s"><sheetViews><sheetView workbookViewId="0"%s>'
                           '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView>'
                           '</sheetViews><cols>%s</cols><sheetData>%s</sheetData></worksheet>'
                           % (MAIN_NS, selected, cols, data))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def sheets_cell(value):
    """A cell for Google Sheets, which reads text like a typed entry: a link becomes a formula, text that would run
    as a formula (a video title like "=1+1") gets a leading apostrophe and stays text."""
    if value is None:
        return ""
    if isinstance(value, str):
        if value.startswith("https://"):
            return '=HYPERLINK("%s")' % value.replace('"', '""')
        if value[:1] in ("=", "+", "-", "@"):
            return "'" + value
    return value


def sheets_call(body: dict, failed: str) -> str | None:
    """POST to the Apps Script web app and return its answer; on a network error None and the warning `failed`."""
    body = {"token": SHEETS_TOKEN, **body}
    request = urllib.request.Request(SHEETS_URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:  # the 302 after the POST is followed as a GET: the script has already run, the answer is only fetched
        with urllib.request.urlopen(request, timeout=SHEETS_TIMEOUT) as response:
            return response.read().decode("utf-8", "replace").strip()
    except NETWORK_ERRORS as err:
        log.warning(failed, error_reason(err))
        return None


def push_sheets(sheets: list[tuple[str, list[float], list[list]]]) -> None:
    """Mirror the workbook into the shared Google Sheet through its Apps Script web app; never fatal.

    `sheets` is the workbook's: "Фразы", then the four anomaly tabs of the newest run, then the older runs, which stay
    in the workbook only. The tabs go: the four anomaly tabs (a visitor opens the first and wants the channels),
    "Списки" (people edit it, so the script only sets its place), "Фразы". Every tab carries a stable key besides its
    name, and the script finds a tab by it, so people may rename a tab. The script replaces the anomaly tabs and "Фразы"
    every time, so a push that failed, or that ran twice, is repaired by the next one.
    """
    if not (SHEETS_URL and SHEETS_TOKEN):
        return

    def tab(key, sheet, mode):
        name, widths, rows = sheet
        return {"key": key, "name": name, "mode": mode, "widths": widths,
                "rows": [[sheets_cell(v) for v in row] for row in rows]}

    phrases, *rest = sheets
    tabs = [*(tab(key, sheet, "replace") for (key, *_), sheet in zip(ANOMALY_TABS, rest)),
            {"key": "lists", "name": LISTS_TAB, "mode": "keep"}, tab("phrases", phrases, "replace")]
    answer = sheets_call({"sheets": tabs},
                         "Google-таблица не обновилась (%s): данные сохранены, следующий запуск её допишет")
    if answer is not None and not answer.startswith("ok"):
        log.warning("Google-таблица не обновилась (ответ: %s): проверьте токен и адрес в .env", answer[:40] or "пусто")


def tag_key(name: str) -> str:
    """A tag as people type it: case, spacing and ё/е do not matter."""
    return " ".join(name.split()).casefold().replace("ё", "е")


def read_tags(path: Path) -> dict[str, tuple[str, list[str]]]:
    """What each tag of the black list of TA stands for, by tag_key: (title, rule lines).

    A block starts with a [Title] line; comments, blank lines and anything before the first block are dropped.
    """
    tags: dict[str, tuple[str, list[str]]] = {}
    rules = None
    for line in path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            title = " ".join(line[1:-1].split())
            rules = tags.setdefault(tag_key(title), (title, []))[1] if title else None  # a repeated title goes on
        elif rules is not None:
            rules.append(line)
    return tags


def expand_tags(names: list[str], library: dict) -> tuple[list[str], list[str]]:
    """The rule lines behind the tags, each once and in order, and the tags that have no breakdown."""
    rules: dict[str, None] = {}
    unknown = []
    for name in names:
        if tag_key(name) in library:
            rules.update(dict.fromkeys(library[tag_key(name)][1]))
        else:
            unknown.append(name)
    return list(rules), unknown


def clean_cells(cells) -> list[str]:
    """The entries of a list: text, stripped, without blank cells and # comments."""
    texts = (str(c).strip() for c in cells if c is not None) if isinstance(cells, list) else ()
    return [t for t in texts if t and not t.startswith("#")]


def file_lists(folder: Path, library: dict, white_library: dict) -> dict[str, list[str]]:
    """The lists as the files have them; with no Sheet every tag of the two breakdown files is on."""
    def lines(name):
        return read_lines(folder / name) if (folder / name).exists() else []
    return {"keywords": lines("keywords.txt"), "blacklist": lines("blacklist.txt"),
            "ta": [title for title, _ in library.values()], "white": [title for title, _ in white_library.values()],
            "channels": lines(CHANNELS_FILE)}


def cached_lists(folder: Path) -> dict[str, list[str]] | None:
    """The lists of the last good read of the tab. A cache from before the white list or the black list of channels
    lacks that key (and so does this): the files then give it."""
    try:
        data = json.loads((folder / LISTS_CACHE).read_text(encoding="utf-8"))
        return {key: clean_cells(data[key]) for key in LIST_KEYS if key not in ("white", "channels") or key in data}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def pull_lists(seed: dict[str, list[str]], titles: list[str], white_titles: list[str]) -> dict[str, list[str]] | None:
    """The five lists as the "Списки" tab has them now, or None. A missing tab is created from `seed`; the script
    offers `titles` as the tags to pick in the column of the black list of TA and `white_titles` in that of the white
    list, and flags any other tag. A list the script's answer lacks (a deployment from before the white list answers
    only three columns, one from before the black list of channels four) keeps its value in `seed` instead of
    becoming empty."""
    choices = {"ta": titles, "white": white_titles}
    body = {"lists": [{"key": key, "lines": [sheets_cell(v) for v in seed[key]],
                       **({"choices": choices[key]} if key in choices else {})} for key in LIST_KEYS]}
    answer = sheets_call(body, "Списки из Google-таблицы не прочитаны (%s): беру прежние")
    if answer is None:
        return None
    try:
        remote = json.loads(answer)
        if not isinstance(remote, dict):
            raise ValueError
    except ValueError:
        log.warning("Списки из Google-таблицы не прочитаны (ответ: %s): проверьте токен и адрес в .env",
                    answer[:40] or "пусто")
        return None
    return {key: clean_cells(remote[key]) if key in remote else seed[key] for key in LIST_KEYS}


def pick_tags(names: list[str], library: dict) -> tuple[list[tuple[str, list[str]]], list[str]]:
    """The tags of a list that have a breakdown, as (title, rule lines) in the order of the list, each once; and the
    names that have none."""
    picked: dict[str, tuple[str, list[str]]] = {}
    unknown = []
    for name in names:
        if tag_key(name) in library:
            picked.setdefault(tag_key(name), library[tag_key(name)])
        else:
            unknown.append(name)
    return list(picked.values()), unknown


CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")  # a channel id; its case matters
CHANNEL_HANDLE = re.compile(r"@[\w.\-]+")
CHANNEL_URL = re.compile(r"(?i:(?:https?://)?(?:www\.|m\.)?youtube\.com)/"
                         r"(@[\w.\-]+|channel/UC[A-Za-z0-9_-]{22})(?:[/?#].*)?")


def channel_key(entry: str) -> str | None:
    """A channel of the black list of channels as one key: "@handle" casefolded, or the channel id as it is. The entry
    may be a channel url (`youtube.com/@handle` or `youtube.com/channel/UC...`, with or without scheme, `www.` or
    `m.`, anything after the channel, percent-encoded or not), a bare `@handle` or a bare channel id; None for anything
    else (the old `/c/name` and `/user/name` urls included: they name no handle)."""
    text = urllib.parse.unquote(str(entry).strip())
    url = CHANNEL_URL.fullmatch(text)
    key = url.group(1).removeprefix("channel/") if url else text
    if CHANNEL_ID.fullmatch(key):
        return key
    return key.casefold() if CHANNEL_HANDLE.fullmatch(key) else None


def load_lists(folder: Path) -> dict:
    """The lists a run uses: the phrases, their black list, the rule lines behind the tags of the black list of TA, the
    white list of TA as (title, rule lines) in priority order, and the black list of channels as its raw entries.

    With the Sheet set up they are what its "Списки" tab holds now (an empty phrase column does not count: the previous
    phrases stay), else those of the last good read, else the files. Never fatal.
    """
    library = read_tags(folder / TAGS_FILE)
    white_library = read_tags(folder / WHITE_TAGS_FILE)
    lists = file_lists(folder, library, white_library)
    if SHEETS_URL and SHEETS_TOKEN:
        lists = {**lists, **(cached_lists(folder) or {})}  # a cache from before the white list leaves it to the files
        pulled = pull_lists(lists, [title for title, _ in library.values()],
                            [title for title, _ in white_library.values()])
        if pulled is not None:
            if not pulled["keywords"]:
                log.warning("На вкладке «%s» нет ни одной фразы: беру прежние", LISTS_TAB)
            lists = {**pulled, "keywords": pulled["keywords"] or lists["keywords"]}
            try:
                (folder / LISTS_CACHE).write_text(json.dumps(lists, ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError as err:
                log.warning("Не удалось записать %s (%s): при сбое таблицы возьму файлы", LISTS_CACHE, error_reason(err))
            log.info("Списки из вкладки «%s»: фраз %d, чёрный список %d, тегов ЦА %d, тегов белого списка %d",
                     LISTS_TAB, len(lists["keywords"]), len(lists["blacklist"]), len(lists["ta"]), len(lists["white"]))
    rules, unknown = expand_tags(lists["ta"], library)
    if unknown:
        log.warning("Теги ЦА без разбора не действуют: %s. Опишите их в %s", ", ".join(unknown), TAGS_FILE)
    white, white_unknown = pick_tags(lists["white"], white_library)
    if white_unknown:
        log.warning("Теги белого списка без разбора не действуют: %s. Опишите их в %s", ", ".join(white_unknown),
                    WHITE_TAGS_FILE)
    for entry in lists["channels"]:
        if channel_key(entry) is None:
            log.warning("Не понял запись чёрного списка каналов: %s", entry)
    return {"keywords": lists["keywords"], "blacklist": lists["blacklist"], "ta": rules, "white": white,
            "channels": lists["channels"]}


def hours_since_ok(folder: Path, now: datetime) -> float:
    path = folder / "last_ok.txt"
    if not path.exists():
        path.write_text(stamp(now), encoding="utf-8")  # the first attempt starts the clock
        return 0.0
    return (now - datetime.fromisoformat(path.read_text(encoding="utf-8-sig").strip())).total_seconds() / 3600


def api(endpoint: str, **params) -> dict:
    """One YouTube Data API call, after the pause. The single place every call goes through, so a 429 or a spent quota
    is made loud here, whoever asked."""
    # ponytail: no retries; re-running the same day spends search quota again
    time.sleep(PAUSE)
    url = "https://www.googleapis.com/youtube/v3/%s?%s" % (endpoint, urllib.parse.urlencode(params))
    request = urllib.request.Request(url, headers={"X-Goog-Api-Key": API_KEY})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as err:
        note_refusal(endpoint, err)
        raise
    CALLS[endpoint] += 1  # only a whole answer counts: a refused or cut one spent no quota
    return answer


def is_refusal(err: Exception) -> bool:
    """True for a 429 or a quota error: the API refuses for now, and the next call would only be refused too."""
    return isinstance(err, urllib.error.HTTPError) and (err.code == 429 or "quota" in error_reason(err).casefold())


def note_refusal(endpoint: str, err: urllib.error.HTTPError) -> None:
    """A 429 or a quota error is an ERROR line now, naming the limit and what to do, and a note that log_spend() repeats
    at the end of the run. Any other HTTP error is left to its caller."""
    if not is_refusal(err):
        return
    reason = error_reason(err)  # remembered on the exception, so the callers can still ask
    note = "%s: HTTP %d, %s; до отказа запросов: поисковых %d, остальных %d; пауза %d с" % (
        endpoint, err.code, reason, CALLS["search"], sum(CALLS.values()) - CALLS["search"], PAUSE)
    REFUSALS.append(note)
    if "perminute" in reason.casefold():
        advice = "Лимит в минуту: увеличьте PAUSE в finder.py"
    elif "perday" in reason.casefold():
        advice = "Лимит в сутки: квота на сегодня израсходована, продолжайте завтра"
    else:
        advice = "Какой это лимит, ответ не сказал"
    log.error("Отказ API: %s. %s", note, advice)


def error_reason(err: Exception) -> str:
    """Short reason code only, never message text: the API reason of an HTTPError, else its status or class name.

    An HTTP error body can be read only once, so the answer is remembered on the exception (run() and main() both ask).
    """
    if not hasattr(err, "reason_code"):
        try:
            body = json.load(err)["error"]
            err.reason_code = str(body["errors"][0]["reason"])
            limits = [d["metadata"]["quota_limit"] for d in body.get("details", [])
                      if isinstance(d, dict) and "quota_limit" in d.get("metadata", {})]
            if limits:  # which limit refused: per day or per minute
                err.reason_code += " " + str(limits[0])
        except Exception:  # not an HTTPError, or an unreadable or unexpected error body
            err.reason_code = str(getattr(err, "code", type(err).__name__))
    return err.reason_code


def search_page(keyword, published_after, published_before, page_token=None):
    params = {"part": "id", "type": "video", "videoDuration": "long", "order": "relevance",
              "maxResults": 50, "publishedAfter": published_after, "publishedBefore": published_before, "q": keyword,
              "videoCategoryId": MUSIC_CATEGORY, "regionCode": "US", "relevanceLanguage": "en"}
    if page_token:
        params["pageToken"] = page_token
    response = api("search", **params)
    ids = []
    for item in response.get("items", []):
        try:
            video_id = item["id"]["videoId"]
        except BAD_ITEM:
            continue  # not a video, or malformed: nothing to collect
        if not isinstance(video_id, str) or not video_id:
            continue  # T0-FIX: malformed ids cannot be used in later API requests
        ids.append(video_id)
    total = (response.get("pageInfo") or {}).get("totalResults")
    return ids, response.get("nextPageToken"), total if isinstance(total, int) else None


# Devanagari, then Gurmukhi to Malayalam. Left out on purpose: Bengali (0980-09FF), and the signs all scripts share,
# the om sign (0950) and the dandas (0964-0965), which a meditation title or a Bengali title has.
INDIC = re.compile("[\u0900-\u094f\u0951-\u0963\u0966-\u097f\u0a00-\u0d7f]")
# The letters Urdu has and Arabic and Persian do not. Not 06BE: in Kurdish and Uyghur that is a plain h.
URDU = re.compile("[\u0679\u0688\u0691\u06ba\u06c1\u06d2]")
SCRIPTS = {"in": INDIC, "pk": URDU}  # a script counts only while its country is on the list


def parse_ta(lines: list[str]) -> dict:
    """The black list of TA from the rule lines behind its tags (tags_ta.txt): country codes, language codes and whole-word terms."""
    codes = {"страна": set(), "язык": set()}
    terms = []
    for line in lines:
        kind, colon, value = line.partition(":")
        kind, value = kind.strip().casefold(), value.strip().casefold()
        if colon and kind in codes:
            if value:  # an empty code must never match everything
                codes[kind].add(value)
        elif re.search(r"\w", line):  # a term of only "-" or "|" would match half of all titles
            terms.append(line.strip())  # any other line, a colon in it or not, is a term
    words = re.compile("(?<!\\w)(?:%s)(?!\\w)" % "|".join(map(re.escape, terms)), re.IGNORECASE) if terms else None
    return {"countries": codes["страна"], "languages": codes["язык"], "words": words}


NO_TA = parse_ta([])


def ta_hit(ta: dict, text: str, langs=()) -> bool:
    """True when the black list names a language tag (or its region), a script or a word of the text."""
    for tag in langs:
        if tag:
            language, *regions = str(tag).casefold().split("-")
            if language in ta["languages"] or not ta["countries"].isdisjoint(regions):
                return True
    return (any(rx.search(text) for code, rx in SCRIPTS.items() if code in ta["countries"])
            or (ta["words"] is not None and ta["words"].search(text) is not None))


def white_rank(white: list, text: str, langs=(), country: str | None = None) -> int:
    """Where the text belongs on the white list `white`, a list of (title, parsed rules) with the most important tag
    first: the index of the first tag that the text or a language tag hits (as ta_hit does) or that lists the profile
    country (unlike the black list, the country in a channel's profile counts here); len(white) when no tag does."""
    country = country.casefold() if isinstance(country, str) else ""
    for index, (_, rules) in enumerate(white):
        if ta_hit(rules, text, langs) or (country and country in rules["countries"]):
            return index
    return len(white)


def white_title(white: list, rank: int) -> str | None:
    """The title of the white-list tag at this rank, None for the rank past the list: no tag."""
    return white[rank][0] if rank < len(white) else None


def classify_videos(video_ids: list[str], blacklist: list[str], ta: dict | None = None) -> dict[str, dict]:
    """Every video that parsed, by id, with its bucket: blacklisted, ta, live_or_bad, too_short or qualified."""
    terms = [term.casefold() for term in blacklist]
    ta = NO_TA if ta is None else ta
    found, skipped = {}, []
    for i in range(0, len(video_ids), 50):
        response = api("videos", part="contentDetails,snippet,statistics", id=",".join(video_ids[i:i + 50]))
        for v in response.get("items", []):
            vid = "?"
            try:  # real items sometimes lack fields (a duration, say): such an item is skipped and logged below
                vid = str(v["id"])
                snippet = v["snippet"]
                channel_id, title = snippet["channelId"], snippet["title"]
                channel_title = snippet.get("channelTitle", "")
                text = (title + " " + channel_title).casefold()
                tags = list(map(str, snippet.get("tags") or []))
                full_text = " ".join([title, channel_title, str(snippet.get("description") or ""), *tags]).casefold()
                try:
                    views = int(v["statistics"]["viewCount"])
                except BAD_ITEM:
                    views = None  # the count is hidden
                duration = 0  # only read for items that are neither blacklisted, ta nor live
                if any(term in text for term in terms):
                    bucket = "blacklisted"
                elif ta_hit(ta, " ".join([title, channel_title, *map(str, snippet.get("tags") or [])]),
                            [snippet.get("defaultLanguage"), snippet.get("defaultAudioLanguage")]):
                    bucket = "ta"
                elif snippet.get("liveBroadcastContent", "none") != "none":
                    bucket = "live_or_bad"
                else:
                    duration = parse_duration(v["contentDetails"]["duration"])
                    bucket = "qualified" if duration >= MIN_DURATION else "too_short"
                found[vid] = {"channel_id": channel_id, "title": title, "duration": duration, "bucket": bucket,
                              "published_at": utc(snippet.get("publishedAt")), "views": views, "text": full_text,
                              "tags": tags, "channel_title": channel_title}
            except BAD_ITEM:
                skipped.append(vid)
    if skipped:
        log.info("Пропущено видео без нужных полей: %d, первые 10: %s", len(skipped), ",".join(skipped[:10]))
    return found


def big_channels(channel_ids: list[str], ta: dict | None = None, white: list = ()) -> tuple[list[dict], set[str]]:
    """The channels that can be anomalies, and the ids of those the black list of TA flagged, whatever their size.

    Each candidate also has "white", its rank on the white list (len(white) = none), and "music", False only when
    YouTube lists topics for the channel and none of them is music.
    """
    ta = NO_TA if ta is None else ta
    big, flagged, skipped = [], set(), []
    for i in range(0, len(channel_ids), 50):
        response = api("channels", part="snippet,statistics,contentDetails,topicDetails",
                       id=",".join(channel_ids[i:i + 50]))
        for ch in response.get("items", []):
            cid = "?"
            try:  # a channel with missing or invalid fields is skipped and logged below
                cid = str(ch["id"])
                snippet = ch["snippet"]
                if ta_hit(ta, snippet["title"], [snippet.get("defaultLanguage")]):
                    flagged.add(cid)
                    continue
                stats = ch["statistics"]
                subs = int(stats.get("subscriberCount", 0))  # absent when the count is hidden
                video_count = int(stats.get("videoCount", 0))
                created = datetime.fromisoformat(snippet["publishedAt"])  # the channel's creation
                if not stats.get("hiddenSubscriberCount", False) and subs >= MIN_SUBS:
                    custom = snippet.get("customUrl", "")
                    path = custom if isinstance(custom, str) and custom.startswith("@") else "channel/" + cid
                    topics = (ch.get("topicDetails") or {}).get("topicCategories")
                    about = snippet["title"] + " " + str(snippet.get("description") or "")
                    big.append({"channel_id": cid, "title": snippet["title"], "subs": subs,
                                "video_count": video_count, "created": created,
                                "uploads": ch["contentDetails"]["relatedPlaylists"]["uploads"],
                                "url": "https://www.youtube.com/" + path,
                                "white": white_rank(white, about, [snippet.get("defaultLanguage")],
                                                    snippet.get("country")),
                                "music": not topics or any("music" in str(t).casefold() for t in topics)})
            except BAD_ITEM:
                skipped.append(cid)
    if skipped:
        log.info("Пропущено каналов без нужных полей: %d, первые 10: %s", len(skipped), ",".join(skipped[:10]))
    return big, flagged


def long_uploads(uploads_id: str, cutoff: datetime | None = None) -> list[tuple[str, str | None]] | None:
    """The channel's long videos, newest first, as (video id, the date it was published or None): what YouTube's
    "Videos" tab shows, so Shorts and live streams are never in it. They are read from the channel's long-form
    playlist, "UULF" + the rest of the id of its uploads playlist ("UU...").

    None when the channel does not fit: that playlist is not found (a 404: no long videos) or is empty, its
    `totalResults` (when a whole number) or the items read reach MAX_VIDEOS, or, only with a `cutoff`, a video was
    published on or before it. The reading then stops right there, so one call rejects most old channels (an old channel
    must have shown its first video after the cutoff). A malformed item is skipped; one without a usable date is kept
    with None and never rejects.
    """
    # ponytail: the UULF playlist is undocumented; if YouTube drops it every channel reads as having no long videos
    # (log_spend() shouts when none is read and many are missing)
    params = {"part": "contentDetails", "playlistId": "UULF" + uploads_id[2:], "maxResults": 50}
    found: list[tuple[str, str | None]] = []
    for _ in range(MAX_VIDEOS // 50 + 2):  # a page without items but with a token cannot loop
        try:
            response = api("playlistItems", **params)
        except urllib.error.HTTPError as err:
            if err.code == 404:
                LONG_PLAYLISTS["missing"] += 1
                return None
            raise
        if "pageToken" not in params:
            LONG_PLAYLISTS["read"] += 1  # a playlist is counted once, not once per page
        try:
            total = response["pageInfo"]["totalResults"]
        except BAD_ITEM:
            total = None
        if isinstance(total, int) and total >= MAX_VIDEOS:
            return None
        for item in response.get("items", []):
            try:
                details = item["contentDetails"]
                video_id = details["videoId"]
                published = details.get("videoPublishedAt")
            except BAD_ITEM:
                continue  # a malformed item is skipped, never fatal
            if not (isinstance(video_id, str) and video_id):
                continue  # no video id: not a video
            when = utc(published)
            if cutoff is not None and when is not None and when <= cutoff:
                return None  # the channel's first video is not recent: no need to read on
            found.append((video_id, published if when else None))
        if len(found) >= MAX_VIDEOS:
            return None
        if not response.get("nextPageToken"):
            return found or None
        params["pageToken"] = response["nextPageToken"]
    return None  # the page cap hit with pages left: far too many videos


def top_video(video_ids: list[str], ta: dict | None = None, white: list = ()) -> dict:
    """What the uploads say about their channel. {"ta": True} when any of them, whatever its length, hits the black
    list of TA: the channel is then out. Otherwise a dict with "white", the best rank on the white list over all the
    uploads (title and tags, whatever their length or category), and, when there is one, the most viewed upload of
    20 minutes or longer in the music category (the first wins a tie) as "title", "views" and "published_at", as of
    now."""
    ta = NO_TA if ta is None else ta
    best, rank = {}, len(white)
    for i in range(0, len(video_ids), 50):
        response = api("videos", part="contentDetails,statistics,snippet", id=",".join(video_ids[i:i + 50]))
        for v in response.get("items", []):
            try:
                duration = parse_duration(v["contentDetails"]["duration"])
                views = int(v["statistics"]["viewCount"])
                snippet = v["snippet"]
                title, published_at = snippet["title"], snippet["publishedAt"]
                langs = [snippet.get("defaultLanguage"), snippet.get("defaultAudioLanguage")]
                text = " ".join([title, *map(str, snippet.get("tags") or [])])
                if ta_hit(ta, text, langs):
                    return {"ta": True}
                rank = min(rank, white_rank(white, text, langs))
            except BAD_ITEM:
                continue  # a malformed item is skipped, never fatal
            if (duration >= MIN_DURATION and snippet.get("categoryId") == MUSIC_CATEGORY
                    and (not best or views > best["views"])):
                best = {"title": title, "views": views, "published_at": published_at}
    return {**best, "white": rank}


def check_channel(ch: dict, cutoff: datetime, ta: dict | None, white: list) -> dict | None:
    """The one check of a candidate (a big_channels dict), shared by the search stage and the crawl. A young channel
    (created after `cutoff`) has all its long videos read; an old one only while its first long video is under
    MAX_AGE_DAYS old (see long_uploads). None when it does not fit: no long videos, MAX_VIDEOS or more of them, or an
    old channel whose first video is too old or undated. {"ta": True} when any long upload hits the black list of TA.
    Otherwise {"videos": how many long videos it has, "oldest": the date of the first of them as a stamp (None if none
    is dated), "top": top_video's answer, "white": the better white rank of the channel and its long uploads}.

    Network errors propagate: each caller has its own policy for them.
    """
    young = ch["created"] > cutoff
    uploads = long_uploads(ch["uploads"], None if young else cutoff)
    if not uploads:
        return None
    dates = [when for _, published in uploads if (when := utc(published))]
    if not (young or dates):
        return None  # an old channel's first video cannot be shown to be recent
    # ponytail: only long videos are read, so a Short never reaches the black list of TA or the white rank
    top = top_video([video_id for video_id, _ in uploads], ta, white)
    if top.get("ta"):
        return {"ta": True}
    return {"videos": len(uploads), "oldest": stamp(min(dates).astimezone(timezone.utc)) if dates else None,
            "top": top, "white": min(ch["white"], top["white"])}


def featured_channels(channel_id: str) -> list[str]:
    """The ids of the channels this channel features in its channel sections, in order, each once, never itself; an
    empty list when the channel is not found (404) or features nobody. One unit, and none of the search quota."""
    try:
        response = api("channelSections", part="contentDetails", channelId=channel_id)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return []
        raise
    ids: dict[str, None] = {}  # an ordered set
    for item in response.get("items", []):
        try:  # a section of playlists has no "channels"
            ids.update((str(cid), None) for cid in item["contentDetails"].get("channels") or [] if cid)
        except BAD_ITEM:
            continue  # a malformed item is skipped, never fatal
    ids.pop(channel_id, None)
    return list(ids)


def resolve_channels(entries) -> set[str]:
    """The ids of the channels on the black list of channels, from its raw entries (see channel_key; an entry that is
    none of its forms is skipped, load_lists has already named it). An id is taken as it is; each handle is looked up
    once, with channels.list (one unit). A handle that no channel has is a warning, and so is a network error (the
    entry is then skipped for this run; a refusal is already loud from api()). No entries, no call."""
    # ponytail: every handle is looked up on every run (1 unit and one PAUSE each); keep the ids in the lists cache if
    # the list ever grows to hundreds
    ids: set[str] = set()
    handles: dict[str, None] = {}  # an ordered set: each handle once
    for entry in entries:
        key = channel_key(entry)
        if key is not None and key.startswith("@"):
            handles[key] = None
        elif key is not None:
            ids.add(key)
    for handle in handles:
        try:
            items = api("channels", part="id", forHandle=handle).get("items") or []
        except NETWORK_ERRORS as err:
            log.warning("Канал из чёрного списка каналов не проверен: %s (%s); в этом запуске он не исключён",
                        handle, error_reason(err))
            continue
        try:
            ids.add(str(items[0]["id"]))
        except (IndexError, *BAD_ITEM):
            log.warning("Канал из чёрного списка каналов не найден: %s", handle)
    return ids


def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist: list[str], ta: dict, white: list,
          cutoff: datetime, run_at: str) -> int:
    """Walk outward from the found channels through the channels they feature, and save the new anomalies it meets:
    channels that pass check_channel (young, or old with a first long video under 90 days ago) and have a 20+ minute
    music upload, which the search phrases never turned up. Returns how many it saved.

    `seeds` are (channel id, url, white rank, young) of the channels the search stage ended with; `seen` holds every
    channel id already looked at and grows with every id the walk meets, so nothing is checked twice. The queue serves
    the white list first (the best rank), then young channels before old, then the shallow before the deep. A channel
    that passes channels.list is walked on from while CRAWL_DEPTH has steps left and YouTube does not rule out music for
    it; young or old, since an old channel may feature young ones, and an old channel that fails its check (it has no
    anomaly in it) is walked on from all the same. A hit of the black list of TA, a black-listed title of its top video,
    and a young channel without long videos stop both saving and walking. The row of every anomaly is committed at once,
    so whatever stops the walk, even a killed process, keeps what it found.

    The walk stops when the queue is empty, when the run has spent UNITS_PER_RUN units, on a refusal (a 429 or a quota
    error: api() has already made it loud), or after CRAWL_ERRORS_IN_A_ROW other errors in a row. One such error, a 403
    on a suspended channel, a private playlist, a 500 or a timeout, only costs the channel it hit: opening a channel
    (its sections and its kids' channels.list) and checking a kid (long uploads and top video) are separate steps, and
    a failed one is skipped and counted (a young kid is then dropped, an old one still walked on from). Any step that
    works breaks the streak.
    """
    # ponytail: only channels that pass big_channels (1000+ subscribers, visible count) are walked on from; the crawl
    # has no row in the funnel of "Фразы"
    terms = [term.casefold() for term in blacklist]
    queue: list[tuple] = []
    counter = itertools.count()  # ties go to the earlier one, and the ids are never compared
    for channel_id, url, rank, young in seeds:
        heapq.heappush(queue, (rank, not young, 0, next(counter), channel_id, url))
    opened = saved = skipped = streak = 0
    why = "в очереди ничего не осталось"

    def skip(err: Exception) -> None:
        """Count a failed step and go on; raise the error again when it is a refusal or the last one allowed."""
        nonlocal skipped, streak
        if is_refusal(err):
            raise err
        skipped += 1
        streak += 1
        if streak >= CRAWL_ERRORS_IN_A_ROW:
            raise err

    try:
        while queue:
            spent = sum(CALLS.values()) - CALLS["search"]
            if spent >= UNITS_PER_RUN:
                why = "исчерпан бюджет единиц (%d)" % UNITS_PER_RUN
                break
            _, _, depth, _, channel_id, url = heapq.heappop(queue)
            try:
                kids = [kid for kid in featured_channels(channel_id) if kid not in seen]
                seen.update(kids)  # also when the next call fails: a kid of a skipped node is not asked about again
                found = big_channels(kids, ta, white)[0]
            except NETWORK_ERRORS as err:
                skip(err)
                continue
            opened += 1
            streak = 0
            for ch in found:
                if any(term in ch["title"].casefold() for term in terms):
                    continue  # neither saved nor walked on from
                young = ch["created"] > cutoff
                rank = ch["white"]
                try:
                    result = check_channel(ch, cutoff, ta, white)
                except NETWORK_ERRORS as err:
                    skip(err)  # a young channel is neither saved nor walked on from, an old one is walked on anyway
                    if young:
                        continue
                    result = None
                else:
                    streak = 0
                if result is None:
                    if young:
                        continue  # no long videos: neither saved nor walked on from
                else:
                    top = result.get("top", {})
                    if result.get("ta") or any(term in top.get("title", "").casefold() for term in terms):
                        continue
                    rank = result["white"]
                    if "views" in top:  # a 20+ minute music upload: an anomaly
                        with con:
                            saved += con.execute(
                                "INSERT OR IGNORE INTO snapshots (run_at, channel_id, url, subs, first_video_at,"
                                " top_views, top_title, top_published_at, source, white, videos, oldest_at)"
                                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (run_at, ch["channel_id"], ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                 top["title"], top["published_at"], url, white_title(white, rank), result["videos"],
                                 result["oldest"])).rowcount
                if depth + 1 < CRAWL_DEPTH and ch["music"]:
                    heapq.heappush(queue, (rank, not young, depth + 1, next(counter), ch["channel_id"], ch["url"]))
            if opened % 50 == 0:
                log.info("Обход: открыто каналов %d, в очереди %d, аномалий %d, потрачено единиц %d",
                         opened, len(queue), saved, sum(CALLS.values()) - CALLS["search"])
    except NETWORK_ERRORS as err:  # only what skip() let through: a refusal (api() made it loud) or the last allowed
        why = error_reason(err) if is_refusal(err) else "%d ошибок подряд (%s)" % (streak, error_reason(err))
    log.info("Обход закончен: открыто каналов %d, аномалий %d, пропущено из-за ошибок %d, остановка: %s",
             opened, saved, skipped, why)
    return saved


ANOMALY_HEAD = ["Score", "*", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео", "Просмотры топ-видео",
                "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через"]
ANOMALY_WIDTHS = [9, 3, 45, 13, 14, 12, 20, 60, 15, 16, 45]


def anomaly_row(s: dict) -> list:
    """A sheet row. The "*" after the score: more subscribers than the top video has views (none known: no star)."""
    star = "*" if s["top_views"] is not None and s["top_views"] < s["subs"] else ""
    return [round(s["score"], 1), star, s["url"], s["subs"], s["age"], s["videos"], s["top_views"], s["top_title"],
            s["top_published_at"] and s["top_published_at"][:10], s["white"], s["source"] or FROM_SEARCH]


def write_table(folder: Path, push: bool = False, white_order=()) -> bool:
    """Rebuild the workbook from the database, and with `push` mirror it to the Google Sheet; False when Excel has the
    workbook open (the data is safe, the next run retries).

    The workbook is "Фразы", the four ANOMALY_TABS (each shows the newest run's channels that fit its rule), then one
    sheet per run, newest first, with all that run's rows and, in the column "Вкладки", the numbers of the tabs each row
    fits (none for a row of before v4). A sheet lists the channels of the white list first, in the order of
    `white_order` (the tag titles, the most important first; a channel whose tag is not there, or that has none, comes
    after them all), then by score. The age is the tab's: an old channel's counts from its first long video.
    """
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        con.row_factory = sqlite3.Row
        prepare(con)
        priority = {title: index for index, title in enumerate(white_order)}
        phrases = [[label(r["run_at"]), r["keyword"], r["found"], r["blacklisted"], r["ta"], r["live_or_bad"],
                    r["too_short"], r["qualified"], r["channels"], r["anomalies"], "да" if r["cut"] else ""]
                   for r in con.execute("SELECT * FROM funnel ORDER BY run_at DESC, keyword")]
        phrase_sheet = ("Фразы", [17, 25, 15, 25, 19, 21, 17, 10, 10, 10, 10],
                        [["Дата поиска", "Фраза", "Найдено видео", "Чёрный список ключевиков", "Чёрный список ЦА",
                          "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий", "Прервано"],
                         *phrases])
        tabs, runs = [], []
        names = set()
        for (run_at,) in con.execute("SELECT run_at FROM runs ORDER BY run_at DESC").fetchall():
            name = label(run_at)
            if name in names:
                continue  # two runs in one minute: the newer one has the sheet
            if len(names) == MAX_RUN_SHEETS:
                break
            names.add(name)
            run_time = datetime.fromisoformat(run_at)
            snapshots = [dict(r) for r in con.execute("SELECT * FROM snapshots WHERE run_at = ?", (run_at,))]
            for s in snapshots:
                created = datetime.fromisoformat(s["first_video_at"])
                since = (s["oldest_at"] if is_old(created, run_time) else None) or s["first_video_at"]
                s["age"] = age_days(datetime.fromisoformat(since), run_time)
                s["score"] = score(s["subs"], s["age"], s["videos"])
                s["tabs"] = tabs_of(created, s["videos"], run_time)
            snapshots.sort(key=lambda s: (priority.get(s["white"], len(priority)), -s["score"], -s["subs"]))
            if not runs:  # the newest run: its four tabs
                tabs = [(tab_name, ANOMALY_WIDTHS,
                         [ANOMALY_HEAD, *(anomaly_row(s) for s in snapshots if n in s["tabs"])])
                        for n, (_, tab_name, _, _) in enumerate(ANOMALY_TABS)]
            runs.append((name, [*ANOMALY_WIDTHS, 10],
                         [[*ANOMALY_HEAD, "Вкладки"],
                          *([*anomaly_row(s), ", ".join(str(n + 1) for n in s["tabs"])] for s in snapshots)]))
    sheets = [phrase_sheet, *tabs, *runs]
    saved = True
    try:
        write_xlsx(folder / TABLE, sheets, 1 if names else 0)
    except PermissionError:
        log.warning("Закройте %s в Excel: таблица открыта и не обновилась; "
                    "данные сохранены, следующий запуск её перепишет", TABLE)
        saved = False
    if push:
        push_sheets(sheets)  # the open workbook does not matter to it
    return saved


def tab_counts(con: sqlite3.Connection, run_at: str) -> list[int]:
    """How many snapshots of the run each of the ANOMALY_TABS holds."""
    run_time = datetime.fromisoformat(run_at)
    counts = [0] * len(ANOMALY_TABS)
    rows = con.execute("SELECT first_video_at, videos FROM snapshots WHERE run_at = ?", (run_at,))
    for first_video_at, videos in rows:
        for n in tabs_of(datetime.fromisoformat(first_video_at), videos, run_time):
            counts[n] += 1
    return counts


# the channels an earlier run stored that are checked again: young ones, and old ones whose first long video is recent
RECHECK = "first_video_at > :cutoff OR oldest_at > :cutoff"


def known_channel_stored(folder: Path, cutoff: datetime) -> bool:
    """True when the database already holds a snapshot of a channel to check again (see RECHECK)."""
    if not (folder / "finder.db").exists():
        return False
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        prepare(con)
        row = con.execute("SELECT 1 FROM snapshots WHERE %s LIMIT 1" % RECHECK, {"cutoff": stamp(cutoff)}).fetchone()
        return row is not None


def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime, ta: dict | None = None,
        white: list = (), banned: list[str] = ()) -> dict:
    """One run. `banned` are the raw entries of the black list of channels (see resolve_channels)."""
    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    white_order = [title for title, _ in white]  # the white list as titles, the most important first, for the tables

    terms = [term.casefold() for term in blacklist]
    ta = NO_TA if ta is None else ta
    words = ta["words"]  # country and language lines do not apply to a search phrase
    searched = [k for k in keywords if not any(term in k.casefold() for term in terms)
                and not (words is not None and words.search(k))]  # a copy, shuffled below
    skipped_keywords = len(keywords) - len(searched)
    empty = {"keywords": 0, "skipped_keywords": skipped_keywords, "videos": 0, "qualified": 0, "channels": 0,
             "anomalies": 0, "new": 0, "crawled": 0, "quota_hit": False, "stale": False, "table": False,
             "recent": False, "tabs": [0] * len(ANOMALY_TABS), "banned": 0}
    if not searched:
        log.error("Исправьте keywords.txt, blacklist.txt или tags_ta.txt: все фразы (%d) попали в чёрные списки",
                  skipped_keywords)
        return empty
    if (folder / "finder.db").exists():
        with closing(sqlite3.connect(folder / "finder.db")) as con:
            prepare(con)
            last = con.execute("SELECT max(run_at) FROM runs WHERE complete = 1").fetchone()[0]
        if last and now - datetime.fromisoformat(last) < timedelta(hours=RUN_EVERY_HOURS):
            log.info("Ничего делать не нужно: полный поиск уже был %.1f ч назад, "
                     "следующий не раньше чем через %d ч после него",
                     (now - datetime.fromisoformat(last)).total_seconds() / 3600, RUN_EVERY_HOURS)
            return {**empty, "recent": True, "table": write_table(folder, white_order=white_order)}
    random.shuffle(searched)
    found_by = {}  # keyword -> its video ids (a dict is an ordered set)
    video_ids = {}  # all of them, once each
    cut = set()  # keywords an error stopped after they had found something
    complete = True  # no search error and no stopped channel check: only then does it count for the 20-hour pause
    quota_hit = False
    stale = False  # only a run whose search found nothing for want of quota can be stale
    try:
        for day in range(SEARCH_DAYS):
            before, after = (now - timedelta(hours=SEARCH_WINDOW_HOURS * d) for d in (day, day + 1))
            for index, keyword in enumerate(searched, 1):
                ids = found_by.setdefault(keyword, {})  # registered before its first page is read
                for video_id in search_video_ids(keyword, after.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                 before.strftime("%Y-%m-%dT%H:%M:%SZ")):  # one by one: a failure
                    ids[video_id] = None                                                  # keeps the rest
                    video_ids[video_id] = None
    except NETWORK_ERRORS as err:
        complete = False
        reason = error_reason(err)
        # a spent search bucket answers 429 rateLimitExceeded (limit defaultSearchListPerDayPerProject), not 403
        quota_hit = "quota" in reason.lower() or (isinstance(err, urllib.error.HTTPError) and err.code == 429)
        if found_by[keyword]:
            cut.add(keyword)
        else:
            del found_by[keyword]  # it found nothing before it failed: no row for it
        if not video_ids:
            if not quota_hit:
                raise  # nothing collected and not a spent quota: a bad key or config stays loud
            if not (CRAWL_DEPTH > 0 and known_channel_stored(folder, cutoff)):
                # the bucket may reset late (scheduled re-runs follow): a quiet no-op, the database stays untouched
                log.info("Ничего делать не нужно: квота поиска на сегодня уже израсходована (%s), новых данных нет",
                         reason)
                return {**empty, "quota_hit": True, "stale": hours_since_ok(folder, now) > STALE_HOURS,
                        "table": (write_table(folder, white_order=white_order)
                                  if (folder / "finder.db").exists() else False)}
            # the crawl needs no search quota: the known young channels are checked again and the walk starts from them
            log.warning("Поиск ничего не дал: квота поиска израсходована (%s); "
                        "проверяю известные каналы и обхожу рекомендованные", reason)
            stale = hours_since_ok(folder, now) > STALE_HOURS  # no search worked: the alarm counts from the last one
        else:
            log.warning("Ничего делать не нужно: поиск остановлен на фразе %d из %d (%s), "
                        "продолжаю с найденным: видео %d", index, len(searched), reason, len(video_ids))

    banned_ids = resolve_channels(banned)  # after the search stage: its quiet no-op paths spend nothing
    videos = classify_videos(list(video_ids), blacklist, ta)
    for v in videos.values():  # a video of a banned channel is black-listed, whatever else it is: never qualified
        if v["channel_id"] in banned_ids:
            v["bucket"] = "blacklisted"
    qualified = {vid: v for vid, v in videos.items() if v["bucket"] == "qualified"}
    found_channels = list(dict.fromkeys(v["channel_id"] for v in qualified.values()))  # in found order
    ta_seen = {v["channel_id"] for v in videos.values() if v["bucket"] == "ta"}  # any hit removes its channel too
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        prepare(con)
        # every channel an earlier run stored and that is still young (or old with a recent first long video) is checked
        # again: each run is a full snapshot, and the channel keeps the source of its latest one (a NULL is a row of
        # before the crawl: the search)
        known = {cid: source or FROM_SEARCH for cid, source in con.execute(
            "SELECT channel_id, source FROM snapshots WHERE %s ORDER BY run_at" % RECHECK, {"cutoff": stamp(cutoff)})}
        big, ta_channels = big_channels([c for c in dict.fromkeys([*found_channels, *known])
                                         if c not in ta_seen and c not in banned_ids], ta, white)
        ta_channels |= ta_seen
        snapshots = []
        ranks = {}  # channel id -> its white rank (channel and long uploads), for the channels that were checked
        for index, ch in enumerate(big, 1):
            try:
                result = check_channel(ch, cutoff, ta, white)
            except NETWORK_ERRORS as err:  # keep what is confirmed; a persistent outage means hundreds of slow failures
                log.warning("Ничего делать не нужно: проверка каналов остановлена на %d из %d (%s), "
                            "проверенные сохранены", index, len(big), error_reason(err))
                complete = False
                break
            if result is None:
                continue  # no long videos, too many of them, or an old channel whose first one is not recent
            cid = ch["channel_id"]
            if result.get("ta"):  # one of its long uploads hits the black list of TA
                ta_channels.add(cid)
                continue
            top = result["top"]
            ranks[cid] = result["white"]
            if "views" in top and not any(term in top["title"].casefold() for term in terms):  # a 20+ min music video
                source = FROM_SEARCH if cid in found_channels else known.get(cid, FROM_SEARCH)
                snapshots.append((stamp(now), cid, ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                  top["title"], top["published_at"], source, white_title(white, result["white"]),
                                  result["videos"], result["oldest"]))

        for v in qualified.values():  # a video of a channel the black list flagged is "ta" too: the funnel adds up
            if v["channel_id"] in ta_channels:
                v["bucket"] = "ta"
        qualified = {vid: v for vid, v in qualified.items() if v["bucket"] == "qualified"}
        big_ids = {c["channel_id"] for c in big} - ta_channels
        anomaly_ids = {s[1] for s in snapshots}
        funnel = []  # one row per keyword; a video found by two keywords counts for both
        for keyword, ids in found_by.items():
            got = [videos.get(i, {"bucket": "live_or_bad"}) for i in ids]  # an id the API did not return counts as bad
            buckets = [v["bucket"] for v in got]
            channels = {v["channel_id"] for v in got if v["bucket"] == "qualified"} & big_ids
            funnel.append((stamp(now), keyword, len(ids), buckets.count("blacklisted"), buckets.count("ta"),
                           buckets.count("live_or_bad"), buckets.count("too_short"), buckets.count("qualified"),
                           len(channels), len(channels & anomaly_ids), 1 if keyword in cut else 0))
        with con:  # one transaction: a run is all there or not at all
            # the columns are named, so the column order of an older table cannot misplace a value
            con.execute("INSERT INTO runs (run_at, complete) VALUES (?, ?)", (stamp(now), 1 if complete else 0))
            con.executemany("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title,"
                            " top_published_at, source, white, videos, oldest_at)"
                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", snapshots)
            con.executemany("INSERT INTO funnel (run_at, keyword, found, blacklisted, ta, live_or_bad, too_short,"
                            " qualified, channels, anomalies, cut) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", funnel)

        if video_ids or not quota_hit:  # a successful run: the data is saved (not one that only re-checked and crawled)
            (folder / "last_ok.txt").write_text(stamp(now), encoding="utf-8")
        crawled = 0
        # the crawl starts from every candidate the black list of TA did not flag; a channel's rank on the white list
        # is the better of its own and its long uploads' (its uploads only if they were read: it fitted)
        seeds = [(ch["channel_id"], ch["url"], ranks.get(ch["channel_id"], ch["white"]), ch["created"] > cutoff)
                 for ch in big if ch["channel_id"] not in ta_channels]
        if CRAWL_DEPTH > 0 and seeds:
            write_table(folder, push=True, white_order=white_order)  # the search results are readable during the crawl
            seen = {v["channel_id"] for v in videos.values()} | set(known) | ta_channels | banned_ids  # never walked
            crawled = crawl(con, seeds, seen, blacklist, ta, white, cutoff, stamp(now))
        tabs = tab_counts(con, stamp(now))
    return {"keywords": len(found_by), "skipped_keywords": skipped_keywords, "videos": len(video_ids),
            "qualified": len(qualified), "channels": len(big_ids), "anomalies": len(snapshots),
            "new": sum(s[1] not in known for s in snapshots), "crawled": crawled, "quota_hit": quota_hit,
            "stale": stale, "table": write_table(folder, push=True, white_order=white_order), "recent": False,
            "tabs": tabs, "banned": len(banned_ids)}


def log_spend() -> None:
    log.info("Расход этого запуска: поисковых запросов %d (лимит 100 в сутки на весь проект), "
             "остальных запросов %d (лимит 10000 единиц в сутки)", CALLS["search"],
             sum(CALLS.values()) - CALLS["search"])
    if LONG_PLAYLISTS:
        log.info("Плейлисты длинных видео (UULF): прочитано %d, не найдено %d",
                 LONG_PLAYLISTS["read"], LONG_PLAYLISTS["missing"])
    if not LONG_PLAYLISTS["read"] and LONG_PLAYLISTS["missing"] >= 5:  # YouTube may have dropped these playlists
        log.error("YouTube, похоже, убрал плейлисты длинных видео (UULF): не прочитан ни один, не найдено %d. "
                  "Все каналы теперь выглядят как «без длинных видео»: проверьте long_uploads() в finder.py",
                  LONG_PLAYLISTS["missing"])
    if REFUSALS:  # said once when it happened; said again here, where the owner reads last
        log.error("Были отказы API за этот запуск (%d): %s", len(REFUSALS), "; ".join(REFUSALS))


def main() -> None:
    global API_KEY, SHEETS_URL, SHEETS_TOKEN
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(BASE / "finder.log", encoding="utf-8"), logging.StreamHandler()])
    try:
        for line in read_lines(BASE / ".env"):
            name, _, value = line.partition("=")
            value = value.strip(" '\"")
            if name.strip() == "YT_API_KEY":
                API_KEY = value
            elif name.strip() == "SHEETS_WEBHOOK_URL":
                SHEETS_URL = value
            elif name.strip() == "SHEETS_WEBHOOK_TOKEN":
                SHEETS_TOKEN = value
        if not API_KEY:
            log.error("Впишите ключ в %s строкой YT_API_KEY=...: ключа нет", BASE / ".env")
            sys.exit(1)
        lists = load_lists(BASE)
        keywords = lists["keywords"]
        if not keywords:
            log.error("Впишите фразы в %s, по одной в строке: файл пуст", BASE / "keywords.txt")
            sys.exit(1)
        blacklist = lists["blacklist"]
        ta = parse_ta(lists["ta"])
        white = [(title, parse_ta(rules)) for title, rules in lists["white"]]
        stats = run(keywords, blacklist, BASE, datetime.now(timezone.utc), ta, white=white, banned=lists["channels"])
        if stats["keywords"] > 0 or stats["crawled"] > 0:  # a run that only crawled has a summary too
            log.info("%s: аномалий %d (новых %d), обход добавил %d; каналов %d, видео %d, подошло %d, фраз %d%s; "
                     "на вкладках 1/2/3/4: %s",
                     "Откройте " + TABLE if stats["table"] else "Закройте " + TABLE + " в Excel", stats["anomalies"],
                     stats["new"], stats["crawled"], stats["channels"], stats["videos"], stats["qualified"],
                     stats["keywords"],
                     ", каналов из чёрного списка %d" % stats["banned"] if stats["banned"] else "",  # only if any
                     "/".join(map(str, stats["tabs"])))
        log_spend()  # after the summary: the owner reads the last lines, and the refusals are repeated here
        if stats["keywords"] == 0 and not stats["quota_hit"] and not stats["recent"]:
            sys.exit(1)  # every phrase is blacklisted (run() logged it); a spent quota or a recent run is no failure
        if stats["stale"]:
            log.error("Проверьте интернет, ключ API и finder.log: "
                      "успешного запуска не было больше %d часов", STALE_HOURS)
            sys.exit(1)
    except Exception as err:
        log_spend()  # a run that failed has spent quota too
        # the traceback only shows "HTTP Error 403: Forbidden"; error_reason() has the API's reason
        log.exception("Посмотрите причину ниже: запуск не удался (%s)", error_reason(err))
        sys.exit(1)


if __name__ == "__main__":
    main()
