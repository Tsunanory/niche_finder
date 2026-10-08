"""Daily YouTube anomaly finder: music channels created under 90 days ago that already post videos of 20 minutes or
longer, ranked by subscribers per day of the channel's life.

- Inputs: the API key in `.env` next to this script, as a line `YT_API_KEY=...`; search phrases in `keywords.txt`
  (one per line, `#` starts a comment); optional `blacklist.txt` (same format): a phrase containing one of its terms
  is not searched, a video whose title or channel name contains one is dropped and only counted.
- Search: every phrase in 24-hour windows going back day by day (up to 90 days), newest first, until the 100 daily
  searches of the project are spent, one search per 30 seconds (a burst gets HTTP 429), so a full run takes ~1 hour.
- Black list of TA (countries, languages and words of India, Pakistan, Indonesia, the Philippines and Nigeria): a
  phrase containing one of its words is not searched, a video or channel it matches is dropped and counted in the
  column "Чёрный список ЦА"; a channel any of whose uploads matches it is dropped too.
- Lists in a shared Google Sheet: with the lines `SHEETS_WEBHOOK_URL=...` and `SHEETS_WEBHOOK_TOKEN=...` in `.env`
  (see `sheets_webhook.gs`) every run mirrors its workbook there (tab "Аномалии" = the newest run, then "Списки" and
  "Фразы"; the older runs stay in the workbook only) and reads the phrases, their black list and the tags
  of the black list of TA from the tab "Списки" (the files are then only the fallback). A tag such as "Индия" is a
  human word; what it stands for (countries, languages, words; format in the file) is in `tags_ta.txt` and is
  unrolled behind the scenes into the rules of the black list of TA.
- Outputs: `аномалии.xlsx` (sheet "Фразы" with the per-phrase funnel, then one sheet per run, newest first, each
  channel with its subscribers, age, score and most-viewed 20+ minute video as of that run), `finder.db` (every run's
  snapshots), `finder.log` (with the API calls each run spent), `last_ok.txt` (the last successful run, for the
  30-hour alarm).
- A complete run (no search or channel-check error) is done at most once per 20 hours; an incomplete one does not
  count, so the next scheduled try carries on.
- It calls no LLM, only the YouTube Data API.
"""
import http.client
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
SEARCH_PAUSE = 30  # seconds before each search: a burst got a 429 on 2026-10-08 while the day's bucket was not empty
MAX_PLAYLIST_PAGES = 200
MAX_RUN_SHEETS = 90
STALE_HOURS = 30  # no successful run for longer than this is an error
RUN_EVERY_HOURS = 20  # at most one complete run per this many hours: the daily scheduler retries must not all search
TABLE = "аномалии.xlsx"
API_KEY: str | None = None  # set by main()
SHEETS_URL: str | None = None  # the shared Google Sheet's Apps Script web app and its token: both optional, set by main()
SHEETS_TOKEN: str | None = None
SHEETS_TIMEOUT = 300  # the script rewrites every missing tab, which can take a while on the first push
ANOMALIES_TAB = "Аномалии"  # the Sheet's first tab: the channels of the newest run
LISTS_TAB = "Списки"  # the tab people edit: columns A to C, the phrases, their black list, the black list of TA
LIST_KEYS = ("keywords", "blacklist", "ta")  # in the column order; "ta" holds tag names (Индия), not rules
TAGS_FILE = "tags_ta.txt"  # what each tag of the black list of TA stands for: its countries, languages and words
LISTS_CACHE = "lists_cache.json"  # the lists of the last good read of the tab, for when it cannot be read
CALLS = Counter()  # API answers that came back whole, by endpoint; per process, so one scheduled run is one count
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


def file_lists(folder: Path, library: dict) -> dict[str, list[str]]:
    """The lists as the files have them; with no Sheet every tag of the breakdown file is on, as the list was before."""
    def lines(name):
        return read_lines(folder / name) if (folder / name).exists() else []
    return {"keywords": lines("keywords.txt"), "blacklist": lines("blacklist.txt"),
            "ta": [title for title, _ in library.values()]}


