# niche_finder: context for a developer who knows nothing about the project

Read this file in full before your task. Every task prompt in this folder assumes you have. §8–§10 (worktree, way of working, interfaces) are rules, not advice.

## 1. What the program is

`niche_finder` is one Python script, `finder.py`, plus its tests `test_finder.py`. It searches YouTube for **"anomalies"**: young music channels that grow fast. The owner uses the results to find **non-obvious music niches that are taking off but are not yet crowded by creators**.

- Location: `/Users/tsunanory/Desktop/niche_finder`. It is a git repo. Branch `v2-table`, base commit **`9755c83`**. There is no remote.
- Language: Python **3.12** on the target machine. That machine is a Windows 11 PC the owner calls **"bee"**. The Mac this repo lives on has Python 3.14. Write code that runs on 3.12.
- **Standard library only.** No pip packages, ever.
- APIs: YouTube Data API v3, through the single function `api(endpoint, **params)` in `finder.py`. No LLM is called anywhere.
- The program is started by hand on bee, as an on-demand Windows task. It has no schedule. At most one complete run per 20 hours counts (`RUN_EVERY_HOURS`).
- Outputs:
  - `аномалии.xlsx`: an xlsx written by its own stdlib writer.
  - `finder.db`: a sqlite database.
  - `finder.log`.
  - A mirror of the workbook in a shared Google Sheet, written through an Apps Script web app (`sheets_webhook.gs`, URL and token in `.env`).

### Files in the repo (base 9755c83)

| File | What |
|---|---|
| `finder.py` | The whole program (~1300 lines). Its top docstring describes the pipeline. Read it. |
| `test_finder.py` | ~4200 lines, 346 tests, `unittest`. Fakes the API with class `FakeAPI` and runs `run()` in temp folders (`RunCase`). |
| `keywords.txt` | Fallback list of search phrases, one per line. A line starting with `#` is a comment. |
| `blacklist.txt` | Fallback keyword black list. The owner emptied it on 2026-10-09. |
| `tags_ta.txt`, `tags_white.txt` | What each tag of the black / white list of target audience ("ЦА") stands for. |
| `sheets_webhook.gs` | The Apps Script source. It finds a tab by a permanent key; an unknown key creates a new tab. |
| `watch.ps1` | Live view of a run on bee. |
| `docs/2026-10-09-search-cursor-arena-winner.md` | **The spec of the change you are building** (see §6). Untracked file: read it from this absolute path. |
| `arena_champ/` | These prompts, plus `spec_reference.py`: the spec's code, extracted verbatim and with the owner's decisions of §6a applied. Untracked. |

Run the tests with `python3 -m unittest test_finder` from the repo root. At base 9755c83, 344 pass and **2 fail**: `ShippedFilesTest.test_the_keyword_blacklist_has_*`. They still expect the old `blacklist.txt` terms, which the owner removed. This failure is known; task T0 fixes it. No other task touches `test_finder.py`.

## 2. What an anomaly is (settled, do not change)

A channel that:
- has 1000+ visible subscribers;
- posts long videos: 20+ minutes, music category, no Shorts, no live streams;
- is either
  - **young**: created < 90 days ago, or
  - **old with a first long video < 90 days ago**;
- has fewer than 270 long videos;
- is not on the black list of TA. That list covers India, Pakistan, Indonesia, the Philippines and Nigeria, matched by language, script and words; profile country is NOT used.

Score = subscribers / age in days / sqrt(long videos). Four Sheet tabs «Аномалии 1–4» split anomalies by young/old and ≤30 / <270 long videos. These definitions, the tabs, the black / white lists, the black list of channels and the crawl rules are **settled by the owner. Do not change them.** The one exception is the new «Дата добавления» column (§6a).

## 3. How a run works today (base 9755c83, `run()` in finder.py)

