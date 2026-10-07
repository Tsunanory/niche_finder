# Niche Finder v2 (table + filters) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the working finder (`finder.py`, 40 tests) into a table-first tool: music-category search, the owner's channel filters, a blacklist, a per-keyword funnel file, and an anomalies table sorted by a brightness score.

**Architecture:** Same single module. Search gets `videoCategoryId=10`. Videos are classified into five buckets per keyword (blacklisted / live_or_bad / wrong_length / qualified), channels are filtered (hidden subscribers, 200+ videos), anomalies are stored in SQLite and written as `anomalies.csv` (sorted by score) plus an appended `keywords.csv` (one funnel row per keyword per run). The HTML report and the NEW badge are deleted. A stale-run alert replaces silence when every run fails.

**Tech Stack:** Python stdlib only. Tests: unittest.

**Spec:** the owner's answers in chat on 2026-10-07, quoted below. `docs/superpowers/plans/2026-10-07-niche-finder-mvp.md` still describes everything this plan does not change.

## Owner decisions (2026-10-07, translated)

- Start with the Music category.
- Send, with the channel report, how many completely irrelevant videos each search phrase found, so phrases can be filtered. (Irrelevant = matches the blacklist; see below.)
- Channels with 200+ videos do not fit. Channels with hidden subscriber counts are dropped. Streams are of no interest: drop them.
- No separate report. There will be a table that results fall into, viewed for dynamics, sorted by how well a channel meets the criteria; a coefficient makes brighter anomalies stay on top. No RSS.
- Blacklist of keys: ambient, камины, дождь, jazz cafe, lofi girl.
- One interrupted run is fine because the next scheduled run goes on. If all scheduled runs keep failing, that is a problem.

## Global Constraints

- Python standard library only; must run on Python 3.11 and 3.12; tests run with `python3.11 -m unittest -v` from the project folder; every test passes with pristine output (no warnings, no stray log lines).
- Windows-safe: text files are read with `encoding="utf-8-sig"` and written with `encoding="utf-8"`; CSV files are written with `encoding="utf-8-sig"` and `newline=""` (so Excel shows Cyrillic); paths are built with pathlib from the `folder` argument or `BASE`.
- Log lines are ASCII-only and carry only counts, ids and reason codes: never keywords, titles or channel names.
- The API key is sent only as the `X-Goog-Api-Key` header; it never appears in a URL, log line or file. No LLM calls anywhere.
- Everything not mentioned in this plan stays exactly as it is, with its tests: search-error handling (errors after something was collected stop searching and keep the results; before anything was collected a quota error is a quiet no-op and any other error propagates), channel-check errors (stop and keep confirmed anomalies), per-item guards (`BAD_ITEM` items are skipped, never fatal), `videos`/`channels` list network errors propagate, 90-day cutoff, 1–4 h duration window (3600–14400 s inclusive), `SEARCH_WINDOW_HOURS = 24`, 5 search pages per keyword, 30-day row retention, `error_reason`, `oldest_upload`, `parse_duration`, `read_lines`, `stamp`, `api`.
- Search request: the existing parameters plus `videoCategoryId="10"` (constant `MUSIC_CATEGORY`).
- A channel is a candidate only if: subscribers ≥ 1000 AND its subscriber count is not hidden AND `video_count < MAX_VIDEOS` (`MAX_VIDEOS = 200`: 199 videos pass, 200 do not; a missing `videoCount` counts as 0). Hidden-subscriber channels are dropped and never stored.
- Streams are dropped: a video whose `liveBroadcastContent` is not `"none"` is never qualified.
- Blacklist: `blacklist.txt` next to `finder.py`, read with `read_lines`; matching is case-insensitive substring matching with `str.casefold()` on both sides. (1) A search phrase that contains any term is not searched. (2) A video whose title or channel title contains any term is "blacklisted": it is counted in the funnel and takes no further part, so its channel is never looked at because of it. The file is optional (missing file = empty blacklist).
- Outputs live in the run folder: `finder.db`, `anomalies.csv` (rewritten each run), `keywords.csv` (appended each run), `last_ok.txt`. There is no `report.html`, no NEW badge, no CSS or HTML code, no `import html`.
- Ponytail: the minimum code that meets this plan: no classes, no CLI flags, no config beyond the constants named here, no new files except `blacklist.txt`.

---

