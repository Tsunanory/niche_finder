# niche_finder — optimization plan (2026-10-10)

**Status:** APPLIED 2026-10-10 on the Mac (all 20 steps, 611 tests green on 3.11/3.13/3.14), NOT committed, not on bee. DB backup: `finder-bak-20261010.db`. D1 decided (first pages always first); D2–D4 are open and ON until you decide.

20 ready steps. Every step is an exact diff in `docs/superpowers/plans/2026-10-10-optimize/`, embedded below too.
Each one was built in a scratch copy, applied in order from today's working tree with no fuzz, and the suite was green
after every step: **525 → 611 tests** (Python 3.11, 3.13, 3.14; no network). Nothing in the project was edited and no
search quota was spent to make this plan.

## What the data says (5 lines)

1. **Search is the only real limit.** 100 `search.list` calls a day; the other 10,000 units are never short.
   After the 30-day probes, the planner asks only **~46–50 searches a day** (simulator, `test_e2e_cursor`): about
   **50 searches a day go unused**. The best use of them is more good phrases (first page = 1.27 new anomalies per search).
2. **Page 2 is worth a quarter of page 1:** 1.27 vs 0.36 new anomalies per search (funnel head_new/deep_new;
   Итоги 9: 27.9 vs 7.3 per 1000 videos). On 2026-10-09 the run read 41 phrases × 2 pages and left 22 unsearched.
3. **The crawl finds ~nothing:** 1,659 channels opened in two runs (1,293 + 366), 0 anomalies; crawl share 1% (Итоги 8).
   The playlists step made it 6.6× slower (48.7 s per channel vs 7.4 s). The 2026-10-09b run: 9 searches gave
   9 new anomalies; then the crawl opened 366 channels in ~5 h 50 min, found 0, and died on the **daily 10,000-unit wall**
   (403 quotaExceeded after 6,131 units; 8,000/run is per process), queue 1,995. Today's units are spent until 07:00 UTC.
4. **Score puts bought/old subscribers on top:** 9 of the top 12 Score rows have under 2 views per subscriber
   (row 1: 28,900 subs, top video 112 views). The trend data to see it is already stored (84 of 102 channels have
   2+ snapshots) and nothing reads it.
5. **Paid searches are not protected:** 66 minutes on 2026-10-09 where 87 paid searches lived only in RAM;
   `classify_videos`/`big_channels` have no `try`, `api()` no retry; one check error took back every phrase after it
   (simulator: an error at call 40 wastes 56 of 100 searches).

## Decisions you owe (4) — each has a one-constant "old behaviour" switch

| # | Step | Change | Say no = set |
|---|---|---|---|
| D1 | 06 | First page of every due phrase before any second page | `FIRST_PASS_PAGES = 5` |
| D2 | 03 | A failed channel check skips that channel, not the whole stage | `CRAWL_ERRORS_IN_A_ROW = 1` |
| D3 | 05 | The quota day starts at midnight Pacific (not the last 24 h): the deep pass gets its page-2 reads back on a normal daily run | `PACIFIC_QUOTA_DAY = False` |
| D4 | 08 | Crawl stops after 90 minutes or 300 opened channels in a row with no find | `CRAWL_MINUTES = 0`, `CRAWL_DRY = 0` |

Also note: steps 10–13 add columns. In «Аномалии 1–4» and the run sheets the channel link moves from column C to H.
A hand-made filter or formula in the Google Sheet that points at a column letter must be moved. The Apps Script needs
**no** redeploy (it reads the width from the rows). The new header «Heat» is English, like «Score» — rename if you like.

## Apply (≈20 min)

1. The 2026-10-09b run has ended (05:46). Check: `pgrep -fl finder.py` prints nothing.
2. Back up: `cp finder.db finder.db.bak-20261010`.
3. The diffs expect today's working tree **including** your uncommitted `tags_white.txt` / `test_finder.py` edits
   (5 white-list blocks). Do not stash them.
4. From the project folder, all at once:
   ```bash
   for d in docs/superpowers/plans/2026-10-10-optimize/*.diff; do git apply --check "$d" && git apply "$d" || { echo "STOP at $d"; break; }; done
   ```
   (or one by one: `git apply docs/superpowers/plans/2026-10-10-optimize/01-W2.diff`, test, commit, next.)
5. Run the tests: `python3 -m unittest test_finder test_check_windows test_e2e_cursor test_check_sources` → `Ran 611 tests … OK`.
6. Commit (one commit, or one per step).
7. bee: copy `finder.py`, `check_sources.py`, `test_finder.py`, `test_e2e_cursor.py`, `test_check_sources.py`,
   `check_windows.py`, `test_check_windows.py`; keep bee's `.env`, lists and cache; first copy the Mac's `finder.db`
   back to bee (bee has the older one); run the same tests on 3.12. The DB migrates itself on the first run
   (additive: 3 snapshot columns, `crawled.parent`, table `finds`).
8. Rollback: restore `finder.py` from git and `finder.db.bak-20261010`. Every rule also has its off switch (table below).

## Open decisions (written 2026-10-10, after applying)

All are in `finder.py` constants unless said otherwise. "Now" = what the code does until you decide.

| # | Decision | Now | To say no | When |
|---|---|---|---|---|
| D1 | Page 1 of every due phrase before any page 2 | **DECIDED 2026-10-10: yes, always** (`FIRST_PASS_PAGES = 1`); page 2 only from searches left over | `FIRST_PASS_PAGES = 5` | done |
| D2 | A failed channel check skips only that channel | ON (`CRAWL_ERRORS_IN_A_ROW = 5`) | `= 1` (also makes the crawl stop at its first error) | any time |
| D3 | Quota day = since midnight Pacific; the deep pass may read up to 15 page-2s while the day is under 80 searches | ON (`PACIFIC_QUOTA_DAY = True`) | `False` (rolling 24 h, as the spec said) | any time |
| D4 | Crawl stops at 90 min or 300 dry channels | ON (`CRAWL_MINUTES = 90`, `CRAWL_DRY = 300`) | `0`, `0` | any time |
| D5 | Commit the renovation on `v2-table` (it bundles your uncommitted `tags_white.txt` / `test_finder.py` white-list edit) | not committed | — | before the next code change |
| D6 | Deploy to bee (copy 7 files + the Mac's `finder.db`, tests on 3.12) | not on bee | — | after bee's update |
| D7 | Header «Heat» (English, like «Score») or a Russian name | «Heat» | rename `HEAT_HEAD[0]` | any time |
| D8 | Google Sheet: anything you built by column letter on «Аномалии 1–4» (link moved C → H) | — | fix by hand | before reading the Sheet |
| D9 | Probe the music chart: `python3 check_sources.py chart --yes` (0 searches) | not run | — | any time units are left |
| D10 | Probe channel search: `python3 check_sources.py channels --phrase … --yes` (6 searches) | not run | — | fresh quota day, before the main run |
| D11 | Use of the ~50 spare searches a day: new phrases vs channel search (if D10 ≥ 1.0 per search) vs more page 2s | phrases only | — | after D10 |
| D12 | Replace the phrases «Итоги 10» names (12+ searches, no new anomaly) with lines from «Подсказки» | — | — | ~2026-10-21 |
| D13 | Keep, retune (`REACH_NORM`) or drop Heat, by «Итоги 11» | keep | `HEAT_CAP = 1.0` | from 2026-10-21 |
| D14 | Keep or close the crawl, by the nearness line (idea #195: close below 5–10% share) | bounded | `CRAWL_DEPTH = 0` closes it | ~2026-10-24 |

## The 20 steps

| Step | Area | What | Evidence → gain | Off switch |
|---|---|---|---|---|
| 01 W2 | protect searches | `api()` repeats a failed non-search call twice (waits 6 s, 9 s); a non-JSON page counts as a network error. **Search is never repeated.** | one 503 in `classify_videos`/`big_channels` killed the run after the searches were paid → a failure now needs 3 in a row | `RETRIES = 0` |
| 02 W1 | protect searches | After every phrase the pages read go to `pending_search.json`; a run that dies reuses them instead of buying them again | 66 min of 87 paid searches only in RAM (2026-10-09) → 0 re-bought pages after a crash | `PENDING_FILE = ""` |
| 03 Q3 | protect searches **(D2)** | A failed channel check skips that channel; stop only on a refusal or 5 errors in a row | error at call 40: 56 of 100 searches wasted → 2 | `CRAWL_ERRORS_IN_A_ROW = 1` |
| 04 W4 | crawl bug | A channel is marked "read" only after its kids are checked | a refusal mid-kids made the kids wait 14 days | — (bug fix) |
| 05 Q5 | quota **(D3)** | Quota day = since midnight Pacific (07:00 UTC now, 08:00 UTC after 1 Nov); counts only answered searches; new log line: spent / left / reset time | rolling 24 h blocked today's deep pass with yesterday's 96 searches; log said 88 when Google answered 87 | `PACIFIC_QUOTA_DAY = False` |
| 06 Q2 | quota **(D1)** | Every due phrase gets page 1 before any phrase gets page 2 | probe day model: 93 vs 72 new anomalies (+30%); simulator day 1 at 87 searches: 392 vs 317 | `FIRST_PASS_PAGES = 5` |
| 07 | crawl | Read at most 6 playlists per channel | 1 + 50 calls = 153 s per channel → 21 s worst case | `PLAYLIST_CAP = 0` |
| 08 | crawl **(D4)** | Stop after 90 min or 300 opened channels in a row without a find; queue is kept for the next run | run 1: 300th channel at 25 min, 0 finds after → saves ~2 h and ~80% of crawl units; caps a crawl at ~1,800 calls | `CRAWL_MINUTES = 0`, `CRAWL_DRY = 0` |
| 09 | crawl + new link | Open anomaly channels and the channels they link to first (after the white rank); new log line per "nearness" | the only crawl find ever was a sister channel linked from an anomaly; its kids waited behind ~700 plain seeds | `CRAWL_HEAT = False` |
| 10 P1 | multiplier | 4 columns after «*»: **Heat**, Разгон, Охват, Просмотры за сутки. Heat = clamp(Охват/25) × clamp(Разгон), each ¼…4. Score and the row order are untouched | the 12 hottest rows sit at Score ranks 9…88; @whisperinghearts-s7q: Score #48, Heat 10.8 (+24,600 views/day); row 1 Heat 0.12 | `HEAT_CAP = 1.0`, `HEAT_DAYS = 0` |
| 11 P4 | multiplier | «Стабильность» = median views of the long uploads / top views (data already fetched, was thrown away) | one viral fluke vs a repeatable format; 89 of 91 rows have 9+ long videos | display only |
| 12 G3 | new link | Table `finds` + column «Найден фразами»: up to 3 phrases that found the channel, their videos/day, «архианомалия» mark | 222 of 225 rows say only "поиск"; the arch flag lived only on «Фразы» | display only |
| 13 G4 | free data | Keep 2 already-paid fields: channel total views, top-video likes → «Score по просмотрам», «Лайков на 1000 просмотров»; starts an exact (unrounded) views series | subs are rounded to 3 digits, views are not; likes/views flags bought views | display only |
| 14 P5 | check | «Итоги 11»: do channels with high Охват at first sight really grow (30%+ subs)? | first cohort from ~2026-10-21 | log only |
| 15 P3 | phrase stats | «Фразы» +4: Новых на 100 поисков, Новых на 1000 видео, **Урожай ×** (1.0 = average phrase, smoothed), Каналов на 100 видео (few creators = low) | 20 of 46 phrases found nothing and used 39% of searches; 50s 2.68, outlaw country 1.79, dead ones 0.71 | `YIELD_PRIOR_SEARCHES = 0` (raw) |
| 16 Q4 | phrase stats | «Итоги 10» names phrases with 12+ searches in 30 days and no new anomaly | first alert in ~11 days | `DEAD_SEARCHES = 0` |
| 17 P2 | suggestions | «Подсказки» ranked by lift over the usual anomaly share (+ column «Чаще обычного ×») | broad tags at the base rate (work music 5/105) leave the top; new top: rebelsoul ×4.7, bikermusic, ugk, romantic oldies, classic hits | `SUGGEST_BY_LIFT = False` |
| 18 G2 | suggestions | Drop a tag that spells an existing phrase (outlawcountry = outlaw country) | 2 of today's top 20 were duplicates | `SUGGEST_SQUASH = False` (step 20) |
| 19 Q1 | experiment | New `check_sources.py` (finder.py untouched): `chart` = YouTube music chart (0 searches); `channels` = `search.list type=channel` + channel-creation date (6 searches, `--yes` only) | type=channel with publishedAfter = channels created in the last 90 days — never tried; chart expected empty (major labels since 2025-07) | not scheduled; prints a plan without `--yes` |
| 20 | review fixes | (a) pages bought on an earlier quota day cost the new run nothing; (b) dedupe is Unicode-safe + switch; (c) the `pending_search.json` delete can never kill a run on Windows; (d) a file left by a run that already saved is ignored (no cursor going back); (e) comment | found by the interaction review with failing tests | `SUGGEST_SQUASH` |

## Experiments you run by hand (they are never scheduled)

1. `python3 check_sources.py chart --yes` — 0 searches, a few units. Expect "no young channels"; if it finds some, tell me.
2. On a fresh quota day (after 07:00 UTC; after 1 Nov after 08:00 UTC), before the scheduled run:
   `python3 check_sources.py channels --phrase "outlaw country" --phrase "dub techno" --phrase "g funk" --yes` — 6 searches.
   Verdict line compares new anomalies per search with 1.3 (page 1 of the video search). **≥ 1.0 → channel search
   deserves the ~50 spare searches a day** (a separate step, your decision). Below → keep spare searches for new phrases.

## What to watch after deploy

| When | Where | Read it as |
|---|---|---|
| next run | «Поиск:» + new quota line | spent before / now / left, reset time; first pages of all due phrases before any page 2 |
| next run | «Обход закончен … остановка» | "90 минут" or "300 подряд без находок" instead of hours; per-nearness line |
| next run | «Аномалии 1–4» | sort by Heat to see who is pushed by viewers now; Heat < 0.25 = subscribers not earned by views |
| ~day 11 | «Итоги 10» | replace the named dead phrases with lines from «Подсказки» (top by «Чаще обычного ×») |
| from 2026-10-21 | «Итоги 11» | if the high-Охват group does not grow clearly more often, retune `REACH_NORM` or drop Heat |
| day 14 | crawl nearness line | keep only near-anomaly crawling if it finds anything, else close the crawl (idea #195: <5–10% share) |

## Graph review (graphify, 1,330 nodes / 3,042 edges / 69 communities)

- **God nodes are test fixtures** (`FakeAPI` 72 edges, `video()` 56, `CrawlTest` 52): the 400 KB `test_finder.py`
  dominates the graph; the biggest communities have cohesion 0.05–0.06. Splitting the test file is **not** worth it
  (no bug, no speed gain: 10 s suite). No import cycles.
- **Missing edges, now wired:** snapshot history → Heat/Разгон (10); search roots → `finds` → «Найден фразами» (12);
  funnel arch flag → anomaly rows (12); already-fetched upload views → Стабильность (11); paid API fields → views/likes (13);
  suggest_hits → keyword list (18) and → base rate (17); anomalies → crawl order (09); Pacific quota day → planner (05).
- **Edges checked and rejected, with numbers:** crawl_anomalies → key_score (sum is 0.0 over all runs); on_topic →
  planner (correlation 0.14 with new anomalies per 1000 videos); arch flag → planner (1 phrase of 46; small sets are
  already revisited every 7 days); check_windows → planner (never run with `--yes`).
- **73 isolated nodes** are fields of the Codex dispatch JSON, not code: no action.

## Rejected (and why)

- G1 momentum columns and the momentum log line: superseded by Heat (step 10), which has the same trend, smoothed.
- Twin-phrase (channel overlap) log line: only 10% repeats overall, threshold untestable on today's data.
- Pacific gate for **later** pages: the ledger cannot see other spenders (13 unknown searches on 2026-10-09); the API's 429 stays the last word.
- `part=snippet` to stop page 2 when page 1 is off-topic: would have saved 3 of 87 searches, touches ~40 tests.
- Skip `videos.list` for known channels: 2.5% of units; units are not the limit.
- `chart=mostPopular` inside finder.py: would pollute the views norms; only as the probe in step 19.
- Suggestion "luck" ranking: wrong base population (all channels vs 1000+ subs); lift (step 17) instead.
- `PLAYLIST_DRY` (stop after 2 dry playlists): playlist order is undocumented; could skip the mixes the step exists for.
- Page tokens in `pending_search.json`: insurance on insurance; tokens' lifetime cannot be checked offline.

## Steps — exact code

### Step 01 — api(): repeat a failed non-search call twice; a non-JSON page is a network error

`git apply docs/superpowers/plans/2026-10-10-optimize/01-W2.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 532 OK

```diff
diff --git a/finder.py b/finder.py
index 06a0bf5..12e6a7f 100644
--- a/finder.py
+++ b/finder.py
@@ -7,6 +7,9 @@ their long videos, in four tabs by age and by how many long videos they have.
   is not searched, a video whose title or channel name contains one is dropped and only counted.
 - Pace: PAUSE (3 seconds) before every API call, searches included (the owner's pace). The one place every call goes
   through is `api()`.
+  A call other than a search that fails for a reason that may pass (a 5xx, a dropped or cut connection, a timeout, a
+  page that is not JSON) is made again, up to RETRIES times, after a longer pause; a search never is: it is paid for
+  even when it fails.
 - Search: each phrase keeps a cursor. A new phrase probes the 30 days ending 48 hours before the run (at most 2 pages);
   an unfinished probe restarts at its start with one-day windows. Later windows are sized for about 30 results, from
   1 to 7 days; overdue phrases catch up in windows of up to 8 days, and work older than 30 days is let go. The queue
@@ -177,6 +180,7 @@ _STOP_WORDS = frozenset((
 ).split())
 API_TIME = "%Y-%m-%dT%H:%M:%SZ"
 PAUSE = 3  # seconds before every API call, searches included (the owner's pace)
+RETRIES = 2  # a call that fails for a reason that may pass (a 5xx, a dropped connection, a page that is not JSON) is made again this many times, after a longer pause; a search never; 0 turns it off
 CRAWL_DEPTH = 4  # steps of "featured channels" away from the found channels; 0 turns the crawl off
 UNITS_PER_RUN = 8000  # of the 10,000 daily non-search units: the crawl stops once the run has spent this many
 REVISIT_DAYS = 14  # a channel's featured links, and its playlists, are read again only this many days after the last read
@@ -200,6 +204,7 @@ TAGS_FILE = "tags_ta.txt"  # what each tag of the black list of TA stands for: i
 WHITE_TAGS_FILE = "tags_white.txt"  # the same for the white list of TA, whose tags are in priority order
 LISTS_CACHE = "lists_cache.json"  # the lists of the last good read of the tab, for when it cannot be read
 CALLS = Counter()  # API answers that came back whole, by endpoint; per process, so one scheduled run is one count
+RETRIED = Counter()  # calls made again after a failure that may pass, by endpoint; said at the end of the run
 LONG_PLAYLISTS = Counter()  # long-video playlists of this process: "read" (they exist) and "missing" (a 404)
 REFUSALS: list[str] = []  # a note for every 429 or spent quota of this process, repeated at the end of the run
 log = logging.getLogger("finder")
@@ -210,6 +215,13 @@ logging.addLevelName(logging.ERROR, "ОШИБКА")
 NETWORK_ERRORS = (OSError, http.client.HTTPException)  # HTTPError, timeouts, dropped or truncated responses
 BAD_ITEM = (KeyError, TypeError, ValueError, AttributeError)  # a malformed API item is skipped, never fatal
 # (AttributeError: .get() on a null parent, where subscripting would raise TypeError)
+
+
+class BadAnswer(http.client.HTTPException, ValueError):
+    """A whole answer that is not JSON (a proxy or a portal page): a network error, so the callers that survive a dropped
+    connection survive it; a ValueError too, as json.load made it."""
+
+
 DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")
 SCHEMA = """DROP TABLE IF EXISTS anomalies;
 CREATE TABLE IF NOT EXISTS runs (run_at TEXT PRIMARY KEY, complete INTEGER NOT NULL);
@@ -615,19 +627,30 @@ def hours_since_ok(folder: Path, now: datetime) -> float:
 
 def api(endpoint: str, **params) -> dict:
     """One YouTube Data API call, after the pause. The single place every call goes through, so a 429 or a spent quota
-    is made loud here, whoever asked."""
-    # ponytail: no retries; re-running the same day spends search quota again
-    time.sleep(PAUSE)
+    is made loud here, whoever asked. A call that fails for a reason that may pass is made again (RETRIES): a 5xx, a
+    dropped or cut connection, a timeout, a page that is not JSON. A search never is: it is paid for even when it fails."""
     url = "https://www.googleapis.com/youtube/v3/%s?%s" % (endpoint, urllib.parse.urlencode(params))
     request = urllib.request.Request(url, headers={"X-Goog-Api-Key": API_KEY})
-    try:
-        with urllib.request.urlopen(request, timeout=30) as response:
-            answer = json.load(response)
-    except urllib.error.HTTPError as err:
-        note_refusal(endpoint, err)
-        raise
-    CALLS[endpoint] += 1  # only a whole answer counts: a refused or cut one spent no quota
-    return answer
+    tries = 1 if endpoint == "search" else 1 + RETRIES
+    for attempt in range(tries):
+        time.sleep(PAUSE * (1 + attempt))  # the owner's pace; a repeat waits longer
+        try:
+            with urllib.request.urlopen(request, timeout=30) as response:
+                answer = json.load(response)
+        except urllib.error.HTTPError as err:
+            note_refusal(endpoint, err)
+            if err.code < 500 or attempt == tries - 1:  # a refusal or a client error will not pass by itself
+                raise
+        except ValueError as err:
+            if attempt == tries - 1:
+                raise BadAnswer("answer is not JSON: %s" % err) from err
+        except NETWORK_ERRORS:
+            if attempt == tries - 1:
+                raise
+        else:
+            CALLS[endpoint] += 1  # only a whole answer counts: a refused or cut one spent no quota
+            return answer
+        RETRIED[endpoint] += 1
 
 
 def is_refusal(err: Exception) -> bool:
@@ -2087,6 +2110,9 @@ def log_spend() -> None:
     log.info("Расход этого запуска: поисковых запросов %d (лимит 100 в сутки на весь проект), "
              "остальных запросов %d (лимит 10000 единиц в сутки)", CALLS["search"],
              sum(CALLS.values()) - CALLS["search"])
+    if RETRIED:  # a flaky network is worth knowing about
+        log.info("Повторов запроса после сбоя: %d (%s)", sum(RETRIED.values()),
+                 ", ".join("%s %d" % item for item in sorted(RETRIED.items())))
     if LONG_PLAYLISTS:
         log.info("Плейлисты длинных видео (UULF): прочитано %d, не найдено %d",
                  LONG_PLAYLISTS["read"], LONG_PLAYLISTS["missing"])
diff --git a/test_finder.py b/test_finder.py
index 53caec9..fa20b63 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -430,7 +430,7 @@ class ParseDurationTest(unittest.TestCase):
 
 class ApiTest(unittest.TestCase):
     def setUp(self):
-        for state in (finder.CALLS, finder.REFUSALS):  # module state: it must not leak into or out of a test
+        for state in (finder.CALLS, finder.REFUSALS, finder.RETRIED):  # module state: it must not leak into or out of a test
             state.clear()
             self.addCleanup(state.clear)
 
@@ -6611,5 +6611,76 @@ class RealisticSuggestionsTests(unittest.TestCase):
         self.assertEqual((len(videos), no_tag_count), (2, 2))
         self.assertEqual(got, [])
 
+
+class ApiRetryTest(unittest.TestCase):
+    """api() repeats a call that failed for a reason that may pass; a search is paid for, so it is never repeated."""
+
+    def setUp(self):
+        for state in (finder.CALLS, finder.REFUSALS, finder.RETRIED):
+            state.clear()
+            self.addCleanup(state.clear)
+
+    def call(self, endpoint, *outcomes):
+        """api(endpoint) with urlopen giving `outcomes` one after another (an exception is raised, bytes are the body).
+        Returns (the answer or the exception, the number of requests made)."""
+        urlopen = mock.Mock(side_effect=[o if isinstance(o, BaseException) else io.BytesIO(o) for o in outcomes])
+        with mock.patch.object(finder.urllib.request, "urlopen", urlopen), mock.patch.object(finder, "API_KEY", "k"):
+            try:
+                result = finder.api(endpoint, id="x")
+            except Exception as err:
+                result = err
+        return result, urlopen.call_count
+
+    def test_a_failure_that_may_pass_is_repeated_and_the_answer_comes_through(self):
+        for error in (http_error(503, "backendError"), http_error(500, "backendError"), TimeoutError("timed out"),
+                      ConnectionResetError(), http.client.IncompleteRead(b"{"), urllib.error.URLError("dns")):
+            with self.subTest(error=type(error).__name__):
+                result, requests = self.call("videos", error, b'{"items": [1]}')
+                self.assertEqual((result, requests), ({"items": [1]}, 2))
+        self.assertEqual(finder.CALLS, {"videos": 6})  # only whole answers count
+        self.assertEqual(finder.RETRIED, {"videos": 6})
+
+    def test_it_gives_up_after_RETRIES_repeats_and_raises_the_last_error(self):
+        error = http_error(503, "backendError")
+        result, requests = self.call("channels", *[error] * (finder.RETRIES + 1))
+        self.assertIs(result, error)
+        self.assertEqual((requests, finder.CALLS), (finder.RETRIES + 1, {}))
+
+    def test_a_repeat_waits_longer_than_the_first_try(self):
+        waits = []
+        with mock.patch.object(finder, "PAUSE", 3), mock.patch.object(finder.time, "sleep", waits.append):
+            self.call("videos", TimeoutError(), TimeoutError(), b"{}")
+        self.assertEqual(waits, [3, 6, 9])
+
+    def test_a_search_a_refusal_and_a_client_error_are_never_repeated(self):
+        for endpoint, error in (("search", http_error(503, "backendError")), ("search", TimeoutError()),
+                                ("videos", http_error(429, "rateLimitExceeded")), ("videos", http_error(403, "quotaExceeded")),
+                                ("videos", http_error(404, "notFound")), ("videos", http_error(400, "badRequest"))):
+            with self.subTest(endpoint=endpoint, error=repr(error)[:40]), Records():
+                result, requests = self.call(endpoint, error, b"{}")
+            self.assertEqual((result, requests), (error, 1))
+        self.assertEqual(finder.RETRIED, {})
+
+    def test_a_whole_answer_that_is_not_json_is_a_network_error_not_a_crash(self):
+        result, requests = self.call("videos", b"<html>sign in to the wifi</html>", b'{"items": []}')
+        self.assertEqual((result, requests), ({"items": []}, 2))  # a portal page may pass
+        result, requests = self.call("search", b"<html>sign in</html>")
+        self.assertIsInstance(result, finder.NETWORK_ERRORS)  # every caller that survives a dropped connection survives it
+        self.assertIsInstance(result, ValueError)
+        self.assertEqual(requests, 1)
+
+    def test_the_retries_can_be_turned_off(self):
+        with mock.patch.object(finder, "RETRIES", 0):
+            result, requests = self.call("videos", TimeoutError(), b"{}")
+        self.assertIsInstance(result, TimeoutError)
+        self.assertEqual(requests, 1)
+
+    def test_the_repeats_are_said_once_at_the_end_of_the_run(self):
+        finder.RETRIED.update({"videos": 2, "playlistItems": 1})
+        with self.assertLogs("finder", level="INFO") as logs:
+            finder.log_spend()
+        self.assertIn("Повторов запроса после сбоя: 3 (playlistItems 1, videos 2)", [r.getMessage() for r in logs.records])
+
+
 if __name__ == "__main__":
     unittest.main()
```

### Step 02 — Keep paid search pages in pending_search.json until the run is saved

`git apply docs/superpowers/plans/2026-10-10-optimize/02-W1.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 539 OK

```diff
diff --git a/.gitignore b/.gitignore
index 966ad57..edc07c0 100644
--- a/.gitignore
+++ b/.gitignore
@@ -7,6 +7,7 @@ __pycache__/
 .superpowers/
 last_ok.txt
 lists_cache.json
+pending_search.json
 .DS_Store
 arena_champ/release/
 mac_backup_*/
diff --git a/finder.py b/finder.py
index 12e6a7f..4c301d9 100644
--- a/finder.py
+++ b/finder.py
@@ -87,6 +87,9 @@ their long videos, in four tabs by age and by how many long videos they have.
   key_score cohorts, and channel growth/crawl counts.
 - Window diagnostic: `check_windows.py` compares one multi-day search with separate daily searches; it prints a plan
   without API calls unless `--yes` is supplied.
+- Search pages are kept: after every phrase the pages read so far go to `pending_search.json`. A run that dies before
+  it saves them (a crash, a closed lid, a refusal in the next stage) leaves the file, and the next run uses those pages
+  instead of buying the same windows again (PENDING_FILE = "" turns it off). A saved run deletes it.
 - A complete run (no search or channel-check error) is done at most once per 20 hours unless a phrase is new; an
   incomplete one does not count, so the next run carries on. The crawl comes after the run is saved and does not change that.
 - The last lines of a run are its summary (with the channels per tab), the API calls it spent and the long-video
@@ -203,6 +206,7 @@ CHANNELS_FILE = "blacklist_channels.txt"  # the black list of channels (urls, @h
 TAGS_FILE = "tags_ta.txt"  # what each tag of the black list of TA stands for: its countries, languages and words
 WHITE_TAGS_FILE = "tags_white.txt"  # the same for the white list of TA, whose tags are in priority order
 LISTS_CACHE = "lists_cache.json"  # the lists of the last good read of the tab, for when it cannot be read
+PENDING_FILE = "pending_search.json"  # the search pages of a run that has not saved them yet, for the next run to use; "" turns it off
 CALLS = Counter()  # API answers that came back whole, by endpoint; per process, so one scheduled run is one count
 RETRIED = Counter()  # calls made again after a failure that may pass, by endpoint; said at the end of the run
 LONG_PLAYLISTS = Counter()  # long-video playlists of this process: "read" (they exist) and "missing" (a 404)
@@ -714,6 +718,39 @@ def search_page(keyword, published_after, published_before, page_token=None):
     return ids, response.get("nextPageToken"), total if isinstance(total, int) else None
 
 
+def keep_search(folder: Path, found_by: dict, windows: dict, stage: dict) -> None:
+    """Write every search page read so far to PENDING_FILE, so a run that dies before it saves them (a crash, a closed lid, a
+    refusal in the next stage) does not lose paid searches: the next run reads them back (load_search). Never fatal."""
+    if not (PENDING_FILE and found_by):
+        return
+    visits = {k: {"from": windows[k][0].isoformat(), "to": windows[k][1].isoformat(), "probe": windows[k][2],
+                  "pages": stage["pages"][k], "head": stage["head"].get(k, len(ids)), "ended": k in stage["exhausted"],
+                  "cut": k in stage["cut"], "ids": list(ids)} for k, ids in found_by.items()}
+    tmp = folder / (PENDING_FILE + ".tmp")
+    try:
+        tmp.write_text(json.dumps(visits, ensure_ascii=False), encoding="utf-8")
+        os.replace(tmp, folder / PENDING_FILE)
+    except OSError as err:
+        log.info("Не удалось записать %s (%s): при сбое страницы поиска этого запуска пропадут", PENDING_FILE, error_reason(err))
+    finally:
+        tmp.unlink(missing_ok=True)
+
+
+def load_search(folder: Path, searched: list[str]) -> dict[str, dict]:
+    """The visits a run that died left in PENDING_FILE, for the phrases that are still searched; {} when there is no
+    usable file."""
+    if not PENDING_FILE:
+        return {}
+    try:
+        data = json.loads((folder / PENDING_FILE).read_text(encoding="utf-8"))
+        return {k: {"from": datetime.fromisoformat(v["from"]), "to": datetime.fromisoformat(v["to"]),
+                    "probe": bool(v["probe"]), "pages": int(v["pages"]), "head": int(v["head"]),
+                    "ended": bool(v["ended"]), "cut": bool(v["cut"]), "ids": [str(i) for i in v["ids"]]}
+                for k, v in data.items() if k in searched}
+    except (OSError, *BAD_ITEM):
+        return {}
+
+
 # Devanagari, then Gurmukhi to Malayalam. Left out on purpose: Bengali (0980-09FF), and the signs all scripts share,
 # the om sign (0950) and the dandas (0964-0965), which a meditation title or a Bengali title has.
 INDIC = re.compile("[\u0900-\u094f\u0951-\u0963\u0966-\u097f\u0a00-\u0d7f]")
@@ -1873,6 +1910,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
         return empty
 
     memory, weights, last, before = {}, {}, None, 0
+    resumed = load_search(folder, searched)  # the pages of a run that died after its searches
     if (folder / "finder.db").exists():
         with closing(sqlite3.connect(folder / "finder.db")) as con:
             prepare(con)
@@ -1887,8 +1925,8 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
                      (now - datetime.fromisoformat(last)).total_seconds() / 3600, RUN_EVERY_HOURS)
             return {**empty, "recent": True, "table": write_table(folder, white_order=white_order, now=now, phrases=keywords, blocked=suggestion_blocked)}
 
-    plan = plan_visits(searched, memory, weights, now)
-    idle = not plan
+    plan = [visit for visit in plan_visits(searched, memory, weights, now) if visit[0] not in resumed]
+    idle = not plan and not resumed
     found_by: dict[str, dict[str, None]] = {}
     video_ids: dict[str, None] = {}
     windows, let_go = {}, {}
@@ -1898,6 +1936,22 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
     search_requests = 0
     tokens = {}
     order = [keyword for keyword, _, _, _ in plan]
+    for keyword, v in resumed.items():  # paid for by a run that died: used as if read now
+        windows[keyword] = (v["from"], v["to"], v["probe"])
+        old = memory.get(keyword)
+        if old and not old["wide"]:
+            let_go[keyword] = max(0.0, (v["from"] - old["cursor"]).total_seconds() / 86400)
+        stage["pages"][keyword], stage["head"][keyword] = v["pages"], v["head"]
+        if v["ended"]:
+            stage["exhausted"].add(keyword)
+        if v["cut"]:
+            stage["cut"].add(keyword)
+        found_by[keyword] = dict.fromkeys(v["ids"])
+        video_ids.update(found_by[keyword])
+        search_requests += v["pages"]
+    if resumed:
+        log.warning("Ничего делать не нужно: прошлый запуск не успел сохранить поиск, беру его страницы "
+                    "(фраз %d, видео %d, поисков %d) и не ищу их заново", len(resumed), len(video_ids), search_requests)
 
     def read_page(keyword, index):
         nonlocal search_error, failed_index, complete, quota_hit, search_requests
@@ -1941,6 +1995,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
             if not tokens[keyword]:
                 stage["exhausted"].add(keyword)
                 break
+        keep_search(folder, found_by, windows, stage)
         if search_error:
             break
 
@@ -1957,6 +2012,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
                 extra += 1
                 if not tokens[keyword]:
                     stage["exhausted"].add(keyword)
+            keep_search(folder, found_by, windows, stage)
             if search_error:
                 break
 
@@ -2073,6 +2129,8 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
                             suggest_hits)
             con.execute("DELETE FROM suggest_hits WHERE run_at < ?",
                         (stamp(now - timedelta(days=SUGGEST_KEEP_DAYS)),))
+        if PENDING_FILE:
+            (folder / PENDING_FILE).unlink(missing_ok=True)  # saved: nothing left to resume
 
         tagged = sum(bool(candidate_terms(v)) for v in qualified.values())
         tag_share = tagged / len(qualified) if qualified else 0.0
diff --git a/test_finder.py b/test_finder.py
index fa20b63..6c00128 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -6682,5 +6682,93 @@ class ApiRetryTest(unittest.TestCase):
         self.assertIn("Повторов запроса после сбоя: 3 (playlistItems 1, videos 2)", [r.getMessage() for r in logs.records])
 
 
+class ResumeSearchTest(RunCase):
+    """The pages a run paid for are kept on disk, so a run that dies before it saves them does not buy them twice."""
+
+    def search_then_die(self, error, now=NOW, keywords=("a",)):
+        """run() whose videos.list fails with `error`: the run dies after its search stage."""
+        inner = self.fake
+
+        def broken(endpoint, **params):
+            if endpoint == "videos":
+                raise error
+            return inner(endpoint, **params)
+
+        with mock.patch.object(finder, "api", broken), self.assertRaises(Exception):
+            finder.run(list(keywords), [], self.folder, now)
+
+    def test_a_run_that_dies_after_its_searches_does_not_search_again(self):
+        self.fake.search = {("a", None): search_page(["v_new", "v_young"]), ("b", None): search_page(["v_old"])}
+        self.search_then_die(http_error(503, "backendError"), keywords=("a", "b"))
+        self.assertEqual(self.searches(), ["a", "b"])
+        self.assertFalse(self.db.exists() and self.query("SELECT * FROM funnel"))  # nothing was saved
+        later = NOW + timedelta(hours=1)
+        self.fake.calls.clear()
+        stats = self.run_finder(["a", "b"], later)
+        self.assertEqual(self.searches(), [])  # not one paid search again
+        self.assertEqual((stats["keywords"], stats["videos"], stats["anomalies"]), (2, 3, 2))
+        self.assertEqual(set(self.snapshots(later)), {"C_new", "C_young"})
+        rows = {r["keyword"]: r for r in self.query("SELECT * FROM funnel")}
+        self.assertEqual({k: (r["found"], r["searches"], r["probe"]) for k, r in rows.items()}, {"a": (2, 1, 1), "b": (1, 1, 1)})
+        self.assertEqual(rows["a"]["window_to"], finder.stamp(NOW - timedelta(hours=finder.INDEX_LAG_HOURS)))  # the window of the dead run
+        self.assertFalse((self.folder / finder.PENDING_FILE).exists())  # saved: nothing left to resume
+
+    def test_a_refusal_in_the_next_stage_loses_nothing_either(self):
+        self.fake.search = {("a", None): search_page(["v_new"])}
+        self.search_then_die(http_error(403, "quotaExceeded"))
+        self.fake.calls.clear()
+        self.run_finder(["a"], NOW + timedelta(hours=1))
+        self.assertEqual(self.searches(), [])
+        self.assertEqual(self.funnel()["a"]["found"], 1)
+
+    def test_the_resumed_pages_count_against_the_budget_of_the_run(self):
+        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page([])}
+        self.search_then_die(http_error(503, "backendError"))
+        self.fake.calls.clear()
+        with mock.patch.object(finder, "SEARCH_BUDGET", 1):
+            self.run_finder(["a", "b"], NOW + timedelta(hours=1))
+        self.assertEqual(self.searches(), [])  # the one search of the budget is the dead run's page of "a"
+
+    def test_a_phrase_that_left_the_list_is_not_resumed_and_the_file_goes(self):
+        self.fake.search = {("a", None): search_page(["v_new"]), ("c", None): search_page([])}
+        self.search_then_die(http_error(503, "backendError"))
+        self.fake.calls.clear()
+        self.run_finder(["c"], NOW + timedelta(hours=1))
+        self.assertEqual(self.searches(), ["c"])
+        self.assertEqual(list(self.funnel()), ["c"])
+        self.assertFalse((self.folder / finder.PENDING_FILE).exists())
+
+    def test_an_unreadable_file_is_ignored_and_a_run_that_found_nothing_leaves_none(self):
+        (self.folder / finder.PENDING_FILE).write_text("{not json", encoding="utf-8")
+        self.fake.search = {("a", None): search_page([])}
+        stats = self.run_finder(["a"], NOW)
+        self.assertEqual((self.searches(), stats["keywords"]), (["a"], 1))
+        self.assertFalse((self.folder / finder.PENDING_FILE).exists())
+
+    def test_the_pages_of_the_phrases_read_before_a_crash_in_the_search_stage_are_kept(self):
+        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page(["v_young"])}
+        inner = self.fake
+
+        def dies_on_b(endpoint, **params):
+            if endpoint == "search" and params["q"] == "b":
+                raise RuntimeError("the lid is closed")
+            return inner(endpoint, **params)
+
+        with mock.patch.object(finder, "api", dies_on_b), self.assertRaises(RuntimeError):
+            finder.run(["a", "b"], [], self.folder, NOW)
+        self.fake.calls.clear()
+        self.run_finder(["a", "b"], NOW + timedelta(hours=1))
+        self.assertEqual(self.searches(), ["b"])  # "a" was paid for
+        self.assertEqual({k: r["found"] for k, r in self.funnel().items()}, {"a": 1, "b": 1})
+
+    def test_the_file_can_be_turned_off(self):
+        self.fake.search = {("a", None): search_page(["v_new"])}
+        with mock.patch.object(finder, "PENDING_FILE", ""):
+            self.search_then_die(http_error(503, "backendError"))
+            self.fake.calls.clear()
+            self.run_finder(["a"], NOW + timedelta(hours=1))
+        self.assertEqual(self.searches(), ["a"])
+
+
 if __name__ == "__main__":
     unittest.main()
```

### Step 03 — A failed channel check skips only that channel (decision D2)

`git apply docs/superpowers/plans/2026-10-10-optimize/03-Q3.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 543 OK

```diff
diff --git a/finder.py b/finder.py
index 4c301d9..1af750d 100644
--- a/finder.py
+++ b/finder.py
@@ -187,7 +187,7 @@ RETRIES = 2  # a call that fails for a reason that may pass (a 5xx, a dropped co
 CRAWL_DEPTH = 4  # steps of "featured channels" away from the found channels; 0 turns the crawl off
 UNITS_PER_RUN = 8000  # of the 10,000 daily non-search units: the crawl stops once the run has spent this many
 REVISIT_DAYS = 14  # a channel's featured links, and its playlists, are read again only this many days after the last read
-CRAWL_ERRORS_IN_A_ROW = 5  # the crawl skips a channel that fails with an error, and stops after this many in a row
+CRAWL_ERRORS_IN_A_ROW = 5  # the crawl, and the check of the channels the search found, skip a channel that fails with an error, and stop after this many in a row
 FROM_SEARCH = "поиск"  # the source of a channel the search phrases found (the other source is a channel's url)
 MAX_RUN_SHEETS = 90
 STALE_HOURS = 30  # no successful run for longer than this is an error
@@ -2061,15 +2061,25 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
         ta_channels |= ta_seen
         snapshots, stopped = [], set()
         ranks = {}
+        failed_in_a_row = 0
         for index, ch in enumerate(big, 1):
             try:
                 result = check_channel(ch, cutoff, ta, white)
             except NETWORK_ERRORS as err:
-                log.warning("Ничего делать не нужно: проверка каналов остановлена на %d из %d (%s), "
-                            "проверенные сохранены", index, len(big), error_reason(err))
                 complete = False
-                stopped.update(c["channel_id"] for c in big[index - 1:])
-                break
+                failed_in_a_row += 1
+                if is_refusal(err) or failed_in_a_row >= CRAWL_ERRORS_IN_A_ROW:  # a refusal, or the API is down: stop
+                    log.warning("Ничего делать не нужно: проверка каналов остановлена на %d из %d (%s), "
+                                "проверенные сохранены", index, len(big), error_reason(err))
+                    stopped.update(c["channel_id"] for c in big[index - 1:])
+                    break
+                # one bad answer (a 500, a timeout, a 403 on a suspended channel) costs the windows of this channel's
+                # phrases only, not the searches of the whole day
+                log.warning("Канал не проверен: %s (%s); окна его фраз прочитаю заново, иду дальше",
+                            ch["url"], error_reason(err))
+                stopped.add(ch["channel_id"])
+                continue
+            failed_in_a_row = 0
             if result is None:
                 continue
             cid = ch["channel_id"]
diff --git a/test_finder.py b/test_finder.py
index 6c00128..1cfe65c 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -47,6 +47,7 @@ QUOTA_INFO = "Ничего делать не нужно: квота поиска
 RECENT_INFO = "Ничего делать не нужно: полный поиск уже был %.1f ч назад, следующий не раньше чем через %d ч после него"
 SEARCH_STOPPED = "Ничего делать не нужно: поиск остановлен на фразе %d из %d (%s), продолжаю с найденным: видео %d"
 CHECKS_STOPPED = "Ничего делать не нужно: проверка каналов остановлена на %d из %d (%s), проверенные сохранены"
+SKIPPED_CHECK = "Канал не проверен: %s (%s); окна его фраз прочитаю заново, иду дальше"
 LOCKED = "Закройте аномалии.xlsx в Excel: таблица открыта и не обновилась; данные сохранены, следующий запуск её перепишет"
 ALL_DROPPED = "Исправьте keywords.txt, blacklist.txt или tags_ta.txt: все фразы (%d) попали в чёрные списки"
 COUNTER_INFO = ("Расход этого запуска: поисковых запросов %d (лимит 100 в сутки на весь проект), "
@@ -2161,19 +2162,54 @@ class RunTest(RunCase):
         self.assertFalse(stats["quota_hit"])
         self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})
 
-    def test_channel_checks_stop_at_an_error_and_keep_confirmed_anomalies(self):
+    def test_a_channel_whose_check_fails_is_skipped_and_the_others_are_checked(self):
         self.fake.playlists[("UULF_old", None)] = ("error", 503, "backendError")  # 2nd of the 4 big channels
         with self.assertLogs("finder", level="WARNING") as logs:
             stats = self.run_finder(["a"], NOW)
         self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
-                         [(logging.WARNING, CHECKS_STOPPED % (2, 4, "backendError"))])
-        self.assertEqual((stats["channels"], stats["anomalies"]), (4, 1))
-        self.assertEqual(set(self.snapshots()), {"C_new"})  # the one confirmed before the error is stored
-        self.assertEqual([r[2] for r in self.sheet(NOW)[1:]], ["https://www.youtube.com/@newlofi"])
-        self.assertEqual(self.fake.playlists_requested(), ["UULF_new", "UULF_old"])  # the 3rd and 4th are never requested
-        self.assertEqual(self.query("SELECT run_at FROM runs"), [{"run_at": finder.stamp(NOW)}])
+                         [(logging.WARNING, SKIPPED_CHECK % ("https://www.youtube.com/channel/C_old", "backendError"))])
+        self.assertEqual((stats["channels"], stats["anomalies"]), (4, 2))
+        self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})  # the 3rd and 4th are checked after the error
+        self.assertEqual(self.fake.playlists_requested(), ["UULF_new", "UULF_old", "UULF_many", "UULF_young"])
+        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 0}])
+
+    def test_only_the_phrases_of_a_skipped_channel_are_read_again(self):
+        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page(["v_young"])}
+        self.fake.playlists[("UULF_new", None)] = ("error", 503, "backendError")
+        with self.assertLogs("finder", level="WARNING"):
+            self.run_finder(["a", "b"], NOW)
+        self.assertEqual(list(self.funnel()), ["b"])  # the probe of "a" holds the skipped channel: it leaves no row
+        self.assertEqual(set(self.snapshots()), {"C_young"})
+        self.fake.playlists[("UULF_new", None)] = page(["2026-09-30T00:00:00Z", "2026-08-20T10:00:00Z"], ids=["v_new", "u_new_a"])
+        self.fake.calls.clear()
+        self.run_finder(["a", "b"], NOW + timedelta(hours=1))
+        self.assertEqual(self.searches(), ["a"])  # "b" was done
+        self.assertEqual(set(self.snapshots(NOW + timedelta(hours=1))), {"C_new", "C_young"})
+
+    def run_seven(self, failing, code=503, reason="backendError"):
+        """Seven young channels A to G; the long-video playlist of each channel in `failing` answers with an error."""
+        self.fake = young_channels(*[(name, 2000, 10, 20) for name in "ABCDEFG"])
+        for name in failing:
+            self.fake.playlists[("UULF_" + name, None)] = ("error", code, reason)
+        with self.assertLogs("finder", level="WARNING") as logs:
+            self.run_finder(["t"], NOW)
+        return [r.getMessage() for r in logs.records]
+
+    def test_five_failed_checks_in_a_row_stop_the_checks(self):
+        self.assertEqual(self.run_seven("ABCDE")[-1], CHECKS_STOPPED % (5, 7, "backendError"))
+        self.assertEqual(self.fake.playlists_requested(), ["UULF_" + name for name in "ABCDE"])
+
+    def test_a_good_check_between_failures_resets_the_count(self):
+        messages = self.run_seven("ABCEF")  # D is fine: never five failures in a row
+        self.assertEqual(len(messages), 5)
+        self.assertFalse(any(message.startswith("Ничего делать не нужно: проверка") for message in messages))
+        self.assertEqual(len(self.fake.playlists_requested()), 7)
+
+    def test_a_refusal_stops_the_checks_at_once(self):
+        self.assertEqual(self.run_seven("B", 429, "rateLimitExceeded")[-1], CHECKS_STOPPED % (2, 7, "rateLimitExceeded"))
+        self.assertEqual(self.fake.playlists_requested(), ["UULF_A", "UULF_B"])
 
