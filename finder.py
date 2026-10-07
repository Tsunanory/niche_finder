"""Daily YouTube anomaly finder: channels whose first video is under 90 days old but that already post 1-4 hour videos.

- The API key lives in `.env` next to this script, as a line `YT_API_KEY=...`.
- Search phrases live in `keywords.txt` (one per line, `#` starts a comment).
- `blacklist.txt` (optional, same format) lists unwanted terms: a phrase containing one is not searched,
  a video whose title or channel name contains one is dropped and only counted.
- Output: `anomalies.csv` (rewritten every run, best channels first), `keywords.csv` (one funnel row per phrase
  per run, appended) and `finder.db` (history). Log: `finder.log`.
- It calls no LLM, only the YouTube Data API.
"""
import csv
import http.client
import json
import logging
import math
import os
import random
import re
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

BASE = Path(__file__).resolve().parent
MIN_SUBS = 1000
MAX_VIDEOS = 200  # a channel with this many videos or more does not fit
MAX_AGE_DAYS = 90
MIN_DURATION = 3600
MAX_DURATION = 14400
SEARCH_WINDOW_HOURS = 24
MUSIC_CATEGORY = "10"
MAX_SEARCH_PAGES = 5
MAX_PLAYLIST_PAGES = 200
RETENTION_DAYS = 30
AGE_FLOOR_DAYS = 7  # a younger channel scores as if it were this old
STALE_HOURS = 30  # no successful run for longer than this is an error
API_KEY: str | None = None  # set by main()
log = logging.getLogger("finder")

