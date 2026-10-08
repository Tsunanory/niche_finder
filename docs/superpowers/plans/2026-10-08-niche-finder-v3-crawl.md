# niche_finder v3: featured-channel crawl, white list of TA, 3-second pace, loud 429

**Goal (owner, 2026-10-08):** find a live music niche right now: channels few creators make yet, that viewers and the
algorithm already push. A good result is a new channel that the search phrase alone would never have found. So after
the search, walk the "featured channels" graph (channelSections.list, 1 unit per channel, no search quota) outward
from the found channels, as far as the daily unit budget allows, and put channels aimed at a white-listed audience
(США first, then Германия, Франция) first in that walk and first in the table.

**Tech:** Python stdlib only, must run on 3.11 and 3.12 (bee has 3.12). Tests: `python3 -m unittest -q` from the
project folder, pristine output (no stray log lines); also `python3 -X dev -W error -m unittest -q` clean. Baseline:
192 tests green. Keep the code style of finder.py (docstrings, comments, `ponytail:` notes for known ceilings,
Russian log messages, `NETWORK_ERRORS` / `BAD_ITEM` handling). Update the module docstring for every change below.

## 1. Pace: 3 seconds before every API call

- Replace `SEARCH_PAUSE = 30` with `PAUSE = 3  # seconds before every API call, searches included (the owner's pace)`.
- `api()` sleeps `PAUSE` first; remove the sleep from `search_video_ids`.
- Tests: top of test file `finder.PAUSE = 0`; replace `SearchTest.test_every_search_page_waits_the_pause_first` with
  an `ApiTest` test that `api()` calls `time.sleep(PAUSE)` before each request.

## 2. Loud refusals (429 and spent quota)