-    def test_a_network_error_in_top_video_stops_the_checks_too(self):
+    def test_a_network_error_in_top_video_skips_that_channel_too(self):
         self.fake = young_channels(("A", 2000, 10, 20), ("B", 3000, 10, 20), ("C", 4000, 10, 20))
         inner = self.fake
 
@@ -2185,10 +2221,10 @@ class RunTest(RunCase):
         with mock.patch.object(finder, "api", flaky), self.assertLogs("finder", level="WARNING") as logs:
             stats = finder.run(["t"], [], self.folder, NOW)
         self.assertEqual([(r.levelno, r.getMessage()) for r in logs.records],
-                         [(logging.WARNING, CHECKS_STOPPED % (2, 3, "backendError"))])
-        self.assertEqual((stats["channels"], stats["anomalies"]), (3, 1))
-        self.assertEqual(set(self.snapshots()), {"C_A"})  # confirmed before the error: kept; B has none; C never checked
-        self.assertEqual(inner.playlists_requested(), ["UULF_A", "UULF_B"])
+                         [(logging.WARNING, SKIPPED_CHECK % ("https://www.youtube.com/channel/C_B", "backendError"))])
+        self.assertEqual((stats["channels"], stats["anomalies"]), (3, 2))
+        self.assertEqual(set(self.snapshots()), {"C_A", "C_C"})  # B has none; C is checked after it
+        self.assertEqual(inner.playlists_requested(), ["UULF_A", "UULF_B", "UULF_C"])
         self.assertTrue((self.folder / "last_ok.txt").exists())
 
     def test_malformed_api_items_never_abort_the_run(self):
```

### Step 04 — Crawl: mark a channel read only after its kids are checked

`git apply docs/superpowers/plans/2026-10-10-optimize/04-W4.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 544 OK

```diff
diff --git a/finder.py b/finder.py
index 1af750d..ff80a67 100644
--- a/finder.py
+++ b/finder.py
@@ -1733,10 +1733,6 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
             except NETWORK_ERRORS as err:
                 skip(err)
                 continue
-            with con:
-                con.execute("UPDATE crawled SET links_at = ?, playlists_at = ? WHERE channel_id = ?",
-                            (links, lists, channel_id))
-            read[channel_id] = (links, lists)
             opened += 1
             streak = 0
             for ch in found:
@@ -1776,6 +1772,10 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
                                 credit[keyword] += 1 / len(roots)
                 if depth + 1 < CRAWL_DEPTH and ch["music"]:
                     push(ch["channel_id"], ch["url"], rank, young, depth + 1, roots)
+            with con:  # only now: a refusal in the middle of the kids leaves the channel due, so the next run asks again
+                con.execute("UPDATE crawled SET links_at = ?, playlists_at = ? WHERE channel_id = ?",
+                            (links, lists, channel_id))
+            read[channel_id] = (links, lists)
             if opened % 50 == 0:
                 log.info("Обход: открыто каналов %d, в очереди %d, аномалий %d, потрачено единиц %d",
                          opened, len(queue), saved, sum(CALLS.values()) - CALLS["search"])
diff --git a/test_finder.py b/test_finder.py
index 1cfe65c..11d0145 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -3033,6 +3033,19 @@ class CrawlTest(RunCase):
         self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])
         self.assertEqual(self.funnel()["t"]["anomalies"], 1)  # the funnel is the search's: the crawl has no row in it
 
+    def test_a_refusal_in_the_middle_of_the_kids_leaves_the_channel_due_for_the_next_run(self):
+        for name in ("K1", "K2", "K3"):
+            self.add(name)
+        self.feature("seed", "K1", "K2", "K3")
+        self.raise_on[("playlistItems", "UULF_K2")] = http_error(429, "rateLimitExceeded")  # K2's check is refused
+        self.run_finder()
+        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1"})
+        self.assertEqual(self.query("SELECT links_at FROM crawled WHERE channel_id = 'C_seed'"), [{"links_at": None}])
+        self.raise_on.clear()
+        later = NOW + timedelta(hours=21)
+        self.run_finder(now=later)
+        self.assertEqual(set(self.snapshots(later)), {"C_seed", "C_K1", "C_K2", "C_K3"})  # the kids were not given up for 14 days
+
     def test_the_run_sheet_shows_the_crawled_channel_with_its_source_as_a_link(self):
         self.add("kid", subs=3000, age=30)
         self.feature("seed", "kid")
```

### Step 05 — Quota day = since midnight Pacific; count only answered searches; reset-time log line (decision D3)

`git apply docs/superpowers/plans/2026-10-10-optimize/05-Q5.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 551 OK

```diff
diff --git a/finder.py b/finder.py
index ff80a67..6f0c8de 100644
--- a/finder.py
+++ b/finder.py
@@ -16,9 +16,10 @@ their long videos, in four tabs by age and by how many long videos they have.
   favors phrases that have waited longest, adjusted by key_score, and each run uses at most 100 search requests.
   A non-probe window is wide when a completed window returns at least 45 videos per day, or a short window is sampled;
   the flag applies to its next visit. That visit reads one page first, then a second page may use spare quota, at most 15 times and
-  only while the last 24 hours (including this run) have fewer than 80 searches. Phrase matching estimates the on-topic
-  result count after classification; it does not stop search reads. One new phrase bypasses the 20-hour pause. A small
-  exhausted or estimated on-topic set with a fresh anomaly can be flagged as an arch-anomaly; its chance is displayed
+  only while the quota day (Google refills the 100 searches at midnight Pacific time, worked out by hand, see
+  PACIFIC_QUOTA_DAY; the funnel is the ledger) has fewer than 80 searches including this run. Phrase matching
+  estimates the on-topic result count after classification; it does not stop search reads. One new phrase bypasses
+  the 20-hour pause. A small exhausted or estimated on-topic set with a fresh anomaly can be flagged as an arch-anomaly; its chance is displayed
   beside the flag.
 - Long videos: what YouTube's "Videos" tab shows. Shorts never count, live streams neither. They are read from the
   channel's long-form playlist ("UULF" + the rest of its uploads playlist's id, undocumented), whose size is the
@@ -142,7 +143,8 @@ DUE_SLACK_HOURS = 4        # runs are at least RUN_EVERY_HOURS (20) apart, not 2
 SPLIT_DAYS = 1.25          # a longer window that was not read to the end is searched again from its start, short
 WIDE_FOUND = 45            # a one-day window with this many videos, or not read to the end, marks a wide phrase
 DEEP_PAGES = 2             # a wide phrase gets a page 2 when the budget allows (it also measures what page 1 misses) ...
-DEEP_MAX, DEEP_UNTIL = 15, 80   # ... at most this many such searches a run, and only while the last 24 hours (this run included) hold fewer than DEEP_UNTIL
+DEEP_MAX, DEEP_UNTIL = 15, 80   # ... at most this many such searches a run, and only while the quota day (this run included) holds fewer than DEEP_UNTIL
+PACIFIC_QUOTA_DAY = True   # the quota day starts at the last midnight Pacific time, when Google refills the searches; False = the last 24 hours
 NEW_PRIORITY = 3.0         # a never-searched phrase ranks like one that has waited 3 days
 WEIGHT_MIN, WEIGHT_MAX = 0.5, 2.0   # the order of the queue moves at most so much by key_score
 SMALL_PER_DAY, SMALL_VIDEOS = 5, 50   # a small result set (archanomaly): at most this many videos a day, and this many in all
@@ -629,6 +631,31 @@ def hours_since_ok(folder: Path, now: datetime) -> float:
     return (now - datetime.fromisoformat(path.read_text(encoding="utf-8-sig").strip())).total_seconds() / 3600
 
 
+def pacific_offset(at: datetime) -> int:
+    """Hours Pacific time is behind UTC at `at` (aware): 7 in summer time, from the second Sunday of March 10:00 UTC to the
+    first Sunday of November 09:00 UTC, else 8. Done by hand: Windows has no time zone database."""
+    at = at.astimezone(timezone.utc)
+    march = datetime(at.year, 3, 8, 10, tzinfo=timezone.utc)
+    march += timedelta(days=(6 - march.weekday()) % 7)
+    november = datetime(at.year, 11, 1, 9, tzinfo=timezone.utc)
+    november += timedelta(days=(6 - november.weekday()) % 7)
+    return 7 if march <= at < november else 8
+
+
+def quota_day_start(now: datetime) -> datetime:
+    """The last midnight Pacific time before `now`, in UTC: Google refills the 100 search calls then, not 24 hours after use."""
+    now = now.astimezone(timezone.utc)
+    start = (now - timedelta(hours=pacific_offset(now))).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=8)
+    return start - timedelta(hours=1) if pacific_offset(start) == 7 else start  # the offset of that midnight, not of `now`
+
+
+def searches_today(con: sqlite3.Connection, now: datetime) -> int:
+    """Search calls that earlier runs made since the last midnight Pacific time, from the funnel (the last 24 hours when
+    PACIFIC_QUOTA_DAY is off)."""
+    after, since = (">=", quota_day_start(now)) if PACIFIC_QUOTA_DAY else (">", now - timedelta(hours=24))
+    return con.execute("SELECT COALESCE(SUM(searches), 0) FROM funnel WHERE run_at %s ?" % after, (stamp(since),)).fetchone()[0]
+
+
 def api(endpoint: str, **params) -> dict:
     """One YouTube Data API call, after the pause. The single place every call goes through, so a 429 or a spent quota
     is made loud here, whoever asked. A call that fails for a reason that may pass is made again (RETRIES): a 5xx, a
@@ -1916,8 +1943,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
             prepare(con)
             memory, weights = search_memory(con)
             last = con.execute("SELECT max(run_at) FROM runs WHERE complete = 1").fetchone()[0]
-            before = con.execute("SELECT COALESCE(SUM(searches), 0) FROM funnel WHERE run_at > ?",
-                                  (stamp(now - timedelta(hours=24)),)).fetchone()[0]
+            before = searches_today(con, now)
         new_phrase = any(keyword not in memory for keyword in searched)
         if last and not new_phrase and now - datetime.fromisoformat(last) < timedelta(hours=RUN_EVERY_HOURS):
             log.info("Ничего делать не нужно: полный поиск уже был %.1f ч назад, "
@@ -1956,7 +1982,6 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
     def read_page(keyword, index):
         nonlocal search_error, failed_index, complete, quota_hit, search_requests
         found_by.setdefault(keyword, {})  # T0-FIX: retain a successful empty visit before a later request hits quota.
-        search_requests += 1
         try:
             ids, token, _ = search_page(keyword, windows[keyword][0].astimezone(timezone.utc).strftime(API_TIME),
                                         windows[keyword][1].astimezone(timezone.utc).strftime(API_TIME),
@@ -1970,6 +1995,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
             else:
                 stage["cut"].add(keyword)
             return False
+        search_requests += 1  # only a whole answer spent a search: a refused call did not
         stage["pages"][keyword] += 1
         tokens[keyword] = token
         if stage["pages"][keyword] == 1:
@@ -2037,6 +2063,12 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
              len(order), len(searched), sum(probe for _, _, _, probe in plan), search_requests, SEARCH_BUDGET,
              len(found_by), len(video_ids),
              "; известные фразы просят не меньше %.0f поисков в сутки" % asked if asked else "")
+    if PACIFIC_QUOTA_DAY:
+        reset = quota_day_start(quota_day_start(now) + timedelta(hours=30))
+        log.info("Квота поиска, сутки по Тихому океану: до этого запуска потрачено %d, в этом %d, остаток по журналу %d из %d; "
+                 "сброс в %s по часам этого ПК, через %.1f ч", before, search_requests,
+                 max(0, SEARCH_BUDGET - before - search_requests), SEARCH_BUDGET, reset.astimezone().strftime("%H:%M"),
+                 (reset - now).total_seconds() / 3600)
 
     banned_ids = resolve_channels(banned)
     videos = classify_videos(list(video_ids), blacklist, ta)
diff --git a/test_finder.py b/test_finder.py
index 11d0145..104056f 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -1440,6 +1440,46 @@ class HoursSinceOkTest(unittest.TestCase):
             self.assertEqual(finder.hours_since_ok(folder, NOW + timedelta(hours=5, minutes=30)), 5.5)  # file not rewritten
 
 
+class QuotaDayTest(unittest.TestCase):
+    """The search quota is refilled at midnight Pacific time (07:00 UTC in summer time, else 08:00), worked out by hand."""
+
+    def test_summer_time_starts_on_the_second_sunday_of_march_and_ends_on_the_first_sunday_of_november(self):
+        at = lambda *parts: datetime(*parts, tzinfo=timezone.utc)
+        for when, hours in ((at(2026, 3, 8, 9, 59), 8), (at(2026, 3, 8, 10, 0), 7), (at(2026, 10, 10, 12, 0), 7),
+                            (at(2026, 11, 1, 8, 59), 7), (at(2026, 11, 1, 9, 0), 8), (at(2026, 12, 1, 0, 0), 8),
+                            (at(2027, 3, 14, 9, 59), 8), (at(2027, 3, 14, 10, 0), 7),
+                            (at(2027, 11, 7, 8, 59), 7), (at(2027, 11, 7, 9, 0), 8)):
+            self.assertEqual(finder.pacific_offset(when), hours, when)
+
+    def test_the_quota_day_starts_at_the_last_midnight_pacific_time(self):
+        at = lambda *parts: datetime(*parts, tzinfo=timezone.utc)
+        for now, start in ((at(2026, 10, 10, 12, 0), at(2026, 10, 10, 7, 0)),
+                           (at(2026, 10, 10, 6, 59), at(2026, 10, 9, 7, 0)),
+                           (at(2026, 10, 10, 7, 0), at(2026, 10, 10, 7, 0)),
+                           (at(2026, 12, 10, 7, 59), at(2026, 12, 9, 8, 0)),
+                           (at(2026, 12, 10, 8, 0), at(2026, 12, 10, 8, 0)),
+                           (at(2026, 3, 8, 7, 59), at(2026, 3, 7, 8, 0)),    # the day summer time begins has 23 hours
+                           (at(2026, 3, 8, 12, 0), at(2026, 3, 8, 8, 0)),
+                           (at(2026, 3, 9, 6, 59), at(2026, 3, 8, 8, 0)),
+                           (at(2026, 3, 9, 7, 0), at(2026, 3, 9, 7, 0)),
+                           (at(2026, 11, 1, 12, 0), at(2026, 11, 1, 7, 0)),  # the day it ends has 25
+                           (at(2026, 11, 2, 7, 59), at(2026, 11, 1, 7, 0)),
+                           (at(2026, 11, 2, 8, 0), at(2026, 11, 2, 8, 0))):
+            self.assertEqual(finder.quota_day_start(now), start, now)
+
+    def test_searches_today_counts_the_funnel_from_that_midnight_on(self):
+        con = sqlite3.connect(":memory:")
+        finder.prepare(con)
+        for run_at, searches in (("2026-10-10T06:59:59+00:00", 40), ("2026-10-10T07:00:00+00:00", 30),
+                                 ("2026-10-10T09:00:00+00:00", None), ("2026-10-10T10:00:00+00:00", 5)):
+            con.execute("INSERT INTO funnel (run_at, keyword, found, blacklisted, ta, live_or_bad, too_short, qualified,"
+                        " channels, anomalies, cut, searches) VALUES (?, 'k', 0, 0, 0, 0, 0, 0, 0, 0, 0, ?)",
+                        (run_at, searches))
+        self.assertEqual(finder.searches_today(con, datetime(2026, 10, 10, 12, 0, tzinfo=timezone.utc)), 35)
+        self.assertEqual(finder.searches_today(con, datetime(2026, 10, 10, 6, 0, tzinfo=timezone.utc)), 75)
+        con.close()
+
+
 class RunCase(unittest.TestCase):
     """Base of the run() tests: a temp folder and a fake API with a few channels. Has no tests of its own."""
 
@@ -1729,15 +1769,15 @@ class CursorRunMatrixTests(RunCase):
                          (2, 50, 100, 0))
 
 
-    def test_wide_second_page_stops_when_this_run_reaches_eighty_in_rolling_day(self):
+    def test_wide_second_page_stops_when_this_run_reaches_eighty_in_the_pacific_day(self):
         ids = ["wide_%03d" % n for n in range(125)]
         published = NOW - timedelta(days=2) - timedelta(hours=12)
         self.seed_visit("wide", NOW - timedelta(days=3),
                         NOW - timedelta(days=4), NOW - timedelta(days=3),
                         found=50, exhausted=1)
-        spent_at = NOW - timedelta(hours=23)
+        spent_at = NOW - timedelta(hours=1)  # NOW is 20:00 Pacific time (Oct 6): the day began at 07:00 UTC on Oct 6
         self.seed_visit("spent", spent_at, NOW - timedelta(days=10),
-                        NOW - timedelta(days=9), searches=79)
+                        NOW - timedelta(days=9), searches=79, complete=0)  # an incomplete run: the 20 hour pause is not on
         self.fake = FakeAPI(search={("wide", None): dated(ids, published)})
 
         self.run_finder(["wide"], NOW)
@@ -1748,6 +1788,57 @@ class CursorRunMatrixTests(RunCase):
         self.assertNotIn("pageToken", calls[0])
         self.assertEqual(row["searches"], 1)
 
+    def test_searches_before_the_last_midnight_pacific_time_are_a_new_quota_day_not_a_rolling_one(self):
+        ids = ["wide_%03d" % n for n in range(125)]
+        published = NOW - timedelta(days=2) - timedelta(hours=12)
+        self.seed_visit("wide", NOW - timedelta(days=3),
+                        NOW - timedelta(days=4), NOW - timedelta(days=3),
+                        found=50, exhausted=1)
+        self.seed_visit("spent", NOW - timedelta(hours=23), NOW - timedelta(days=10),
+                        NOW - timedelta(days=9), searches=79)  # 04:00 UTC on Oct 6: before 07:00, yesterday's quota
+        self.fake = FakeAPI(search={("wide", None): dated(ids, published)})
+
+        self.run_finder(["wide"], NOW)
+
+        self.assertEqual([call.get("pageToken") for call in self.search_calls()], [None, "50"])
+
+    def test_the_last_24_hours_count_again_when_the_pacific_day_is_off(self):
+        ids = ["wide_%03d" % n for n in range(125)]
+        published = NOW - timedelta(days=2) - timedelta(hours=12)
+        self.seed_visit("wide", NOW - timedelta(days=3),
+                        NOW - timedelta(days=4), NOW - timedelta(days=3),
+                        found=50, exhausted=1)
+        self.seed_visit("spent", NOW - timedelta(hours=23), NOW - timedelta(days=10),
+                        NOW - timedelta(days=9), searches=79)
+        self.fake = FakeAPI(search={("wide", None): dated(ids, published)})
+
+        with mock.patch.object(finder, "PACIFIC_QUOTA_DAY", False), self.assertLogs("finder", level="INFO") as logs:
+            self.run_finder(["wide"], NOW)
+
+        self.assertEqual([call.get("pageToken") for call in self.search_calls()], [None])
+        self.assertFalse([r for r in logs.records if r.getMessage().startswith("Квота поиска, сутки по Тихому океану")])
+
+    def test_the_log_says_how_many_searches_are_left_and_when_the_quota_comes_back(self):
+        self.seed_visit("spent", NOW - timedelta(hours=1), NOW - timedelta(days=10),
+                        NOW - timedelta(days=9), searches=10)
+        self.fake = FakeAPI(search={("a", None): search_page(["v_new"], "a2"), ("a", "a2"): search_page(["v_young"])})
+
+        with self.assertLogs("finder", level="INFO") as logs:
+            self.run_finder(["a"], NOW)
+
+        line = [r.getMessage() for r in logs.records if r.getMessage().startswith("Квота поиска, сутки по Тихому океану")]
+        self.assertEqual(len(line), 1)
+        self.assertIn("потрачено 10, в этом 2, остаток по журналу 88 из 100; сброс в", line[0])
+        self.assertTrue(line[0].endswith("через 4.0 ч"))  # NOW is 03:00 UTC: the reset is at 07:00 UTC, midnight Pacific time
+
+    def test_a_refused_search_is_not_counted_as_spent(self):
+        self.fake = FakeAPI(search={("a", None): search_page(["v_new"], "a2"), ("a", "a2"): ("error", 429, "rateLimitExceeded")})
+
+        with self.assertLogs("finder", level="INFO") as logs:
+            self.run_finder(["a"], NOW)
+
+        self.assertIn("потрачено поисков 1 из 100", [r.getMessage() for r in logs.records if r.getMessage().startswith("Поиск:")][0])
+
     def test_search_budget_is_one_hundred_and_budget_use_is_not_a_quota_error(self):
         keywords = ["budget_%03d" % n for n in range(finder.SEARCH_BUDGET + 1)]
         self.fake = FakeAPI(search={(keyword, None): [] for keyword in keywords})
```

### Step 06 — First page of every due phrase before any second page (decision D1)

`git apply docs/superpowers/plans/2026-10-10-optimize/06-Q2.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 556 OK

```diff
diff --git a/finder.py b/finder.py
index 6f0c8de..7f01f68 100644
--- a/finder.py
+++ b/finder.py
@@ -13,7 +13,9 @@ their long videos, in four tabs by age and by how many long videos they have.
 - Search: each phrase keeps a cursor. A new phrase probes the 30 days ending 48 hours before the run (at most 2 pages);
   an unfinished probe restarts at its start with one-day windows. Later windows are sized for about 30 results, from
   1 to 7 days; overdue phrases catch up in windows of up to 8 days, and work older than 30 days is let go. The queue
-  favors phrases that have waited longest, adjusted by key_score, and each run uses at most 100 search requests.
+  favors phrases that have waited longest, adjusted by key_score, and each run uses at most 100 search requests: the
+  first pass gives every due phrase one page, and only then do second and later pages take what is left, in the
+  order of the queue (a second page finds about a quarter of what a first one does; FIRST_PASS_PAGES).
   A non-probe window is wide when a completed window returns at least 45 videos per day, or a short window is sampled;
   the flag applies to its next visit. That visit reads one page first, then a second page may use spare quota, at most 15 times and
   only while the quota day (Google refills the 100 searches at midnight Pacific time, worked out by hand, see
@@ -135,6 +137,7 @@ PROBE_PAGES = 2            # the probe reads at most this many pages: a sample w
 MIN_WINDOW_DAYS = 1        # a later window holds about PAGE_FILL videos and is this many whole days ...
 MAX_WINDOW_DAYS = 7        # ... from 1 to 7
 MAX_SEARCH_PAGES = 5       # pages a window longer than a day may take to be read to the end
+FIRST_PASS_PAGES = 1       # every due phrase gets this many pages before any phrase gets more: page 2 is worth a quarter of page 1; 5 = the old order
 PAGE_FILL = 30             # videos a window should hold: 60 % of a page, the rest is room for bursts
 CATCH_UP_VIDEOS = 150      # a phrase that is behind reads windows of about this many videos (3 pages) ...
 MAX_CATCH_UP_DAYS = 8      # ... and of at most this many days
@@ -1961,6 +1964,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
     search_error, failed_index = None, 0
     search_requests = 0
     tokens = {}
+    later = {}  # phrase -> (its index in the plan, the pages it may take in all)
     order = [keyword for keyword, _, _, _ in plan]
     for keyword, v in resumed.items():  # paid for by a run that died: used as if read now
         windows[keyword] = (v["from"], v["to"], v["probe"])
@@ -2013,7 +2017,8 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
             let_go[keyword] = max(0.0, (start - old["cursor"]).total_seconds() / 86400)
         days = (stop - start).total_seconds() / 86400
         page_limit = pages_wanted(days, probe, bool(old and old["wide"]))
-        while stage["pages"][keyword] < page_limit:
+        later[keyword] = (index, page_limit)
+        while stage["pages"][keyword] < min(page_limit, FIRST_PASS_PAGES):
             if search_requests >= SEARCH_BUDGET:
                 break
             if not read_page(keyword, index):
@@ -2025,6 +2030,17 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
         if search_error:
             break
 
+    if not search_error:  # the next pages, from what the first pass left, in the order of the queue
+        for keyword, (index, page_limit) in later.items():
+            while tokens.get(keyword) and stage["pages"][keyword] < page_limit and search_requests < SEARCH_BUDGET:
+                if not read_page(keyword, index):
+                    break
+                if not tokens[keyword]:
+                    stage["exhausted"].add(keyword)
+            keep_search(folder, found_by, windows, stage)
+            if search_error:
+                break
+
     if not search_error:
         deep = [keyword for keyword, _, _, _ in plan if memory.get(keyword, {}).get("wide")]
         random.shuffle(deep)
diff --git a/test_e2e_cursor.py b/test_e2e_cursor.py
index 1795b13..1454a72 100644
--- a/test_e2e_cursor.py
+++ b/test_e2e_cursor.py
@@ -474,15 +474,16 @@ class CursorEndToEndTest(unittest.TestCase):
             first_day = [call for call in world.search_requests if call["at"] == T0]
             self.assertEqual(len(first_day), 31)
             self.assertEqual(sum(call["accepted"] for call in first_day), 30)
-            self.assertEqual(first_day[29]["q"], "target")
-            self.assertIsNone(first_day[29]["token"])
-            self.assertEqual(first_day[30]["q"], "target")
-            self.assertIsNotNone(first_day[30]["token"])
+            # every phrase has its first page before any phrase has a second one; the refusal comes on a second page
+            self.assertEqual(sorted(call["q"] for call in first_day[:len(rates)]), sorted(rates))
+            self.assertTrue(all(call["token"] is None for call in first_day[:len(rates)]))
+            self.assertTrue(all(call["token"] is not None for call in first_day[len(rates):]))
+            self.assertFalse(first_day[30]["accepted"])
             self.assertEqual(world.search_attempts[T0.date()], 31)
             quota_row = db_rows(
                 folder,
-                "SELECT probe, cut FROM funnel WHERE run_at = ? AND keyword = 'target'",
-                (finder.stamp(T0),),
+                "SELECT probe, cut FROM funnel WHERE run_at = ? AND keyword = ?",
+                (finder.stamp(T0), first_day[30]["q"]),
             )
             self.assertEqual(quota_row, [(1, 1)])
             self.assertEqual(db_rows(folder, "SELECT complete FROM runs WHERE run_at = ?", (finder.stamp(T0),)),
diff --git a/test_finder.py b/test_finder.py
index 104056f..2a5136a 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -2175,12 +2175,12 @@ class RunTest(RunCase):
         self.assertEqual((stats["quota_hit"], self.funnel()["a"]["probe"]), (False, 0))
         self.assertEqual(self.funnel()["a"]["searches"], 5)
 
-    def test_each_due_phrase_finishes_its_window_before_the_next_phrase(self):
+    def test_every_due_phrase_gets_its_first_page_before_any_phrase_gets_a_second(self):
         self.fake.search = {("a", None): search_page(["v_new"], "a2"),
                             ("a", "a2"): search_page(["v_young"]), ("b", None): search_page(["v_new"])}
         stats = self.run_finder(["a", "b"], NOW)
         calls = [p for ep, p in self.fake.calls if ep == "search"]
-        self.assertEqual([p["q"] for p in calls], ["a", "a", "b"])
+        self.assertEqual([p["q"] for p in calls], ["a", "b", "a"])
         self.assertEqual({(p["publishedAfter"], p["publishedBefore"]) for p in calls},
                          {("2026-09-05T03:00:00Z", "2026-10-05T03:00:00Z")})
         self.assertFalse(stats["quota_hit"])
@@ -2216,9 +2216,9 @@ class RunTest(RunCase):
             stats = self.run_finder(["a", "d", "c"], NOW)
         self.assertEqual([r.getMessage() for r in logs.records], [SEARCH_STOPPED % (2, 3, "rateLimitExceeded", 8)])
         self.assertTrue(stats["quota_hit"])
-        self.assertEqual(stats["keywords"], 2)
+        self.assertEqual(stats["keywords"], 3)  # all three had their first page: the second page of d is what failed
         rows = self.funnel()
-        self.assertEqual(list(rows), ["a", "d"])  # c was never searched
+        self.assertEqual(sorted(rows), ["a", "c", "d"])
         self.assertEqual((rows["a"]["cut"], rows["d"]["cut"]), (0, 1))
         self.assertEqual(rows["d"]["found"], 2)  # what the first page returned still counts
 
@@ -2232,7 +2232,7 @@ class RunTest(RunCase):
         stats, messages = self.run_with_search_error_on_b(http_error(429, "rateLimitExceeded"))
         self.assertEqual(messages, [SEARCH_STOPPED % (2, 3, "rateLimitExceeded", 8)])
         self.assertTrue(stats["quota_hit"])  # an exhausted search bucket answers 429 rateLimitExceeded, not "quota"
-        self.assertEqual(self.searches(), ["a", "a"])  # b raised, c never searched
+        self.assertEqual(self.searches(), ["a"])  # b raised on its first page, c never searched, a's second page is not tried
         self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})
 
     def test_other_http_errors_mid_run_are_not_quota(self):
@@ -2780,6 +2780,7 @@ class WorkbookTest(RunCase):
         self.assertEqual(len(self.query("SELECT * FROM runs")), 3)  # the database keeps all of them
 
     def test_two_runs_with_the_same_label_give_one_sheet_the_newer(self):
+        self.fake.search[("a", None)] = search_page(["v_new", "v_young"])  # one page: "a" is read to the end in the first pass
         with self.assertLogs("finder", level="WARNING"):
             self.run_finder(["a", "b"], NOW)  # "b" hits the spent quota: an incomplete run, so another may follow
         self.fake.channels["C_new"] = channel("C_new", 2600, "UU_new", video_count=12, custom_url="@newlofi")
@@ -2795,7 +2796,7 @@ class WorkbookTest(RunCase):
         self.fake.search[("d", None)] = search_page(["v_new", "v_old"], "d2")
         self.fake.search[("d", "d2")] = ("error", 429, "rateLimitExceeded")  # the second page fails
         with self.assertLogs("finder", level="WARNING"):
-            self.run_finder(["a", "d", "c"], NOW)
+            self.run_finder(["a", "d"], NOW)
         self.run_finder(["a"], (NOW + timedelta(days=7)))
         now_label, later_label = finder.label(finder.stamp(NOW)), finder.label(finder.stamp((NOW + timedelta(days=7))))
         self.assertEqual([self.phrases()[0], *[r[:2] + r[9:18] for r in self.phrases()[1:]]], [PHRASE_HEADER,
@@ -4276,6 +4277,7 @@ class RecentRunTest(RunCase):
         self.assertEqual(self.complete_flags(), [0, 1])
 
     def test_a_search_error_on_a_phrase_that_found_nothing_also_makes_the_run_incomplete(self):
+        self.fake.search[("a", None)] = search_page(["v_new"])  # one page: "a" is read to the end in the first pass
         with self.assertLogs("finder", level="WARNING"):
             self.run_finder(["a", "b"], NOW)
         self.assertEqual(({r["cut"] for r in self.query("SELECT cut FROM funnel")}, self.complete_flags()), ({0}, [0]))
@@ -4309,6 +4311,44 @@ class RecentRunTest(RunCase):
         self.assertEqual(self.complete_flags(), [1])
 
 
+class FirstPassTest(RunCase):
+    """FIRST_PASS_PAGES: every due phrase gets its first page before any phrase gets a second."""
+
+    def two_pages(self, *names):
+        self.fake.search = {}
+        for name in names:
+            self.fake.search[(name, None)] = search_page(["v_new"], name + "2")
+            self.fake.search[(name, name + "2")] = search_page(["v_young"])
+
+    def test_a_small_budget_buys_a_first_page_for_every_phrase_not_two_for_the_first(self):
+        self.two_pages("a", "b", "c")
+        with mock.patch.object(finder, "SEARCH_BUDGET", 3):
+            stats = self.run_finder(["a", "b", "c"], NOW)
+        self.assertEqual(self.searches(), ["a", "b", "c"])
+        self.assertEqual({k: r["searches"] for k, r in self.funnel().items()}, {"a": 1, "b": 1, "c": 1})
+        self.assertEqual(stats["keywords"], 3)
+
+    def test_what_the_first_pass_leaves_goes_to_second_pages_in_the_order_of_the_queue(self):
+        self.two_pages("a", "b", "c")
+        with mock.patch.object(finder, "SEARCH_BUDGET", 5):
+            self.run_finder(["a", "b", "c"], NOW)
+        self.assertEqual(self.searches(), ["a", "b", "c", "a", "b"])
+        self.assertEqual({k: r["searches"] for k, r in self.funnel().items()}, {"a": 2, "b": 2, "c": 1})
+
+    def test_a_phrase_that_ended_on_its_first_page_takes_no_second(self):
+        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page(["v_new"], "b2"),
+                            ("b", "b2"): search_page(["v_young"])}
+        self.run_finder(["a", "b"], NOW)
+        self.assertEqual(self.searches(), ["a", "b", "b"])
+        self.assertEqual(self.funnel()["a"]["exhausted"], 1)
+
+    def test_five_first_pass_pages_bring_back_the_old_order(self):
+        self.two_pages("a", "b")
+        with mock.patch.object(finder, "FIRST_PASS_PAGES", 5):
+            self.run_finder(["a", "b"], NOW)
+        self.assertEqual(self.searches(), ["a", "a", "b", "b"])
+
+
 class ExcelLockTest(RunCase):
     def test_a_workbook_open_in_excel_is_a_warning_and_the_next_run_catches_up(self):
         with mock.patch.object(finder.os, "replace", side_effect=PermissionError), \
@@ -6853,6 +6893,15 @@ class ResumeSearchTest(RunCase):
         self.assertEqual(rows["a"]["window_to"], finder.stamp(NOW - timedelta(hours=finder.INDEX_LAG_HOURS)))  # the window of the dead run
         self.assertFalse((self.folder / finder.PENDING_FILE).exists())  # saved: nothing left to resume
 
+    def test_the_second_pages_of_the_second_pass_are_kept_too(self):
+        self.fake.search = {("a", None): search_page(["v_new"], "a2"), ("a", "a2"): search_page(["v_young"])}
+        self.search_then_die(http_error(503, "backendError"))
+        kept = json.loads((self.folder / finder.PENDING_FILE).read_text(encoding="utf-8"))
+        self.assertEqual((kept["a"]["pages"], kept["a"]["ids"]), (2, ["v_new", "v_young"]))  # the page bought after the first pass
+        self.fake.calls.clear()
+        self.run_finder(["a"], NOW + timedelta(hours=1))
+        self.assertEqual(self.searches(), [])
+
     def test_a_refusal_in_the_next_stage_loses_nothing_either(self):
         self.fake.search = {("a", None): search_page(["v_new"])}
         self.search_then_die(http_error(403, "quotaExceeded"))
```

### Step 07 — Read at most 6 playlists per channel in the crawl

`git apply docs/superpowers/plans/2026-10-10-optimize/07-C_playlist-cap-dry.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 558 OK

```diff
diff --git a/finder.py b/finder.py
index 7f01f68..6b79c6d 100644
--- a/finder.py
+++ b/finder.py
@@ -49,7 +49,7 @@ their long videos, in four tabs by age and by how many long videos they have.
   stop: it checks the known channels again (young ones, and old ones with a recent first long video) and crawls
   from them.
   Playlists: a channel whose featured links bring no channel not met before is walked through its own playlists
-  instead (playlists.list, then the first 50 videos of each): the owners of those videos are checked like featured
+  instead (playlists.list, then the first 50 videos of each of the first PLAYLIST_CAP (6)): the owners of those videos are checked like featured
   channels. The table `crawled` remembers every channel the walk queued and when its links and its playlists were
   read: neither is read again for REVISIT_DAYS (14) days, unread links go before playlists, and a channel the unit
   budget left unreached is picked up by the next run. No search quota is spent on any of it.
@@ -1609,11 +1609,16 @@ def featured_channels(channel_id: str) -> list[str]:
     return list(ids)
 
 
+PLAYLIST_CAP = 6  # playlists of one channel the walk reads, of the up to 50 it has (the first ones the API lists); 0 = all
+
+
 def playlist_channels(channel_id: str) -> list[str]:
     """The ids of the channels whose videos this channel keeps in its own playlists, in order, each once, never itself:
     a mix of other people's songs leads to channels the featured links never name. One unit for the list of playlists
