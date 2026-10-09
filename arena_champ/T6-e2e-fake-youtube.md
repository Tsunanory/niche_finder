# Task T6: an end-to-end test of `finder.run()` on a fake, date-aware YouTube, over weeks of simulated runs

You are a senior Python developer. You know nothing about this project yet.
**Step 0: read `/Users/tsunanory/Desktop/niche_finder/arena_champ/00-CONTEXT.md` in full.** Its §8–§10 are rules.
Then read:
- `run()` in `finder.py`;
- `FakeAPI`, `RunCase`, and the helpers `video()`, `channel()`, `page()`, `search_page()` and `http_error()` in `test_finder.py`. They show the API response shapes.
- spec sections 3, 4 and 9, and 11.7, of `/Users/tsunanory/Desktop/niche_finder/docs/2026-10-09-search-cursor-arena-winner.md`.

## Why

T0 rewrites `run()`, and T1–T3 rewrite its parts. The integrator needs an **independent** check, written by someone who did not write `run()`, that the whole program keeps the owner's promises over weeks:
- the budget holds;
- no day is read twice;
- quiet niches are fully read and cheap;
- anomalies and arch-anomalies are found;
- it survives a quota error and padding.

At base 9755c83, `run()` is the OLD version. The e2e tests target the NEW behaviour, so they **skip** at base and run after integration:

```python
NEEDS_CURSOR = unittest.skipUnless(hasattr(finder, "search_page") and hasattr(finder, "plan_visits"), "needs the search cursor build (T0 + T7)")
```

## File you own

`test_e2e_cursor.py`: the fake, its self-tests, and the e2e tests, all in one file.

## The fake (one class `FakeYouTube`, callable like `finder.api(endpoint, **params)`)

**Ponytail.** Copy the response shapes from `test_finder.py`'s helpers instead of inventing new ones. Keep the class under ~150 lines.

- **World.** Seeded with `random.Random(seed)`. Each phrase has a rate in videos a day. Videos are published over the 120 days before T0. Each video has an id, a channel, a publish time and an index delay: 92 % 0–3 h, 7 % 3–24 h, 1 % 24–48 h. A video belongs to one phrase, and its title holds the phrase's words.
- **Channels.** Mostly ordinary: old, or under 1000 subscribers. A few per niche are **anomalies**: created after T0−60 days, 1000+ subscribers, long music videos.
  - `channels.list` and `playlistItems.list` (long-form playlist `"UULF" + uploads[2:]`) answer in the exact shapes `test_finder.py` uses.
  - `channelSections` answers empty: no crawl.
- **`search`.** Honours:
  - `q` (the world's phrase);
  - `publishedAfter` / `publishedBefore`;
  - only videos already indexed at the fake "now";
  - 50 per page, with opaque `pageToken`s;
  - `pageInfo.totalResults`.

  The order inside a window is a fixed shuffle. Count searches per fake day, and raise a 429 (`http_error`) past a budget, 100 by default. A `padding=True` mode appends unrelated videos after the real ones, so the set never ends.
- **`videos`.** Answers with `contentDetails.duration` ≥20 min, a `snippet` (channelId, channelTitle, title, tags, publishedAt, liveBroadcastContent `"none"`) and `statistics.viewCount`, which grows with age.
- **The clock.** A test sets the fake's `now`, patches `finder.api`, sets `finder.PAUSE = 0`, and calls `finder.run(keywords, [], folder, now)`.

## Method (00-CONTEXT §9): strict TDD for the fake

**Self-tests, no skip.** These run at base. Each one red, then green, then commit:
1. A 1-day query returns exactly the indexed videos of that phrase in that window, 50 per page, and the tokens chain.
2. The index delay hides fresh videos.
3. A 429 comes after the budget.
4. Padding mode never ends.
5. The base `finder.classify_videos`, `finder.big_channels` and `finder.long_uploads` parse the fake's answers. Patch `finder.api` for this.

## E2E tests (`@NEEDS_CURSOR`)

Write them as the owner's promises. They skip at base. Use the smallest world that shows each point. Only test 1 uses the full 68 phrases: 4 wide, 14 big, 20 mid, 30 quiet. Runs come every 24 h.

1. **Budget.** 30 days, 68 phrases.
   - ≤100 searches every run;
   - day 1 close to 100;
   - from day 16 on, mean below 90. Print the mean.
2. **No day read twice.** The `funnel` windows (`window_from`, `window_to`) of a phrase never overlap. Allowed exceptions: a redo after an error or rollback, the probe restart, a wide phrase jumping to its newest day.
3. **Quiet and mid niches are fully read.** ≥95 % of their videos published between day 2 and day 20 were served by the fake to `run()`. Track the ids the fake served.
4. **Quiet is cheap.** After its probe, a quiet phrase is searched about once every 4–8 days, never daily.
5. **Anomalies are found.** Every anomaly channel of a quiet or mid niche is in `snapshots` within 10 days of its first video.
6. **Arch-anomaly.** A quiet niche (≤3 videos a day) with 2 fresh anomaly channels gets at least one `funnel` row with `arch = 1`.
7. **Quota error.** With a fake budget of 30, the run is not complete; the next runs catch up without losing windows (the ≥95 % of test 3 still holds by day 20).
8. **Padding.**
   - no endless loop;
   - ≤100 searches a run;
   - for most quiet phrases `core` is not NULL, thanks to the "on topic" estimate.

**Skipped on purpose,** because other tasks cover them:
- the «Фразы» tab layout (T0, T3);
- pause patterns between runs (T1);
- the 20-hour pause (T0).

The whole file must run in under ~60 s.

## Acceptance

- At base 9755c83, `python3 -m unittest test_e2e_cursor` passes: the self-tests pass and the e2e tests are skipped.
- In the report, name the assertions you expect to be the most fragile, and say why.

## Forbidden

Editing any file other than `test_e2e_cursor.py`. Network, `.env`, the main folder.

## Report (your last message; 00-CONTEXT §9 "Verify before you claim")

- Branch, `git log --oneline 9755c83..HEAD`, `git status --short`.
- The last 5 lines of the test run at base, with its pass and skip counts.
- The list of e2e checks with their thresholds.
- The self-review checklist (✅/❌).