The single place every call goes through is `api()`. On `urllib.error.HTTPError` there:
- `reason = error_reason(err)` (it caches on the exception, so callers can still ask);
- if `err.code == 429` or `"quota" in reason.casefold()`: append a note to a new module list
  `REFUSALS: list[str] = []` and `log.error` it, then re-raise. Note text (Russian), with: the endpoint, the HTTP code,
  the reason (it already names Google's quota_limit, e.g. `defaultSearchListPerDayPerProject`), how many search and
  other calls this process had made (`CALLS`), and the pause. The error line tells the owner what to do: a per-minute
  limit (`PerMinute` in the name) means raise `PAUSE` in finder.py; a per-day one (`PerDay`) means the day's quota is
  spent.
- `log_spend()` (called on every exit path of `main()`) repeats them at the very end:
  `log.error("Были отказы API за этот запуск (%d): %s", len(REFUSALS), "; ".join(REFUSALS))` when any.
- Tests: a 429 with a quota_limit body logs one ERROR naming the limit and lands in `REFUSALS`; a 404 does not;
  `log_spend` repeats it. Clear `REFUSALS` in setUp/cleanup like `CALLS`.

## 3. Database: two new snapshot columns

- `snapshots` gains `source TEXT` ("поиск", or the url of the channel that features this one) and `white TEXT` (the
  white-list tag it matched, or NULL), at the end of the CREATE TABLE.
- New `prepare(con)`: `con.executescript(SCHEMA)`, then `ALTER TABLE snapshots ADD COLUMN ... TEXT` for each of the two
  that `PRAGMA table_info(snapshots)` lacks (old databases on the Mac and bee). Use it in the three places that now
  run `executescript(SCHEMA)`. Test: an old-layout snapshots table (no source/white) gets both, rows kept.
- Run sheet (xlsx and the Sheet's «Аномалии»): two new columns at the end, "Белый список ЦА" (the tag) and
  "Найден через" (the source; NULL shows "поиск"; a url stays a clickable link like the channel link). Widths 16 and 45.
- Run sheet order: by white-list priority first (the order of the current white list; a tag no longer on it or none =
  after all listed tags), then score, then subs, as now. `write_table(folder, push=False, white_order=())` gets the
  tag titles in priority order from `run()`.

## 4. White list of TA

- New tracked file `tags_white.txt`, same format as `tags_ta.txt` (blocks `[Title]`, `страна:`, `язык:`, words), with a
  Russian header comment explaining it is the breakdown of the white-list tags, that the order in the Sheet column is
  the priority (top = most important), and that `страна:` here ALSO matches the country in the channel profile (unlike
  the black list). Content, in this order:
  - `[США]`: `страна: US`, `язык: en`, words `usa`, `america`, `american`, `americana`
  - `[Германия]`: `страна: DE`, `язык: de`, words `deutsch`, `deutsche`, `deutschen`, `deutschland`, `entspannung`,
    `entspannungsmusik`, `schlafmusik`, `beruhigende`, `lieder`, `volksmusik`, `schlager`
  - `[Франция]`: `страна: FR`, `язык: fr`, words `français`, `française`, `francais`, `francaise`, `musique`,
    `détente`, `detente`, `relaxante`, `apaisante`, `sommeil`, `chansons`
- `WHITE_TAGS_FILE = "tags_white.txt"`; `LIST_KEYS = ("keywords", "blacklist", "ta", "white")` (column D of «Списки»).
- `file_lists`: `"white"` = every tag title of the white file, in file order (on by default, like "ta").
- `cached_lists` returns only the keys the cache has (an older cache has no "white"); `load_lists` lays it over the
  file lists: `{**files, **(cached or {})}`.
- `pull_lists(seed, titles, white_titles)`: sends `choices` for "white" too; a key the script's answer lacks (an older
  deployment answers only three columns) keeps `seed[key]` instead of becoming empty. Docstring says so.
- `load_lists` returns `"white"`: `[(title, rule_lines)]` in list order (unknown tags: a warning like the TA one,
  naming `tags_white.txt`). The "Списки из вкладки" info line also counts the white tags.
- `main()`: `white = [(title, parse_ta(rules)) for title, rules in lists["white"]]`, passed to `run(..., white=white)`.
- `white_rank(white, text, langs=(), country=None) -> int`: index of the first tag whose `ta_hit(rules, text, langs)`
  is true or whose `countries` contain the profile country (casefolded); `len(white)` when none. Unit tests.
- `big_channels(channel_ids, ta=None, white=())`: part gains `topicDetails`; every returned channel dict gains
  `"white"`: `white_rank(white, title + " " + description, [defaultLanguage], snippet.get("country"))` and `"music"`:
  True when `topicDetails.topicCategories` is missing/empty or any entry contains "music" (casefolded).
- `top_video(video_ids, ta=None, white=())`: still `{"ta": True}` on any TA hit. Otherwise ALWAYS a dict: the best =
  most viewed upload of 20+ minutes whose `snippet.categoryId == MUSIC_CATEGORY` (keys title/views/published_at, or
  none of them when there is no such upload) plus `"white"`: the best `white_rank` over all uploads (title + tags,
  [defaultLanguage, defaultAudioLanguage]). Test fixture `video()` gets `category="10"` by default.
- In `run()` the main stage stores for each snapshot `source` ("поиск" for found channels; for `known` channels the
  source of their latest stored snapshot, "поиск" when NULL; `known` becomes a dict channel_id -> source) and `white`
  = title of `min(ch["white"], top["white"])` or NULL.
- `blacklist.txt` (the file fallback) gets the words the owner's Sheet already has: `fireplace`, `fireside`,
  `rain sounds`, `rainy`, `rainfall`, `thunderstorm`.

## 5. The crawl

Constants: `CRAWL_DEPTH = 4  # steps of "featured channels" away from the found channels; 0 turns the crawl off` and
`UNITS_PER_RUN = 8000  # of the 10,000 daily non-search units: the crawl stops once the run has spent this many`.

- `featured_channels(channel_id) -> list[str]`: `api("channelSections", part="contentDetails", channelId=...)`; the ids
  in every item's `contentDetails.channels`, in order, each once, without the channel itself; 404 -> `[]`; malformed
  items skipped (`BAD_ITEM`).
- `crawl(con, seeds, seen, blacklist, ta, white, cutoff, run_at) -> int` (anomalies saved), called by `run()` after
  the main transaction when `CRAWL_DEPTH > 0` and there are seeds. Before calling it, `run()` pushes the table once
  (`write_table(folder, push=True, ...)`) so the owner sees the search results during a long crawl; after it,
  `run()` writes and pushes again (the return value's "table"). Without a crawl, one write+push as now.
  - Seeds: every channel of the main stage's `big` that is not TA-flagged, as (channel_id, url, rank, young) with
    rank = `min(ch["white"], top["white"])` when its top was read, else `ch["white"]`; young = created after cutoff.
  - `seen`: every channel id the main stage looked at (all channels of all classified videos, known ones, flagged
    ones); the crawl adds every id it meets, so nothing is checked twice.
  - Queue: `heapq` of `(rank, not young, depth, counter, channel_id, url)`, seeds at depth 0: the white list first
    (США before Германия before Франция before the rest), young before old, shallow before deep.
  - Loop: stop when the queue is empty or `sum(CALLS.values()) - CALLS["search"] >= UNITS_PER_RUN`. Pop; `kids` =
    featured ids not in `seen`; add them to `seen`; `big_channels(kids, ta, white)`; for each returned channel:
    skip it (no row, no expansion) when a keyword black-list term is in its title; if young: `channel_uploads` ->
    `top_video(uploads, ta, white)`; skip on no uploads or a TA hit or a black-list term in the top title; it is an
    anomaly when the top has `views` (a 20+ minute music video): row with source = the parent's url, white = tag title
    of `min(ch["white"], top["white"])`. A channel (young or old) is queued at depth+1 when `depth + 1 < CRAWL_DEPTH`
    and `ch["music"]`. Each node's rows go in with `INSERT OR IGNORE` inside `with con:` right away, so a crawl stopped
    by an error or a killed process keeps what it found.
  - `NETWORK_ERRORS` stop the crawl (the rows are kept; a 429/quota is already loud from `api()`); log the reason.
  - Progress `log.info` every 50 opened channels (opened, queued, anomalies, units spent), and one final info line:
    opened channels, anomalies found, why it stopped (budget / nothing left / the error reason).
  - `ponytail:` notes: only channels that pass `big_channels` (1000+ subs, under 200 videos, visible subs) are
    expanded; the crawl has no funnel row in «Фразы».
- `run()` stats gain `"crawled"` (anomalies the crawl saved); `main()`'s final info line reports it.
- Tests: `FakeAPI` gets `sections` (channel id -> list of featured ids, or `("error", code, reason)`); `RunCase.setUp`
  patches `CRAWL_DEPTH` to 0 so the existing run tests do not change; a new `CrawlTest(RunCase)` turns it on and
  covers: a young music channel featured by a found channel is saved with source = the parent url; black-listed
  title, TA, non-music (categoryId != "10") and old channels are not saved; old music channels are still expanded;
  a non-music-topic channel is not expanded; white-listed channels are opened first (order of channelSections calls);
  depth limit; budget stop (patch `UNITS_PER_RUN`); an error mid-crawl keeps earlier rows; seen channels are not
  re-requested; the run sheet shows the two new columns and white-first order.

## 6. Apps Script (`sheets_webhook.gs`, doc only: the owner redeploys it)

`LISTS_KEYS` gets `'white'`, `LISTS_HEAD` gets `'Белый список ЦА'` (column D), widths `[30, 30, 30, 30, 90]`, the hint
lines match the live Sheet (E1:E8, see below), the dropdown help text names "файл тегов (tags_ta.txt или
tags_white.txt)", the comment says the answer has four keys. Hints, exactly:
1. Как пользоваться
2. Одна запись в ячейке, пустые ячейки пропускаются. Строка, начинающаяся с #, — комментарий.
3. Ключи и чёрный список ключей — обычные слова и фразы.
4. Чёрный и белый списки ЦА — названия тегов, их можно выбрать из списка в ячейке (Индия, США...). Что скрыто за тегом: страны, языки, слова — описано в файлах tags_ta.txt и tags_white.txt на компьютере, таблицу этим засорять не нужно.
5. Тег, которого нет в списке, подсвечивается и не действует, пока его не разобрали в файле тегов: попросите Claude.
6. Скрипт читает вкладку при каждом запуске. Если таблица недоступна, он берёт списки последнего удачного чтения.
7. Чёрный список ЦА действует: канал убирается, если его видео, теги или язык попадают под тег.
8. Белый список ЦА — приоритет: каналы с признаками этих стран обходятся первыми и стоят выше в таблице. Верхний тег — самый главный.

## Done when

All tests green in both modes, `ShippedFilesTest` also parses `tags_white.txt` (three blocks, in order), the module
docstring describes the pace, the refusal alarm, the crawl and the white list, and one commit on `v2-table` touches
only finder.py, test_finder.py, sheets_webhook.gs, tags_white.txt, blacklist.txt and this plan.
