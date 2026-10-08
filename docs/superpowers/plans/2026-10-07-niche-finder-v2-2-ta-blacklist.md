# Niche Finder v2.2 (Black list of TA, ASMR, quota counter) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the owner's "Черный список ЦА" (black list of target audiences: India, Pakistan, Indonesia, Philippines, Nigeria and their cultural traces), add `ASMR` to the keyword blacklist, and make every run log how many API calls it spent.

**Architecture:** Same single module `finder.py` on top of v2.1 (branch `v2-table`, HEAD ccbcdd9). A new optional file `blacklist_ta.txt` holds three kinds of lines (country codes, language codes, whole-word terms). A video is dropped as "ta" when its title, channel title, tags, language tags or script match; a channel is dropped when its profile country, language, title or script match. The funnel on the `Фразы` sheet gets a separate `Чёрный список ЦА` column next to `Чёрный список ключевиков`.

**Tech Stack:** Python stdlib only. Tests: unittest.

**Spec:** the owner's three requests of 2026-10-07 (night), below. `docs/superpowers/plans/2026-10-07-niche-finder-v2-1-xlsx.md` describes everything this plan does not change.

## Spec (owner, 2026-10-07 night; translated)

1. "India, Pakistan, Indonesia, Philippines, Indonesia, Nigeria: exclude these countries and their cultural traces from the output. We call this the black list of TA (Черный список ЦА)."
2. "Add ASMR to the keyword blacklist (черный список ключевиков)." (The keyword blacklist is `blacklist.txt`.)
3. "Tell me how much of the 100 limit went into getting this result." (The 100 is the daily `search.list` bucket. The program never counted its calls; from now on it must.)

## Design rulings (controller)

- R1 The black list of TA is the optional file `blacklist_ta.txt`, read with `read_lines`. Line kinds: `страна: XX` (country code), `язык: xx` (language code), anything else = a term. A line whose part before the first colon is not `страна`/`язык` (case-insensitive) is a term. An empty value after the colon is ignored (an empty entry must never match everything).
- R2 A term matches as a whole word, case-insensitive: regex `(?<!\w)` + `re.escape(term)` + `(?!\w)`. Plain substring matching would drop "design" for `desi`, "development" for `opm`, "Indiana" for `india`. The keyword blacklist stays substring-based, unchanged.
- R3 Signals. Video level (inside `classify_videos`): text = title + channel title + tags; language tags = `snippet.defaultLanguage`, `snippet.defaultAudioLanguage`. Channel level (inside `big_channels`): text = channel title; language tag = `snippet.defaultLanguage`; country = `snippet.country`. Country signal: the channel country equals a listed code, or any subtag after the first of a language tag equals a listed code (`en-IN`, `hi-IN`). Language signal: the first subtag of a language tag equals a listed language. Script signal, only while the country is listed: Indic scripts (Devanagari, Gurmukhi, Gujarati, Oriya, Tamil, Telugu, Kannada, Malayalam) count for `IN`; the letters Urdu has and Arabic and Persian do not count for `PK`. Bengali and Arabic script are deliberately not used (Bangladesh and the Arab world are not on the list).
- R4 Precedence of a video's bucket: `blacklisted` (keyword list) > `ta` > `live_or_bad` > duration (`qualified` / `too_short`). After the channels are fetched, every `qualified` video whose channel was flagged at channel level becomes `ta` too, so the funnel invariant holds: found = blacklisted + ta + live_or_bad + too_short + qualified.
- R5 A channel flagged `ta` is never a candidate and never gets a snapshot, so a stored channel that matches the list stops appearing in later run sheets (earlier sheets keep their history).
- R6 A search phrase that contains a term of the TA list (whole-word match) is not searched, like a phrase with a keyword-blacklist term. Country and language lines do not apply to phrases.
- R7 The call counter counts only answers that came back whole (a 429 or a cut response is not counted: it is not spent quota). It counts per process, so one scheduled run = one number.
- R8 No migration code: v2.1 was never deployed; the controller migrates the local test database by hand.

## Global Constraints

