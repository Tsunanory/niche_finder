# Task T7 (FINAL): integrate T0–T6 and T8 into one working `finder.py`

Start only after the owner says tasks T0–T6 and T8 are finished.

You are a senior Python developer. You know nothing about this project yet.
**Step 0: read `/Users/tsunanory/Desktop/niche_finder/arena_champ/00-CONTEXT.md` in full.**
Then read every task prompt in `/Users/tsunanory/Desktop/niche_finder/arena_champ/` (T0–T6, T8), so you know what each branch should contain.
Then read Part B of `/Users/tsunanory/Desktop/niche_finder/docs/2026-10-09-search-cursor-arena-winner.md`.

## Goal

Produce one branch, `cursor/integration`, where:
- `finder.py` contains the search cursor with the **reviewed** parts of T1–T3 and the phrase suggestions of T4;
- `check_windows.py` (T5) works with the final `finder`;
- all tests pass: the old suite updated by T0, the part tests moved in, and the e2e tests of T6 no longer skipped;
- the result can be deployed to bee by copying files.

## Inputs (branches from 9755c83)

`cursor/t0-finder`, `cursor/t1-planner`, `cursor/t2-scores`, `cursor/t3-book`, `cursor/t4-suggest`, `cursor/t5-check-windows`, `cursor/t6-e2e`, `cursor/t8-lists-dates`.

If a branch is missing, or its last commit's tests fail, **stop and report**. Do not invent its content.

## Steps

1. **Worktree.** Branch `cursor/integration` from `9755c83`, under `/Users/tsunanory/Desktop/niche_finder/.worktrees/t7` (see 00-CONTEXT §8).
2. **Merge** all eight branches with `git merge --no-ff`, one by one: T0 first, then T1–T6, then T8. Every task created disjoint files; only T0 edits `finder.py` / `test_finder.py`, and only T8 edits `sheets_webhook.gs`. Identical copies of `spec_reference.py` merge cleanly. Any other conflict means a task broke its file ownership: report it.
3. **Read every `part_*_NOTES.md`** and T0's report notes: the `T0-FIX` comments in `finder.py`. Make a table: part → bugs fixed → signature/behaviour changes. Where T0's `T0-FIX` and a part's fix disagree, decide by the spec's intent (Part A) and by tests. Write the decision down.
4. **Swap in the reviewed parts.** In `finder.py`, replace the content of each marker block with the part's version:
   - `# === cursor: planner ... ===` ← `part_planner.py` (functions and constants);
   - `# === cursor: scores and funnel rows ... ===` ← `part_scores.py`;
   - `# === cursor: phrase book and scorecard ... ===` ← `part_book.py`. `prepare_v5` is merged into `prepare()`, not kept as a separate function, unless that makes `prepare()` unclear.
   - **Constants** go to finder.py's constant block once each. If two parts changed the same constant, pick one, test it, and note it.
   - **Delete** each `from spec_reference import *` line. Then delete `spec_reference.py` and the `part_planner.py` / `part_scores.py` / `part_book.py` files.
   - Remove the marker comments, or turn them into short plain section comments.
   - If a part changed a signature, update the callers in `run()` / `write_table()` / `main()` and T0's tests.
5. **Move the part tests** into `test_finder.py` as new `TestCase` classes, under a comment `# --- search cursor ---`. Each part test module used `import part_x as M`; replace that with `M = finder`, or rewrite to `finder.`. Delete `test_part_planner.py`, `test_part_scores.py`, `test_part_book.py`. Keep the test names. Merge any duplicate fixtures with T0's.
6. **Wire in the suggestions (T4).** Follow `part_suggest_NOTES.md` (c) and (d):
   - Move the functions and constants of `part_suggest.py` into `finder.py`, in their own section. Delete `part_suggest.py`. Move `test_part_suggest.py` into `test_finder.py` the same way as step 5.
   - `prepare()` creates `suggest_hits` (`SUGGEST_SQL`).
   - In `run()`, after `anomaly_ids` is known: compute `suggest_rows(qualified or videos, anomaly_ids, stamp(now))`. Insert them in the same transaction as `funnel`, and delete rows older than `SUGGEST_KEEP_DAYS`. Use the `"tags"` key that T0 added to `classify_videos`.
   - `blocked(term)` = the keyword black list hits it (casefold substring, as `run()` does for phrases), or the TA words regex hits it (`ta["words"]`).
   - `phrases` = the keywords of this run, as given to `run()`.
   - `write_table()` adds the sheet «Подсказки» from `suggest_sheet_of`: in the xlsx after «Фразы», and in `push_sheets` as `{"key": "suggest", "mode": "replace"}` after «Фразы». The tab order becomes «Аномалии 1–4», «Списки», «Фразы», «Подсказки».
   - The `write_table` docstring and finder.py's top docstring mention the tab.
   - Log one Russian line per run: the top 5 suggestions or "нет", and the share of qualified videos that had tags. That tells the owner whether title n-grams are ever needed.
   - **Nothing is ever added to the lists automatically.**
