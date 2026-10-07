# Niche Finder v2.1 (Russian Excel table, top video, 20-minute floor) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn v2 (branch `v2-table`, commit 7fa9f48) into the owner's corrected version: one Excel workbook in Russian with one sheet per search run (Score = subscribers per day, top video of 20+ minutes with views as of that run), found videos qualify at 20 minutes with no upper limit, and a run that survives the workbook being open in Excel.

**Architecture:** Same single module `finder.py`. SQLite (`finder.db`) is the history: `runs`, `snapshots` (one row per channel per run) and `funnel` (one row per phrase per run). Every working run searches, then re-checks every tracked young channel plus the newly found ones, stores fresh snapshots, records success, and only then rebuilds `аномалии.xlsx` from the database with a small stdlib writer (zipfile + XML). Every run, including a quota no-op, rebuilds the workbook, so a workbook that was locked by Excel is refreshed by the next scheduled run.

**Tech Stack:** Python stdlib only (urllib, sqlite3, zipfile, xml.sax.saxutils). Tests: unittest.

**Spec:** the owner's requirements of 2026-10-07, quoted verbatim in "Spec" below. `docs/superpowers/plans/2026-10-07-niche-finder-v2-table.md` and `...-mvp.md` describe everything this plan does not change.

## Spec (owner requirements, verbatim)

Table
1. The table is the primary output. No separate report, no RSS. Results accumulate over runs so the owner can look at dynamics.
2. Columns, in this order, headers in Russian: `Score` | `Ссылка на канал` | `Подписчики` | `Возраст (дни)` | `Просмотры топ-видео` | `Название топ-видео` | `Дата топ-видео`. Everything the owner sees is in Russian.
3. Score = Подписчики / Возраст (дни), i.e. the average number of new subscribers per day since the channel's first video (higher = faster growth). The brightest anomalies (highest Score) must stay at the top of the table. Age can be under a day for a very new channel, so Score must stay well defined (no division by zero).
4. Возраст = days from the channel's oldest public video to the run date.
5. Top video = the channel's most-viewed video AMONG VIDEOS OF 20 MINUTES OR LONGER. Shorter videos (a 3-minute song, say) never count. Show its views, title and publish date.
6. The top video's view count must be as of the date of the search run that produced the row (taken fresh in that run, never carried over), and that as-of date must be unambiguous. Because the table is read as dynamics, keep per-search snapshots in some form.

What qualifies
7. A found video qualifies at 20 minutes or longer, with no upper limit (the 1-hour floor and the 4-hour ceiling are both gone). Streams (live/upcoming) are still excluded.
8. Everything else the owner already decided stays: Music category only; skip channels with 200+ videos; drop channels whose subscriber count is hidden; drop live/upcoming streams; blacklist `ambient`, `камины`, `дождь`, `jazz cafe`, `lofi girl` (v2 reads blacklist.txt and includes Russian stems).
9. Search phrases for now: `relax`, `old songs`.
10. Per phrase, the owner wants counts of completely irrelevant videos so he can prune phrases. v2 counts blacklist matches in a funnel: found / blacklisted / live-or-unreadable / too short / qualified / channels / anomalies. Keep or improve it, as long as he can see which phrases are junk.

Reliability
11. One interrupted run is fine (the next scheduled run carries on). If all runs keep failing, that must surface as a problem (v2: no successful run for 30 h -> ERROR and exit 1).
12. The unattended run must survive the owner having the table open in Excel (a Windows file lock). v2 currently dies with PermissionError after the DB commit and without recording success.

Facts: owner-facing messages are in Russian and short: the first line says what he must do next. The channel registration date is never used; only the oldest public video's date counts.

## Design rulings (controller)