- Python standard library only; must run on Python 3.11 and 3.12; tests run from the project folder with `python3.11 -m unittest -v` and `python3.11 -X dev -W error -m unittest`, both green with pristine output (no warnings, no stray log lines, no files left outside temp dirs).
- Windows-safe: text files read with `encoding="utf-8-sig"`, written with `encoding="utf-8"`; paths built with pathlib from the `folder` argument or `BASE`.
- Log lines carry only counts, ids, reason codes, file names and fixed Russian text: never keywords, video titles, tags or channel names.
- The API key is sent only as the `X-Goog-Api-Key` header; it never appears in a URL, log line or file. No LLM calls anywhere. Never read, print or commit `.env`; never run `finder.py` and never make a live API call (tests use `FakeAPI` and mocks).
- Unchanged unless a task names it: everything in the v2.1 plan's Global Constraints list, including `read_lines`, `parse_duration`, `stamp`, `error_reason`, `search_video_ids`, `hours_since_ok`, `channel_uploads`, `top_video`, `write_xlsx`, the 20-hour rule, the Excel-lock handling, `MAX_VIDEOS = 200`, `MIN_SUBS = 1000`, hidden counts dropped, `BAD_ITEM` guards (a malformed item is skipped, never fatal), search-error and channel-check-error handling, the 30-hour stale alarm.
- Ponytail: the minimum code that meets this plan; no classes (a `dict` and a `Counter` are enough), no CLI flags, no new files except `blacklist_ta.txt`.
- Commit trailer: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Never `git add -A`; add only the files the task names.

---

### Task 1: Black list of TA, ASMR and the call counter

**Files:**
- Modify: `finder.py`, `test_finder.py`, `blacklist.txt`
- Create: `blacklist_ta.txt`
- Do not touch: `.env`, `keywords.txt`, `.gitignore`, `finder.db`, `аномалии.xlsx`, `finder.log`, `last_ok.txt` (local run files: leave them alone)

**Interfaces:**
- Consumes: v2.1 functions as they are in HEAD.
- Produces:

```python
INDIC = re.compile("[ऀ-ॿ਀-ൿ]")           # not Bengali (0980-09FF) on purpose
URDU = re.compile("[ٹڈڑںھہے]")
SCRIPTS = {"in": INDIC, "pk": URDU}
CALLS = Counter()                                              # from collections import Counter

def parse_ta(lines: list[str]) -> dict       # {"countries": set[str], "languages": set[str], "words": re.Pattern | None}
NO_TA = parse_ta([])                           # defined right after parse_ta
def ta_hit(ta: dict, text: str, langs=(), country: str = "") -> bool
def classify_videos(video_ids: list[str], blacklist: list[str], ta: dict | None = None) -> dict[str, dict]   # new bucket "ta"
def big_channels(channel_ids: list[str], ta: dict | None = None) -> tuple[list[dict], set[str]]   # (candidates, ids flagged "ta")
def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime, ta: dict | None = None) -> dict
```
(`ta=None` means `NO_TA` everywhere, so every existing call keeps working.)

**Behaviour:**

1. `parse_ta(lines)`: per R1. Country and language codes are stored `casefold()`ed and stripped; empty values ignored. Terms are compiled into one pattern per R2 with `re.IGNORECASE` (`None` when there are no terms). Order of terms does not matter.
2. `ta_hit(ta, text, langs=(), country="")` returns True when any of: `country` (when non-empty) casefolded is in `ta["countries"]`; for any non-empty tag in `langs` (`str(tag).casefold().split("-")`): the first subtag is in `ta["languages"]` or any later subtag is in `ta["countries"]`; for any `code, rx` in `SCRIPTS` with `code in ta["countries"]`: `rx.search(text)`; `ta["words"]` is not `None` and `ta["words"].search(text)`. Otherwise False. With `NO_TA` it is always False (the scripts count only for listed countries).
3. `classify_videos(video_ids, blacklist, ta=None)`: the keyword check is unchanged and stays first. Then `ta_hit(ta, " ".join([title, channel_title, *map(str, snippet.get("tags") or [])]), [snippet.get("defaultLanguage"), snippet.get("defaultAudioLanguage")])` gives bucket `"ta"` (duration 0, no duration read, a live stream that matches is `ta`, not `live_or_bad`). Then live, then duration as before. A tags value that cannot be iterated is a malformed item (skipped and logged like any other).
4. `big_channels(channel_ids, ta=None)`: for each channel, inside the existing `BAD_ITEM` guard, first `snippet = ch["snippet"]`; if `ta_hit(ta, snippet["title"], [snippet.get("defaultLanguage")], snippet.get("country") or "")` then add its id to the flagged set and go on to the next channel (a flagged channel is flagged whatever its subscribers or video count). Otherwise the existing filters and the existing result dict, unchanged. Returns `(big, flagged)`.
5. `run(keywords, blacklist, folder, now, ta=None)`:
   - A phrase is dropped from `searched` also when `ta["words"]` matches it (R6); such phrases count in `skipped_keywords`. The all-phrases-dropped error text becomes exactly: `"Исправьте keywords.txt, blacklist.txt или blacklist_ta.txt: все фразы (%d) попали в чёрные списки"`.
   - `classify_videos(..., blacklist, ta)`; `big, ta_channels = big_channels(candidates, ta)`; then every video in `videos` whose bucket is `qualified` and whose `channel_id` is in `ta_channels` gets bucket `"ta"` (R4); `qualified` (the dict used for the returned stats) is recomputed after that.
   - Funnel row per phrase, in this order: `(stamp(now), keyword, found, blacklisted, ta, live_or_bad, too_short, qualified, channels, anomalies, 1 if cut else 0)`.
   - The `INSERT INTO funnel`, `runs` and `snapshots` statements name their columns explicitly (`INSERT INTO funnel (run_at, keyword, ...) VALUES (...)`), so column order in an older database cannot misplace values.
