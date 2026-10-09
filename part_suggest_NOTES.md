# T4 implementation notes

## Normalization

`candidate_terms()` casefolds each tag, strips `#`, quotes, and Unicode punctuation at the boundaries, then collapses whitespace. It keeps normalized tags with 1–4 words and 3–40 characters. It drops tags whose words are all stop words, tags made only of digits (including years), and tags equal to the normalized channel title. Missing or empty `tags` yields no candidates. The original script is preserved; there is no transliteration, Unicode normalization, or title n-gram fallback. Suggestions use qualified videos only.

The realistic test has 23 qualified videos and 0 without tags (0%). A separate missing/empty-list test has 2 qualified videos and 2 without tags (100%): one omits `tags`, and one uses `tags: []`. These synthetic fixtures are separate; neither estimates production sparsity.

For real-run sparsity, T7 should log missing/empty tag lists over the qualified-video denominator. Count absent or empty `tags` only; tags that are present but normalize away are a separate condition.

## Storage and volume

`suggest_hits` stores one row per `(run_at, term, channel_id)`. A row is stored for each normalized term on a qualified video of an anomaly channel, plus each distinct channel whose qualified videos carry that same term. Repeated videos from one channel do not multiply a term's rows. The workbook aggregates hits over the inclusive interval `[now - 14 days, now]`; future rows are excluded. The displayed added date is `label(first_run_at)[:10]` for the term's first hit within the retained inclusive 30-day interval.

For a conservative sizing scenario, assume 4,000 qualified videos belong to distinct channels, each has 5 distinct eligible tags, and every tag is carried by at least one anomaly channel. That is at most 20,000 rows per run before channel/tag deduplication. Thirty daily runs would retain at most 600,000 rows; a run every 20 hours permits up to 37 inclusive runs in 30 days, or 740,000 rows. This is an upper-bound scenario, not a measured forecast; repeated channels/tags and tags absent from anomaly channels reduce the count.

## Integration contract for T7

- Add `con.execute(SUGGEST_SQL)` to `prepare(con)`. It is safe on both the `run()` and `write_table()` prepare paths.
- After `videos` and the final `anomaly_ids` are known, compute `suggest_hits = suggest_rows(videos, anomaly_ids, stamp(now))`. Insert those rows in the same `with con:` transaction as `runs`, `snapshots`, and `funnel` with `con.executemany("INSERT INTO suggest_hits (run_at, term, channel_id, anomaly) VALUES (?,?,?,?)", suggest_hits)`. In that transaction, prune with `con.execute("DELETE FROM suggest_hits WHERE run_at < ?", (stamp(now - timedelta(days=SUGGEST_KEEP_DAYS)),))`. The suggestion reader itself is read-only and bounds its queries to `now`.
- Build the sheet with `suggest_sheet_of(con, now, keywords, blocked)`, using the original `keywords` list, including entries filtered from search. `blocked(term)` must apply the run's existing blacklist-substring and TA-word checks. Pass `now=now`, `phrases=keywords`, and the same `blocked` predicate through every `write_table()` call that can render suggestions: the recent-run return, quota/no-video return, pre-crawl interim write, and normal final write. The all-keywords-filtered return occurs before any table write.
- In the workbook, place the suggestion sheet immediately after «Фразы»: `[phrase_sheet, suggestion_sheet, *anomaly_tabs, *run_sheets]`. `write_xlsx()` uses zero-based `active`; when run sheets exist, change the current `1` to `2` to keep the first anomaly tab selected after the insertion. Keep `0` when there are no runs.
- `push_sheets()` currently treats everything after «Фразы» as anomaly tabs. Destructure `phrases, suggestion, *rest` explicitly, and build the Google tab order as anomaly tabs, «Списки», «Фразы», then `tab("suggest", suggestion, "replace")`. This preserves anomaly-to-tab positional mapping and places «Подсказки» after «Фразы».
- The checked `sheets_webhook.gs` source accepts arbitrary sheet keys (`s.key || s.name`) and falls back to the supplied tab name, so source changes are not needed for key `suggest`. The deployed version was not inspected; an older name-based deployment may behave differently, so its support is unknown.
- If `finder.py` imports `part_suggest` at module load, do not import `finder.label` or `finder.stamp` at module scope. This implementation imports them locally inside `suggestions()` after `finder` has initialized, avoiding a circular import.