-    and one per playlist, none of the search quota. A playlist that is gone or private (404, 403) is skipped."""
-    # ponytail: the first 50 playlists and the first 50 videos of each; page further if new channels hide deeper
+    and one per playlist read, none of the search quota: at most PLAYLIST_CAP playlists are read. A playlist that is gone
+    or private (404, 403) is skipped."""
+    # ponytail: the first PLAYLIST_CAP playlists in the API's order and the first 50 videos of each; raise the cap if
+    # new channels hide deeper
     try:
         response = api("playlists", part="id", channelId=channel_id, maxResults=50)
     except urllib.error.HTTPError as err:
@@ -1621,7 +1626,7 @@ def playlist_channels(channel_id: str) -> list[str]:
             return []
         raise
     ids: dict[str, None] = {}  # an ordered set
-    for playlist in response.get("items", []):
+    for playlist in response.get("items", [])[:PLAYLIST_CAP or None]:
         try:
             items = api("playlistItems", part="snippet", playlistId=playlist["id"], maxResults=50).get("items", [])
         except urllib.error.HTTPError as err:
diff --git a/test_finder.py b/test_finder.py
index 2a5136a..d85eb10 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -3054,6 +3054,25 @@ class PlaylistCrawlTest(unittest.TestCase):
         self.assertEqual(self.con.execute("SELECT links_at FROM crawled WHERE channel_id = 'C_kid'").fetchone(), (None,))
 
 
+class PlaylistChannelsTest(unittest.TestCase):
+    """playlist_channels(): at most PLAYLIST_CAP playlists of a channel are read."""
+
+    def read(self, cap):
+        fake = FakeAPI(owned={"C_me": {"PL%d" % n: ["A%d" % n] for n in range(1, 11)}})
+        with mock.patch.object(finder, "PLAYLIST_CAP", cap), mock.patch.object(finder, "api", fake):
+            return finder.playlist_channels("C_me"), fake.playlists_requested()
+
+    def test_it_reads_the_first_playlist_cap_playlists_and_no_more(self):
+        self.assertEqual(finder.PLAYLIST_CAP, 6)
+        ids, read = self.read(finder.PLAYLIST_CAP)
+        self.assertEqual(read, ["PL%d" % n for n in range(1, 7)])
+        self.assertEqual(ids, ["A%d" % n for n in range(1, 7)])
+
+    def test_zero_reads_them_all(self):
+        ids, read = self.read(0)
+        self.assertEqual((len(read), len(ids)), (10, 10))
+
+
 class CrawlTest(RunCase):
     """The walk through "featured channels" after the search. C_seed is found by the search phrase "t": a young
     channel with one 2-hour music upload. add() makes the others; sections say who features whom."""
```

### Step 08 — Crawl stops after 90 minutes or 300 dry channels (decision D4)

`git apply docs/superpowers/plans/2026-10-10-optimize/08-C_crawl-stop-rules.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 562 OK

```diff
diff --git a/finder.py b/finder.py
index 6b79c6d..d2cd872 100644
--- a/finder.py
+++ b/finder.py
@@ -53,6 +53,8 @@ their long videos, in four tabs by age and by how many long videos they have.
   channels. The table `crawled` remembers every channel the walk queued and when its links and its playlists were
   read: neither is read again for REVISIT_DAYS (14) days, unread links go before playlists, and a channel the unit
   budget left unreached is picked up by the next run. No search quota is spent on any of it.
+  The walk is bounded in time too: it stops CRAWL_MINUTES (90) after it began, and after CRAWL_DRY (300) opened
+  channels in a row without a new anomaly; what it left in the queue waits in `crawled` for the next run.
 - Loud refusals: a 429 or a quota error from the API is logged as an ERROR at once, naming the limit that refused
   (per minute: raise PAUSE; per day: the day's quota is spent), and repeated at the very end of the run. When none
   of the long-video playlists could be read and 5 or more were missing, that is an ERROR too: YouTube may have dropped
@@ -191,6 +193,8 @@ PAUSE = 3  # seconds before every API call, searches included (the owner's pace)
 RETRIES = 2  # a call that fails for a reason that may pass (a 5xx, a dropped connection, a page that is not JSON) is made again this many times, after a longer pause; a search never; 0 turns it off
 CRAWL_DEPTH = 4  # steps of "featured channels" away from the found channels; 0 turns the crawl off
 UNITS_PER_RUN = 8000  # of the 10,000 daily non-search units: the crawl stops once the run has spent this many
+CRAWL_MINUTES = 90  # the crawl also stops this many minutes after it began: PAUSE is fixed, so the calls set the pace; 0 = no limit
+CRAWL_DRY = 300  # ... and after this many opened channels in a row without a new anomaly; 0 = never
 REVISIT_DAYS = 14  # a channel's featured links, and its playlists, are read again only this many days after the last read
 CRAWL_ERRORS_IN_A_ROW = 5  # the crawl, and the check of the channels the search found, skip a channel that fails with an error, and stop after this many in a row
 FROM_SEARCH = "поиск"  # the source of a channel the search phrases found (the other source is a channel's url)
@@ -1697,8 +1701,9 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
     Unread links go first. The channels of the table that are due join the seeds, so a channel the budget left
     unreached is walked by the next run, and a channel of the table is never checked again as a new one.
 
-    The walk stops when the queue is empty, when the run has spent UNITS_PER_RUN units, on a refusal (a 429 or a quota
-    error: api() has already made it loud), or after CRAWL_ERRORS_IN_A_ROW other errors in a row. One such error, a 403
+    The walk stops when the queue is empty, when the run has spent UNITS_PER_RUN units, CRAWL_MINUTES minutes after it
+    began, after CRAWL_DRY opened channels in a row without a new anomaly, on a refusal (a 429 or a quota error: api()
+    has already made it loud), or after CRAWL_ERRORS_IN_A_ROW other errors in a row. One such error, a 403
     on a suspended channel, a private playlist, a 500 or a timeout, only costs the channel it hit: opening a channel
     (its sections and its kids' channels.list) and checking a kid (long uploads and top video) are separate steps, and
     a failed one is skipped and counted (a young kid is then dropped, an old one still walked on from). Any step that
@@ -1746,8 +1751,17 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
         if streak >= CRAWL_ERRORS_IN_A_ROW:
             raise err
 
+    started, saved_then, opened_then = time.monotonic(), 0, 0
     try:
         while queue:
+            if saved != saved_then:
+                saved_then, opened_then = saved, opened  # a new anomaly: the dry count starts again
+            if CRAWL_MINUTES and time.monotonic() - started >= 60 * CRAWL_MINUTES:
+                why = "вышло время: %d мин" % CRAWL_MINUTES
+                break
+            if CRAWL_DRY and opened - opened_then >= CRAWL_DRY:
+                why = "каналов подряд без аномалий: %d" % CRAWL_DRY
+                break
             spent = sum(CALLS.values()) - CALLS["search"]
             if spent >= UNITS_PER_RUN:
                 why = "исчерпан бюджет единиц (%d)" % UNITS_PER_RUN
diff --git a/test_finder.py b/test_finder.py
index d85eb10..a3132d6 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -3623,6 +3623,51 @@ class CrawlTest(RunCase):
                                     CRAWL_PROGRESS % (100, 1, 100, 4 + seed_node + 99 * 2)])
         self.assertEqual(self.crawl_logs()[-1], CRAWL_DONE % (101, 100, 0, QUEUE_EMPTY))
 
+    def test_the_crawl_stops_when_its_minutes_are_up_and_the_queue_waits_for_the_next_run(self):
+        self.chain(6)
+        clock = mock.Mock()
+        clock.monotonic.side_effect = finder.itertools.count(0, 60)  # the crawl starts at 0 s; each look at the clock is a minute on
+        with mock.patch.object(finder, "CRAWL_MINUTES", 3), mock.patch.object(finder, "time", clock):
+            stats = self.run_finder()
+        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_K1"])  # looks at 60 s and 120 s open; 180 s is the end
+        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 2, 0, "вышло время: 3 мин")])
+        self.assertEqual(stats["crawled"], 2)
+        waiting = self.query("SELECT channel_id FROM crawled WHERE links_at IS NULL ORDER BY channel_id")
+        self.assertEqual(waiting, [{"channel_id": "C_K2"}])  # found and queued, never opened
+
+    def test_the_crawl_stops_after_crawl_dry_opened_channels_in_a_row_without_an_anomaly(self):
+        names = ["O%d" % n for n in range(1, 6)]
+        for name in names:
+            self.add(name, age=200)  # old, first long video old: walked on from, never an anomaly
+        self.feature("seed", *names)
+        with mock.patch.object(finder, "CRAWL_DRY", 3):
+            self.run_finder()
+        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_O1", "C_O2"])
+        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (3, 0, 0, "каналов подряд без аномалий: 3")])
+
+    def test_a_new_anomaly_starts_the_dry_count_again(self):
+        self.add("Y")  # young: an anomaly, and young channels are opened first
+        for name in ("O1", "O2", "O3"):
+            self.add(name, age=200)
+        self.feature("seed", "O1", "Y", "O2", "O3")
+        with mock.patch.object(finder, "CRAWL_DRY", 2):
+            self.run_finder()
+        # the seed finds Y; then Y and O1 are two dry channels, and the third look at the count ends it
+        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_Y", "C_O1"])
+        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (3, 1, 0, "каналов подряд без аномалий: 2")])
+
+    def test_zero_turns_both_new_stops_off(self):
+        names = ["O%d" % n for n in range(1, 8)]
+        for name in names:
+            self.add(name, age=200)
+        self.feature("seed", *names)
+        clock = mock.Mock()
+        clock.monotonic.side_effect = finder.itertools.count(0, 3600)  # an hour per look
+        with (mock.patch.object(finder, "CRAWL_DRY", 0), mock.patch.object(finder, "CRAWL_MINUTES", 0),
+              mock.patch.object(finder, "time", clock)):
+            self.run_finder()
+        self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (8, 0, 0, QUEUE_EMPTY)])
+
     def test_the_table_is_pushed_before_the_crawl_and_again_after_it(self):
         self.add("kid")
         self.feature("seed", "kid")
```

### Step 09 — Crawl opens anomaly channels and their links first; per-nearness log line

`git apply docs/superpowers/plans/2026-10-10-optimize/09-C_crawl-heat-order.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 569 OK

```diff
diff --git a/finder.py b/finder.py
index d2cd872..c9fcb6b 100644
--- a/finder.py
+++ b/finder.py
@@ -43,7 +43,9 @@ their long videos, in four tabs by age and by how many long videos they have.
   UNITS_PER_RUN non-search units. Channels it meets that fit as above are saved as anomalies too, with the channel
   that features them as their source ("Найден через"); a channel that does not fit is only walked on from (not when
   it hits the black list of TA or its top video's title is black-listed, nor when a young channel has no long videos).
-  The white list of TA decides the order of the walk: its channels are opened first. A channel that fails
+  The white list of TA decides the order of the walk: its channels are opened first; among equals, the channels
+  that were ever an anomaly come first, then those an anomaly links to,
+  and the log says how many of each were opened and what they gave (CRAWL_HEAT = False: the plain order). A channel that fails
   with an error is skipped and counted; only a refusal (below) or 5 errors in a row stop the walk.
   When the day's search quota is already spent and the database holds a channel to check again, the run does not
   stop: it checks the known channels again (young ones, and old ones with a recent first long video) and crawls
@@ -285,6 +287,8 @@ def prepare(con: sqlite3.Connection) -> None:
     for column, kind in FUNNEL_V5:
         if column not in have:
             con.execute("ALTER TABLE funnel ADD COLUMN %s %s" % (column, kind))
+    if "parent" not in {r[1] for r in con.execute("PRAGMA table_info(crawled)")}:
+        con.execute("ALTER TABLE crawled ADD COLUMN parent TEXT")  # the channel whose links or playlists led here
     con.execute(SUGGEST_SQL)
 
 
@@ -1679,6 +1683,9 @@ def resolve_channels(entries) -> set[str]:
     return ids
 
 
+CRAWL_HEAT = True  # open the channels near an anomaly first, after the white rank; False = the plain order
+
+
 def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist: list[str], ta: dict, white: list,
           cutoff: datetime, run_at: str, credit: Counter | None = None) -> int:
     """Walk outward from the found channels through the channels they feature, and save the new anomalies it meets:
@@ -1688,7 +1695,8 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
     `seeds` are (channel id, url, white rank, young, roots) of the channels the search stage ended with; `roots` are
     the phrases whose videos led to the channel. `seen` holds every channel id already looked at and grows with every id
     the walk meets, so nothing is checked twice. The queue serves
-    the white list first (the best rank), then young channels before old, then the shallow before the deep. A channel
+    the white list first (the best rank), then the channels near an anomaly (heat 0: a channel that was ever an anomaly;
+    1: one an anomaly links to; 2: the rest), then young channels before old, then the shallow before the deep. A channel
     that passes channels.list is walked on from while CRAWL_DEPTH has steps left and YouTube does not rule out music for
     it; young or old, since an old channel may feature young ones, and an old channel that fails its check (it has no
     anomaly in it) is walked on from all the same. A hit of the black list of TA, a black-listed title of its top video,
@@ -1714,6 +1722,7 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
     terms = [term.casefold() for term in blacklist]
     # T0-FIX: an older anomaly can be found through a new seed; it is rechecked but is not a new crawl discovery.
     previously_stored = {cid for (cid,) in con.execute("SELECT DISTINCT channel_id FROM snapshots")}
+    hot = set(previously_stored)  # the anomalies so far, this run's included: the channels near them are the likeliest finds
     read = {cid: (links, lists) for cid, links, lists in con.execute(
         "SELECT channel_id, links_at, playlists_at FROM crawled")}
     since = datetime.fromisoformat(run_at) - timedelta(days=REVISIT_DAYS)
@@ -1722,23 +1731,26 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
     queue: list[tuple] = []
     counter = itertools.count()  # ties go to the earlier one, and the ids are never compared
 
-    def push(channel_id, url, rank, young, depth, roots):
+    def push(channel_id, url, rank, young, depth, roots, parent=None):
         """Queue a channel whose links or playlists are due: the unread links first, then the playlists. It goes to the
         table at once, so a channel the budget leaves unreached waits there for the next run."""
         links, lists = read.get(channel_id, (None, None))
         if due(links) or due(lists):
-            heapq.heappush(queue, (not due(links), rank, not young, depth, next(counter), channel_id, url, roots))
+            heat = 2 if not CRAWL_HEAT else 0 if channel_id in hot else 1 if parent in hot else 2
+            heapq.heappush(queue, (not due(links), rank, heat, not young, depth, next(counter), channel_id, url, roots))
             with con:
-                con.execute("INSERT OR IGNORE INTO crawled (channel_id, url, rank, young) VALUES (?, ?, ?, ?)",
-                            (channel_id, url, rank, int(young)))
+                con.execute("INSERT OR IGNORE INTO crawled (channel_id, url, rank, young, parent) VALUES (?, ?, ?, ?, ?)",
+                            (channel_id, url, rank, int(young), parent))
 
     for channel_id, url, rank, young, roots in seeds:
         push(channel_id, url, rank, young, 0, roots)
     seeded = {seed[0] for seed in seeds}
-    for channel_id, url, rank, young in con.execute("SELECT channel_id, url, rank, young FROM crawled").fetchall():
+    for channel_id, url, rank, young, parent in con.execute(
+            "SELECT channel_id, url, rank, young, parent FROM crawled").fetchall():
         if channel_id not in seeded:
-            push(channel_id, url, rank, bool(young), 0, ())
+            push(channel_id, url, rank, bool(young), 0, (), parent)
     opened = saved = skipped = streak = lists_read = 0
+    opened_by, checked_by, found_by = Counter(), Counter(), Counter()  # by heat: channels opened, their kids checked, anomalies saved
     why = "в очереди ничего не осталось"
 
     def skip(err: Exception) -> None:
@@ -1766,7 +1778,7 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
             if spent >= UNITS_PER_RUN:
                 why = "исчерпан бюджет единиц (%d)" % UNITS_PER_RUN
                 break
-            _, _, _, depth, _, channel_id, url, roots = heapq.heappop(queue)
+            _, _, heat, _, depth, _, channel_id, url, roots = heapq.heappop(queue)
             links, lists = read.get(channel_id, (None, None))
             try:
                 kids = []
@@ -1783,6 +1795,8 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
                 skip(err)
                 continue
             opened += 1
+            opened_by[heat] += 1
+            checked_by[heat] += len(found)
             streak = 0
             for ch in found:
                 if any(term in ch["title"].casefold() for term in terms):
@@ -1816,11 +1830,13 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
                                  top["title"], top["published_at"], url, white_title(white, rank), result["videos"],
                                  result["oldest"])).rowcount
                         saved += added
+                        found_by[heat] += added
+                        hot.add(ch["channel_id"])
                         if added and credit is not None and ch["channel_id"] not in previously_stored:
                             for keyword in roots:
                                 credit[keyword] += 1 / len(roots)
                 if depth + 1 < CRAWL_DEPTH and ch["music"]:
-                    push(ch["channel_id"], ch["url"], rank, young, depth + 1, roots)
+                    push(ch["channel_id"], ch["url"], rank, young, depth + 1, roots, channel_id)
             with con:  # only now: a refusal in the middle of the kids leaves the channel due, so the next run asks again
                 con.execute("UPDATE crawled SET links_at = ?, playlists_at = ? WHERE channel_id = ?",
                             (links, lists, channel_id))
@@ -1833,6 +1849,8 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
     log.info("Обход закончен: открыто каналов %d, аномалий %d, пропущено из-за ошибок %d, остановка: %s",
              opened, saved, skipped, why)
     log.info("Плейлисты прочитаны у каналов: %d; ждут следующего запуска каналов: %d", lists_read, len(queue))
+    log.info("Очередь обхода по близости к аномалиям (сами, их ссылки, прочие): открыто %s, проверено каналов %s, находок %s",
+             *("/".join(str(counts[h]) for h in range(3)) for counts in (opened_by, checked_by, found_by)))
     return saved
 
 
diff --git a/test_finder.py b/test_finder.py
index a3132d6..791865b 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -3305,6 +3305,67 @@ class CrawlTest(RunCase):
         self.assertEqual(stats["crawled"], 3)
         self.assertEqual([r[2] for r in self.sheet(NOW)[1:]], [url("C_C"), url("C_G"), url("C_B"), url("C_seed")])
 
+    def test_among_equal_ranks_a_channel_that_was_an_anomaly_is_opened_before_a_young_plain_one(self):
+        self.fake.search[("t", None)] = search_page(["u_seed", "u_S", "u_P"])
+        self.add_old("S", subs=3000)                                        # old, first long video 40 days ago: an anomaly
+        self.add("P")                                                       # young, but no long video: not an anomaly
+        self.fake.playlists[("UULF_P", None)] = ("error", 404, "playlistNotFound")
+        self.run_finder()
+        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_S", "C_P"])  # P is young, yet S was an anomaly
+
+    def test_crawl_heat_off_keeps_the_plain_order(self):
+        self.fake.search[("t", None)] = search_page(["u_seed", "u_S", "u_P"])
+        self.add_old("S", subs=3000)
+        self.add("P")
+        self.fake.playlists[("UULF_P", None)] = ("error", 404, "playlistNotFound")
+        with mock.patch.object(finder, "CRAWL_HEAT", False):
+            self.run_finder()
+        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_P", "C_S"])  # young P before old S, as before
+
+    def test_a_channel_an_anomaly_links_to_goes_before_a_plain_seed_that_is_nearer_the_search(self):
+        self.fake.search[("t", None)] = search_page(["u_seed", "u_Q"])
+        self.add("Q", age=200)                                              # a plain seed of the search
+        self.add("A", age=200)                                              # featured by the anomaly C_seed, one step out
+        self.feature("seed", "A")
+        self.run_finder()
+        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_A", "C_Q"])
+        self.assertEqual(self.query("SELECT parent FROM crawled WHERE channel_id = 'C_A'"), [{"parent": "C_seed"}])
+        self.assertEqual(self.query("SELECT parent FROM crawled WHERE channel_id = 'C_Q'"), [{"parent": None}])
+
+    def test_the_kids_of_an_anomaly_the_walk_has_just_found_are_hot_too(self):
+        self.add("P1", age=200, title="USA Piano")                          # plain, the USA: opened before A1
+        self.add("A1")                                                      # young: an anomaly the walk finds
+        self.add("kidP", age=200)
+        self.add("kidA", age=200)
+        self.feature("seed", "P1", "A1")
+        self.feature("P1", "kidP")
+        self.feature("A1", "kidA")
+        self.run_finder(white=WHITE)
+        # kidP was queued first, but it is a kid of a plain channel; kidA is a kid of the anomaly A1
+        self.assertEqual(self.fake.sections_requested(), ["C_seed", "C_P1", "C_A1", "C_kidA", "C_kidP"])
+
+    def test_the_log_counts_what_was_opened_and_found_by_nearness_to_an_anomaly(self):
+        self.add("K")                                                       # a young anomaly the seed features
+        self.add("O", age=200)                                              # a plain old channel it features too
+        self.feature("seed", "K", "O")
+        self.run_finder()
+        line = next(text for _, text in self.logs if text.startswith("Очередь обхода"))
+        self.assertEqual(line, "Очередь обхода по близости к аномалиям (сами, их ссылки, прочие): "
+                               "открыто 2/1/0, проверено каналов 2/0/0, находок 1/0/0")
+
+    def test_a_queued_channel_comes_back_from_the_table_with_its_parent_and_its_heat(self):
+        fake = FakeAPI()
+        with closing(sqlite3.connect(":memory:")) as con:
+            finder.prepare(con)
+            con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at) VALUES (?, 'C_hot', 'u', 1, 'f')",
+                        (finder.stamp(NOW),))
+            for name, parent in (("C_plain", None), ("C_kid", "C_hot")):  # the plain one was queued first
+                con.execute("INSERT INTO crawled (channel_id, url, rank, young, parent) VALUES (?, ?, 3, 0, ?)",
+                            (name, url(name), parent))
+            with mock.patch.object(finder, "api", fake):
+                finder.crawl(con, [], set(), [], finder.NO_TA, [], NOW - timedelta(days=90), finder.stamp(NOW))
+        self.assertEqual(fake.sections_requested(), ["C_kid", "C_plain"])
+
     def test_the_white_rank_of_a_young_channel_is_the_better_of_its_own_and_its_uploads(self):
         self.add("T", video_title="Musique douce")                          # France, by its top video only
         self.add("U", title="USA", video_title="Musique douce")             # the USA by its title beats France
@@ -4117,6 +4178,17 @@ class PrepareTest(unittest.TestCase):
                 self.assertEqual(sorted(self.columns(con)[-4:]), sorted(self.LATE))
                 self.assertEqual(self.columns(con).count(have), 1)
 
+    def test_an_old_crawled_table_gets_the_parent_column_and_keeps_its_rows(self):
+        with closing(sqlite3.connect(":memory:")) as con:
+            con.execute("CREATE TABLE crawled (channel_id TEXT PRIMARY KEY, url TEXT NOT NULL, rank INTEGER NOT NULL,"
+                        " young INTEGER NOT NULL, links_at TEXT, playlists_at TEXT)")
+            con.execute("INSERT INTO crawled VALUES ('C_old', 'https://x', 0, 1, '2026-10-06T03:00:00+00:00', NULL)")
+            finder.prepare(con)
+            finder.prepare(con)  # a second time finds nothing to add
+            self.assertEqual([r[1] for r in con.execute("PRAGMA table_info(crawled)")][-1], "parent")
+            self.assertEqual(con.execute("SELECT channel_id, links_at, parent FROM crawled").fetchall(),
+                             [("C_old", "2026-10-06T03:00:00+00:00", None)])
+
     def test_a_workbook_rebuild_prepares_an_old_database_too(self):
         with tempfile.TemporaryDirectory() as tmp:
             folder = Path(tmp)
```

### Step 10 — Heat block: Heat, Разгон, Охват, Просмотры за сутки

`git apply docs/superpowers/plans/2026-10-10-optimize/10-P1.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 579 OK

```diff
diff --git a/finder.py b/finder.py
index c9fcb6b..fdb4d42 100644
--- a/finder.py
+++ b/finder.py
@@ -34,6 +34,12 @@ their long videos, in four tabs by age and by how many long videos they have.
   channel and the date of its first long video for an old one (at least 1 day). A row of before v4 has no count of long
   videos and counts as 1. The column "*" right after it holds a "*" when the channel has more subscribers than its top
   video has views: its subscribers are most likely old, not earned by the new videos.
+- Heat: four columns right after the "*"; Score and the order of the rows are never touched. "Охват": views of the top
+  video per subscriber. "Разгон": subscribers gained a day since the channel's snapshot that is 20 hours to 7 days old,
+  over its lifetime pace (subscribers / age), smoothed because the API rounds subscribers to 3 digits; 1.0 = as fast as
+  always, empty on a first sight. "Просмотры за сутки": views a day the top video gained over the same span. "Heat" =
+  Охват / 25 times Разгон, each kept between 1/4 and 4 (an empty Разгон counts as 1.0): under 1 the subscribers were not
+  earned by views, over 2 the algorithm carries the channel.
 - Tabs: "Аномалии 1" young channels with at most 30 long videos, "Аномалии 2" young ones with under 270, "Аномалии 3"
   old ones with at most 30, "Аномалии 4" old ones with under 270; so a young channel with 30 videos is on 1 and 2.
   Each tab shows the newest run's channels that fit it. A channel is old when it was created 90 or more days before
@@ -121,6 +127,7 @@ import urllib.error
 import urllib.parse
 import urllib.request
 import zipfile
+from bisect import bisect_left
 from collections import Counter, defaultdict
 from contextlib import closing
 from datetime import datetime, timedelta, timezone
@@ -164,6 +171,11 @@ VIEW_CAP = 10              # one video counts at most 10 times the median of its
 K_VIEWS, K_DAYS = 10, 3    # key_score: pseudo-videos at the norm, pseudo-days at the typical rate
 MIN_SCORED = 3             # videos with a norm a phrase needs before its key_score leaves 1.00
 SCORE_MAX = 10.0
+HEAT_MIN_HOURS = 20        # Heat: a channel's trend is read against its oldest snapshot that is at least this old ...
+HEAT_DAYS = 7              # ... and at most this many days old (0: no trend, "Разгон" stays empty and counts as 1.0)
+HEAT_PRIOR_DAYS = 1.0      # the trend is smoothed with this many days at the channel's lifetime pace: the API rounds subscribers to 3 digits
+REACH_NORM = 25.0          # views of the top video per subscriber that count as normal (the median of the first 91 anomalies was 28)
+HEAT_CAP = 4.0             # each of the two factors of Heat stays between 1/4 and 4 (1.0: Heat is always 1.0)
 FUNNEL_V5 = (("searches", "INTEGER"), ("window_from", "TEXT"), ("window_to", "TEXT"), ("probe", "INTEGER"),
              ("exhausted", "INTEGER"), ("let_go", "REAL"), ("on_topic", "INTEGER"),
              ("views_n", "INTEGER"), ("views_sum", "INTEGER"), ("ratio_n", "INTEGER"), ("ratio_sum", "REAL"),
@@ -1854,16 +1866,43 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
     return saved
 
 
-ANOMALY_HEAD = ["Score", "*", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео", "Просмотры топ-видео",
-                "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через", "Дата добавления"]
-ANOMALY_WIDTHS = [9, 3, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14]
+HEAT_HEAD = ["Heat", "Разгон", "Охват", "Просмотры за сутки"]
+HEAT_WIDTHS = [8, 9, 9, 12]
+ANOMALY_HEAD = ["Score", "*", *HEAT_HEAD, "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео",
+                "Просмотры топ-видео", "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через",
+                "Дата добавления"]
+ANOMALY_WIDTHS = [9, 3, *HEAT_WIDTHS, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14]
+
+
+def heat_cells(s: dict, run_time: datetime, trail: list) -> list:
+    """The four cells HEAT_HEAD names, for the snapshot `s` (its "subs", "age", "top_views" and "top_published_at").
+    `trail`: the channel's snapshots as (time, subs, top views, date of the top video), oldest first; the baseline is
+    the oldest of them that is HEAT_MIN_HOURS to HEAT_DAYS days old at `run_time`. Score is never touched.
+    Разгон: subscribers gained a day since the baseline over the lifetime pace (subs / age), smoothed with
+    HEAT_PRIOR_DAYS days at that pace; 1.0 = as fast as always. Охват: views of the top video per subscriber.
+    Просмотры за сутки: views a day the top video gained since the baseline (empty when another video is on top now).
+    Heat: Охват / REACH_NORM times Разгон, each kept between 1/HEAT_CAP and HEAT_CAP; an unknown Разгон counts as 1.0."""
+    i = bisect_left(trail, (run_time - timedelta(days=HEAT_DAYS),))  # the oldest snapshot that is at most HEAT_DAYS old
+    base = trail[i] if i < len(trail) and run_time - trail[i][0] >= timedelta(hours=HEAT_MIN_HOURS) else None
+    views, subs = s["top_views"], s["subs"]
+    reach = views / subs if views is not None and subs else None
+    momentum = pace = None
+    if base:
+        days = (run_time - base[0]).total_seconds() / 86400
+        lifetime = subs / s["age"]
+        momentum = (max(0, subs - base[1]) + lifetime * HEAT_PRIOR_DAYS) / (lifetime * (days + HEAT_PRIOR_DAYS))
+        if views is not None and base[2] is not None and base[3] == s["top_published_at"]:
+            pace = max(0, views - base[2]) / days
+    band = lambda x: min(HEAT_CAP, max(1 / HEAT_CAP, x))
+    heat = None if reach is None else band(reach / REACH_NORM) * band(1.0 if momentum is None else momentum)
+    return [None if x is None else float("%.3g" % x) for x in (heat, momentum, reach, pace)]  # 3 digits, like the API's subscribers
 
 
 def anomaly_row(s: dict) -> list:
     """A sheet row. The "*" after the score: more subscribers than the top video has views (none known: no star)."""
     star = "*" if s["top_views"] is not None and s["top_views"] < s["subs"] else ""
-    return [round(s["score"], 1), star, s["url"], s["subs"], s["age"], s["videos"], s["top_views"], s["top_title"],
-            s["top_published_at"] and s["top_published_at"][:10], s["white"], s["source"] or FROM_SEARCH,
+    return [round(s["score"], 1), star, *s["heat"], s["url"], s["subs"], s["age"], s["videos"], s["top_views"],
+            s["top_title"], s["top_published_at"] and s["top_published_at"][:10], s["white"], s["source"] or FROM_SEARCH,
             s["added"]]
 
 
@@ -1889,6 +1928,10 @@ def write_table(folder: Path, push: bool = False, white_order=(), *, now: dateti
         suggestion_sheet = suggest_sheet_of(con, now, phrases, blocked)
         added = {cid: label(first)[:10] for cid, first in con.execute(
             "SELECT channel_id, MIN(run_at) FROM snapshots GROUP BY channel_id")}
+        trail = defaultdict(list)  # every channel's snapshots of all runs, oldest first: the trend behind Heat
+        for run_at, cid, subs, views, published in con.execute(
+                "SELECT run_at, channel_id, subs, top_views, top_published_at FROM snapshots ORDER BY run_at"):
+            trail[cid].append((datetime.fromisoformat(run_at), subs, views, published))
         tabs, runs = [], []
         names = set()
         for (run_at,) in con.execute("SELECT run_at FROM runs ORDER BY run_at DESC").fetchall():
@@ -1907,6 +1950,7 @@ def write_table(folder: Path, push: bool = False, white_order=(), *, now: dateti
                 s["age"] = age_days(datetime.fromisoformat(since), run_time)
                 s["score"] = score(s["subs"], s["age"], s["videos"])
                 s["tabs"] = tabs_of(created, s["videos"], run_time)
+                s["heat"] = heat_cells(s, run_time, trail[s["channel_id"]])
             snapshots.sort(key=lambda s: (priority.get(s["white"], len(priority)), -s["score"], -s["subs"]))
             if not runs:  # the newest run: its four tabs
                 tabs = [(tab_name, ANOMALY_WIDTHS,
diff --git a/test_finder.py b/test_finder.py
index 791865b..2600694 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -38,6 +38,21 @@ ANOMALY_HEADER = ["Score", "*", "Ссылка на канал", "Подписч
 ANOMALY_WIDTHS = [9, 3, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14]
 RUN_HEADER = [*ANOMALY_HEADER, "Вкладки"]  # a run's own sheet in the workbook: all its rows, and the tabs each fits
 RUN_WIDTHS = [*ANOMALY_WIDTHS, 10]
+HEAT_HEADER = ["Heat", "Разгон", "Охват", "Просмотры за сутки"]  # the four columns after "*"
+HEAT_WIDTHS = [8, 9, 9, 12]
+URL = 2 + len(HEAT_HEADER)  # the column of the channel's link: after Score, "*" and the Heat columns
+
+
+def with_heat(columns, cells=HEAT_HEADER):
+    """A header (or widths, or a row) of the columns before Heat, with the columns of Heat put in after the "*"."""
+    return [*columns[:2], *cells, *columns[2:]]
+
+
+def core(row):
+    """A row of the workbook without the columns of Heat: the columns the older tests know."""
+    return [*row[:2], *row[URL:]]
+
+
 TAB_NAMES = ["Аномалии 1", "Аномалии 2", "Аномалии 3", "Аномалии 4"]
 TAB_KEYS = ["anomalies_1", "anomalies_2", "anomalies_3", "anomalies_4"]
 NO_OP_STATS = {"keywords": 0, "skipped_keywords": 0, "videos": 0, "qualified": 0, "channels": 0, "anomalies": 0,
@@ -1550,7 +1565,7 @@ class RunCase(unittest.TestCase):
         return read_xlsx(self.folder / finder.TABLE)
 
     def sheet(self, now):
-        return [padded(r, 13) for r in dict(self.book())[finder.label(finder.stamp(now))]]
+        return [core(padded(r, 13 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(now))]]
 
     def store(self, *rows):
         """Snapshots of the run NOW written straight to the database. A row is (channel id, subscribers, age in days,
@@ -1569,7 +1584,7 @@ class RunCase(unittest.TestCase):
 
     def tab(self, number):
         """The rows of the workbook's anomaly tab `number` (1 to 4), the newest run's."""
-        return [padded(r, 11) for r in dict(self.book())[TAB_NAMES[number - 1]]]
+        return [core(padded(r, 11 + len(HEAT_HEADER))) for r in dict(self.book())[TAB_NAMES[number - 1]]]
 
     def phrases(self):
         return [padded(r, 11) for r in dict(self.book())["Фразы"]]
@@ -2644,15 +2659,15 @@ class AddedDateWorkbookTest(unittest.TestCase):
             for tab_name in TAB_NAMES:
                 rows = book[tab_name]
                 self.assertEqual(rows[0], finder.ANOMALY_HEAD)
-                self.assertTrue(all(len(row) == 12 for row in rows))
-                for row in rows[1:]:
+                self.assertTrue(all(len(row) == len(finder.ANOMALY_HEAD) for row in rows))
+                for row in map(core, rows[1:]):
                     expected_at = instants[0] if row[2] == url("C_repeat") else instants[-1]
                     self.assertEqual(row[11], finder.label(finder.stamp(expected_at))[:10], tab_name)
 
             for at in instants:
                 sheet = book[finder.label(finder.stamp(at))]
                 self.assertEqual(sheet[0], [*finder.ANOMALY_HEAD, "Вкладки"])
-                by_url = {row[2]: row for row in sheet[1:]}
+                by_url = {row[2]: row for row in map(core, sheet[1:])}
                 self.assertEqual(by_url[url("C_repeat")][11], finder.label(finder.stamp(instants[0]))[:10])
                 if at == instants[-1]:
                     self.assertEqual(by_url[url("C_new")][11], finder.label(finder.stamp(instants[-1]))[:10])
@@ -2676,7 +2691,7 @@ class AddedDateWorkbookTest(unittest.TestCase):
             self.assertTrue(finder.write_table(folder))
             rows = dict(read_xlsx(folder / finder.TABLE))[finder.label(run_at)]
             self.assertEqual(rows[0], [*finder.ANOMALY_HEAD, "Вкладки"])
-            self.assertEqual(rows[1][11], finder.label(run_at)[:10])
+            self.assertEqual(core(rows[1])[11], finder.label(run_at)[:10])
 
 
 class WorkbookTest(RunCase):
@@ -2687,10 +2702,11 @@ class WorkbookTest(RunCase):
         self.assertEqual([name for name, _ in book],
                          ["Фразы", "Подсказки", *TAB_NAMES, finder.label(finder.stamp(LATER)), finder.label(finder.stamp(NOW))])
         self.assertEqual([rows[0] for _, rows in book],
-                         [PHRASE_HEADER, SUGGEST_HEADER, *[ANOMALY_HEADER] * 4, RUN_HEADER, RUN_HEADER])
+                         [PHRASE_HEADER, SUGGEST_HEADER, *[with_heat(ANOMALY_HEADER)] * 4, with_heat(RUN_HEADER), with_heat(RUN_HEADER)])
         active, widths = layout(self.folder / finder.TABLE)
         self.assertEqual(active, "2")  # «Аномалии 1»