6. `SCHEMA`: `funnel` gets `ta INTEGER NOT NULL` right after `blacklisted`.
7. `write_table`, sheet `Фразы`: widths `[17, 25, 15, 25, 19, 21, 17, 10, 10, 10, 10]`, header exactly `["Дата поиска", "Фраза", "Найдено видео", "Чёрный список ключевиков", "Чёрный список ЦА", "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий", "Прервано"]`, row cells `[label(run_at), keyword, found, blacklisted, ta, live_or_bad, too_short, qualified, channels, anomalies, "да" if cut else ""]`. The run sheets are unchanged.
8. Call counter: `api()` does `CALLS[endpoint] += 1` after the answer was read whole (not on an exception). `main()`, right after `stats = run(...)` and before any exit check, logs at INFO exactly: `"Расход этого запуска: поисковых запросов %d (лимит 100 в сутки на весь проект), остальных запросов %d (лимит 10000 единиц в сутки)"` with `CALLS["search"]` and `sum(CALLS.values()) - CALLS["search"]`.
9. `main()` reads `blacklist_ta.txt` when it exists (`parse_ta(read_lines(...))`, else `None`) and calls `run(keywords, blacklist, BASE, now, ta)`.
10. Data files. `blacklist.txt`: add the line `ASMR` after `lofi girl` (before the stems comment). `blacklist_ta.txt`: exactly the block below, verbatim (UTF-8, LF):

````text
# Чёрный список ЦА (целевой аудитории): страны, чьих зрителей и чью культуру убираем из выдачи.
# Любое попадание убирает видео, а с ним и канал. Сколько видео убрано по каждой фразе, видно
# в листе «Фразы», колонка «Чёрный список ЦА».
#
# Строки бывают трёх видов:
#   страна: XX   двухбуквенный код страны. Убирает канал с этой страной в профиле, а также видео
#                или канал с языком вида en-XX.
#   язык: xx     код языка (hi, id, fil...). Убирает видео или канал с этим языком.
#   слово        слово или фраза. Ищется целым словом в названии видео, названии канала и тегах,
#                регистр не важен. Фраза поиска, где есть такое слово, не ищется вообще.
# Названия на индийских письменностях убираются при строке «страна: IN», с буквами урду: при «страна: PK».
# Чтобы вернуть страну в выдачу, удалите её блок целиком.

# Индия
страна: IN
язык: hi
язык: ta
язык: te
язык: mr
язык: gu
язык: kn
язык: ml
язык: pa
язык: bho
india
indian
hindi
hindustani
bharat
bollywood
tollywood
kollywood
desi
punjabi
bhojpuri
haryanvi
rajasthani
marathi
gujarati
tamil
telugu
kannada
malayalam
bhajan
bhajans
kirtan
aarti
carnatic
raga
raag
ghazal
gazal
filmi
filmy
geet
gaane
purane
purani
sadabahar
t-series
tseries
zee music
saregama
tips official
tipsofficial
arijit singh
lata mangeshkar
kishore kumar
mohammed rafi
asha bhosle
udit narayan
alka yagnik
kumar sanu
sonu nigam
shreya ghoshal
a r rahman
ar rahman

# Пакистан
страна: PK
язык: ur
язык: sd
язык: pa
pakistan
pakistani
urdu
punjabi
lahore
karachi
islamabad
lollywood
qawwali
atif aslam
rahat fateh ali khan
nusrat fateh ali khan

