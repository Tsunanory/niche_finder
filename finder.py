"""Daily YouTube anomaly finder: music channels created under 90 days ago that already post videos of 20 minutes or
longer, ranked by subscribers per day of the channel's life.

- Inputs: the API key in `.env` next to this script, as a line `YT_API_KEY=...`; search phrases in `keywords.txt`
  (one per line, `#` starts a comment); optional `blacklist.txt` (same format): a phrase containing one of its terms
  is not searched, a video whose title or channel name contains one is dropped and only counted.
- Pace: PAUSE (3 seconds) before every API call, searches included (the owner's pace). The one place every call goes
  through is `api()`.
- Search: every phrase in 24-hour windows going back day by day (up to 90 days), newest first, until the 100 daily
  searches of the project are spent.
- Crawl: after the search, the "featured channels" graph (channelSections.list, one unit per channel, no search quota)
  is walked outward from the channels the search found, CRAWL_DEPTH steps far and while the run has spent fewer than
  UNITS_PER_RUN non-search units. Young channels it meets that already post a 20+ minute music video are saved as
  anomalies too, with the channel that features them as their source ("Найден через"); old channels are only walked
  on from. The white list of TA decides the order of the walk: its channels are opened first. A channel that fails
  with an error is skipped and counted; only a refusal (below) or 5 errors in a row stop the walk.
  When the day's search quota is already spent and the database holds a young channel, the run does not stop: it
  checks the known young channels again and crawls from them.
- Loud refusals: a 429 or a quota error from the API is logged as an ERROR at once, naming the limit that refused
  (per minute: raise PAUSE; per day: the day's quota is spent), and repeated at the very end of the run.
- Black list of TA (countries, languages and words of India, Pakistan, Indonesia, the Philippines and Nigeria): a
  phrase containing one of its words is not searched, a video or channel it matches is dropped and counted in the
  column "Чёрный список ЦА"; a channel any of whose uploads matches it is dropped too.
- White list of TA (the USA first, then Germany, France): it removes nothing, it ranks. A channel's rank is the first
  tag, in the order of the list, that its title, description, language or profile country, or one of its uploads,
  matches; the crawl opens the best ranks first, and a run sheet lists them first, with the tag in the column
  "Белый список ЦА".
- Lists in a shared Google Sheet: with the lines `SHEETS_WEBHOOK_URL=...` and `SHEETS_WEBHOOK_TOKEN=...` in `.env`
  (see `sheets_webhook.gs`) every run mirrors its workbook there (tab "Аномалии" = the newest run, then "Списки" and
  "Фразы"; the older runs stay in the workbook only; the table is pushed once after the search and again after the
  crawl) and reads the phrases, their black list and the tags of the black and the white list of TA from the tab
  "Списки" (the files are then only the fallback). A tag such as "Индия" is a human word; what it stands for
  (countries, languages, words; format in the file) is in `tags_ta.txt` and `tags_white.txt` and is unrolled behind
  the scenes into rules. The order of the white column is the priority.
- Outputs: `аномалии.xlsx` (sheet "Фразы" with the per-phrase funnel, then one sheet per run, newest first, each
  channel with its subscribers, age, score, most-viewed 20+ minute music video as of that run, white-list tag and
  source), `finder.db` (every run's snapshots), `finder.log` (with the API calls each run spent), `last_ok.txt`
  (the last successful run, for the 30-hour alarm).
- A complete run (no search or channel-check error) is done at most once per 20 hours; an incomplete one does not
  count, so the next scheduled try carries on. The crawl comes after the run is saved and does not change that.
- The last lines of a run are its summary, the API calls it spent and, if there were any, the refusals again.
- It calls no LLM, only the YouTube Data API.
"""
import heapq
import http.client
import itertools
import json
import logging
import os
import random
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections import Counter
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

