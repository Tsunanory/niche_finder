# Graph Report - .  (2026-10-10)

## Corpus Check
- 49 files · ~125,183 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1330 nodes · 3042 edges · 69 communities (53 shown, 16 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 138 edges (avg confidence: 0.85)
- Token cost: 399,015 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_Big-channel tests|Big-channel tests]]
- [[_COMMUNITY_Lists and sheet tests|Lists and sheet tests]]
- [[_COMMUNITY_Reference spec (arena)|Reference spec (arena)]]
- [[_COMMUNITY_API error tests|API error tests]]
- [[_COMMUNITY_Crawl tests|Crawl tests]]
- [[_COMMUNITY_Workbook and window tests|Workbook and window tests]]
- [[_COMMUNITY_Funnel run tests|Funnel run tests]]
- [[_COMMUNITY_Classify tests|Classify tests]]
- [[_COMMUNITY_T7 dispatch record|T7 dispatch record]]
- [[_COMMUNITY_check_windows script|check_windows script]]
- [[_COMMUNITY_Finder scoring and cursor|Finder scoring and cursor]]
- [[_COMMUNITY_TA parsing tests|TA parsing tests]]
- [[_COMMUNITY_Banned-channel run tests|Banned-channel run tests]]
- [[_COMMUNITY_Crawl and channel checks|Crawl and channel checks]]
- [[_COMMUNITY_MVP and v2.1 plan rules|MVP and v2.1 plan rules]]
- [[_COMMUNITY_End-to-end cursor test|End-to-end cursor test]]
- [[_COMMUNITY_Age, label, term tests|Age, label, term tests]]
- [[_COMMUNITY_Anomaly rows and DB|Anomaly rows and DB]]
- [[_COMMUNITY_Finder main and tags|Finder main and tags]]
- [[_COMMUNITY_Research limits and budget|Research limits and budget]]
- [[_COMMUNITY_Owner decisions 2026-10|Owner decisions 2026-10]]
- [[_COMMUNITY_Arch-anomaly and funnel rows|Arch-anomaly and funnel rows]]
- [[_COMMUNITY_Phrase book tests|Phrase book tests]]
- [[_COMMUNITY_Cursor-after tests|Cursor-after tests]]
- [[_COMMUNITY_TA blacklist and tags|TA blacklist and tags]]
- [[_COMMUNITY_Phrases tab and migration|Phrases tab and migration]]
- [[_COMMUNITY_Lists date migration|Lists date migration]]
- [[_COMMUNITY_Funnel rows tests|Funnel rows tests]]
- [[_COMMUNITY_API errors and featured|API errors and featured]]
- [[_COMMUNITY_Refresh tests|Refresh tests]]
- [[_COMMUNITY_Suggestions tests|Suggestions tests]]
- [[_COMMUNITY_Tag list loading|Tag list loading]]
- [[_COMMUNITY_Log record tests|Log record tests]]
- [[_COMMUNITY_Arena task index|Arena task index]]
- [[_COMMUNITY_Quota and cursor design|Quota and cursor design]]
- [[_COMMUNITY_Cursor search plan|Cursor search plan]]
- [[_COMMUNITY_Planner invariant tests|Planner invariant tests]]
- [[_COMMUNITY_Planner part and T0 rules|Planner part and T0 rules]]
- [[_COMMUNITY_Search budget, wide phrases|Search budget, wide phrases]]
- [[_COMMUNITY_Sheets push and lists|Sheets push and lists]]
- [[_COMMUNITY_Anomaly and crawl concepts|Anomaly and crawl concepts]]
- [[_COMMUNITY_Project files and TDD rules|Project files and TDD rules]]
- [[_COMMUNITY_Video classify, big channels|Video classify, big channels]]
- [[_COMMUNITY_MVP pipeline and API key|MVP pipeline and API key]]
- [[_COMMUNITY_Four tabs, long uploads|Four tabs, long uploads]]
- [[_COMMUNITY_Plan-visits tests|Plan-visits tests]]
- [[_COMMUNITY_Deploy and integration|Deploy and integration]]
- [[_COMMUNITY_Rejected search ideas|Rejected search ideas]]
- [[_COMMUNITY_Apps Script tests|Apps Script tests]]
- [[_COMMUNITY_Tab tests|Tab tests]]
- [[_COMMUNITY_Phrase suggestions|Phrase suggestions]]
- [[_COMMUNITY_No-op and quota tests|No-op and quota tests]]
- [[_COMMUNITY_Sheets push tests|Sheets push tests]]
- [[_COMMUNITY_Channel blacklist v5|Channel blacklist v5]]
- [[_COMMUNITY_Arch-anomaly tests|Arch-anomaly tests]]
- [[_COMMUNITY_White-list rank tests|White-list rank tests]]
- [[_COMMUNITY_Shipped-files tests|Shipped-files tests]]
- [[_COMMUNITY_Deploy to bee|Deploy to bee]]
- [[_COMMUNITY_Key-score tests|Key-score tests]]
- [[_COMMUNITY_Norm tests|Norm tests]]
- [[_COMMUNITY_Task interfaces, worktrees|Task interfaces, worktrees]]
- [[_COMMUNITY_Featured-channel tests|Featured-channel tests]]
- [[_COMMUNITY_Channel-key tests|Channel-key tests]]
- [[_COMMUNITY_Phrase-word tests|Phrase-word tests]]
- [[_COMMUNITY_Topic-estimate tests|Topic-estimate tests]]
- [[_COMMUNITY_Minor cluster 65|Minor cluster 65]]
- [[_COMMUNITY_Minor cluster 66|Minor cluster 66]]
- [[_COMMUNITY_Minor cluster 67|Minor cluster 67]]