# Индонезия
страна: ID
язык: id
язык: jv
язык: su
indonesia
indonesian
jakarta
nusantara
bahasa
lagu
dangdut
koplo
campursari
gamelan
javanese
sundanese
jawa
tembang

# Филиппины
страна: PH
язык: fil
язык: tl
язык: ceb
язык: ilo
philippines
philippine
filipino
filipina
pilipino
pinoy
pinay
tagalog
bisaya
cebuano
visayan
manila
opm

# Нигерия
страна: NG
язык: yo
язык: ig
язык: ha
язык: pcm
nigeria
nigerian
naija
nollywood
lagos
abuja
yoruba
igbo
hausa
afrobeat
afrobeats
````

11. Module docstring: mention `blacklist_ta.txt` among the inputs and the new `Чёрный список ЦА` column.

- [ ] **Step 1: Adapt fixtures and write the failing tests.** Keep every existing test whose behaviour is unchanged; adapt the ones the new signatures, SCHEMA, funnel columns and `Фразы` header touch (tests that assert an exact list of log records get the new counter line only where `main()` runs the real code path). Required new or changed tests:
  1. `parse_ta`: the three line kinds; codes casefolded and stripped; `страна:` / `язык:` with an empty value ignored and a following `ta_hit` on a channel with no country and no language is False; a line with another colon (`http://x`) is a term; empty list gives no match for anything.
  2. `ta_hit` words: whole-word hits for `OPM Love Songs`, `#hindi`, `Hindi-Songs`, a multi-word term, a term with a hyphen (`t-series`); no hit for `Music for coding and development` (term `opm`), `Desire`/`Design` (term `desi`), `Indiana Jones` (term `india`); case-insensitive.
  3. `ta_hit` codes: `country="in"` hits only when `IN` is listed; tags `hi`, `hi-IN` (language), `en-IN` (region) hit; `en`, `en-US` do not; an empty or `None` tag is skipped; with `NO_TA` nothing hits.
  4. `ta_hit` scripts: a Devanagari title hits only when `IN` is listed; Urdu letters hit only when `PK` is listed; plain Arabic-script text (no Urdu-only letters) and Bengali text hit nothing.
  5. `classify_videos`: bucket `ta` from title, channel title, a tag, `defaultLanguage`, `defaultAudioLanguage`; keyword blacklist wins over `ta`; `ta` wins over live and reads no duration; `ta=None` behaves exactly as before; a non-iterable `tags` value skips the item with the usual log line.
  6. `big_channels`: returns `(big, flagged)`; a channel whose profile country is listed is flagged and not in `big`, also when it has 10 subscribers or 500 videos or hidden subscribers; flagged by `defaultLanguage`, by title; an unflagged channel behaves as before; a channel without `country` is not flagged by country.
  7. `run`: (a) a qualified video whose channel is flagged by country becomes `ta`: the funnel row has it in the `ta` column, `qualified`, `channels` and `anomalies` exclude it, and the funnel sums to `found`; (b) a stored channel that is flagged now gets no snapshot in the new run while its earlier run sheet is unchanged; (c) a phrase with a TA term is not searched and counts in `skipped_keywords`; (d) all phrases dropped by the two lists gives the new error text exactly; (e) `run(..., ta=None)` equals today's behaviour.
  8. `Фразы` sheet: new header, widths and cell order with a non-zero `ta` value.
  9. Shipped files (read the real files from the repo folder, no network): `blacklist.txt` parsed by `read_lines` contains `ambient`, `камины`, `дождь`, `jazz cafe`, `lofi girl`, `ASMR`, `камин`, `дожд`; `blacklist_ta.txt` parsed by `parse_ta` has exactly the countries `{"in", "pk", "id", "ph", "ng"}`; and with it these titles hit: `Hindi Songs ❤️ 90’s Old Hindi Songs 💘 90s Hits Hindi Songs 💚 Udit Narayan, Alka Yagnik, Kumar Sanu`; `OPM Love Songs Of All Time🌿Masarap Balikan | Nonstop Medley | OPM Nostalgia Medley 70s 80s 90s`; `Hindi Purane Geet | Filmy Gaane | 90's Old Hits | 90s Evergreen Songs`; `OPM Memory Lane 🌙 Slow Rock Pinoy Love Songs ❤️ 70s 80s 90s Classics`; `Lagu Pop Indonesia Terbaik`; `Naija Afrobeats Mix 2026`; `हिंदी गाने`; and these do not: `Relaxing Piano Music for Stress Relief & Sleep`, `Music for coding and development`, `Best Love Songs of the 70s 80s 90s 💕 🌹Greatest Romantic Oldies Ever`, `Desire - Piano Cover`, `Indiana Jones Theme Piano`.
  10. Counter: `api()` with a mocked `urlopen` increments `CALLS` per endpoint for a whole answer and not when `urlopen` raises an `HTTPError` (reset `finder.CALLS` in `setUp`/cleanup so tests do not leak state); `main()` logs the exact Russian line with the counts of a prepared `CALLS` (search 2, videos 3, channels 1 gives `2` and `4`), before the failure exit of a stale run too.
  11. `main()`: a missing `blacklist_ta.txt` is fine (`ta` is `None`); a present one is parsed and passed to `run` as the fifth argument.