-        self.assertEqual(widths, [PHRASE_WIDTHS, SUGGEST_WIDTHS, *[ANOMALY_WIDTHS] * 4, RUN_WIDTHS, RUN_WIDTHS])
+        heat_widths = lambda widths: with_heat(widths, HEAT_WIDTHS)
+        self.assertEqual(widths, [PHRASE_WIDTHS, SUGGEST_WIDTHS, *[heat_widths(ANOMALY_WIDTHS)] * 4, heat_widths(RUN_WIDTHS), heat_widths(RUN_WIDTHS)])
 
     def test_a_workbook_without_any_run_opens_on_the_phrases(self):
         with closing(sqlite3.connect(self.db)) as con:
@@ -2710,7 +2726,7 @@ class WorkbookTest(RunCase):
             self.assertEqual(self.tab(number), [ANOMALY_HEADER, *rows], number)
         with zipfile.ZipFile(self.folder / finder.TABLE) as z:
             sheet = ET.fromstring(z.read("xl/worksheets/sheet7.xml"))  # the phrases, suggestions, four tabs, then the run
-        link = sheet.find(".//m:c[@r='C3']", NS)
+        link = sheet.find(".//m:c[@r='%s3']" % chr(65 + URL), NS)  # the url comes after the columns of Heat
         self.assertEqual(link.find("m:f", NS).text, 'HYPERLINK("https://www.youtube.com/@newlofi")')
 
     def test_rows_are_sorted_by_score_not_by_subscribers(self):
@@ -2788,8 +2804,8 @@ class WorkbookTest(RunCase):
         self.run_finder(["a"], half_a_minute)
         book = self.book()
         self.assertEqual([name for name, _ in book], ["Фразы", "Подсказки", *TAB_NAMES, finder.label(finder.stamp(NOW))])
-        self.assertEqual({r[2]: r[3] for r in book[6][1][1:]}["https://www.youtube.com/@newlofi"], 2600)  # the newer run's
-        self.assertEqual({r[2]: r[3] for r in book[2][1][1:]}["https://www.youtube.com/@newlofi"], 2600)  # and its tab's
+        self.assertEqual({r[URL]: r[URL + 1] for r in book[6][1][1:]}["https://www.youtube.com/@newlofi"], 2600)  # the newer run's
+        self.assertEqual({r[URL]: r[URL + 1] for r in book[2][1][1:]}["https://www.youtube.com/@newlofi"], 2600)  # and its tab's
         self.assertEqual(len(book[0][1]), 1 + 1)  # both runs are in the phrases
 
     def test_phrase_rows_show_latest_visits_active_phrases_and_cut_history(self):
@@ -3734,7 +3750,7 @@ class CrawlTest(RunCase):
         self.feature("seed", "kid")
         pushed = []
         def capture(sheets):
-            pushed.append(([row[2] for row in sheets[2][2][1:]], sheets[1]))
+            pushed.append(([row[URL] for row in sheets[2][2][1:]], sheets[1]))
 
         with mock.patch.object(finder, "push_sheets", capture):
             self.run_finder()
@@ -3840,6 +3856,85 @@ class BannedRunTest(RunCase):
         self.assertEqual(self.fake.handles_requested(), [])
 
 
+class HeatTest(RunCase):
+    """The Heat columns after the "*" (finder.heat_cells): Heat, Разгон, Охват, Просмотры за сутки. Score never moves."""
+
+    T = datetime(2026, 10, 9, 12, tzinfo=timezone.utc)
+    TOP = "2026-09-20T00:00:00Z"
+
+    def cells(self, trail=(), subs=2000, age=40, views=50000, published=TOP):
+        """heat_cells of a channel of `age` days with `subs` and a top video of `views`; trail: (hours ago, subs, views)."""
+        snapshot = {"subs": subs, "age": age, "top_views": views, "top_published_at": published}
+        trail = [(self.T - timedelta(hours=h), s, v, self.TOP) for h, s, v in trail]
+        return finder.heat_cells(snapshot, self.T, trail)
+
+    def test_the_columns_and_their_widths_agree(self):
+        self.assertEqual(len(finder.ANOMALY_HEAD), len(finder.ANOMALY_WIDTHS))
+        self.assertEqual(finder.ANOMALY_HEAD[1:URL], ["*", *HEAT_HEADER])
+        self.assertEqual(finder.ANOMALY_WIDTHS[2:URL], HEAT_WIDTHS)
+        self.assertEqual(finder.HEAT_HEAD, HEAT_HEADER)
+
+    def test_without_an_earlier_snapshot_only_the_reach_counts(self):
+        self.assertEqual(self.cells(), [1.0, None, 25.0, None])  # 50 000 views / 2000 subscribers = the norm
+        self.assertEqual(self.cells(views=None), [None, None, None, None])  # no top video known: nothing to say
+        self.assertEqual(self.cells([(10, 1900, 40000)]), [1.0, None, 25.0, None])  # 10 hours old: too fresh
+
+    def test_a_channel_as_fast_as_ever_has_a_razgon_of_one(self):
+        # 50 subscribers a day for 40 days; 100 gained in the 2 days since the baseline: 1.0. The top video: 5000 views a day
+        self.assertEqual(self.cells([(48, 1900, 40000)]), [1.0, 1.0, 25.0, 5000.0])
+
+    def test_a_faster_channel_has_a_razgon_above_one_and_heat_multiplies_it(self):
+        self.assertEqual(self.cells([(48, 1600, 40000)]), [3.0, 3.0, 25.0, 5000.0])  # (400 + 50) / (50 * (2 + 1))
+        self.assertEqual(self.cells([(48, 1600, 40000)], views=10 ** 7)[0], 12.0)  # reach 5000: capped at 4, times 3
+
+    def test_a_short_span_is_pulled_to_one_and_lost_subscribers_do_not_count_below_zero(self):
+        self.assertEqual(self.cells([(24, 2000, 49000)])[1], 0.5)   # no gain in a day: 50 / (50 * 2)
+        self.assertEqual(self.cells([(24, 2100, 49000)])[1], 0.5)   # 100 lost count as none
+
+    def test_a_cheap_top_video_pulls_heat_to_the_floor(self):
+        self.assertEqual(self.cells(views=10), [0.25, None, 0.005, None])  # old subscribers: reach 0.005
+        self.assertEqual(self.cells([(48, 1600, 5)], views=10)[0], 0.75)   # 0.25 for the reach times 3 for the pace
+
+    def test_the_baseline_is_the_oldest_snapshot_between_20_hours_and_7_days(self):
+        trail = [(300, 100, 1), (100, 1800, 30000), (30, 1950, 45000), (5, 1990, 49000)]
+        # 300 h is older than 7 days, 5 h is too fresh: 100 h it is, 200 gained in 4.1667 days
+        self.assertEqual(self.cells(trail)[1], 0.968)  # (200 + 50) / (50 * (4.1667 + 1))
+        self.assertEqual(self.cells(trail)[3], 4800.0)  # 20 000 views in 4.1667 days
+
+    def test_a_new_top_video_has_no_pace(self):
+        snapshot = {"subs": 2000, "age": 40, "top_views": 50000, "top_published_at": "2026-10-01T00:00:00Z"}
+        trail = [(self.T - timedelta(hours=48), 1900, 40000, self.TOP)]
+        self.assertEqual(finder.heat_cells(snapshot, self.T, trail)[3], None)
+
+    def test_the_constants_switch_the_trend_and_the_cap_off(self):
+        with mock.patch.object(finder, "HEAT_DAYS", 0):
+            self.assertEqual(self.cells([(48, 1600, 40000)]), [1.0, None, 25.0, None])
+        with mock.patch.object(finder, "HEAT_CAP", 1.0):
+            self.assertEqual(self.cells([(48, 1600, 40000)], views=10 ** 7)[0], 1.0)
+
+    def test_the_sheets_show_heat_after_the_star_and_score_is_untouched(self):
+        with closing(sqlite3.connect(self.db)) as con, con:
+            finder.prepare(con)
+            for hours, subs, views in ((26, 1900, 40000), (0, 2000, 50000)):
+                at = NOW - timedelta(hours=hours)
+                con.execute("INSERT INTO runs (run_at, complete) VALUES (?, 1)", (finder.stamp(at),))
+                con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title,"
+                            " top_published_at, source, white, videos, oldest_at) VALUES (?, 'C_h', ?, ?, ?, ?, 't', ?, ?, NULL, 1, ?)",
+                            (finder.stamp(at), url("C_h"), subs, finder.stamp(NOW - timedelta(days=40)), views,
+                             "2026-09-01T00:00:00Z", finder.FROM_SEARCH, finder.stamp(NOW - timedelta(days=40))))
+        self.assertTrue(finder.write_table(self.folder))
+        book = dict(self.book())
+        head, row = book[TAB_NAMES[0]][0], book[TAB_NAMES[0]][1]
+        self.assertEqual(head[:URL], ["Score", "*", *HEAT_HEADER])
+        self.assertEqual(row[:2], [50, None])  # 2000 / 40: the score is what it was
+        lifetime = 2000 / 40
+        momentum = (100 + lifetime) / (lifetime * (26 / 24 + 1))
+        self.assertEqual(row[2:URL], [float("%.3g" % momentum), float("%.3g" % momentum), 25.0, float("%.3g" % (10000 / (26 / 24)))])
+        self.assertEqual(book[finder.label(finder.stamp(NOW))][1][2:URL], row[2:URL])  # the run's own sheet agrees
+        older = book[finder.label(finder.stamp(NOW - timedelta(hours=26)))][1]
+        self.assertEqual(older[2:URL], [0.842, None, 21.1, None])  # as of that run, nothing earlier: no trend, 40 000 / 1900 views a subscriber
+
+
 class StarTest(RunCase):
     """The column "*" right after the score: more subscribers than the top video has views."""
 
@@ -3868,11 +3963,11 @@ class StarTest(RunCase):
             con.execute("UPDATE runs SET run_at = ?", (finder.stamp(NOW - timedelta(days=1)),))
         self.store(("C_new_run", 1000, 10, None, None, 1))
         finder.write_table(self.folder)
-        older = [padded(r) for r in dict(self.book())[finder.label(finder.stamp(NOW - timedelta(days=1)))]]
+        older = [core(padded(r, 13 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(NOW - timedelta(days=1)))]]
         self.assertEqual(older[0][:3], ["Score", "*", "Ссылка на канал"])
         self.assertEqual({r[2]: r[1] for r in older[1:]}, stars)
         widths = layout(self.folder / finder.TABLE)[1]
-        self.assertEqual([w[:3] for w in widths[2:]], [[9, 3, 45]] * 6)  # four tabs and two run sheets
+        self.assertEqual([w[:2] + w[URL:URL + 1] for w in widths[2:]], [[9, 3, 45]] * 6)  # four tabs and two run sheets
 
     def test_the_google_sheet_gets_the_star_in_the_same_column(self):
         self.stored()
@@ -3882,10 +3977,10 @@ class StarTest(RunCase):
                 mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: sent.append(request) or answer):
             finder.write_table(self.folder, push=True)
         tab = json.loads(sent[0].data)["sheets"][0]
-        self.assertEqual(tab["rows"][0][:3], ["Score", "*", "Ссылка на канал"])
-        self.assertEqual({r[2]: r[1] for r in tab["rows"][1:]},
+        self.assertEqual(core(tab["rows"][0])[:3], ["Score", "*", "Ссылка на канал"])
+        self.assertEqual({r[2]: r[1] for r in map(core, tab["rows"][1:])},
                          {'=HYPERLINK("%s")' % url(c): "*" if c == "C_less" else "" for c in ("C_less", "C_equal", "C_more", "C_none")})
-        self.assertEqual(tab["widths"][:3], [9, 3, 45])
+        self.assertEqual(core(tab["widths"])[:3], [9, 3, 45])
 
 
 class WhiteRunTest(RunCase):
@@ -3952,10 +4047,11 @@ class WhiteSheetTest(RunCase):
                          [(url("C_crawl"), "США", parent), (url("C_old_row"), None, "поиск"), (url("C_search"), None, "поиск")])
         with zipfile.ZipFile(self.folder / finder.TABLE) as z:
             sheet = ET.fromstring(z.read("xl/worksheets/sheet7.xml"))  # the phrases, suggestions, four tabs, then the run
-        link = sheet.find(".//m:c[@r='K2']", NS)  # the crawled channel comes first
+        source = chr(65 + 10 + len(HEAT_HEADER))  # the column "Найден через"
+        link = sheet.find(".//m:c[@r='%s2']" % source, NS)  # the crawled channel comes first
         self.assertEqual((link.get("t"), link.find("m:f", NS).text), ("str", 'HYPERLINK("%s")' % parent))
-        self.assertEqual(sheet.find(".//m:c[@r='K3']/m:is/m:t", NS).text, "поиск")  # plain text, not a link
-        self.assertEqual(layout(self.folder / finder.TABLE)[1][6], RUN_WIDTHS)
+        self.assertEqual(sheet.find(".//m:c[@r='%s3']/m:is/m:t" % source, NS).text, "поиск")  # plain text, not a link
+        self.assertEqual(layout(self.folder / finder.TABLE)[1][6], with_heat(RUN_WIDTHS, HEAT_WIDTHS))
 
     def test_the_google_sheet_gets_the_same_columns_and_order(self):
         parent = "https://www.youtube.com/@parent"
@@ -3966,9 +4062,9 @@ class WhiteSheetTest(RunCase):
                 mock.patch.object(finder.urllib.request, "urlopen", lambda request, timeout=None: sent.append(request) or answer):
             finder.write_table(self.folder, push=True, white_order=["США", "Германия"])
         run = json.loads(sent[0].data)["sheets"][0]
-        self.assertEqual((run["name"], run["widths"]), ("Аномалии 1", ANOMALY_WIDTHS))
-        self.assertEqual(run["rows"][0], ANOMALY_HEADER)
-        self.assertEqual([(r[2], r[9], r[10]) for r in run["rows"][1:]],
+        self.assertEqual((run["name"], run["widths"]), ("Аномалии 1", with_heat(ANOMALY_WIDTHS, HEAT_WIDTHS)))
+        self.assertEqual(run["rows"][0], with_heat(ANOMALY_HEADER))
+        self.assertEqual([(r[2], r[9], r[10]) for r in map(core, run["rows"][1:])],
                          [('=HYPERLINK("%s")' % url("C_b"), "Германия", '=HYPERLINK("%s")' % parent),
                           ('=HYPERLINK("%s")' % url("C_a"), "", "поиск")])
 
@@ -4037,7 +4133,7 @@ class TabSheetTest(RunCase):
         finder.write_table(self.folder)
         self.assertEqual([self.urls(n) for n in (1, 2, 3, 4)], [[url("C_new_run")], [url("C_new_run")], [], []])
         book = dict(self.book())
-        self.assertEqual([r[2] for r in book[finder.label(finder.stamp(NOW - timedelta(days=1)))][1:]], [url("C_old_run")])
+        self.assertEqual([r[URL] for r in book[finder.label(finder.stamp(NOW - timedelta(days=1)))][1:]], [url("C_old_run")])
 
 
 class OldChannelTest(RunCase):
@@ -4201,7 +4297,7 @@ class PrepareTest(unittest.TestCase):
             book = dict(read_xlsx(folder / finder.TABLE))
             sheet = book[finder.label("2026-10-06T03:00:00+00:00")]
             # NULL source: the search; NULL videos: counted as 1, so the score stays subscribers per day; no tab fits
-            self.assertEqual(padded(sheet[1], 13), [142.9, "*", "https://x", 5000, 35, None, 7, "t", "p", None, "поиск", finder.label("2026-10-06T03:00:00+00:00")[:10], None])
+            self.assertEqual(padded(core(padded(sheet[1], 13 + len(HEAT_HEADER))), 13), [142.9, "*", "https://x", 5000, 35, None, 7, "t", "p", None, "поиск", finder.label("2026-10-06T03:00:00+00:00")[:10], None])
             self.assertEqual([len(book[name]) for name in TAB_NAMES], [1, 1, 1, 1])  # the four tabs hold only a header
 
 
@@ -4999,11 +5095,12 @@ class SheetsPushTest(RunCase):
         self.assertEqual(suggestions["rows"], [SUGGEST_HEADER, ["western gothic", finder.label(finder.stamp(NOW))[:10],
                                                                       2, 2, "100%", '=HYPERLINK("https://www.youtube.com/@newlofi")']])
         self.assertEqual([(t["key"], t["name"], t["mode"], t["widths"], t["rows"][0]) for t in tabs],
-                         [(key, name, "replace", ANOMALY_WIDTHS, ANOMALY_HEADER) for key, name in zip(TAB_KEYS, TAB_NAMES)])
+                         [(key, name, "replace", with_heat(ANOMALY_WIDTHS, HEAT_WIDTHS), with_heat(ANOMALY_HEADER)) for key, name in zip(TAB_KEYS, TAB_NAMES)])
         self.assertNotIn("Аномалии", [t["name"] for t in payload["sheets"]])  # the old single tab is gone
-        young = [50, "*", '=HYPERLINK("%s")' % url("C_young"), 1800, 36, 1, 77, "v_young", "2026-09-25", "", "поиск", finder.label(finder.stamp(NOW))[:10]]
-        new = [37.6, "*", '=HYPERLINK("https://www.youtube.com/@newlofi")', 2500, 47, 2, 900, 'Rain, "Lofi" & Chill',
-               "2026-09-30", "", "поиск", finder.label(finder.stamp(NOW))[:10]]
+        young = with_heat([50, "*", '=HYPERLINK("%s")' % url("C_young"), 1800, 36, 1, 77, "v_young", "2026-09-25", "", "поиск", finder.label(finder.stamp(NOW))[:10]],
+                          [0.25, "", 0.0428, ""])  # a first sight has no trend; the reach 77 / 1800 is far below the norm
+        new = with_heat([37.6, "*", '=HYPERLINK("https://www.youtube.com/@newlofi")', 2500, 47, 2, 900, 'Rain, "Lofi" & Chill',
+                         "2026-09-30", "", "поиск", finder.label(finder.stamp(NOW))[:10]], [0.25, "", 0.36, ""])
         self.assertEqual([t["rows"][1:] for t in tabs], [[young, new], [young, new], [], []])  # both are young
 
     def test_older_runs_stay_in_the_workbook_only_and_the_tabs_show_the_newest(self):
@@ -5019,7 +5116,7 @@ class SheetsPushTest(RunCase):
         self.assertEqual([(t["key"], t["name"], t["mode"]) for t in newest],
                          [*[(key, name, "replace") for key, name in zip(TAB_KEYS, TAB_NAMES)],
                           ("lists", "Списки", "keep"), ("phrases", "Фразы", "replace"), ("suggest", "Подсказки", "replace")])
