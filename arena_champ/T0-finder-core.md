# Task T0: the search cursor inside finder.py (the critical path)

You are a senior Python developer. You know nothing about this project yet.
**Step 0: read `/Users/tsunanory/Desktop/niche_finder/arena_champ/00-CONTEXT.md` in full.** Its §8–§10 are rules.
Then read the top docstring and `run()` of `finder.py`, and the spec Part B (section 11) of
`/Users/tsunanory/Desktop/niche_finder/docs/2026-10-09-search-cursor-arena-winner.md`.

## Goal

Make `finder.py` work end to end with the search cursor of spec section 11. The spec code goes in verbatim at first, so the program is complete and tested. Tasks T1–T3 review the pure parts in parallel, and the integrator (T7) will swap their reviewed versions into your marker blocks. So:

- **Paste the spec code in marked blocks**, one block per part, with these exact markers. Each block ends with `# === end cursor: <name> ===`.
  - `# === cursor: planner (spec 11.4, part T1) ===`: `next_window, catch_up_days, cursor_after, pages_wanted, plan_visits`.
  - `# === cursor: scores and funnel rows (spec 11.4 + 11.5 growth + 11.6, part T2) ===`: `age_bucket, norms, ratio, phrase_rate, key_score, weight_of, chance, arch_base, is_archanomaly, growth, STOP_WORDS, TAIL_N, TAIL_HITS, FUNNEL_COLUMNS, phrase_words, holds_words, topic_end, funnel_rows`.
  - `# === cursor: phrase book and scorecard (spec 11.5, part T3) ===`: `fresh_totals, phrase_rows, typical_rate, visit_of, search_memory, phrase_sheet_of, scorecard, channel_lines`.
- **Do not refactor or "improve" the code inside the blocks.** If a test proves a real bug there:
  - fix it minimally;
  - mark the line `# T0-FIX: <reason>`;
  - list it in the report with its RED failure line.

## Files you own

`finder.py` and `test_finder.py`. Nothing else.

## Method (00-CONTEXT §9)

Go step by step in the order below. For each step:
1. Change or add the tests that describe the step's new behaviour, and see them fail.
2. Apply that step's spec change.
3. See all tests pass.
4. Commit: `t0: <step>`.

**Ponytail.** Reuse `FakeAPI` / `RunCase` and the existing helpers. Making the fake search date-aware is one small change: `search` answers from a list of `(video id, published_at)` per phrase, filtered by `publishedAfter` / `publishedBefore`, 50 per page, with a token. Keep it under ~40 lines; it is not a new framework.

## Steps

1. **Worktree and baseline**, as in 00-CONTEXT §8. Branch `cursor/t0-finder`.
2. **`search_page`** (spec 11.3).
   - Tests first: one page; a token passed on; `total` from `pageInfo`; a malformed item skipped.
   - Then replace `search_video_ids` with `search_page`. The request parameters stay exactly as today.
3. **Constants and database** (spec 11.1, 11.2).
   - Tests first: a base-schema `finder.db` gains the `FUNNEL_V5` columns and `video_views`; old rows keep NULL; running it twice is safe.
   - Then:
     - remove `SEARCH_WINDOW_HOURS`, `SEARCH_DAYS` and the old `MAX_SEARCH_PAGES`;
     - add the constants after `MUSIC_CATEGORY`, copied from `arena_champ/spec_reference.py`, not from the spec text: it already applies 00-CONTEXT §6a (no `total_est`, 27-column `PHRASE_HEAD`);
     - add the `statistics` / `defaultdict` imports, and drop `Iterator` if it becomes unused;
     - `SCHEMA` gains `video_views`; `prepare()` adds the `FUNNEL_V5` columns.
4. **`classify_videos`** (spec 11.3).
   - Tests first: the keys `published_at`, `views` and `text`, plus two keys the spec lacks, needed by T4: `"tags"` (a list of str) and `"channel_title"` (str). See 00-CONTEXT §10. A hidden view count gives `views=None`.
   - Then request `part=contentDetails,snippet,statistics` and add the keys.
5. **Paste the three marker blocks** verbatim from `arena_champ/spec_reference.py`: the spec plus the owner's decisions of 00-CONTEXT §6a (no `total_est`, 27-column «Фразы»). Write no tests for their internals: T1–T3 own those. Only check that `python3 -c "import finder"` works.
6. **`crawl`** (spec 11.3).
   - Tests first: seeds are 5-tuples `(channel_id, url, rank, young, roots)`; a new anomaly gives each root 1/len(roots) in `credit`.
   - Then the diff.
