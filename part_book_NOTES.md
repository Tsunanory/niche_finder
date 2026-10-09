# T3: phrase memory, phrase sheet and scorecard

Scope: `part_book.py`, `test_part_book.py`, this file and the unchanged
`spec_reference.py` copy. Base: `9755c83`, branch `cursor/t3-book`.
No network, real API, `.env`, Sheet, bee or deployment access.

## Execution evidence

- Initial and latest exposed lead turn metadata: `gpt-6-astra`, `xhigh`.
  During this task the owner changed the required lead/final reviewer to
  `gpt-6-sol`, `xhigh`, via the updated dispatch protocol and coordinator
  message. No new turn metadata confirms Sol yet. The task must not claim
  a Sol final review or `ready` while that requirement remains unmet.
- Three bounded workers requested explicitly as `gpt-6-luna`, `max`,
  `fork_turns="none"`: implementation, phrase-sheet audit, scorecard audit.
  The lead confirmed all three models and efforts from their child rollout
  `turn_context` metadata. Workers did not recursively delegate.
- Baseline: `python3 -m unittest test_finder` ran 346 tests with only the two
  expected `ShippedFilesTest` blacklist failures:
  `test_the_keyword_blacklist_has_asmr_next_to_the_older_terms` and
  `test_the_keyword_blacklist_has_the_words_of_the_owners_sheet`.
- The task's prescribed draft-first exception applies to copied spec code.
  New migration code and every bug fix require observed RED before GREEN.

## Bugs and RED → GREEN evidence

1. New migration helper: `MigrationTest` initially produced
   `AttributeError: module 'part_book' has no attribute 'prepare_v5'`.
   Added `prepare_v5`: reuse `finder.prepare`, add only missing columns,
   create `video_views`. The same migration test then passed, including
   repeated migration and preserved old rows/data.
2. Active legacy-only phrases were missing from the newest sheet block.
   `test_latest_sheet_includes_active_legacy_only_phrases` produced
   `AssertionError: Items in the second set but not the first: 'legacy'`.
   Determine activity from every phrase's `MAX(run_at)` in `funnel`, while
   keeping cumulative metrics restricted to v5 visits. First-added date
   still comes from `MIN(run_at)` across all rows.
3. Mixed known/NULL topic counts crashed line 5 of the scorecard.
   `test_scorecard_uses_only_rows_with_known_topic_counts` produced
   `TypeError: unsupported operand type(s) for /: 'NoneType' and 'int'`.
   Use the same known-topic subset for sorting, numerator and denominator.
   Ten videos with eight matches plus five without a topic count now yield
   80%, excluding the unmeasured row from that percentage.
4. Nullable `searches` crashed the shared totals reader and scorecard.
   `test_nullable_v5_metrics_do_not_break_scorecard_or_sheet` produced
   `TypeError: unsupported operand type(s) for +=: 'int' and 'NoneType'`.
   Normalize missing searches to zero once in `phrase_rows`; every consumer
   receives that same normalized value. The test sets every nullable metric
   to NULL, leaving only both window timestamps populated.
5. A window with a NULL endpoint crashed timestamp parsing.
   `test_incomplete_window_is_displayed_as_legacy_and_not_scored` produced
   `TypeError: fromisoformat: argument must be str`.
   Read visits only when both endpoints exist. An incomplete row is still
   displayed with empty new metrics, just like a legacy row.

All four regression tests failed before their fixes. The expanded suite
then passed 16 tests. The initial 12-test suite also passed before adding
these regressions.

## Interfaces and rulings

- Keep all signatures and return shapes in context §10.
- Keep the owner's changes: no `total_est`; 27 phrase columns, including
  date added immediately after phrase; final column `Рост числа новых видео`.
- The task controls allowed files and commits; no extra process artefacts
  are written into the worktree. Final review must be the lead's personal
  Sol 6 xhigh review under the owner's updated dispatch protocol. The
  earlier Astra requirement is superseded, not a second review gate.
- No public signatures or return shapes changed. Missing searches are
  normalized to zero; incomplete windows do not form visits; unknown topic
  counts do not participate in line 5's measured percentage.
- Active legacy-only phrases receive an unsearched row with zero cumulative
  v5 counts, NULL averages/ratios, neutral score 1.0 and empty growth. Their
  historical rows retain empty new metrics. Old counts are never mixed into
  new-schema totals.
- Two initial test expectations were corrected to the planner contract:
  a cut visit rewinds to its start and is not wide; a multi-day topic-only
  estimate also rewinds for planning. No planner behaviour was changed.
- `key_score` is column 9 after inserting date added (zero-based index 8).
  The review checklist's old column-8 reference predates that insertion.

## Review checklist

- Done: migration and old rows, repeated migration and retained view rows.
- Done: running totals and active typical rate, including the 30-day boundary.
- Done: newest-visit memory and score weights, cut rewind and legacy exclusion.
- Done: all phrase-sheet paths have 27 cells, local first-added dates,
  active unsearched rows, required sorting and growth.
- Done: historical cumulative cells remain unchanged except key_score.
- Done: ISO timestamps determine chronology, local labels only display.
  Equal rendered labels do not merge or reorder raw run blocks.
- Done: exact numeric scorecard lines 1–5 and 9; line 6's 8/9-phrase gate
  and numeric top/bottom comparison; lines 7/8 from real in-memory snapshots.
  Cohorts include 14/28-day endpoints, exclude unrevisited channels from
  growth, retain first source, and handle missing/equal/low top views.
- Done: full scans stay simple; required ponytail ceiling comment is present.
- Done: personal source/checklist review by the current lead and two
  independent Luna support audits; no remaining code defects identified.
  This does not count as the newly required Sol final review.
- Done: fresh T3 suite, combined regression suite, Python 3.12 grammar,
  exact reference copy and base ancestry checks; only owned files committed.
- Pending: final review in a turn confirmed as `gpt-6-sol`, `xhigh`.
  `reviewed_by_lead` remains false; no model switch was attempted by tools.

## Verification results

- `python3 -m unittest test_part_book`: 16 tests, OK.
- `python3 -m unittest test_finder test_part_book`: 362 tests, exactly the
  two expected base `ShippedFilesTest` failures listed above, no new failure.
- Runtime: Python 3.14.7. `ast.parse(..., feature_version=(3, 12))` passed for
  `part_book.py`, `test_part_book.py`, and `spec_reference.py`; actual Python
  3.12 execution was not available and is not claimed.
- `cmp spec_reference.py .../arena_champ/spec_reference.py`: identical.
- `git merge-base --is-ancestor 9755c83 HEAD`: passed.
- `git diff --check`: clean. `finder.py`, `test_finder.py` and other tasks'
  files were not modified. No merge to `v2-table` was performed.

## Open questions

No product or interface questions remain. Target runtime is Python 3.12;
execution uses the installed Python 3.14, with Python 3.12 syntax checked
separately before handoff.

The shared observer checkpoint append was rejected twice by automatic
approval review as outside the permitted T3 files, despite the protocol's
logging instruction. No alternate write path was used. An explicit user
approval request is pending; code verification and handoff do not depend
on this administrative log entry. Existing observation frontmatter and
principles were read; no new skill observation was identified.
