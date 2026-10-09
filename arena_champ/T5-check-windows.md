# Task T5: `check_windows.py`, a manual check that window search loses no videos (spends quota ONLY when the owner runs it)

You are a senior Python developer. You know nothing about this project yet.
**Step 0: read `/Users/tsunanory/Desktop/niche_finder/arena_champ/00-CONTEXT.md` in full.** Its §8–§10 are rules.
Then read:
- spec sections 9 and 10, and 11.10, of `/Users/tsunanory/Desktop/niche_finder/docs/2026-10-09-search-cursor-arena-winner.md`;
- `api()`, `read_lines()`, `BASE`, `MUSIC_CATEGORY` and `search_video_ids()` in `finder.py` at base 9755c83.

## Why

The cursor design rests on two facts about YouTube that are **not verified**:

1. One `search.list` query over a several-day window (`publishedAfter` / `publishedBefore`) returns the same videos as the same days queried one day at a time.
2. A small niche result set really ends (no `nextPageToken`), and Google does not pad it with loosely related videos.

The owner will run this script **once, by hand**, to answer both. It spends real search quota, so it must be explicit, capped and confirmed.

## Files you own

`check_windows.py`, `test_check_windows.py`.

## Behaviour

From the repo root, next to `finder.py` and `.env`:

```
python3 check_windows.py --phrase "hurdy gurdy" --phrase "clawhammer banjo" [--days 7] [--end-days-ago 2] [--yes] [--max-searches 40]
```

- Defaults: `--days 7`, `--end-days-ago 2`, `--max-searches 40`. The hard maximum is 100. At most 4 phrases.
- For each phrase, the window is `[end − days, end]` in whole UTC days, where end = today 00:00 UTC − `end-days-ago` days.
- Read the whole window with one query, following up to 5 pages. Then read each single day with its own query, up to 5 pages each.
- Compare the sets of video ids.
- For every query, record:
  - whether it ended by itself (no `nextPageToken`);
  - `pageInfo.totalResults` of its first page;
  - the number of ids.

**Safety (mandatory):**
- Before any call, print the plan: the phrases, the windows, the expected searches (1 + days per phrase) and the worst case (×5 pages).
- **Without `--yes`, stop after the plan, exit 0, make no API call.**
- Never exceed `--max-searches`. When the cap is reached, stop and report what was compared.
- On HTTP 429 or a quota error, stop. Print, in Russian, that the day's quota is spent, and report what was compared so far.
- The API key: read `.env` the way `finder.main()` does (`YT_API_KEY=`) and set `finder.API_KEY`. Never print it.
- Every call goes through `finder.api`, which pauses 3 s and counts calls.
  - Use exactly the search parameters of `finder.search_video_ids` at base: `part=id, type=video, videoDuration=long, order=relevance, maxResults=50, videoCategoryId=finder.MUSIC_CATEGORY, regionCode=US, relevanceLanguage=en`.
  - Build the request yourself with `finder.api("search", ...)`. Do not use `finder.search_page`: it does not exist at base.

**Output** (Russian, plain words):
- One line per phrase: the window; videos by days; videos by one query; missed by the window; extra in the window; did each query end by itself; totalResults versus the real count.
- A summary:
  - the window lost X of Y videos (Z %);
  - the share of small queries (<50 results) that ended by themselves.
- A verdict, using the spec §9 thresholds:
  - ≤10 % lost: fine;
  - 10–20 %: advise `MAX_WINDOW_DAYS = 3`;
  - over 20 %: advise `MAX_WINDOW_DAYS = 1`;
  - under 100 videos compared: say there is too little data.

**Ponytail.**
- One file, top-level functions, `argparse` from stdlib.
- **Skipped:** the spec's automatic "pick windows from `finder.db`" mode. The owner names the phrases. Add it when the owner asks for automatic window picking. Put this comment in the code: `# ponytail: phrases given by hand; add --from-db window picking when needed`.

## Method (00-CONTEXT §9): strict TDD, this is new code

Mock `finder.api` with a small fake function. It honours `publishedAfter` / `publishedBefore` / `pageToken` and 50 per page, and counts its calls. Point `finder.BASE` at a temp folder with a temp `.env`. Behaviours, in this order, each one red, then green, then commit:

1. Without `--yes`: the plan is printed and **zero** calls are made.
2. A fake where the window equals the union of the days: 0 % lost, verdict "fine".
3. A fake where the window drops 25 %: 25 % lost, and the verdict `MAX_WINDOW_DAYS = 1`.
4. A padded fake that never ends: reported as "did not end by itself".
5. `--max-searches` is respected exactly, and a partial report is still printed.
6. A 429 mid-way: a clean stop and a partial report.
7. The key from the temp `.env` never appears in stdout or stderr.

## Acceptance

- `python3 -m unittest test_check_windows` passes, with no network.

## Forbidden

- Running the script against the real API.
- Editing any file not listed above.
- Network, the real `.env`.

## Report (your last message; 00-CONTEXT §9 "Verify before you claim")

- Branch, `git log --oneline 9755c83..HEAD`, `git status --short`.
- The last 5 lines of the test run.
- An example output, from the fake.
- The self-review checklist (✅/❌).
