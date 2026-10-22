# S1 — Metadata atoms and axis word lists ("arteries")

> **For agentic workers:** REQUIRED: superpowers (writing-plans → test-driven-development → verification-before-completion),
> ponytail:ponytail, task-observer. Paths: Global Constraint 0 of `01-master-plan.md` (`$ROOT`, `$PLAN_DIR`).

**Goal:** turn the stored 2026-10-15 uploads into `atoms_meta.csv` (exact §4.1 columns) and the axis vocabulary file
`axes.json` (§6). This is the fastest piece; S9 (portraits) waits for your CSV — finish the real run early.

**Covers prompt parts:** 1 (length, tracks per video, vocal hint, title atoms), 3 (season / function / mood axes).

**Read first:** `01-master-plan.md`, `02-contracts.md` §1–§4.1 and §6, then (all under `$ROOT`, read-only):
- `analysis_inputs/niches_v2.py` — `season_of` (line ~95, title-only regexes, emits `valentine` → you emit `valentines`),
  `FEATURES`, `PROFANE` and the timestamp regex in `analysis_inputs/niches.py:27` — copy what fits, with a source comment.
- `analysis_inputs/lanes_equal_2026_10_16.py` — window/hit arithmetic only (NOT its lane source).
- `docs/niche-analysis-2026-10-16/methodology.md` — the verified rules and the 633/4,066 baseline.
- `docs/2026-10-15-top-niches-v2-details.md` lines 172–251 (season and length tables) — its metric definitions at
  lines 17–36 ("settled", "hit at any age", "any category") are superseded by `02-contracts.md` §3: do not use them.
- `docs/research-2026-10-12/topic-music.md` lines 202–311 (a closed-list questionnaire of audio/format/visual fields) —
  reuse its field names where they fit your columns.

## Files you own
- `rulebase/atoms/meta.py`, `rulebase/atoms/test_meta.py`, `rulebase/atoms/axes.json`, `rulebase/atoms/test_axes.py`
- output: `DATA_DIR/atoms_meta.csv`

## Tasks (expand into TDD steps in `$NOTES/S1-plan.md`)
1. **inputs.** `meta.py build` reads `uploads-2026-10-15.jsonl` + `classification-272.csv` (lane = `decision_group`, plus
   `canonical_niche`, `target_status`, `content_origin_label`) + `labels-2026-10-15.json` (only `vocal`, `persona`). Never
   `niche_canon-*.json`. First thing it prints: the §3 expected values; it exits 1 if any differs.
2. **row atoms.** Exactly the §4.1 columns and definitions. Tests (synthetic rows, made-up ids): float age; hit `""`
   outside 7–30 d and for age < 0; category "10" as string; `premiere` from a non-null `live`; `track_count` counts
   `0:00 / 12:34 / 1:02:03` lines at line start only when the first is `0:00` and there are ≥ 3, ignores `12:34 PM` and
   years; `title_template` maps "Vol.51" and "Vol.7" to the same string; null `likes` → `""`; no raw title column.
3. **axes.** `axes.json` = `{"season": {tag: [words…]}, "function": {…}, "mood": {…}}` with every §6 tag (US holidays
   included: mlk_day "MLK", "Martin Luther King"; juneteenth; black_friday; christmas_eve …). Whole word, case-insensitive,
   multi-word phrases. Tests: "Santana" ≠ santa, "Carolina" ≠ carol, "fall asleep" → sleep (not autumn), "fall vibes" →
   autumn, "Christmas 1950 at the Grand Hotel" → christmas, "4th of July" → july_4th, a description-only "reading" does NOT
   tag the video (titles only).
4. **real run** (0 network). Report: the §3 expected values as printed, rows written, per-lane counts (videos / eligible /
   window / hits), share of window videos with each axis tag (top 15 with n), share with chapters per lane.

## Done when
- `python3 -m unittest discover -s rulebase/atoms -p 'test_meta.py' -v` and `... -p 'test_axes.py' -v` green;
- `DATA_DIR/atoms_meta.csv` written atomically and the expected values matched;
- `$NOTES/S1-report.md` written (format in `01-master-plan.md`).