1. `main()` reads `.env` (API key; never print it). `load_lists()` reads the tab «Списки» of the Google Sheet:
   - column A: search phrases;
   - B: keyword black list;
   - C: TA black-list tags;
   - D: white-list tags;
   - E: black list of channels.

   If the Sheet cannot be read, it falls back to a cache, then to the files.
2. Phrases containing a black-listed term or a TA word are dropped.
3. **The 20-hour rule**: if a complete run happened less than 20 h ago, the run does nothing.
4. **Search stage**, the part being replaced:
   - The phrases are shuffled.
   - Then 24-hour windows are walked newest first: day 1 for every phrase, then day 2 for every phrase, and so on back to 90 days.
   - Each phrase-day calls `search.list` with:
     - `type=video, videoDuration=long, order=relevance, maxResults=50`;
     - `videoCategoryId=10` (Music), `regionCode=US, relevanceLanguage=en`;
     - `publishedAfter` / `publishedBefore` (exact RFC 3339 timestamps);
     - up to 5 pages (`MAX_SEARCH_PAGES`) via `nextPageToken`.
   - The stage stops at the first 429 / quota error. That always happens, because the daily search limit is 100.
5. `classify_videos()` calls `videos.list` with `part=contentDetails,snippet`. It sorts videos into buckets: `blacklisted`, `ta`, `live_or_bad`, `too_short`, `qualified`.
6. `big_channels()` calls `channels.list`. `check_channel()` reads each channel's long-video playlist (`playlistItems.list`, playlist id `"UULF" + uploads id[2:]`) and decides if it is an anomaly. Known young channels from earlier runs are re-checked every run (`RECHECK`).
7. One sqlite transaction writes:
   - `runs(run_at, complete)`;
   - `snapshots`: one row per anomaly per run;
   - `funnel`: one row per phrase per run, with columns `found, blacklisted, ta, live_or_bad, too_short, qualified, channels, anomalies, cut`.
8. **Crawl**: starting from the found channels, walk the "featured channels" graph (`channelSections.list`, 1 unit per channel, **no search quota**). Depth 4, at most 8000 units per run. Anomalies found this way are stored with the featuring channel as source («Найден через»). In the first real run the crawl opened 97 channels and found 1 anomaly: the graph is thin.
9. `write_table()` rebuilds the xlsx and pushes the Sheet. The tab «Фразы» (per-phrase funnel) has the columns:

   `Дата поиска | Фраза | Найдено видео | Чёрный список ключевиков | Чёрный список ЦА | Стрим или без данных | Короче 20 минут | Подошло | Каналов | Аномалий | Прервано`

## 4. Quotas: the core constraint

- **100 `search.list` calls per day per project.** One call = one page of up to 50 results. Google's limit name is `defaultSearchListPerDayPerProject`; a spent bucket answers HTTP 429.
- About 10,000 other units per day. `videos.list`, `channels.list`, `playlistItems.list` and `channelSections.list` cost 1 unit per call (up to 50 ids). Adding `part=statistics` to `videos.list` costs nothing extra.
- `search.list` returns `pageInfo.totalResults`, which Google calls an approximation, and `nextPageToken` when more pages exist.
- **Two things are unverified:**
  - whether a small, niche result set really ends (no `nextPageToken`), or Google pads it with loosely related videos;
  - whether one query over a 7-day window returns the same videos as seven 1-day queries.
- **Owner rule, CRITICAL:** nothing may spend the search quota unless the owner explicitly runs it. **You must never call the real YouTube API.** Do not run `finder.py` or `main()`, and do not open network connections. Do not read or print `.env`. Do not touch the Google Sheet. Do not ssh to bee. All testing uses fakes.

## 5. Why the change: the owner's goal and ideas

The owner hunts **non-obvious, rising, not-yet-crowded niches**. The search phrase list grew from 4 (relax, 60s, 50s, 70s) to **68**: the old 4 plus 64 niche-genre phrases such as "hurdy gurdy", "outlaw country", "pluggnb" and "dub techno". They are in Sheet column A, and `keywords.txt` mirrors them in the main folder.

