# S7 — Tools and free data sources: mass Find-Skills check + source catalogue + browser audio analysis review

> **For agentic workers:** REQUIRED: superpowers (verification-before-completion: every row checked today, not remembered),
> ponytail:ponytail, task-observer. Research only — the only file you write in `rulebase/` is the doc.
> Paths: Global Constraint 0 of `01-master-plan.md`.

**Goal:** one catalogue of every tool and free data source useful for the rule base — agent skills (Find Skills), MCP
servers, libraries/CLIs for the YouTube Data API, and non-API public sources (watch page, search-results page, oEmbed,
CDN thumbnails and auto-frames, Wayback, third-party stats sites, trends) — each row verified today or marked why not,
with limits and risk. Plus a section on automated audio-track analysis in the browser (no official API).

**Covers prompt parts:** 5 (whole).

**Read first:** `01-master-plan.md` (Global Constraints 3–6), `$ROOT/research/2026-10-06-tools-limits-complexity.md` (the
earlier survey: kirbah/mcp-youtube, yutu, TubeLab, Algrow, ChannelCrawler; quotas; web search lost date sort on
2026-01-08 — extend it, don't redo it), `$ROOT/docs/2026-10-12-selling-research.md`, `$ROOT/docs/2026-10-16-youtube-access-rule.md`,
`~/.claude/skills/find-skills/SKILL.md`, `~/.claude/skills/browser-use/SKILL.md` lines 250–301, `02-contracts.md` §3–§4.

## Rules
- **Find Skills:** `npx skills find "<query>"` for at least 40 queries (youtube, youtube data api, youtube analytics,
  youtube transcript, youtube thumbnail, thumbnail generator, ctr, retention, heatmap, most replayed, channel analysis,
  niche research, vidiq, tubebuddy, social blade, music analysis, bpm, key detection, audio fingerprint, suno, udio,
  music prompt, lyrics, comfyui, image animation, seedance, kling, grok imagine, video loop, ffmpeg, davinci, video
  editing, telegram bot, aiogram, playwright, scraping, serp, google trends, …). Log every hit: name, owner/repo, installs,
  what it does, quality gate (≥ 1K installs good, < 100 caution). **Install nothing** (`npx skills add` appears as a
  command only). Also search the MCP registry (load `mcp__mcp-registry__search_mcp_registry` via ToolSearch) and GitHub
  (web search) for YouTube / music-analysis MCPs.
- **Public sources:** at most ONE anonymous request per source from this Mac, through your own `curl`/`urllib` (Global
  Constraint 3; check `DATA_DIR/YT_STOP` first). Record HTTP status, fields returned, robots.txt verdict, documented rate
  limits, ToS clause. Probe only what robots.txt and the owner rules allow: the watch page (the lead already did one GET
  on 2026-10-20 — reuse that, don't repeat), `i.ytimg.com` (thumbnail + hq1–3 auto-frames), oEmbed, Wayback CDX, and
  third-party sites under their own robots.txt. Do NOT request `youtube.com/results` or `youtube.com/feeds/videos.xml`
  (robots.txt disallows them) and do NOT run `yt-dlp` or `agent-reach transcribe` against YouTube (no cookies — access
  rule 2026-10-16; no downloads — owner rule). Those rows read `not probed — robots/owner rule` with the date and source of
  the earlier note; their fields come from public docs; "throughput per video" for them is a labelled estimate.
  A search-results-page row group (YouTube /results, Bing/DDG HTML results) is written from docs, with block risk and verdict.
- **YouTube API:** no calls (quota belongs to the daily run). Docs pages only.
- Never log in anywhere, never solve CAPTCHAs, never use the owner's browser or the Browser pane for YouTube.

## Output (files you own)
- `rulebase/docs/tools-sources.md`: (1) one-page summary — top 10 to use now, top 5 to avoid and why; (2) skills table;
  (3) MCP/library table; (4) public-source table (source, URL pattern, fields, auth, verified today Y/N + status or
  "not probed — reason", limit, ToS/robots risk); (5) a public / creator-only / partial matrix for every atom in §4 PLUS
  retention %, CTR/impressions, Test & Compare thumbnails, thumbnail change history (own snapshots, Wayback), regional
  thumbnails — each with what replaces it (the §3 proxies); (6) browser audio analysis: how it works (captureStream /
  MediaRecorder, Web Audio AnalyserNode, offline librosa, CLAP, whisper), alternatives (yt-dlp audio-only, agent-reach
  transcribe — not run), throughput per video, legal notes (Developer Policies III.E.1.a / III.I, ToS; temp clips do not
  make capture compliant), and the recommended path.
- `$NOTES/S7-report.md`.

## Done when
- ≥ 40 Find-Skills queries logged with raw hit counts; every public-source row has today's status code or its
  "not probed" reason; the §5 matrix covers every §4 atom and the creator-only items; report written.
