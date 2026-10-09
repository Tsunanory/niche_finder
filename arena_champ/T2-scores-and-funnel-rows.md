# Task T2: key_score, arch-anomaly, "on topic" estimate and funnel rows (review, test, fix)

You are a senior Python developer. You know nothing about this project yet.
**Step 0: read `/Users/tsunanory/Desktop/niche_finder/arena_champ/00-CONTEXT.md` in full.**
Then read these parts of `/Users/tsunanory/Desktop/niche_finder/docs/2026-10-09-search-cursor-arena-winner.md`:
- spec sections 5, 7 and 10 (Part A, Russian);
- 11.2 (the `funnel` columns table);
- 11.4 (the second half, from `age_bucket`);
- 11.5 (`growth` only);
- 11.6;
- 11.8.

## Goal

The owner cut the column `total_est` (00-CONTEXT §6a). `spec_reference.py` already has `FUNNEL_COLUMNS` with 32 names and no `total_est`; keep it that way.


Produce the reviewed, fully tested version of the **scoring part**: the views norms, key_score, the arch-anomaly test, phrase-growth, the "on topic" size estimate, and `funnel_rows`, which turns one run's results into rows of the `funnel` table. The spec gives draft code; prove it right or make it right. Task T0 pastes the same draft into `finder.py` in parallel, and the integrator will replace it with yours. **Keep the signatures and return shapes** unless a real bug forces a change; explain any change in NOTES.

## Files you own

- `part_scores.py`
- `test_part_scores.py`
- `part_scores_NOTES.md`
- `spec_reference.py`, copied unchanged from `/Users/tsunanory/Desktop/niche_finder/arena_champ/` into your branch root.

## What to build

`part_scores.py`:
- First line after the docstring: `from spec_reference import *  # TEMPORARY: names this part does not own; the integrator deletes this line`
- Constants it owns, values from spec 11.1 / 11.6: `SMALL_PER_DAY, SMALL_VIDEOS, ARCH_CHANCE, ARCH_PRIOR_RATE, ARCH_PRIOR_VIDEOS, ARCH_BASE_MIN, AGE_EDGES, MIN_REF, VIEW_CAP, K_VIEWS, K_DAYS, MIN_SCORED, SCORE_MAX, WEIGHT_MIN, WEIGHT_MAX, FUNNEL_COLUMNS, STOP_WORDS, TAIL_N, TAIL_HITS`.
- Functions: `age_bucket, norms, ratio, phrase_rate, key_score, weight_of, chance, arch_base, is_archanomaly, growth, phrase_words, holds_words, topic_end, funnel_rows`.

Pure functions only: no database, no API, no logging.

## Key semantics (the owner's words, keep them)

- **key_score** answers "few videos, but many views". 1.00 is a typical phrase; higher is more interesting. A video's views are compared only with videos of the same age class:
  - age classes `<3, 3–5, 5–9, 9–16, ≥16` days;
  - a class needs ≥30 videos to have a norm;
  - a giant counts at most 10× the class median.
  - Norms are kept separate for "read whole" and "sampled" result sets.
  - Shrinkage: 10 pseudo-videos at the norm and 3 pseudo-days at the typical rate.
  - Clamp to 0.1–10. Fewer than 3 scored videos → exactly 1.00.
  - `weight_of = sqrt(score)` clamped to 0.5–2. It only moves the queue order.
- **Arch-anomaly**, the owner's rule taken almost literally. A row is flagged when **all** of these hold:
  - the result-set size is known (`core` is not None: Google ended it, or the "on topic" estimate);
  - `core ≤ 50` and `core / days ≤ 5`;
  - it contains ≥1 anomaly channel that no earlier run stored ("fresh").
  - `chance` = P(X ≥ k), X ~ Binomial(core, base), is the "chance by luck". It is shown next to the flag. It filters only if `ARCH_CHANCE < 1` (default 1.0 = no filter).
- **"On topic"**: if Google never ended a result set (padding), estimate its size as the number of videos holding all the phrase's words, when the relevant ones visibly ran out (`topic_end`). The word test is used **only** for statistics, never to stop reading.
- **`funnel_rows`**: one row per phrase per run in `FUNNEL_COLUMNS` order.
  - A new anomaly found by k phrases gives each of them 1/k.
  - When the channel check stopped early (`stopped`), the window is rolled back: `stop = start`. A probe in that state leaves no row.
  - First-page versus later-page new anomalies (`head_new`, `deep_new`).
  - `video_views` rows, each with a `full` flag.