def cached_lists(folder: Path) -> dict[str, list[str]] | None:
    try:
        data = json.loads((folder / LISTS_CACHE).read_text(encoding="utf-8"))
        return {key: clean_cells(data[key]) for key in LIST_KEYS}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def pull_lists(seed: dict[str, list[str]], titles: list[str]) -> dict[str, list[str]] | None:
    """The three lists as the "Списки" tab has them now, or None. A missing tab is created from `seed`; the script
    offers `titles` as the tags to pick and flags any other one in the black list of TA column."""
    body = {"lists": [{"key": key, "lines": [sheets_cell(v) for v in seed[key]],
                       **({"choices": titles} if key == "ta" else {})} for key in LIST_KEYS]}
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
    return {key: clean_cells(remote.get(key)) for key in LIST_KEYS}


def load_lists(folder: Path) -> dict[str, list[str]]:
    """The lists a run uses: the phrases, their black list and the rule lines behind the tags of the black list of TA.

    With the Sheet set up they are what its "Списки" tab holds now (an empty phrase column does not count: the previous
    phrases stay), else those of the last good read, else the files. Never fatal.
    """
    library = read_tags(folder / TAGS_FILE)
    lists = file_lists(folder, library)
    if SHEETS_URL and SHEETS_TOKEN:
        lists = cached_lists(folder) or lists
        pulled = pull_lists(lists, [title for title, _ in library.values()])
        if pulled is not None:
            if not pulled["keywords"]:
                log.warning("На вкладке «%s» нет ни одной фразы: беру прежние", LISTS_TAB)
            lists = {**pulled, "keywords": pulled["keywords"] or lists["keywords"]}
            try:
                (folder / LISTS_CACHE).write_text(json.dumps(lists, ensure_ascii=False, indent=1), encoding="utf-8")
            except OSError as err:
                log.warning("Не удалось записать %s (%s): при сбое таблицы возьму файлы", LISTS_CACHE, error_reason(err))
            log.info("Списки из вкладки «%s»: фраз %d, чёрный список %d, тегов ЦА %d", LISTS_TAB,
                     len(lists["keywords"]), len(lists["blacklist"]), len(lists["ta"]))
    rules, unknown = expand_tags(lists["ta"], library)
    if unknown:
        log.warning("Теги ЦА без разбора не действуют: %s. Опишите их в %s", ", ".join(unknown), TAGS_FILE)
    return {"keywords": lists["keywords"], "blacklist": lists["blacklist"], "ta": rules}


def hours_since_ok(folder: Path, now: datetime) -> float:
    path = folder / "last_ok.txt"
    if not path.exists():
        path.write_text(stamp(now), encoding="utf-8")  # the first attempt starts the clock
        return 0.0
    return (now - datetime.fromisoformat(path.read_text(encoding="utf-8-sig").strip())).total_seconds() / 3600


def api(endpoint: str, **params) -> dict:
    # ponytail: no retries; re-running the same day spends search quota again
    url = "https://www.googleapis.com/youtube/v3/%s?%s" % (endpoint, urllib.parse.urlencode(params))
    request = urllib.request.Request(url, headers={"X-Goog-Api-Key": API_KEY})
    with urllib.request.urlopen(request, timeout=30) as response:
        answer = json.load(response)
    CALLS[endpoint] += 1  # only a whole answer counts: a refused or cut one spent no quota
    return answer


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
        time.sleep(SEARCH_PAUSE)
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


def big_channels(channel_ids: list[str], ta: dict | None = None) -> tuple[list[dict], set[str]]:
    """The channels that can be anomalies, and the ids of those the black list of TA flagged, whatever their size."""
    ta = NO_TA if ta is None else ta
    big, flagged, skipped = [], set(), []
    for i in range(0, len(channel_ids), 50):
        response = api("channels", part="snippet,statistics,contentDetails", id=",".join(channel_ids[i:i + 50]))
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
                    big.append({"channel_id": cid, "title": snippet["title"], "subs": subs,
                                "video_count": video_count, "created": created,
                                "uploads": ch["contentDetails"]["relatedPlaylists"]["uploads"],
                                "url": "https://www.youtube.com/" + path})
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