NETWORK_ERRORS = (OSError, http.client.HTTPException)  # HTTPError, timeouts, dropped or truncated responses
BAD_ITEM = (KeyError, TypeError, ValueError, AttributeError)  # a malformed API item is skipped, never fatal
# (AttributeError: .get() on a null parent, where subscripting would raise TypeError)
DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")
SCHEMA = """CREATE TABLE IF NOT EXISTS anomalies (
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
UPSERT = """INSERT INTO anomalies (channel_id, title, subs, subs_first, video_count, first_video_at,
    found_video_id, found_video_title, found_video_duration, first_seen, last_seen)
  VALUES (:channel_id, :title, :subs, :subs, :video_count, :first_video_at,
    :found_video_id, :found_video_title, :found_video_duration, :now, :now)
  ON CONFLICT(channel_id) DO UPDATE SET title = :title, subs = :subs,
    video_count = :video_count, first_video_at = :first_video_at, found_video_id = :found_video_id,
    found_video_title = :found_video_title, found_video_duration = :found_video_duration,
    last_seen = :now, times_found = times_found + 1"""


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
                               for r, row in enumerate(rows, 1))  # ponytail: columns A-Z only, the tables use 10
                selected = ' tabSelected="1"' if i - 1 == active else ""
                z.writestr("xl/worksheets/sheet%d.xml" % i,
                           XML_HEAD + '<worksheet xmlns="%s"><sheetViews><sheetView workbookViewId="0"%s>'
                           '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView>'
                           '</sheetViews><cols>%s</cols><sheetData>%s</sheetData></worksheet>'
                           % (MAIN_NS, selected, cols, data))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def score(subs: int, age_days: int, video_count: int) -> float:
    """Growth speed, discounted by upload volume; the age floor keeps a day-old channel from topping the table."""
    return subs / max(age_days, AGE_FLOOR_DAYS) / math.sqrt(max(video_count, 1))


def cell(value) -> str:
    """Text for a CSV cell; a leading quote stops a spreadsheet from running it as a formula."""
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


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
        return json.load(response)


def error_reason(err: Exception) -> str:
    """Short reason code only, never message text: the API reason of an HTTPError, else its status or class name.

    An HTTP error body can be read only once, so the answer is remembered on the exception (run() and main() both ask).
    """
    if not hasattr(err, "reason_code"):
        try:
            err.reason_code = str(json.load(err)["error"]["errors"][0]["reason"])
        except Exception:  # not an HTTPError, or an unreadable or unexpected error body
            err.reason_code = str(getattr(err, "code", type(err).__name__))
    return err.reason_code


def search_video_ids(keyword: str, published_after: str) -> Iterator[str]:
    params = {"part": "id", "type": "video", "videoDuration": "long", "order": "relevance",
              "maxResults": 50, "publishedAfter": published_after, "q": keyword,
              "videoCategoryId": MUSIC_CATEGORY}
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


def classify_videos(video_ids: list[str], blacklist: list[str]) -> dict[str, dict]:
    """Every video that parsed, by id, with its bucket: blacklisted, live_or_bad, wrong_length or qualified."""
    terms = [term.casefold() for term in blacklist]
    found, skipped = {}, []
    for i in range(0, len(video_ids), 50):
        response = api("videos", part="contentDetails,snippet", id=",".join(video_ids[i:i + 50]))
        for v in response.get("items", []):
            vid = "?"
            try:  # real items sometimes lack fields (a duration, say): such an item is skipped and logged below
                vid = str(v["id"])
                snippet = v["snippet"]
                channel_id, title = snippet["channelId"], snippet["title"]
                text = (title + " " + snippet.get("channelTitle", "")).casefold()
                duration = 0  # only read for items that are neither blacklisted nor live
                if any(term in text for term in terms):
                    bucket = "blacklisted"
                elif snippet.get("liveBroadcastContent", "none") != "none":
                    bucket = "live_or_bad"
                else:
                    duration = parse_duration(v["contentDetails"]["duration"])
                    bucket = "qualified" if MIN_DURATION <= duration <= MAX_DURATION else "wrong_length"
                found[vid] = {"channel_id": channel_id, "title": title, "duration": duration, "bucket": bucket}
            except BAD_ITEM:
                skipped.append(vid)
    if skipped:
        log.info("skipped %d videos with missing or invalid fields, first 10: %s",
                 len(skipped), ",".join(skipped[:10]))
    return found


def big_channels(channel_ids: list[str]) -> list[dict]:
    big, skipped = [], []
    for i in range(0, len(channel_ids), 50):
        response = api("channels", part="snippet,statistics,contentDetails", id=",".join(channel_ids[i:i + 50]))
        for ch in response.get("items", []):
            cid = "?"
            try:  # a channel with missing or invalid fields is skipped and logged below
                cid = str(ch["id"])
                stats = ch["statistics"]
                subs = int(stats.get("subscriberCount", 0))  # absent when the count is hidden
                video_count = int(stats.get("videoCount", 0))
                if not stats.get("hiddenSubscriberCount", False) and subs >= MIN_SUBS and video_count < MAX_VIDEOS:
                    big.append({"channel_id": cid, "title": ch["snippet"]["title"], "subs": subs,
                                "video_count": video_count,
                                "uploads": ch["contentDetails"]["relatedPlaylists"]["uploads"]})
            except BAD_ITEM:
                skipped.append(cid)
    if skipped:
        log.info("skipped %d channels with missing or invalid fields, first 10: %s",
                 len(skipped), ",".join(skipped[:10]))
    return big


def oldest_upload(uploads_id: str, cutoff: datetime) -> datetime | None:
    params = {"part": "contentDetails", "playlistId": uploads_id, "maxResults": 50}
    oldest = None
    for _ in range(MAX_PLAYLIST_PAGES):
        try:
            response = api("playlistItems", **params)
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return None
            raise
        for item in response.get("items", []):
            try:
                date = datetime.fromisoformat(item["contentDetails"]["videoPublishedAt"])
                if date < cutoff:
                    return None
                oldest = date if oldest is None else min(oldest, date)
            except BAD_ITEM:
                pass  # no usable date (no contentDetails, null, unparseable): ignore the item
        if not response.get("nextPageToken"):
            return oldest
        params["pageToken"] = response["nextPageToken"]
    return None  # page cap hit with pages left: far too many uploads for a young channel


def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime) -> dict:
    published_after = (now - timedelta(hours=SEARCH_WINDOW_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cutoff = now - timedelta(days=MAX_AGE_DAYS)

    terms = [term.casefold() for term in blacklist]
    searched = [k for k in keywords if not any(term in k.casefold() for term in terms)]  # a copy, shuffled below
    skipped_keywords = len(keywords) - len(searched)
    empty = {"keywords": 0, "skipped_keywords": skipped_keywords, "videos": 0, "qualified": 0, "big": 0,
             "anomalies": 0, "new": 0, "reported": 0, "quota_hit": False, "stale": False}
    if not searched:
        log.error("no search phrases left after the blacklist (%d skipped)", skipped_keywords)
        return empty
    random.shuffle(searched)
    found_by = {}  # keyword -> its video ids (a dict is an ordered set)
    video_ids = {}  # all of them, once each
    cut = set()  # keywords an error stopped after they had found something
    quota_hit = False
    try:
        for index, keyword in enumerate(searched, 1):
            ids = found_by.setdefault(keyword, {})  # registered before its first page is read
            for video_id in search_video_ids(keyword, published_after):  # one by one, so a failure keeps the rest
                ids[video_id] = None
                video_ids[video_id] = None
    except NETWORK_ERRORS as err:
        reason = error_reason(err)
        # an exhausted search bucket answers 429 rateLimitExceeded (probed), not 403 quotaExceeded
        quota_hit = "quota" in reason.lower() or (isinstance(err, urllib.error.HTTPError) and err.code == 429)
        if found_by[keyword]:
            cut.add(keyword)
        else:
            del found_by[keyword]  # it found nothing before it failed: no row for it
        if not video_ids:
            if not quota_hit:
                raise  # nothing collected and not a spent quota: a bad key or config stays loud
            # the bucket may reset late (scheduled re-runs follow): a quiet no-op, yesterday's tables stay untouched
            log.warning("search quota is used up (%s), nothing was done", reason)
            return {**empty, "quota_hit": True, "stale": hours_since_ok(folder, now) > STALE_HOURS}
        log.warning("search stopped at keyword %d of %d (%s), finishing with %d videos",
                    index, len(searched), reason, len(video_ids))

    videos = classify_videos(list(video_ids), blacklist)
    qualified = {vid: v for vid, v in videos.items() if v["bucket"] == "qualified"}
    by_channel = {}  # channel id -> the first qualified video found in it
    for vid, v in qualified.items():
        by_channel.setdefault(v["channel_id"], {"video_id": vid, "title": v["title"], "duration": v["duration"]})
    big = big_channels(list(by_channel))
    anomalies = []
    for index, ch in enumerate(big, 1):
        try:
            first = oldest_upload(ch["uploads"], cutoff)
        except NETWORK_ERRORS as err:  # keep what is confirmed; a persistent outage means hundreds of slow failures
            log.warning("channel checks stopped at %d of %d (%s)", index, len(big), error_reason(err))
            break
        if first is not None:
            v = by_channel[ch["channel_id"]]
            anomalies.append({**ch, "first_video_at": stamp(first), "now": stamp(now), "found_video_id": v["video_id"],
                              "found_video_title": v["title"], "found_video_duration": v["duration"]})

    big_ids = {c["channel_id"] for c in big}
    anomaly_ids = {a["channel_id"] for a in anomalies}
    funnel = []  # one row per keyword; a video found by two keywords counts for both
    for keyword, ids in found_by.items():
        got = [videos.get(i, {"bucket": "live_or_bad"}) for i in ids]  # an id the API did not return counts as bad
        buckets = [v["bucket"] for v in got]
        channels = {v["channel_id"] for v in got if v["bucket"] == "qualified"} & big_ids
        funnel.append([f"{now:%Y-%m-%d %H:%M}", cell(keyword), len(ids), buckets.count("blacklisted"),
                       buckets.count("live_or_bad"), buckets.count("wrong_length"), buckets.count("qualified"),
                       len(channels), len(channels & anomaly_ids), "cut" if keyword in cut else ""])

    with closing(sqlite3.connect(folder / "finder.db")) as con, con:
        con.row_factory = sqlite3.Row
        columns = [c["name"] for c in con.execute("PRAGMA table_info(anomalies)")]
        if columns and "subs_first" not in columns:
            con.execute("DROP TABLE anomalies")  # the v1 table: its rows are dropped and found again later
        con.execute(SCHEMA)
        known = {r["channel_id"] for r in con.execute("SELECT channel_id FROM anomalies")}
        con.executemany(UPSERT, anomalies)
        con.execute("DELETE FROM anomalies WHERE last_seen < ?", (stamp(now - timedelta(days=RETENTION_DAYS)),))
        rows = con.execute("SELECT * FROM anomalies WHERE first_video_at > ?", (stamp(cutoff),)).fetchall()
    new_ids = {a["channel_id"] for a in anomalies} - known

    table = [dict(r, age=max(1, (now - datetime.fromisoformat(r["first_video_at"])).days)) for r in rows]
    for r in table:
        r["score"] = score(r["subs"], r["age"], r["video_count"])
    table.sort(key=lambda r: (-r["score"], -r["subs"]))
    with (folder / "anomalies.csv").open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(["score", "channel", "channel_url", "subs", "subs_first", "videos", "first_video", "age_days",
                      "subs_per_day", "found_url", "found_title", "found_hours", "first_seen", "last_seen",
                      "times_found"])
        for r in table:
            hours, minutes = divmod(r["found_video_duration"] // 60, 60)
            out.writerow([f"{r['score']:.1f}", cell(r["title"]), "https://www.youtube.com/channel/" + r["channel_id"],
                          r["subs"], r["subs_first"], r["video_count"], r["first_video_at"][:10], r["age"],
                          f"{r['subs'] / r['age']:.1f}", "https://www.youtube.com/watch?v=" + r["found_video_id"],
                          cell(r["found_video_title"]), f"{hours}:{minutes:02d}",
                          r["first_seen"][:16].replace("T", " "), r["last_seen"][:16].replace("T", " "),
                          r["times_found"]])

    keywords_csv = folder / "keywords.csv"
    header = not keywords_csv.exists()
    with keywords_csv.open("a", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        if header:
            out.writerow(["run_at", "keyword", "found", "blacklisted", "live_or_bad", "wrong_length", "qualified",
                          "channels", "anomalies", "cut"])
        out.writerows(funnel)

    (folder / "last_ok.txt").write_text(stamp(now), encoding="utf-8")  # a successful run: both tables are written
    return {"keywords": len(found_by), "skipped_keywords": skipped_keywords, "videos": len(video_ids),
            "qualified": len(qualified), "big": len(big), "anomalies": len(anomalies), "new": len(new_ids),
            "reported": len(table), "quota_hit": quota_hit, "stale": False}


def main() -> None:
    global API_KEY
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(BASE / "finder.log", encoding="utf-8"), logging.StreamHandler()])
    try:
        for line in read_lines(BASE / ".env"):
            name, _, value = line.partition("=")
            if name.strip() == "YT_API_KEY":
                API_KEY = value.strip(" '\"")
        if not API_KEY:
            log.error("YT_API_KEY is missing in %s", BASE / ".env")
            sys.exit(1)
        keywords = read_lines(BASE / "keywords.txt")
        if not keywords:
            log.error("no search phrases in %s", BASE / "keywords.txt")
            sys.exit(1)
        blacklist = read_lines(BASE / "blacklist.txt") if (BASE / "blacklist.txt").exists() else []
        stats = run(keywords, blacklist, BASE, datetime.now(timezone.utc))
        if stats["keywords"] == 0 and not stats["quota_hit"]:
            sys.exit(1)  # every phrase is blacklisted (run() logged it); a spent quota also has 0 but is no failure
        log.info("done: %s", " ".join("%s=%s" % item for item in stats.items()))
        if stats["stale"]:
            log.error("no successful run for over %d hours", STALE_HOURS)
            sys.exit(1)
    except Exception as err:
        log.exception("run failed %s", error_reason(err))  # the traceback only shows "HTTP Error 403: Forbidden"
        sys.exit(1)


if __name__ == "__main__":
    main()