Today's search wastes the quota:
- **Repeats.** Windows are computed from "now", so tomorrow's run re-reads most of today's days.
- **Empty searches.** A quiet phrase pays 1 search per day even for 0 videos.
- **No room.** 68 phrases need 68+ searches per day of history, so a run reaches only 1–2 days back. Which phrases run is decided by shuffle luck.

The owner's ideas, all to be honoured:
1. **Arch-anomaly (архианомалия)**: a phrase whose result set is *small*, and that small set still contains anomalies. It is especially interesting and should be flagged.
2. **Secondary channels**: favour phrases that feed the crawl, because the crawl costs no search quota.
3. **Few videos but many views** on a phrase is a good sign.
4. **key_score per phrase** in the tab «Фразы»: how many searches were made with the phrase, how many videos were found, the average views. These go after the column «Фраза» and before «Найдено видео».
5. **Rotation** of phrases, rather than every phrase every day.
6. **Suggest new phrases from the results.** Added later by the owner: build new phrase ideas from what the anomalies have in common.

## 6. The design being built: "search cursor"

Sixteen AI agents competed on this design. The winner is
**`/Users/tsunanory/Desktop/niche_finder/docs/2026-10-09-search-cursor-arena-winner.md`** (Russian):
- **Part A** (sections 1–10) is the owner-facing explanation.
- **Part B** (section 11) is the developer spec, with complete code and diffs against `finder.py`. Section line numbers: 11.1 constants ≈ line 320; 11.2 database ≈ 394; 11.3 functions and diffs ≈ 440; 11.4 core code ≈ 612; 11.5 database-side code ≈ 749; 11.6 funnel rows ≈ 979; 11.7 `run()` diff ≈ 1083; 11.8 tests ≈ 1278; 11.9 model ≈ 1304; 11.10 `check_windows.py` ≈ 1451.

The code of 11.1, 11.4, 11.5 and 11.6 is extracted into **`/Users/tsunanory/Desktop/niche_finder/arena_champ/spec_reference.py`**, verbatim except for the owner's decisions of §6a. It imports `FROM_SEARCH, MUSIC_CATEGORY, RUN_EVERY_HOURS, label, stamp` from `finder` at base. **Never edit that file.**

The spec code was written by another AI and tested only on fake data, on Python 3.11/3.13/3.14, against a copy of finder.py at 6326c18. The only later commit, 9755c83, emptied `blacklist.txt` and does not touch finder.py. **Treat the spec as a strong draft, not as truth.** Where it is wrong, fix it, and report each fix with a reason.

### The design in plain words

- **Cursor.** Each phrase remembers how far (which date) it has been read. A run reads only from the cursor to `now − 48 h`. YouTube indexes late; the 48 h is a guess. Windows of one phrase join without gaps or overlaps. The memory is rebuilt from the `funnel` table: new columns `window_from`, `window_to` and others.
- **Window sized to a page.** The next window length = `30 ÷ (videos per day of the phrase)`, rounded down to whole days, kept between 1 and 7.
  - Aim: one search reads the *whole* window.
  - 30 rather than 50 leaves room for bursts, so a burst does not need a second page.
  - A quiet phrase costs 1 search a week; a busy one is read daily.
  - Every window is read to its end, up to 5 pages for a multi-day window; nothing is dropped.
- **Probe.** A never-searched phrase first reads 30 days with at most 2 pages. If that is not the whole set, it continues day by day from the probe's start.
- **Wide phrases** (≥45 videos a day, or a one-day window not read to the end): read as a sample, only the newest day, 1 page. A second page comes from leftover quota (`DEEP_*`).
- **Queue instead of "random 10 a day".** All phrases that are due run, until 100 searches are spent.
  - Order = days waited × weight, where weight = sqrt(key_score) clamped to 0.5–2.
  - A new phrase ranks as if it had waited 3 days.
  - Ties are broken by a shuffle.