-        self.assertEqual([[r[2] for r in t["rows"][1:]] for t in newest[:4]],
+        self.assertEqual([[r[URL] for r in t["rows"][1:]] for t in newest[:4]],
                          [['=HYPERLINK("https://www.youtube.com/@newlofi")']] * 2 + [[], []])
 
     def test_without_an_address_and_token_nothing_is_sent(self):
```

### Step 11 — «Стабильность» from the median views of the long uploads

`git apply docs/superpowers/plans/2026-10-10-optimize/11-P4.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 580 OK

```diff
diff --git a/finder.py b/finder.py
index fdb4d42..1ee1151 100644
--- a/finder.py
+++ b/finder.py
@@ -34,12 +34,13 @@ their long videos, in four tabs by age and by how many long videos they have.
   channel and the date of its first long video for an old one (at least 1 day). A row of before v4 has no count of long
   videos and counts as 1. The column "*" right after it holds a "*" when the channel has more subscribers than its top
   video has views: its subscribers are most likely old, not earned by the new videos.
-- Heat: four columns right after the "*"; Score and the order of the rows are never touched. "Охват": views of the top
+- Heat: five columns right after the "*"; Score and the order of the rows are never touched. "Охват": views of the top
   video per subscriber. "Разгон": subscribers gained a day since the channel's snapshot that is 20 hours to 7 days old,
   over its lifetime pace (subscribers / age), smoothed because the API rounds subscribers to 3 digits; 1.0 = as fast as
   always, empty on a first sight. "Просмотры за сутки": views a day the top video gained over the same span. "Heat" =
   Охват / 25 times Разгон, each kept between 1/4 and 4 (an empty Разгон counts as 1.0): under 1 the subscribers were not
-  earned by views, over 2 the algorithm carries the channel.
+  earned by views, over 2 the algorithm carries the channel. "Стабильность": the median views of the channel's long
+  music uploads over the top video's (read with it, no extra call): near 1 every upload pulls, near 0 one hit carries it.
 - Tabs: "Аномалии 1" young channels with at most 30 long videos, "Аномалии 2" young ones with under 270, "Аномалии 3"
   old ones with at most 30, "Аномалии 4" old ones with under 270; so a young channel with 30 videos is on 1 and 2.
   Each tab shows the newest run's channels that fit it. A channel is old when it was created 90 or more days before
@@ -265,6 +266,7 @@ CREATE TABLE IF NOT EXISTS snapshots (
   white TEXT,  -- the title of the white-list tag it matched, or NULL
   videos INTEGER,  -- its long videos (the "Videos" tab: no Shorts, no live streams); NULL in rows of before v4
   oldest_at TEXT,  -- the date of its first long video: an old channel's age; NULL in rows of before v4
+  median_views INTEGER,  -- the median views of its long music uploads (top_video reads them all anyway); NULL in older rows
   PRIMARY KEY (run_at, channel_id)
 );
 CREATE TABLE IF NOT EXISTS funnel (
@@ -292,7 +294,8 @@ def prepare(con: sqlite3.Connection) -> None:
     """Create the tables, and give a snapshots table of an older layout the columns it lacks, keeping its rows."""
     con.executescript(SCHEMA)
     have = {r[1] for r in con.execute("PRAGMA table_info(snapshots)")}
-    for column, kind in (("source", "TEXT"), ("white", "TEXT"), ("videos", "INTEGER"), ("oldest_at", "TEXT")):
+    for column, kind in (("source", "TEXT"), ("white", "TEXT"), ("videos", "INTEGER"), ("oldest_at", "TEXT"),
+                         ("median_views", "INTEGER")):
         if column not in have:
             con.execute("ALTER TABLE snapshots ADD COLUMN %s %s" % (column, kind))
     have = {r[1] for r in con.execute("PRAGMA table_info(funnel)")}
@@ -1561,9 +1564,9 @@ def top_video(video_ids: list[str], ta: dict | None = None, white: list = ()) ->
     list of TA: the channel is then out. Otherwise a dict with "white", the best rank on the white list over all the
     uploads (title and tags, whatever their length or category), and, when there is one, the most viewed upload of
     20 minutes or longer in the music category (the first wins a tie) as "title", "views" and "published_at", as of
-    now."""
+    now, and the "median" views of all such uploads."""
     ta = NO_TA if ta is None else ta
-    best, rank = {}, len(white)
+    best, rank, views_all = {}, len(white), []
     for i in range(0, len(video_ids), 50):
         response = api("videos", part="contentDetails,statistics,snippet", id=",".join(video_ids[i:i + 50]))
         for v in response.get("items", []):
@@ -1579,10 +1582,11 @@ def top_video(video_ids: list[str], ta: dict | None = None, white: list = ()) ->
                 rank = min(rank, white_rank(white, text, langs))
             except BAD_ITEM:
                 continue  # a malformed item is skipped, never fatal
-            if (duration >= MIN_DURATION and snippet.get("categoryId") == MUSIC_CATEGORY
-                    and (not best or views > best["views"])):
-                best = {"title": title, "views": views, "published_at": published_at}
-    return {**best, "white": rank}
+            if duration >= MIN_DURATION and snippet.get("categoryId") == MUSIC_CATEGORY:
+                views_all.append(views)
+                if not best or views > best["views"]:
+                    best = {"title": title, "views": views, "published_at": published_at}
+    return {**best, **({"median": statistics.median_low(views_all)} if views_all else {}), "white": rank}
 
 
 def check_channel(ch: dict, cutoff: datetime, ta: dict | None, white: list) -> dict | None:
@@ -1836,11 +1840,11 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
                         with con:
                             added = con.execute(
                                 "INSERT OR IGNORE INTO snapshots (run_at, channel_id, url, subs, first_video_at,"
-                                " top_views, top_title, top_published_at, source, white, videos, oldest_at)"
-                                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
+                                " top_views, top_title, top_published_at, source, white, videos, oldest_at, median_views)"
+                                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                 (run_at, ch["channel_id"], ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                  top["title"], top["published_at"], url, white_title(white, rank), result["videos"],
-                                 result["oldest"])).rowcount
+                                 result["oldest"], top.get("median"))).rowcount
                         saved += added
                         found_by[heat] += added
                         hot.add(ch["channel_id"])
@@ -1866,8 +1870,8 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
     return saved
 
 
-HEAT_HEAD = ["Heat", "Разгон", "Охват", "Просмотры за сутки"]
-HEAT_WIDTHS = [8, 9, 9, 12]
+HEAT_HEAD = ["Heat", "Разгон", "Охват", "Просмотры за сутки", "Стабильность"]
+HEAT_WIDTHS = [8, 9, 9, 12, 12]
 ANOMALY_HEAD = ["Score", "*", *HEAT_HEAD, "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео",
                 "Просмотры топ-видео", "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через",
                 "Дата добавления"]
@@ -1875,12 +1879,15 @@ ANOMALY_WIDTHS = [9, 3, *HEAT_WIDTHS, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14]
 
 
 def heat_cells(s: dict, run_time: datetime, trail: list) -> list:
-    """The four cells HEAT_HEAD names, for the snapshot `s` (its "subs", "age", "top_views" and "top_published_at").
+    """The five cells HEAT_HEAD names, for the snapshot `s` (its "subs", "age", "top_views", "top_published_at" and
+    "median_views").
     `trail`: the channel's snapshots as (time, subs, top views, date of the top video), oldest first; the baseline is
     the oldest of them that is HEAT_MIN_HOURS to HEAT_DAYS days old at `run_time`. Score is never touched.
     Разгон: subscribers gained a day since the baseline over the lifetime pace (subs / age), smoothed with
     HEAT_PRIOR_DAYS days at that pace; 1.0 = as fast as always. Охват: views of the top video per subscriber.
     Просмотры за сутки: views a day the top video gained since the baseline (empty when another video is on top now).
+    Стабильность: the median views of the channel's long music uploads over the top video's: near 1 every upload pulls,
+    near 0 one hit carries the channel (empty in rows of before median_views).
     Heat: Охват / REACH_NORM times Разгон, each kept between 1/HEAT_CAP and HEAT_CAP; an unknown Разгон counts as 1.0."""
     i = bisect_left(trail, (run_time - timedelta(days=HEAT_DAYS),))  # the oldest snapshot that is at most HEAT_DAYS old
     base = trail[i] if i < len(trail) and run_time - trail[i][0] >= timedelta(hours=HEAT_MIN_HOURS) else None
@@ -1895,7 +1902,9 @@ def heat_cells(s: dict, run_time: datetime, trail: list) -> list:
             pace = max(0, views - base[2]) / days
     band = lambda x: min(HEAT_CAP, max(1 / HEAT_CAP, x))
     heat = None if reach is None else band(reach / REACH_NORM) * band(1.0 if momentum is None else momentum)
-    return [None if x is None else float("%.3g" % x) for x in (heat, momentum, reach, pace)]  # 3 digits, like the API's subscribers
+    median = s.get("median_views")
+    stable = median / views if views and median is not None else None
+    return [None if x is None else float("%.3g" % x) for x in (heat, momentum, reach, pace, stable)]  # 3 digits, like the API's subscribers
 
 
 def anomaly_row(s: dict) -> list:
@@ -2221,7 +2230,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
                 source = FROM_SEARCH if cid in found_channels else known.get(cid, FROM_SEARCH)
                 snapshots.append((stamp(now), cid, ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                   top["title"], top["published_at"], source, white_title(white, result["white"]),
-                                  result["videos"], result["oldest"]))
+                                  result["videos"], result["oldest"], top.get("median")))
 
         for v in qualified.values():
             if v["channel_id"] in ta_channels:
@@ -2258,8 +2267,8 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
         with con:
             con.execute("INSERT INTO runs (run_at, complete) VALUES (?, ?)", (stamp(now), int(complete)))
             con.executemany("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title,"
-                            " top_published_at, source, white, videos, oldest_at)"
-                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", snapshots)
+                            " top_published_at, source, white, videos, oldest_at, median_views)"
+                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", snapshots)
             con.executemany("INSERT INTO funnel (" + ", ".join(FUNNEL_COLUMNS) + ") VALUES (" +
                             ", ".join("?" for _ in FUNNEL_COLUMNS) + ")", funnel)
             con.executemany("INSERT OR REPLACE INTO video_views (run_at, video_id, age, views, full) VALUES (?, ?, ?, ?, ?)",
diff --git a/test_finder.py b/test_finder.py
index 2600694..e564b42 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -38,8 +38,8 @@ ANOMALY_HEADER = ["Score", "*", "Ссылка на канал", "Подписч
 ANOMALY_WIDTHS = [9, 3, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14]
 RUN_HEADER = [*ANOMALY_HEADER, "Вкладки"]  # a run's own sheet in the workbook: all its rows, and the tabs each fits
 RUN_WIDTHS = [*ANOMALY_WIDTHS, 10]
-HEAT_HEADER = ["Heat", "Разгон", "Охват", "Просмотры за сутки"]  # the four columns after "*"
-HEAT_WIDTHS = [8, 9, 9, 12]
+HEAT_HEADER = ["Heat", "Разгон", "Охват", "Просмотры за сутки", "Стабильность"]  # the five columns after "*"
+HEAT_WIDTHS = [8, 9, 9, 12, 12]
 URL = 2 + len(HEAT_HEADER)  # the column of the channel's link: after Score, "*" and the Heat columns
 
 
@@ -1236,7 +1236,7 @@ class CheckChannelTest(unittest.TestCase):
         fake = self.world("x", page([ago(5), ago(200)], ids=["u1", "u2"]))  # a young channel may show old re-uploads
         result = self.check(fake, candidate("x", 10))
         self.assertEqual(result, {"videos": 2, "oldest": finder.stamp(datetime.fromisoformat(ago(200))), "white": 3,
-                                  "top": {"title": "Top", "views": 50, "published_at": "2026-10-06T12:00:00Z", "white": 3}})
+                                  "top": {"title": "Top", "views": 50, "published_at": "2026-10-06T12:00:00Z", "median": 10, "white": 3}})
         self.assertEqual(fake.playlists_requested(), ["UULF_x"])
         self.assertEqual(fake.ids_requested("videos"), ["u1", "u2"])
 
@@ -1351,7 +1351,7 @@ class TopVideoTest(unittest.TestCase):
     def test_the_most_viewed_video_of_20_minutes_or_more_wins(self):
         items = [video("v_short", "C", "PT3M", views=10 ** 6), video("v_long", "C", "PT30M", views=500, title="Long"),
                  video("v_mid", "C", "PT25M", views=900, title="Mid", published="2026-09-30T08:00:00Z")]
-        self.assertEqual(top(items), {"title": "Mid", "views": 900, "published_at": "2026-09-30T08:00:00Z", "white": 0})
+        self.assertEqual(top(items), {"title": "Mid", "views": 900, "published_at": "2026-09-30T08:00:00Z", "median": 500, "white": 0})
 
     def test_the_20_minute_floor_is_inclusive_and_a_tie_goes_to_the_first(self):
         self.assertEqual(top([video("v_1199", "C", "PT19M59S", views=5)]), {"white": 0})
@@ -2086,12 +2086,12 @@ class RunTest(RunCase):
             "run_at": run_at, "channel_id": "C_new", "url": "https://www.youtube.com/@newlofi", "subs": 2500,
             "first_video_at": "2026-08-20T10:00:00+00:00", "top_views": 900, "top_title": 'Rain, "Lofi" & Chill',
             "top_published_at": "2026-09-30T00:00:00Z", "source": "поиск", "white": None,  # the 3-minute upload never
-            "videos": 2, "oldest_at": "2026-08-20T10:00:00+00:00"})                       # becomes the top, but is counted
+            "videos": 2, "oldest_at": "2026-08-20T10:00:00+00:00", "median_views": 900})  # becomes the top, but is counted
         self.assertEqual(snaps["C_young"], {
             "run_at": run_at, "channel_id": "C_young", "url": url("C_young"), "subs": 1800,
             "first_video_at": "2026-09-01T00:00:00+00:00", "top_views": 77, "top_title": "v_young",
             "top_published_at": "2026-09-25T00:00:00Z", "source": "поиск", "white": None,
-            "videos": 1, "oldest_at": "2026-09-25T00:00:00+00:00"})
+            "videos": 1, "oldest_at": "2026-09-25T00:00:00+00:00", "median_views": 77})
         # "b" failed before it found anything, so only "a" has a funnel row
         self.assertEqual(self.query("SELECT run_at, keyword, found, blacklisted, ta, live_or_bad, too_short, qualified, channels, anomalies, cut FROM funnel"), [{
             "run_at": run_at, "keyword": "a", "found": 8, "blacklisted": 0, "ta": 0, "live_or_bad": 1,
@@ -3154,7 +3154,7 @@ class CrawlTest(RunCase):
             "run_at": finder.stamp(NOW), "channel_id": "C_kid", "url": url("C_kid"), "subs": 3000,
             "first_video_at": finder.stamp(datetime.fromisoformat(ago(30))), "top_views": 800, "top_title": "song kid",
             "top_published_at": "2026-10-06T12:00:00Z", "source": url("C_seed"), "white": None, "videos": 1,
-            "oldest_at": finder.stamp(datetime.fromisoformat(ago(30)))})
+            "oldest_at": finder.stamp(datetime.fromisoformat(ago(30))), "median_views": 800})
         self.assertEqual(snaps["C_seed"]["source"], "поиск")
         self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 1, 0, QUEUE_EMPTY)])  # the seed and the kid were opened
         self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])
@@ -3862,9 +3862,10 @@ class HeatTest(RunCase):
     T = datetime(2026, 10, 9, 12, tzinfo=timezone.utc)
     TOP = "2026-09-20T00:00:00Z"
 
-    def cells(self, trail=(), subs=2000, age=40, views=50000, published=TOP):
-        """heat_cells of a channel of `age` days with `subs` and a top video of `views`; trail: (hours ago, subs, views)."""
-        snapshot = {"subs": subs, "age": age, "top_views": views, "top_published_at": published}
+    def cells(self, trail=(), subs=2000, age=40, views=50000, published=TOP, median=None):
+        """heat_cells of a channel of `age` days with `subs`, a top video of `views` and uploads of `median` views;
+        trail: (hours ago, subs, views)."""
+        snapshot = {"subs": subs, "age": age, "top_views": views, "top_published_at": published, "median_views": median}
         trail = [(self.T - timedelta(hours=h), s, v, self.TOP) for h, s, v in trail]
         return finder.heat_cells(snapshot, self.T, trail)
 
@@ -3875,16 +3876,16 @@ class HeatTest(RunCase):
         self.assertEqual(finder.HEAT_HEAD, HEAT_HEADER)
 
     def test_without_an_earlier_snapshot_only_the_reach_counts(self):
-        self.assertEqual(self.cells(), [1.0, None, 25.0, None])  # 50 000 views / 2000 subscribers = the norm
-        self.assertEqual(self.cells(views=None), [None, None, None, None])  # no top video known: nothing to say
-        self.assertEqual(self.cells([(10, 1900, 40000)]), [1.0, None, 25.0, None])  # 10 hours old: too fresh
+        self.assertEqual(self.cells(), [1.0, None, 25.0, None, None])  # 50 000 views / 2000 subscribers = the norm
+        self.assertEqual(self.cells(views=None), [None] * 5)  # no top video known: nothing to say
+        self.assertEqual(self.cells([(10, 1900, 40000)]), [1.0, None, 25.0, None, None])  # 10 hours old: too fresh
 
     def test_a_channel_as_fast_as_ever_has_a_razgon_of_one(self):
         # 50 subscribers a day for 40 days; 100 gained in the 2 days since the baseline: 1.0. The top video: 5000 views a day
-        self.assertEqual(self.cells([(48, 1900, 40000)]), [1.0, 1.0, 25.0, 5000.0])
+        self.assertEqual(self.cells([(48, 1900, 40000)]), [1.0, 1.0, 25.0, 5000.0, None])
 
     def test_a_faster_channel_has_a_razgon_above_one_and_heat_multiplies_it(self):
-        self.assertEqual(self.cells([(48, 1600, 40000)]), [3.0, 3.0, 25.0, 5000.0])  # (400 + 50) / (50 * (2 + 1))
+        self.assertEqual(self.cells([(48, 1600, 40000)]), [3.0, 3.0, 25.0, 5000.0, None])  # (400 + 50) / (50 * (2 + 1))
         self.assertEqual(self.cells([(48, 1600, 40000)], views=10 ** 7)[0], 12.0)  # reach 5000: capped at 4, times 3
 
     def test_a_short_span_is_pulled_to_one_and_lost_subscribers_do_not_count_below_zero(self):
@@ -3892,7 +3893,7 @@ class HeatTest(RunCase):
         self.assertEqual(self.cells([(24, 2100, 49000)])[1], 0.5)   # 100 lost count as none
 
     def test_a_cheap_top_video_pulls_heat_to_the_floor(self):
-        self.assertEqual(self.cells(views=10), [0.25, None, 0.005, None])  # old subscribers: reach 0.005
+        self.assertEqual(self.cells(views=10), [0.25, None, 0.005, None, None])  # old subscribers: reach 0.005
         self.assertEqual(self.cells([(48, 1600, 5)], views=10)[0], 0.75)   # 0.25 for the reach times 3 for the pace
 
     def test_the_baseline_is_the_oldest_snapshot_between_20_hours_and_7_days(self):
@@ -3901,6 +3902,12 @@ class HeatTest(RunCase):
         self.assertEqual(self.cells(trail)[1], 0.968)  # (200 + 50) / (50 * (4.1667 + 1))
         self.assertEqual(self.cells(trail)[3], 4800.0)  # 20 000 views in 4.1667 days
 
+    def test_stability_is_the_median_over_the_top_and_empty_without_a_median(self):
+        self.assertEqual(self.cells(median=10000)[4], 0.2)     # one hit carries the channel: 10 000 of 50 000
+        self.assertEqual(self.cells(median=50000)[4], 1.0)     # every upload pulls like the top one
+        self.assertEqual(self.cells(median=0)[4], 0.0)
+        self.assertEqual(self.cells(views=0, median=0)[4], None)  # no views at all: nothing to divide
+
     def test_a_new_top_video_has_no_pace(self):
         snapshot = {"subs": 2000, "age": 40, "top_views": 50000, "top_published_at": "2026-10-01T00:00:00Z"}
         trail = [(self.T - timedelta(hours=48), 1900, 40000, self.TOP)]
@@ -3908,7 +3915,7 @@ class HeatTest(RunCase):
 
     def test_the_constants_switch_the_trend_and_the_cap_off(self):
         with mock.patch.object(finder, "HEAT_DAYS", 0):
-            self.assertEqual(self.cells([(48, 1600, 40000)]), [1.0, None, 25.0, None])
+            self.assertEqual(self.cells([(48, 1600, 40000)]), [1.0, None, 25.0, None, None])
         with mock.patch.object(finder, "HEAT_CAP", 1.0):
             self.assertEqual(self.cells([(48, 1600, 40000)], views=10 ** 7)[0], 1.0)
 
@@ -3929,10 +3936,10 @@ class HeatTest(RunCase):
         self.assertEqual(row[:2], [50, None])  # 2000 / 40: the score is what it was
         lifetime = 2000 / 40
         momentum = (100 + lifetime) / (lifetime * (26 / 24 + 1))
-        self.assertEqual(row[2:URL], [float("%.3g" % momentum), float("%.3g" % momentum), 25.0, float("%.3g" % (10000 / (26 / 24)))])
+        self.assertEqual(row[2:URL], [float("%.3g" % momentum), float("%.3g" % momentum), 25.0, float("%.3g" % (10000 / (26 / 24))), None])  # no median stored
         self.assertEqual(book[finder.label(finder.stamp(NOW))][1][2:URL], row[2:URL])  # the run's own sheet agrees
         older = book[finder.label(finder.stamp(NOW - timedelta(hours=26)))][1]
-        self.assertEqual(older[2:URL], [0.842, None, 21.1, None])  # as of that run, nothing earlier: no trend, 40 000 / 1900 views a subscriber
+        self.assertEqual(older[2:URL], [0.842, None, 21.1, None, None])  # as of that run, nothing earlier: no trend, 40 000 / 1900 views a subscriber
 
 
 class StarTest(RunCase):
@@ -4216,7 +4223,7 @@ class PrepareTest(unittest.TestCase):
   first_video_at TEXT NOT NULL, top_views INTEGER, top_title TEXT, top_published_at TEXT,
   PRIMARY KEY (run_at, channel_id))"""
     ROW = "INSERT INTO snapshots VALUES ('2026-10-06T03:00:00+00:00', 'C_old', 'https://x', 5000, '2026-09-01T00:00:00+00:00', 7, 't', 'p')"
-    LATE = ["source", "white", "videos", "oldest_at"]  # the columns that came after the first layout, in this order
+    LATE = ["source", "white", "videos", "oldest_at", "median_views"]  # the columns that came after the first layout, in this order
 
     def columns(self, con):
         return [r[1] for r in con.execute("PRAGMA table_info(snapshots)")]
@@ -4224,7 +4231,7 @@ class PrepareTest(unittest.TestCase):
     def test_a_fresh_database_has_the_late_columns_at_the_end_of_snapshots(self):
         with closing(sqlite3.connect(":memory:")) as con:
             finder.prepare(con)
-            self.assertEqual(self.columns(con)[-4:], self.LATE)
+            self.assertEqual(self.columns(con)[-len(self.LATE):], self.LATE)
             self.assertEqual({r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")},
                              {"runs", "snapshots", "funnel", "video_views", "suggest_hits", "crawled"})
             self.assertEqual({r[1]: r[2] for r in con.execute("PRAGMA table_info(snapshots)")}["videos"], "INTEGER")
@@ -4249,7 +4256,7 @@ class PrepareTest(unittest.TestCase):
             con.execute(self.ROW)
             finder.prepare(con)
             finder.prepare(con)  # a second time finds nothing to add
-            self.assertEqual(self.columns(con)[-4:], self.LATE)
+            self.assertEqual(self.columns(con)[-len(self.LATE):], self.LATE)
             self.assertEqual(con.execute("SELECT channel_id, subs, top_views, source, white, videos, oldest_at FROM snapshots").fetchall(),
                              [("C_old", 5000, 7, None, None, None, None)])
             self.assertEqual({r[1]: r[2] for r in con.execute("PRAGMA table_info(snapshots)")}["videos"], "INTEGER")
@@ -4261,7 +4268,7 @@ class PrepareTest(unittest.TestCase):
             con.execute("ALTER TABLE snapshots ADD COLUMN white TEXT")
             con.execute(self.ROW.replace("'p')", "'p', 'поиск', 'США')"))
             finder.prepare(con)
-            self.assertEqual(self.columns(con)[-4:], self.LATE)
+            self.assertEqual(self.columns(con)[-len(self.LATE):], self.LATE)
             self.assertEqual(con.execute("SELECT source, white, videos, oldest_at FROM snapshots").fetchall(),
                              [("поиск", "США", None, None)])
 
@@ -4271,7 +4278,7 @@ class PrepareTest(unittest.TestCase):
                 con.execute(self.OLD_SNAPSHOTS)
                 con.execute("ALTER TABLE snapshots ADD COLUMN %s TEXT" % have)
                 finder.prepare(con)
-                self.assertEqual(sorted(self.columns(con)[-4:]), sorted(self.LATE))
+                self.assertEqual(sorted(self.columns(con)[-len(self.LATE):]), sorted(self.LATE))
                 self.assertEqual(self.columns(con).count(have), 1)
 
     def test_an_old_crawled_table_gets_the_parent_column_and_keeps_its_rows(self):
@@ -5098,9 +5105,9 @@ class SheetsPushTest(RunCase):
                          [(key, name, "replace", with_heat(ANOMALY_WIDTHS, HEAT_WIDTHS), with_heat(ANOMALY_HEADER)) for key, name in zip(TAB_KEYS, TAB_NAMES)])
         self.assertNotIn("Аномалии", [t["name"] for t in payload["sheets"]])  # the old single tab is gone
         young = with_heat([50, "*", '=HYPERLINK("%s")' % url("C_young"), 1800, 36, 1, 77, "v_young", "2026-09-25", "", "поиск", finder.label(finder.stamp(NOW))[:10]],
-                          [0.25, "", 0.0428, ""])  # a first sight has no trend; the reach 77 / 1800 is far below the norm
+                          [0.25, "", 0.0428, "", 1.0])  # a first sight has no trend; the reach 77 / 1800 is far below the norm
         new = with_heat([37.6, "*", '=HYPERLINK("https://www.youtube.com/@newlofi")', 2500, 47, 2, 900, 'Rain, "Lofi" & Chill',
-                         "2026-09-30", "", "поиск", finder.label(finder.stamp(NOW))[:10]], [0.25, "", 0.36, ""])
+                         "2026-09-30", "", "поиск", finder.label(finder.stamp(NOW))[:10]], [0.25, "", 0.36, "", 1.0])
         self.assertEqual([t["rows"][1:] for t in tabs], [[young, new], [young, new], [], []])  # both are young
 
     def test_older_runs_stay_in_the_workbook_only_and_the_tabs_show_the_newest(self):
```

### Step 12 — Table finds + column «Найден фразами»

`git apply docs/superpowers/plans/2026-10-10-optimize/12-G3.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 585 OK

```diff
diff --git a/finder.py b/finder.py
index 1ee1151..30f64a6 100644
--- a/finder.py
+++ b/finder.py
@@ -41,6 +41,10 @@ their long videos, in four tabs by age and by how many long videos they have.
   Охват / 25 times Разгон, each kept between 1/4 and 4 (an empty Разгон counts as 1.0): under 1 the subscribers were not
   earned by views, over 2 the algorithm carries the channel. "Стабильность": the median views of the channel's long
   music uploads over the top video's (read with it, no extra call): near 1 every upload pulls, near 0 one hit carries it.
+- Finds: the last column, "Найден фразами", names up to 3 phrases whose results held the channel (the table `finds`, one
+  row per run, channel and phrase), each with its videos a day when the size of its result set is known and
+  "архианомалия" when it was flagged: a small set holding a young channel is the live niche. A channel that only the
+  crawl found has none.
 - Tabs: "Аномалии 1" young channels with at most 30 long videos, "Аномалии 2" young ones with under 270, "Аномалии 3"
   old ones with at most 30, "Аномалии 4" old ones with under 270; so a young channel with 30 videos is on 1 and 2.
   Each tab shows the newest run's channels that fit it. A channel is old when it was created 90 or more days before
@@ -214,6 +218,7 @@ REVISIT_DAYS = 14  # a channel's featured links, and its playlists, are read aga
 CRAWL_ERRORS_IN_A_ROW = 5  # the crawl, and the check of the channels the search found, skip a channel that fails with an error, and stop after this many in a row
 FROM_SEARCH = "поиск"  # the source of a channel the search phrases found (the other source is a channel's url)
 MAX_RUN_SHEETS = 90
+FINDS_SHOWN = 3  # phrases named in the column "Найден фразами" of a channel; 0 leaves the cell empty
 STALE_HOURS = 30  # no successful run for longer than this is an error
 RUN_EVERY_HOURS = 20  # at most one complete run per this many hours: the daily scheduler retries must not all search
 TABLE = "аномалии.xlsx"
@@ -287,6 +292,8 @@ CREATE TABLE IF NOT EXISTS crawled (channel_id TEXT PRIMARY KEY, url TEXT NOT NU
   young INTEGER NOT NULL, links_at TEXT, playlists_at TEXT);
 CREATE TABLE IF NOT EXISTS video_views (run_at TEXT NOT NULL, video_id TEXT NOT NULL, age REAL NOT NULL, views INTEGER NOT NULL,
   full INTEGER NOT NULL, PRIMARY KEY (run_at, video_id));
+CREATE TABLE IF NOT EXISTS finds (run_at TEXT NOT NULL, channel_id TEXT NOT NULL, keyword TEXT NOT NULL,
+  PRIMARY KEY (run_at, channel_id, keyword));  -- the phrases whose results held an anomaly channel, per run
 """
 
 
@@ -1874,8 +1881,8 @@ HEAT_HEAD = ["Heat", "Разгон", "Охват", "Просмотры за су
 HEAT_WIDTHS = [8, 9, 9, 12, 12]
 ANOMALY_HEAD = ["Score", "*", *HEAT_HEAD, "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео",
                 "Просмотры топ-видео", "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через",
-                "Дата добавления"]
-ANOMALY_WIDTHS = [9, 3, *HEAT_WIDTHS, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14]
+                "Дата добавления", "Найден фразами"]
+ANOMALY_WIDTHS = [9, 3, *HEAT_WIDTHS, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14, 50]
 
 
 def heat_cells(s: dict, run_time: datetime, trail: list) -> list:
@@ -1912,7 +1919,34 @@ def anomaly_row(s: dict) -> list:
     star = "*" if s["top_views"] is not None and s["top_views"] < s["subs"] else ""
     return [round(s["score"], 1), star, *s["heat"], s["url"], s["subs"], s["age"], s["videos"], s["top_views"],
             s["top_title"], s["top_published_at"] and s["top_published_at"][:10], s["white"], s["source"] or FROM_SEARCH,
-            s["added"]]
+            s["added"], s["phrases"]]
+
+
+def finds_of(con: sqlite3.Connection) -> dict[str, list]:
+    """{channel id: [(run_at, phrase, flagged, videos a day)]}, oldest first: the phrases whose results held the channel
+    when it was an anomaly, with the visit's videos a day (None unless the size of its result set is known) and whether it
+    flagged an archanomaly. A channel that only the crawl found, or one stored before the table `finds`, has none."""
+    found = defaultdict(list)
+    for cid, run_at, keyword, core, arch, start, stop in con.execute(
+            "SELECT f.channel_id, f.run_at, f.keyword, u.core, u.arch, u.window_from, u.window_to FROM finds f "
+            "LEFT JOIN funnel u ON u.run_at = f.run_at AND u.keyword = f.keyword ORDER BY f.run_at"):
+        days = (datetime.fromisoformat(stop) - datetime.fromisoformat(start)).total_seconds() / 86400 if start and stop else 0
+        found[cid].append((run_at, keyword, bool(arch), core / days if core is not None and days > 0 else None))
+    return found
+
+
+def finds_cell(found: list, until: str) -> str:
+    """The cell "Найден фразами" of a run sheet (run_at = `until`): up to FINDS_SHOWN phrases of the visits up to that
+    run, the flagged archanomalies first, then the fewest videos a day; a later visit of a phrase replaces an earlier one,
+    so an old sheet does not change when a later run finds the channel again."""
+    latest = {keyword: (flagged, rate) for run_at, keyword, flagged, rate in found if run_at <= until}
+
+    def text(keyword, flagged, rate):
+        notes = ([] if rate is None else ["%g видео в сутки" % float("%.2g" % rate)]) + (["архианомалия"] if flagged else [])
+        return "%s (%s)" % (keyword, ", ".join(notes)) if notes else keyword
+
+    order = sorted(latest.items(), key=lambda kv: (not kv[1][0], kv[1][1] is None, kv[1][1] or 0, kv[0]))
+    return ", ".join(text(keyword, *seen) for keyword, seen in order[:FINDS_SHOWN])
 
 
 def write_table(folder: Path, push: bool = False, white_order=(), *, now: datetime | None = None,
@@ -1937,6 +1971,7 @@ def write_table(folder: Path, push: bool = False, white_order=(), *, now: dateti
         suggestion_sheet = suggest_sheet_of(con, now, phrases, blocked)
         added = {cid: label(first)[:10] for cid, first in con.execute(
             "SELECT channel_id, MIN(run_at) FROM snapshots GROUP BY channel_id")}
+        traced = finds_of(con)
         trail = defaultdict(list)  # every channel's snapshots of all runs, oldest first: the trend behind Heat
         for run_at, cid, subs, views, published in con.execute(
                 "SELECT run_at, channel_id, subs, top_views, top_published_at FROM snapshots ORDER BY run_at"):
@@ -1960,6 +1995,7 @@ def write_table(folder: Path, push: bool = False, white_order=(), *, now: dateti
                 s["score"] = score(s["subs"], s["age"], s["videos"])
                 s["tabs"] = tabs_of(created, s["videos"], run_time)
                 s["heat"] = heat_cells(s, run_time, trail[s["channel_id"]])
+                s["phrases"] = finds_cell(traced.get(s["channel_id"], []), run_at)
             snapshots.sort(key=lambda s: (priority.get(s["white"], len(priority)), -s["score"], -s["subs"]))
             if not runs:  # the newest run: its four tabs
                 tabs = [(tab_name, ANOMALY_WIDTHS,
@@ -2263,6 +2299,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
         funnel, view_rows, flagged = funnel_rows(now, found_by, windows, stage, videos, big_ids, anomaly_ids,
                                                   prior_ids, stopped, let_go, tables, prior)
         suggest_hits = suggest_rows(videos, anomaly_ids, stamp(now))
+        finds = [(stamp(now), cid, keyword) for cid in anomaly_ids for keyword in roots.get(cid, ())]
 
         with con:
             con.execute("INSERT INTO runs (run_at, complete) VALUES (?, ?)", (stamp(now), int(complete)))
@@ -2275,6 +2312,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
                             view_rows)
             con.executemany("INSERT INTO suggest_hits (run_at, term, channel_id, anomaly) VALUES (?, ?, ?, ?)",
                             suggest_hits)
+            con.executemany("INSERT INTO finds (run_at, channel_id, keyword) VALUES (?, ?, ?)", finds)
             con.execute("DELETE FROM suggest_hits WHERE run_at < ?",
                         (stamp(now - timedelta(days=SUGGEST_KEEP_DAYS)),))
         if PENDING_FILE:
diff --git a/test_finder.py b/test_finder.py
index e564b42..69859b9 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -34,8 +34,9 @@ PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10,
 SUGGEST_HEADER = ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных", "Пример канала"]
 SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45]
 ANOMALY_HEADER = ["Score", "*", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео", "Просмотры топ-видео",
-                  "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через", "Дата добавления"]
-ANOMALY_WIDTHS = [9, 3, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14]
+                  "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через", "Дата добавления",
+                  "Найден фразами"]
+ANOMALY_WIDTHS = [9, 3, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14, 50]
 RUN_HEADER = [*ANOMALY_HEADER, "Вкладки"]  # a run's own sheet in the workbook: all its rows, and the tabs each fits
 RUN_WIDTHS = [*ANOMALY_WIDTHS, 10]
 HEAT_HEADER = ["Heat", "Разгон", "Охват", "Просмотры за сутки", "Стабильность"]  # the five columns after "*"
@@ -1565,7 +1566,7 @@ class RunCase(unittest.TestCase):
         return read_xlsx(self.folder / finder.TABLE)
 
     def sheet(self, now):
-        return [core(padded(r, 13 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(now))]]
+        return [core(padded(r, 14 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(now))]]
 
     def store(self, *rows):
         """Snapshots of the run NOW written straight to the database. A row is (channel id, subscribers, age in days,
@@ -1584,7 +1585,7 @@ class RunCase(unittest.TestCase):
 
     def tab(self, number):
         """The rows of the workbook's anomaly tab `number` (1 to 4), the newest run's."""
-        return [core(padded(r, 11 + len(HEAT_HEADER))) for r in dict(self.book())[TAB_NAMES[number - 1]]]
+        return [core(padded(r, 12 + len(HEAT_HEADER))) for r in dict(self.book())[TAB_NAMES[number - 1]]]
 
     def phrases(self):
         return [padded(r, 11) for r in dict(self.book())["Фразы"]]
@@ -2156,7 +2157,7 @@ class RunTest(RunCase):
                     con.execute(row)
                 self.run_finder(["a"], NOW)
                 tables = {r["name"] for r in self.query("SELECT name FROM sqlite_master WHERE type = 'table'")}
-                self.assertEqual(tables, {"runs", "snapshots", "funnel", "video_views", "suggest_hits", "crawled"})
+                self.assertEqual(tables, {"runs", "snapshots", "funnel", "video_views", "suggest_hits", "crawled", "finds"})
                 self.assertEqual(set(self.snapshots()), {"C_new", "C_young"})  # the old row is gone, not migrated
 
     def test_a_blacklisted_keyword_is_never_searched(self):
@@ -2659,7 +2660,8 @@ class AddedDateWorkbookTest(unittest.TestCase):
             for tab_name in TAB_NAMES:
                 rows = book[tab_name]
                 self.assertEqual(rows[0], finder.ANOMALY_HEAD)
-                self.assertTrue(all(len(row) == len(finder.ANOMALY_HEAD) for row in rows))
+                # the empty last cell, «Найден фразами», is not written
+                self.assertTrue(all(len(finder.ANOMALY_HEAD) - 1 <= len(row) <= len(finder.ANOMALY_HEAD) for row in rows))
                 for row in map(core, rows[1:]):
                     expected_at = instants[0] if row[2] == url("C_repeat") else instants[-1]
                     self.assertEqual(row[11], finder.label(finder.stamp(expected_at))[:10], tab_name)
@@ -2718,9 +2720,11 @@ class WorkbookTest(RunCase):
     def test_a_run_sheet_has_the_exact_values_and_the_link_is_a_hyperlink(self):
         self.run_finder(["a"], NOW)
         # both have more subscribers than their top video has views: the star
-        young = [50, "*", url("C_young"), 1800, 36, 1, 77, "v_young", "2026-09-25", None, "поиск", finder.label(finder.stamp(NOW))[:10]]  # 1800 / 36 / sqrt(1)
+        young = [50, "*", url("C_young"), 1800, 36, 1, 77, "v_young", "2026-09-25", None, "поиск", finder.label(finder.stamp(NOW))[:10],
+                 "a (0.27 видео в сутки, архианомалия)"]  # 1800 / 36 / sqrt(1)
         new = [37.6, "*", "https://www.youtube.com/@newlofi", 2500, 47, 2, 900, 'Rain, "Lofi" & Chill', "2026-09-30",
-               None, "поиск", finder.label(finder.stamp(NOW))[:10]]  # 2500 / 47 / sqrt(2) = 37.61: the two long videos count
+               None, "поиск", finder.label(finder.stamp(NOW))[:10],
+               "a (0.27 видео в сутки, архианомалия)"]  # 2500 / 47 / sqrt(2) = 37.61: the two long videos count
         self.assertEqual(self.sheet(NOW), [RUN_HEADER, [*young, "1, 2"], [*new, "1, 2"]])
         for number, rows in ((1, [young, new]), (2, [young, new]), (3, []), (4, [])):  # both are young: tabs 1 and 2
             self.assertEqual(self.tab(number), [ANOMALY_HEADER, *rows], number)
@@ -2760,7 +2764,7 @@ class WorkbookTest(RunCase):
         fresh = [50, "*", url("C_Fresh"), 3000, 60, 1]  # 3000 subscribers / 60 days since it was created
         bought = [300, "*", url("C_Bought"), 9000, 30, 1]  # 9000 / 30 days since its first long video
         self.assertEqual([r[:6] for r in self.sheet(NOW)[1:]], [bought, fresh])
-        self.assertEqual([r[12] for r in self.sheet(NOW)[1:]], ["3, 4", "1, 2"])  # young and old never mix
+        self.assertEqual([r[13] for r in self.sheet(NOW)[1:]], ["3, 4", "1, 2"])  # young and old never mix
         self.assertEqual([[r[:6] for r in self.tab(n)[1:]] for n in (1, 2, 3, 4)], [[fresh], [fresh], [bought], [bought]])
 
     def test_a_channel_under_a_day_old_is_one_day_old_and_scores_its_subscribers(self):
@@ -3970,7 +3974,7 @@ class StarTest(RunCase):
             con.execute("UPDATE runs SET run_at = ?", (finder.stamp(NOW - timedelta(days=1)),))
         self.store(("C_new_run", 1000, 10, None, None, 1))
         finder.write_table(self.folder)
-        older = [core(padded(r, 13 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(NOW - timedelta(days=1)))]]
+        older = [core(padded(r, 14 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(NOW - timedelta(days=1)))]]
         self.assertEqual(older[0][:3], ["Score", "*", "Ссылка на канал"])
         self.assertEqual({r[2]: r[1] for r in older[1:]}, stars)
         widths = layout(self.folder / finder.TABLE)[1]
@@ -4092,7 +4096,7 @@ class TabSheetTest(RunCase):
         finder.write_table(self.folder)
         self.assertEqual([self.urls(n) for n in (1, 2, 3, 4)], [
             [url("y30")], [url(c) for c in ("y30", "y31", "y269")], [url("o30")], [url(c) for c in ("o30", "o31", "o269")]])
-        self.assertEqual({r[2]: r[12] for r in self.sheet(NOW)[1:]},  # the run's own sheet has them all, and says where
+        self.assertEqual({r[2]: r[13] for r in self.sheet(NOW)[1:]},  # the run's own sheet has them all, and says where
                          {url("y30"): "1, 2", url("y31"): "2", url("y269"): "2", url("y270"): None,
                           url("o30"): "3, 4", url("o31"): "4", url("o269"): "4", url("o270"): None})
 
@@ -4160,7 +4164,8 @@ class OldChannelTest(RunCase):
         row = self.snapshots()["C_O"]
         self.assertEqual((row["first_video_at"], row["videos"], row["oldest_at"], row["source"]),
                          (finder.stamp(datetime.fromisoformat(ago(400))), 2, finder.stamp(datetime.fromisoformat(ago(60))), "поиск"))
-        old = [47.1, "*", url("C_O"), 4000, 60, 2, 10, "w_O", "2026-10-06", None, "поиск", finder.label(finder.stamp(NOW))[:10]]  # 4000 / 60 days / sqrt(2); w_O leads
+        old = [47.1, "*", url("C_O"), 4000, 60, 2, 10, "w_O", "2026-10-06", None, "поиск", finder.label(finder.stamp(NOW))[:10],
+               "t (0.067 видео в сутки, архианомалия)"]  # 4000 / 60 days / sqrt(2); w_O leads
         self.assertEqual([self.tab(n)[1:] for n in (3, 4)], [[old], [old]])
         self.assertEqual([r[2] for r in self.tab(1)[1:]], [url("C_Y")])  # young and old never mix
         self.assertEqual(self.funnel()["t"]["anomalies"], 2)
@@ -4233,7 +4238,7 @@ class PrepareTest(unittest.TestCase):
             finder.prepare(con)
             self.assertEqual(self.columns(con)[-len(self.LATE):], self.LATE)
             self.assertEqual({r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")},
-                             {"runs", "snapshots", "funnel", "video_views", "suggest_hits", "crawled"})
+                             {"runs", "snapshots", "funnel", "video_views", "suggest_hits", "crawled", "finds"})
             self.assertEqual({r[1]: r[2] for r in con.execute("PRAGMA table_info(snapshots)")}["videos"], "INTEGER")
 
     def test_base_funnel_migrates_once_and_keeps_old_rows(self):
@@ -4304,7 +4309,7 @@ class PrepareTest(unittest.TestCase):
             book = dict(read_xlsx(folder / finder.TABLE))
             sheet = book[finder.label("2026-10-06T03:00:00+00:00")]
             # NULL source: the search; NULL videos: counted as 1, so the score stays subscribers per day; no tab fits
-            self.assertEqual(padded(core(padded(sheet[1], 13 + len(HEAT_HEADER))), 13), [142.9, "*", "https://x", 5000, 35, None, 7, "t", "p", None, "поиск", finder.label("2026-10-06T03:00:00+00:00")[:10], None])
+            self.assertEqual(padded(core(padded(sheet[1], 14 + len(HEAT_HEADER))), 14), [142.9, "*", "https://x", 5000, 35, None, 7, "t", "p", None, "поиск", finder.label("2026-10-06T03:00:00+00:00")[:10], None, None])
             self.assertEqual([len(book[name]) for name in TAB_NAMES], [1, 1, 1, 1])  # the four tabs hold only a header
 
 
@@ -5104,10 +5109,11 @@ class SheetsPushTest(RunCase):
         self.assertEqual([(t["key"], t["name"], t["mode"], t["widths"], t["rows"][0]) for t in tabs],
                          [(key, name, "replace", with_heat(ANOMALY_WIDTHS, HEAT_WIDTHS), with_heat(ANOMALY_HEADER)) for key, name in zip(TAB_KEYS, TAB_NAMES)])
         self.assertNotIn("Аномалии", [t["name"] for t in payload["sheets"]])  # the old single tab is gone
-        young = with_heat([50, "*", '=HYPERLINK("%s")' % url("C_young"), 1800, 36, 1, 77, "v_young", "2026-09-25", "", "поиск", finder.label(finder.stamp(NOW))[:10]],
-                          [0.25, "", 0.0428, "", 1.0])  # a first sight has no trend; the reach 77 / 1800 is far below the norm
+        young = with_heat([50, "*", '=HYPERLINK("%s")' % url("C_young"), 1800, 36, 1, 77, "v_young", "2026-09-25", "", "поиск", finder.label(finder.stamp(NOW))[:10],
+                          "a (0.27 видео в сутки, архианомалия)"], [0.25, "", 0.0428, "", 1.0])  # a first sight has no trend; the reach 77 / 1800 is far below the norm
         new = with_heat([37.6, "*", '=HYPERLINK("https://www.youtube.com/@newlofi")', 2500, 47, 2, 900, 'Rain, "Lofi" & Chill',
-                         "2026-09-30", "", "поиск", finder.label(finder.stamp(NOW))[:10]], [0.25, "", 0.36, "", 1.0])
+                         "2026-09-30", "", "поиск", finder.label(finder.stamp(NOW))[:10],
+                         "a (0.27 видео в сутки, архианомалия)"], [0.25, "", 0.36, "", 1.0])
         self.assertEqual([t["rows"][1:] for t in tabs], [[young, new], [young, new], [], []])  # both are young
 
     def test_older_runs_stay_in_the_workbook_only_and_the_tabs_show_the_newest(self):
@@ -6498,6 +6504,59 @@ def book_add_row(con, run_at, keyword, **cells):
                 (", ".join(row), ", ".join("?" for _ in row)), tuple(row.values()))
 
 
+class FindsTest(unittest.TestCase):
+    """finds_of / finds_cell: which phrases found an anomaly channel, for the column «Найден фразами»."""
+
+    def test_finds_of_takes_the_flag_and_the_videos_a_day_from_the_visit_of_the_phrase(self):
+        con = sqlite3.connect(":memory:")
+        self.addCleanup(con.close)
+        finder.prepare(con)
+        start = BOOK_NOW - timedelta(days=2)
+        book_add_row(con, BOOK_NOW, "banjo", window_from=start, window_to=BOOK_NOW, core=3, arch=1)
+        book_add_row(con, BOOK_NOW, "wide", window_from=start, window_to=BOOK_NOW, core=None)  # not read to the end
+        at = finder.stamp(BOOK_NOW)
+        con.executemany("INSERT INTO finds VALUES (?, ?, ?)", [(at, "C1", "banjo"), (at, "C1", "wide"), (at, "C1", "gone")])
+
+        self.assertEqual(finder.finds_of(con), {"C1": [(at, "banjo", True, 1.5), (at, "gone", False, None),
+                                                       (at, "wide", False, None)]})
+
+    def test_the_cell_names_the_flagged_phrases_first_then_the_smallest_sets_and_at_most_three(self):
+        found = [("1", "wide", False, None), ("1", "busy", False, 40.0), ("1", "quiet", False, 0.5),
+                 ("1", "tiny", False, 0.04), ("1", "banjo", True, 1.5)]
+        self.assertEqual(finder.finds_cell(found, "9"),
+                         "banjo (1.5 видео в сутки, архианомалия), tiny (0.04 видео в сутки), quiet (0.5 видео в сутки)")
+        self.assertEqual(finder.finds_cell(found[:1], "9"), "wide")  # nothing known about its set: just the phrase
+        self.assertEqual(finder.finds_cell([], "9"), "")
+        self.assertEqual(finder.finds_cell([("1", "crowd", False, 99.6), ("2", "mob", False, 120.0)], "9"),
+                         "crowd (100 видео в сутки), mob (120 видео в сутки)")  # never "1e+02"
+
+    def test_a_later_visit_replaces_an_earlier_one_and_a_run_sheet_sees_only_the_runs_up_to_it(self):
+        found = [("1", "banjo", False, 9.0), ("3", "banjo", True, 1.5), ("3", "fiddle", False, 2.0)]
+        self.assertEqual(finder.finds_cell(found, "2"), "banjo (9 видео в сутки)")
+        self.assertEqual(finder.finds_cell(found, "3"), "banjo (1.5 видео в сутки, архианомалия), fiddle (2 видео в сутки)")
+
+
+class FindsRunTest(RunCase):
+    def test_a_run_remembers_the_phrase_of_each_anomaly_and_shows_it_in_its_sheet_and_tabs(self):
+        self.run_finder(["a"], NOW)
+        self.assertEqual({(r["channel_id"], r["keyword"]) for r in self.query("SELECT * FROM finds")},
+                         {("C_new", "a"), ("C_young", "a")})
+        cell = "a (0.27 видео в сутки, архианомалия)"  # 8 videos in its 30-day probe, flagged: small, with a fresh anomaly
+        self.assertEqual({r[2]: r[12] for r in self.sheet(NOW)[1:]}, {url("C_young"): cell, "https://www.youtube.com/@newlofi": cell})
+        self.assertEqual([r[12] for r in self.tab(1)[1:]], [cell, cell])
+
+    def test_a_later_run_adds_its_phrase_to_the_channel_and_leaves_the_older_sheet_alone(self):
+        self.run_finder(["a"], NOW)
+        before = [r[12] for r in self.sheet(NOW)[1:]]
+        self.fake.search[("e", None)] = search_page(["v_new"])
+        self.run_finder(["e"], LATER)
+        self.assertEqual([r[12] for r in self.sheet(NOW)[1:]], before)
+        newest = {r[2]: r[12] for r in self.sheet(LATER)[1:]}
+        self.assertEqual(newest["https://www.youtube.com/@newlofi"],
+                         "a (0.27 видео в сутки, архианомалия), e (0.033 видео в сутки)")
+        self.assertEqual(newest[url("C_young")], "a (0.27 видео в сутки, архианомалия)")  # the later run did not find it
+
+
 class MigrationTest(unittest.TestCase):
     def test_old_rows_survive_idempotent_migration_with_empty_new_cells(self):
         con = sqlite3.connect(":memory:")
```

### Step 13 — Channel total views and top-video likes: two columns

`git apply docs/superpowers/plans/2026-10-10-optimize/13-G4.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 588 OK

