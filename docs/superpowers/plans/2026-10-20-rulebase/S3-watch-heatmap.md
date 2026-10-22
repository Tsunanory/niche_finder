# S3 — Watch-page atoms: "most replayed" heatmap, chapters, which track plays where

> **For agentic workers:** REQUIRED: superpowers (writing-plans → test-driven-development → verification-before-completion),
> ponytail:ponytail, task-observer. Paths: Global Constraint 0 of `01-master-plan.md` (`$ROOT`, `$PLAN_DIR`).

**Goal:** for the pilot pairs and then the replicable pair sample, read the public watch page anonymously (plain HTTP
GET from your own script — no browser, no login, no API) and extract the heatmap, chapters and the track titles at
minute 1 and at the heatmap peaks into `atoms_watch.csv` (§4.3).

**Covers prompt parts:** 1 (heatmap peaks, which track plays in minute 1 and at the peaks, tracks per video,
"engagement" = proxy for retention), 5 (data straight from public pages).

**Read first:** `01-master-plan.md`, `02-contracts.md` §1–§4.3 (pair rule and pilot pairs in §3),
`$ROOT/docs/2026-10-16-youtube-access-rule.md`.

## What the lead verified (2026-10-20, this Mac, plain curl, desktop Chrome UA, `Accept-Language: en-US,en;q=0.9`)
- `https://www.youtube.com/watch?v=jwtCme-Xpc8` → HTTP 200, `ytInitialPlayerResponse` present, no `google.com/sorry`;
  heatmap present as `macroMarkersListEntity` / `MARKER_TYPE_HEATMAP` (100 markers × 49,370 ms); chapter data present.
- From `macmini` the same GET gave HTTP 000 (no connection) — run on this Mac.
- A live stream had no heatmap — expected; young or low-view videos may have none → `heat_n = 0`.

## Access rules (hard)
- Anonymous GET with the headers above, no cookies (no cookie jar at all), no login, no browser, no API key.
- Pace: 1 page / 8 s ± 2 s jitter, one at a time. **Cap: 20 pages per UTC day until the lead sends `S3 full: <N>/day`**
  (owner decision 2). At every start count today's lines in `DATA_DIR/watch.log` so a restart never resets the cap.
  When today's cap is reached, stop and write the remaining count in the report; the lead restarts you another day.
  Never sleep or loop across days.
- Check `DATA_DIR/YT_STOP` before every request; on `google.com/sorry`, a consent wall (`consent.youtube.com`), 403 or 429
  write `YT_STOP` (Global Constraint 3) and stop. Never solve or route around a CAPTCHA.
- Store only the extracted fields (`DATA_DIR/watch/<id>.json`), never raw HTML. Each Bash call < 10 min (`run --max 60`).

## Sample (build it yourself from §2–§3; print the §3 expected values first)
1. `DATA_DIR/pilot_pairs.csv` — the 20 pilot videos (§3 pilot pairs; you are the one who writes this file). Fetch first.
2. `DATA_DIR/watch_sample.csv` — the 502 core pages of the §3 pair rule (replicable channels only), column `priority`
   (1 = pilot, 2 = other pairs in the 5 pilot lanes, 3 = all other pairs). No extra tier in wave 1.
Print the size per lane and priority before fetching.

## Files you own
- `rulebase/atoms/watch.py`, `rulebase/atoms/test_watch.py`, `rulebase/atoms/fixtures/watch/*.html` (small SYNTHETIC
  snippets you write that mimic the structure — not saved YouTube pages)
- outputs: `DATA_DIR/atoms_watch.csv`, `DATA_DIR/watch/*.json`, `DATA_DIR/pilot_pairs.csv`, `DATA_DIR/watch_sample.csv`,
  `DATA_DIR/watch.log`

## Tasks (expand into TDD steps in `$NOTES/S3-plan.md`)
1. **parser**: find `ytInitialData = ` / `ytInitialPlayerResponse = ` and decode with `json.JSONDecoder().raw_decode(html, i)`
   (no regex slicing); walk the objects for `markerType == "MARKER_TYPE_HEATMAP"`; chapters from player data
   (`chapteredPlayerBarRenderer` / `macroMarkersListRenderer`) else description timestamps. Tests on synthetic snippets:
   100 markers → peaks; no markers → `heat_n 0`; player chapters win over description lines.
2. **peaks and tracks** (§4.3): top-3 local maxima ≥ 2 markers apart, marker 0 skipped; `heat_intro_drop`; `track_at_60s`,
   `track_at_peak1/2`; `peak_track_is_first`. Tests with hand-made marker arrays and chapter lists.
3. **fetcher**: `watch.py run --max N` — pace, daily cap from the log, YT_STOP, stop rules, resume (skip ids already in
   `watch/`), one log line per page `utc_date video_id status bytes heat_n chapters_n`. Tests with a fake opener (no network).
4. **pilot**: the first real fetch is `run --max 1`; inspect its JSON and fix the parser if needed; only then the other
   19 pilot pages (today's cap). By-eye check 3 videos (do the peaks and track names make sense?) in the report.
5. **summary** (descriptive, n everywhere): share with a heatmap per lane, median `heat_intro_drop`, where peak1 sits
   (minute buckets / share of duration), how often the peak track is the first track, chapters per video — labelled
   "heatmap = relative replay intensity, proxy for retention, not retention".

## Done when
- `python3 -m unittest discover -s rulebase/atoms -p 'test_watch.py' -v` green;
- pilot fetched (or the stop reason written), `watch_sample.csv` ready with the remaining count;
- `$NOTES/S3-report.md` written.