## Method (00-CONTEXT §9)

1. Copy the spec draft into `part_scores.py` and commit it as `t2: spec draft`.
2. Then take one behaviour at a time:
   - write its test from the spec's *words*: Part A sections 5 and 7, the docstrings, the 11.8 list, and the semantics above;
   - run it against the draft;
   - if the draft is wrong: keep the failing test, fix minimally, see it pass, and record the RED line in NOTES;
   - commit.

**Ponytail.** Build the `funnel_rows` inputs with one small helper that returns plain dicts. No fixture classes.

## What to verify (write tests)

`test_part_scores.py` starts with `import part_scores as M` and uses only `M.<name>`. Cover:

1. `norms` / `ratio`:
   - the mean ratio of a class is exactly 1;
   - 29 videos → no norm, and `ratio` returns None;
   - a giant is capped at 10× the median;
   - a median of 0 → no norm.
2. `key_score`:
   - reproduce the spec section 5 examples: "hurdy gurdy" ≈ **3.14**, the noisy phrase ≈ **0.50**, 2 videos → **1.00**. Derive the inputs from the text; if the text's numbers do not reproduce, say so in NOTES with your computed values;
   - no typical rate → 1.00;
   - clamps at 0.1 and 10;
   - `weight_of` bounds.
3. `chance`, `arch_base`, `is_archanomaly`:
   - spec section 7 numbers at p = 0.08: 2 in 12 ≈ 25 %, 3 in 12 ≈ 6.5 %, 3 in 35 ≈ 54 %, 6 in 35 ≈ 6 %;
   - by default a small set with a fresh anomaly is flagged; with `ARCH_CHANCE = 0.2` only unlikely ones are;
   - a known channel gives no flag; an unknown size gives no flag;
   - the boundaries 50 videos and 5 a day; zero days.
4. `topic_end`:
   - real hits first and padding after → the size;
   - no hit → None;
   - hits in the tail → None;
   - one stray hit in the last 20 is allowed, two are not;
   - fewer than 40 results → None.
5. `holds_words` / `phrase_words`:
   - all words needed;
   - stop words ("playlist", "music", "songs", "mix", ...) are dropped;
   - a word must be ≥3 letters;
   - the known miss "12 string guitar" ≠ "twelve string guitar" is documented by a test.
6. `growth`: double → 2.0; a period under 10 days → ""; under 30 videos → ""; from zero → 99.
7. `funnel_rows`, with hand-built inputs:
   - shares 1/k;
   - a channel known before is not new and gives no flag;
   - the rollback when `stopped`; a probe in that state has no row;
   - views only for rows that are not rolled back;
   - norm chosen by reading kind (`tables[1]` versus `tables[0]`);
   - padding: size 6 by "on topic", an anomaly among the padding is not counted, two fresh among the six → flag;
   - no on-topic video → no size; a cut → no size;
   - `arch_luck` stored with the flag;
   - first page versus later pages: a channel already on page 1 is not "new" on page 2;
   - the row has exactly `len(FUNNEL_COLUMNS)` values (32), in that order, with no `total_est`.

## Review checklist (answer in NOTES)

- Is `chance` numerically safe for n up to 50 and p down to 0.01? It must not overflow, and the result must stay in [0, 1].
- Is `key_score` monotonic the way the owner wants? More views → higher; more videos a day → lower, with the effect capped at ×2 (`max(rate, typical/4)`).
- `funnel_rows` with an empty `found_by`, with ids missing from `videos`, and with `published_at` None.
- `holds_words` uses substring matching. Give two false positives in NOTES. Do not change the behaviour: it only feeds statistics.

## Acceptance

- `python3 -m unittest test_part_scores` passes.
- NOTES contains:
  - (a) bugs found, each with its fix;
  - (b) any signature or behaviour changes;
  - (c) the checklist answers;
  - (d) whether the spec's example numbers reproduce;
  - (e) open questions.

## Forbidden

Editing any file not listed above. Network. `.env`. The main folder.

## Report (your last message; 00-CONTEXT §9 "Verify before you claim")

- Branch, `git log --oneline 9755c83..HEAD`, `git status --short`.
- The last 5 lines of `python3 -m unittest test_part_scores`.
- A NOTES summary with RED lines.
- The self-review checklist (✅/❌).