- **Catch-up.** A phrase that is behind reads longer windows: about 150 videos, at most 8 days. It never reads further back than 30 days.
- **key_score and the tab «Фразы»** grow from 11 to 27 columns: the spec's 26, plus «Дата добавления» (§6a).
  - Six cumulative columns go between «Фраза» and «Найдено видео»: Поисков всего, Видео всего, Видео с просмотрами, Просмотров в среднем, Просмотры к норме, key_score.
  - Nine per-run columns are added after «Прервано».
  - key_score compares each video's views with videos of the same age class (age-normalised, capped). It also rewards few videos per day.
- **Arch-anomaly flag.** The size of the result set must be known (Google ended it, or an "on topic" estimate). It must be ≤50 videos and ≤5 a day, and contain an anomaly channel never stored before. A "chance by luck" percentage (binomial) is shown next to the flag.
- **«Итоги 1–9»**: scorecard lines written to `finder.log` after each run, so the owner can judge the method after a week or a month.
- **`check_windows.py`**: a manual script that compares one multi-day window with the same days queried one by one. It spends ~8 searches per phrase, and only when the owner runs it.

### 6a. Owner decisions of 2026-10-09 (they override the spec text)

1. **The column `total_est` is cut.** It is not stored, not in `FUNNEL_V5`, not in `FUNNEL_COLUMNS` (32 columns, not 33), not in `funnel_rows`. `run()` does not keep `estimates`. `search_page` still returns `total`; `check_windows.py` uses it.
2. **«Рост видео за 2 недели» is renamed «Рост числа новых видео»**, so it is not confused with the views of the top video. Same function (`growth`), new header.
3. **A «Дата добавления» column ("date added") goes in every tab.** It is always a local date `YYYY-MM-DD`: `label(run_at)[:10]` in Python; the spreadsheet time zone in Apps Script. It is computed from data already stored, with no new table, except for «Списки».

   | Tab | Where the column goes | What the date is |
   |---|---|---|
   | «Аномалии 1–4», and the per-run sheets of the xlsx | the last column of `ANOMALY_HEAD` (before «Вкладки» in run sheets), width 14 | the channel's first `snapshots` row: `MIN(run_at)` per `channel_id` |
   | «Фразы» | right after «Фраза» (column 3; the tab has 27 columns) | the phrase's first `funnel` row: `MIN(run_at)` per keyword, old rows included |
   | «Подсказки» (T4) | right after «Подсказка» | the term's first `suggest_hits` row (kept 30 days) |
   | «Списки» (T8, Apps Script) | a «Дата добавления» column right after each of the 5 list columns | the day the script first read the item (the first run after the owner typed it); filled once, never overwritten |

## 7. Conventions (match them)

- Comments and docstrings: short, plain English words, explaining *why*. Log messages that the owner reads are in **Russian**.
- Top-level functions. No classes unless the existing code has them. No new abstractions, no config files, no new dependencies.
- Datetimes are timezone-aware UTC. Store ISO strings with `stamp()`. Use `label()` for display in local time.
- A malformed API item is skipped (`BAD_ITEM`), never fatal. Network errors are `NETWORK_ERRORS`.
- sqlite migrations only add (`ALTER TABLE ADD COLUMN`, `CREATE TABLE IF NOT EXISTS`). Old rows keep `NULL`.
- Tests: `unittest`, deterministic, with fixed seeds, never hitting the network. Name tests after the behaviour.

## 8. Parallel work: how the tasks fit