```diff
diff --git a/finder.py b/finder.py
index 30f64a6..f40d6b9 100644
--- a/finder.py
+++ b/finder.py
@@ -41,10 +41,13 @@ their long videos, in four tabs by age and by how many long videos they have.
   Охват / 25 times Разгон, each kept between 1/4 and 4 (an empty Разгон counts as 1.0): under 1 the subscribers were not
   earned by views, over 2 the algorithm carries the channel. "Стабильность": the median views of the channel's long
   music uploads over the top video's (read with it, no extra call): near 1 every upload pulls, near 0 one hit carries it.
-- Finds: the last column, "Найден фразами", names up to 3 phrases whose results held the channel (the table `finds`, one
-  row per run, channel and phrase), each with its videos a day when the size of its result set is known and
-  "архианомалия" when it was flagged: a small set holding a young channel is the live niche. A channel that only the
-  crawl found has none.
+- Finds: the column "Найден фразами" (after "Дата добавления") names up to 3 phrases whose results held the channel
+  (the table `finds`, one row per run, channel and phrase), each with its videos a day when the size of its result set
+  is known and "архианомалия" when it was flagged: a small set holding a young channel is the live niche. A channel
+  that only the crawl found has none.
+- Views and likes: the last two columns. "Score по просмотрам" is the Score with the channel's total views in place of
+  its subscribers, and "Лайков на 1000 просмотров" is the likes of its top video per 1000 views: both come from fields
+  that channels.list and videos.list already return (no extra unit), stored in `snapshots`; older rows leave them empty.
 - Tabs: "Аномалии 1" young channels with at most 30 long videos, "Аномалии 2" young ones with under 270, "Аномалии 3"
   old ones with at most 30, "Аномалии 4" old ones with under 270; so a young channel with 30 videos is on 1 and 2.
   Each tab shows the newest run's channels that fit it. A channel is old when it was created 90 or more days before
@@ -272,6 +275,8 @@ CREATE TABLE IF NOT EXISTS snapshots (
   videos INTEGER,  -- its long videos (the "Videos" tab: no Shorts, no live streams); NULL in rows of before v4
   oldest_at TEXT,  -- the date of its first long video: an old channel's age; NULL in rows of before v4
   median_views INTEGER,  -- the median views of its long music uploads (top_video reads them all anyway); NULL in older rows
+  channel_views INTEGER,  -- the channel's total views (channels.list, Shorts included); NULL in older rows
+  top_likes INTEGER,  -- the likes of its top video (NULL: hidden, or an older row)
   PRIMARY KEY (run_at, channel_id)
 );
 CREATE TABLE IF NOT EXISTS funnel (
@@ -302,7 +307,7 @@ def prepare(con: sqlite3.Connection) -> None:
     con.executescript(SCHEMA)
     have = {r[1] for r in con.execute("PRAGMA table_info(snapshots)")}
     for column, kind in (("source", "TEXT"), ("white", "TEXT"), ("videos", "INTEGER"), ("oldest_at", "TEXT"),
-                         ("median_views", "INTEGER")):
+                         ("median_views", "INTEGER"), ("channel_views", "INTEGER"), ("top_likes", "INTEGER")):
         if column not in have:
             con.execute("ALTER TABLE snapshots ADD COLUMN %s %s" % (column, kind))
     have = {r[1] for r in con.execute("PRAGMA table_info(funnel)")}
@@ -327,6 +332,11 @@ def parse_duration(iso: str) -> int:
     return ((days * 24 + hours) * 60 + minutes) * 60 + seconds
 
 
+def count(value) -> int | None:
+    """A count of the API's statistics (a string of digits) as a number; None when it is missing or hidden."""
+    return int(value) if str(value).isdigit() else None
+
+
 def stamp(dt: datetime) -> str:
     return dt.isoformat(timespec="seconds")
 
@@ -1501,7 +1511,7 @@ def big_channels(channel_ids: list[str], ta: dict | None = None, white: list = (
                     topics = (ch.get("topicDetails") or {}).get("topicCategories")
                     about = snippet["title"] + " " + str(snippet.get("description") or "")
                     big.append({"channel_id": cid, "title": snippet["title"], "subs": subs,
-                                "video_count": video_count, "created": created,
+                                "video_count": video_count, "created": created, "views": count(stats.get("viewCount")),
                                 "uploads": ch["contentDetails"]["relatedPlaylists"]["uploads"],
                                 "url": "https://www.youtube.com/" + path,
                                 "white": white_rank(white, about, [snippet.get("defaultLanguage")],
@@ -1592,7 +1602,8 @@ def top_video(video_ids: list[str], ta: dict | None = None, white: list = ()) ->
             if duration >= MIN_DURATION and snippet.get("categoryId") == MUSIC_CATEGORY:
                 views_all.append(views)
                 if not best or views > best["views"]:
-                    best = {"title": title, "views": views, "published_at": published_at}
+                    best = {"title": title, "views": views, "published_at": published_at,
+                            "likes": count(v["statistics"].get("likeCount"))}
     return {**best, **({"median": statistics.median_low(views_all)} if views_all else {}), "white": rank}
 
 
@@ -1847,11 +1858,11 @@ def crawl(con: sqlite3.Connection, seeds: list[tuple], seen: set[str], blacklist
                         with con:
                             added = con.execute(
                                 "INSERT OR IGNORE INTO snapshots (run_at, channel_id, url, subs, first_video_at,"
-                                " top_views, top_title, top_published_at, source, white, videos, oldest_at, median_views)"
-                                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
+                                " top_views, top_title, top_published_at, source, white, videos, oldest_at, median_views,"
+                                " channel_views, top_likes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                 (run_at, ch["channel_id"], ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                  top["title"], top["published_at"], url, white_title(white, rank), result["videos"],
-                                 result["oldest"], top.get("median"))).rowcount
+                                 result["oldest"], top.get("median"), ch.get("views"), top.get("likes"))).rowcount
                         saved += added
                         found_by[heat] += added
                         hot.add(ch["channel_id"])
@@ -1881,8 +1892,8 @@ HEAT_HEAD = ["Heat", "Разгон", "Охват", "Просмотры за су
 HEAT_WIDTHS = [8, 9, 9, 12, 12]
 ANOMALY_HEAD = ["Score", "*", *HEAT_HEAD, "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео",
                 "Просмотры топ-видео", "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через",
-                "Дата добавления", "Найден фразами"]
-ANOMALY_WIDTHS = [9, 3, *HEAT_WIDTHS, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14, 50]
+                "Дата добавления", "Найден фразами", "Score по просмотрам", "Лайков на 1000 просмотров"]
+ANOMALY_WIDTHS = [9, 3, *HEAT_WIDTHS, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14, 50, 14, 14]
 
 
 def heat_cells(s: dict, run_time: datetime, trail: list) -> list:
@@ -1919,7 +1930,7 @@ def anomaly_row(s: dict) -> list:
     star = "*" if s["top_views"] is not None and s["top_views"] < s["subs"] else ""
     return [round(s["score"], 1), star, *s["heat"], s["url"], s["subs"], s["age"], s["videos"], s["top_views"],
             s["top_title"], s["top_published_at"] and s["top_published_at"][:10], s["white"], s["source"] or FROM_SEARCH,
-            s["added"], s["phrases"]]
+            s["added"], s["phrases"], *s["reach"]]
 
 
 def finds_of(con: sqlite3.Connection) -> dict[str, list]:
@@ -1996,6 +2007,8 @@ def write_table(folder: Path, push: bool = False, white_order=(), *, now: dateti
                 s["tabs"] = tabs_of(created, s["videos"], run_time)
                 s["heat"] = heat_cells(s, run_time, trail[s["channel_id"]])
                 s["phrases"] = finds_cell(traced.get(s["channel_id"], []), run_at)
+                s["reach"] = [None if s["channel_views"] is None else round(score(s["channel_views"], s["age"], s["videos"]), 1),
+                              round(1000 * s["top_likes"] / s["top_views"], 1) if s["top_likes"] is not None and s["top_views"] else None]
             snapshots.sort(key=lambda s: (priority.get(s["white"], len(priority)), -s["score"], -s["subs"]))
             if not runs:  # the newest run: its four tabs
                 tabs = [(tab_name, ANOMALY_WIDTHS,
@@ -2266,7 +2279,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
                 source = FROM_SEARCH if cid in found_channels else known.get(cid, FROM_SEARCH)
                 snapshots.append((stamp(now), cid, ch["url"], ch["subs"], stamp(ch["created"]), top["views"],
                                   top["title"], top["published_at"], source, white_title(white, result["white"]),
-                                  result["videos"], result["oldest"], top.get("median")))
+                                  result["videos"], result["oldest"], top.get("median"), ch.get("views"), top.get("likes")))
 
         for v in qualified.values():
             if v["channel_id"] in ta_channels:
@@ -2304,8 +2317,8 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
         with con:
             con.execute("INSERT INTO runs (run_at, complete) VALUES (?, ?)", (stamp(now), int(complete)))
             con.executemany("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views, top_title,"
-                            " top_published_at, source, white, videos, oldest_at, median_views)"
-                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", snapshots)
+                            " top_published_at, source, white, videos, oldest_at, median_views, channel_views, top_likes)"
+                            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", snapshots)
             con.executemany("INSERT INTO funnel (" + ", ".join(FUNNEL_COLUMNS) + ") VALUES (" +
                             ", ".join("?" for _ in FUNNEL_COLUMNS) + ")", funnel)
             con.executemany("INSERT OR REPLACE INTO video_views (run_at, video_id, age, views, full) VALUES (?, ?, ?, ?, ?)",
diff --git a/test_finder.py b/test_finder.py
index 69859b9..76f4f59 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -35,8 +35,8 @@ SUGGEST_HEADER = ["Подсказка", "Дата добавления", "Ано
 SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45]
 ANOMALY_HEADER = ["Score", "*", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео", "Просмотры топ-видео",
                   "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через", "Дата добавления",
-                  "Найден фразами"]
-ANOMALY_WIDTHS = [9, 3, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14, 50]
+                  "Найден фразами", "Score по просмотрам", "Лайков на 1000 просмотров"]
+ANOMALY_WIDTHS = [9, 3, 45, 13, 14, 12, 20, 60, 15, 16, 45, 14, 50, 14, 14]
 RUN_HEADER = [*ANOMALY_HEADER, "Вкладки"]  # a run's own sheet in the workbook: all its rows, and the tabs each fits
 RUN_WIDTHS = [*ANOMALY_WIDTHS, 10]
 HEAT_HEADER = ["Heat", "Разгон", "Охват", "Просмотры за сутки", "Стабильность"]  # the five columns after "*"
@@ -210,11 +210,13 @@ def search_page(ids, next_token=None):
 
 
 def video(vid, channel_id, duration, live="none", title=None, channel_title=None, views=0,
-          published="2026-10-06T12:00:00Z", tags=None, language=None, audio_language=None, category="10"):
-    """A videos.list item; `category` is its categoryId ("10" is music), left out when None."""
+          published="2026-10-06T12:00:00Z", tags=None, language=None, audio_language=None, category="10", likes=None):
+    """A videos.list item; `category` is its categoryId ("10" is music), left out when None; `likes` are left out when None."""
     item = {"id": vid, "contentDetails": {"duration": duration}, "statistics": {"viewCount": str(views)},
             "snippet": {"channelId": channel_id, "title": title or vid, "liveBroadcastContent": live,
                         "publishedAt": published}}
+    if likes is not None:
+        item["statistics"]["likeCount"] = str(likes)
     if category is not None:
         item["snippet"]["categoryId"] = category
     if channel_title:
@@ -229,10 +231,13 @@ def video(vid, channel_id, duration, live="none", title=None, channel_title=None
 
 
 def channel(cid, subs, uploads, video_count=10, hidden=False, title=None, custom_url=None, country=None,
-            language=None, created=None, description=None, topics=None):
+            language=None, created=None, description=None, topics=None, views=None):
     """A channels.list item; `created` is its creation date, 10 days before NOW unless given. `topics` are the
-    topicDetails.topicCategories (none by default: the key is absent, as for a channel YouTube has not classified)."""
+    topicDetails.topicCategories (none by default: the key is absent, as for a channel YouTube has not classified);
+    `views` is its total view count (absent by default)."""
     stats = {"hiddenSubscriberCount": hidden, "videoCount": str(video_count)}
+    if views is not None:
+        stats["viewCount"] = str(views)
     if not hidden:
         stats["subscriberCount"] = str(subs)
     item = {"id": cid, "snippet": {"title": title or cid, "publishedAt": created or ago(10)}, "statistics": stats,
@@ -848,7 +853,7 @@ class BigChannelsTest(unittest.TestCase):
         self.assertEqual(flagged, set())  # no list, nothing flagged
         self.assertEqual(big[0], {"channel_id": "C_1000", "title": "C_1000", "subs": 1000, "video_count": 10,
                                   "created": datetime.fromisoformat(ago(10)), "uploads": "UU2",
-                                  "url": "https://www.youtube.com/channel/C_1000", "white": 0, "music": True})
+                                  "url": "https://www.youtube.com/channel/C_1000", "white": 0, "music": True, "views": None})
 
     def test_the_link_is_the_handle_page_for_an_at_handle_else_the_channel_page(self):
         null_url = channel("C_null", 5000, "UU5")
@@ -945,6 +950,14 @@ class BigChannelsTest(unittest.TestCase):
                          [(logging.INFO, "Пропущено каналов без нужных полей: 2, первые 10: C_nosnippet,C_nulltitle")])
 
 
+class ChannelViewsTest(unittest.TestCase):
+    def test_the_total_views_of_a_channel_are_kept_and_a_missing_count_is_none(self):
+        items = [channel("C_a", 2000, "UU_a", views=123456), channel("C_b", 2000, "UU_b")]
+        with mock.patch.object(finder, "api", FakeAPI(channels={i["id"]: i for i in items})):
+            big, _ = finder.big_channels([i["id"] for i in items])
+        self.assertEqual({c["channel_id"]: c["views"] for c in big}, {"C_a": 123456, "C_b": None})
+
+
 class WhiteRankTest(unittest.TestCase):
     def test_the_rank_is_the_index_of_the_first_tag_that_matches_and_the_length_when_none_does(self):
         cases = [("Best of USA", 0), ("Deutsch lernen", 1), ("Musique douce", 2), ("Piano for sleep", 3),
@@ -1237,7 +1250,7 @@ class CheckChannelTest(unittest.TestCase):
         fake = self.world("x", page([ago(5), ago(200)], ids=["u1", "u2"]))  # a young channel may show old re-uploads
         result = self.check(fake, candidate("x", 10))
         self.assertEqual(result, {"videos": 2, "oldest": finder.stamp(datetime.fromisoformat(ago(200))), "white": 3,
-                                  "top": {"title": "Top", "views": 50, "published_at": "2026-10-06T12:00:00Z", "median": 10, "white": 3}})
+                                  "top": {"title": "Top", "views": 50, "published_at": "2026-10-06T12:00:00Z", "median": 10, "likes": None, "white": 3}})
         self.assertEqual(fake.playlists_requested(), ["UULF_x"])
         self.assertEqual(fake.ids_requested("videos"), ["u1", "u2"])
 
@@ -1303,6 +1316,12 @@ class CheckChannelTest(unittest.TestCase):
             self.check(no_videos, candidate("x", 10))
 
 
+class CountTest(unittest.TestCase):
+    def test_a_statistics_count_is_a_string_of_digits_and_anything_else_is_nothing(self):
+        self.assertEqual([finder.count(v) for v in ("123", 45, "0", "", None, "abc", "-3", "1.5")],
+                         [123, 45, 0, None, None, None, None, None])
+
+
 class ScoreTest(unittest.TestCase):
     def test_subscribers_per_day_per_square_root_of_the_long_videos(self):
         self.assertAlmostEqual(finder.score(5000, 40, 10), 39.528, places=3)
@@ -1352,7 +1371,7 @@ class TopVideoTest(unittest.TestCase):
     def test_the_most_viewed_video_of_20_minutes_or_more_wins(self):
         items = [video("v_short", "C", "PT3M", views=10 ** 6), video("v_long", "C", "PT30M", views=500, title="Long"),
                  video("v_mid", "C", "PT25M", views=900, title="Mid", published="2026-09-30T08:00:00Z")]
-        self.assertEqual(top(items), {"title": "Mid", "views": 900, "published_at": "2026-09-30T08:00:00Z", "median": 500, "white": 0})
+        self.assertEqual(top(items), {"title": "Mid", "views": 900, "published_at": "2026-09-30T08:00:00Z", "median": 500, "likes": None, "white": 0})
 
     def test_the_20_minute_floor_is_inclusive_and_a_tie_goes_to_the_first(self):
         self.assertEqual(top([video("v_1199", "C", "PT19M59S", views=5)]), {"white": 0})
@@ -1425,6 +1444,14 @@ class TopVideoTest(unittest.TestCase):
             finder.top_video(["v1"])
 
 
+class TopLikesTest(unittest.TestCase):
+    def test_the_likes_are_those_of_the_top_video_and_hidden_likes_are_none(self):
+        items = [video("a", "C", "PT2H", views=100, likes=7), video("b", "C", "PT2H", views=900, likes=45),
+                 video("c", "C", "PT2H", views=500)]
+        self.assertEqual(top(items)["likes"], 45)
+        self.assertIsNone(top(items[2:])["likes"])
+
+
 class AgeAndLabelTest(unittest.TestCase):
     def test_age_is_whole_days_and_at_least_one(self):
         first = datetime(2026, 8, 20, 10, 0, tzinfo=timezone.utc)
@@ -1518,7 +1545,7 @@ class RunCase(unittest.TestCase):
                 ("b", None): ("error", 403, "quotaExceeded"),
             },
             videos={
-                "v_new": video("v_new", "C_new", "PT2H", title='Rain, "Lofi" & Chill', views=900,
+                "v_new": video("v_new", "C_new", "PT2H", title='Rain, "Lofi" & Chill', views=900, likes=45,
                                published="2026-09-30T00:00:00Z"),
                 "u_new_a": video("u_new_a", "C_new", "PT3M", views=10 ** 6, published="2026-08-20T10:00:00Z"),
                 "v_short": video("v_short", "C_short", "PT15M", published="2026-09-30T00:00:00Z"),
@@ -1531,7 +1558,7 @@ class RunCase(unittest.TestCase):
             },
             channels={
                 "C_new": channel("C_new", 2500, "UU_new", video_count=12, title="New Lofi Channel",
-                                 custom_url="@newlofi", created="2026-08-20T10:00:00Z"),
+                                 custom_url="@newlofi", created="2026-08-20T10:00:00Z", views=123456),
                 "C_old": channel("C_old", 50000, "UU_old", created="2025-01-01T00:00:00Z"),
                 "C_small": channel("C_small", 500, "UU_small"),
                 "C_hidden": channel("C_hidden", None, "UU_hidden", hidden=True, title="Hidden Subs Channel"),
@@ -1566,7 +1593,7 @@ class RunCase(unittest.TestCase):
         return read_xlsx(self.folder / finder.TABLE)
 
     def sheet(self, now):
-        return [core(padded(r, 14 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(now))]]
+        return [core(padded(r, 16 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(now))]]
 
     def store(self, *rows):
         """Snapshots of the run NOW written straight to the database. A row is (channel id, subscribers, age in days,
@@ -2087,12 +2114,14 @@ class RunTest(RunCase):
             "run_at": run_at, "channel_id": "C_new", "url": "https://www.youtube.com/@newlofi", "subs": 2500,
             "first_video_at": "2026-08-20T10:00:00+00:00", "top_views": 900, "top_title": 'Rain, "Lofi" & Chill',
             "top_published_at": "2026-09-30T00:00:00Z", "source": "поиск", "white": None,  # the 3-minute upload never
-            "videos": 2, "oldest_at": "2026-08-20T10:00:00+00:00", "median_views": 900})  # becomes the top, but is counted
+            "videos": 2, "oldest_at": "2026-08-20T10:00:00+00:00", "median_views": 900,  # becomes the top, but is counted
+            "channel_views": 123456, "top_likes": 45})
         self.assertEqual(snaps["C_young"], {
             "run_at": run_at, "channel_id": "C_young", "url": url("C_young"), "subs": 1800,
             "first_video_at": "2026-09-01T00:00:00+00:00", "top_views": 77, "top_title": "v_young",
             "top_published_at": "2026-09-25T00:00:00Z", "source": "поиск", "white": None,
-            "videos": 1, "oldest_at": "2026-09-25T00:00:00+00:00", "median_views": 77})
+            "videos": 1, "oldest_at": "2026-09-25T00:00:00+00:00", "median_views": 77,
+            "channel_views": None, "top_likes": None})
         # "b" failed before it found anything, so only "a" has a funnel row
         self.assertEqual(self.query("SELECT run_at, keyword, found, blacklisted, ta, live_or_bad, too_short, qualified, channels, anomalies, cut FROM funnel"), [{
             "run_at": run_at, "keyword": "a", "found": 8, "blacklisted": 0, "ta": 0, "live_or_bad": 1,
@@ -2660,8 +2689,8 @@ class AddedDateWorkbookTest(unittest.TestCase):
             for tab_name in TAB_NAMES:
                 rows = book[tab_name]
                 self.assertEqual(rows[0], finder.ANOMALY_HEAD)
-                # the empty last cell, «Найден фразами», is not written
-                self.assertTrue(all(len(finder.ANOMALY_HEAD) - 1 <= len(row) <= len(finder.ANOMALY_HEAD) for row in rows))
+                # the empty last cells («Найден фразами», the two of views and likes) are not written
+                self.assertTrue(all(len(finder.ANOMALY_HEAD) - 3 <= len(row) <= len(finder.ANOMALY_HEAD) for row in rows))
                 for row in map(core, rows[1:]):
                     expected_at = instants[0] if row[2] == url("C_repeat") else instants[-1]
                     self.assertEqual(row[11], finder.label(finder.stamp(expected_at))[:10], tab_name)
@@ -2721,13 +2750,14 @@ class WorkbookTest(RunCase):
         self.run_finder(["a"], NOW)
         # both have more subscribers than their top video has views: the star
         young = [50, "*", url("C_young"), 1800, 36, 1, 77, "v_young", "2026-09-25", None, "поиск", finder.label(finder.stamp(NOW))[:10],
-                 "a (0.27 видео в сутки, архианомалия)"]  # 1800 / 36 / sqrt(1)
+                 "a (0.27 видео в сутки, архианомалия)", None, None]  # 1800 / 36 / sqrt(1)
         new = [37.6, "*", "https://www.youtube.com/@newlofi", 2500, 47, 2, 900, 'Rain, "Lofi" & Chill', "2026-09-30",
                None, "поиск", finder.label(finder.stamp(NOW))[:10],
-               "a (0.27 видео в сутки, архианомалия)"]  # 2500 / 47 / sqrt(2) = 37.61: the two long videos count
+               "a (0.27 видео в сутки, архианомалия)", 1857.4, 50]  # 2500 / 47 / sqrt(2) = 37.61: the two long videos count;
+        # 123456 views / 47 / sqrt(2) = 1857.4; 45 likes on 900 views = 50 in a thousand
         self.assertEqual(self.sheet(NOW), [RUN_HEADER, [*young, "1, 2"], [*new, "1, 2"]])
         for number, rows in ((1, [young, new]), (2, [young, new]), (3, []), (4, [])):  # both are young: tabs 1 and 2
-            self.assertEqual(self.tab(number), [ANOMALY_HEADER, *rows], number)
+            self.assertEqual([padded(r, 15) for r in self.tab(number)], [ANOMALY_HEADER, *rows], number)
         with zipfile.ZipFile(self.folder / finder.TABLE) as z:
             sheet = ET.fromstring(z.read("xl/worksheets/sheet7.xml"))  # the phrases, suggestions, four tabs, then the run
         link = sheet.find(".//m:c[@r='%s3']" % chr(65 + URL), NS)  # the url comes after the columns of Heat
@@ -2764,7 +2794,7 @@ class WorkbookTest(RunCase):
         fresh = [50, "*", url("C_Fresh"), 3000, 60, 1]  # 3000 subscribers / 60 days since it was created
         bought = [300, "*", url("C_Bought"), 9000, 30, 1]  # 9000 / 30 days since its first long video
         self.assertEqual([r[:6] for r in self.sheet(NOW)[1:]], [bought, fresh])
-        self.assertEqual([r[13] for r in self.sheet(NOW)[1:]], ["3, 4", "1, 2"])  # young and old never mix
+        self.assertEqual([r[15] for r in self.sheet(NOW)[1:]], ["3, 4", "1, 2"])  # young and old never mix
         self.assertEqual([[r[:6] for r in self.tab(n)[1:]] for n in (1, 2, 3, 4)], [[fresh], [fresh], [bought], [bought]])
 
     def test_a_channel_under_a_day_old_is_one_day_old_and_scores_its_subscribers(self):
@@ -3149,6 +3179,8 @@ class CrawlTest(RunCase):
 
     def test_a_young_music_channel_featured_by_a_found_channel_is_saved_with_its_parent_as_the_source(self):
         self.add("kid", subs=3000, age=30, views=800)
+        self.fake.channels["C_kid"]["statistics"]["viewCount"] = "9000"
+        self.fake.videos["u_kid"]["statistics"]["likeCount"] = "12"
         self.feature("seed", "kid")
         stats = self.run_finder()
         self.assertEqual((stats["anomalies"], stats["crawled"], stats["table"]), (1, 1, True))
@@ -3158,7 +3190,8 @@ class CrawlTest(RunCase):
             "run_at": finder.stamp(NOW), "channel_id": "C_kid", "url": url("C_kid"), "subs": 3000,
             "first_video_at": finder.stamp(datetime.fromisoformat(ago(30))), "top_views": 800, "top_title": "song kid",
             "top_published_at": "2026-10-06T12:00:00Z", "source": url("C_seed"), "white": None, "videos": 1,
-            "oldest_at": finder.stamp(datetime.fromisoformat(ago(30))), "median_views": 800})
+            "oldest_at": finder.stamp(datetime.fromisoformat(ago(30))), "median_views": 800,
+            "channel_views": 9000, "top_likes": 12})
         self.assertEqual(snaps["C_seed"]["source"], "поиск")
         self.assertEqual(self.crawl_logs(), [CRAWL_DONE % (2, 1, 0, QUEUE_EMPTY)])  # the seed and the kid were opened
         self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])
@@ -3974,7 +4007,7 @@ class StarTest(RunCase):
             con.execute("UPDATE runs SET run_at = ?", (finder.stamp(NOW - timedelta(days=1)),))
         self.store(("C_new_run", 1000, 10, None, None, 1))
         finder.write_table(self.folder)
-        older = [core(padded(r, 14 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(NOW - timedelta(days=1)))]]
+        older = [core(padded(r, 16 + len(HEAT_HEADER))) for r in dict(self.book())[finder.label(finder.stamp(NOW - timedelta(days=1)))]]
         self.assertEqual(older[0][:3], ["Score", "*", "Ссылка на канал"])
         self.assertEqual({r[2]: r[1] for r in older[1:]}, stars)
         widths = layout(self.folder / finder.TABLE)[1]
@@ -4096,7 +4129,7 @@ class TabSheetTest(RunCase):
         finder.write_table(self.folder)
         self.assertEqual([self.urls(n) for n in (1, 2, 3, 4)], [
             [url("y30")], [url(c) for c in ("y30", "y31", "y269")], [url("o30")], [url(c) for c in ("o30", "o31", "o269")]])
-        self.assertEqual({r[2]: r[13] for r in self.sheet(NOW)[1:]},  # the run's own sheet has them all, and says where
+        self.assertEqual({r[2]: r[15] for r in self.sheet(NOW)[1:]},  # the run's own sheet has them all, and says where
                          {url("y30"): "1, 2", url("y31"): "2", url("y269"): "2", url("y270"): None,
                           url("o30"): "3, 4", url("o31"): "4", url("o269"): "4", url("o270"): None})
 
@@ -4228,7 +4261,7 @@ class PrepareTest(unittest.TestCase):
   first_video_at TEXT NOT NULL, top_views INTEGER, top_title TEXT, top_published_at TEXT,
   PRIMARY KEY (run_at, channel_id))"""
     ROW = "INSERT INTO snapshots VALUES ('2026-10-06T03:00:00+00:00', 'C_old', 'https://x', 5000, '2026-09-01T00:00:00+00:00', 7, 't', 'p')"
-    LATE = ["source", "white", "videos", "oldest_at", "median_views"]  # the columns that came after the first layout, in this order
+    LATE = ["source", "white", "videos", "oldest_at", "median_views", "channel_views", "top_likes"]  # the columns that came after the first layout, in this order
 
     def columns(self, con):
         return [r[1] for r in con.execute("PRAGMA table_info(snapshots)")]
@@ -4309,7 +4342,7 @@ class PrepareTest(unittest.TestCase):
             book = dict(read_xlsx(folder / finder.TABLE))
             sheet = book[finder.label("2026-10-06T03:00:00+00:00")]
             # NULL source: the search; NULL videos: counted as 1, so the score stays subscribers per day; no tab fits
-            self.assertEqual(padded(core(padded(sheet[1], 14 + len(HEAT_HEADER))), 14), [142.9, "*", "https://x", 5000, 35, None, 7, "t", "p", None, "поиск", finder.label("2026-10-06T03:00:00+00:00")[:10], None, None])
+            self.assertEqual(padded(core(padded(sheet[1], 16 + len(HEAT_HEADER))), 16), [142.9, "*", "https://x", 5000, 35, None, 7, "t", "p", None, "поиск", finder.label("2026-10-06T03:00:00+00:00")[:10], None, None, None, None])
             self.assertEqual([len(book[name]) for name in TAB_NAMES], [1, 1, 1, 1])  # the four tabs hold only a header
 
 
@@ -5110,10 +5143,10 @@ class SheetsPushTest(RunCase):
                          [(key, name, "replace", with_heat(ANOMALY_WIDTHS, HEAT_WIDTHS), with_heat(ANOMALY_HEADER)) for key, name in zip(TAB_KEYS, TAB_NAMES)])
         self.assertNotIn("Аномалии", [t["name"] for t in payload["sheets"]])  # the old single tab is gone
         young = with_heat([50, "*", '=HYPERLINK("%s")' % url("C_young"), 1800, 36, 1, 77, "v_young", "2026-09-25", "", "поиск", finder.label(finder.stamp(NOW))[:10],
-                          "a (0.27 видео в сутки, архианомалия)"], [0.25, "", 0.0428, "", 1.0])  # a first sight has no trend; the reach 77 / 1800 is far below the norm
+                          "a (0.27 видео в сутки, архианомалия)", "", ""], [0.25, "", 0.0428, "", 1.0])  # a first sight has no trend; the reach 77 / 1800 is far below the norm
         new = with_heat([37.6, "*", '=HYPERLINK("https://www.youtube.com/@newlofi")', 2500, 47, 2, 900, 'Rain, "Lofi" & Chill',
                          "2026-09-30", "", "поиск", finder.label(finder.stamp(NOW))[:10],
-                         "a (0.27 видео в сутки, архианомалия)"], [0.25, "", 0.36, "", 1.0])
+                         "a (0.27 видео в сутки, архианомалия)", 1857.4, 50.0], [0.25, "", 0.36, "", 1.0])
         self.assertEqual([t["rows"][1:] for t in tabs], [[young, new], [young, new], [], []])  # both are young
 
     def test_older_runs_stay_in_the_workbook_only_and_the_tabs_show_the_newest(self):
```

### Step 14 — «Итоги 11»: does high Охват predict growth

`git apply docs/superpowers/plans/2026-10-10-optimize/14-P5.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 590 OK

```diff
diff --git a/finder.py b/finder.py
index f40d6b9..fa6311e 100644
--- a/finder.py
+++ b/finder.py
@@ -105,7 +105,7 @@ their long videos, in four tabs by age and by how many long videos they have.
   a search phrase automatically. Each run logs its top five suggestions (or "нет") and the share of qualified videos
   carrying at least one usable tag.
 - Scorecard: `finder.log` includes the numbered "Итоги" lines for recent search results, topic coverage, small sets,
-  key_score cohorts, and channel growth/crawl counts.
+  key_score cohorts, channel growth/crawl counts, and (Итоги 11) the growth of channels with a high and a low reach.
 - Window diagnostic: `check_windows.py` compares one multi-day search with separate daily searches; it prints a plan
   without API calls unless `--yes` is supplied.
 - Search pages are kept: after every phrase the pages read so far go to `pending_search.json`. A run that dies before
@@ -1268,8 +1268,32 @@ def scorecard(con):
         lines.append("Итоги 9. Выдачи, не прочитанные до конца, за 28 суток (%d окон): первая страница: видео %d, новых аномалий %d (%.1f на 1000); "
                      "вторая и дальше: видео %d, новых аномалий %d (%.1f на 1000)" % (
                          len(deep), head, head_new, 1000 * head_new / max(1, head), tail, tail_new, 1000 * tail_new / max(1, tail)))
+    reach = reach_counts(con, now)
+    if reach:
+        lines.append("Итоги 11. Каналы-находки, впервые увиденные 14-28 суток назад, по охвату топ-видео при первой встрече: "
+                     "от %g просмотров на подписчика %d, у %d подписчиков стало больше на 30%% и более; меньше %d, у %d "
+                     "(пока в группе меньше 30 каналов, вывода нет)" % (REACH_NORM, *reach))
     return lines
 
+def reach_counts(con, now):
+    """(channels with a reach of REACH_NORM or more, how many of them grew, the other channels, how many of them grew), or
+    None: the channels first seen 14 to 28 days ago and seen again, split by the views of the top video per subscriber
+    at the first sight, "grew" meaning 30 % more subscribers in the newest snapshot (as Итоги 7 count it). It tests
+    whether the column «Охват», and so Heat, picks the channels that really go on growing."""
+    first = {}
+    for run_at, channel_id, subs, views in con.execute(
+            "SELECT run_at, channel_id, subs, top_views FROM snapshots ORDER BY run_at"):
+        if channel_id in first:
+            first[channel_id][3:] = [run_at, subs]
+        else:
+            first[channel_id] = [run_at, subs, views / subs if views is not None and subs else None, run_at, subs]
+    day = lambda n: (now - timedelta(days=n)).isoformat(timespec="seconds")
+    mine = [v for v in first.values() if day(28) <= v[0] <= day(14) and v[3] > v[0] and v[2] is not None]
+    hot = [v for v in mine if v[2] >= REACH_NORM]
+    rest = [v for v in mine if v[2] < REACH_NORM]
+    grown = lambda part: sum(1 for v in part if v[4] >= 1.3 * v[1])
+    return (len(hot), grown(hot), len(rest), grown(rest)) if mine else None
+
 def channel_lines(con, now):
     """(grown, crawl) for Итоги 7 and 8, each None when there is nothing to say.
     grown: (channels first seen 14 to 28 days ago and seen again, how many have 30 % more subscribers in their newest snapshot,
diff --git a/test_finder.py b/test_finder.py
index 76f4f59..c2d7907 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -6869,6 +6869,30 @@ class BookTest(unittest.TestCase):
         self.assertIn("Итоги 7. Каналы-находки, впервые увиденные 14-28 суток назад: 3; у 2 подписчиков стало больше на 30% и более; без «*» при первой встрече 2", lines)
         self.assertIn("Итоги 8. Каналы-находки за 28 суток, впервые увиденные: поиском 3, обходом 2 (доля обхода 40%)", lines)
 
+    def test_reach_counts_split_the_channels_by_the_reach_at_the_first_sight_and_count_who_grew(self):
+        for channel, age, first_subs, views, latest_subs in [   # the reach is the views of the top video per subscriber
+            ("hot_grown", 20, 1000, 30000, 1500), ("hot_flat", 20, 1000, 25000, 1100),
+            ("cold_grown", 20, 1000, 24000, 1300), ("cold_flat", 20, 1000, 100, 1000),
+            ("unknown_top", 20, 1000, None, 2000), ("not_revisited", 20, 1000, 90000, None),
+            ("too_old", 29, 1000, 90000, 2000), ("too_young", 13, 1000, 90000, 2000),
+        ]:
+            first = finder.stamp(BOOK_NOW - timedelta(days=age))
+            self.con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views) VALUES (?, ?, ?, ?, ?, ?)",
+                             (first, channel, "https://example.test/" + channel, first_subs, first, views))
+            if latest_subs is not None:
+                self.con.execute("INSERT INTO snapshots (run_at, channel_id, url, subs, first_video_at, top_views) VALUES (?, ?, ?, ?, ?, ?)",
+                                 (finder.stamp(BOOK_NOW), channel, "https://example.test/" + channel, latest_subs, first, 1))
+        self.assertEqual(M.reach_counts(self.con, BOOK_NOW), (2, 1, 2, 1))  # 25 or more per subscriber is hot; 1300 of 1000 grew
+        book_add_row(self.con, BOOK_NOW, "current", window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW)
+        line = next(s for s in M.scorecard(self.con) if s.startswith("Итоги 11."))
+        self.assertIn("от 25 просмотров на подписчика 2, у 1 подписчиков стало больше на 30% и более; меньше 2, у 1", line)
+        with patch.object(M, "REACH_NORM", 10 ** 9):  # nothing is hot: the other group alone is still shown
+            self.assertEqual(M.reach_counts(self.con, BOOK_NOW), (0, 0, 4, 2))
+
+    def test_reach_counts_are_none_without_a_channel_seen_again(self):
+        self.assertIsNone(M.reach_counts(self.con, BOOK_NOW))
+        self.assertFalse(any(s.startswith("Итоги 11.") for s in M.scorecard(self.con)))
+
 def database():
     con = sqlite3.connect(":memory:")
     con.execute(M.SUGGEST_SQL)
```

### Step 15 — «Фразы» +4 yield columns, «Урожай ×»

`git apply docs/superpowers/plans/2026-10-10-optimize/15-P3.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 593 OK

```diff
diff --git a/finder.py b/finder.py
index fa6311e..c6044eb 100644
--- a/finder.py
+++ b/finder.py
@@ -94,12 +94,14 @@ their long videos, in four tabs by age and by how many long videos they have.
   finds each tab by a permanent key sent with it, so the tabs may be renamed. A tag such as "Индия" is a human word;
   what it stands for (countries, languages, words; format in the file) is in `tags_ta.txt` and `tags_white.txt` and is
   unrolled behind the scenes into rules. The order of the white column is the priority.
-- Outputs: `аномалии.xlsx` (27-column sheet "Фразы" with each phrase's first-seen date, cumulative searches and
-  videos, average and normalized views, key_score, its window and per-run search/new-anomaly/crawl figures, and
-  growth; the four tabs of the newest run, then one sheet per run, newest first, with every channel's subscribers,
-  age, long videos, score, most viewed 20+ minute music video as of that run, white-list tag, source, first-added
-  date, and tabs), `finder.db` (snapshots, phrase visits, view metrics, and 30 days of suggestion hits), `finder.log` (with the API calls each run spent),
-  `last_ok.txt` (the last successful run, for the 30-hour alarm).
+- Outputs: `аномалии.xlsx` (31-column sheet "Фразы" with each phrase's first-seen date, cumulative searches and
+  videos, average and normalized views, key_score, its window and per-run search/new-anomaly/crawl figures, growth,
+  and its yield: new anomalies per 100 searches and per 1000 videos, "Урожай ×" (that per search over the whole
+  list's, smoothed with 5 pseudo-searches; 1.0 = an average phrase) and the channels per 100 videos of the visit;
+  the four tabs of the newest run, then one sheet per run, newest first, with every channel's subscribers, age, long
+  videos, score, most viewed 20+ minute music video as of that run, white-list tag, source, first-added date, and
+  tabs), `finder.db` (snapshots, phrase visits, view metrics, and 30 days of suggestion hits), `finder.log` (with the
+  API calls each run spent), `last_ok.txt` (the last successful run, for the 30-hour alarm).
 - Suggestions: "Подсказки" ranks tag phrases shared by at least two anomaly channels over the last 14 days, with the
   total matching channels, anomaly share, first-seen date retained for 30 days, and one example URL. It never adds
   a search phrase automatically. Each run logs its top five suggestions (or "нет") and the share of qualified videos
@@ -194,8 +196,11 @@ PHRASE_HEAD = ["Дата поиска", "Фраза", "Дата добавлен
                "Просмотры к норме", "key_score", "Найдено видео", "Чёрный список ключевиков", "Чёрный список ЦА",
                "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий", "Прервано",
                "Поисков в запуске", "Окно с", "Окно по", "Выдача целиком", "Видео в сутки", "Новых аномалий",
-               "Через обход", "Архианомалия", "Рост числа новых видео"]
-PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10, 10, 10, 12, 16, 16, 12, 11, 11, 10, 14, 15]
+               "Через обход", "Архианомалия", "Рост числа новых видео",
+               "Новых на 100 поисков", "Новых на 1000 видео", "Урожай ×", "Каналов на 100 видео"]
+PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10, 10, 10, 12, 16, 16, 12, 11, 11, 10, 14, 15,
+                 13, 13, 10, 13]
+YIELD_PRIOR_SEARCHES = 5   # "Урожай ×": every phrase starts with this many pseudo-searches at the average yield of the whole list (0: the raw yield)
 ACTIVE_DAYS = 30           # the typical figures count the phrases visited in the last 30 days
 NARROW_PER_DAY = 10        # the scorecard calls a phrase narrow at this many videos a day or fewer
 SUGGEST_TOP = 20
@@ -1079,7 +1084,7 @@ def funnel_rows(now, found_by, windows, stage, videos, big_ids, anomaly_ids, kno
 
 def fresh_totals():
     return {"run_at": "", "searches": 0, "found": 0, "views_n": 0, "views_sum": 0, "ratio_n": 0, "ratio_sum": 0.0,
-            "ex_found": 0, "ex_days": 0.0, "best": 0.0}
+            "ex_found": 0, "ex_days": 0.0, "best": 0.0, "new": 0.0}
 
 def phrase_rows(con, until=None):
     """(rows, last). rows: one dict per visit of the funnel (rows of before this version have no window and are left out),