- [ ] **Step 2: Run to verify the new tests fail** — `python3.11 -m unittest -v`; record the RED summary in the report.
- [ ] **Step 3: Implement** the behaviour above; create `blacklist_ta.txt`; add `ASMR`; update the docstring.
- [ ] **Step 4: Run the whole suite** — `python3.11 -m unittest -v` and `python3.11 -X dev -W error -m unittest`, both green, pristine output; also `python3.11 -m pyflakes finder.py test_finder.py` if pyflakes is installed.
- [ ] **Step 5: Commit** — `git add finder.py test_finder.py blacklist.txt blacklist_ta.txt && git commit` with the message `feat: black list of TA, ASMR, per-run API call counter` + blank line + the commit trailer from Global Constraints.

---

## Rulings made during execution

- R9 (review) A TA hit on any video removes that video's channel from the run, same run and stored channels alike (`ta_seen`). Cost if wrong: one false-positive term on one video drops a whole channel.
- R10 (review) Terms `lagos` and `indian` removed (Spanish "lagos"; "Native American Indian flute" is a big relax niche); about 25 strong terms added. The list is the owner's data: he edits the text file.
- R11 (review) Script ranges: INDIC = U+0900-094F, 0951-0963, 0966-097F, 0A00-0D7F (not the Om sign, not the dandas, not Bengali); URDU = U+0679 0688 0691 06BA 06C1 06D2 (not U+06BE: ordinary Kurdish/Uyghur "h").
- R12 (review) `parse_ta` ignores a term without a word character; the file header says comments go on their own lines and that words match whole, so inflected forms are listed separately.
- R13 The spend line is logged after `run()` and first in the `except` branch of `main()`. It counts whole answers only (Google also charges a cut answer or a 4xx): read it as "at least".
- R14 Not built: a permanent memory of flagged channels. R9 works per run: a TA channel with no profile country can come back on a day when none of its marked videos is found. Manual path: add the channel's name as a term. Upgrade path: a table of flagged channel ids (and a rule for what editing the list does to it).
- R15 Integration: v2.2 was built in a git worktree on branch `v2-2-ta-blacklist` (commits on top of 195e19d) because another session had uncommitted Google Sheets edits (`finder.py`, `test_finder.py`, `sheets_webhook.gs`) in the shared folder. Merge after that session commits. Expected conflicts: the `finder.py` docstring "Inputs" paragraph and the constants block after `API_KEY`. Follow-ups after the merge: the Sheets push tests' `Фразы` rows get the new `ta` cell (11 columns); `sheets_webhook.gs` reads the column count from the data and needs no change.
- R16 (owner) The channel's profile country is not a filter (accounts can be registered anywhere); R3 and the first R9 sentence no longer include it. Language tags such as en-IN and the scripts still use the country codes. Effect on the first real table: 6 of 8 rows are still dropped; two (a PH and an IN channel with neutral titles) are no longer caught.

## Deployment additions (when the owner says)

1. Migrate the local test database once before its first v2.2 run: `ALTER TABLE funnel ADD COLUMN ta INTEGER NOT NULL DEFAULT 0` (the INSERTs name their columns, so an appended column is safe). bee gets a fresh database: do not deploy v2.1 to bee first, or its database needs the same step.
2. Copy `blacklist.txt` (now with ASMR) and the new `blacklist_ta.txt` next to `finder.py` on bee.
3. The log of every run now ends with the spend line: search calls (limit 100 a day per project) and other calls (limit 10000 units).