BASE = Path(__file__).resolve().parent
MIN_SUBS = 1000
MAX_VIDEOS = 200  # a channel with this many videos or more does not fit
MAX_AGE_DAYS = 90
MIN_DURATION = 1200  # 20 minutes; there is no upper limit
SEARCH_WINDOW_HOURS = 24
SEARCH_DAYS = MAX_AGE_DAYS  # 24-hour windows, newest first, every phrase in each, until the 100 daily searches end
# ponytail: each day re-searches the days swept the day before; remember swept days if the overlap wastes the bucket
MUSIC_CATEGORY = "10"
MAX_SEARCH_PAGES = 5
PAUSE = 3  # seconds before every API call, searches included (the owner's pace)
MAX_PLAYLIST_PAGES = 200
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
ANOMALIES_TAB = "Аномалии"  # the Sheet's first tab: the channels of the newest run
LISTS_TAB = "Списки"  # the tab people edit: columns A to D, the phrases, their black list, the lists of TA
LIST_KEYS = ("keywords", "blacklist", "ta", "white")  # in the column order; "ta" and "white" hold tag names, not rules
TAGS_FILE = "tags_ta.txt"  # what each tag of the black list of TA stands for: its countries, languages and words
WHITE_TAGS_FILE = "tags_white.txt"  # the same for the white list of TA, whose tags are in priority order
LISTS_CACHE = "lists_cache.json"  # the lists of the last good read of the tab, for when it cannot be read
CALLS = Counter()  # API answers that came back whole, by endpoint; per process, so one scheduled run is one count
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
  first_video_at TEXT NOT NULL,  -- the age counts from it: the channel's creation (oldest upload until 2026-10-08)
  top_views INTEGER,
  top_title TEXT,
  top_published_at TEXT,
  source TEXT,  -- FROM_SEARCH, or the url of the channel that features this one; NULL in rows of before the crawl
  white TEXT,  -- the title of the white-list tag it matched, or NULL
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
"""


def prepare(con: sqlite3.Connection) -> None:
    """Create the tables, and give a snapshots table of an older layout the columns it lacks, keeping its rows."""
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(snapshots)")}
    for column in ("source", "white"):
        if column not in have:
            con.execute("ALTER TABLE snapshots ADD COLUMN %s TEXT" % column)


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
                               for r, row in enumerate(rows, 1))  # ponytail: columns A-Z only, the tables use 11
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

    The tabs go: the newest run (a visitor opens the first tab and wants the channels), "Списки" (people edit it, so
    the script only sets its place), "Фразы", the older runs. The script replaces "Фразы" every time and writes a run
    sheet only when it is missing or incomplete, so a push that failed, or that ran twice, is repaired by the next one.
    """
    if not (SHEETS_URL and SHEETS_TOKEN):
        return

    def tab(sheet, mode):
        name, widths, rows = sheet
        return {"name": name, "mode": mode, "widths": widths, "rows": [[sheets_cell(v) for v in row] for row in rows]}

    phrases, *runs = sheets  # the older runs stay in the workbook only
    tabs = [*(tab((ANOMALIES_TAB, *r[1:]), "replace") for r in runs[:1]), {"name": LISTS_TAB, "mode": "keep"},
            tab(phrases, "replace")]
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
            "ta": [title for title, _ in library.values()], "white": [title for title, _ in white_library.values()]}


def cached_lists(folder: Path) -> dict[str, list[str]] | None:
    """The lists of the last good read of the tab. A cache from before the white list has no "white" (nor does this)."""
    try:
        data = json.loads((folder / LISTS_CACHE).read_text(encoding="utf-8"))
        return {key: clean_cells(data[key]) for key in LIST_KEYS if key != "white" or "white" in data}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def pull_lists(seed: dict[str, list[str]], titles: list[str], white_titles: list[str]) -> dict[str, list[str]] | None:
    """The four lists as the "Списки" tab has them now, or None. A missing tab is created from `seed`; the script
    offers `titles` as the tags to pick in the column of the black list of TA and `white_titles` in that of the white
    list, and flags any other tag. A list the script's answer lacks (a deployment from before the white list answers
    only three columns) keeps its value in `seed` instead of becoming empty."""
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