- R1 Output is one workbook `аномалии.xlsx`, not CSV: a comma CSV opened by double-click in Russian-locale Excel lands in one column (list separator `;`) and `12.5` turns into a date; xlsx carries typed numbers and Cyrillic in every locale.
- R2 One sheet per working run, named by the run's local start time `YYYY-MM-DD HH.MM` (the as-of date of every number on it), newest first, at most `MAX_RUN_SHEETS = 90` run sheets. Each run sheet has exactly the 7 spec columns. A sheet `Фразы` (the funnel, all runs) is first; the workbook opens on the newest run sheet. The database keeps every run.
- R3 Every working run re-checks every channel already stored whose oldest video is still under 90 days old, plus the channels this run's search found, so each run sheet is a complete fresh snapshot.
- R4 Возраст = whole days from the oldest public video to the run, at least 1. Score = Подписчики / Возраст, written rounded to 1 decimal, sorted by the exact value, ties by more subscribers first.
- R5 Ссылка на канал = `https://www.youtube.com/` + the handle when `snippet.customUrl` starts with `@`, else `https://www.youtube.com/channel/<id>`; written as a clickable HYPERLINK cell.
- R6 Top video = the upload with the most views among uploads of 1200 s or longer; when there is none, its three cells stay empty and the row stays.
- R7 Order of a working run: database commit, then `last_ok.txt`, then the workbook. A locked workbook (PermissionError) is a warning, never a failure.
- R8 Log lines in Russian with Russian level names; warnings and errors start with what the owner should do.
- R9 The v1/v2 `anomalies` table is dropped; `anomalies.csv` and `keywords.csv` are no longer written.

## Global Constraints

- Python standard library only; must run on Python 3.11 and 3.12; tests run from the project folder with `python3.11 -m unittest -v` and `python3.11 -X dev -W error -m unittest`, both green with pristine output (no warnings, no stray log lines, no files left outside temp dirs).
- Windows-safe: text files read with `encoding="utf-8-sig"`, written with `encoding="utf-8"`; paths built with pathlib from the `folder` argument or `BASE`.
- Log lines carry only counts, ids, reason codes, file names and fixed Russian text: never keywords, video titles or channel names.
- The API key is sent only as the `X-Goog-Api-Key` header; it never appears in a URL, log line or file. No LLM calls anywhere. Never read, print or commit `.env`; never make a live API call (tests use `FakeAPI`).
- Unchanged unless a task names it: `read_lines`, `parse_duration`, `stamp`, `api`, `error_reason`, `search_video_ids` (Music category `"10"`, `videoDuration="long"`, `order="relevance"`, 50 per page, `MAX_SEARCH_PAGES = 5`), `hours_since_ok`, `SEARCH_WINDOW_HOURS = 24`, `MAX_AGE_DAYS = 90`, `MIN_SUBS = 1000`, `MAX_VIDEOS = 200` (199 pass, 200 do not), hidden subscriber counts dropped, `STALE_HOURS = 30`, the blacklist semantics (phrase skipped; video whose title or channel title contains a term is "blacklisted", casefold substring), search-error handling (after something was collected: stop searching, keep results, mark the phrase cut; before anything was collected: quota = quiet no-op, anything else propagates), channel-check errors (stop the checks, keep confirmed anomalies), `BAD_ITEM` per-item guards (a malformed item is skipped, never fatal), `videos`/`channels` network errors propagate.
- Ponytail: the minimum code that meets this plan; no classes; no CLI flags; no config beyond the constants named here; no new files.

---

### Task 1: Stdlib xlsx writer

**Files:**
- Modify: `finder.py` (add imports `os`, `zipfile`, `from xml.sax.saxutils import escape`; add the constants and three functions below, placed after `stamp()`)
- Test: `test_finder.py` (add class `XlsxTest`)
- Do not touch: `.env`

