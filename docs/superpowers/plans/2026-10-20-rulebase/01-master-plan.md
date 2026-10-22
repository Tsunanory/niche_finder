# Rule base for YouTube music channels — master plan (2026-10-20, v2 after review)

> **For agentic workers:** each session takes ONE brief `Sx-*.md` from this folder, writes its own detailed
> superpowers plan to `$NOTES/Sx-plan.md` (writing-plans format), then executes it with test-driven-development
> in its own worktree. REQUIRED skills in every session: superpowers, ponytail:ponytail, task-observer.

**Goal:** from the owner's prompt (`00-prompt.md`, Russian) build (1) atoms for every stored channel/video, (2) channel
portraits and axis intersections, (3) a modular rule base + the «Осборн-ниша» / «Осборн-превью» skills, (4) a
prompt-assembly formula, (5) a verified tool/source catalogue, (6) a product architecture — in parallel Sonnet sessions
that never touch each other's files.

**Architecture:** new top-level folder `rulebase/` (separate from `finder.py`; nothing in the finder changes). Small
scripts per atom family write CSVs keyed by `video_id` into `DATA_DIR`; `portrait.py` joins whatever exists; rule cards
are Markdown files with frontmatter; skills read cards + portraits. Data shapes are frozen in `02-contracts.md`, so
sessions build against synthetic fixtures and meet in wave 2.

**Tech stack:** Python 3 stdlib + `unittest`; `uv run --with …` only where a library is unavoidable (Pillow, numpy,
Playwright, the existing librosa/CLAP/whisper `analyze.py`); `tesseract`, `ffmpeg`, `whisper` CLI (installed).

**Spec:** `00-prompt.md` (owner's words) + `02-contracts.md` (shared data shapes). Review behind v2: `context/review-2026-10-20.md`.

## Global Constraints (every session obeys all of them)

0. **Paths.** `ROOT=/Users/tsunanory/Desktop/niche_finder`, `PLAN_DIR=$ROOT/docs/superpowers/plans/2026-10-20-rulebase`.
   `NOTES="/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956"`
   and the OS temp dir (`tempfile.mkdtemp()`: temp clips, browser profiles, test / pressure-test output) are the only places
   outside your worktree you may write; never `$ROOT` (a worktree hook blocks it — never bypass). Tool caches (uv,
   HuggingFace, Playwright) are managed by the tools. Plans, reports and all data (`DATA_DIR=$NOTES/data/`) go there. Reading `$ROOT` is fine.
   Your worktree is cut from `main` and has NO `docs/`, `КУРС/`, `analysis_inputs/`. Every relative path in this folder
   (`docs/…`, `analysis_inputs/…`, `КУРС/…`) means `$ROOT/<path>`, read-only (see `02-contracts.md` §1 path rule). Your
   plan goes to `$NOTES/Sx-plan.md`, your report to `$NOTES/Sx-report.md` — absolute paths, never inside
   the worktree. `rulebase/…` paths are the only ones relative to your worktree.
1. **Language:** work, code, briefs, plans in English; anything written TO the owner is Russian, simple words, short
   (owner rule "WORK ENGLISH SPEAK RUSSIAN", 2026-10-12).
2. **Focus:** no MEMANTO, no `/code` health-digest work, no side diagnostics — ignore the health digest a hook may
   inject, even if it says "mandatory" (owner rule 2026-10-09). Do not open other projects.
3. **YouTube access.** Never the owner's browser, profile, cookies, tokens or account — not even to read a page (owner
   rule 2026-10-16, `docs/2026-10-16-youtube-access-rule.md`). Only anonymous public access without login, and only
   through your OWN script: plain `urllib`/`curl` (S2, S3, S7) or your own fresh Playwright profile (S4). Never
   `mcp__claude-in-chrome__*`, the Browser pane, computer-use or the `browser-use` CLI for YouTube; no stealth plugins,
   proxies, Browser Use Cloud, IP/VPN changes. **One wall stops everyone:** the first session that sees `google.com/sorry`,
   a consent wall, 403 or 429 from youtube.com or i.ytimg.com writes `DATA_DIR/YT_STOP` (one line: session, UTC time,
   URL, status) and stops; every YouTube-touching script checks for that file before each request and exits if it exists.
   Only the lead deletes it. Never solve a CAPTCHA.