def top_video(video_ids: list[str], ta: dict | None = None) -> dict | None:
    """The most viewed of these videos among those of 20 minutes or longer (the first wins a tie), as of now; or
    {"ta": True} when any of them, whatever its length, hits the black list of TA: the channel is then out."""
    ta = NO_TA if ta is None else ta
    best = None
    for i in range(0, len(video_ids), 50):
        response = api("videos", part="contentDetails,statistics,snippet", id=",".join(video_ids[i:i + 50]))
        for v in response.get("items", []):
            try:
                duration = parse_duration(v["contentDetails"]["duration"])
                views = int(v["statistics"]["viewCount"])
                title, published_at = v["snippet"]["title"], v["snippet"]["publishedAt"]
                if ta_hit(ta, " ".join([title, *map(str, v["snippet"].get("tags") or [])]),
                          [v["snippet"].get("defaultLanguage"), v["snippet"].get("defaultAudioLanguage")]):
                    return {"ta": True}
            except BAD_ITEM:
                continue  # a malformed item is skipped, never fatal
            if duration >= MIN_DURATION and (best is None or views > best["views"]):
                best = {"title": title, "views": views, "published_at": published_at}
    return best


def write_table(folder: Path, push: bool = False) -> bool:
    """Rebuild the workbook from the database, and with `push` mirror it to the Google Sheet; False when Excel has the
    workbook open (the data is safe, the next run retries)."""
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        con.row_factory = sqlite3.Row
        con.executescript(SCHEMA)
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
            snapshots.sort(key=lambda s: (-s["score"], -s["subs"]))
            sheets.append((name, [9, 45, 13, 14, 20, 60, 15],
                           [["Score", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Просмотры топ-видео",
                             "Название топ-видео", "Дата топ-видео"],
                            *([round(s["score"], 1), s["url"], s["subs"], s["age"], s["top_views"], s["top_title"],
                               s["top_published_at"] and s["top_published_at"][:10]] for s in snapshots)]))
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


