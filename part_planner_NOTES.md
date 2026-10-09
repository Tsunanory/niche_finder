# T1 planner review

Scope: the five pure planner functions and their constants. The public
signatures and dictionary/tuple shapes stay compatible with context §10.
`spec_reference.py` is an unchanged temporary copy for parallel integration.
The integrator must replace the five draft functions in `finder.py`, remove
the temporary star import, and switch the test import to `finder as M`.

## Evidence and review state

- Base: `9755c8345c8c926f158079c8fbc9a0c5a930fd3e`.
- Branch: `cursor/t1-planner`; worktree: `.worktrees/t1`.
- Baseline: `python3 -m unittest test_finder`, 346 tests, two expected failures:
  `ShippedFilesTest.test_the_keyword_blacklist_has_asmr_next_to_the_older_terms`
  and `ShippedFilesTest.test_the_keyword_blacklist_has_the_words_of_the_owners_sheet`.
- Initial lead: `gpt-6-astra`, `xhigh`, confirmed by this chat's `turn_context`.
  The owner subsequently requested `gpt-6-sol`, then explicitly removed
  model/effort/metadata as readiness gates and retained substantive Astra
  review as valid. Metadata is reported as observed, not as requested.
- Implementation and independent analyses: three `gpt-6-luna`, `max` workers,
  all confirmed by their own `turn_context`; isolated prompts, no recursive delegation.
- Personal final lead review completed after the implementation and independent
  analyses. The review checked the production diff, every required behavior,
  the fake-world contract, test boundaries, file ownership and public interfaces.
  No substantive findings remain. The last observed lead metadata is
  `gpt-6-astra`, `xhigh`; no Luna analysis is represented as the lead's review.

## Interpretation of the requested invariants

The blanket invariant wording in T1 conflicts with the explicit required
behaviors. Part A §3 and the draft's walk model define these exceptions:

- A new phrase's probe spans 30 days. The eight-day ceiling applies to regular
  windows only; the probe still has its separate two-page ceiling.
- An incomplete probe or multi-day window is revisited from its start.
  A cut window is retried. Completed coverage must not overlap; unfinished
  attempts can overlap by design. Repeated external failures cannot have a
  fixed retry-count guarantee without losing unread data.
- Wide phrases deliberately skip to the newest day (at most 1.25 days back).
  These sampling gaps are separate from the regular phrase's 30-day let-go.
  This matches `run()`'s exclusion of wide phrases from `let_go` accounting.
  T1's wording "one-day windows" in the 280/day walk means this short-window
  class: a 36- or 48-hour cadence produces 1.25-day wide windows, as explicitly
  allowed by `SPLIT_DAYS` and Part A's example table.
- The first regular run after a sampled probe can lose the elapsed time since
  the probe, because its start is already exactly 30 days behind at probe time.
  That gap must be counted as let-go, not hidden in a no-gap assertion.

These are clarifications of the required algorithm, not new sampling rules.
No search-budget orchestration is implemented or tested in T1.

## Bugs and behavior changes

Three draft defects were reproduced independently before implementation:

1. A regular cut visit with `from == to` produces `cap=0`; planning it yields
   the same empty interval forever. Preserve every positive duration (including
   a 20-hour cut), but recover a nonpositive cut with a one-day cap.
2. Wide classification compares a raw count with 45 even when the short
   window is 20 or 30 hours. The words specify videos per day: 50 in 30 hours
   is 40/day, while 38 in 20 hours is 45.6/day. Compare against
   `WIDE_FOUND * days`, retaining the positive-duration and probe guards.
   A completed catch-up window also measures this rate: 135 videos in three
   days must mark wide, whereas 132 must not. The draft's short-window guard
   prevented that switch indefinitely while catching up. Incomplete multi-day
   windows still return through the earlier split branch. This deliberately
   follows context §6's rate definition over the draft's narrower docstring.
3. Queue ranking uses the gap after clipping the search start. A wide phrase
   waiting ten days is ranked below a narrow phrase waiting two days, and
   regular phrases waiting beyond 30 days lose their relative waiting order.
   Rank by the actual elapsed time from the stored cursor; use the clipped
   start only for due checks and search bounds. This follows Part A §6 and
   prevents the sampling window from suppressing accumulated priority.

No signatures or return shapes change. The implementer observed RED before
each production fix, then GREEN. The lead also re-ran the seven regression
tests against `git show 6162801:part_planner.py` in an in-memory module, without
changing the checkout: seven tests, eight failing assertions/subtests.

Exact reproduced RED lines:

```text
test_empty_cut_has_a_minimum_retry_cap
AssertionError: 0.0 != 1
test_empty_cut_can_retry_a_nonempty_window
AssertionError: datetime.datetime(2026, 10, 1, 0, 0, tzinfo=datetime.timezone.utc) not greater than datetime.datetime(2026, 10, 1, 0, 0, tzinfo=datetime.timezone.utc)
test_negative_cut_has_a_minimum_retry_cap
AssertionError: -0.041666666666666664 != 1
test_wide_threshold_is_daily_rate_for_fractional_windows (days=1.25, found=50)
AssertionError: True != False
test_wide_threshold_is_daily_rate_for_fractional_windows (days=0.8333333333333334, found=38)
AssertionError: False != True
test_complete_multiday_window_uses_daily_wide_threshold (found=135)
AssertionError: False != True
test_wide_phrase_priority_uses_its_actual_wait
AssertionError: Lists differ: ['narrow', 'wide'] != ['wide', 'narrow']
test_thirty_day_window_clamp_preserves_relative_queue_wait
AssertionError: Lists differ: ['less_old', 'older'] != ['older', 'less_old']
```

