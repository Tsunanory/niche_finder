# Task T3: the phrase book (memory from the database), the tab «Фразы» and the «Итоги» scorecard

You are a senior Python developer. You know nothing about this project yet.
**Step 0: read `/Users/tsunanory/Desktop/niche_finder/arena_champ/00-CONTEXT.md` in full.**
Then read these parts of `/Users/tsunanory/Desktop/niche_finder/docs/2026-10-09-search-cursor-arena-winner.md`:
- spec sections 5 and 9 (Part A, Russian);
- 11.1 (`FUNNEL_V5, PHRASE_HEAD, PHRASE_WIDTHS, ACTIVE_DAYS, NARROW_PER_DAY`);
- 11.2;
- 11.5;
- 11.8.

Also read in `finder.py`: `SCHEMA`, `prepare()`, `write_table()`, `label()`, `stamp()`, `FROM_SEARCH`.

## Goal

Produce the reviewed, fully tested version of the **database side** of the cursor:
- rebuild each phrase's memory (cursor, window length, wide flag, cap) and its key_score weight from the `funnel` table;
- build the 27-column tab «Фразы»: the spec's 26 plus «Дата добавления» (00-CONTEXT §6a);
- write the «Итоги 1–9» lines the owner reads in `finder.log`.

Task T0 pastes the spec draft into `finder.py` in parallel, and the integrator will replace it with yours. **Keep signatures and return shapes** unless a real bug forces a change; explain any change in NOTES.

## Files you own

- `part_book.py`
- `test_part_book.py`
- `part_book_NOTES.md`
- `spec_reference.py`, copied unchanged from `/Users/tsunanory/Desktop/niche_finder/arena_champ/`.

## What to build

`part_book.py`:
- First line after the docstring: `from spec_reference import *  # TEMPORARY: names this part does not own (cursor_after, key_score, weight_of, growth, constants); the integrator deletes this line`
- Constants it owns, copied from `spec_reference.py` (spec 11.1 with 00-CONTEXT §6a applied: no `total_est`, 27 columns): `FUNNEL_V5, PHRASE_HEAD, PHRASE_WIDTHS, ACTIVE_DAYS, NARROW_PER_DAY`, and `VIDEO_VIEWS_SQL`, the `CREATE TABLE IF NOT EXISTS video_views ...` text from spec 11.2.
- A helper `prepare_v5(con)`. On top of the base `finder.prepare(con)`, it adds the `FUNNEL_V5` columns and the `video_views` table. The integrator will merge it into `prepare()`.
- Functions from spec 11.5: `fresh_totals, phrase_rows, typical_rate, visit_of, search_memory, phrase_sheet_of, scorecard, channel_lines`.

## Key semantics

- `phrase_rows`:
  - reads `funnel` rows that have a window (rows from before this version are skipped), oldest first;
  - keeps running totals per phrase: `searches, found, views_n, views_sum, ratio_n, ratio_sum`;
  - `ex_found` / `ex_days` count only visits whose size is known (`core` not NULL);
  - `best` is the highest videos-a-day of any window.
- `typical_rate`: the median videos-a-day over phrases visited in the last 30 days that have a known size.
- `search_memory` → `(memory, weights)`, where `memory[k] = cursor_after(visit_of(newest row of k))` and `weights[k] = weight_of(key_score(totals, typical))`.
- `phrase_sheet_of(con)` → `("Фразы", PHRASE_WIDTHS, [PHRASE_HEAD, *rows])`. Every row has exactly 27 cells.
  - Column 3 is «Дата добавления»: the local date (`label(run_at)[:10]`) of the phrase's first `funnel` row, old pre-v5 rows included. `spec_reference.py` already does this; keep it.
  - Columns 4–9 are cumulative up to that row (Поисков всего, Видео всего, Видео с просмотрами, Просмотров в среднем, Просмотры к норме, key_score).
  - Columns 10–18 are the old per-run funnel; columns 19–27 are the new per-run figures.
  - The newest run's block also lists every phrase visited in the last 30 days but not searched in that run: «Поисков в запуске» 0, with its all-time figures.
  - Sort order: newest run first. Inside a run: arch-anomalies first (the least likely by luck higher), then key_score high to low, then phrase.
  - `label()` formats dates.
