# Niche Finder MVP (Option 1, free) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A stdlib-only Python script that, once a day, finds YouTube "anomaly" channels (1000+ subscribers, oldest public video < 90 days old) through recent 1–4 hour videos, keeps them in SQLite and writes `report.html`.

**Architecture:** One module `finder.py` calls the YouTube Data API v3 directly with an API key. Pipeline: `search.list` (recent long videos per keyword) → `videos.list` (1–4 h, not live) → `channels.list` (subs ≥ 1000 or hidden) → `playlistItems.list` over the channel's uploads playlist (oldest public upload < 90 days, early stop) → SQLite upsert → HTML report. Developed on macOS, runs daily on a Windows 11 PC ("bee", Python 3.12) via Task Scheduler.

**Tech Stack:** Python stdlib only (urllib, json, sqlite3, html, logging, pathlib, datetime, re, random). Tests: unittest.

**Spec:** `research/2026-10-06-tools-limits-complexity.md` — §4 (pipeline) and §5 "Вариант 1 — бесплатно" (Russian). The Global Constraints below carry its binding values in English; the user chose this option on 2026-10-07.

## Global Constraints

- Anomaly = subscribers ≥ 1000 (channels with a hidden count are kept and flagged "hidden") AND the channel's oldest public video was published less than 90 days before `now`. The channel creation date (`snippet.publishedAt` of a channel) is never read or used anywhere.
- A video qualifies only if its duration is 3600–14400 s inclusive AND `snippet.liveBroadcastContent == "none"`. Real API items can be incomplete or malformed, and one such item must never abort the run: a per-item guard `except (KeyError, TypeError, ValueError, AttributeError)` in each loop that parses items (`search_video_ids`, `long_videos`, `big_channels`, `oldest_upload`) skips that item. Skipped videos and channels are logged at INFO by id (count and the first 10, ASCII); skipped search and playlist items are just ignored. Defaults, not skips: a missing `liveBroadcastContent` counts as `"none"`, a missing channel `videoCount` as 0; a response without `items` is empty. The guard covers parsing one item only: errors from the API calls themselves are handled as described below.
- `search.list` parameters, exactly: `part=id`, `type=video`, `videoDuration=long`, `order=relevance`, `maxResults=50`, `publishedAfter=<now − 24 h as YYYY-MM-DDTHH:MM:SSZ>`, `q=<keyword>`, plus `pageToken` when paging. No `videoCategoryId`.
- Search budget: at most 5 pages per keyword; keyword order shuffled each run with `random.shuffle` on a copy (module imported as `import random`). The project has 100 search calls per day. A search error (`OSError`, which includes `HTTPError` and timeouts, or `http.client.HTTPException`) after at least one video id was collected stops searching and the run finishes with what was collected (`quota_hit` is true when the error's reason contains "quota" or the error is an HTTP 429, which is how an exhausted search bucket answers: `rateLimitExceeded`). A search error before anything was collected is handled in two ways: a quota error (HTTP 429, or a reason containing "quota", the same test as `quota_hit`) is a quiet no-op, because the bucket can reset late and the owner's schedule re-runs the task several times a day: one ASCII warning, `run` returns at once with every count 0 and `quota_hit` true, and it does not open the database or write `report.html`, so the previous report stays untouched; any other error propagates, so a bad key or configuration stays loud.
- Enrichment calls take up to 50 ids each: `videos.list` (`part=contentDetails,snippet`), `channels.list` (`part=snippet,statistics,contentDetails`), `playlistItems.list` (`part=contentDetails`, `maxResults=50`).
- Oldest-video check reads `contentDetails.videoPublishedAt` of uploads-playlist items; it stops paging as soon as any item is older than the cutoff (then the channel is not an anomaly); items without a usable `videoPublishedAt` (missing, null, unparseable, or no `contentDetails`) are ignored; HTTP 404 → not an anomaly; at most 200 pages. Any other error from this check (`OSError` or `http.client.HTTPException`) stops the channel checks for the run and keeps the anomalies already confirmed; `videos.list` and `channels.list` errors propagate.
- Auth: API key from the `.env` line `YT_API_KEY=...` next to `finder.py`, sent only as the HTTP header `X-Goog-Api-Key` — never in a URL, never logged or printed.
- Python stdlib only; must run on Python 3.11 and 3.12 (bee has 3.12); tests run with `python3.11 -m unittest -v` from the project folder.
- Windows-safe: text files are read with `encoding="utf-8-sig"` and written with `encoding="utf-8"`; all paths are built with pathlib from `BASE = Path(__file__).resolve().parent`; log lines are ASCII-only (counts and ids, never video or channel titles).
- Storage: SQLite `finder.db`; rows whose `last_seen` is older than 30 days are deleted on every run (Google's 30-day storage rule).
- Report: `report.html`, overwritten each run; lists stored anomalies whose oldest video is still < 90 days old, sorted by subscribers per day since the first video (descending; hidden-subscriber channels last); every text value html-escaped; rows first seen less than 20 hours before `now` (`NEW_WINDOW_HOURS`) marked `NEW`, so that later runs of the same day, which rewrite the report, keep the badges of the main run: 20 h spans the 12:00 to 20:00 runs of one day, and yesterday's rows are no longer NEW at today's main run whatever its start-time jitter.
- No LLM or model calls anywhere (owner policy for scheduled jobs).
- Ponytail: the minimum code that meets this plan — no classes, no CLI flags, no retries, no extra config, no new files beyond those listed in Task 1. Target ≈ 200 lines for `finder.py`.

---

### Task 1: finder.py, tests, keywords

**Files:**
- Create: `finder.py`
- Create: `test_finder.py` (exact content in Step 1)
- Create: `keywords.txt` (exact content in Step 5)
- Existing, do not modify: `.gitignore`, `.env` (holds the real key — never print it, never commit it)

**Interfaces (Produces):**

```python
BASE: Path                      # Path(__file__).resolve().parent
MIN_SUBS = 1000
MAX_AGE_DAYS = 90
MIN_DURATION = 3600
MAX_DURATION = 14400
SEARCH_WINDOW_HOURS = 24
NEW_WINDOW_HOURS = 20           # a report row is NEW while first seen less than this many hours ago
MAX_SEARCH_PAGES = 5
MAX_PLAYLIST_PAGES = 200
RETENTION_DAYS = 30
API_KEY: str | None = None      # set by main()
log = logging.getLogger("finder")  # every log call goes through this logger

def read_lines(path: Path) -> list[str]
def parse_duration(iso: str) -> int
def api(endpoint: str, **params) -> dict
def error_reason(err: Exception) -> str
def search_video_ids(keyword: str, published_after: str) -> Iterator[str]
def long_videos(video_ids: list[str]) -> dict[str, dict]
def big_channels(channel_ids: list[str]) -> list[dict]
def oldest_upload(uploads_id: str, cutoff: datetime) -> datetime | None
def run(keywords: list[str], db_path: Path, report_path: Path, now: datetime) -> dict
def main() -> None
```

**Behaviour, function by function:**

- `read_lines(path)`: read with `encoding="utf-8-sig"`; return stripped lines that are non-empty and do not start with `#`.
- `parse_duration(iso)`: ISO-8601 duration from `contentDetails.duration` → seconds. Every component is optional: `PT1H` → 3600, `PT1H7S` → 3607, `P0D` → 0, `P1DT2H` → 93600. Anything that does not match → 0.
- `api(endpoint, **params)`: GET `https://www.googleapis.com/youtube/v3/<endpoint>?<urlencode(params)>` with header `{"X-Goog-Api-Key": API_KEY}`, `timeout=30`; return the parsed JSON. `HTTPError` propagates.
- `error_reason(err)`: the short reason code only, never message text. For an `HTTPError` parse the error body JSON and return `error.errors[0].reason`; on any failure (unreadable body, or `err` is not an `HTTPError`) return `str(getattr(err, "code", type(err).__name__))`. An HTTP error body can be read only once, so the answer is remembered on the exception (`err.reason_code`); `run` and `main` may both ask.
- `search_video_ids(keyword, published_after)`: generator. Up to `MAX_SEARCH_PAGES` calls of `api("search", ...)` with the Global Constraints parameters; yield `item["id"]["videoId"]` for each item that has it (an item without one, or malformed, is skipped by the per-item guard); stop when a response has no `nextPageToken`.
- `long_videos(video_ids)`: no API call for an empty list. Chunks of 50 → `api("videos", part="contentDetails,snippet", id=",".join(chunk))`. Keep items that pass the duration and live filters. Each item is parsed inside the per-item guard: an item with missing or invalid fields (real ones sometimes lack `contentDetails.duration`, say) is skipped and its id collected (`"?"` if even the id is unreadable); when any were skipped, `log.info` one ASCII line per call with their count and the first 10 ids, comma-joined (a diagnostic for what these videos are). `liveBroadcastContent` is read with `.get(..., "none")`. Return `{channel_id: {"video_id", "title", "duration"}}`, keeping the first qualifying video per channel.
- `big_channels(channel_ids)`: no API call for an empty list. Chunks of 50 → `api("channels", part="snippet,statistics,contentDetails", id=...)`. `hidden = statistics.get("hiddenSubscriberCount", False)`; `subs = None if hidden else int(statistics.get("subscriberCount", 0))`; keep the channel if `hidden or subs >= MIN_SUBS`. Each item is parsed inside the same per-item guard: a channel with missing or invalid fields (for example no `contentDetails`) is skipped and logged like the videos (one INFO line per call, count and first 10 ids). Return dicts `{"channel_id", "title" (snippet.title), "subs", "hidden", "video_count" (int(statistics.get("videoCount", 0))), "uploads" (contentDetails.relatedPlaylists.uploads)}`.
- `oldest_upload(uploads_id, cutoff)`: page `api("playlistItems", part="contentDetails", playlistId=uploads_id, maxResults=50[, pageToken=...])` up to `MAX_PLAYLIST_PAGES`. Each item is processed inside the per-item guard and an item without a usable `videoPublishedAt` (no `contentDetails`, missing, null or unparseable) is ignored, like one without the field; parse with `datetime.fromisoformat`; return `None` the moment one date is `< cutoff` (no further requests). `HTTPError` 404 → `None`; other errors propagate (to `run`, which handles them, see step 3). After the last page return the minimum date seen (`None` if none). Page cap reached while a `nextPageToken` remains → `None`.
- `run(keywords, db_path, report_path, now)`:
  1. `published_after = (now − 24 h)` formatted `%Y-%m-%dT%H:%M:%SZ`; `cutoff = now − 90 days`.
  2. Copy and `random.shuffle` the keywords; collect video ids from `search_video_ids` in order, de-duplicated. On `OSError` or `http.client.HTTPException`: `reason = error_reason(err)` and `quota_hit` is true if `"quota" in reason.lower()` or the error is an `HTTPError` with code 429 (computed once, used by both branches). If no id has been collected yet: when not `quota_hit` → re-raise; when `quota_hit` → `log.warning` one ASCII line saying the search quota is used up and nothing was done, and return `{"videos": 0, "long": 0, "big": 0, "anomalies": 0, "new": 0, "reported": 0, "quota_hit": True}` immediately, without opening the database or writing `report.html`. Otherwise (something was collected) `log.warning` one ASCII line with the keyword index, the keyword count and the reason, stop searching and carry on with what was collected.
  3. `long_videos` → `big_channels` → `oldest_upload(ch["uploads"], cutoff)` for each big channel; a non-`None` result makes it an anomaly. Errors from `long_videos` and `big_channels` propagate. On `OSError` or `http.client.HTTPException` from `oldest_upload`: `log.warning("channel checks stopped at %d of %d (%s)", index, total, reason)` (one ASCII line, 1-based index of the failing channel), stop checking further channels (`break`, so a persistent outage does not cause hundreds of slow failing calls), keep every anomaly already confirmed and carry on with step 4.
  4. SQLite at `db_path` (schema below, created if missing). Upsert each anomaly: on conflict keep `first_seen`, increment `times_found`, overwrite the other columns, set `last_seen = now`. Then delete rows with `last_seen < now − 30 days`. Store datetimes as `dt.isoformat(timespec="seconds")` of UTC-aware datetimes.
  5. Report from all stored rows whose `first_video_at > cutoff`: `age_days = max(1, (now − first_video_at).days)`, `subs_per_day = subs / age_days` (or `None` when hidden). A row is NEW when its stored `first_seen` is less than `NEW_WINDOW_HOURS` (20 h) before `now` (strictly: exactly 20 h old is no longer NEW), whichever run first saw it; the header's `<M> new` counts the rows that carry the badge. Sort descending by subs per day, hidden last. Write `report_path` with `encoding="utf-8"`.
  6. Return `{"videos": unique video ids, "long": len(long_videos result), "big": len(big channels), "anomalies": anomalies found this run, "new": anomalies inserted for the first time this run (a per-run log figure, not what the report's NEW badge means), "reported": rows in the report, "quota_hit": bool}`.
- `main()`: logging to `BASE / "finder.log"` (FileHandler, `encoding="utf-8"`) and to the console, format `%(asctime)s %(levelname)s %(message)s`, level INFO. Key: `YT_API_KEY` from `read_lines(BASE / ".env")` (split each line on the first `=`; strip spaces and surrounding quotes from the value); missing → log an error naming the `.env` path, exit 1. Keywords: `read_lines(BASE / "keywords.txt")`; empty → log an error, exit 1. Call `run(keywords, BASE / "finder.db", BASE / "report.html", datetime.now(timezone.utc))` and log one ASCII line with every stat (a quiet quota no-op returns normally, so `main` logs its stats and exits 0). Any uncaught exception → `log.exception("run failed %s", error_reason(err))` (the short reason code only, never the error message; the traceback is kept), exit 1. Guard with `if __name__ == "__main__":`.

**SQLite schema (verbatim):**

```sql
CREATE TABLE IF NOT EXISTS anomalies (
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
)
```

**Report HTML:** one self-contained page, `<meta charset="utf-8">`, title `YouTube anomalies`, a header line `<N> anomalies, <M> new — generated <YYYY-MM-DD HH:MM> UTC`, one table with columns: Channel (link `https://www.youtube.com/channel/<id>`, title), Subs (thousands separator, or `hidden`), Subs/day (1 decimal, or `—`), First video (YYYY-MM-DD), Age (days), Videos, Found via (link `https://www.youtube.com/watch?v=<id>`, title, duration `H:MM`), First seen (YYYY-MM-DD), Times found. Rows first seen less than 20 hours before `now` get a `NEW` badge and a highlighted background (not only rows first seen in this very run: the task runs several times a day and each run rewrites the report); `<M>` is the number of those rows. A few lines of inline CSS; no JavaScript, no external resources.

- [ ] **Step 1: Write the failing tests** — create `test_finder.py` with exactly this content:

```python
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
    return urllib.error.HTTPError("https://example.invalid", code, reason, {}, io.BytesIO(body))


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


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python3.11 -m unittest -v`
Expected: ERROR — `ModuleNotFoundError: No module named 'finder'`.

- [ ] **Step 3: Implement `finder.py`** per the Interfaces, Behaviour, schema and report sections above. Start the file with a short docstring that tells the owner: the key lives in `.env` next to the script as `YT_API_KEY=...`; search phrases live in `keywords.txt`; output is `report.html` + `finder.db`; log is `finder.log`; it calls no LLM.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python3.11 -m unittest -v`
Expected: 8 tests, all `ok`, no warnings (a `ResourceWarning` about an unclosed database is a failure — close every connection).

- [ ] **Step 5: Create `keywords.txt`** with exactly this content:

```
# One search phrase per line. Lines starting with # are ignored.
# Each phrase uses up to 5 of the 100 daily search pages.
lofi hip hop
lofi
sleep music
deep sleep
relaxing music
ambient music
study music
focus music
meditation music
piano music
jazz
chill music
calm music
healing music
spa music
classical music
synthwave
deep house
phonk
music playlist
```

- [ ] **Step 6: Commit**

```bash
git add finder.py test_finder.py keywords.txt
git commit -m "feat: daily YouTube anomaly finder (search, checks, SQLite, HTML report)"
```

---

## Deployment (controller, after review — not dispatched)

1. Copy `finder.py`, `keywords.txt`, `test_finder.py` and `.env` to bee at `C:\Users\Ivan\niche_finder\` (outside OneDrive-synced folders, so the key is not uploaded anywhere).
2. On bee: `python -m unittest -v` in that folder (Python 3.12).
3. Register a daily Task Scheduler task "niche_finder" at 07:00, start-when-available, running `python.exe finder.py` in that folder.
4. Start the task once; check `finder.log` and `report.html`.