7. **`run()`** (spec 11.7). Write the run-level tests first, against the date-aware fake, and see them fail. Then apply the diff, **without `estimates`**: `total_est` is cut (00-CONTEXT §6a), so drop `estimates`, `stage["estimates"]` and the `total` capture in `read_page`. The tests, at least:
   - **New phrase:** a probe over `[now−48h−30d, now−48h]`, at most 2 pages. A sampled probe restarts day by day from its start.
   - **Mid phrase:** the next window is a catch-up window of up to 8 days, and the windows join with no gaps and no overlaps.
   - **Quiet phrase:** not searched again until its window (7 days) is due.
   - **Wide phrase:**
     - pass 1 reads only the newest day, 1 page;
     - a 2nd page comes from leftover quota;
     - no 2nd page when the last 24 h (this run included) already hold ≥80 searches.
   - **Budget:** at most `SEARCH_BUDGET` searches per run; the rest wait for the next run.
   - **The 20-hour pause** still holds, and a never-searched phrase lifts it.
   - **Idle run** (nothing due): no search, yet the recheck, crawl, table and a complete `runs` row still happen. The stats get `"idle": True`.
   - **429 on the 3rd search and on a 2nd page:** check the rows and `cut`; the window is redone next time; a probe returns to its start.
   - **«Фразы» tab:** 27 cells per row; «Дата добавления» (column 3) is the date of the phrase's first funnel row; the newest block lists every phrase active in 30 days.
   - **Arch-anomaly:** the row is flagged, sorted first in its run, and logged.
8. **`write_table`, `main`, `log_scorecard`** (spec 11.3).
   - Tests first: «Фразы» comes from `phrase_sheet_of`; `main` writes the «Итоги» lines; a missing database is silent; an idle run is not an error exit.
   - Then the diffs.
8a. **«Дата добавления» in the anomaly tabs** (owner decision, 00-CONTEXT §6a). It is not in the spec.
   - Tests first:
     - every row of «Аномалии 1–4» and of each per-run sheet ends its anomaly part with «Дата добавления»;
     - the value is the local date (`label(run_at)[:10]`) of the channel's first `snapshots` row;
     - a channel seen in 3 runs keeps its first date;
     - a row of before v4 still gets a date.
   - Then:
     - append `"Дата добавления"` to `ANOMALY_HEAD` and `14` to `ANOMALY_WIDTHS`;
     - in `write_table`, read `added = {channel_id: label(MIN(run_at))[:10]}` from `snapshots` once (`GROUP BY channel_id`) and put it in each snapshot dict as `s["added"]`;
     - `anomaly_row` appends `s["added"]`.
   - Run sheets stay `[*ANOMALY_HEAD, "Вкладки"]`, so the date sits before «Вкладки». The Apps Script needs no change for this: it takes the column count from the first row.
9. **Old tests** (spec 11.8). Remove the `SEARCH_DAYS` patch in `RunCase.setUp`.
   - About 50 old tests break, in four groups:
     - the cursor replaced day-by-day search;
     - new tables and columns;
     - «Фразы» now has 27 cells, the anomaly tabs 12;
     - new dict keys and 5-element seeds.
   - Rewrite each one to the **new intended behaviour**. Keep its coverage: a scenario that no longer exists becomes the closest real one. Example: "next day the search hits 429" becomes "next day the quiet phrase is not due: no search; recheck and crawl still run".
   - Also fix the 2 known `ShippedFilesTest` failures. The owner emptied `blacklist.txt` on 2026-10-09, so accept any list. Keep a test that a black-listed term still drops a video, using a list given in the test.
10. **Top docstring.** Replace the "Search:" bullet with plain words about:
    - the cursor, window sizing, the probe, the queue and the budget;
    - catch-up, wide phrases and their 2nd pages;
    - the "on topic" estimate and the arch-anomaly flag;
    - that a new phrase lifts the 20-hour pause;
    - the new «Фразы» columns and the «Дата добавления» column of every tab, under Outputs.
11. **Python 3.12**: no syntax newer than 3.12. Standard library only.

## Acceptance

- `python3 -m unittest test_finder`: 0 failures, 0 errors.
- `python3 -c "import finder"` prints nothing.
- No real API call anywhere.
- The marker blocks exist exactly as named. Every `T0-FIX` comes with the test that failed before it.

## Forbidden

- Running `finder.py` / `main()` for real.
- Network access, `.env`.
- The Google Sheet, bee, and the main folder's files.
- Changing the anomaly definition, the tabs «Аномалии 1–4» (except the «Дата добавления» column of step 8a), the black / white lists, the crawl rules beyond `roots` / `credit`, or `sheets_webhook.gs` (T8 owns it).

## Report (your last message; 00-CONTEXT §9 "Verify before you claim")

1. Branch, `git log --oneline 9755c83..HEAD`, `git status --short`.
2. Baseline counts, then final counts with the last 5 lines of the test run.
3. Rewritten old tests, one line each: old intent → new intent.
4. Every `T0-FIX`: reason and RED line.
5. Other deviations from the spec, with their reasons.
6. Self-review checklist (✅/❌ for every step and acceptance line).
7. Open questions.