- `scorecard(con)` returns the «Итоги 1–9» lines, in Russian, as in spec 11.5 / section 9. `channel_lines` feeds lines 7 and 8 from `snapshots`.

## Method (00-CONTEXT §9)

1. Copy the spec draft into `part_book.py` and commit it as `t3: spec draft`.
2. Then take one behaviour at a time:
   - write its test from the spec's *words* (Part A sections 5 and 9, the docstrings, the 11.8 "база" list) and run it against the draft;
   - if the draft is wrong: keep the failing test, fix minimally, see it pass, and record the RED line in NOTES;
   - commit.

**Ponytail.** One helper `add_row(con, run_at, keyword, **cells)` inserts a `funnel` row with defaults. Nothing more.

## What to verify (write tests)

`test_part_book.py` starts with `import part_book as M`, and also `import finder` for `prepare`, `stamp`, `label`. Use in-memory or temporary sqlite only. Build rows with a small helper that inserts `funnel` rows the way `funnel_rows` would. Cover:

1. **Migration.** A base-schema database (`finder.prepare`) with old `funnel` rows, then `prepare_v5`:
   - the columns are added and old rows hold NULL;
   - `phrase_rows` skips the old rows;
   - `phrase_sheet_of` still builds, and old rows get empty new cells;
   - running it twice is safe.
2. **`phrase_rows` totals.** Running sums are correct across several runs and phrases. `ex_found` / `ex_days` count only rows with `core`; `best` is the maximum rate.
3. **`typical_rate`.** Median; the 30-day activity window; nothing known → 0.0.
4. **`search_memory`.** The memory equals what `cursor_after` gives for the newest row of each phrase. Weights come from key_score.
5. **`phrase_sheet_of`.**
   - 27 cells in every row; the head equals `PHRASE_HEAD`;
   - «Дата добавления» = the first funnel row's date, the same on every row of the phrase, also on its unsearched rows;
   - the newest block holds every phrase active in 30 days, including unsearched ones with 0;
   - arch rows first and sorted by luck; then key_score; then phrase; the newest run first;
   - average views are rounded; an empty `views_n` gives None;
   - «Выдача целиком» shows "да" / "по теме" / "нет" correctly;
   - «Рост числа новых видео» (the last column, renamed by the owner from «Рост видео за 2 недели») comes from `growth`.
6. **`scorecard`.**
   - On an empty database it returns [].
   - With crafted data, lines 1–9 appear with the right numbers. Check at least lines 1, 2, 3, 4 and 9 numerically.
   - Line 6 appears only when a third of the phrases is ≥3.
   - Lines 7 / 8 come from `snapshots`.
   - It never raises on NULLs.
7. **`channel_lines`.** Channels first seen 14–28 days ago and seen again; growth ≥30 %; the «*» rule (subscribers above top views); the crawl share.

## Review checklist (answer in NOTES)

- Performance: `phrase_rows` reads the whole `funnel` table on every call, and `scorecard` calls it twice. That is ~18,000 rows a year. Do not optimise. Add one line to `part_book.py`: `# ponytail: full scan of funnel per call, ~18k rows/year; add a run_at index or a cache when a run takes >2 s here`.
- Do the cumulative columns on old rows really never change? Only key_score (col 8) "floats", as the spec says.
- Time zones: `label()` uses local time. Check that ordering uses the ISO `run_at`, not the labels.
- The 27-cell invariant for every path, including the phrases added for being unsearched.

## Acceptance

- `python3 -m unittest test_part_book` passes.
- NOTES contains:
  - (a) bugs found, each with its fix;
  - (b) any signature or behaviour changes;
  - (c) the checklist answers;
  - (d) open questions.

## Forbidden

Editing any file not listed above, including `finder.py`. Network. `.env`. The main folder.

## Report (your last message; 00-CONTEXT §9 "Verify before you claim")

- Branch, `git log --oneline 9755c83..HEAD`, `git status --short`.
- The last 5 lines of `python3 -m unittest test_part_book`.
- A NOTES summary with RED lines.
- The self-review checklist (✅/❌).