@@ -1098,6 +1103,7 @@ def phrase_rows(con, until=None):
         t["run_at"] = row["run_at"]
         t["searches"] += row["searches"]
         t["found"] += row["found"]
+        t["new"] += (row["new_anomalies"] or 0) + (row["crawl_anomalies"] or 0)  # as Итоги count the finds
         for key in ("views_n", "views_sum", "ratio_n", "ratio_sum"):
             t[key] += row[key] or 0
         if row["days"] > 0:
@@ -1133,11 +1139,22 @@ def search_memory(con):
     memory = {k: cursor_after(visit_of(r)) for k, r in newest.items()}
     return memory, {k: weight_of(key_score(t, typical)) for k, t in last.items()}
 
+def yield_cells(t, base):
+    """Three of the last four cells of «Фразы», from the running totals `t` of a phrase (see phrase_rows): new anomalies
+    (search and crawl, as Итоги count them) per 100 searches and per 1000 videos read, and "Урожай ×": the phrase's yield
+    per search with YIELD_PRIOR_SEARCHES pseudo-searches at `base` added, over `base`, the new anomalies per search of the
+    whole list (1.0 = an average phrase; empty while the list has found nothing)."""
+    seen = t["searches"] + YIELD_PRIOR_SEARCHES
+    return [round(100 * t["new"] / t["searches"], 1) if t["searches"] else None,
+            round(1000 * t["new"] / t["found"], 1) if t["found"] else None,
+            round((t["new"] + YIELD_PRIOR_SEARCHES * base) / seen / base, 2) if base and seen else None]
+
 def phrase_sheet_of(con):
     """The tab «Фразы» as write_xlsx and push_sheets take a sheet: (name, widths, [head, *rows]). The block of the newest run
     lists every phrase visited in the last ACTIVE_DAYS days: the ones not searched in that run with "Поисков в запуске" 0."""
     rows, last = phrase_rows(con)
     typical = typical_rate(last)
+    base = sum(t["new"] for t in last.values()) / max(1, sum(t["searches"] for t in last.values()))  # new anomalies per search, all phrases
     history, cells, last_to = defaultdict(list), {}, {}
     for row in rows:
         t, to = row["t"], datetime.fromisoformat(row["window_to"])
@@ -1155,7 +1172,8 @@ def phrase_sheet_of(con):
             round(row["core"] / row["days"], 1) if row["core"] is not None and row["days"] > 0 else None,
             round(row["new_anomalies"] or 0, 2), round(row["crawl_anomalies"] or 0, 2),
             "да (случайно в %.0f%%)" % (100 * luck) if arch else "",
-            growth(history[row["keyword"]], to)]}
+            growth(history[row["keyword"]], to), *yield_cells(t, base),
+            round(100 * row["channels"] / row["qualified"], 1) if row["qualified"] else None]}  # the channels of the visit
     con.row_factory = sqlite3.Row
     newest = (con.execute("SELECT MAX(run_at) FROM funnel").fetchone() or [None])[0]
     phrase_dates = {k: (first, latest) for k, first, latest in con.execute(
@@ -1168,7 +1186,7 @@ def phrase_sheet_of(con):
             out.append((r["run_at"], bool(c and c["arch"]), c["score"] if c else 0.0, r["keyword"], c["luck"] if c else 1.0,
                         [label(r["run_at"]), r["keyword"], added[r["keyword"]], *(c["left"] if c else [None] * 6), r["found"], r["blacklisted"],
                          r["ta"], r["live_or_bad"], r["too_short"], r["qualified"], r["channels"], r["anomalies"],
-                         "да" if r["cut"] else "", *(c["right"] if c else [None] * 9)]))
+                         "да" if r["cut"] else "", *(c["right"] if c else [None] * 13)]))
         visited = {x[3] for x in out if x[0] == newest}
         active_since = (datetime.fromisoformat(newest) - timedelta(days=ACTIVE_DAYS)).isoformat(timespec="seconds")
         for keyword, (_, latest) in phrase_dates.items():
@@ -1180,7 +1198,8 @@ def phrase_sheet_of(con):
                              round(t["views_sum"] / t["views_n"]) if t["views_n"] else None,
                              round(t["ratio_sum"] / t["ratio_n"], 2) if t["ratio_n"] else None, round(score, 2),
                              *[None] * 9, 0, None, None, "", None, None, None, "",
-                             growth(history[keyword], last_to.get(keyword, datetime.fromisoformat(latest)))]))
+                             growth(history[keyword], last_to.get(keyword, datetime.fromisoformat(latest))),
+                             *yield_cells(t, base), None]))
     out.sort(key=lambda x: x[3])                                       # phrase, then the keys below (each sort is stable)
     out.sort(key=lambda x: -x[2])                                      # key_score, the big first
     out.sort(key=lambda x: x[4])                                       # the least likely by luck first (1.0 for the rest)
diff --git a/test_finder.py b/test_finder.py
index c2d7907..8b8422e 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -29,8 +29,10 @@ PHRASE_HEADER = ["Дата поиска", "Фраза", "Дата добавле
                  "Просмотров в среднем", "Просмотры к норме", "key_score", "Найдено видео", "Чёрный список ключевиков",
                  "Чёрный список ЦА", "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий",
                  "Прервано", "Поисков в запуске", "Окно с", "Окно по", "Выдача целиком", "Видео в сутки",
-                 "Новых аномалий", "Через обход", "Архианомалия", "Рост числа новых видео"]
-PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10, 10, 10, 12, 16, 16, 12, 11, 11, 10, 14, 15]
+                 "Новых аномалий", "Через обход", "Архианомалия", "Рост числа новых видео", "Новых на 100 поисков",
+                 "Новых на 1000 видео", "Урожай ×", "Каналов на 100 видео"]
+PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10, 10, 10, 12, 16, 16, 12, 11, 11, 10, 14, 15,
+                 13, 13, 10, 13]
 SUGGEST_HEADER = ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных", "Пример канала"]
 SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45]
 ANOMALY_HEADER = ["Score", "*", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео", "Просмотры топ-видео",
@@ -2025,7 +2027,7 @@ class CursorRunMatrixTests(RunCase):
                   for row in phrase_sheet[1:] if row[0] == run_label]
         arch_col = finder.PHRASE_HEAD.index("Архианомалия")
         self.assertEqual([row[1] for row in active], ["lofi", "jazz"])
-        self.assertEqual([len(row) for row in active], [27, 27])
+        self.assertEqual([len(row) for row in active], [31, 31])
         self.assertTrue(active[0][arch_col])
         self.assertFalse(active[1][arch_col])
         stored = {row["keyword"]: row for row in self.query(
@@ -2592,7 +2594,7 @@ class RefreshTest(RunCase):
 
 
 class CursorWorkbookContractTest(unittest.TestCase):
-    def test_phrase_sheet_has_27_cells_first_seen_dates_and_the_newest_active_block(self):
+    def test_phrase_sheet_has_31_cells_first_seen_dates_and_the_newest_active_block(self):
         with tempfile.TemporaryDirectory() as tmp:
             folder = Path(tmp)
             db = folder / "finder.db"
@@ -2633,9 +2635,9 @@ class CursorWorkbookContractTest(unittest.TestCase):
         name, widths, rows = sheets[0]
 
         self.assertEqual(name, "Фразы")
-        self.assertEqual(len(finder.PHRASE_HEAD), 27)
+        self.assertEqual(len(finder.PHRASE_HEAD), 31)
         self.assertEqual(widths, finder.PHRASE_WIDTHS)
-        self.assertTrue(all(len(row) == 27 for row in rows))
+        self.assertTrue(all(len(row) == 31 for row in rows))
         newest = {row[1]: row for row in rows[1:] if row[0] == finder.label(finder.stamp(latest))}
         self.assertEqual(set(newest), {"quiet", "x", "y"})
         self.assertEqual(newest["x"][2], finder.label(finder.stamp(oldest))[:10])
@@ -6606,12 +6608,12 @@ class MigrationTest(unittest.TestCase):
         self.assertTrue(all(v is None for v in values))
         self.assertEqual(M.phrase_rows(con), ([], {}))
         name, widths, rows = M.phrase_sheet_of(con)
-        self.assertEqual((name, len(widths), rows[0]), ("Фразы", 27, M.PHRASE_HEAD))
-        self.assertEqual(len(rows[1]), 27)
+        self.assertEqual((name, len(widths), rows[0]), ("Фразы", 31, M.PHRASE_HEAD))
+        self.assertEqual(len(rows[1]), 31)
         self.assertEqual(rows[1][:3], [finder.label(finder.stamp(BOOK_NOW)), "old phrase", finder.label(finder.stamp(BOOK_NOW))[:10]])
         self.assertEqual(rows[1][3:9], [None] * 6)
         self.assertEqual(rows[1][9:18], [12, 0, 0, 0, 0, 8, 0, 0, "да"])
-        self.assertEqual(rows[1][18:], [None] * 9)
+        self.assertEqual(rows[1][18:], [None] * 13)
         con.execute("INSERT INTO video_views VALUES (?, ?, ?, ?, ?)", (finder.stamp(BOOK_NOW), "v", 2.5, 100, 1))
         M.prepare(con)
         self.assertEqual(tuple(con.execute("SELECT age, views, full FROM video_views").fetchone()), (2.5, 100, 1))
@@ -6637,10 +6639,10 @@ class BookTest(unittest.TestCase):
                          [(finder.stamp(old), "a"), (finder.stamp(old), "b"), (finder.stamp(BOOK_NOW), "a")])
         self.assertEqual(rows[0]["t"], dict(run_at=finder.stamp(old), searches=1, found=12,
                          views_n=2, views_sum=301, ratio_n=2, ratio_sum=3,
-                         ex_found=6, ex_days=3, best=4))
+                         ex_found=6, ex_days=3, best=4, new=0))
         self.assertEqual(last["a"], dict(run_at=finder.stamp(BOOK_NOW), searches=3, found=112,
                          views_n=3, views_sum=1201, ratio_n=3, ratio_sum=6,
-                         ex_found=6, ex_days=3, best=50))
+                         ex_found=6, ex_days=3, best=50, new=0))
         self.assertEqual(last["b"]["found"], 7)
         self.assertEqual(M.phrase_rows(self.con, until=finder.stamp(old))[1]["a"], rows[0]["t"])
         last["a"]["found"] = 999
@@ -6693,7 +6695,7 @@ class BookTest(unittest.TestCase):
         book_add_row(self.con, BOOK_NOW, "current", window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW, found=1, core=1)
         name, widths, table = M.phrase_sheet_of(self.con)
         self.assertEqual((name, widths, table[0]), ("Фразы", M.PHRASE_WIDTHS, M.PHRASE_HEAD))
-        self.assertTrue(all(len(r) == 27 for r in table))
+        self.assertTrue(all(len(r) == 31 for r in table))
         latest = {r[1]: r for r in table[1:] if r[0] == finder.label(finder.stamp(BOOK_NOW))}
         self.assertEqual(set(latest), {"current", "quiet"})
         quiet = latest["quiet"]
@@ -6712,12 +6714,13 @@ class BookTest(unittest.TestCase):
                   if r[0] == finder.label(finder.stamp(BOOK_NOW))}
         self.assertEqual(set(latest), {"new", "legacy"})
         row = latest["legacy"]
-        self.assertEqual(len(row), 27)
+        self.assertEqual(len(row), 31)
         self.assertEqual(row[2], finder.label(finder.stamp(first))[:10])
         # Totals start at v5, so no v5 visits mean zero, not 17 old videos.
         self.assertEqual(row[3:9], [0, 0, 0, None, None, 1.0])
         self.assertEqual(row[18], 0)
-        self.assertEqual(row[-1], "")
+        self.assertEqual(row[26], "")
+        self.assertEqual(row[27:], [None, None, None, None])  # no new anomalies in the list: no "Урожай ×"
 
     def test_sheet_sorts_raw_run_time_then_arch_luck_score_and_phrase(self):
         common = dict(window_from=BOOK_NOW - timedelta(days=1), window_to=BOOK_NOW, found=4,
@@ -6747,12 +6750,41 @@ class BookTest(unittest.TestCase):
                 found=50, exhausted=0)
         table = M.phrase_sheet_of(self.con)[2]
         latest = {r[1]: r for r in table[1:] if r[0] == finder.label(finder.stamp(BOOK_NOW))}
-        self.assertEqual(table[0][-1], "Рост числа новых видео")
+        self.assertEqual(table[0][26], "Рост числа новых видео")
         self.assertEqual(latest["growing"][21:23], ["да", 4.0])
-        self.assertEqual(latest["growing"][-1], 2.0)
+        self.assertEqual(latest["growing"][26], 2.0)
         self.assertEqual(latest["topic"][21:23], ["по теме", 3.0])
         self.assertEqual(latest["sample"][21:23], ["нет", None])
-        self.assertEqual(latest["sample"][-1], "")
+        self.assertEqual(latest["sample"][26], "")
+
+    def test_yield_cells_are_per_search_per_video_and_a_smoothed_multiplier(self):
+        t = {"new": 3.0, "searches": 4, "found": 200}
+        # 75 per 100 searches, 15 per 1000 videos; (3 + 5 * 0.5) / (4 + 5) = 0.611 a search over the list's 0.5 = 1.22
+        self.assertEqual(M.yield_cells(t, 0.5), [75.0, 15.0, 1.22])
+        self.assertEqual(M.yield_cells({"new": 0.0, "searches": 0, "found": 0}, 0.5), [None, None, 1.0])  # nothing known: average
+        self.assertEqual(M.yield_cells(t, 0.0), [75.0, 15.0, None])  # the list has found nothing yet: no multiplier
+        with patch.object(M, "YIELD_PRIOR_SEARCHES", 0):
+            self.assertEqual(M.yield_cells(t, 0.5)[2], 1.5)  # the raw yield: 0.75 over 0.5
+            self.assertEqual(M.yield_cells({"new": 0.0, "searches": 0, "found": 0}, 0.5), [None, None, None])  # nothing searched: no division
+
+    def test_running_totals_add_up_new_anomalies_of_the_search_and_of_the_crawl(self):
+        old = BOOK_NOW - timedelta(days=5)
+        book_add_row(self.con, old, "a", window_from=old - timedelta(days=3), window_to=old, new_anomalies=1.5, crawl_anomalies=0.5)
+        book_add_row(self.con, BOOK_NOW, "a", window_from=BOOK_NOW - timedelta(days=2), window_to=BOOK_NOW, new_anomalies=None)
+        rows, last = M.phrase_rows(self.con)
+        self.assertEqual([r["t"]["new"] for r in rows], [2.0, 2.0])
+        self.assertEqual(last["a"]["new"], 2.0)
+
+    def test_the_sheet_ends_with_the_yield_of_the_phrase_and_the_channels_of_the_visit(self):
+        for keyword, searches, found, new in (("rich", 2, 100, 4.0), ("poor", 2, 100, 0.0)):
+            book_add_row(self.con, BOOK_NOW, keyword, window_from=BOOK_NOW - timedelta(days=2), window_to=BOOK_NOW,
+                         searches=searches, found=found, qualified=80, channels=20, new_anomalies=new)
+        table = M.phrase_sheet_of(self.con)[2]
+        self.assertEqual(table[0][27:], ["Новых на 100 поисков", "Новых на 1000 видео", "Урожай ×", "Каналов на 100 видео"])
+        rows = {r[1]: r for r in table[1:]}
+        # the list found 4 in 4 searches: 1.0 a search. rich: (4 + 5) / (2 + 5) = 1.29; poor: 5 / 7 = 0.71
+        self.assertEqual(rows["rich"][27:], [200.0, 40.0, 1.29, 25.0])
+        self.assertEqual(rows["poor"][27:], [0.0, 0.0, 0.71, 25.0])
 
     def test_old_cumulative_cells_stay_fixed_when_typical_rate_changes(self):
         old = BOOK_NOW - timedelta(days=1)
@@ -6789,7 +6821,7 @@ class BookTest(unittest.TestCase):
         self.assertIn("последние 7 суток 0, на 100 поисков 0.0 (поисков 0)", lines[0])
         self.assertEqual(M.phrase_rows(self.con)[1]["nullable"]["searches"], 0)
         row = M.phrase_sheet_of(self.con)[2][1]
-        self.assertEqual(len(row), 27)
+        self.assertEqual(len(row), 31)
         self.assertEqual(row[18], 0)
 
     def test_incomplete_window_is_displayed_as_legacy_and_not_scored(self):
@@ -6797,9 +6829,9 @@ class BookTest(unittest.TestCase):
         self.assertEqual(M.phrase_rows(self.con), ([], {}))
         self.assertEqual(M.scorecard(self.con), [])
         row = M.phrase_sheet_of(self.con)[2][1]
-        self.assertEqual(len(row), 27)
+        self.assertEqual(len(row), 31)
         self.assertEqual(row[3:9], [None] * 6)
-        self.assertEqual(row[18:], [None] * 9)
+        self.assertEqual(row[18:], [None] * 13)
     def test_scorecard_reports_numeric_week_month_windows_flags_and_pages(self):
         end = BOOK_NOW - timedelta(days=2)
         for phrase, days, cells in [
```

### Step 16 — «Итоги 10»: phrases with 12+ searches and no new anomaly

`git apply docs/superpowers/plans/2026-10-10-optimize/16-Q4.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 594 OK

```diff
diff --git a/finder.py b/finder.py
index c6044eb..b63986b 100644
--- a/finder.py
+++ b/finder.py
@@ -107,7 +107,8 @@ their long videos, in four tabs by age and by how many long videos they have.
   a search phrase automatically. Each run logs its top five suggestions (or "нет") and the share of qualified videos
   carrying at least one usable tag.
 - Scorecard: `finder.log` includes the numbered "Итоги" lines for recent search results, topic coverage, small sets,
-  key_score cohorts, channel growth/crawl counts, and (Итоги 11) the growth of channels with a high and a low reach.
+  key_score cohorts, channel growth/crawl counts, the phrases that took many searches without a new anomaly (Итоги 10),
+  and (Итоги 11) the growth of channels with a high and a low reach.
 - Window diagnostic: `check_windows.py` compares one multi-day search with separate daily searches; it prints a plan
   without API calls unless `--yes` is supplied.
 - Search pages are kept: after every phrase the pages read so far go to `pending_search.json`. A run that dies before
@@ -203,6 +204,7 @@ PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10,
 YIELD_PRIOR_SEARCHES = 5   # "Урожай ×": every phrase starts with this many pseudo-searches at the average yield of the whole list (0: the raw yield)
 ACTIVE_DAYS = 30           # the typical figures count the phrases visited in the last 30 days
 NARROW_PER_DAY = 10        # the scorecard calls a phrase narrow at this many videos a day or fewer
+DEAD_SEARCHES = 12         # the scorecard names a phrase that took this many searches in ACTIVE_DAYS days without one new anomaly; 0 = off
 SUGGEST_TOP = 20
 SUGGEST_MIN_CHANNELS = 2
 SUGGEST_DAYS = 14
@@ -1287,6 +1289,17 @@ def scorecard(con):
         lines.append("Итоги 9. Выдачи, не прочитанные до конца, за 28 суток (%d окон): первая страница: видео %d, новых аномалий %d (%.1f на 1000); "
                      "вторая и дальше: видео %d, новых аномалий %d (%.1f на 1000)" % (
                          len(deep), head, head_new, 1000 * head_new / max(1, head), tail, tail_new, 1000 * tail_new / max(1, tail)))
+    spent = defaultdict(lambda: [0, 0.0])                              # per phrase of the last ACTIVE_DAYS days: searches, new anomalies
+    for r in rows:
+        if age(r) < ACTIVE_DAYS:
+            spent[r["keyword"]][0] += r["searches"]
+            spent[r["keyword"]][1] += (r["new_anomalies"] or 0) + (r["crawl_anomalies"] or 0)
+    dead = sorted(((n, k) for k, (n, found) in spent.items() if DEAD_SEARCHES and n >= DEAD_SEARCHES and not found), reverse=True)
+    if dead:
+        lines.append("Итоги 10. Фразы, на которые за %d суток ушло %d поисков и больше без единой новой аномалии: %s; на них %d поисков из %d "
+                     "(убирать ли их из списка, решаете вы)" % (
+                         ACTIVE_DAYS, DEAD_SEARCHES, ", ".join("%s (%d)" % (k, n) for n, k in dead[:5]),
+                         sum(n for n, _ in dead), sum(n for n, _ in spent.values())))
     reach = reach_counts(con, now)
     if reach:
         lines.append("Итоги 11. Каналы-находки, впервые увиденные 14-28 суток назад, по охвату топ-видео при первой встрече: "
diff --git a/test_finder.py b/test_finder.py
index 8b8422e..fe5571e 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -6863,6 +6863,21 @@ class BookTest(unittest.TestCase):
         self.assertIn("у 17% найденных видео; меньше всего у: retry (0%), topic (10%), sample (20%)", lines[4])
         self.assertIn("(2 окон): первая страница: видео 100, новых аномалий 4 (40.0 на 1000); вторая и дальше: видео 60, новых аномалий 2 (33.3 на 1000)", lines[5])
 
+    def test_scorecard_names_the_phrases_that_took_many_searches_without_a_new_anomaly(self):
+        for days_ago, searches in ((1, 5), (3, 4), (6, 3)):
+            at = BOOK_NOW - timedelta(days=days_ago)
+            for phrase, own, crawl in (("dead", 0, 0), ("alive", 0, 0.5), ("few", 0, 0)):
+                book_add_row(self.con, at, phrase, window_from=at - timedelta(days=1), window_to=at,
+                        searches=searches - (1 if phrase == "few" else 0), new_anomalies=own,
+                        crawl_anomalies=crawl if days_ago == 6 else 0)
+        old = BOOK_NOW - timedelta(days=40)  # outside the last ACTIVE_DAYS days
+        book_add_row(self.con, old, "dead", window_from=old - timedelta(days=1), window_to=old, searches=50, new_anomalies=9)
+        line = next(s for s in M.scorecard(self.con) if s.startswith("Итоги 10."))
+        self.assertEqual(line, "Итоги 10. Фразы, на которые за 30 суток ушло 12 поисков и больше без единой новой аномалии: "
+                               "dead (12); на них 12 поисков из 33 (убирать ли их из списка, решаете вы)")
+        with mock.patch.object(M, "DEAD_SEARCHES", 0):
+            self.assertFalse(any(s.startswith("Итоги 10.") for s in M.scorecard(self.con)))
+
     def test_scorecard_compares_thirds_only_after_nine_historical_phrases(self):
         old = BOOK_NOW - timedelta(days=14)
         for i in range(8):
```

### Step 17 — «Подсказки» ranked by lift, column «Чаще обычного ×»

`git apply docs/superpowers/plans/2026-10-10-optimize/17-P2.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 595 OK

```diff
diff --git a/finder.py b/finder.py
index b63986b..974e98b 100644
--- a/finder.py
+++ b/finder.py
@@ -102,10 +102,11 @@ their long videos, in four tabs by age and by how many long videos they have.
   videos, score, most viewed 20+ minute music video as of that run, white-list tag, source, first-added date, and
   tabs), `finder.db` (snapshots, phrase visits, view metrics, and 30 days of suggestion hits), `finder.log` (with the
   API calls each run spent), `last_ok.txt` (the last successful run, for the 30-hour alarm).
-- Suggestions: "Подсказки" ranks tag phrases shared by at least two anomaly channels over the last 14 days, with the
-  total matching channels, anomaly share, first-seen date retained for 30 days, and one example URL. It never adds
-  a search phrase automatically. Each run logs its top five suggestions (or "нет") and the share of qualified videos
-  carrying at least one usable tag.
+- Suggestions: "Подсказки" ranks tag phrases shared by at least two anomaly channels over the last 14 days by how many
+  times more often than the usual share their channels are anomalies ("Чаще обычного ×", smoothed with 10 pseudo-channels
+  at the usual share, so a broad tag of 5 in 85 does not outrank 4 in 7), with the total matching channels, anomaly
+  share, first-seen date retained for 30 days, and one example URL. It never adds a search phrase automatically.
+  Each run logs its top five suggestions (or "нет") and the share of qualified videos carrying at least one usable tag.
 - Scorecard: `finder.log` includes the numbered "Итоги" lines for recent search results, topic coverage, small sets,
   key_score cohorts, channel growth/crawl counts, the phrases that took many searches without a new anomaly (Итоги 10),
   and (Итоги 11) the growth of channels with a high and a low reach.
@@ -210,8 +211,11 @@ SUGGEST_MIN_CHANNELS = 2
 SUGGEST_DAYS = 14
 SUGGEST_KEEP_DAYS = 30
 SUGGEST_SQL = "CREATE TABLE IF NOT EXISTS suggest_hits (run_at TEXT NOT NULL, term TEXT NOT NULL, channel_id TEXT NOT NULL, anomaly INTEGER NOT NULL, PRIMARY KEY (run_at, term, channel_id))"
-SUGGEST_HEAD = ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных", "Пример канала"]
-SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45]
+SUGGEST_HEAD = ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных", "Пример канала",
+                "Чаще обычного ×"]
+SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45, 14]
+SUGGEST_PRIOR = 10         # a tag starts with this many pseudo-channels at the usual anomaly share, so 2 of 2 does not outrank 4 of 7
+SUGGEST_BY_LIFT = True     # rank by "Чаще обычного ×"; False: by the number of anomaly channels, then their share (as before)
 
 _STOP_WORDS = frozenset((
     "music mix playlist songs song best top new full album hour hours hr live official video audio relaxing relax "
@@ -1403,6 +1407,10 @@ def suggestions(con, now, phrases: list[str], blocked) -> list[dict]:
         "COUNT(DISTINCT channel_id) FROM suggest_hits WHERE run_at >= ? AND run_at <= ? GROUP BY term",
         (start, end),
     )
+    seeded, everyone = con.execute(
+        "SELECT COUNT(DISTINCT CASE WHEN anomaly = 1 THEN channel_id END), COUNT(DISTINCT channel_id) "
+        "FROM suggest_hits WHERE run_at >= ? AND run_at <= ?", (start, end)).fetchone()
+    usual = max(seeded, 1) / max(everyone, 1)  # the anomaly share of all the channels that share a tag with an anomaly
     out = []
     for term, anomaly_channels, channels in rows:
         term = term.casefold()
@@ -1410,9 +1418,12 @@ def suggestions(con, now, phrases: list[str], blocked) -> list[dict]:
             continue
         if anomaly_channels < SUGGEST_MIN_CHANNELS:
             continue
+        lift = (anomaly_channels + SUGGEST_PRIOR * usual) / (channels + SUGGEST_PRIOR) / usual
         out.append({"term": term, "added": "", "anomaly_channels": anomaly_channels, "channels": channels,
-                    "share": anomaly_channels / channels, "example_url": ""})
-    out = sorted(out, key=lambda row: (-row["anomaly_channels"], -row["share"], row["term"]))[:SUGGEST_TOP]
+                    "share": anomaly_channels / channels, "lift": lift, "example_url": ""})
+    order = ((lambda row: (-row["lift"], -row["anomaly_channels"], row["term"])) if SUGGEST_BY_LIFT
+             else (lambda row: (-row["anomaly_channels"], -row["share"], row["term"])))
+    out = sorted(out, key=order)[:SUGGEST_TOP]
     for row in out:
         first_run = con.execute(
             "SELECT MIN(run_at) FROM suggest_hits WHERE term = ? AND run_at >= ? AND run_at <= ?",
@@ -1432,7 +1443,7 @@ def suggestions(con, now, phrases: list[str], blocked) -> list[dict]:
 def suggest_sheet_of(con, now, phrases, blocked) -> tuple:
     """Build the suggestions tab rows and display widths."""
     rows = [[row["term"], row["added"], row["anomaly_channels"], row["channels"], f"{row['share']:.0%}",
-             row["example_url"]]
+             row["example_url"], round(row["lift"], 1)]
             for row in suggestions(con, now, phrases, blocked)]
     return "Подсказки", SUGGEST_WIDTHS, [SUGGEST_HEAD, *rows]
 
diff --git a/test_finder.py b/test_finder.py
index fe5571e..8293780 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -33,8 +33,9 @@ PHRASE_HEADER = ["Дата поиска", "Фраза", "Дата добавле
                  "Новых на 1000 видео", "Урожай ×", "Каналов на 100 видео"]
 PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10, 10, 10, 12, 16, 16, 12, 11, 11, 10, 14, 15,
                  13, 13, 10, 13]
-SUGGEST_HEADER = ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных", "Пример канала"]
-SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45]
+SUGGEST_HEADER = ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных", "Пример канала",
+                  "Чаще обычного ×"]
+SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45, 14]
 ANOMALY_HEADER = ["Score", "*", "Ссылка на канал", "Подписчики", "Возраст (дни)", "Всего видео", "Просмотры топ-видео",
                   "Название топ-видео", "Дата топ-видео", "Белый список ЦА", "Найден через", "Дата добавления",
                   "Найден фразами", "Score по просмотрам", "Лайков на 1000 просмотров"]
@@ -5140,7 +5141,7 @@ class SheetsPushTest(RunCase):
         self.assertEqual((suggestions["key"], suggestions["name"], suggestions["mode"], suggestions["widths"], suggestions["rows"][0]),
                          ("suggest", "Подсказки", "replace", SUGGEST_WIDTHS, SUGGEST_HEADER))
         self.assertEqual(suggestions["rows"], [SUGGEST_HEADER, ["western gothic", finder.label(finder.stamp(NOW))[:10],
-                                                                      2, 2, "100%", '=HYPERLINK("https://www.youtube.com/@newlofi")']])
+                                                                      2, 2, "100%", '=HYPERLINK("https://www.youtube.com/@newlofi")', 1.0]])
         self.assertEqual([(t["key"], t["name"], t["mode"], t["widths"], t["rows"][0]) for t in tabs],
                          [(key, name, "replace", with_heat(ANOMALY_WIDTHS, HEAT_WIDTHS), with_heat(ANOMALY_HEADER)) for key, name in zip(TAB_KEYS, TAB_NAMES)])
         self.assertNotIn("Аномалии", [t["name"] for t in payload["sheets"]])  # the old single tab is gone
@@ -7025,7 +7026,7 @@ class SuggestionsTests(unittest.TestCase):
 
         self.assertEqual({r["term"] for r in got}, {"dark outlaw country"})
 
-    def test_ranks_counts_then_share_then_term_and_limits_to_twenty(self):
+    def test_ranks_by_lift_then_count_then_term_and_limits_to_twenty(self):
         con = database()
         self.addCleanup(con.close)
         run_at = "2026-10-09T12:00:00+00:00"
@@ -7043,8 +7044,10 @@ class SuggestionsTests(unittest.TestCase):
         got = M.suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)
 
         self.assertEqual(len(got), 20)
-        self.assertEqual([r["term"] for r in got[:4]], ["high", "alpha", "beta", "full"])
-        self.assertEqual(got[-1]["term"], "term 15")
+        # 2 of 2 (lift 1.17) edges out 3 of 4 (1.14) at ten pseudo-channels; 2 of 4 is the usual 1.0
+        self.assertEqual([r["term"] for r in got[:4]], ["alpha", "beta", "full", "term 00"])
+        self.assertEqual(got[-1]["term"], "term 16")
+        self.assertEqual([round(r["lift"], 2) for r in got[:1]], [1.17])
 
     def test_sorts_same_anomaly_count_by_share_then_term(self):
         con = database()
@@ -7061,6 +7064,27 @@ class SuggestionsTests(unittest.TestCase):
 
         self.assertEqual([r["term"] for r in got], ["z more share", "alpha", "beta", "z less share"])
 
+    def test_a_wide_tag_does_not_outrank_a_narrow_one_with_a_high_share(self):
+        con = database()
+        self.addCleanup(con.close)
+        run_at = "2026-10-09T12:00:00+00:00"
+        for channel_id in ("a1", "a2", "a3", "a4", "a5"):
+            hit(con, run_at, "wide", channel_id, 1)
+        for i in range(80):
+            hit(con, run_at, "wide", f"o{i}", 0)
+        for channel_id in ("a1", "a2", "a3", "a4"):
+            hit(con, run_at, "narrow", channel_id, 1)
+        for channel_id in ("n1", "n2", "n3"):
+            hit(con, run_at, "narrow", channel_id, 0)
+
+        got = M.suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)
+        self.assertEqual([(r["term"], r["anomaly_channels"], r["channels"]) for r in got],
+                         [("narrow", 4, 7), ("wide", 5, 85)])  # 5 of 85 is barely above the usual 5.7 %: lift 1.0
+        self.assertEqual([round(r["lift"], 1) for r in got], [4.7, 1.0])
+        with patch.object(M, "SUGGEST_BY_LIFT", False):  # the old order: the most anomaly channels first
+            again = M.suggestions(con, datetime.fromisoformat(run_at), [], lambda term: False)
+        self.assertEqual([r["term"] for r in again], ["wide", "narrow"])
+
     def test_added_uses_oldest_hit_on_the_retained_30_day_boundary(self):
         con = database()
         self.addCleanup(con.close)
@@ -7130,11 +7154,11 @@ class SuggestSheetTests(unittest.TestCase):
 
         self.assertEqual(got, (
             "Подсказки",
-            [32, 14, 18, 13, 15, 45],
+            [32, 14, 18, 13, 15, 45, 14],
             [
                 ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных",
-                 "Пример канала"],
-                ["western gothic", "2026-10-10", 2, 3, "67%", ""],
+                 "Пример канала", "Чаще обычного ×"],
+                ["western gothic", "2026-10-10", 2, 3, "67%", "", 1.0],  # the only tag: as often as the usual share
             ],
         ))
         self.assertLessEqual(len(got[2]) - 1, 20)
@@ -7147,9 +7171,9 @@ class SuggestSheetTests(unittest.TestCase):
 
         self.assertEqual(got, (
             "Подсказки",
-            [32, 14, 18, 13, 15, 45],
+            [32, 14, 18, 13, 15, 45, 14],
             [["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных",
-              "Пример канала"]],
+              "Пример канала", "Чаще обычного ×"]],
         ))
```

### Step 18 — «Подсказки» drop tags that spell an existing phrase

`git apply docs/superpowers/plans/2026-10-10-optimize/18-G2.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor` → 596 OK

```diff
diff --git a/finder.py b/finder.py
index 974e98b..fb221de 100644
--- a/finder.py
+++ b/finder.py
@@ -105,8 +105,9 @@ their long videos, in four tabs by age and by how many long videos they have.
 - Suggestions: "Подсказки" ranks tag phrases shared by at least two anomaly channels over the last 14 days by how many
   times more often than the usual share their channels are anomalies ("Чаще обычного ×", smoothed with 10 pseudo-channels
   at the usual share, so a broad tag of 5 in 85 does not outrank 4 in 7), with the total matching channels, anomaly
-  share, first-seen date retained for 30 days, and one example URL. It never adds a search phrase automatically.
-  Each run logs its top five suggestions (or "нет") and the share of qualified videos carrying at least one usable tag.
+  share, first-seen date retained for 30 days, and one example URL. A tag that spells a phrase without spaces
+  ("outlawcountry") is not offered. It never adds a search phrase automatically. Each run logs its top five suggestions
+  (or "нет") and the share of qualified videos carrying at least one usable tag.
 - Scorecard: `finder.log` includes the numbered "Итоги" lines for recent search results, topic coverage, small sets,
   key_score cohorts, channel growth/crawl counts, the phrases that took many searches without a new anomaly (Итоги 10),
   and (Итоги 11) the growth of channels with a high and a low reach.
@@ -1401,7 +1402,8 @@ def suggestions(con, now, phrases: list[str], blocked) -> list[dict]:
     start = stamp(now - timedelta(days=SUGGEST_DAYS))
     keep_start = stamp(now - timedelta(days=SUGGEST_KEEP_DAYS))
     end = stamp(now)
