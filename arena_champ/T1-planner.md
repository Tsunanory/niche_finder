# Task T1: the planner (cursor, window size, queue): review, test, fix

You are a senior Python developer. You know nothing about this project yet.
**Step 0: read `/Users/tsunanory/Desktop/niche_finder/arena_champ/00-CONTEXT.md` in full.**
Then read spec sections 3, 4, 6 (Part A, Russian) and 11.4 and 11.8 of
`/Users/tsunanory/Desktop/niche_finder/docs/2026-10-09-search-cursor-arena-winner.md`.

## Goal

Produce the reviewed, fully tested version of the **planner**: the pure functions that decide which phrase is searched, over which dates, and how many pages. The spec gives draft code; your job is to prove it right or make it right. Task T0 is pasting the same draft into `finder.py` in parallel, and the integrator will replace that draft with your version. So **keep the signatures and return shapes of the spec** unless a real bug forces a change. If you change one, explain it in your NOTES file.

## Files you own

- `part_planner.py`
- `test_part_planner.py`
- `part_planner_NOTES.md`
- `spec_reference.py`, copied unchanged from `/Users/tsunanory/Desktop/niche_finder/arena_champ/` into your branch root.

## What to build

`part_planner.py`:
- First line after the docstring: `from spec_reference import *  # TEMPORARY: names this part does not own; the integrator deletes this line`
- Then the constants this part owns, values from spec 11.1: `SEARCH_BUDGET, INDEX_LAG_HOURS, FIRST_WINDOW_DAYS, PROBE_PAGES, MIN_WINDOW_DAYS, MAX_WINDOW_DAYS, MAX_SEARCH_PAGES, PAGE_FILL, CATCH_UP_VIDEOS, MAX_CATCH_UP_DAYS, MAX_LAG_DAYS, DUE_SLACK_HOURS, SPLIT_DAYS, WIDE_FOUND, DEEP_PAGES, DEEP_MAX, DEEP_UNTIL, NEW_PRIORITY`.
- Then the functions: `next_window, catch_up_days, cursor_after, pages_wanted, plan_visits`. Start from spec 11.4.

Keep the module free of I/O: no database, no API, no logging calls. `random` is passed in as `rng`.

## Method (00-CONTEXT §9)

1. Copy the spec draft into `part_planner.py` and commit it as `t1: spec draft`.
2. Then take one behaviour at a time from the list below:
   - write its test from the spec's *words* (Part A sections 3 and 6, the docstrings, the 11.8 list), not from the code;
   - run it against the draft;
   - if it fails because the draft is wrong: keep the test, fix minimally, see it pass, and record the RED line in NOTES;
   - commit.

**Ponytail.** The walk and invariant tests need a tiny fake world: one function `videos_in(a, b)` from a seeded list of publish times. No classes. Do not add helpers that the tests do not use.

## What to verify (write a test for each)

`test_part_planner.py`, with `unittest`, starts with `import part_planner as M`. Use only `M.<name>`, so the integrator can switch the import to `finder`. Cover:

1. `next_window` (spec 11.8 list): 30 videos in 1 day → 1; 13 → 2; 5 → 6; 0 videos → 7; not read to the end → 1; 45 → 1; zero days → 1.
2. `cursor_after`:
   - a window read to the end → cursor at its end;
   - a sampled probe, and a cut probe → back to the start, 1 day at a time;
   - a probe read to the end → at its end;
   - a multi-day window not read to the end → from its start, length 1, cap 1;
   - an error (cut) → from the start, same length, not longer;
   - `cap` of about 150 videos, between 2 and 8 days;
   - an empty window → 7 days, cap 8;
   - a 1-day window not read to the end → at its end, `wide`;
   - 44 videos a day is not wide, 45 is;
   - a zero-length window is not wide.
3. `plan_visits`:
   - a new phrase gets the probe `[now−48h−30d, now−48h]`;
   - a phrase not yet due is skipped, with the 4-hour slack;
   - nothing older than 30 days is read;
   - the window is never longer than `cap`;
   - a wide phrase jumps to the newest day (≤1.25 days back);
   - order = waited days × weight; a duplicate phrase is planned once;
   - ties are shuffled through `rng` (deterministic with a seeded `random.Random`).
4. **Walk simulations.** One phrase, many runs, with a fake "world" giving the true number of videos per window. Feed each visit back through `cursor_after`. Check:
   - 280 videos a day with pauses of 36 h or 48 h: 1-day windows, ≤2 pages, never stuck;
   - 20 a day, run every 3 days: windows up to 7 days, catches up, no gaps;
   - 30 a day every 3 days: 5-day windows, catches up in ~15 runs;
   - 40 a day every 5 days: falls behind, and the let-go days are counted;
   - a 40-day pause: reads from 30 days back.
5. **Invariants**, as one property-style test over many seeded random runs (≥500 runs, pauses 20 h to 6 days, rates 0.2 to 300 a day):
   - windows of one phrase never overlap;
   - gaps appear only when the 30-day limit lets days go (count them);
   - no window is longer than 8 days;
   - pages ≤5;
   - the same window is never taken again from the same start more than once in a row;
   - the cursor never passes `now − 48 h`.

Spending the budget across many phrases is a `run()` concern; T0 and T6 test it. Do not test it here.

Use timezone-aware UTC datetimes everywhere. Tests must be fast (<5 s) and deterministic.

## Review checklist (answer each in NOTES)

- Does every window end ≤ `now − INDEX_LAG_HOURS`? Can a window be empty or negative (`stop ≤ start`)? What happens then?
- Off-by-one at the 4-hour slack and at `SPLIT_DAYS = 1.25`.
- What happens when `memory` holds a cursor in the future (the PC clock moved back)? Make it safe, and add a test.
- What happens when runs come 20 h apart (`RUN_EVERY_HOURS`)? Is the "due" rule right?
- Float accumulation when seconds are converted to days: the `1e-9` epsilons. Are they enough?

## Acceptance

- `python3 -m unittest test_part_planner` passes, run from the branch root.
- `part_planner_NOTES.md` covers:
  - (a) every bug found in the spec code: what, why, and the fix;
  - (b) every signature or behaviour change, if any;
  - (c) the answers to the review checklist;
  - (d) open questions.

## Forbidden

Editing `finder.py`, `test_finder.py`, `spec_reference.py`, or any file not listed above. Network. `.env`. The main folder.

## Report (your last message; 00-CONTEXT §9 "Verify before you claim")

- Branch, `git log --oneline 9755c83..HEAD`, `git status --short`.
- The last 5 lines of `python3 -m unittest test_part_planner`.
- A summary of NOTES (a) and (b), with RED lines.
- The self-review checklist (✅/❌).
