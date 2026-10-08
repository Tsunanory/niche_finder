# niche_finder v4: four anomaly tabs, long-video count, new score, tabs bound by id

**Owner decisions (2026-10-08 evening):** the shared Sheet now has the tabs «Аномалии 1», «Аномалии 2», «Аномалии 3»,
«Аномалии 4», «Списки», «Фразы» in this order («Аномалии 2» is the old «Аномалии», renamed). Each anomaly tab shows the
newest run's channels that fit its rule. Every rule keeps today's criteria (1000+ visible subscribers, not on the black
list of TA, a 20+ minute music-category video, the 90-day limit):

| Tab | Channel | Age counts from | Long videos |
|---|---|---|---|
| Аномалии 1 | young: created under 90 days ago | creation | at most 30 |
| Аномалии 2 | young | creation | under 270 |
| Аномалии 3 | old: created 90+ days ago, its FIRST long video under 90 days ago | first long video | at most 30 |
| Аномалии 4 | old, same rule | first long video | under 270 |

So a young channel with ≤30 videos is in 1 and 2, an old one with ≤30 in 3 and 4; young and old never mix.

- **Long video** = what YouTube's "Videos" tab shows: Shorts never count (the owner: strictly, never), live streams
  neither. Source: the channel's undocumented long-form playlist `"UULF" + uploads_id[2:]` (the uploads playlist is
  `"UU" + …`), read with playlistItems.list. Its `pageInfo.totalResults` is the count; its items are newest first with
  `contentDetails.videoPublishedAt`.
- **Score** = subscribers / age in days / √(long videos); age (days, at least 1) is the tab's age: creation for young
  channels, first long video for old ones. One function `score(subs, age, videos)`; `videos` NULL (rows from before v4)
  counts as 1, so old rows keep subs / age.
- **New column «Всего видео»** (the long-video count) between «Возраст (дни)» and «Просмотры топ-видео».
- **Renaming tabs must not break anything:** the Apps Script finds each tab by its permanent id (gid), not its name.

**Tech:** Python stdlib only, 3.11 and 3.12. Tests `python3 -m unittest -q` and `python3 -X dev -W error -m unittest -q`,
pristine output, no network. Baseline: 264 green at 9b22714. Same style as finder.py. Update the module docstring.

## 1. Long uploads instead of all uploads

- Replace `channel_uploads` (all uploads, up to 200 pages) with
  `long_uploads(uploads_id, cutoff=None) -> list[tuple[str, str | None]] | None`: reads `"UULF" + uploads_id[2:]`,
  50 per page; returns `[(video_id, published_at_or_None), …]` newest first, or None when: the playlist is not found
  (404: no long videos), it is empty, `totalResults` (when an int) or the items read reach `MAX_VIDEOS`, or — only with
  `cutoff` given — any item's `videoPublishedAt` is on or before `cutoff` (stop reading right there: one call rejects
  most old channels). Pages are capped at `MAX_VIDEOS // 50 + 2` (a page with no items but a token cannot loop).
  Malformed items are skipped (`BAD_ITEM`). A `ponytail:` note: the UULF playlist is undocumented; if YouTube drops it
  every channel reads as having no long videos.
- A module `Counter` `LONG_PLAYLISTS` counts `"read"` and `"missing"` (404) per process; `log_spend()` logs both, and
  logs an ERROR when nothing was read and 5+ were missing ("YouTube, похоже, убрал плейлисты длинных видео (UULF)…").
- `MAX_VIDEOS = 270` now means long videos (a channel with 270 or more does not fit); `FEW_VIDEOS = 30` (tabs 1 and 3).
  `big_channels` no longer filters on `statistics.videoCount` (it counts Shorts); keep `subs >= MIN_SUBS` and the
  visible count. Remove `MAX_PLAYLIST_PAGES`.
- `top_video` is unchanged but is now given the long uploads' ids, so its black-list-of-TA check sees long videos only
  (Shorts are never read: a `ponytail:` note says so).

## 2. One channel check for the search stage and the crawl