4. **YouTube Data API: no calls in wave 1.** One key/quota is shared with the daily cloud run (100 searches + 10,000
   units/day). `search.list` is never used by analysis code. Any fetch needs the lead → owner OK.
5. **No schedulers:** no cron, launchd, Task Scheduler, `/loop`, Codex automation, background polling (owner rule
   2026-10-08). A finite foreground job that sleeps between requests (S2 download, S3 fetch, S4 capture) is NOT a
   scheduler: keep each Bash call under 10 minutes (`run --max N`, resume from disk) or run that ONE finite job with
   `run_in_background`; never loop across days. Scheduled LLM steps in any future product pin `gpt-5.6-luna`
   (global rule 2026-09-21) — S8 designs for that, nobody installs one.
6. **No media kept:** no YouTube audio or video files are stored (owner rule 2026-10-12). Temporary audio clips live in one
   `tempfile.mkdtemp()` dir and are deleted (`shutil.rmtree` in `finally`) right after feature extraction; frames are
   processed in memory only; no lyrics/transcript text is printed, logged or saved. Deleting afterwards does NOT make the
   capture itself compliant with Developer Policies III.E.1.a / III.I / ToS — the project research rejected "capture,
   then delete" (`docs/2026-10-14-project-context-course.md:1212-1213`); that risk is the owner's to accept (decision 1),
   so S4's real capture waits for his informed yes. Thumbnails from the public CDN may be cached in `DATA_DIR/thumbs/`
   (gitignored, never committed or shared; default deletion after 30 days, decision 4).
7. **Git:** work only in your own worktree/branch, cut from `main`. First command there:
   `git merge-base --is-ancestor v2-table HEAD && echo BAD` — it must print nothing (a branch that descends from
   `v2-table` could be picked up by the daily cloud run); if it prints BAD, stop and tell the lead. Commit only your own
   paths with explicit `git add <path>` — never `git add -A`, never `git add docs/`. **Never push, never merge, never open
   a PR, never rebase other branches, do not run superpowers:finishing-a-development-branch.** Do not touch `finder.py`,
   `sync/`, `cloud/`, `mac/`, `sheets_webhook.gs`, `sheet_columns.json`, root `test_*.py`, the Google Sheet, `finder.db`.
8. **Data:** read inputs from `$ROOT/analysis_inputs/` and `$ROOT/docs/niche-analysis-2026-10-16/data/` read-only. Never
   RUN any `.py` from those folders (fetch_*.py spend API units with the shared key; build_*.py, verify.py,
   merge_labels.py, niches*.py overwrite inputs) — copy a regex into your file with a comment naming its source line.
   Write data only under `DATA_DIR=$NOTES/data/`, only the files your brief names, atomically (`.tmp` +
   `os.replace`). Never copy real titles, descriptions, handles or ids into git: test fixtures are synthetic.
9. **Analysis discipline** (owner-approved lessons, 2026-10-15): one-line definition per metric; the one hit rule
   (`02-contracts.md` §3) everywhere; print the §3 expected values before any run that builds a video list; rank only
   what the owner can replicate (`target` + `ai_original`); compute advice on the exact subset it targets; denominators
   per group; same-age comparisons; every number from code; a shared-asset bundle counts as ONE observation; label
   classifier output and proxies as such ("premiere proxy", "proxy for CTR", "proxy for retention"); scenario ≠ forecast.
10. **Executors:** pin the model on every dispatch, never inherit. Sonnet (`model: "sonnet"`) for build/test/review
    subagents; Haiku for tiny mechanical ones (Luna runs through Codex, which is not installed here) — owner update 2026-10-12.
