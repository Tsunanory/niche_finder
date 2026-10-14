# Sheet v2 = the one source of truth, synced live, with an alarm (2026-10-14)

Owner's order (2026-10-14): every channel the cloud run («ОБЛАКО») finds must land in the Google Sheet v2 within
minutes; the Sheet holds the FULL table from 2026-10-08 to today; a channel found but not in the Sheet raises an alarm;
the finder run itself never stops because of sync; a Numbers file on the Mac Desktop mirrors the Sheet.

Facts the work rests on:
- Sheet v2 id `1O1IVeyUJAqI-dtRTaJ9ODCZwHGhD6I4nyRiwYettgdg`, shared "anyone with the link: viewer", so it is readable
  without login: `https://docs.google.com/spreadsheets/d/<id>/gviz/tq?tqx=out:csv&sheet=<tab name>` (one tab as CSV)
  and `.../export?format=xlsx` (whole file).
- It is written ONLY through the Apps Script web app, deployment v7 = `sheets_webhook.gs` of this branch (its header
  comment is the contract: `{token, sheets:[{key,name,mode,widths,rows,formats?,notes?,wrap?}]}`, modes replace / once /
  keep, answers `ok N`, `columns ...`, `forbidden`). DO NOT CHANGE `sheets_webhook.gs`: a change needs a manual redeploy.
  A body's order is the tabs' order; a tab sent with mode "keep" keeps its content and only gets its place.
- Anomalies live in table `snapshots` (one row per run and channel). `finds` is empty in old DBs.
- Today the four tabs «Аномалии 1–4» show only the NEWEST run's snapshots, so a push in the middle of a run would
  shrink the Sheet, and channels that a later run did not re-check vanish. That is why the tabs change meaning below.
- Owner rules that stay: no new column reaches the Sheet without the owner (sheet_columns.json `approved`); a
  column's format is bound to its header; only ONE database may push to the Sheet; nothing may spend YouTube quota on
  a schedule unless the owner asked (sync spends NO YouTube quota: it never calls the YouTube API).
- Code style: the house style of finder.py (plain Russian user-facing log lines, English comments, docstrings that say
  why, `ponytail:` comments for known ceilings). Tests: `python3.11 -m pytest -q -p no:cacheprovider` (704 green at
  start) and `node sheets_webhook.test.js` (ok 17). Every new behaviour gets a failing test first (TDD).

## T1. Data folder override
`BASE = Path(os.environ.get("FINDER_HOME") or Path(__file__).resolve().parent)` so the sync can run from a separate
checkout against the run folder's data (`.env`, `finder.db`, lists cache). SHEET_COLUMNS stays next to the script.

## T2. The anomaly tabs hold the full table
`write_table`'s four ANOMALY_TABS (workbook and Sheet) list EVERY channel's LATEST snapshot across ALL runs (not only the
newest run, and not limited by MAX_RUN_SHEETS), each enriched exactly as the per-run rows are today but against that
snapshot's own run time (age, score, tabs_of, heat, «Найден фразами» up to that run, reach; «Дата добавления» stays the
channel's first snapshot day). Channels on the black list of channels are left out: new keyword-only parameter
`banned=()` (the raw entries of lists["channels"]), resolved OFFLINE (an id compares with channel_id; an @handle compares,
case-insensitively, with the handle in snapshots.url; no API call). Sorting unchanged. The per-run sheets of the
workbook are unchanged. Update every docstring / help text / module doc line that says the tabs show the newest run.
No new column.

## T3. Build without writing
Split `write_table` into `build_sheets(...)` (returns the workbook's sheets list, reading a given DB path) and the
writer (xlsx + optional push), so the sync can build from a DB copy without touching аномалии.xlsx.

## T4. `python3 finder.py --merge-db PATH`
Merge another finder DB into BASE/finder.db, insert-only: copy PATH to a temp file, `prepare()` the copy and the
target, then in ONE transaction on the target (busy_timeout 120 s, the live finder may be writing) for each of runs,
snapshots, funnel, video_views, finds, suggest_hits, crawled, auto_keys: `INSERT OR IGNORE INTO t (cols) SELECT cols
FROM other.t`, cols = the columns both tables have, in the target's order. Never UPDATE or DELETE a target row (the
target wins every key it already has). Log the inserted count per table and the distinct channels before/after.
Refuse (exit 1) when PATH is the target file or is missing. Module doc: never merge
`analysis_inputs/finder_union-*.db` (its 2026-10-10 rows are synthetic, rebuilt from the old Sheet).

## T5. `python3 finder.py --sync` (forever) and `--sync-once` (one cycle; exit 0 = OK, 2 = alarm)
A sidecar process that mirrors the database to the Sheet and checks it. It never calls the YouTube API, never writes
BASE/finder.db and never writes аномалии.xlsx, so the run it watches can never be stopped or corrupted by it. Needs
SHEETS_WEBHOOK_URL / SHEETS_WEBHOOK_TOKEN from .env (not YT_API_KEY). Logs to BASE/sync.log (not finder.log). One
instance only: `fcntl.flock` on BASE/sync.lock; a second instance logs one line and exits 0. SIGTERM ends it cleanly.
Every SYNC_EVERY = 120 s one cycle; any exception inside a cycle becomes an alarm (with the traceback in sync.log) and
the loop goes on.