## God Nodes (most connected - your core abstractions)
1. `FakeAPI` - 72 edges
2. `video()` - 56 edges
3. `CrawlTest` - 52 edges
4. `url()` - 51 edges
5. `ta_list()` - 50 edges
6. `page()` - 44 edges
7. `search_page()` - 39 edges
8. `ago()` - 37 edges
9. `channel()` - 32 edges
10. `MainTest` - 31 edges

## Surprising Connections (you probably didn't know these)
- `00-CONTEXT.md shared project context` --references--> `blacklist_channels.txt channel black list`  [INFERRED]
  arena_champ/00-CONTEXT.md → blacklist_channels.txt
- `Keyword black list purpose` --references--> `finder.py`  [INFERRED]
  blacklist.txt → arena_champ/00-CONTEXT.md
- `Broad phrases relax, 60s, 50s, 70s` --conceptually_related_to--> `Wide vs narrow phrase`  [INFERRED]
  keywords.txt → docs/2026-10-09-search-cursor-arena-winner.md
- `YouTube API quota split since 2026-06-01` --conceptually_related_to--> `Search budget (SEARCH_BUDGET = 100)`  [INFERRED]
  research/2026-10-06-tools-limits-complexity.md → docs/2026-10-09-search-cursor-arena-winner.md