7. **`check_windows.py` (T5).** Keep it as a separate script in the repo root. If `finder.search_page` now exists, it may use it for the search call, but keep the exact request parameters. Keep `test_check_windows.py` as its own module: it patches `finder.BASE`. Make sure it still passes.
8. **E2E (T6).** `test_e2e_cursor.py` stays its own module. With the cursor in, the `@NEEDS_CURSOR` tests now run. Make them pass, and debug by root cause, not by symptom:
   1. Reproduce the failure alone: `python3 -m unittest test_e2e_cursor.<Class>.<test>`.
   2. Find which promise broke, and where: planner, scores, book, or `run()` wiring. Read the code path end to end before you change anything.
   3. Decide whether `finder` or the test is wrong. Spec Part A is the arbiter of intent.
   4. Fix it once, at the shared function every caller goes through, never by patching one call site. First add or keep a unit test in `test_finder.py` that fails for the same cause.
   5. Never loosen an e2e threshold without a written reason in the report.
9. **Docstrings and docs.**
   - Make finder.py's top docstring match the final behaviour: cursor, windows, probe, queue, wide phrases, catch-up, «Фразы» columns, arch-anomaly, «Итоги», «Подсказки», `check_windows.py`.
   - Create `docs/cursor-deploy.md` (Russian, short) with:
     - the files to copy to bee: `finder.py`, `test_finder.py`, `test_e2e_cursor.py`, `check_windows.py`, `test_check_windows.py`;
     - "run `python -m unittest` there first";
     - "`finder.db` migrates itself on the first run";
     - "the Apps Script **must** be redeployed as a new version of the same deployment (Manage deployments > edit): T8 changed the «Списки» layout". Copy T8's manual check and its rollback steps here;
     - "the first run probes every phrase: about 100 searches on day 1, 50–80 on days 2–14, then ~50";
     - how to run `check_windows.py` safely (`--yes` spends quota).
10. **Verify.**
    - `python3 -m unittest test_finder test_check_windows test_e2e_cursor`: 0 failures, 0 errors, 0 skips in `test_e2e_cursor`.
    - `node sheets_webhook.test.js` prints `ok`.
    - «Дата добавления» is in every tab the program writes. Show one header row each from a test workbook: «Аномалии 1–4», a per-run sheet, «Фразы» (27 columns), «Подсказки». `total_est` appears nowhere (`grep -n total_est finder.py` is empty).
    - `python3 -c "import finder"`: clean, no output.
    - `grep -n "spec_reference\|part_planner\|part_scores\|part_book\|part_suggest" -r .`: nothing left outside `docs/` and `arena_champ/`.
    - Python 3.12 compatibility: run `python3 -m py_compile finder.py check_windows.py`, and scan for syntax or stdlib calls newer than 3.12. If `python3.12` exists on the machine, run the suites with it too.
    - Run the spec model numbers as a sanity check, using the e2e world: report the mean searches per run from day 16 on, and the coverage of quiet/mid phrases.
11. **Commit** on `cursor/integration` in logical steps:
    1. merges;
    2. swap in the parts;
    3. tests moved;
    4. suggestions wired;
    5. docs.

    Run the full suite after each step. A step that leaves tests red is not committed.

    **Do not merge into `v2-table`. Do not deploy. Do not run finder.py against the real API.** The owner's reviewer reviews `git diff 9755c83..cursor/integration` first.

**Ponytail.** Integration adds no new behaviour beyond step 6. Anything else you notice goes into the report as a question, not into the code.

## Forbidden

Running `finder.py` / `main()` / `check_windows.py --yes` against the real API. Network. Reading or printing `.env`. Touching the Google Sheet, bee, or the main folder's working files (read-only is fine). Changing the settled parts listed in 00-CONTEXT §2 (anomaly definition, tabs «Аномалии 1–4», black/white lists, crawl rules beyond `roots`/`credit`).

## Report (your last message, in Russian, plain words, short; 00-CONTEXT §9 "Verify before you claim")

1. Branch, `git log --oneline 9755c83..HEAD`, `git status --short`.
2. Tests: the last 5 lines of the full run from step 10 (total and passed), and how many tests came from each task.
3. The decision table from step 3: what each part fixed in the spec, and which version won where they disagreed.
4. E2E numbers:
   - searches per run on day 1, days 2–14 and from day 16;
   - coverage of quiet/mid and of wide phrases;
   - whether the arch-anomaly fired.
5. Everything still open or doubtful, ranked by risk.
6. The self-review checklist: ✅/❌ for every step 1–11 above.
7. What the owner must do next (deploy steps), at most 5 lines.