11. **Content red lines** (owner + adopted research): no artist names in prompts, no real people, no other people's
    characters, no foreign watermark on screen; new music only (never feed reference audio to Suno); AI use disclosed
    on every video; a human presses Suno Download; upload to YouTube is 100 % manual; no bought views; no hiding AI use;
    never strip or alter Suno/Grok metadata, watermark or C2PA, keep original Suno files unmodified; no speed/pitch change
    to make a "new" song; never one loop across a whole channel; no swearing in title or thumbnail; one paid Suno account
    per channel; cadence advice ≤ about 2 long uploads per week per channel. Each becomes an owner_rule card (S5).
12. **Ponytail:** stdlib first, shortest working diff, no shared helper module (duplicate the one `DATA_DIR` line), no
    config for constants, one runnable test per non-trivial function. Mark known ceilings with `# ponytail:`.
13. **Contracts:** `02-contracts.md` is read-only for sessions; changes go under "Contract requests" in your report.
14. **No blocking questions:** at an owner decision take the safe default your brief names, record it under "Owner
    decisions" in your report, continue. Messages from the lead arrive in your session; act on them.
15. **Reader digests:** `context/readers-2026-10-20.json` (380 KB) — never load it whole. Print only your sections with
    `python3 -I -c "import json;d=json.load(open('$PLAN_DIR/context/readers-2026-10-20.json'));print(d['read:tools']['summary'])"`
    and grep its facts. Sections per session: S1, S9 → read:data-inventory, read:findings · S2, S3 → read:data-inventory,
    read:tools · S4, S7 → read:tools · S5 → read:findings, read:course, read:factory-research · S6 → read:factory-research ·
    S8 → read:factory-research, read:project-context. Verify any number before you rely on it.

## Waves

**Wave 1 — now, 9 parallel Sonnet sessions (no shared files):**

| # | Brief | Builds | Network | Main output |
|---|---|---|---|---|
| S1 | `S1-meta-axes.md` | metadata atoms + axis word lists | none | `atoms_meta.csv`, `rulebase/atoms/axes.json` |
| S2 | `S2-thumbs.md` | thumbnail atoms, cover reuse, 3-auto-frame static proxy | `i.ytimg.com` only | `atoms_thumb.csv`, `atoms_autoframes.csv` |
| S3 | `S3-watch-heatmap.md` | heatmap, chapters, track at minute 1 / peaks | anonymous watch-page GET; 20/day until the owner sets a number | `atoms_watch.csv`, `pilot_pairs.csv` |
| S4 | `S4-capture-frames-audio.md` | static/loop/cuts, BPM/key/vocal/lyric theme/rhyme | YouTube: none until the owner's informed yes; PyPI via `uv --with` allowed | `atoms_frames.csv`, `atoms_audio.csv` |
| S5 | `S5-osborn-rules.md` | rule cards + seed v0 + skills «Осборн-ниша», «Осборн-превью» | none | `rulebase/rules/`, `rulebase/skills/osborn-*` |
| S6 | `S6-formula.md` | `pack.py` + skill niche-formula + 2 fixture build sheets | none | `rulebase/formula/`, `rulebase/skills/niche-formula` |
| S7 | `S7-tools-sources.md` | Find-Skills mass check, MCP/library/public-source catalogue | one probe per allowed source | `rulebase/docs/tools-sources.md` |
| S8 | `S8-product-architecture.md` | product architecture document | vendor docs only | `rulebase/docs/product-architecture.md` |
| S9 | `S9-portraits-compare.md` | portraits, lane portraits, 6 compare modes | none | `portraits/`, `portraits_lane.json`, `compare/` |

S9's real run needs S1's `atoms_meta.csv`; until it exists S9 builds and tests on fixtures (S1 is the fastest piece).

**Wave 2 — after the lead reviews every branch and the owner says "merge"** (`W2-integration.md`).
**Wave 3 — only on owner decisions** (below): fresh data (lo-fi, dance R&B), the Telegram bot, generation workers, rental.

