"""Daily YouTube anomaly finder: channels whose first video is under 90 days old but that already post 1-4 hour videos.

- The API key lives in `.env` next to this script, as a line `YT_API_KEY=...`.
- Search phrases live in `keywords.txt` (one per line, `#` starts a comment).
- Output: `report.html` (rewritten every run) and `finder.db` (history). Log: `finder.log`.
- It calls no LLM, only the YouTube Data API.
"""
import html
import http.client
import json
import logging
import random
import re
import sqlite3
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
MIN_SUBS = 1000
MAX_AGE_DAYS = 90
MIN_DURATION = 3600
MAX_DURATION = 14400
SEARCH_WINDOW_HOURS = 24
NEW_WINDOW_HOURS = 20  # NEW while first seen < this many hours ago: covers the 12:00-20:00 runs, not tomorrow's
MAX_SEARCH_PAGES = 5
MAX_PLAYLIST_PAGES = 200
RETENTION_DAYS = 30
API_KEY: str | None = None  # set by main()
log = logging.getLogger("finder")

NETWORK_ERRORS = (OSError, http.client.HTTPException)  # HTTPError, timeouts, dropped or truncated responses
BAD_ITEM = (KeyError, TypeError, ValueError, AttributeError)  # a malformed API item is skipped, never fatal
# (AttributeError: .get() on a null parent, where subscripting would raise TypeError)
DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")
SCHEMA = """CREATE TABLE IF NOT EXISTS anomalies (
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
UPSERT = """INSERT INTO anomalies (channel_id, title, subs, hidden, video_count, first_video_at,
    found_video_id, found_video_title, found_video_duration, first_seen, last_seen)
  VALUES (:channel_id, :title, :subs, :hidden, :video_count, :first_video_at,
    :found_video_id, :found_video_title, :found_video_duration, :now, :now)
  ON CONFLICT(channel_id) DO UPDATE SET title = :title, subs = :subs, hidden = :hidden,
    video_count = :video_count, first_video_at = :first_video_at, found_video_id = :found_video_id,
    found_video_title = :found_video_title, found_video_duration = :found_video_duration,
    last_seen = :now, times_found = times_found + 1"""
CSS = ("body{font:14px system-ui,sans-serif;margin:1.5em}table{border-collapse:collapse}"
       "th,td{border:1px solid #ccc;padding:4px 8px;text-align:left}tr.new{background:#fff3b0}"
       ".badge{background:#d33;color:#fff;font-size:11px;padding:1px 5px;border-radius:3px}")
THEAD = ("<tr><th>Channel</th><th>Subs</th><th>Subs/day</th><th>First video</th><th>Age (days)</th><th>Videos</th>"
        "<th>Found via</th><th>First seen</th><th>Times found</th></tr>")
ROW = ('<tr{cls}><td><a href="https://www.youtube.com/channel/{channel_id}">{title}</a>{badge}</td>'
       "<td>{subs}</td><td>{per_day}</td><td>{first_video_at}</td><td>{age}</td><td>{video_count}</td>"
       '<td><a href="https://www.youtube.com/watch?v={found_video_id}">{found_video_title}</a> ({duration})</td>'
       "<td>{first_seen}</td><td>{times_found}</td></tr>")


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
              "maxResults": 50, "publishedAfter": published_after, "q": keyword}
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


def long_videos(video_ids: list[str]) -> dict[str, dict]:
    found, skipped = {}, []
    for i in range(0, len(video_ids), 50):
        response = api("videos", part="contentDetails,snippet", id=",".join(video_ids[i:i + 50]))
        for v in response.get("items", []):
            vid = "?"
            try:  # real items sometimes lack fields (a duration, say): such an item is skipped and logged below
                vid = str(v["id"])
                snippet = v["snippet"]
                duration = parse_duration(v["contentDetails"]["duration"])
                if MIN_DURATION <= duration <= MAX_DURATION and snippet.get("liveBroadcastContent", "none") == "none":
                    found.setdefault(snippet["channelId"],
                                     {"video_id": vid, "title": snippet["title"], "duration": duration})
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
                hidden = stats.get("hiddenSubscriberCount", False)
                subs = None if hidden else int(stats.get("subscriberCount", 0))
                if hidden or subs >= MIN_SUBS:
                    big.append({"channel_id": cid, "title": ch["snippet"]["title"], "subs": subs, "hidden": hidden,
                                "video_count": int(stats.get("videoCount", 0)),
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


def run(keywords: list[str], db_path: Path, report_path: Path, now: datetime) -> dict:
    published_after = (now - timedelta(hours=SEARCH_WINDOW_HOURS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cutoff = now - timedelta(days=MAX_AGE_DAYS)

    keywords = list(keywords)
    random.shuffle(keywords)
    video_ids = {}  # a dict is an ordered set
    quota_hit = False
    try:
        for index, keyword in enumerate(keywords, 1):
            for video_id in search_video_ids(keyword, published_after):  # one by one, so a failure keeps the rest
                video_ids[video_id] = None
    except NETWORK_ERRORS as err:
        reason = error_reason(err)
        # an exhausted search bucket answers 429 rateLimitExceeded (probed), not 403 quotaExceeded
        quota_hit = "quota" in reason.lower() or (isinstance(err, urllib.error.HTTPError) and err.code == 429)
        if not video_ids:
            if not quota_hit:
                raise  # nothing collected and not a spent quota: a bad key or config stays loud
            # the bucket may reset late (scheduled re-runs follow): a quiet no-op, yesterday's report stays untouched
            log.warning("search quota is used up (%s), nothing was done", reason)
            return {"videos": 0, "long": 0, "big": 0, "anomalies": 0, "new": 0, "reported": 0, "quota_hit": True}
        log.warning("search stopped at keyword %d of %d (%s), finishing with %d videos",
                    index, len(keywords), reason, len(video_ids))

    long = long_videos(list(video_ids))
    big = big_channels(list(long))
    anomalies = []
    for index, ch in enumerate(big, 1):
        try:
            first = oldest_upload(ch["uploads"], cutoff)
        except NETWORK_ERRORS as err:  # keep what is confirmed; a persistent outage means hundreds of slow failures
            log.warning("channel checks stopped at %d of %d (%s)", index, len(big), error_reason(err))
            break
        if first is not None:
            v = long[ch["channel_id"]]
            anomalies.append({**ch, "first_video_at": stamp(first), "now": stamp(now), "found_video_id": v["video_id"],
                              "found_video_title": v["title"], "found_video_duration": v["duration"]})

    with closing(sqlite3.connect(db_path)) as con, con:
        con.row_factory = sqlite3.Row
        con.execute(SCHEMA)
        known = {r["channel_id"] for r in con.execute("SELECT channel_id FROM anomalies")}
        con.executemany(UPSERT, anomalies)
        con.execute("DELETE FROM anomalies WHERE last_seen < ?", (stamp(now - timedelta(days=RETENTION_DAYS)),))
        rows = con.execute("SELECT * FROM anomalies WHERE first_video_at > ?", (stamp(cutoff),)).fetchall()
    new_ids = {a["channel_id"] for a in anomalies} - known

    new_since = stamp(now - timedelta(hours=NEW_WINDOW_HOURS))  # later runs of the day keep the main run's badges
    report = []
    for r in rows:
        age = max(1, (now - datetime.fromisoformat(r["first_video_at"])).days)
        report.append(dict(r, age=age, per_day=None if r["hidden"] else r["subs"] / age,
                           is_new=r["first_seen"] > new_since))
    report.sort(key=lambda r: (r["per_day"] is None, -(r["per_day"] or 0)))  # hidden last

    trs = []
    for r in report:
        new = r["is_new"]
        hours, minutes = divmod(r["found_video_duration"] // 60, 60)
        cell = {k: html.escape(str(v)) for k, v in r.items()}  # every stored value is escaped; the rest is ours
        cell.update(cls=' class="new"' if new else "", badge=' <span class="badge">NEW</span>' if new else "",
                    subs="hidden" if r["hidden"] else f"{r['subs']:,}",
                    per_day="—" if r["per_day"] is None else f"{r['per_day']:.1f}",
                    first_video_at=r["first_video_at"][:10], first_seen=r["first_seen"][:10],
                    duration=f"{hours}:{minutes:02d}")
        trs.append(ROW.format_map(cell))
    new_count = sum(r["is_new"] for r in report)  # the rows that carry the badge
    report_path.write_text(
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>YouTube anomalies</title>'
        f"<style>{CSS}</style></head><body>"
        f"<h1>{len(report)} anomalies, {new_count} new — generated {now:%Y-%m-%d %H:%M} UTC</h1>"
        f"<table>{THEAD}\n" + "\n".join(trs) + "</table></body></html>\n", encoding="utf-8")

    return {"videos": len(video_ids), "long": len(long), "big": len(big), "anomalies": len(anomalies),
            "new": len(new_ids), "reported": len(report), "quota_hit": quota_hit}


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
        stats = run(keywords, BASE / "finder.db", BASE / "report.html", datetime.now(timezone.utc))
        log.info("done: %s", " ".join("%s=%s" % item for item in stats.items()))
    except Exception as err:
        log.exception("run failed %s", error_reason(err))  # the traceback only shows "HTTP Error 403: Forbidden"
        sys.exit(1)


if __name__ == "__main__":
    main()