**Interfaces:**
- Produces: `write_xlsx(path: Path, sheets: list[tuple[str, list[float], list[list]]], active: int = 0) -> None`. Each sheet is `(name, column_widths, rows)`; `rows[0]` is the header and is frozen. A cell is an `int`/`float` (number cell), a `str` (text cell; a str starting with `https://` becomes a clickable HYPERLINK cell) or `None`/`""` (no cell). `active` is the index of the sheet the workbook opens on. Writes to `<path>.tmp` then `os.replace` onto `path`; the tmp file never survives; a `PermissionError` from `os.replace` (file open in Excel on Windows) propagates to the caller.

- [ ] **Step 1: Write the failing tests** (`XlsxTest`, in `test_finder.py`; add a module-level helper `read_xlsx(path) -> list[tuple[str, list[list]]]` that unzips the file, parses `xl/workbook.xml` and each `xl/worksheets/sheetN.xml` with `xml.etree.ElementTree`, and returns every sheet name with its rows as Python values: number cells -> `int` if integral text else `float`, `inlineStr` -> the text, `t="str"` -> the cached `<v>` text; missing cells -> `None` padding up to the last cell of the row). Tests, each in a `tempfile.TemporaryDirectory()`:
  1. Round trip: two sheets `("Фразы", [10, 20], [["Фраза", "Найдено"], ["relax", 250]])` and `("2026-10-07 12.00", [9, 45, 13], [["Score", "Ссылка на канал", "Подписчики"], [512.3, "https://www.youtube.com/@x", 5123], [12, None, 1200]])` -> `read_xlsx` returns exactly those names in that order and those rows (the `None` cell reads back as `None`).
  2. Every part is well-formed XML and the package is complete: `[Content_Types].xml` has an Override for `/xl/workbook.xml` and for each `/xl/worksheets/sheetN.xml`; `xl/_rels/workbook.xml.rels` targets `worksheets/sheet1.xml`, `worksheets/sheet2.xml`; `_rels/.rels` targets `xl/workbook.xml`.
  3. `active=1` -> `workbookView` has `activeTab="1"`, and only sheet 2's `sheetView` has `tabSelected="1"`; every sheet has a frozen pane `ySplit="1"`; `<col>` widths equal the given widths.
  4. A link cell: `t="str"`, formula text exactly `HYPERLINK("https://www.youtube.com/@x")`, cached value the URL.
  5. Text is escaped and cleaned: a title `'a <b> & "c" \x07\x0b end '` reads back as `'a <b> & "c"  end '` (control characters removed, leading/trailing spaces kept via `xml:space="preserve"`), and a lone surrogate `"\ud800"` inside a title does not raise and is removed.
  6. Replacing: writing twice to the same path leaves one valid file with the second content and no `*.tmp` file in the folder.
  7. Lock: with `mock.patch("finder.os.replace", side_effect=PermissionError)`, `write_xlsx` raises `PermissionError`, the target file (written before the patch) is unchanged, and no `*.tmp` file is left.

- [ ] **Step 2: Run to verify they fail**

Run: `python3.11 -m unittest test_finder.XlsxTest -v`
Expected: errors `module 'finder' has no attribute 'write_xlsx'`.

- [ ] **Step 3: Implement** (this exact code was smoke-tested: it renders in macOS Quick Look with Cyrillic, typed numbers, widths and escaping)