def load_lists(folder: Path) -> dict:
    """The lists a run uses: the phrases, their black list, the rule lines behind the tags of the black list of TA, and
    the white list of TA as (title, rule lines) in priority order.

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
    return {"keywords": lists["keywords"], "blacklist": lists["blacklist"], "ta": rules, "white": white}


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


def search_video_ids(keyword: str, published_after: str, published_before: str) -> Iterator[str]:
    params = {"part": "id", "type": "video", "videoDuration": "long", "order": "relevance",
              "maxResults": 50, "publishedAfter": published_after, "publishedBefore": published_before, "q": keyword,
              "videoCategoryId": MUSIC_CATEGORY, "regionCode": "US", "relevanceLanguage": "en"}
    for _ in range(MAX_SEARCH_PAGES):
        response = api("search", **params)
        for item in response.get("items", []):
            try:
                video_id = item["id"]["videoId"]
            except BAD_ITEM:
                continue  # not a video, or malformed: nothing to collect
            yield video_id
        if not response.get("nextPageToken"):
            return
        params["pageToken"] = response["nextPageToken"]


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
        response = api("videos", part="contentDetails,snippet", id=",".join(video_ids[i:i + 50]))
        for v in response.get("items", []):
            vid = "?"
            try:  # real items sometimes lack fields (a duration, say): such an item is skipped and logged below
                vid = str(v["id"])
                snippet = v["snippet"]
                channel_id, title = snippet["channelId"], snippet["title"]
                channel_title = snippet.get("channelTitle", "")
                text = (title + " " + channel_title).casefold()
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
                found[vid] = {"channel_id": channel_id, "title": title, "duration": duration, "bucket": bucket}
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
                if not stats.get("hiddenSubscriberCount", False) and subs >= MIN_SUBS and video_count < MAX_VIDEOS:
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


def channel_uploads(uploads_id: str) -> list[str] | None:
    """The ids of the channel's uploads, or None: no playlist, no uploads, or too many of them."""
    params = {"part": "contentDetails", "playlistId": uploads_id, "maxResults": 50}
    video_ids = []
    for _ in range(MAX_PLAYLIST_PAGES):
        try:
            response = api("playlistItems", **params)
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            raise
        for item in response.get("items", []):
            try:
                video_ids.append(str(item["contentDetails"]["videoId"]))
            except BAD_ITEM:
                pass  # a malformed item is ignored
        if not response.get("nextPageToken"):
            return video_ids or None
        params["pageToken"] = response["nextPageToken"]
    return None  # page cap hit with pages left: far too many uploads for a young channel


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


def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist: list[str], ta: dict, white: list,
          cutoff: datetime, run_at: str) -> int:
    """Walk outward from the found channels through the channels they feature, and save the new anomalies it meets:
    young channels with a 20+ minute music upload, which the search phrases never turned up. Returns how many it saved.

    `seeds` are (channel id, url, white rank, young) of the channels the search stage ended with; `seen` holds every
    channel id already looked at and grows with every id the walk meets, so nothing is checked twice. The queue serves
    the white list first (the best rank), then young channels before old, then the shallow before the deep. A channel
    that passes channels.list is walked on from while CRAWL_DEPTH has steps left and YouTube does not rule out music for
    it; young or old, since an old channel may feature young ones. The row of every anomaly is committed at once, so
    whatever stops the walk, even a killed process, keeps what it found.

    The walk stops when the queue is empty, when the run has spent UNITS_PER_RUN units, on a refusal (a 429 or a quota
    error: api() has already made it loud), or after CRAWL_ERRORS_IN_A_ROW other errors in a row. One such error, a 403
    on a suspended channel, a private playlist, a 500 or a timeout, only costs the channel it hit: opening a channel
    (its sections and its kids' channels.list) and checking a young kid (uploads and top video) are separate steps, and
    a failed one is skipped and counted. Any step that works breaks the streak.
    """
    # ponytail: only channels that pass big_channels (1000+ subscribers, under 200 videos, visible count) are walked
    # on from; the crawl has no row in the funnel of "Фразы"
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
                if young:
                    try:
                        uploads = channel_uploads(ch["uploads"])
                        top = top_video(uploads, ta, white) if uploads else None
                    except NETWORK_ERRORS as err:
                        skip(err)  # neither saved nor walked on from
                        continue
                    streak = 0
                    if not top or top.get("ta") or any(term in top.get("title", "").casefold() for term in terms):
                        continue
                    rank = min(rank, top["white"])
                    if "views" in top:  # a 20+ minute music upload: an anomaly
                        with con:
                            saved += con.execute(
                                "INSERT OR IGNORE INTO snapshots (run_at, channel_id, url, subs, first_video_at,"
                                " top_views, top_title, top_published_at, source, white)"
                                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (run_at, ch["channel_id"], ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                 top["title"], top["published_at"], url, white_title(white, rank))).rowcount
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


