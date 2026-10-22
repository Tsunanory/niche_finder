# S9 — Channel portraits, lane portraits and comparisons ("Rubik's cube" facets)

> **For agentic workers:** REQUIRED: superpowers (writing-plans → test-driven-development → verification-before-completion),
> ponytail:ponytail, task-observer. Paths: Global Constraint 0 of `01-master-plan.md` (`$ROOT`, `$PLAN_DIR`).

**Goal:** join every atom file that exists into one portrait per channel and per lane (§5), and answer the prompt's
comparison questions with six `compare.py` modes — always with `n`.

**Covers prompt parts:** 1 (compare sub-niches and channel types), 3 (portraits, keyword-similar channels, facet
intersections, axis combos that reinforce each other — the "Dudь principle"), feeds 4.

**Read first:** `01-master-plan.md`, `02-contracts.md` (all of §3–§6), then `$ROOT/analysis_inputs/niches_v2.py`
`feature_effect` / `season_effect` / `within_channel_length` (same-channel ±15-day comparison — reuse the idea, copy with
a source comment) and `$ROOT/docs/research-2026-10-12/topic-music.md` lines 400–410 (takeoff-vs-control lift method).

## Dependency
Your real run needs `DATA_DIR/atoms_meta.csv` from S1. Build and test everything on synthetic fixtures first. When the
file exists (check its mtime), run for real; if it does not exist when you are done, report "real run waiting" — the lead
will message you. Other atom files (`atoms_thumb.csv`, `atoms_autoframes.csv`, `atoms_watch.csv`, `atoms_frames.csv`,
`atoms_audio.csv`) are optional: use what exists, print each file's row count and mtime in the report, and mark facets
from them "provisional" (W2 re-runs).

## Files you own
- `rulebase/portraits/portrait.py`, `rulebase/portraits/compare.py`, `rulebase/portraits/test_portrait.py`,
  `rulebase/portraits/test_compare.py`
- outputs: `DATA_DIR/portraits/*.json`, `DATA_DIR/portraits_lane.json`, `DATA_DIR/portraits.csv`, `DATA_DIR/compare/*`

## Tasks (expand into TDD steps in `$NOTES/S9-plan.md`)
0. **replicable only for lanes and rankings** (§5): lane portraits and every ranked list use replicable channels; the
   all-channel numbers only as a labelled reference table. Lane object keys exactly as §5 (sums, `n_channels`,
   `n_hit_channels`, `n_channels_all`, `n.facets[k] = {videos, channels}`).
1. **portrait.py build** — §5 exactly: `facets` (eligible videos) and `facets_hit` (hit == 1 videos), `n` per leaf,
   coverage, the leaf definitions as written (vocal_share fallback order, per-video collapse of audio clips, static vs
   static_proxy never merged). `portrait.py build --lanes` writes `portraits_lane.json`. Tests on a 3-channel synthetic
   fixture: medians, shares with n, `null` when a source file is absent, a video with two axis tags counts in both.
2. **compare.py** — six modes, each writing the §5 file name, every cell with n:
   - `--lane L --split hit`: hit vs non-hit window videos of the same channels, facet by facet (pair rule of §3 for
     age-matching where a facet is video-level).
   - `--lane L --split channel`: channels with ≥ 5 window videos, top third vs bottom third by hit rate.
   - `--keywords`: group channels ACROSS lanes by title-token overlap (Jaccard ≥ 0.3 on lowercased title unigrams +
     bigrams, digits and a short stop-word list removed); per group, best channels vs the rest; print shared tokens.
     Titles are not in `atoms_meta.csv`: read them from `$ROOT/analysis_inputs/uploads-2026-10-15.jsonl` (read-only).
   - `--lanes a,b,c`: one column per lane, one row per facet (median, n channels, n videos) — e.g. the R&B sub-niches
     `bedroom_dark_rnb,coffee_neosoul_chill_rnb,rnb_slow_jams_90s,smooth_jazz_instrumental_rnb`.
   - `--intersections`: lane × season × function × mood pairs and triples with ≥ 20 window videos: hit rate, the lane
     baseline (overall 15.57 % for a combo without a lane), the best single tag's rate, `lift_over_best_single`, hit
     channels and independent units (a cross-channel `reuse_group` counts as ONE unit). Label `amplifies` only if lift > 0
     with n ≥ 20 and ≥ 2 independent units; rank the top-10 by (hit rate − baseline) among combos with ≥ 3 independent
     units; list `one_channel` / `two_channel` combos separately. Wilson 95 % interval on every rate.
   - `--facet-cross --lane L`: 2×2 hit tables for pairs of binary flags that exist (vocal_hint, title_has_year,
     has_chapters, red_share ≥ 0.30, has_text, static_proxy, static, premiere), cells under 20 skipped.
   Tests: a combo whose single tag already has the same rate is NOT `amplifies`; a combo carried by one channel lands
   in `one_channel`; two keyword-similar channels in different lanes land in one group; every printed rate has its n.
3. **real run** (0 network) once `atoms_meta.csv` exists: all portraits, `--lanes` for the R&B list above,
   `--split hit` and `--split channel` for `quiet_instrumental_reading`, `bedroom_dark_rnb`, `night_cozy_instrumental_jazz`,
   `cozy_indie_folk`, `--keywords`, `--intersections`, `--facet-cross` for the same four lanes. Copy the "Known limits"
   of §3 into the head of every compare file.

## Done when
- `python3 -m unittest discover -s rulebase/portraits -p 'test_portrait.py' -v` and `... -p 'test_compare.py' -v` green;
- portraits + compare files exist (or "real run waiting" is reported);
- `$NOTES/S9-report.md` written.