```python
XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")  # not allowed in XML 1.0
MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def xml_text(value) -> str:
    return escape(XML_BAD.sub("", str(value)), {'"': "&quot;"})


def xlsx_cell(ref: str, value) -> str:
    """One cell: a number, a clickable https link, or text (inline, so it is never run as a formula)."""
    if value is None or value == "":
        return ""
    if isinstance(value, (int, float)):
        return '<c r="%s"><v>%s</v></c>' % (ref, value)
    text = xml_text(value)
    if text.startswith("https://"):
        formula = xml_text('HYPERLINK("%s")' % str(value).replace('"', '""'))
        return '<c r="%s" t="str"><f>%s</f><v>%s</v></c>' % (ref, formula, text)
    return '<c r="%s" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, text)


def write_xlsx(path: Path, sheets: list[tuple[str, list[float], list[list]]], active: int = 0) -> None:
    """A minimal Excel workbook: per sheet (name, column widths, rows), the first row frozen as the header.

    Written to a temporary file first: a PermissionError (the file is open in Excel) leaves the old file intact.
    """
    numbers = range(1, len(sheets) + 1)
    types = (XML_HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/xl/workbook.xml" '
             'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
             + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" '
                       'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % i
                       for i in numbers) + "</Types>")
    root_rels = (XML_HEAD + '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" '
                 'Target="xl/workbook.xml"/></Relationships>' % (PKG_NS, REL_NS))
    book = (XML_HEAD + '<workbook xmlns="%s" xmlns:r="%s"><bookViews><workbookView activeTab="%d"/></bookViews>'
            '<sheets>%s</sheets></workbook>'
            % (MAIN_NS, REL_NS, active, "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (xml_text(name), i, i)
                                                for i, (name, _, _) in zip(numbers, sheets))))
    book_rels = (XML_HEAD + '<Relationships xmlns="%s">%s</Relationships>'
                 % (PKG_NS, "".join('<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>'
                                    % (i, REL_NS, i) for i in numbers)))
    tmp = path.with_name(path.name + ".tmp")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", types)
            z.writestr("_rels/.rels", root_rels)
            z.writestr("xl/workbook.xml", book)
            z.writestr("xl/_rels/workbook.xml.rels", book_rels)
            for i, (_, widths, rows) in zip(numbers, sheets):
                cols = "".join('<col min="%d" max="%d" width="%s" customWidth="1"/>' % (c, c, w)
                               for c, w in enumerate(widths, 1))
                data = "".join('<row r="%d">%s</row>' % (r, "".join(xlsx_cell("%s%d" % (chr(65 + c), r), v)
                                                                    for c, v in enumerate(row)))
                               for r, row in enumerate(rows, 1))  # ponytail: columns A-Z only, the tables use 10
                selected = ' tabSelected="1"' if i - 1 == active else ""
                z.writestr("xl/worksheets/sheet%d.xml" % i,
                           XML_HEAD + '<worksheet xmlns="%s"><sheetViews><sheetView workbookViewId="0"%s>'
                           '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView>'
                           '</sheetViews><cols>%s</cols><sheetData>%s</sheetData></worksheet>'
                           % (MAIN_NS, selected, cols, data))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
```

- [ ] **Step 4: Run the whole suite** — `python3.11 -m unittest -v` and `python3.11 -X dev -W error -m unittest`: all green (the 72 v2 tests are untouched by this task).

- [ ] **Step 5: Commit** — `git add finder.py test_finder.py && git commit -m "feat: stdlib xlsx writer"`

---

### Task 2: Pipeline, snapshots and the Russian workbook

