# Task T4: suggest new search phrases from what the anomalies have in common (new feature, 0 search quota)

You are a senior Python developer. You know nothing about this project yet.
**Step 0: read `/Users/tsunanory/Desktop/niche_finder/arena_champ/00-CONTEXT.md` in full.** Its §8–§10 are rules.
Then read `classify_videos()`, `run()`, `write_table()` and `push_sheets()` in `finder.py`, and `sheets_webhook.gs`.

## Why

The owner wants new search phrases built from the results. The anomalies, young fast-growing channels, tag their videos with words that name their niche: "western gothic", "dark americana", "cowboy ambient". A tag that many anomaly channels share, and few ordinary channels use, is a good candidate for a new phrase. The owner reviews the candidates and copies the good ones into the Sheet tab «Списки», column A, by hand.

**No auto-adding and no extra API calls.** A new phrase spends search quota, and that is the owner's decision. The tags are already fetched: T0 adds `"tags"` to the `classify_videos` result (00-CONTEXT §10).

## Files you own

`part_suggest.py`, `test_part_suggest.py`, `part_suggest_NOTES.md`. You do not need `spec_reference.py`.

## Interface (exact; the integrator wires it in)

```python
SUGGEST_TOP = 20          # rows on the tab
SUGGEST_MIN_CHANNELS = 2  # a tag needs this many different anomaly channels (one channel's own tags are not a niche)
SUGGEST_DAYS = 14         # the tab sums the last 14 days of runs
SUGGEST_KEEP_DAYS = 30    # rows older than this are deleted
SUGGEST_SQL = "CREATE TABLE IF NOT EXISTS suggest_hits (run_at TEXT NOT NULL, term TEXT NOT NULL, channel_id TEXT NOT NULL, anomaly INTEGER NOT NULL, PRIMARY KEY (run_at, term, channel_id))"
SUGGEST_HEAD = ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных", "Пример канала"]
SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45]

def candidate_terms(video: dict) -> set[str]:
    """The normalised tags of one video (video["tags"], a list of str, may be missing)."""

def suggest_rows(videos: dict, anomaly_ids: set, run_at: str) -> list[tuple]:
    """(run_at, term, channel_id, anomaly) rows: for every term that a qualified video of an anomaly channel carries in this
    run, one row per distinct channel (anomaly or not) whose qualified videos carry it. Only bucket == "qualified" counts."""

def suggestions(con, now, phrases: list[str], blocked) -> list[dict]:
    """Top SUGGEST_TOP of the last SUGGEST_DAYS days: [{"term", "added", "anomaly_channels", "channels", "share", "example_url"}],
    by anomaly_channels desc, then share desc, then term. Skips: fewer than SUGGEST_MIN_CHANNELS anomaly channels; a term equal
    to an existing phrase or contained in one (case-insensitive); blocked(term) True. example_url: the url of one anomaly
    channel with the term, from `snapshots` (newest run first). added: finder.label() of the term's first suggest_hits row,
    cut to the date (YYYY-MM-DD); rows older than SUGGEST_KEEP_DAYS are gone, so it is at most 30 days back."""

def suggest_sheet_of(con, now, phrases, blocked) -> tuple:
    """("Подсказки", SUGGEST_WIDTHS, [SUGGEST_HEAD, *rows]); the share as a rounded percent string, e.g. "62%"."""
```

The `snapshots` table exists already (`SCHEMA` in finder.py). The integrator adds `SUGGEST_SQL` to `prepare()`, calls `suggest_rows` in `run()`, and adds the tab.

## Normalisation (tags only)

- Casefold. Strip `#`, quotes and surrounding punctuation. Collapse whitespace.
- Keep a tag of 1–4 words and 3–40 characters.
- Drop a tag when:
  - all its words are stop words. Include at least: music, mix, playlist, songs, song, best, top, new, full, album, hour, hours, hr, live, official, video, audio, relaxing, relax, chill, sleep, study, background, vibes, feat, ft, the, and, of, for, with, to, in, a, you, your, my;
  - it is pure digits or a year (`\d{4}`);
  - it equals `video["channel_title"]` (may be missing), case-insensitively. Channels tag their own name.
- Keep the original script. No transliteration.
- **Skipped on purpose:** word n-grams from titles. Add them when NOTES shows that tags are too sparse (report the share of qualified videos with no tags in your test data; on real data the integrator will log it). Put this comment in the code: `# ponytail: tags only; add title n-grams when too few videos carry tags`.

## Method (00-CONTEXT §9): strict TDD, this is new code

One behaviour at a time:
1. Write the failing test, run it, and see it fail for the right reason. Keep the line.
2. Write the minimal code, and see it pass.
3. Commit: `t4: <behaviour>`.

Use in-memory sqlite, with a minimal `snapshots` table copied from finder.py `SCHEMA`. Behaviours, in this order:

1. `candidate_terms`:
   - keeps a valid tag;
   - drops tags that are too long or too short, or have too many words;
   - drops stop-word-only tags, digits and years;
   - drops the channel's own name;
   - keeps non-Latin text;
   - a missing `tags` key gives an empty set.
2. `suggest_rows`:
   - only qualified videos count;
   - one row per (term, channel), even with 5 videos;
   - non-anomaly channels with the term are included;
   - a term carried by no anomaly channel gives no rows.
3. `suggestions`:
   - a term on 1 anomaly channel is dropped, on 2 it is kept;
   - an existing phrase is dropped, both exact and contained ("country" when "outlaw country" exists);
   - a *narrower* term is kept ("dark outlaw country");
   - `blocked` is respected;
   - the 14-day window is respected;
   - ranking and tie-breaks;
   - `example_url` comes from `snapshots`;
   - `added` is the date of the term's first `suggest_hits` row, and stays the same on later days.
4. `suggest_sheet_of`:
   - the head (with «Дата добавления» second) and the widths;
   - the percent format;
   - ≤20 rows;
   - an empty table gives the head only.
5. One realistic scenario:
   - 3 anomaly channels tagged "western gothic" and "dark americana";
   - 20 ordinary channels tagged "relaxing music" and "country music";
   - expected: the top holds "western gothic" and "dark americana"; "relaxing music" is absent (stop words); "country music" is absent (no anomaly channel).

## Acceptance

- `python3 -m unittest test_part_suggest` passes, fast and deterministic.
- `part_suggest_NOTES.md` covers:
  - (a) the normalisation decisions;
  - (b) rows per run, estimated for ~4000 qualified videos, and the table size after 30 days;
  - (c) the exact wiring for the integrator: the call site in `run()`, the `prepare()` line, and the `write_table` / `push_sheets` tab with key `"suggest"` and mode `"replace"`, placed after «Фразы»;
  - (d) whether `sheets_webhook.gs` needs a change for a new tab key. Read the `.gs` source and decide. The deployed script may be an older version that finds tabs by name.

## Forbidden

- Editing any file not listed above.
- Network, `.env`, the main folder.
- Any code path that adds phrases to the Sheet or `keywords.txt` automatically.

## Report (your last message; 00-CONTEXT §9 "Verify before you claim")

- Branch, `git log --oneline 9755c83..HEAD`, `git status --short`.
- The last 5 lines of `python3 -m unittest test_part_suggest`.
- A NOTES summary.
- The self-review checklist (✅/❌).