| Task | Owns (the only files it may create or edit) | Branch |
|---|---|---|
| T0 | `finder.py`, `test_finder.py` | `cursor/t0-finder` |
| T1 | `part_planner.py`, `test_part_planner.py`, `part_planner_NOTES.md` | `cursor/t1-planner` |
| T2 | `part_scores.py`, `test_part_scores.py`, `part_scores_NOTES.md` | `cursor/t2-scores` |
| T3 | `part_book.py`, `test_part_book.py`, `part_book_NOTES.md` | `cursor/t3-book` |
| T4 | `part_suggest.py`, `test_part_suggest.py`, `part_suggest_NOTES.md` | `cursor/t4-suggest` |
| T5 | `check_windows.py`, `test_check_windows.py` | `cursor/t5-check-windows` |
| T6 | `test_e2e_cursor.py` | `cursor/t6-e2e` |
| T8 | `sheets_webhook.gs`, `sheets_webhook.test.js` | `cursor/t8-lists-dates` |
| T7 (final) | everything: merges T0–T6 and T8 | `cursor/integration` |

Tasks T1–T3 may also add `spec_reference.py` to its branch root, **copied unchanged** from `arena_champ/`. Identical copies merge cleanly.

**Worktree rules for every task:**

1. **Detect existing isolation first.** Run, from wherever you were started:

   ```
   git rev-parse --git-dir; git rev-parse --git-common-dir; git branch --show-current
   ```

   If the first two paths differ, you are already in a linked worktree. Then just make sure the branch is the one named in the table and is based on `9755c83`: `git merge-base --is-ancestor 9755c83 HEAD`. Do not create another worktree.
2. **Otherwise create one** from the repo root:

   ```
   cd /Users/tsunanory/Desktop/niche_finder
   git check-ignore -q .worktrees && echo ignored   # must print "ignored" (it is in .git/info/exclude)
   git worktree add -b <branch> .worktrees/<task-id> 9755c83
   cd .worktrees/<task-id>
   ```

   Up to 8 tasks start at once and share one `.git`. If git says a lock file exists (`index.lock`, `packed-refs.lock`), wait 5 s and retry, up to 5 times. Never delete a lock file.
3. **Baseline.** Run `python3 -m unittest test_finder` in your worktree before changing anything. Expected: 346 run, 2 failures (the known `ShippedFilesTest` ones). Anything else: stop and report.
4. **Never edit files in the main folder** `/Users/tsunanory/Desktop/niche_finder` itself: another session works there. Read from it freely.
5. Create or edit only the files your task owns. Commit on your branch. Do not merge, rebase onto, or push to `v2-table`.

## 9. How you work (mandatory for every task)

### Test first (TDD)
- **New code** (T4, T5, T6, new functions anywhere):
  1. Write one small failing test.
  2. Run it and see it fail for the right reason. Keep the failure line.
  3. Write the minimal code.
  4. Run it and see it pass.
  5. Commit.
  6. Next behaviour.
- **Code taken from the spec** (T0, T1, T2, T3). The draft already exists, so test it from the *described* behaviour, not from the code:
  1. Write the test from the spec's words (Part A, the docstrings, the 11.8 list) and run it against the draft.
  2. If it passes, keep it.
  3. If it fails, decide whether the test or the draft is wrong. When the draft is wrong, keep the failing test, fix the draft minimally, and see it pass.
  4. Record the RED failure line and the fix in your NOTES or report.
  5. **A fix without a test that failed before it does not count.**
- Tests are deterministic. Seeded `random.Random`, fixed datetimes, no sleeps, no network. `finder.PAUSE = 0` whenever `finder.api` could be reached.

### Lazy on purpose (ponytail)
Climb this ladder, and stop at the first rung that holds:
1. Does the code need to exist at all?
2. Is it already in `finder.py`? Reuse `stamp, label, utc, read_lines, api, prepare, age_days, BAD_ITEM, NETWORK_ERRORS, log` and the existing test helpers (`FakeAPI, RunCase, video, channel, page, search_page, http_error, read_xlsx`).
3. Does the standard library do it?
4. Only then, the minimum code.

