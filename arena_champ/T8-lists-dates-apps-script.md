# Task T8: «Дата добавления» next to every list in the Sheet tab «Списки» (Apps Script)

You are a senior developer. You know nothing about this project yet.
**Step 0: read `/Users/tsunanory/Desktop/niche_finder/arena_champ/00-CONTEXT.md` in full** (§6a is the owner's decision behind this task; §8–§10 are rules).
Then read `sheets_webhook.gs` in full, and in `finder.py` the functions `load_lists`, `pull_lists`, `cached_lists`, `file_lists` and `sheets_call`.

## Why

The owner wants every tab to show when each row was added. The tab «Списки» is the one tab people edit by hand. Its columns A–E are five lists:
- A: search phrases;
- B: keyword black list;
- C: TA black-list tags;
- D: TA white-list tags;
- E: black list of channels.

Column F holds hints. Python never writes this tab; the Apps Script web app reads it on every run (`{lists: [...]}` → JSON) and creates it when it is missing. So the dates must be kept by the script.

## Files you own

`sheets_webhook.gs` and `sheets_webhook.test.js` (new). Nothing else. `finder.py` does not change: the JSON answer stays exactly the same (00-CONTEXT §10).

## The new layout of «Списки»

| A | B | C | D | E | F | G | H | I | J | K |
|---|---|---|---|---|---|---|---|---|---|---|
| Ключи | Дата добавления | Чёрный список ключей | Дата добавления | Чёрный список ЦА | Дата добавления | Белый список ЦА | Дата добавления | Чёрный список каналов | Дата добавления | Как пользоваться |

- `LISTS_KEYS` keeps its order. The item column of key *i* (0-based) is `2*i + 1`, its date column `2*i + 2`, and the hints column is 11 (1-based).
- Add one hint line, in Russian: «Дата добавления — день, когда скрипт впервые увидел запись (первый запуск после того, как её вписали). Скрипт ставит её сам, править не нужно.»
- Widths: list columns 30, date columns 14, hints 90 (×7 px, as now).

## Behaviour of `readLists`

1. **Find the tab** as today (`tabFor` / `findTab`, key `lists`).
2. **Layout check** by the header row:
   - **New layout:** `B1 == 'Дата добавления'` and `C1 == 'Чёрный список ключей'` → go on.
   - **Old layout:** `A1..E1` are the old five headers and `F1 == 'Как пользоваться'` → **migrate**, then go on. This is today's live tab.
   - **Anything else:** change **nothing** and answer the text `layout` instead of JSON. Check in `finder.pull_lists` that a non-JSON answer makes finder fall back to its cache, and quote the lines in your report.
3. **Migration** must be safe, because these are the owner's live lists:
   - first `sh.copyTo(ss).setName('Списки (до дат, <yyyy-MM-dd>)')`: a backup copy, never deleted by the script;
   - then, right to left (old columns E, D, C, B, A): `sh.insertColumnAfter(col)`, and set the new column's header to «Дата добавления»;
   - the hints move to K by themselves;
   - set the widths;
   - rewrite the hints column so it gets the new line;
   - migration runs once: the next read sees the new layout.
4. **Validation.** Put the dropdowns (`choices`) on the item columns only (E for TA, G for white), as today but at the new positions. Remove data validation from all date columns: an inserted column may inherit the dropdown of its neighbour.
5. **Dates**, for each list, in one `getValues` / `setValues` per column pair, never cell by cell:
   - item non-empty, not a `#` comment, and date empty → date = today in the spreadsheet's time zone, `yyyy-MM-dd`. Write it as plain text: number format `@` on the date columns, so Sheets does not turn it into a serial number;
   - item empty and date non-empty → clear the date (the item was removed);
   - a date that is already there is **never** overwritten.
   - **Known limit:** a date belongs to the row, not to the item. If the owner moves items between rows, their dates do not follow. Put this comment in the code: `// ponytail: a date belongs to its row; track items by value if rows get reordered often`.
6. **A missing tab** is created in the new layout, filled from `lines` as today, and then dated by step 5 (today).
7. **The answer** stays `{keywords: [...], blacklist: [...], ta: [...], white: [...], channels: [...]}`: the non-empty item cells, as today. Dates never go into it.

## Method (00-CONTEXT §9): strict TDD with node

`node` (v25) is on the machine. There is no npm and no framework: use `node:assert` and `node:vm`.

`sheets_webhook.test.js`:
- loads `sheets_webhook.gs` into a `vm` context with small fakes of `SpreadsheetApp`, `PropertiesService`, `Utilities.formatDate` and `ContentService`;
- the fake spreadsheet holds tabs as 2-D arrays and supports only what the script calls: `getRange(row, col, rows, cols)` with `getValues` / `setValues` / `setDataValidation` / `setNumberFormat` / `setFontWeight` / `setFontColor`, plus `insertColumnAfter`, `copyTo`, `setName`, `getLastRow`, `getMaxRows`, `setColumnWidth`, `setFrozenRows`, `getSheetId`, `getSheetByName`, `getSheets`, `insertSheet`;
- keep the fake under ~120 lines;
- runs with `node sheets_webhook.test.js`, prints `ok N` and exits non-zero on any failure.

Behaviours, each one red, then green, then commit `t8: <behaviour>`:
1. The new-layout header is detected; so is the old one; anything else answers `layout` and changes nothing (check the arrays are unchanged).
2. Migration of a copy of today's live tab: A2:A77 phrases with `#` headers, C2:C6 TA tags, D2:D4 white tags, E2 one channel, hints in F. Check:
   - the backup tab exists;
   - every item keeps its row and value;
   - item columns are A/C/E/G/I, date columns B/D/F/H/J, hints in K;
   - the header row is right.
3. Dates are filled for items and not for `#` comments; an existing date is kept; a removed item's date is cleared; a second read the same day changes nothing.
4. There is no validation on the date columns, and there are dropdowns on E and G.
5. A missing tab is created in the new layout, with lines and dates.
6. The JSON answer is identical to the old script's for the same items: no dates in it.
7. `{sheets: [...]}` pushes still work: one replace tab and one keep tab, unchanged behaviour.

## Acceptance

- `node sheets_webhook.test.js` prints `ok` and exits 0.
- `sheets_webhook.gs` still has its two placeholders (`TOKEN`, `SPREADSHEET_ID`); no real values.
- In the header comment of the `.gs`: the new layout, the migration and backup, and that **a new version of the deployment is required**.

## Forbidden

- Any real Google call. Deploying.
- Editing `finder.py` or any file not listed above.
- Network, `.env`, the main folder.

## Report (your last message; 00-CONTEXT §9 "Verify before you claim")

- Branch `cursor/t8-lists-dates`, `git log --oneline 9755c83..HEAD`, `git status --short`.
- The output of `node sheets_webhook.test.js`.
- The quoted lines of `finder.pull_lists` that handle a non-JSON answer.
- **A manual check for the owner after redeploy, in Russian, at most 6 lines:** what to open, what they should see (backup tab, date columns, dates = today), and how to roll back (copy the backup tab back, redeploy the previous version).
- The self-review checklist (✅/❌).