-    phrase_keys = [phrase.casefold() for phrase in phrases]
+    squash = lambda text: re.sub(r"[\W_]+", "", text.casefold())  # the tag "outlawcountry" is the phrase "outlaw country"
+    phrase_keys = [squash(phrase) for phrase in phrases]
     rows = con.execute(
         "SELECT term, COUNT(DISTINCT CASE WHEN anomaly = 1 THEN channel_id END), "
         "COUNT(DISTINCT channel_id) FROM suggest_hits WHERE run_at >= ? AND run_at <= ? GROUP BY term",
@@ -1414,7 +1416,7 @@ def suggestions(con, now, phrases: list[str], blocked) -> list[dict]:
     out = []
     for term, anomaly_channels, channels in rows:
         term = term.casefold()
-        if any(term in phrase for phrase in phrase_keys) or blocked(term):
+        if any(squash(term) in key for key in phrase_keys) or blocked(term):
             continue
         if anomaly_channels < SUGGEST_MIN_CHANNELS:
             continue
diff --git a/test_finder.py b/test_finder.py
index 8293780..9c4f4e3 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -6572,6 +6572,18 @@ class FindsTest(unittest.TestCase):
         self.assertEqual(finder.finds_cell(found, "3"), "banjo (1.5 видео в сутки, архианомалия), fiddle (2 видео в сутки)")
 
 
+    def test_a_tag_written_without_spaces_is_the_phrase_it_spells(self):
+        con = database()
+        self.addCleanup(con.close)
+        for term in ("outlawcountry", "dark_country", "outlawcountry music", "red dirt"):
+            hit(con, "2026-10-09T12:00:00+00:00", term, "a1", 1)
+            hit(con, "2026-10-09T12:00:00+00:00", term, "a2", 1)
+
+        got = M.suggestions(con, datetime.fromisoformat("2026-10-09T12:00:00+00:00"), ["Outlaw Country", "dark country"],
+                          lambda term: False)
+
+        self.assertEqual({r["term"] for r in got}, {"outlawcountry music", "red dirt"})
+
 class FindsRunTest(RunCase):
     def test_a_run_remembers_the_phrase_of_each_anomaly_and_shows_it_in_its_sheet_and_tabs(self):
         self.run_finder(["a"], NOW)
```

### Step 19 — New check_sources.py + test (manual probe; finder.py untouched)

`git apply docs/superpowers/plans/2026-10-10-optimize/19-Q1.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor test_check_sources` → 601 OK

```diff
diff --git a/check_sources.py b/check_sources.py
new file mode 100644
index 0000000..ad26c6a
--- /dev/null
+++ b/check_sources.py
@@ -0,0 +1,208 @@
+"""Manually try two ways to find young channels without a video phrase: `channels` (search.list type=channel, which
+SPENDS the search quota) and `chart` (videos.list chart=mostPopular, which does not). Prints what each one finds."""
+
+import argparse
+import sqlite3
+from contextlib import closing
+from datetime import datetime, timedelta, timezone
+from urllib.error import HTTPError
+
+import finder
+from check_windows import load_api_key
+
+BASELINE = 1.3  # new anomalies per first page of a video search (65 over 51 pages, "Итоги" of 2026-10-09)
+
+
+def parse_args(argv=None):
+    parser = argparse.ArgumentParser(description="Проба источников молодых каналов: поиск каналов и музыкальный чарт.")
+    parser.add_argument("mode", choices=("channels", "chart"))
+    parser.add_argument("--phrase", action="append", default=[])
+    parser.add_argument("--order", choices=("relevance", "viewCount", "date"), default="viewCount")
+    parser.add_argument("--pages", type=int, default=2)
+    parser.add_argument("--region", default="US")
+    parser.add_argument("--max-searches", type=int, default=6)
+    parser.add_argument("--yes", action="store_true")
+    args = parser.parse_args(argv)
+    if args.mode == "channels" and not 1 <= len(args.phrase) <= 4:
+        parser.error("для channels нужно от одной до четырёх --phrase")
+    if not 1 <= args.pages <= 5:
+        parser.error("--pages должно быть от 1 до 5")
+    if not 1 <= args.max_searches <= 100:
+        parser.error("--max-searches должно быть от 1 до 100")
+    return args
+
+
+def known_channels():
+    """Ids of the channels the database already holds (anomalies and the crawl's table); empty if it cannot be read."""
+    path = finder.BASE / "finder.db"
+    if not path.exists():
+        return set()
+    try:
+        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as con:
+            return {cid for table in ("snapshots", "crawled") for (cid,) in con.execute("SELECT channel_id FROM " + table)}
+    except sqlite3.Error:
+        return set()
+
+
+def stopped(err):
+    """("quota" or "error", the API's reason) for an error that ends the script; closes the error's body."""
+    kind, reason = ("quota" if finder.is_refusal(err) else "error"), finder.error_reason(err)
+    if isinstance(err, HTTPError):
+        err.close()
+    return kind, reason
+
+
+def channel_page(phrase, after, order, token=None):
+    """([(channel id, the creation date the search gives)], next token): one search.list page of channels created after `after`."""
+    params = {"part": "snippet", "type": "channel", "q": phrase, "order": order, "maxResults": 50,
+              "publishedAfter": after.astimezone(timezone.utc).strftime(finder.API_TIME),
+              "relevanceLanguage": "en"}  # no regionCode: whatever it does to channels, it must not become a country filter
+    if token:
+        params["pageToken"] = token
+    response = finder.api("search", **params)
+    found = []
+    for item in response.get("items", []):
+        try:
+            found.append((str(item["id"]["channelId"]), finder.utc(item["snippet"]["publishedAt"])))
+        except finder.BAD_ITEM:
+            continue
+    return found, response.get("nextPageToken")
+
+
+def chart_page(region, token=None):
+    """([(channel id, seconds)], next token): one page of the music chart of a region."""
+    params = {"part": "snippet,contentDetails", "chart": "mostPopular", "videoCategoryId": finder.MUSIC_CATEGORY,
+              "regionCode": region, "maxResults": 50}
+    if token:
+        params["pageToken"] = token
+    response = finder.api("videos", **params)
+    found = []
+    for item in response.get("items", []):
+        try:
+            found.append((str(item["snippet"]["channelId"]), finder.parse_duration(item["contentDetails"]["duration"])))
+        except finder.BAD_ITEM:
+            continue
+    return found, response.get("nextPageToken")
+
+
+def anomalies_of(ids, cutoff, young_only=False):
+    """(big channels, anomalies among them): channels.list for the ids, then the finder's own check of each big channel."""
+    big, _ = finder.big_channels(list(ids))
+    if young_only:
+        big = [ch for ch in big if ch["created"] > cutoff]
+    found = []
+    for ch in big:
+        result = finder.check_channel(ch, cutoff, finder.NO_TA, [])
+        if result and "views" in result.get("top", {}):
+            found.append(ch)
+    return big, found
+
+
+def show(anomalies, now):
+    """The first few anomalies, to open and look at."""
+    for ch in list(anomalies.values() if isinstance(anomalies, dict) else anomalies)[:5]:
+        print("  %s, подписчиков %d, возраст %d дн." % (ch["url"], ch["subs"], finder.age_days(ch["created"], now)))
+
+
+def try_channels(args, now):
+    cutoff, known = now - timedelta(days=finder.MAX_AGE_DAYS), known_channels()
+    searches, seen, big_all, anomalies = 0, {}, {}, {}
+    stop = why = None
+    for phrase in args.phrase:
+        token = None
+        for _ in range(args.pages):
+            if searches >= args.max_searches:
+                stop = "limit"
+                break
+            try:
+                found, token = channel_page(phrase, cutoff, args.order, token)
+                searches += 1  # only an answered search counts: a refused one spent nothing
+                fresh = [(cid, at) for cid, at in found if cid not in seen]
+                seen.update(fresh)
+                big, hits = anomalies_of([cid for cid, _ in fresh], cutoff)
+            except finder.NETWORK_ERRORS as err:
+                stop, why = stopped(err)
+                break
+            big_all.update((ch["channel_id"], ch) for ch in big)
+            anomalies.update((ch["channel_id"], ch) for ch in hits)
+            print("%s, поиск %d: каналов %d (новых для проверки %d), 1000+ подписчиков %d, аномалий %d" % (
+                phrase, searches, len(found), len(fresh), len(big), len(hits)))
+            if not token:
+                break
+        if stop:
+            break
+    old = sum(1 for at in seen.values() if at is not None and at <= cutoff)
+    same = sum(1 for cid, ch in big_all.items() if seen[cid] is not None and abs((seen[cid] - ch["created"]).total_seconds()) < 5)
+    fresh_anomalies = [cid for cid in anomalies if cid not in known]
+    print("Фильтр publishedAfter: каналов старше %d суток в ответе %d из %d; дата поиска совпала с датой создания у %d из %d крупных." % (
+        finder.MAX_AGE_DAYS, old, len(seen), same, len(big_all)))
+    print("Итог: поисков %d, каналов %d, с 1000+ подписчиков %d, аномалий %d, из них новых для базы %d." % (
+        searches, len(seen), len(big_all), len(anomalies), len(fresh_anomalies)))
+    show(anomalies, now)
+    if searches:
+        print("Новых аномалий на поиск: %.2f (обычный поиск видео даёт около %.1f на первую страницу)." % (
+            len(fresh_anomalies) / searches, BASELINE))
+    if stop == "limit":
+        print("Достигнут лимит поиска (%d); итог неполный." % args.max_searches)
+    elif stop == "quota":
+        print("Квота поиска на сегодня израсходована (%s); итог неполный." % why)
+    elif stop == "error":
+        print("Ошибка API (%s); итог неполный." % why)
+    if searches < 4:
+        print("Мало данных: нужно хотя бы 4 поиска.")
+    elif len(fresh_anomalies) / searches >= 0.75 * BASELINE:
+        print("Вердикт: поиск каналов не хуже поиска видео; стоит добавить его отдельным проходом.")
+    else:
+        print("Вердикт: поиск каналов слабее поиска видео; поиски лучше тратить на фразы.")
+    return 1 if stop in ("quota", "error") else 0
+
+
+def try_chart(args, now):
+    cutoff, token, videos, stop, why = now - timedelta(days=finder.MAX_AGE_DAYS), None, [], None, None
+    young, hits = [], []
+    try:
+        for _ in range(args.pages):
+            found, token = chart_page(args.region, token)
+            videos += found
+            if not token:
+                break
+        ids = list(dict.fromkeys(cid for cid, _ in videos))
+        young, hits = anomalies_of(ids, cutoff, young_only=True) if ids else ([], [])
+    except finder.NETWORK_ERRORS as err:
+        stop, why = stopped(err)
+    print("Чарт %s: видео %d, от %d минут %d, каналов %d, моложе %d суток с 1000+ подписчиков %d, аномалий %d." % (
+        args.region, len(videos), finder.MIN_DURATION // 60, sum(seconds >= finder.MIN_DURATION for _, seconds in videos),
+        len({cid for cid, _ in videos}), finder.MAX_AGE_DAYS, len(young), len(hits)))
+    show(hits, now)
+    if stop:
+        print("Остановка: %s (%s); итог неполный." % (stop, why))
+        return 1
+    print("Вердикт: %s" % ("молодые каналы в чарте есть; его можно подключать." if young else
+                           "чарт молодых каналов не несёт; в finder.py его не добавлять."))
+    return 0
+
+
+def main(argv=None, now=None):
+    args = parse_args(argv)
+    if now is None:
+        now = datetime.now(timezone.utc)
+    if args.mode == "channels":
+        expected = len(args.phrase) * args.pages
+        print("План: поиск каналов (type=channel), созданных за последние %d суток, порядок %s; фраз %d, страниц на фразу до %d, "
+              "поисков не больше %d (лимит запуска %d); сверх того единицы других методов: 1 на 50 каналов и 2-3 на проверку крупного." % (
+                  finder.MAX_AGE_DAYS, args.order, len(args.phrase), args.pages, min(expected, args.max_searches),
+                  args.max_searches))
+    else:
+        print("План: музыкальный чарт региона %s, страниц до %d; поисков 0; единицы других методов: десятки." % (
+            args.region, args.pages))
+    if not args.yes:
+        print("Без --yes API не вызываю.")
+        return 0
+    if not load_api_key():
+        print("В .env не найден ключ YT_API_KEY; запросы не запущены.")
+        return 1
+    return (try_channels if args.mode == "channels" else try_chart)(args, now)
+
+
+if __name__ == "__main__":
+    raise SystemExit(main())
diff --git a/test_check_sources.py b/test_check_sources.py
new file mode 100644
index 0000000..464b60b
--- /dev/null
+++ b/test_check_sources.py
@@ -0,0 +1,115 @@
+from contextlib import redirect_stderr, redirect_stdout
+from io import StringIO
+from pathlib import Path
+from tempfile import TemporaryDirectory
+from unittest import TestCase
+from unittest.mock import patch
+
+import check_sources
+import finder
+from test_finder import NOW, FakeAPI, ago, channel, http_error, page, video
+
+
+def young_hit(world, cid, subs, days, long_id):
+    """A young channel with one 2 hour music upload: an anomaly."""
+    world.channels[cid] = channel(cid, subs, "UU" + cid, video_count=1, created=ago(days))
+    world.playlists[("UULF" + cid, None)] = page([ago(1)], ids=[long_id])
+    world.videos[long_id] = video(long_id, cid, "PT2H", views=900, published=ago(1))
+
+
+def channel_hit(cid, created):
+    return {"id": {"kind": "youtube#channel", "channelId": cid}, "snippet": {"publishedAt": created, "channelId": cid}}
+
+
+def run_script(args, fake_api, env_text="YT_API_KEY='test-key-do-not-print'\n"):
+    out = StringIO()
+    with TemporaryDirectory() as folder:
+        base = Path(folder)
+        (base / ".env").write_text(env_text, encoding="utf-8-sig")
+        with patch.object(finder, "BASE", base), patch.object(finder, "API_KEY", ""), patch.object(finder, "PAUSE", 0), \
+                patch.object(finder, "api", fake_api), redirect_stdout(out), redirect_stderr(StringIO()):
+            status = check_sources.main(args, now=NOW)
+    return status, out.getvalue()
+
+
+class CheckSourcesTest(TestCase):
+    def test_without_yes_prints_the_plan_and_calls_nothing(self):
+        calls = []
+        with TemporaryDirectory() as folder, patch.object(finder, "BASE", Path(folder)), \
+                patch.object(finder, "api", lambda *a, **k: calls.append(a)), redirect_stdout(StringIO()) as out:
+            status = check_sources.main(["channels", "--phrase", "music"], now=NOW)
+            chart_status = check_sources.main(["chart"], now=NOW)
+        self.assertEqual((status, chart_status, calls), (0, 0, []))
+        self.assertIn("План", out.getvalue())
+        self.assertIn("Без --yes API не вызываю.", out.getvalue())
+        self.assertIn("поисков 0", out.getvalue())  # the chart plan: it spends no search
+
+    def test_channels_asks_for_channels_created_in_the_last_ninety_days_and_counts_new_anomalies_per_search(self):
+        world = FakeAPI(search={
+            ("music", None): {"items": [channel_hit("C_a", ago(40)), channel_hit("C_small", ago(5)),
+                                        channel_hit("C_old", ago(200))], "nextPageToken": "t2"},
+            ("music", "t2"): {"items": [channel_hit("C_b", ago(20))]}})
+        young_hit(world, "C_a", 2500, 40, "v_a")
+        young_hit(world, "C_b", 1800, 20, "v_b")
+        world.channels["C_small"] = channel("C_small", 500, "UU_small", created=ago(5))
+        world.channels["C_old"] = channel("C_old", 9000, "UU_old", created=ago(200))
+        world.playlists[("UULF_old", None)] = page([ago(150)])  # its first long video is old
+        status, out = run_script(["channels", "--phrase", "music", "--yes"], world)
+        searches = [p for ep, p in world.calls if ep == "search"]
+        self.assertEqual(status, 0)
+        self.assertEqual(len(searches), 2)
+        self.assertEqual({k: searches[0][k] for k in ("part", "type", "q", "order", "maxResults", "publishedAfter")},
+                         {"part": "snippet", "type": "channel", "q": "music", "order": "viewCount", "maxResults": 50,
+                          "publishedAfter": "2026-07-09T03:00:00Z"})
+        self.assertEqual(searches[1]["pageToken"], "t2")
+        self.assertIn("music, поиск 1: каналов 3 (новых для проверки 3), 1000+ подписчиков 2, аномалий 1", out)
+        self.assertIn("Фильтр publishedAfter: каналов старше 90 суток в ответе 1 из 4", out)
+        self.assertIn("Итог: поисков 2, каналов 4, с 1000+ подписчиков 3, аномалий 2, из них новых для базы 2.", out)
+        self.assertIn("Новых аномалий на поиск: 1.00", out)
+        self.assertIn("Мало данных", out)  # two searches
+
+    def test_the_search_limit_stops_the_script_and_a_spent_quota_is_reported(self):
+        world = FakeAPI(search={("music", None): {"items": [], "nextPageToken": "t2"}})
+        status, out = run_script(["channels", "--phrase", "music", "--pages", "3", "--max-searches", "1", "--yes"], world)
+        self.assertEqual((status, [ep for ep, _ in world.calls]), (0, ["search"]))
+        self.assertIn("Достигнут лимит поиска (1)", out)
+        refused = FakeAPI(search={("music", None): ("error", 429, "rateLimitExceeded")})
+        status, out = run_script(["channels", "--phrase", "music", "--yes"], refused)
+        self.assertEqual(status, 1)
+        self.assertIn("Квота поиска на сегодня израсходована", out)
+        self.assertIn("Итог: поисков 0,", out)  # the refused call spent nothing
+
+    def test_an_api_error_is_reported_with_its_reason_and_ends_the_script(self):
+        world = FakeAPI(search={("music", None): ("error", 400, "invalidArgument")})
+        status, out = run_script(["channels", "--phrase", "music", "--yes"], world)
+        self.assertEqual(status, 1)
+        self.assertIn("Ошибка API (invalidArgument); итог неполный.", out)
+        world = FakeAPI()
+
+        def chart_fails(endpoint, **params):
+            return world(endpoint, **params) if endpoint != "videos" else (_ for _ in ()).throw(http_error(400, "videoChartNotFound"))
+
+        status, out = run_script(["chart", "--region", "XX", "--yes"], chart_fails)
+        self.assertEqual(status, 1)
+        self.assertIn("Остановка: error (videoChartNotFound); итог неполный.", out)
+
+    def test_the_chart_spends_no_search_and_says_whether_it_carries_young_channels(self):
+        world = FakeAPI(channels={"C_big": channel("C_big", 9_000_000, "UU_big", created=ago(3000))})
+
+        def chart(endpoint, **params):
+            if endpoint == "videos" and params.get("chart") == "mostPopular":
+                self.assertEqual((params["videoCategoryId"], params["regionCode"], params["maxResults"]), ("10", "US", 50))
+                return {"items": [video("c1", "C_big", "PT3M30S"), video("c2", "C_big", "PT45M")]}
+            return world(endpoint, **params)
+
+        status, out = run_script(["chart", "--yes"], chart)
+        self.assertEqual(status, 0)
+        self.assertNotIn("search", [ep for ep, _ in world.calls])
+        self.assertIn("Чарт US: видео 2, от 20 минут 1, каналов 1, моложе 90 суток с 1000+ подписчиков 0, аномалий 0.", out)
+        self.assertIn("в finder.py его не добавлять", out)
+
+        young_hit(world, "C_new", 2500, 40, "v_new")
+        status, out = run_script(["chart", "--yes"], lambda endpoint, **p: (
+            {"items": [video("c3", "C_new", "PT2H")]} if endpoint == "videos" and p.get("chart") else world(endpoint, **p)))
+        self.assertIn("моложе 90 суток с 1000+ подписчиков 1, аномалий 1.", out)
+        self.assertIn("его можно подключать", out)
```

### Step 20 — Interaction fixes from the review

`git apply docs/superpowers/plans/2026-10-10-optimize/20-review-fixes.diff` · then `python3 -m unittest test_finder test_check_windows test_e2e_cursor test_check_sources` → 611 OK

```diff
diff --git a/finder.py b/finder.py
index fb221de..4715642 100644
--- a/finder.py
+++ b/finder.py
@@ -115,7 +115,8 @@ their long videos, in four tabs by age and by how many long videos they have.
   without API calls unless `--yes` is supplied.
 - Search pages are kept: after every phrase the pages read so far go to `pending_search.json`. A run that dies before
   it saves them (a crash, a closed lid, a refusal in the next stage) leaves the file, and the next run uses those pages
-  instead of buying the same windows again (PENDING_FILE = "" turns it off). A saved run deletes it.
+  instead of buying the same windows again (PENDING_FILE = "" turns it off). A saved run deletes it. The pages count
+  against the budget of the run that uses them only when they were bought on its quota day.
 - A complete run (no search or channel-check error) is done at most once per 20 hours unless a phrase is new; an
   incomplete one does not count, so the next run carries on. The crawl comes after the run is saved and does not change that.
 - The last lines of a run are its summary (with the channels per tab), the API calls it spent and the long-video
@@ -217,6 +218,7 @@ SUGGEST_HEAD = ["Подсказка", "Дата добавления", "Аном
 SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45, 14]
 SUGGEST_PRIOR = 10         # a tag starts with this many pseudo-channels at the usual anomaly share, so 2 of 2 does not outrank 4 of 7
 SUGGEST_BY_LIFT = True     # rank by "Чаще обычного ×"; False: by the number of anomaly channels, then their share (as before)
+SUGGEST_SQUASH = True  # a tag that spells a phrase without spaces or in another Unicode form is not offered; False = the plain substring test
 
 _STOP_WORDS = frozenset((
     "music mix playlist songs song best top new full album hour hours hr live official video audio relaxing relax "
@@ -230,7 +232,7 @@ UNITS_PER_RUN = 8000  # of the 10,000 daily non-search units: the crawl stops on
 CRAWL_MINUTES = 90  # the crawl also stops this many minutes after it began: PAUSE is fixed, so the calls set the pace; 0 = no limit
 CRAWL_DRY = 300  # ... and after this many opened channels in a row without a new anomaly; 0 = never
 REVISIT_DAYS = 14  # a channel's featured links, and its playlists, are read again only this many days after the last read
-CRAWL_ERRORS_IN_A_ROW = 5  # the crawl, and the check of the channels the search found, skip a channel that fails with an error, and stop after this many in a row
+CRAWL_ERRORS_IN_A_ROW = 5  # the crawl, and the check of the channels the search found, skip a channel that fails with an error, and stop after this many in a row; 1 = stop at the first error, as before
 FROM_SEARCH = "поиск"  # the source of a channel the search phrases found (the other source is a channel's url)
 MAX_RUN_SHEETS = 90
 FINDS_SHOWN = 3  # phrases named in the column "Найден фразами" of a channel; 0 leaves the cell empty
@@ -711,6 +713,14 @@ def searches_today(con: sqlite3.Connection, now: datetime) -> int:
     return con.execute("SELECT COALESCE(SUM(searches), 0) FROM funnel WHERE run_at %s ?" % after, (stamp(since),)).fetchone()[0]
 
 
+def same_quota_day(at: str, now: datetime) -> bool:
+    """True when search pages bought at `at` (a stamp; "" = unknown) use up the searches of the quota day of `now`."""
+    if not at:
+        return True
+    then = datetime.fromisoformat(at)
+    return quota_day_start(then) == quota_day_start(now) if PACIFIC_QUOTA_DAY else now - then < timedelta(hours=24)
+
+
 def api(endpoint: str, **params) -> dict:
     """One YouTube Data API call, after the pause. The single place every call goes through, so a 429 or a spent quota
     is made loud here, whoever asked. A call that fails for a reason that may pass is made again (RETRIES): a 5xx, a
@@ -807,7 +817,8 @@ def keep_search(folder: Path, found_by: dict, windows: dict, stage: dict) -> Non
         return
     visits = {k: {"from": windows[k][0].isoformat(), "to": windows[k][1].isoformat(), "probe": windows[k][2],
                   "pages": stage["pages"][k], "head": stage["head"].get(k, len(ids)), "ended": k in stage["exhausted"],
-                  "cut": k in stage["cut"], "ids": list(ids)} for k, ids in found_by.items()}
+                  "cut": k in stage["cut"], "at": stage.get("at", {}).get(k, ""), "ids": list(ids)}
+              for k, ids in found_by.items()}
     tmp = folder / (PENDING_FILE + ".tmp")
     try:
         tmp.write_text(json.dumps(visits, ensure_ascii=False), encoding="utf-8")
@@ -815,7 +826,10 @@ def keep_search(folder: Path, found_by: dict, windows: dict, stage: dict) -> Non
     except OSError as err:
         log.info("Не удалось записать %s (%s): при сбое страницы поиска этого запуска пропадут", PENDING_FILE, error_reason(err))
     finally:
-        tmp.unlink(missing_ok=True)
+        try:
+            tmp.unlink(missing_ok=True)
+        except OSError:  # Windows: a held .tmp must not kill the run; it is overwritten next time
+            pass
 
 
 def load_search(folder: Path, searched: list[str]) -> dict[str, dict]:
@@ -827,7 +841,8 @@ def load_search(folder: Path, searched: list[str]) -> dict[str, dict]:
         data = json.loads((folder / PENDING_FILE).read_text(encoding="utf-8"))
         return {k: {"from": datetime.fromisoformat(v["from"]), "to": datetime.fromisoformat(v["to"]),
                     "probe": bool(v["probe"]), "pages": int(v["pages"]), "head": int(v["head"]),
-                    "ended": bool(v["ended"]), "cut": bool(v["cut"]), "ids": [str(i) for i in v["ids"]]}
+                    "ended": bool(v["ended"]), "cut": bool(v["cut"]), "at": str(v.get("at") or ""),
+                    "ids": [str(i) for i in v["ids"]]}
                 for k, v in data.items() if k in searched}
     except (OSError, *BAD_ITEM):
         return {}
@@ -1402,7 +1417,8 @@ def suggestions(con, now, phrases: list[str], blocked) -> list[dict]:
     start = stamp(now - timedelta(days=SUGGEST_DAYS))
     keep_start = stamp(now - timedelta(days=SUGGEST_KEEP_DAYS))
     end = stamp(now)
-    squash = lambda text: re.sub(r"[\W_]+", "", text.casefold())  # the tag "outlawcountry" is the phrase "outlaw country"
+    squash = (lambda text: re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())) if SUGGEST_SQUASH \
+        else str.casefold  # the tag "outlawcountry" is the phrase "outlaw country"
     phrase_keys = [squash(phrase) for phrase in phrases]
     rows = con.execute(
         "SELECT term, COUNT(DISTINCT CASE WHEN anomaly = 1 THEN channel_id END), "
@@ -2155,6 +2171,11 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
             memory, weights = search_memory(con)
             last = con.execute("SELECT max(run_at) FROM runs WHERE complete = 1").fetchone()[0]
             before = searches_today(con, now)
+            newest = con.execute("SELECT max(run_at) FROM runs").fetchone()[0] or ""
+            saved = [k for k, v in resumed.items() if v["at"] and v["at"] <= newest]  # a saved run has them in the table already
+            if saved:
+                log.info("Файл %s остался от сохранённого запуска: его страницы не беру (фраз %d)", PENDING_FILE, len(saved))
+                resumed = {k: v for k, v in resumed.items() if k not in saved}
         new_phrase = any(keyword not in memory for keyword in searched)
         if last and not new_phrase and now - datetime.fromisoformat(last) < timedelta(hours=RUN_EVERY_HOURS):
             log.info("Ничего делать не нужно: полный поиск уже был %.1f ч назад, "
@@ -2167,7 +2188,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
     found_by: dict[str, dict[str, None]] = {}
     video_ids: dict[str, None] = {}
     windows, let_go = {}, {}
-    stage = {"pages": Counter(), "head": {}, "exhausted": set(), "cut": set()}
+    stage = {"pages": Counter(), "head": {}, "exhausted": set(), "cut": set(), "at": {}}  # "at": when its first page was bought
     complete, quota_hit, stale = True, False, False
     search_error, failed_index = None, 0
     search_requests = 0
@@ -2186,10 +2207,12 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
             stage["cut"].add(keyword)
         found_by[keyword] = dict.fromkeys(v["ids"])
         video_ids.update(found_by[keyword])
-        search_requests += v["pages"]
+        stage["at"][keyword] = v["at"]
+        search_requests += v["pages"] if same_quota_day(v["at"], now) else 0  # pages of an earlier quota day cost today nothing
     if resumed:
         log.warning("Ничего делать не нужно: прошлый запуск не успел сохранить поиск, беру его страницы "
-                    "(фраз %d, видео %d, поисков %d) и не ищу их заново", len(resumed), len(video_ids), search_requests)
+                    "(фраз %d, видео %d, поисков %d) и не ищу их заново", len(resumed), len(video_ids),
+                    sum(v["pages"] for v in resumed.values()))
 
     def read_page(keyword, index):
         nonlocal search_error, failed_index, complete, quota_hit, search_requests
@@ -2209,6 +2232,7 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
             return False
         search_requests += 1  # only a whole answer spent a search: a refused call did not
         stage["pages"][keyword] += 1
+        stage["at"].setdefault(keyword, stamp(now))
         tokens[keyword] = token
         if stage["pages"][keyword] == 1:
             stage["head"][keyword] = len(ids)
@@ -2398,7 +2422,10 @@ def run(keywords: list[str], blacklist: list[str], folder: Path, now: datetime,
             con.execute("DELETE FROM suggest_hits WHERE run_at < ?",
                         (stamp(now - timedelta(days=SUGGEST_KEEP_DAYS)),))
         if PENDING_FILE:
-            (folder / PENDING_FILE).unlink(missing_ok=True)  # saved: nothing left to resume
+            try:
+                (folder / PENDING_FILE).unlink(missing_ok=True)  # saved: nothing left to resume
+            except OSError:  # Windows: a held file must not kill a saved run; the next run sees the run in the table and skips the file
+                pass
 
         tagged = sum(bool(candidate_terms(v)) for v in qualified.values())
         tag_share = tagged / len(qualified) if qualified else 0.0
diff --git a/test_finder.py b/test_finder.py
index 9c4f4e3..e8e61b4 100644
--- a/test_finder.py
+++ b/test_finder.py
@@ -7151,6 +7151,34 @@ class SuggestionsTests(unittest.TestCase):
         self.assertEqual(got[0]["example_url"], "https://example.test/a1-new")
 
 
+class SuggestionSpellingTest(unittest.TestCase):
+    """G2 (a tag that spells a phrase without spaces is not offered) x the Unicode forms a tag can come in."""
+
+    def test_a_tag_in_another_unicode_form_of_an_existing_phrase_is_not_offered(self):
+        con = database()
+        self.addCleanup(con.close)
+        run_at = "2026-10-09T12:00:00+00:00"
+        tags = ("cafe\u0301 lofi", "caf\u00e9 lofi", "\uff4c\uff4f\uff46\uff49 beats", "red dirt")  # decomposed, composed, full-width
+        for tag in tags:
+            for channel in ("a1", "a2"):
+                hit(con, run_at, tag, channel, 1)
+        got = finder.suggestions(con, datetime.fromisoformat(run_at), ["caf\u00e9 lofi", "lofi beats"], lambda term: False)
+        self.assertEqual([row["term"] for row in got], ["red dirt"])
+
+    def test_with_the_squash_off_a_tag_without_spaces_is_offered_again(self):
+        con = database()
+        self.addCleanup(con.close)
+        run_at = "2026-10-09T12:00:00+00:00"
+        for tag in ("outlawcountry", "outlaw"):
+            for channel in ("a1", "a2"):
+                hit(con, run_at, tag, channel, 1)
+        args = (con, datetime.fromisoformat(run_at), ["outlaw country"], lambda term: False)
+        self.assertEqual(finder.suggestions(*args), [])
+        with mock.patch.object(finder, "SUGGEST_SQUASH", False):
+            got = finder.suggestions(*args)
+        self.assertEqual([row["term"] for row in got], ["outlawcountry"])  # "outlaw" is still a part of the phrase
+
+
 class SuggestSheetTests(unittest.TestCase):
     def test_writes_date_after_term_and_formats_share_as_percent(self):
         con = database()
@@ -7397,6 +7425,130 @@ class ResumeSearchTest(RunCase):
             self.run_finder(["a"], NOW + timedelta(hours=1))
         self.assertEqual(self.searches(), ["a"])
 
+    def run_while_the_file_is_held(self, now):
+        """Windows: a virus scanner or a sync client can hold pending_search.json, and its .tmp, for a moment."""
+        unlink = Path.unlink
+
+        def held(path, *args, **kwargs):
+            if path.name.startswith(finder.PENDING_FILE):
+                raise PermissionError(13, "The process cannot access the file")
+            return unlink(path, *args, **kwargs)
+
+        with mock.patch.object(Path, "unlink", held):
+            return self.run_finder(["a"], now)
+
+    def test_a_file_held_by_another_process_does_not_kill_the_run(self):
+        self.fake.search = {("a", None): search_page(["v_new"])}
+        stats = self.run_while_the_file_is_held(NOW)
+        self.assertEqual((stats["keywords"], self.funnel()["a"]["found"]), (1, 1))  # the run is saved
+        self.assertTrue((self.folder / finder.PENDING_FILE).exists())  # the file it could not delete
+
+    def test_a_file_left_by_a_saved_run_is_not_read_again(self):
+        self.fake.search = {("a", None): search_page(["v_new"])}
+        self.run_while_the_file_is_held(NOW)
+        first = self.funnel()["a"]
+        self.fake.calls.clear()
+        self.run_finder(["a"], NOW + timedelta(days=8))  # the next window is due: the probe found one video in 30 days
+        self.assertEqual(self.searches(), ["a"])  # a new window, not the saved one again
+        newest = self.query("SELECT * FROM funnel WHERE keyword = 'a' ORDER BY run_at DESC LIMIT 1")[0]
+        self.assertGreaterEqual(newest["window_from"], first["window_to"])  # the phrase went on, not back
+
+    def test_a_file_left_by_a_saved_run_that_resumed_it_is_not_read_again_either(self):
+        self.fake.search = {("a", None): search_page(["v_new"])}
+        self.search_then_die(http_error(503, "backendError"))
+        self.run_while_the_file_is_held(NOW + timedelta(hours=1))  # saves the pages of the dead run; the file stays
+        first = self.funnel()["a"]
+        self.fake.calls.clear()
+        self.run_finder(["a"], NOW + timedelta(days=8))
+        self.assertEqual(self.searches(), ["a"])
+        newest = self.query("SELECT * FROM funnel WHERE keyword = 'a' ORDER BY run_at DESC LIMIT 1")[0]
+        self.assertGreaterEqual(newest["window_from"], first["window_to"])
+
+
+class ResumedPagesBudgetTest(RunCase):
+    """W1 (pending_search.json) x Q5 (the quota day is a Pacific day): pages a dead run bought count against the budget
+    of the run that uses them only while they belong to the same quota day."""
+
+    def die_after_the_searches(self, keywords, now=NOW):
+        inner = self.fake
+
+        def broken(endpoint, **params):
+            if endpoint == "videos":
+                raise http_error(503, "backendError")
+            return inner(endpoint, **params)
+
+        with mock.patch.object(finder, "api", broken), self.assertRaises(Exception):
+            finder.run(list(keywords), [], self.folder, now)
+
+    def setUp(self):
+        super().setUp()
+        self.fake.search = {("a", None): search_page(["v_new"]), ("b", None): search_page(["v_young"]),
+                            ("c", None): search_page([])}
+
+    def test_pages_bought_on_the_same_quota_day_are_charged_to_the_run_that_uses_them(self):
+        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
+            self.die_after_the_searches(("a", "b"))
+        self.fake.calls.clear()
+        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
+            self.run_finder(["a", "b", "c"], NOW + timedelta(hours=1))
+        self.assertEqual(self.searches(), [])  # the day's two searches are the dead run's: none left for "c"
+
+    def test_pages_bought_on_an_earlier_quota_day_cost_the_new_day_nothing(self):
+        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
+            self.die_after_the_searches(("a", "b"))
+        self.fake.calls.clear()
+        later = NOW + timedelta(days=1)  # 03:00 UTC: the next day in Pacific time too (the day turns at 07:00 UTC)
+        self.assertNotEqual(finder.quota_day_start(later), finder.quota_day_start(NOW))
+        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
+            self.run_finder(["a", "b", "c"], later)
+        self.assertEqual(self.searches(), ["c"])  # the budget of the new day is whole
+
+    def test_with_the_rolling_day_the_pages_count_for_24_hours(self):
+        for hours, expected in ((23, []), (25, ["c"])):
+            with self.subTest(hours=hours):
+                self.tearDown_folder()
+                with mock.patch.object(finder, "PACIFIC_QUOTA_DAY", False), mock.patch.object(finder, "SEARCH_BUDGET", 2):
+                    self.die_after_the_searches(("a", "b"))
+                    self.fake.calls.clear()
+                    self.run_finder(["a", "b", "c"], NOW + timedelta(hours=hours))
+                self.assertEqual(self.searches(), expected)
+
+    def tearDown_folder(self):
+        """A clean folder for the next sub test."""
+        for path in self.folder.iterdir():
+            path.unlink()
+
+    def test_a_file_of_an_older_version_without_the_time_counts_as_today(self):
+        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
+            self.die_after_the_searches(("a", "b"))
+        path = self.folder / finder.PENDING_FILE
+        data = json.loads(path.read_text(encoding="utf-8"))
+        for visit in data.values():
+            del visit["at"]
+        path.write_text(json.dumps(data), encoding="utf-8")
+        self.fake.calls.clear()
+        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
+            self.run_finder(["a", "b", "c"], NOW + timedelta(days=1))
+        self.assertEqual(self.searches(), [])  # unknown: the safe side
+
+    def test_a_phrase_searched_by_the_resumed_run_carries_its_own_time_into_the_file(self):
+        with mock.patch.object(finder, "SEARCH_BUDGET", 2):
+            self.die_after_the_searches(("a", "b"))
+        later = NOW + timedelta(days=1)
+        inner = self.fake
+
+        def dies_after_c(endpoint, **params):
+            if endpoint == "videos":
+                raise http_error(503, "backendError")
+            return inner(endpoint, **params)
+
+        with mock.patch.object(finder, "api", dies_after_c), mock.patch.object(finder, "SEARCH_BUDGET", 3), \
+                self.assertRaises(Exception):
+            finder.run(["a", "b", "c"], [], self.folder, later)
+        data = json.loads((self.folder / finder.PENDING_FILE).read_text(encoding="utf-8"))
+        self.assertEqual({k: v["at"] for k, v in data.items()},
+                         {"a": finder.stamp(NOW), "b": finder.stamp(NOW), "c": finder.stamp(later)})
+
 
 if __name__ == "__main__":
     unittest.main()
```