def write_table(folder: Path, push: bool = False, white_order=()) -> bool:
    """Rebuild the workbook from the database, and with `push` mirror it to the Google Sheet; False when Excel has the
    workbook open (the data is safe, the next run retries).

    A run sheet lists the channels of the white list first, in the order of `white_order` (the tag titles, the most
    important first; a channel whose tag is not there, or that has none, comes after them all), then by score.
    """
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        con.row_factory = sqlite3.Row
        prepare(con)
        priority = {title: index for index, title in enumerate(white_order)}
        phrases = [[label(r["run_at"]), r["keyword"], r["found"], r["blacklisted"], r["ta"], r["live_or_bad"],
                    r["too_short"], r["qualified"], r["channels"], r["anomalies"], "да" if r["cut"] else ""]
                   for r in con.execute("SELECT * FROM funnel ORDER BY run_at DESC, keyword")]
        sheets = [("Фразы", [17, 25, 15, 25, 19, 21, 17, 10, 10, 10, 10],
                   [["Дата поиска", "Фраза", "Найдено видео", "Чёрный список ключевиков", "Чёрный список ЦА",
                     "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий", "Прервано"],
                    *phrases])]
        names = set()
        for (run_at,) in con.execute("SELECT run_at FROM runs ORDER BY run_at DESC").fetchall():
            name = label(run_at)
            if name in names:
                continue  # two runs in one minute: the newer one has the sheet
            if len(names) == MAX_RUN_SHEETS:
                break
            names.add(name)
            snapshots = [dict(r) for r in con.execute("SELECT * FROM snapshots WHERE run_at = ?", (run_at,))]
            for s in snapshots:
                s["age"] = age_days(datetime.fromisoformat(s["first_video_at"]), datetime.fromisoformat(run_at))
                s["score"] = s["subs"] / s["age"]
            snapshots.sort(key=lambda s: (priority.get(s["white"], len(priority)), -s["score"], -s["subs"]))
            sheets.append((name, [9, 45, 13, 14, 20, 60, 15, 16, 45],
                           [["Score", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Просмотры топ-видео",
                             "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через"],
                            *([round(s["score"], 1), s["url"], s["subs"], s["age"], s["top_views"], s["top_title"],
                               s["top_published_at"] and s["top_published_at"][:10], s["white"],
                               s["source"] or FROM_SEARCH] for s in snapshots)]))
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


def young_channel_stored(folder: Path, cutoff: datetime) -> bool:
    """True when the database already holds a snapshot of a channel created after `cutoff`: one to check again."""
    if not (folder / "finder.db").exists():
        return False
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        prepare(con)
        row = con.execute("SELECT 1 FROM snapshots WHERE first_video_at > ? LIMIT 1", (stamp(cutoff),)).fetchone()
        return row is not None