New `check_channel(ch, cutoff, ta, white) -> dict | None` (network errors propagate; each caller keeps its own error
policy): young = `ch["created"] > cutoff`; `uploads = long_uploads(ch["uploads"], None if young else cutoff)`; None
when there are none; `top = top_video(ids, ta, white)`; `{"ta": True}` on a TA hit; else
`{"videos": len(uploads), "oldest": min of the dates or None, "top": top, "white": min(ch["white"], top["white"])}`.
An old channel with no dated item returns None (its first video cannot be shown to be recent).

A checked channel is an anomaly (a snapshot row) when the result has a top with `"views"` (a 20+ minute music video) and
no black-list term is in the top's title — the same rule in both stages now. Young AND old candidates are checked in
the search stage (today old ones are skipped) and in the crawl (today only young ones are). In the crawl an old channel
whose check fails is still walked on from, as today; a TA hit or a black-listed title stops both saving and walking.

## 3. Database

`snapshots` gains `videos INTEGER` (long videos) and `oldest_at TEXT` (the first long video's date), added by `prepare()`
to older tables like `source`/`white`. Both stages insert them. The known channels re-checked each run are those with
`first_video_at > cutoff OR oldest_at > cutoff` (the comment on `first_video_at` says it holds the creation date).

## 4. Tables

- `ANOMALY_TABS`: `(key, name, most videos, old)` = `("anomalies_1", "Аномалии 1", 30, False)`,
  `("anomalies_2", "Аномалии 2", 269, False)`, `("anomalies_3", "Аномалии 3", 30, True)`,
  `("anomalies_4", "Аномалии 4", 269, True)`. A row is old when `first_video_at <= run_at - MAX_AGE_DAYS`; it fits a tab
  when its oldness matches, `videos` is not NULL and `videos <= most`; its age is `age_days(oldest_at if old else
  first_video_at, run_at)`.
- Every anomaly sheet: Score | Ссылка на канал | Подписчики | Возраст (дни) | Всего видео | Просмотры топ-видео |
  Название топ-видео | Дата топ-видео | Белый список ЦА | Найден через; widths 9, 45, 13, 14, 12, 20, 60, 15, 16, 45.
  Order: white-list priority, score, subscribers (as now).
- Workbook: «Фразы», the four tabs of the newest run, then one archive sheet per run as today (all its rows, the columns
  above plus «Вкладки», e.g. "1, 2" or "4", empty for rows from before v4). Active tab: «Аномалии 1».
- The Sheet push sends, in this order: the four tabs (mode "replace"), «Списки» ("keep"), «Фразы» ("replace"); every
  item carries a stable `key` (`anomalies_1`…`anomalies_4`, `lists`, `phrases`) besides its `name`. Archive sheets stay
  in the workbook only. `ANOMALIES_TAB` goes away.
- The final info line of `main()` also gives the count per tab of the newest run.

## 5. Apps Script (`sheets_webhook.gs`): tabs by id

`tabFor(ss, key, name)`: the gid stored in Script Properties under `"tab:" + key` → that sheet if it still exists;
else the sheet named `name`; else a new sheet named `name`; then store its gid under the key. Use it for every
`sheets` item (`s.key || s.name`) and for the lists tab (key `lists`, name `Списки`). A renamed tab keeps its new name
(the script never renames). The rest (modes, ordering by the body, removing an empty default sheet) stays. Header
comment: after the first push with this version the tabs can be renamed freely; deleting one makes the script create
it again under its default name.

## Tests (at least)

`long_uploads`: the UULF id, 404, empty, totalResults ≥ 270, 270 items read, cutoff stop (and that it stops paging),
items without a date. `check_channel`: young/old, TA, no dated items. Tab rules at the boundaries (30/31 videos,
269/270, created exactly 90 days before the run, old channel's first long video exactly at the cutoff), age measure per
tab, the score formula (e.g. 5000 subs, 40 days, 10 videos → 39.5), NULL videos rows fit no tab and keep subs/age.
Search stage now checks an old channel found by the search (1 playlist call, rejected or saved for tab 3/4). Crawl
checks old kids. Push payload: four tabs + keys, no «Аномалии». Migration adds the two columns. `FakeAPI`'s playlists
are keyed by the UULF id and can carry `pageInfo.totalResults`.

## Done when

All tests green in both modes, the docstring describes the tabs, the long-video count and the score, and one commit on
v2-table touches only finder.py, test_finder.py, sheets_webhook.gs and this plan.