Two test-fixture corrections did not require production changes: the
20/day walk initially compared its cursor with the *next* run's clock
(three days later), and sampled visit
counts were capped at the page allowance to match the real visit contract.
The 20/day scenario loses five days during initial catch-up (three, then two
at the next 30-day clamp); calling that initial phase gap-free is incorrect.

## Review checklist

- End bounds: every emitted window stops at or before `now - 48h` because
  `stop = min(end, cursor + cap)`. A future cursor is skipped by the due check;
  its stored position is preserved until the eligible time catches up.
- Nonpositive intervals: valid planner-produced memory has a positive cap.
  The cut fix repairs the one reachable zero-cap path. A nonpositive supplied
  cut duration is treated as a one-day retry. Arbitrary corrupt memory or a
  reversed non-cut visit is outside the producer's contract; the planner does
  not add a general schema-validation layer for those inputs.
- Four-hour slack: a one-day phrase is due at exactly 20 hours. A gap one
  millisecond shorter is not due; a gap one millisecond longer is due.
  The same subtraction applies to longer target lengths.
- Split boundary: exactly 1.25 days is short (one page when already wide,
  otherwise two). A longer incomplete regular window is retried as one day;
  its page allowance was five. A probe always keeps its two-page allowance.
- Clock rollback: skip a stored cursor beyond the current indexing boundary;
  do not rewind it or generate a negative interval. Once 20 eligible hours
  accumulate after that cursor, a length-one phrase is due again.
- Twenty-hour runs: the four-hour slack makes length-one phrases due on every
  permitted 20-hour run, with adjoining 20-hour windows when caught up.
- Numerical tolerance: the interpretation and ceiling are below. The exact
  41/4.1 case and millisecond-scale boundary offsets are covered explicitly.

The draft's `1e-9` tolerances are retained. They avoid binary-float underflow
at exact intended boundaries (41 videos in 4.1 days should size to three days).
For comparisons measured in days, the tolerance is 86.4 microseconds; it can
therefore treat real deviations smaller than that as the boundary. This is
an explicit numerical tolerance, not microsecond-exact floor/ceil semantics.
The rate-derived floor uses the tolerance on its computed day quotient.
No loss of coverage was demonstrated; cut caps preserve the exact positive
duration, independent of the rounded due length. Reducing every epsilon is
not required for the algorithm's second-resolution stored/API dates.

## Open questions and limits

No unresolved implementation questions. The invariant and daily-rate
interpretations above are explicit review decisions for the integrator.

Real YouTube completeness and indexing delay remain unverified, as in the
owner's specification. Tests use invented publish times and make no network
calls. Tests ran on Python 3.14.7; Python 3.12 is not available on PATH here.
All three Python deliverables also passed `ast.parse(feature_version=(3, 12))`;
they use only standard-library APIs available in Python 3.12. This is not a
claim of execution on that interpreter.

## Final verification and requirement checklist

- `python3 -m unittest test_part_planner`: 41 tests in 0.103s, OK.
- `python3 -m unittest`: 387 tests in 1.491s, only the two known baseline
  `ShippedFilesTest` failures listed above. No new failure or skip.
- `git diff --check`: clean.
- Reference copy: byte-identical; SHA-256
  `1f28d92f632a2493f4eaf02746e920c66424ab7813dee0ce0433dafe466edc8f`.
- AST comparison: all five function signatures are unchanged from the draft.

| Requirement | Result |
|---|---|
| Isolated branch from `9755c83`; only four owned files | Done; no main-folder implementation edits, merge or deploy |
| Required temporary import, all owned constants, five pure functions | Done; no database, API or logging calls in the planner |
| Seven `next_window` examples | Covered, plus the exact 41/4.1 rounding case |
| Cursor completion; sampled/cut/completed probes; split; positive/zero/negative cut; cap; empty results; 44/45; zero duration | Covered; positive subday retry spans remain unchanged |
| New probe; due/slack; 30-day limit; cap; wide recency; weighted order; duplicates; seeded ties | Covered, including raw-wait priority after clipping |
| Future cursor, 20-hour cadence, exact/adjacent split and slack boundaries, rounding | Covered; review answers above |
| Five required fake-world walks | Covered, plus a multi-day split → one-day sample → advancing cursor walk |
| At least 500 seeded random runs at rates 0.2–300/day and pauses 20h–6d | Exactly 500 run attempts across 20 phrase histories; both rate/pause endpoints are included |
| Invariants: cursor non-overlap, accounted gaps, regular windows ≤8d, pages ≤5, repeated start chain ≤2, indexing cutoff | Covered within the explicitly stated probe/retry/wide exceptions; start never precedes stored cursor even when wide |
| Tiny fake world, deterministic stdlib tests, module accessed through `M` | Done; one `videos_in(a, b)` over a seeded publication list; no fake-world classes |
| Draft commit, RED before fixes, small green commits, complete bug notes | Done; lead independently reproduced all regressions against the draft |
| Network/.env/real API/Sheet/bee restrictions and frozen anomaly rules | Preserved |

Fresh fake-world measurements (run number includes the probe):

| Rate and cadence | Runs | Maximum regular window | Let-go days | Caught up on run | Final lag |
|---|---:|---:|---:|---:|---:|
| 20/day, every 3 days | 25 | 7 days | 5 | 9 | 0 days |
| 30/day, every 3 days | 20 | 5 days | 5 | 16 (15 regular visits) | 0 days |
| 40/day, every 5 days | 25 | 3 days | 53 | Never in this walk | 27 days |

The 280/day walks use 36h and 48h pauses, short windows up to 1.25 days and
at most two allowed pages. The 40-day pause drops exactly ten old days and
starts at the 30-day history limit. No budget-across-phrases or live API
claim is made by these planner tests.