Rules:
- **No** new classes, frameworks, config files, CLI flags, options or abstractions that the task does not name.
- **No** "improvements" outside your task. No reformatting, renaming or refactoring of code you were not asked to touch.
- Shortest working diff. Fewest files: exactly the ones your task owns.
- Mark a deliberate simplification that has a known ceiling with `# ponytail: <ceiling>, <upgrade path>`.
- Tests: the smallest set that fails when the logic breaks. Not one test per line, no extra fixtures.

### Small commits
Commit after each green step: `<task-id>: <what now works>`, for example `t1: next_window sized to 30 videos`.

### Verify before you claim (no "should pass")
Before your final report:
1. Run the full test command of your task, fresh. Paste its last 5 lines into the report.
2. Run `git status --short`; it must show nothing uncommitted. Paste the output of `git log --oneline 9755c83..HEAD`.
3. **Self-review.** Re-read your task prompt top to bottom and list every requirement with ✅ done / ❌ not done, with a reason for each ❌. Report honestly: a ❌ with a reason is fine, a false ✅ is not.

Your last message is the report the task prompt asks for. Every number in it must come from a command you ran in this session.

## 10. Interfaces between tasks (exact; do not change them without a NOTES entry)

| Name | Signature / shape | Made by → used by |
|---|---|---|
| `search_page` | `(keyword, published_after, published_before, page_token=None) -> (ids: list[str], next_token: str \| None, total: int \| None)` | T0 → T0, T7 |
| `classify_videos` result | `{video_id: {"channel_id", "title", "duration", "bucket", "published_at": datetime \| None, "views": int \| None, "text": str (casefolded title + channel + description + tags), "tags": list[str], "channel_title": str}}` | T0 → T2 (`funnel_rows`), T4 |
| visit | `{"from": datetime, "to": datetime, "found": int, "exhausted": bool, "probe": bool, "cut": bool}` | T3 (`visit_of`) → T1 |
| `cursor_after` | `(visit) -> {"cursor": datetime, "length": int (days), "wide": bool, "cap": float (days)}` | T1 → T3, T0 |
| `plan_visits` | `(keywords, memory, weights, now, rng=random) -> [(keyword, from, to, probe: bool)]` | T1 → T0 |
| `pages_wanted` | `(days: float, probe: bool, wide: bool) -> int` | T1 → T0 |
| totals `t` | `{"run_at", "searches", "found", "views_n", "views_sum", "ratio_n", "ratio_sum", "ex_found", "ex_days", "best"}` | T3 (`phrase_rows`) → T2 (`key_score`, `phrase_rate`) |
| `key_score` / `weight_of` | `(t, typical: float) -> float` / `(score: float) -> float` | T2 → T3 |
| `growth` | `(history: [(window_to, core, days)], to: datetime) -> float \| ""` | T2 → T3 |
| `norms` / `ratio` | `(rows: [(age, views)]) -> {bucket: (cap, mean)}` / `(age, views, table) -> float \| None` | T2 → T0 (`run`) |
| `funnel_rows` | `(now, found_by, windows, stage, videos, big_ids, anomaly_ids, known, stopped, let_go, tables, prior) -> (rows, views, flagged)`; a row follows `FUNNEL_COLUMNS` | T2 → T0 |
| `search_memory` / `phrase_sheet_of` / `scorecard` | `(con) -> (memory, weights)` / `(con) -> ("Фразы", widths, [head, *rows])`, 27 cells a row / `(con) -> list[str]` | T3 → T0 |
| suggestions | `suggest_rows(videos, anomaly_ids, run_at)`, `suggestions(con, now, phrases, blocked)` (each dict also has `"added"`), `suggest_sheet_of(con, now, phrases, blocked)` | T4 → T7 |
| «Списки» JSON | the web app's answer to `{lists: [...]}` stays exactly `{keywords: [...], blacklist: [...], ta: [...], white: [...], channels: [...]}`: items only, no dates | T8 → `finder.load_lists` (unchanged) |