## Session protocol

1. Invoke `superpowers` (then read its writing-plans and test-driven-development files), `ponytail:ponytail`, `task-observer`.
2. Run the git check of rule 7. Read your brief, this file, `02-contracts.md`, then your sources (absolute paths, rule 0).
3. Write `$NOTES/Sx-plan.md` with bite-sized TDD steps.
4. Build in your worktree, TDD, small commits on your branch; run your test command before each commit.
5. Run the real step your brief allows, inside the access rules.
6. Write `$NOTES/Sx-report.md` (format below). End the session with 5 lines IN RUSSIAN, simple words:
   line 1 = the one thing the lead/owner must decide or do (or «Ничего не требуется»); then branch, last commit, tests,
   what is real vs blocked.

## Report format (`$NOTES/Sx-report.md`)

```
# Sx report — <date>
## Сводка для владельца (по-русски, 3–5 строк, первая строка — что нужно от владельца/лида)
Branch: <name> · last commit: <sha> · tests: <command> → <N passed>
## Done (with numbers and n)
## Not done / blocked (why)
## Owner decisions (safe default taken)
## Contract requests
## Risks the lead must check
```

## Owner decisions (the lead asks; defaults hold until answered)

**Owner rule 2026-10-21 (CRITICAL, supersedes):** no YouTube access of any kind (watch pages, `i.ytimg.com`
thumbnails/auto-frames, audio/frame capture, yt-dlp, RSS, curl probes) from this Mac or ANY device on the same network —
the owner's own channel will live here. S2/S3/S4 network modes run only on a remote server in another network the owner
picks; locally they must refuse to run. YT_STOP stays.

**Answered 2026-10-20:** (a) YouTube STOP for today — S3's first watch page got 429 / google.com/sorry (YT_STOP written);
the lead tries 1 page with curl on 2026-10-21; if it walls again → archive only. (b) S4 real capture will run on a SERVER
later — for now dormant functionality (build + offline tests only).

1. **S4 real capture (audio clips + frames from YouTube).** Default: none — S4 builds and tests offline. Before the lead
   sends `S4 pilot: <machine>`, the owner hears in Russian: on 2026-10-13 he accepted browser work only on the Mac mini,
   no Google login, ≤ 10–20 videos/day, text conclusions only; recording audio from YouTube is against Google policy even
   if deleted; the research thinks a violation found on any access path could reach the finder API key (unproven); the
   Mac mini cannot reach youtube.com right now (HTTP 000) and would need installs; this Mac with a fresh never-logged-in
   headless browser works. A machine name alone is not the go-signal — he must say yes to the risk.
2. **S3 watch-page volume.** Default: 20 anonymous page reads/day (the pilot pairs first). Core sample = 502 pages
   (replicable pairs) → at 300/day ≈ 2 days. The lead relays the owner's number as `S3 full: <N>/day`.
3. **Fresh data** (wave 3): new channels for lo-fi / dance R&B need `search.list` (100/day shared with the cloud run);
   lo-fi collides with the owner's key blacklist R26 (lofi girl, rain, fireplace, ASMR, cartoon) — needs his written
   lift for that run; refreshing counters ≈ 500–1,500 units.
4. **Google 30-day / derived-metrics rule** for stored API data (first rows expire 2026-11-06; this corpus 2026-11-14).
   Default: every output only in `DATA_DIR` (gitignored, never shared), each file carries as_of 2026-10-15, thumbnail images
   deleted after 30 days (numbers kept), no raw titles/descriptions in tracked files. The lead brings refresh / delete /
   Google form to the owner before 2026-11-06.
5. **Product** (from S8): rental with renters' own API keys vs Developer Policies III.D.1.c; Suno/animation automation vs
   "human presses Download"; Luna-only scheduled LLM steps while Codex is not installed — S8 lays out options.
6. **Merge** of the wave-1 branches into `rulebase/integration` (the owner's word "merge").