def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime, ta: dict | None = None,
        white: list = ()) -> dict:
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
             "recent": False}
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
            if not (CRAWL_DEPTH > 0 and young_channel_stored(folder, cutoff)):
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

    videos = classify_videos(list(video_ids), blacklist, ta)
    qualified = {vid: v for vid, v in videos.items() if v["bucket"] == "qualified"}
    found_channels = list(dict.fromkeys(v["channel_id"] for v in qualified.values()))  # in found order
    ta_seen = {v["channel_id"] for v in videos.values() if v["bucket"] == "ta"}  # any hit removes its channel too
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        prepare(con)
        # every channel an earlier run stored and that is still young is checked again: each run is a full snapshot,
        # and the channel keeps the source of its latest one (a NULL is a row of before the crawl: the search)
        known = {cid: source or FROM_SEARCH for cid, source in con.execute(
            "SELECT channel_id, source FROM snapshots WHERE first_video_at > ? ORDER BY run_at", (stamp(cutoff),))}
        big, ta_channels = big_channels([c for c in dict.fromkeys([*found_channels, *known]) if c not in ta_seen],
                                        ta, white)
        ta_channels |= ta_seen
        snapshots = []
        tops = {}  # channel id -> the white rank its uploads gave, for the channels whose uploads were read
        for index, ch in enumerate(big, 1):
            if ch["created"] <= cutoff:
                continue  # created 90 or more days ago: not an anomaly
            try:
                uploads = channel_uploads(ch["uploads"])
                top = top_video(uploads, ta, white) if uploads else None
            except NETWORK_ERRORS as err:  # keep what is confirmed; a persistent outage means hundreds of slow failures
                log.warning("Ничего делать не нужно: проверка каналов остановлена на %d из %d (%s), "
                            "проверенные сохранены", index, len(big), error_reason(err))
                complete = False
                break
            if top and top.get("ta"):  # one of its uploads hits the black list of TA
                ta_channels.add(ch["channel_id"])
            elif uploads:
                cid = ch["channel_id"]
                tops[cid] = top["white"]
                source = FROM_SEARCH if cid in found_channels else known.get(cid, FROM_SEARCH)
                snapshots.append((stamp(now), cid, ch["url"], ch["subs"], stamp(ch["created"]), top.get("views"),
                                  top.get("title"), top.get("published_at"), source,
                                  white_title(white, min(ch["white"], top["white"]))))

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
                            " top_published_at, source, white) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", snapshots)
            con.executemany("INSERT INTO funnel (run_at, keyword, found, blacklisted, ta, live_or_bad, too_short,"
                            " qualified, channels, anomalies, cut) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", funnel)

        if video_ids or not quota_hit:  # a successful run: the data is saved (not one that only re-checked and crawled)
            (folder / "last_ok.txt").write_text(stamp(now), encoding="utf-8")
        crawled = 0
        # the crawl starts from every candidate the black list of TA did not flag; a channel's rank on the white list
        # is the better of its own and its uploads' (its uploads only if they were read: it is young)
        seeds = [(ch["channel_id"], ch["url"], min(ch["white"], tops.get(ch["channel_id"], ch["white"])),
                  ch["created"] > cutoff) for ch in big if ch["channel_id"] not in ta_channels]
        if CRAWL_DEPTH > 0 and seeds:
            write_table(folder, push=True, white_order=white_order)  # the search results are readable during the crawl
            seen = {v["channel_id"] for v in videos.values()} | set(known) | ta_channels
            crawled = crawl(con, seeds, seen, blacklist, ta, white, cutoff, stamp(now))
    return {"keywords": len(found_by), "skipped_keywords": skipped_keywords, "videos": len(video_ids),
            "qualified": len(qualified), "channels": len(big_ids), "anomalies": len(snapshots),
            "new": sum(s[1] not in known for s in snapshots), "crawled": crawled, "quota_hit": quota_hit,
            "stale": stale, "table": write_table(folder, push=True, white_order=white_order), "recent": False}


def log_spend() -> None:
    log.info("Расход этого запуска: поисковых запросов %d (лимит 100 в сутки на весь проект), "
             "остальных запросов %d (лимит 10000 единиц в сутки)", CALLS["search"],
             sum(CALLS.values()) - CALLS["search"])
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
        stats = run(keywords, blacklist, BASE, datetime.now(timezone.utc), ta, white=white)
        if stats["keywords"] > 0 or stats["crawled"] > 0:  # a run that only crawled has a summary too
            log.info("%s: аномалий %d (новых %d), обход добавил %d; каналов %d, видео %d, подошло %d, фраз %d",
                     "Откройте " + TABLE if stats["table"] else "Закройте " + TABLE + " в Excel", stats["anomalies"],
                     stats["new"], stats["crawled"], stats["channels"], stats["videos"], stats["qualified"],
                     stats["keywords"])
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