**Files:**
- Modify: `finder.py`, `test_finder.py`, `.gitignore`
- Do not touch: `.env`, `keywords.txt`, `blacklist.txt` (both already hold the owner's lists)

**Interfaces:**
- Consumes: `write_xlsx` from Task 1 (exact signature above).
- Produces (final shape of the module):

```python
MIN_DURATION = 1200      # 20 minutes; no upper limit (MAX_DURATION removed)
TABLE = "аномалии.xlsx"
MAX_RUN_SHEETS = 90
# removed: MAX_DURATION, AGE_FLOOR_DAYS, RETENTION_DAYS, UPSERT, score(), cell(), import csv, import math,
#          anomalies.csv and keywords.csv writing, oldest_upload (replaced by channel_uploads)

def classify_videos(video_ids: list[str], blacklist: list[str]) -> dict[str, dict]   # bucket "too_short" replaces "wrong_length"
def big_channels(channel_ids: list[str]) -> list[dict]   # each dict gains "url"
def channel_uploads(uploads_id: str, cutoff: datetime) -> tuple[datetime, list[str]] | None
def top_video(video_ids: list[str]) -> dict | None       # {"title", "views", "published_at"}
def age_days(first_video_at: datetime, now: datetime) -> int
def label(run_at: str) -> str
def write_table(folder: Path) -> bool
def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime) -> dict
def main() -> None
```

**Behaviour:**

1. `classify_videos`: unchanged except the duration rule: `qualified` when `duration >= MIN_DURATION` (1200 s passes, 1199 s does not, 10 h passes), otherwise bucket `"too_short"`.
2. `big_channels`: unchanged filters; each result also has `"url"`: `"https://www.youtube.com/" + custom` when `custom = ch["snippet"].get("customUrl", "")` is a str starting with `"@"`, else `"https://www.youtube.com/channel/" + cid`.
3. `channel_uploads(uploads_id, cutoff)`: `oldest_upload` renamed and extended, same paging (`part="contentDetails"`, 50 per page, `MAX_PLAYLIST_PAGES`), same 404 -> `None`, same early stop -> `None` at the first upload older than `cutoff`, same page cap -> `None`, same skipping of items without a usable `videoPublishedAt`. Returns `(oldest_date, video_ids)` where `video_ids` are the `contentDetails.videoId` of the uploads that had a usable date, in playlist order; `None` when no upload had a usable date.
4. `top_video(video_ids)`: `api("videos", part="contentDetails,statistics,snippet", id=<up to 50 ids>)` per chunk of 50 (no call for an empty list). Per item, inside a `BAD_ITEM` guard (a malformed item is skipped silently): `duration = parse_duration(contentDetails.duration)`, `views = int(statistics["viewCount"])`, `title = snippet["title"]`, `published_at = snippet["publishedAt"]`. Among items with `duration >= MIN_DURATION`, return `{"title", "views", "published_at"}` of the one with the most views (the first one wins a tie); `None` when no item qualifies. Network errors propagate.
5. `age_days(first, now) = max(1, (now - first).days)` — a channel under a day old, or a first video "after" `now` because the PC clock runs behind, is 1 day old.
6. `label(run_at) = datetime.fromisoformat(run_at).astimezone().strftime("%Y-%m-%d %H.%M")` — the run's start in the PC's local time (bee's local clock is the owner's wall clock).
7. Database `finder.db`, created by a module constant `SCHEMA` run with `con.executescript(SCHEMA)` everywhere the database is opened:

```sql
DROP TABLE IF EXISTS anomalies;
CREATE TABLE IF NOT EXISTS runs (run_at TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS snapshots (
  run_at TEXT NOT NULL,
  channel_id TEXT NOT NULL,
  url TEXT NOT NULL,
  subs INTEGER NOT NULL,
  first_video_at TEXT NOT NULL,
  top_views INTEGER,
  top_title TEXT,
  top_published_at TEXT,
  PRIMARY KEY (run_at, channel_id)
);
CREATE TABLE IF NOT EXISTS funnel (
  run_at TEXT NOT NULL,
  keyword TEXT NOT NULL,
  found INTEGER NOT NULL,
  blacklisted INTEGER NOT NULL,
  live_or_bad INTEGER NOT NULL,
  too_short INTEGER NOT NULL,
  qualified INTEGER NOT NULL,
  channels INTEGER NOT NULL,
  anomalies INTEGER NOT NULL,
  cut INTEGER NOT NULL,
  PRIMARY KEY (run_at, keyword)
);
```
   `run_at` and `first_video_at` are `stamp()` values (UTC ISO); `top_*` are NULL when `top_video` returned `None`.
8. `run(keywords, blacklist, folder, now)`:
   - Phrase blacklist, shuffle, search loop and its error handling: unchanged. The quota no-op branch now returns `{**empty, "quota_hit": True, "stale": hours_since_ok(folder, now) > STALE_HOURS, "table": write_table(folder) if (folder / "finder.db").exists() else False}` after logging (INFO) `"Ничего делать не нужно: квота поиска на сегодня уже израсходована (%s), новых данных нет"` with the reason. It makes no other API call and writes nothing to the database.
   - `videos = classify_videos(...)`, `qualified`, `by_channel` (first qualified video per channel, in found order): as v2.
   - Before the channel checks, open the database, run `SCHEMA`, and read `known = [channel_id for each distinct channel_id in snapshots with first_video_at > stamp(cutoff)]`.
   - Candidates: `list(dict.fromkeys([*by_channel, *known]))` -> `big_channels(...)`.
   - For each big channel, in a loop guarded exactly like v2's (`NETWORK_ERRORS` -> warning, stop, keep what is confirmed; the guard now covers both calls): `up = channel_uploads(ch["uploads"], cutoff)`; when `up` is not `None`: `top = top_video(up[1])` and append a snapshot `(stamp(now), channel_id, url, subs, stamp(up[0]), top views or None, top title or None, top published_at or None)`.
   - Funnel rows as v2 (one per phrase in `found_by`; a video found by two phrases counts for both; an id the API did not return counts as `live_or_bad`): `(stamp(now), keyword, found, blacklisted, live_or_bad, too_short, qualified, channels, anomalies, 1 if cut else 0)` where `channels` = the phrase's qualified-video channels that are among the big channels and `anomalies` = those with a snapshot this run.
   - One transaction: insert the `runs` row, the snapshots, the funnel rows. Then write `last_ok.txt` (as v2). Then `table = write_table(folder)`.
   - Returns `{"keywords": len(found_by), "skipped_keywords": ..., "videos": len(video_ids), "qualified": len(qualified), "channels": len(big), "anomalies": len(snapshots), "new": <anomalies whose channel_id is not in known>, "quota_hit": quota_hit, "stale": False, "table": table}`. The all-blacklisted early return and the no-op use the same keys (`table: False` when all phrases are blacklisted; nothing is written then).
9. `write_table(folder) -> bool`: opens the database (runs `SCHEMA`), builds the sheets, calls `write_xlsx(folder / TABLE, sheets, active)`; returns `True`. On `PermissionError` it logs WARNING `"Закройте %s в Excel: таблица открыта и не обновилась; данные сохранены, следующий запуск её перепишет"` with `TABLE` and returns `False`. Any other error propagates.
   - Sheet 1 `"Фразы"`, widths `[17, 25, 15, 15, 21, 17, 10, 10, 10, 10]`, header exactly `["Дата поиска", "Фраза", "Найдено видео", "Чёрный список", "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий", "Прервано"]`; rows: every funnel row, newest `run_at` first, then by keyword; cells `[label(run_at), keyword, found, blacklisted, live_or_bad, too_short, qualified, channels, anomalies, "да" if cut else ""]`.
   - Then one sheet per run from `runs`, newest first; a run whose `label` equals that of a newer run is skipped (sheet names must be unique); at most `MAX_RUN_SHEETS` run sheets. Sheet name `label(run_at)`, widths `[9, 45, 13, 14, 20, 60, 15]`, header exactly `["Score", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Просмотры топ-видео", "Название топ-видео", "Дата топ-видео"]`; rows: that run's snapshots only, with `age = age_days(first_video_at, run_at)` and `score = subs / age`, sorted by `(-score, -subs)`; cells `[round(score, 1), url, subs, age, top_views, top_title, top_published_at[:10]]` (the last three `None` when NULL).
   - `active = 1` when there is at least one run sheet, else `0`.
10. Messages (module level: `logging.addLevelName(logging.INFO, "ИНФО")`, `(logging.WARNING, "ВНИМАНИЕ")`, `(logging.ERROR, "ОШИБКА")`). Exact texts:
    - search stopped mid-run (WARNING): `"Ничего делать не нужно: поиск остановлен на фразе %d из %d (%s), продолжаю с найденным: видео %d"`
    - channel checks stopped (WARNING): `"Ничего делать не нужно: проверка каналов остановлена на %d из %d (%s), проверенные сохранены"`
    - skipped malformed items (INFO): `"Пропущено видео без нужных полей: %d, первые 10: %s"` and `"Пропущено каналов без нужных полей: %d, первые 10: %s"`
    - all phrases blacklisted (ERROR): `"Исправьте keywords.txt или blacklist.txt: все фразы (%d) попали в чёрный список"`
    - `main()`: no key (ERROR) `"Впишите ключ в %s строкой YT_API_KEY=...: ключа нет"` (path `BASE / ".env"`); no phrases (ERROR) `"Впишите фразы в %s, по одной в строке: файл пуст"` (path `BASE / "keywords.txt"`); stale (ERROR) `"Проверьте интернет, ключ API и finder.log: успешного запуска не было больше %d часов"`; any exception (`log.exception`) `"Посмотрите причину ниже: запуск не удался (%s)"` with `error_reason(err)`.
    - `main()` after a working run (`stats["keywords"] > 0`), INFO: `"%s: аномалий %d (новых %d); каналов %d, видео %d, подошло %d, фраз %d"` where the first value is `"Откройте " + TABLE` when `stats["table"]` else `"Закройте " + TABLE + " в Excel"`. No such line after a quota no-op.
    - `main()` exit rules unchanged: exit 1 when `keywords == 0 and not quota_hit`; exit 1 when stale; exit 1 on any exception; otherwise 0.
11. `.gitignore`: replace the lines `report.html`, `anomalies.csv`, `keywords.csv` with `*.xlsx` and `*.tmp`.
12. Module docstring: rewrite to describe this behaviour (inputs `.env`, `keywords.txt`, `blacklist.txt`; outputs `аномалии.xlsx`, `finder.db`, `finder.log`, `last_ok.txt`; no LLM).

- [ ] **Step 1: Adapt fixtures and write the failing tests.** Fixtures must give each channel its own upload ids (e.g. `page(dates, ids=None)`) and give `FakeAPI.videos` items `statistics.viewCount` and `snippet.publishedAt` so `top_video` can read them; `channel()` accepts an optional `custom_url`. Keep every v2 test whose behaviour is unchanged (adapting only names, buckets and the stats keys); delete the tests of `score`, `cell`, the CSV files, retention and `subs_first`. Required new or changed tests:
  1. classify: 1200 s qualified, 1199 s `too_short`, 36000 s qualified; live and blacklist precedence unchanged.
  2. big_channels: `url` is the handle URL for `customUrl="@relaxer"`, the channel URL when `customUrl` is missing or does not start with `@`.
  3. channel_uploads: returns `(oldest, ids)` over two pages; items without a usable date are ignored and their ids not returned; early stop, 404 and page cap give `None` (adapt the v2 `OldestUploadTest`).
  4. top_video: the 25-minute video with 900 views beats a 3-minute video with 10**6 views and a 30-minute video with 500 views; no qualifying video -> `None`; empty list -> no API call; 120 ids -> calls of 50, 50, 20 with `part="contentDetails,statistics,snippet"`; a malformed item is skipped.
  5. run stores a snapshot per anomaly with the top video's fields, one `runs` row and one funnel row per phrase (with `too_short`); a channel without any 20-minute upload is stored with NULL top fields and shown with empty top cells.
  6. Refresh: a channel stored by an earlier run and not found by this run's search is checked again and gets a snapshot with the new run's subscriber and view numbers, while the earlier run's sheet keeps the earlier numbers; a stored channel whose oldest video is now 90+ days old is not requested from `channels` at all; a stored channel that now hides its subscribers gets no snapshot.
  7. Workbook: sheet names `["Фразы", <newer run label>, <older run label>]`, `activeTab="1"`; exact headers; run-sheet rows sorted by score with ties by subscribers; values exact (score rounded to 1 decimal, handle URL as a link, age, views, title, date `YYYY-MM-DD`); a channel whose first video is 5 hours old has age 1 and score = subs; a first video 2 hours after `now` also gives age 1; `MAX_RUN_SHEETS` patched to 2 keeps only the 2 newest run sheets; two runs with the same label give one sheet (the newer).
  8. Фразы sheet: rows newest run first, then by phrase; the cut phrase shows `"да"`.
  9. Excel lock: with `finder.os.replace` patched to raise `PermissionError` during the run, `run` returns normally with `table == False`, the database has the run, `last_ok.txt` is written, the WARNING text is logged; a following quota no-op (patch removed) writes the workbook including that run.
  10. Quota no-op: only search calls, the database rows are unchanged, the workbook is rebuilt when `finder.db` exists, and no `аномалии.xlsx` and no `finder.db` are created in an empty folder.
  11. A database holding the v1 or v2 `anomalies` table loses that table and works.
  12. main: the exact Russian texts and level names for missing key, empty `keywords.txt`, all phrases blacklisted, stale, exception and the final line in both `table` cases; exit codes as before.
  13. Channel checks: a network error inside `top_video` stops the checks and keeps the snapshots already confirmed (same as an error inside `channel_uploads`).

- [ ] **Step 2: Run to verify the new tests fail** — `python3.11 -m unittest -v`; record the RED summary in the report.
- [ ] **Step 3: Implement** the behaviour above in `finder.py`; update `.gitignore` and the docstring.
- [ ] **Step 4: Run the whole suite** — `python3.11 -m unittest -v` and `python3.11 -X dev -W error -m unittest`, both green, pristine output; `grep -n "csv\|score(\|cell(\|AGE_FLOOR\|RETENTION\|MAX_DURATION\|wrong_length" finder.py` finds nothing.
- [ ] **Step 5: Commit** — `git add finder.py test_finder.py .gitignore && git commit -m "feat: Russian xlsx table with per-run snapshots, top video, 20-minute floor"`

---

## After the tasks (controller, not dispatched)

1. Final whole-branch review.
2. One real local run on the Mac (`python3.11 finder.py`, key from `.env`, phrases `relax` and `old songs`), then show the owner the top rows of the newest sheet and the `Фразы` rows.
3. Merge into `main` and deployment to bee wait for the owner's OK.

## Rulings made during execution

- R10 (final review) At most one complete run per `RUN_EVERY_HOURS = 20`; `runs.complete` = the search had no error and the channel checks did not stop. An incomplete run still counts as a success for the 30-hour alarm, but the next scheduled try searches again. Why: v2.1 needs 10 of the 100 daily searches, so all 5 tries would otherwise be full runs and the per-run unit cost grows with every tracked channel. Cost if wrong: a complete run late in the day makes the next day's early tries skip.
- R11 (final review) An upload id is read as `str(videoId)`; a malformed playlist item is never fatal.
- R12 Left as is: a network error during the channel checks stops them (the next try repeats an incomplete run); an `https://` video title becomes a link (shown text = target); sheet-name and number validation in `write_xlsx` (callers only pass safe values).

## Deployment checklist for bee (when the owner says)

1. Back up `C:\Users\Ivan\niche_finder\finder.db` (the first v2.1 run drops v1's `anomalies` table).
2. Copy `finder.py`, `test_finder.py`, `keywords.txt` (bee still has v1's 20 phrases) and `blacklist.txt`; delete v1's `report.html`.
3. On bee: `python -m unittest` (Python 3.12 has never run this suite).
4. Open `аномалии.xlsx` once in Excel after the first run: no repair prompt expected. The workbook is rebuilt every run, so notes typed into it are lost.
5. The Task Scheduler triggers (12, 14, 16, 18, 20) stay: only the first complete run of the day works, the rest skip.