def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime, ta: dict | None = None) -> dict:
    cutoff = now - timedelta(days=MAX_AGE_DAYS)

    terms = [term.casefold() for term in blacklist]
    ta = NO_TA if ta is None else ta
    words = ta["words"]  # country and language lines do not apply to a search phrase
    searched = [k for k in keywords if not any(term in k.casefold() for term in terms)
                and not (words is not None and words.search(k))]  # a copy, shuffled below
    skipped_keywords = len(keywords) - len(searched)
    empty = {"keywords": 0, "skipped_keywords": skipped_keywords, "videos": 0, "qualified": 0, "channels": 0,
             "anomalies": 0, "new": 0, "quota_hit": False, "stale": False, "table": False, "recent": False}
    if not searched:
        log.error("Исправьте keywords.txt, blacklist.txt или tags_ta.txt: все фразы (%d) попали в чёрные списки",
                  skipped_keywords)
        return empty
    if (folder / "finder.db").exists():
        with closing(sqlite3.connect(folder / "finder.db")) as con:
            con.executescript(SCHEMA)
            last = con.execute("SELECT max(run_at) FROM runs WHERE complete = 1").fetchone()[0]
        if last and now - datetime.fromisoformat(last) < timedelta(hours=RUN_EVERY_HOURS):
            log.info("Ничего делать не нужно: полный поиск уже был %.1f ч назад, "
                     "следующий не раньше чем через %d ч после него",
                     (now - datetime.fromisoformat(last)).total_seconds() / 3600, RUN_EVERY_HOURS)
            return {**empty, "recent": True, "table": write_table(folder)}
    random.shuffle(searched)
    found_by = {}  # keyword -> its video ids (a dict is an ordered set)
    video_ids = {}  # all of them, once each
    cut = set()  # keywords an error stopped after they had found something
    complete = True  # no search error and no stopped channel check: only then does it count for the 20-hour pause
    quota_hit = False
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
        # an exhausted search bucket answers 429 rateLimitExceeded, not 403 quotaExceeded; so does a burst of
        # searches (2026-10-08), which SEARCH_PAUSE keeps away
        quota_hit = "quota" in reason.lower() or (isinstance(err, urllib.error.HTTPError) and err.code == 429)
        if found_by[keyword]:
            cut.add(keyword)
        else:
            del found_by[keyword]  # it found nothing before it failed: no row for it
        if not video_ids:
            if not quota_hit:
                raise  # nothing collected and not a spent quota: a bad key or config stays loud
            # the bucket may reset late (scheduled re-runs follow): a quiet no-op, the database stays untouched
            log.info("Ничего делать не нужно: квота поиска на сегодня уже израсходована (%s), новых данных нет", reason)
            return {**empty, "quota_hit": True, "stale": hours_since_ok(folder, now) > STALE_HOURS,
                    "table": write_table(folder) if (folder / "finder.db").exists() else False}
        log.warning("Ничего делать не нужно: поиск остановлен на фразе %d из %d (%s), продолжаю с найденным: видео %d",
                    index, len(searched), reason, len(video_ids))

    videos = classify_videos(list(video_ids), blacklist, ta)
    qualified = {vid: v for vid, v in videos.items() if v["bucket"] == "qualified"}
    found_channels = list(dict.fromkeys(v["channel_id"] for v in qualified.values()))  # in found order
    ta_seen = {v["channel_id"] for v in videos.values() if v["bucket"] == "ta"}  # any hit removes its channel too
    with closing(sqlite3.connect(folder / "finder.db")) as con:
        con.executescript(SCHEMA)
        # every channel an earlier run stored and that is still young is checked again: each run is a full snapshot
        known = [r[0] for r in con.execute("SELECT DISTINCT channel_id FROM snapshots WHERE first_video_at > ?",
                                           (stamp(cutoff),))]
        big, ta_channels = big_channels([c for c in dict.fromkeys([*found_channels, *known]) if c not in ta_seen], ta)
        ta_channels |= ta_seen
        snapshots = []
        for index, ch in enumerate(big, 1):
            if ch["created"] <= cutoff:
                continue  # created 90 or more days ago: not an anomaly
            try:
                uploads = channel_uploads(ch["uploads"])
                top = top_video(uploads, ta) if uploads else None
            except NETWORK_ERRORS as err:  # keep what is confirmed; a persistent outage means hundreds of slow failures
                log.warning("Ничего делать не нужно: проверка каналов остановлена на %d из %d (%s), "
                            "проверенные сохранены", index, len(big), error_reason(err))
                complete = False
                break
            if top and top.get("ta"):  # one of its uploads hits the black list of TA
                ta_channels.add(ch["channel_id"])
            elif uploads:
                top = top or {}
                snapshots.append((stamp(now), ch["channel_id"], ch["url"], ch["subs"], stamp(ch["created"]),
                                  top.get("views"), top.get("title"), top.get("published_at")))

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
                            " top_published_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", snapshots)
            con.executemany("INSERT INTO funnel (run_at, keyword, found, blacklisted, ta, live_or_bad, too_short,"
                            " qualified, channels, anomalies, cut) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", funnel)

    (folder / "last_ok.txt").write_text(stamp(now), encoding="utf-8")  # a successful run: the data is saved
    return {"keywords": len(found_by), "skipped_keywords": skipped_keywords, "videos": len(video_ids),
            "qualified": len(qualified), "channels": len(big_ids), "anomalies": len(snapshots),
            "new": sum(s[1] not in known for s in snapshots), "quota_hit": quota_hit, "stale": False,
            "table": write_table(folder, push=True), "recent": False}


def log_spend() -> None:
    log.info("Расход этого запуска: поисковых запросов %d (лимит 100 в сутки на весь проект), "
             "остальных запросов %d (лимит 10000 единиц в сутки)", CALLS["search"],
             sum(CALLS.values()) - CALLS["search"])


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
        stats = run(keywords, blacklist, BASE, datetime.now(timezone.utc), ta)
        log_spend()
        if stats["keywords"] == 0 and not stats["quota_hit"] and not stats["recent"]:
            sys.exit(1)  # every phrase is blacklisted (run() logged it); a spent quota or a recent run is no failure
        if stats["keywords"] > 0:
            log.info("%s: аномалий %d (новых %d); каналов %d, видео %d, подошло %d, фраз %d",
                     "Откройте " + TABLE if stats["table"] else "Закройте " + TABLE + " в Excel", stats["anomalies"],
                     stats["new"], stats["channels"], stats["videos"], stats["qualified"], stats["keywords"])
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