- `check_windows.py` --conceptually_related_to--> `API search is incomplete`  [INFERRED]
  docs/2026-10-09-search-cursor-arena-winner.md → research/2026-10-06-tools-limits-complexity.md

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Spec code parts pasted by T0 and swapped by T7** — arena_champ_t0_finder_core_marker_blocks, arena_champ_t1_planner_part_planner, arena_champ_t2_scores_and_funnel_rows_part_scores, arena_champ_t3_phrase_book_and_scorecard_part_book [EXTRACTED 1.00]
- **Дата добавления in every tab** — arena_champ_00_context_added_date, arena_champ_t0_finder_core_anomaly_date, arena_champ_t3_phrase_book_and_scorecard_phrase_sheet_of, arena_champ_t4_phrase_suggestions_suggest_sheet_of, arena_champ_t8_lists_dates_apps_script_date_fill [EXTRACTED 1.00]
- **Guards that protect search quota** — arena_champ_00_context_no_real_api, arena_champ_t5_check_windows_yes_safety, arena_champ_t4_phrase_suggestions_no_auto_add, dispatch_protocol_project_limits [INFERRED 0.75]
- **Cursor search mechanism: cursor, window, probe, queue, catch-up under one budget** — docs_2026_10_09_search_cursor_arena_winner_cursor, docs_2026_10_09_search_cursor_arena_winner_window, docs_2026_10_09_search_cursor_arena_winner_probe, docs_2026_10_09_search_cursor_arena_winner_queue, docs_2026_10_09_search_cursor_arena_winner_catch_up, docs_2026_10_09_search_cursor_arena_winner_search_budget [EXTRACTED 1.00]
- **Lists that filter or rank candidate channels** — plans_2026_10_07_niche_finder_v2_table_keyword_blacklist, plans_2026_10_07_niche_finder_v2_2_ta_blacklist_ta_blacklist, plans_2026_10_08_niche_finder_v5_channel_blacklist_channel_blacklist, plans_2026_10_08_niche_finder_v3_crawl_white_list [INFERRED 0.85]
- **Owner lists synced through the «Списки» tab** — niche_finder_keywords_document, niche_finder_tags_ta_document, niche_finder_tags_white_document, plans_2026_10_08_niche_finder_v3_crawl_lists_tab, plans_2026_10_08_niche_finder_v5_channel_blacklist_lists_column [INFERRED 0.85]

## Communities (69 total, 16 thin omitted)

### Community 0 - "Big-channel tests"
Cohesion: 0.05
Nodes (25): ago(), BigChannelsTest, candidate(), channel(), CheckChannelTest, CrawlCreditTest, CursorRunMatrixTests, dated() (+17 more)