One cycle:
1. Snapshot: sqlite3 backup API from BASE/finder.db opened read-only (`file:...?mode=ro`) into BASE/sync/finder.db;
   `prepare()` runs on the copy only.
2. Lists: `load_lists(BASE)` (webhook + cache fallback, as main does) -> white order, phrases, the suggest "blocked"
   test exactly as run() builds it, banned entries.
3. Payload: `build_sheets` on the copy -> `sheet_bodies(...)`, plus the status tab (step 8).
4. Read the Sheet: for each ANOMALY_TABS name, GET the gviz CSV (SHEET_ID constant = the v2 id, overridable by an .env
   line `SHEETS_ID=`), timeout 60 s; collect the column «Ссылка на канал» (normalise: strip, casefold, drop a trailing
   "/"; the cell may come back as the plain URL). A network/HTTP error or a missing column is a read failure.
5. Guard, fail-closed: a read failure -> NO push, alarm «таблица не читается: …». Else `lost` = links in the Sheet −
   links of every channel the copy has a snapshot of − banned links; non-empty -> NO push, alarm «в базе нет N каналов,
   которые уже есть в таблице (…): база потеряла историю, нужна починка» (this stops a fresh or wrong DB from wiping the
   Sheet, as happened on 2026-10-10).
6. Push when the payload hash (sha256 of the JSON of the bodies, status tab excluded) differs from the last OK push
   (BASE/sync/state.json) or SYNC_HEARTBEAT = 30 min passed since the last push: `sheets_call({"sheets": bodies})`.
   An answer that does not start with "ok" -> alarm «выгрузка отклонена: <answer[:80]>»; None (network) -> alarm.
7. Verify: read the Sheet again (step 4), up to 3 tries 15 s apart, until for every anomaly tab the payload's links ⊆ the
   Sheet's links. Still missing -> alarm «найдено, но нет в таблице: N каналов: <first 10 links>».