## TDD evidence

The implementer's captured targeted runs record these red-to-green steps:

- `candidate_terms` first failed with `AssertionError: unexpectedly None : candidate_terms must exist`; after implementation its targeted run reported `Ran 1 test ... OK`.
- `suggest_rows` first failed with `AssertionError: unexpectedly None : suggest_rows must exist`; after implementation its targeted run reported `Ran 1 test ... OK`.
- Initial `suggestions` first failed with `AssertionError: unexpectedly None : suggestions must exist`; after implementation its targeted run reported `Ran 1 test ... OK`.
- Phrase and blocked filtering first returned the extra terms `country`, `outlaw country`, and `blocked style`; the targeted run later reported `Ran 1 test ... OK`.
- Ranking first returned 23 rows instead of 20. The tie test also put `alpha`, `beta`, `z less share`, `z more share` instead of share order. The two targeted tests later reported `Ran 2 tests ... OK`.
- Added-date lookup first returned `''` instead of `2026-09-09`; the targeted run later reported `Ran 1 test ... OK`.
- Example URL lookup first returned `''` instead of `https://example.test/a1-new`; the targeted run later reported `Ran 1 test ... OK`.
- Both sheet-format/header tests first failed with `AssertionError: unexpectedly None : suggest_sheet_of must exist`; after implementation they reported `Ran 2 tests ... OK`.

The recorded later runs also include the stable-added-date, realistic shared-tag, missing/empty-tag, and sheet boundary checks passing. No separate red was recorded for those added scenarios.

## Final review and verification

The lead personally reviewed the full module, tests, and integration notes. Supplemental review found no remaining defects after checking the complete delivery contract. Retention is a required T7 transaction step, not a side effect of rendering a sheet. Canonically equivalent NFC/NFD spellings remain distinct: the task requires casefolding, not Unicode canonical normalization.

Fresh lead checks on 2026-10-09:

- `python3 -m unittest test_part_suggest`: 13 tests, 0.030s, OK.
- `python3 -m unittest`: 359 tests, 1.627s, exactly the two baseline failures in `test_finder.ShippedFilesTest`: `test_the_keyword_blacklist_has_asmr_next_to_the_older_terms` and `test_the_keyword_blacklist_has_the_words_of_the_owners_sheet`. T0 owns these failures.
- `git diff --check 9755c83..HEAD`: passed.
- Python 3.12 syntax parsing of both new Python files: passed. Runtime tests used Python 3.14; a Python 3.12 executable was unavailable.
- In-memory execution of the documented insert/prune transaction: passed; a 31-day row was deleted, the exact 30-day boundary row retained, and the transaction committed. Reading suggestions then left the data and transaction state unchanged. T7 must still wire this transaction into `finder.py`.

Self-review against T4:

- [x] Exact constants, table schema, public signatures, dictionary fields, sheet header and widths.
- [x] Tags only: casefold, boundary punctuation/quotes/hash removal, collapsed whitespace, 1–4 words, 3–40 characters.
- [x] Required stop words, numeric/year tags, and channel names excluded; original scripts retained; missing tags supported.
- [x] Required ponytail comment; no title n-grams or transliteration; fixture tag sparsity reported.
- [x] Qualified videos only; one row per term/channel/run; ordinary channels included only for anomaly-seeded terms.
- [x] Distinct channels across the inclusive 14-day window; at least two anomaly channels; future rows excluded.
- [x] Case-insensitive exact/contained existing phrases excluded; narrower terms retained; blocked predicate respected.
- [x] Ranking by anomaly count, share, then term; at most 20 suggestions.
- [x] Newest eligible snapshot URL; retained first-hit local date, including repeat-day stability.
- [x] Date in column two, rounded percentages, correct widths, and header-only empty sheet.
- [x] Realistic three-anomaly/twenty-ordinary scenario produces only the two shared niche tags.
- [x] In-memory SQLite, deterministic tests, recorded red/green steps, small green commits.
- [x] NOTES covers normalization, storage assumptions, exact prepare/run/render/push wiring, retention, and Apps Script compatibility limits.
- [x] Only T4-owned implementation files changed in `cursor/t4-suggest`, based on `9755c83`; no network, API, `.env`, Google Sheet, bee, deployment, or merge into `v2-table`.