### Community 1 - "Lists and sheet tests"
Cohesion: 0.06
Nodes (22): layout(), ListsTest, padded(), The workbook's active tab and each sheet's column widths., A row read back from the workbook, with its empty trailing cells (not written) a, Base of the run() tests: a temp folder and a fake API with a few channels. Has n, Snapshots of the run NOW written straight to the database. A row is (channel id,, The rows of the workbook's anomaly tab `number` (1 to 4), the newest run's. (+14 more)

### Community 2 - "Reference spec (arena)"
Cohesion: 0.06
Nodes (52): age_bucket(), arch_base(), catch_up_days(), chance(), channel_lines(), cursor_after(), funnel_rows(), growth() (+44 more)

### Community 3 - "API error tests"
Cohesion: 0.05
Nodes (9): ApiTest, ErrorReasonTest, http_error(), HTTPError, MainTest, An HTTPError that closes its body when it goes: newer Pythons warn about the unc, An HTTPError as the API sends it; `limit` is the quota_limit that Google names i, Runs main() expecting exit code 1; returns the (level number, text) of what it l (+1 more)

### Community 4 - "Crawl tests"
Cohesion: 0.13
Nodes (5): CrawlTest, The walk through "featured channels" after the search. C_seed is found by the se, Channel C_<name>, `age` days old, with one upload u_<name>., seed features K1, K1 features K2, and so on: young music channels., Channel C_<name>, created 400 days ago, with two long uploads: one 5 days old an

### Community 5 - "Workbook and window tests"
Cohesion: 0.07
Nodes (12): Path, AddedDateWorkbookTest, CursorWorkbookContractTest, HoursSinceOkTest, PrepareTest, Sheet names with their rows as Python values (the writer's output, read back wit, read_xlsx(), ReadLinesTest (+4 more)

### Community 6 - "Funnel run tests"
Cohesion: 0.09
Nodes (5): FunnelTest, Keywords a, b, c where searching b raises `error`. Returns (stats, the warnings', At most one complete run per 20 hours; an incomplete run does not count, so the, RecentRunTest, RunTest

### Community 7 - "Classify tests"
Cohesion: 0.10
Nodes (10): classify(), ClassifyTest, EnrichmentTest, A videos.list item; `category` is its categoryId ("10" is music), left out when, The black list of TA in classify_videos: bucket "ta" after the keyword list, bef, Optional API fields can be missing in real responses; one odd item must not cras, TaClassifyTest, top() (+2 more)

### Community 8 - "T7 dispatch record"
Cohesion: 0.06
Nodes (34): base, blockers, branch, branch_created, dependencies, head, history, integration_started (+26 more)

### Community 9 - "check_windows script"
Cohesion: 0.15
Nodes (12): load_api_key(), main(), parse_args(), query_note(), Manually compare one multi-day YouTube search with its daily searches., read_query(), report(), CheckWindowsTest (+4 more)

### Community 10 - "Finder scoring and cursor"
Cohesion: 0.08
Nodes (31): catch_up_days(), channel_lines(), cursor_after(), fresh_totals(), growth(), key_score(), label(), next_window() (+23 more)

### Community 11 - "TA parsing tests"
Cohesion: 0.12
Nodes (6): ParseTaTest, The black list of TA in run(): its funnel column, the channels it flags and the, A black list of TA as parse_ta makes it from the rule lines behind the tags of t, ta_list(), TaHitTest, TaRunTest

### Community 12 - "Banned-channel run tests"
Cohesion: 0.13
Nodes (4): BannedRunTest, OldChannelTest, The black list of channels in the main stage of run(): `banned` holds the raw en, The search stage checks an old channel (created 90 days ago or more) too: it fit

### Community 13 - "Crawl and channel checks"
Cohesion: 0.14
Nodes (23): Counter, datetime, check_channel(), crawl(), hours_since_ok(), known_channel_stored(), long_uploads(), plan_visits() (+15 more)

### Community 14 - "MVP and v2.1 plan rules"
Cohesion: 0.11
Nodes (25): 20-hour run rule (RUN_EVERY_HOURS), report.html with NEW badge, Niche Finder v2.1 plan (Russian Excel table), Excel file-lock tolerance, Owner spec (verbatim requirements), RUN_EVERY_HOURS = 20 rule (R10), Write order: DB commit, last_ok.txt, workbook, One sheet per run (MAX_RUN_SHEETS = 90) (+17 more)

### Community 15 - "End-to-end cursor test"
Cohesion: 0.18
Nodes (6): api_time(), CursorEndToEndTest, db_rows(), FakeYouTube, FakeYouTubeTest, simulated_runs()

### Community 16 - "Age, label, term tests"
Cohesion: 0.09
Nodes (11): AgeAndLabelTest, CandidateTermsTests, DateAwareSearchFakeTest, ExcelLockTest, LogLevelNamesTest, PagesWantedTests, ParseDurationTest, planner_videos_in() (+3 more)

### Community 17 - "Anomaly rows and DB"
Cohesion: 0.10
Nodes (21): Connection, age_days(), anomaly_row(), is_old(), log_scorecard(), prepare(), Build the suggestions tab rows and display widths., Log the scorecard; a reporting failure is a warning and never fails the run. (+13 more)

### Community 18 - "Finder main and tags"
Cohesion: 0.14
Nodes (20): candidate_terms(), _clean_tag(), log_spend(), main(), pages_wanted(), parse_ta(), Daily YouTube anomaly finder: music channels that already post videos of 20 minu, Return usable normalized tags from one video. (+12 more)

### Community 19 - "Research limits and budget"
Cohesion: 0.14
Nodes (20): No LLM calls in scheduled jobs, 30-day row retention, Search budget: 5 pages per keyword, shuffled order, Algrow, API search is incomplete, Apify grow_media/youtube-search-api, YouTube anomalies: tools, limits, complexity (research), Google developer policy rules (+12 more)

### Community 20 - "Owner decisions 2026-10"
Cohesion: 0.13
Nodes (19): Дата добавления column in every tab, key_score per phrase, Owner decisions of 2026-10-09 (6a), Tab Фразы (27 columns), total_est column cut, Дата добавления in anomaly tabs, run() cursor rewrite, cursor_after (+11 more)

### Community 21 - "Arch-anomaly and funnel rows"
Cohesion: 0.11
Nodes (19): age_bucket(), arch_base(), chance(), funnel_rows(), holds_words(), is_archanomaly(), norms(), phrase_words() (+11 more)

### Community 22 - "Phrase book tests"
Cohesion: 0.18
Nodes (3): book_add_row(), BookTest, MigrationTest

### Community 24 - "TA blacklist and tags"
Cohesion: 0.16
Nodes (18): Tag block format: [Tag], страна:, язык:, words, Country tags: India, Pakistan, Indonesia, Philippines, Nigeria, tags_ta.txt (black list of TA tag breakdown), ASMR added to keyword blacklist, blacklist_ta.txt line kinds, Bucket precedence: blacklisted > ta > live_or_bad > duration, API call counter and spend line, Channel profile country is not a filter (R16) (+10 more)

### Community 25 - "Phrases tab and migration"
Cohesion: 0.18
Nodes (17): Archanomaly, Crawl credit to root phrases, FUNNEL_V5 columns and video_views table, key_score, «Фразы» tab (26 columns), «Итоги 1-9» log lines, Additive DB migration and one-constant switches (ideas 262-263), Archanomaly definitions (section 3) (+9 more)

### Community 26 - "Lists date migration"
Cohesion: 0.19
Nodes (17): Apps Script update (sheets_webhook.gs), «Списки» date migration, tags_white.txt (white list of TA tag breakdown), Tag order is priority, Tags США, Германия, Франция, Apps Script lists update (LISTS_KEYS white), CRAWL_DEPTH = 4 and UNITS_PER_RUN = 8000, Crawl priority queue (rank, not young, depth) (+9 more)

### Community 28 - "API errors and featured"
Cohesion: 0.16
Nodes (16): Exception, api(), error_reason(), featured_channels(), is_refusal(), note_refusal(), playlist_channels(), The ids of the channels this channel features in its channel sections, in order, (+8 more)

### Community 29 - "Refresh tests"
Cohesion: 0.18
Nodes (3): Every working run checks again the stored channels that are still young (or old, RefreshTest, search_page()

### Community 30 - "Suggestions tests"
Cohesion: 0.24
Nodes (5): database(), hit(), RealisticSuggestionsTests, SuggestionsTests, SuggestSheetTests

### Community 31 - "Tag list loading"
Cohesion: 0.15
Nodes (14): channel_key(), expand_tags(), file_lists(), load_lists(), pick_tags(), A tag as people type it: case, spacing and ё/е do not matter., What each tag of the black list of TA stands for, by tag_key: (title, rule lines, The rule lines behind the tags, each once and in order, and the tags that have n (+6 more)

### Community 32 - "Log record tests"
Cohesion: 0.20
Nodes (3): The records of the "finder" logger while it is in a `with`, like assertLogs, but, Records, ResolveChannelsTest

### Community 33 - "Arena task index"
Cohesion: 0.31
Nodes (14): 00-CONTEXT.md shared project context, Search-cursor arena winner spec, README arena_champ index, T0 task: cursor inside finder.py, T1 task: planner review, T2 task: scores and funnel rows, T3 task: phrase book and scorecard, T4 task: phrase suggestions (+6 more)

### Community 34 - "Quota and cursor design"
Cohesion: 0.18
Nodes (13): Never call real YouTube API rule, Old day-by-day search (replaced), Search cursor design, YouTube search quota 100 per day, Do not run old finder.py on bee before deploy, holds_words and phrase_words, topic_end on-topic estimate, No auto-adding phrases rule (+5 more)

### Community 35 - "Cursor search plan"
Cohesion: 0.22
Nodes (13): Catch-up reading, check_windows.py, Phrase cursor, Cursor search plan: how to spend 100 searches a day, Unverified assumptions about Google, Index lag (INDEX_LAG_HOURS = 48), Probe (first read of a new phrase), Longest-waiting-first queue (+5 more)

### Community 36 - "Planner invariant tests"
Cohesion: 0.24
Nodes (4): planner_planned_visit(), planner_seeded_world(), PlannerInvariantTests, WalkSimulationTests

### Community 37 - "Planner part and T0 rules"
Cohesion: 0.27
Nodes (12): spec_reference.py, Marker blocks for pasted spec code, T0-FIX comment rule, next_window, pages_wanted, part_planner.py, plan_visits, Planner review checklist (+4 more)

### Community 38 - "Search budget, wide phrases"
Cohesion: 0.18
Nodes (12): Second page for wide phrases (DEEP_PAGES), Search budget (SEARCH_BUDGET = 100), search_page, Non-search unit cost model, Wide vs narrow phrase, SEARCH_BUDGET constant (idea 55), Crowd mode for wide phrases (idea 39), Search quota expectation after deploy (+4 more)

### Community 39 - "Sheets push and lists"
Cohesion: 0.17
Nodes (12): cached_lists(), clean_cells(), pull_lists(), push_sheets(), A cell for Google Sheets, which reads text like a typed entry: a link becomes a, POST to the Apps Script web app and return its answer; on a network error None a, Mirror the workbook into the shared Google Sheet through its Apps Script web app, The entries of a list: text, stripped, without blank cells and # comments. (+4 more)

### Community 40 - "Anomaly and crawl concepts"
Cohesion: 0.20
Nodes (11): Anomaly definition (young fast-growing music channel), Arch-anomaly flag, Featured-channel crawl, crawl 5-tuple seeds and credit, Date-aware FakeAPI search, Planner invariants property test, is_archanomaly and chance, Eight e2e owner promises (+3 more)

### Community 41 - "Project files and TDD rules"
Cohesion: 0.22
Nodes (11): finder.py, sheets_webhook.gs Apps Script, TDD and ponytail working rules, test_finder.py, Old tests rewritten to new behaviour, prepare_v5 migration, Tab Списки, New Списки layout (11 columns) (+3 more)

### Community 42 - "Video classify, big channels"
Cohesion: 0.24
Nodes (11): big_channels(), classify_videos(), parse_duration(), True when the black list names a language tag (or its region), a script or a wor, Where the text belongs on the white list `white`, a list of (title, parsed rules, Every video that parsed, by id, with its bucket: blacklisted, ta, live_or_bad, t, The channels that can be anomalies, and the ids of those the black list of TA fl, What the uploads say about their channel. {"ta": True} when any of them, whateve (+3 more)

### Community 43 - "MVP pipeline and API key"
Cohesion: 0.24
Nodes (11): Anomaly definition: 1000+ subs and oldest public video under 90 days, API key only in X-Goog-Api-Key header, Niche Finder MVP plan (Option 1, free), finder.py single stdlib module, Per-item BAD_ITEM guard, Oldest-video check via uploads playlist, API pipeline: search, videos, channels, playlistItems, SQLite, report, Ponytail minimal-code constraint (+3 more)

### Community 44 - "Four tabs, long uploads"
Cohesion: 0.27
Nodes (11): snapshots source and white columns, prepare(), check_channel, niche_finder v4 plan (four anomaly tabs), Four anomaly tabs (ANOMALY_TABS), LONG_PLAYLISTS counter and UULF alarm, long_uploads, Long video definition, snapshots videos and oldest_at columns (+3 more)

### Community 46 - "Deploy and integration"
Cohesion: 0.24
Nodes (10): docs/cursor-deploy.md, cursor/integration branch, Verification step list, Date fill rules, sheets_webhook.test.js, Safe migration with backup tab, readLists, Release archive with SHA-256 manifest (+2 more)

### Community 47 - "Rejected search ideas"
Cohesion: 0.27
Nodes (10): Options considered and not taken, Bandit / Thompson sampling (idea 73, rejected), Bookmark/cursor per phrase (idea 1), Merging phrases with | (idea 202, rejected), Queue by overdueness (idea 18), Query tricks: OR, minus words, order, quotes (section 5), Random N phrases a day (idea 71, rejected), Planning and scheduling ideas (section 1) (+2 more)

### Community 48 - "Apps Script tests"
Cohesion: 0.20
Nodes (4): assert, fs, source, vm

### Community 49 - "Tab tests"
Cohesion: 0.31
Nodes (3): Which of the four anomaly tabs a snapshot belongs to: the age of the channel aga, The numbers (1 to 4) of the tabs for a channel created `age` days (and `seconds`, TabsTest

### Community 50 - "Phrase suggestions"
Cohesion: 0.25
Nodes (9): classify_videos extended keys, candidate_terms (tag normalisation), part_suggest.py, suggest_hits table, suggest_rows, suggest_sheet_of (Подсказки tab), suggestions, Tags only, title n-grams later (+1 more)

### Community 53 - "Channel blacklist v5"
Cohesion: 0.46
Nodes (8): Black list of channels, channel_key, niche_finder v5 plan (channel black list, star), blacklist_channels.txt fallback, gagatimerhymes channel (first entry), «Списки» column E: channel black list, resolve_channels, Where the channel ban acts

### Community 55 - "White-list rank tests"
Cohesion: 0.25
Nodes (3): A white list as run() gets it: (title, parsed rules) in priority order, from (ti, white_list(), WhiteRankTest

### Community 57 - "Deploy to bee"
Cohesion: 0.38
Nodes (7): Backup and rollback, bee (Windows 11 PC, Python 3.12), Update on bee (cursor deploy), Python update steps, Offline unit test run (test_finder, test_check_windows, test_e2e_cursor), Deployment to bee via Task Scheduler, Deployment checklist for bee

### Community 60 - "Task interfaces, worktrees"
Cohesion: 0.40
Nodes (6): Task interfaces table, Task file ownership and branches, Worktree rules, search_page, NEEDS_CURSOR skip decorator, Luna executors per task chat

## Knowledge Gaps
- **73 isolated node(s):** `task`, `status`, `branch`, `worktree`, `head` (+68 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **16 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `MainTest` connect `API error tests` to `Age, label, term tests`?**
  _High betweenness centrality (0.038) - this node is a cross-community bridge._
- **Why does `CrawlTest` connect `Crawl tests` to `Age, label, term tests`, `Lists and sheet tests`, `Refresh tests`, `Funnel run tests`?**
  _High betweenness centrality (0.032) - this node is a cross-community bridge._
- **Why does `FakeAPI` connect `Big-channel tests` to `Log record tests`, `Lists and sheet tests`, `API error tests`, `Crawl tests`, `Classify tests`, `TA parsing tests`, `Banned-channel run tests`, `Age, label, term tests`, `Featured-channel tests`, `Refresh tests`?**
  _High betweenness centrality (0.031) - this node is a cross-community bridge._
- **What connects `task`, `status`, `branch` to the rest of the system?**
  _234 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Big-channel tests` be split into smaller, more focused modules?**
  _Cohesion score 0.053077058719802506 - nodes in this community are weakly interconnected._
- **Should `Lists and sheet tests` be split into smaller, more focused modules?**
  _Cohesion score 0.06327006327006326 - nodes in this community are weakly interconnected._
- **Should `Reference spec (arena)` be split into smaller, more focused modules?**
  _Cohesion score 0.05660377358490566 - nodes in this community are weakly interconnected._