8. Status. BASE/sync/state.json: state (OK / ALARM), message, checked_at, last_ok_push_at, payload_hash,
   channels_in_db, channels_in_tabs, hidden_by_rules (channels with a snapshot that fit no tab and are not banned),
   finder_running, next_expected_by. finder_running: a process whose command line holds finder.py or run_all.py but
   not --sync (`ps -eo args`). next_expected_by: finder running -> now + 45 min; else the next SYNC_NEXT_RUN_UTC
   ("07:01", the cloud's daily run) + 3 h. BASE/SYNC_ALARM exists (with the message) exactly while the state is ALARM.
   sync.log: OK -> one INFO line per cycle that pushed; ALARM -> `log.error("СИНХРОНИЗАЦИЯ НАРУШЕНА: %s", message)`
   every cycle.
   Status tab «Синхронизация» (key "sync", mode "replace", columns «Что», «Значение», LAST tab, after «Справка»), rows:
   Состояние (OK or «ТРЕВОГА: <message>»), Проверено, Последняя удачная выгрузка, Каналов в базе, Каналов на вкладках,
   Не показаны правилами вкладок, Прогон (идёт / не идёт), Следующая отметка не позже — times as "YYYY-MM-DD HH:MM" in
   the local time zone (the cloud sets TZ=Asia/Ho_Chi_Minh). It rides with every data push; after step 7 a second,
   status-only call sends every other tab as {key, name, mode: "keep"} (so nothing else is rewritten and the order is
   kept) plus the status tab, whenever the state or message changed or a data push happened. Register the tab like
   the others: TAB_GROUPS["sync"], HELP_TITLES["sync"] = "Синхронизация", COLUMN_HELP["sync"] for both columns,
   sheet_columns.json "sync": {"approved": ["Что", "Значение"], "pending": []} (owner-requested 2026-10-14 as the sync
   alarm), COLUMN_FORMATS as text. The status tab is only in the Sheet, not in аномалии.xlsx.

## T6. Mac mirror: `mac/numbers_mirror.py` + `mac/com.niche-finder.numbers-mirror.plist`
Stdlib only, must run on /usr/bin/python3 (3.9). One cycle per start (launchd StartInterval 600, RunAtLoad):
1. GET the xlsx export of Sheet v2 (timeout 60). Count consecutive failures in
   ~/Library/Application Support/niche-numbers/state.json; at 3 -> notify «Google-таблица не скачивается».
2. If its sha256 differs from the last converted one or the target is missing: save it to a temp .xlsx, convert with
   osascript (Numbers: open it, `save` it as a Numbers document to a temp path, close without saving; quit Numbers
   afterwards only if it was not running before), then replace `~/Desktop/Niche finder — аномалии.numbers` (it may be a
   file or a package directory: move the old one aside, move the new one in, delete the old one).
3. Read the «Синхронизация» tab from the downloaded xlsx (zipfile + xml.etree: workbook.xml -> rels -> sheet xml,
   sharedStrings and inline strings). Notify (osascript `display notification ... with title "Niche finder" sound name
   "Basso"`) when Состояние starts with «ТРЕВОГА», or now > «Следующая отметка не позже», or the tab is missing
   (that one at most every 6 h, it means the cloud is not connected yet); the same message at most once per 60 min.
4. Log to ~/Library/Logs/niche-numbers.log. Never raise past main (log the traceback, exit 0).
Test file `test_numbers_mirror.py`: the status parse on an xlsx made with finder.write_xlsx, the alarm decision
(alarm / stale / missing / ok, throttle), and the replace step on a temp dir (osascript mocked).

## Out of scope here
The cloud ops (`cloud/ensure.py`, routine prompts) come after the cloud's own scripts are rescued.

## T7. Light pushes (added after the first live test, 2026-10-14 20:02)
Measured: one full push of all 9 tabs from the Mac DB (93 channels) took over 300 s in Apps Script (the client timed out;
the script finished, all 93 channels landed). Apps Script kills any execution at 6 min, mid-tab (a tab is cleared before
it is written), so a full push can leave an EMPTY tab, and a push every 2 minutes would never keep up. Change, without
touching sheets_webhook.gs:
1. One tab per call. `push_sheets` (the run's own push) and the sync push each tab that must be written in its OWN call:
   that tab with its mode, every other tab of the body as `{key, name, mode: "keep"}` (so it keeps content and order;
   "Списки" keeps its own keep body with notes). Calls in tab order; the status tab last.
2. Only what changed. state.json keeps `tab_hashes` {key: sha256 of that tab's body JSON} of the last write the script
   answered "ok" to (or that verification proved, see 4). The sync writes a tab only when its hash differs or the tab is
   marked dirty. No data rewrite on the heartbeat: the heartbeat is the status-only call (its «Проверено» proves life).
3. The client timeout of a sync/push call is SHEETS_TIMEOUT = 400 s (longer than the 6-minute Apps Script limit, so the
   answer, or the script's error page, always comes back).
4. A call that timed out or got no answer is not an alarm by itself: verification (step 7 of T5) decides for the anomaly
   tabs; a verified anomaly tab counts as written (its hash is stored). A non-anomaly tab whose call failed stays dirty
   and is retried next cycle; the same tab failing 2 cycles in a row is an alarm «вкладка «X» не записывается: …».
5. A verified anomaly tab that misses links is marked dirty, so the next cycle rewrites it (a human who deleted rows in
   the Sheet gets them back); the alarm stays until the Sheet holds them.
6. The run's own push (write_table push=True, guarded by the lost-history check) uses the same one-tab-per-call writer,
   writing every tab (it has no hashes), so a run's end never asks the script for more than one tab per call.

Note on T7.4 (changed by review, 7bc3482): only the script's "ok" proves a write; an unanswered tab stays dirty and is
written again next cycle; the second failure in a row of the same tab is an alarm.

## T8. Tab «Все каналы»: every channel ever found (owner, 2026-10-14: "ВСЕ каналы, все результаты, никаких полумер")
The four anomaly tabs keep their rules (young/old, at most 30 / under 270 long videos), so some found channels sit on
none of them (more videos, rows of before v4 with no video count, …). The owner wants every channel in the table.
1. New tab key "all", name «Все каналы»: every channel with at least one snapshot, its LATEST snapshot, enriched exactly
   like the anomaly tabs (T2), minus the black list of channels (banned, as in T2). Same columns as the anomaly tabs:
   sheet_columns.json "all" = the same approved list (no new column), TAB_GROUPS["all"] = "anomalies" (same formats and
   column help), same sort. It is the FIRST tab of the Sheet (then Аномалии 1–4, Списки, Фразы, Подсказки, Справка,
   Синхронизация) and the first sheet after «Фразы» and «Подсказки» in the workbook (before the anomaly tabs).
2. Help: HELP_TITLES for the anomalies group reads «Все каналы, Аномалии 1–4»; the column help / module doc say that
   «Все каналы» holds every channel ever found whatever its age or video count, the four tabs a subset by their rules.
3. Sync: «Все каналы» is the main check. Its payload links must all be in the Sheet's «Все каналы» after a write, else
   the alarm «найдено, но нет в таблице: N каналов: …» (and the tab dirty, as T7.5). read_sheet finds it by name, else
   by place (first tab). The lost-history guard takes the links of every tab it reads, «Все каналы» included. The other
   checks stay.
4. Status rows: «Каналов в таблице» (= rows of «Все каналы»), «Из них на вкладках «Аномалии 1–4»», «В чёрном списке
   каналов (не показаны)»; drop «Каналов на вкладках» and «Не показаны правилами вкладок» (their meaning moves into the
   new rows). state.json: channels_in_sheet, channels_in_tabs (on 1–4), banned.
5. The run's own push writes the new tab too (one tab per call, as T7).