### Task 1: Filters, funnel and table

**Files:**
- Modify: `finder.py`, `test_finder.py`, `keywords.txt`, `.gitignore`
- Create: `blacklist.txt`
- Do not touch: `.env` (holds the real key: never print it, never commit it)

**Interfaces:**

```python
MUSIC_CATEGORY = "10"
MAX_VIDEOS = 200
AGE_FLOOR_DAYS = 7
STALE_HOURS = 30
# removed: NEW_WINDOW_HOURS, CSS, THEAD, ROW, import html, the HTML report code

def search_video_ids(keyword: str, published_after: str) -> Iterator[str]   # + videoCategoryId
def classify_videos(video_ids: list[str], blacklist: list[str]) -> dict[str, dict]   # replaces long_videos
def big_channels(channel_ids: list[str]) -> list[dict]
def score(subs: int, age_days: int, video_count: int) -> float
def cell(value) -> str
def hours_since_ok(folder: Path, now: datetime) -> float
def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime) -> dict
def main() -> None
```

**Behaviour:**

- `search_video_ids`: unchanged except the extra `videoCategoryId` parameter.
- `classify_videos(video_ids, blacklist)`: no API call for an empty list. Chunks of 50 → `api("videos", part="contentDetails,snippet", id=",".join(chunk))`. For each returned item, inside the existing per-item `BAD_ITEM` guard (items that raise are skipped and logged in the existing single INFO line "skipped %d videos with missing or invalid fields, first 10: ..."): `vid = str(v["id"])`, `snippet = v["snippet"]`, channel id `snippet["channelId"]`, title `snippet["title"]`. Bucket, in this precedence: `"blacklisted"` if any casefolded blacklist term is in `(title + " " + snippet.get("channelTitle", "")).casefold()`; else `"live_or_bad"` if `snippet.get("liveBroadcastContent", "none") != "none"` (no duration is read for these, so a live item without `contentDetails.duration` is classified, not skipped); else read `duration = parse_duration(v["contentDetails"]["duration"])` (a missing duration raises and the item is skipped as today) and bucket `"qualified"` if the duration is within the window, else `"wrong_length"`. Return `{vid: {"channel_id", "title", "duration", "bucket"}}` for every item that parsed (duration 0 for blacklisted and live ones). Items that raised are absent from the result.
- `big_channels`: as today, except: hidden-subscriber channels are dropped; channels with `video_count >= MAX_VIDEOS` are dropped; the returned dicts have the keys `channel_id, title, subs, video_count, uploads` (no `hidden`).
- `score(subs, age_days, video_count) = subs / max(age_days, AGE_FLOOR_DAYS) / math.sqrt(max(video_count, 1))` (growth speed, discounted by upload volume; the age floor keeps a day-old channel from jumping to the top).
- `cell(value) -> str`: `str(value)`, with a single quote prepended when the text starts with `=`, `+`, `-`, `@`, a tab or a carriage return (spreadsheet formula injection). Applied to every text cell written to a CSV (channel title, found video title, keyword).
- `hours_since_ok(folder, now)`: reads `folder / "last_ok.txt"` (an ISO timestamp). If the file is missing it creates it with `stamp(now)` (the first attempt starts the clock) and returns 0.0. Otherwise returns the hours between that timestamp and `now`.
- `run(keywords, blacklist, folder, now)`:
  1. `published_after` and `cutoff` as today. Drop every keyword that contains a blacklist term (count them as `skipped_keywords`). If no keyword is left: `log.error` one ASCII line, return the stats dict with `keywords: 0` (all other counts 0, `quota_hit` False, `stale` False). Copy and shuffle the remaining keywords (as today).
  2. Search keyword by keyword, collecting `found_by[keyword]` = ordered de-duplicated video ids. Register `found_by[keyword]` before reading its first page. The error handling is the existing handler, with these adjustments: "nothing collected" means no ids in any keyword; when the error is raised or handled, a keyword with no ids is removed from `found_by`, and a keyword that had ids is marked cut (its keywords.csv `cut` cell is `cut`). The quota no-op return is `{"keywords": 0, "skipped_keywords": n, "videos": 0, "qualified": 0, "big": 0, "anomalies": 0, "new": 0, "reported": 0, "quota_hit": True, "stale": <hours_since_ok(folder, now) > STALE_HOURS>}`. A quota no-op still writes nothing but `last_ok.txt` (created only if missing, by `hours_since_ok`): no `finder.db`, no CSV.
  3. `videos = classify_videos(all unique ids, blacklist)`. For each qualified video in order, remember the first one per channel (`video_id`, `title`, `duration`). `big = big_channels(list of those channels)`. The anomaly loop is unchanged (`oldest_upload`, channel-check error handling).
  4. Funnel rows, one per keyword left in `found_by`: `run_at` (`now` as `YYYY-MM-DD HH:MM`, UTC), keyword, `found` (ids for that keyword), then counts of those ids by bucket: `blacklisted`, `live_or_bad` (ids missing from `videos` count here), `wrong_length`, `qualified`; so found = the four counts; then `channels` (distinct channels of that keyword's qualified videos that are in `big`), `anomalies` (distinct channels of those that were confirmed as anomalies this run), `cut`. A video found by two keywords counts for both.
  5. SQLite `folder / "finder.db"`, `closing(...)` as today. New schema (verbatim below). If an `anomalies` table already exists without the `subs_first` column (the old v1 schema), `DROP TABLE anomalies` first: v1 rows are discarded and rediscovered later. Upsert as today, but `subs_first` is set only on insert and never changes; `subs` and the other columns update. Retention delete as today.
  6. `anomalies.csv`: all stored rows with `first_video_at > cutoff`, sorted by `(-score, -subs)` where `age_days = max(1, (now - first_video_at).days)` and `score = score(subs, age_days, video_count)`.
  7. `keywords.csv`: append the funnel rows; write the header only when the file does not exist yet.
  8. After both files are written, write `stamp(now)` to `last_ok.txt` (a successful run). Return `{"keywords": len(found_by), "skipped_keywords": n, "videos": unique ids, "qualified": qualified videos, "big": len(big), "anomalies": confirmed this run, "new": anomalies inserted for the first time, "reported": rows in anomalies.csv, "quota_hit": bool, "stale": False}`.
- `main()`: as today, plus: `blacklist = read_lines(BASE / "blacklist.txt")` when the file exists, else `[]`; call `run(keywords, blacklist, BASE, now)`; if the stats say `keywords == 0` → `sys.exit(1)`; log the existing "done:" line; if `stats["stale"]` → `log.error("no successful run for over %d hours", STALE_HOURS)` and `sys.exit(1)`. Update the module docstring: outputs are `anomalies.csv`, `keywords.csv`, `finder.db`, `finder.log`; mention `blacklist.txt`.

**CSV columns (exact names, this order):**

`anomalies.csv`: `score, channel, channel_url, subs, subs_first, videos, first_video, age_days, subs_per_day, found_url, found_title, found_hours, first_seen, last_seen, times_found`
- `score`: one decimal. `channel_url`: `https://www.youtube.com/channel/<id>`. `videos`: video_count. `first_video`: `YYYY-MM-DD`. `age_days`: as above. `subs_per_day`: `subs / age_days`, one decimal. `found_url`: `https://www.youtube.com/watch?v=<id>`. `found_hours`: `H:MM`. `first_seen`, `last_seen`: `YYYY-MM-DD HH:MM`.

`keywords.csv`: `run_at, keyword, found, blacklisted, live_or_bad, wrong_length, qualified, channels, anomalies, cut`

**SQLite schema (verbatim):**

```sql
CREATE TABLE IF NOT EXISTS anomalies (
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
)
```

**Data files (exact content):**

`keywords.txt`:
```
# One search phrase per line. Lines starting with # are ignored.
# Each phrase uses up to 5 of the 100 daily search pages.
relax
old songs
```

`blacklist.txt`:
```
# Terms you do not want, one per line. Matched anywhere in a text, ignoring case.
# A search phrase containing a term is not searched.
# A video whose title or channel name contains a term is dropped and counted as blacklisted.
ambient
камины
дождь
jazz cafe
lofi girl
# stems, so other Russian word forms match too
камин
дожд
```

`.gitignore`: add the lines `anomalies.csv`, `keywords.csv`, `last_ok.txt` (keep the existing lines).

- [ ] **Step 1: Write failing tests (TDD).** Keep helpers (`FakeAPI`, `http_error`, `video`, `channel`, `page`, `search_page`) and every existing test that is not listed below as changing. Add tests for these behaviours, each with the concrete assertions given:
  1. Search params include `videoCategoryId == "10"` (the existing exact-params test: replace its `assertNotIn("videoCategoryId", ...)` by this check).
  2. `classify_videos` buckets: a 2 h video → `qualified`; 30 min and 5 h → `wrong_length`; a live video without `contentDetails.duration` → `live_or_bad` (present in the result, no skip log); title `Rain Sounds` with blacklist `["rain"]`, channel title `Lofi Girl` with `["lofi girl"]`, and title `Дождь за окном` with `["дождь"]` → `blacklisted`; a blacklisted live video → `blacklisted`; a non-live item with no duration is absent from the result and logged in the existing skip line.
  3. `big_channels`: 999 subs dropped, 1000 kept; hidden dropped; 199 videos kept, 200 dropped; missing `videoCount` kept with `video_count == 0`; result dicts have no `hidden` key.
  4. A keyword containing a blacklist term is never searched (no search call with that `q`), `skipped_keywords == 1`; all keywords blacklisted → `run` returns `keywords == 0` and logs an ERROR; `main()` with all keywords blacklisted raises `SystemExit(1)`.
  5. Funnel: with two keywords whose results cover every bucket, `keywords.csv` has the exact expected rows; found equals the sum of the four bucket counts for every row; `channels` and `anomalies` are right; a video found by both keywords counts for both; a blacklisted video's channel id is never requested from `channels.list`.
  6. `keywords.csv` header is written once: after two runs there are two rows per keyword and one header line; the file starts with the UTF-8 BOM exactly once.
  7. `anomalies.csv`: exact header; with three channels whose subscriber order differs from their score order, rows are sorted by score; score cells match `score()`; a channel with 100 videos ranks below an otherwise equal channel with 4.
  8. Dynamics: run 1 stores subs 2500; run 2 (later `now`, subs 3100) → `subs` 3100, `subs_first` 2500, `times_found` 2, `first_seen` unchanged.
  9. A stored channel whose `first_video_at` is older than the cutoff is not in `anomalies.csv`; rows not refreshed for 30 days are deleted (existing retention behaviour, now checked through the CSV).
  10. `score()`: `score(20000, 30, 10)` ≈ 210.82 (`assertAlmostEqual`, places=2); `score(1000, 1, 1) == 1000 / 7`; `score(1000, 10, 100) == 10.0`.
  11. `cell()`: `=HYPERLINK("x")`, `+1`, `-1`, `@a` get a leading `'`; `Normal` is unchanged; a channel titled `=HYPERLINK("x")` appears with the leading `'` in `anomalies.csv`.
  12. No-op: a quota error on the first search creates no `finder.db` and no CSV; `last_ok.txt` is created with `stamp(now)` when missing; `stale` is False. With `last_ok.txt` = `now - 31 h` → `stale` True; with `now - 29 h` → False. A successful run writes `stamp(now)` to `last_ok.txt`. `main()` with a stale no-op raises `SystemExit(1)` and logs an ERROR containing "no successful run".
  13. Old schema: a `finder.db` holding the v1 `anomalies` table (with a `hidden` column and one row) → `run` succeeds, the old row is gone, the table has `subs_first`.
  14. `main()` works without a `blacklist.txt` file.

  Tests that change or go away: everything asserting `report.html`, NEW badges or `NEW_WINDOW_HOURS`; every use of `long_videos` (becomes `classify_videos`); every `run(keywords, db, report, now)` call (becomes `run(keywords, blacklist, folder, now)`); stats-dict expectations (new keys above); tests of hidden-subscriber rows. Rewrite them to the new behaviour; do not delete coverage that still applies (quota no-op, search-error handling, channel-check errors, malformed items, retention, `main()` failure log).

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python3.11 -m unittest -v`
Expected: failures/errors for the new behaviours (and import errors for removed names where tests reference them).

- [ ] **Step 3: Implement** `finder.py`, the two data files and `.gitignore` per the Behaviour section, deleting the HTML code.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python3.11 -m unittest -v` — all pass, pristine output; also `python3.11 -X dev -W error -m unittest` is clean.

- [ ] **Step 5: Commit**

```bash
git add finder.py test_finder.py keywords.txt blacklist.txt .gitignore
git commit -m "feat: table output, music filter, blacklist, per-keyword funnel"
```
End the commit message with the line `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.
