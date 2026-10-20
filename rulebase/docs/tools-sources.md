# Tools and free data sources for the rule base (S7, 2026-10-20)

Research catalogue for the rule base on YouTube music channels (US audience). Scope: agent skills (Find Skills), MCP servers,
libraries/CLIs, free non-API data sources, what is public vs creator-only, and automated audio analysis in a browser.
Written by session S7 on 2026-10-20 (probes sent 07:49–07:50 UTC); updated 2026-10-21 for the owner rule in §0. Nothing was installed, no YouTube Data API call was made, `yt-dlp` and
`agent-reach transcribe` were not run, `/results` and `/feeds/videos.xml` were not requested, no login, no cookies, no CAPTCHA,
no media kept (the only image fetched, one `hq1.jpg`, stayed in memory; only its JPEG header was read).

**How "verified today" is used here.** `Y 200` = an anonymous request was made by this session today (UTC time in §4.0).
`Y (lead)` = the lead's own GET on 2026-10-20, reused (not repeated). `docs` = read from a public documentation page or the
GitHub API today. `not probed — <reason>` = deliberately not requested; its fields come from public docs and any
"throughput per video" for it is a labelled estimate. Older facts from `research/2026-10-06-tools-limits-complexity.md` are
marked `(2026-10-06)` and were not re-run; this file extends that survey instead of redoing it.

## 0. Owner rule 2026-10-21 — read first (CRITICAL)

No YouTube access of any kind — watch pages, `i.ytimg.com` thumbnails and auto-frames, storyboards, RSS, oEmbed, captions, `robots.txt` fetches, yt-dlp, audio/frame capture, curl probes — from this Mac or **any device on the same (home) network**: the owner's own channel will live there and automated activity could get it flagged. Collection runs only on a **remote server in a different network** that the owner picks (budget his); S2/S3/S4 network modes refuse to run locally; `YT_STOP` stays. Source: lead message 2026-10-21, `01-master-plan.md` "Owner decisions", memory `youtube-no-local-scraping`.

How this file applies it:
- Every §4.1 row that touches a YouTube host (including the keyed Data/Analytics APIs, read conservatively) says **"Remote server only (owner rule 2026-10-21)"**.
- Rows on non-YouTube hosts (GitHub, docs pages, Wayback, SponsorBlock/DeArrow/RYD, third-party stats sites, the MCP registry, web search) say "Home OK by the rule (non-YouTube host)"; several are still not recommended for other reasons (ToS, 429, licence).
- The statuses in §4 (`Y 200`, `Y 429`…) were **measured from this Mac on 2026-10-20, before the rule**, including 3 requests to YouTube hosts and one ToS-page read. They are history; none of them may be repeated from here.
- §6.5 now names a remote server in another network for any capture.

## 1. One-page summary

### Top 10 to use now

| # | Use | From home? (owner rule 2026-10-21) | Why (evidence) | Limit / catch |
|---|---|---|---|---|
| 1 | **Stored API data** (`uploads-2026-10-15.jsonl`, 12,026 uploads) + the daily run's existing `videos.list` / `channels.list` calls | **Yes** — stored data, no new access (any new API call: cloud/remote only) | Every §4.1 atom except chapters/tracks and heatmap is already there; no new quota | API data older than 30 days must be refreshed or deleted (owner decision 4) |
| 2 | **`i.ytimg.com` CDN images**: stored `thumb` URL (maxres/hq) + `hq1/hq2/hq3.jpg` auto-frames | **No — remote server only** (owner rule 2026-10-21) | `hq1.jpg` probe today: `Y 200`, 480×360 JPEG, 6,753 B, 0.25 s, `public, max-age=7200`; maxres/hq verified 200 by lead + reviewer (S2 brief) | ToS item 3 forbids automated access except for search engines (see §4.0); keep S2's pacing |
| 3 | **Watch-page JSON** (`ytInitialData` / `ytInitialPlayerResponse`): "Most replayed" heatmap + chapters + `microformat` | **No — remote server only** (owner rule 2026-10-21) | `Y (lead)` 200, 100 heatmap markers × 49,370 ms on one video; yt-dlp documents `heatmap` as a list of `start_time/end_time/value (0–1)` points | **S3 got HTTP 429 on a watch page at 07:52:35Z** and wrote `YT_STOP` — the safe rate is unknown; stay at the tiny pilot volume |
| 4 | **oEmbed** `youtube.com/oembed?url=…&format=json` | **No — remote server only** (owner rule 2026-10-21) | `Y 200` 0.29 s; documented public endpoint, not in robots.txt, no auth | Only title, author, `thumbnail_url` (hqdefault 480×360), embed size. Use as a "is this video still public/embeddable" check, not as data |
| 5 | **Wayback CDX** for thumbnail history | **Yes** — non-YouTube host (archive.org); asks only about image URLs (lead to confirm) | `Y 200`; 5 rows 2014-07 → 2016-02 for one famous thumbnail (3 images, one 404, one revisit); `web.archive.org/robots.txt` = 404 (no rules) | Coverage of tail videos not measured (expect none); no official limit, community says ~15 req/min then 429 → stay ≤ 1 req/s |
| 6 | **Local audio stack** already on disk: `analyze.py` (librosa + CLAP `laion/clap-htsat-unfused` + whisper) | **Yes** on synthetic audio and the owner's own Suno files; **no** for any YouTube audio (remote server only) | Built 2026-10-16, selftest exists, not run on real YouTube audio; `uv`, `ffmpeg`, `whisper` installed | Needs audio → blocked by owner decision 1 (§6). Safe today on *synthetic* and the owner's own Suno files |
| 7 | **yt-dlp source as a reference** (not run): heatmap shape, `storyboards` spec, field names | **Yes** — reading code on GitHub; never run | GitHub API + source read today (`common.py` heatmap doc; `_video.py` reads `playerStoryboardSpecRenderer.spec`) | Reading code is fine; running it against YouTube is forbidden here |
| 8 | **Storyboard sprite sheets** (`i.ytimg.com/sb/<id>/…`, referenced from the watch-page JSON S3 already fetches) — **new candidate** | **No — remote server only** (owner rule 2026-10-21) | Free many-frame source for static/loop/cut-rate without any capture; same public CDN class as `hq1–3` | **Not probed**, not in S2/S3/S4 briefs; frame spacing for 1–3 h videos unmeasured; needs lead OK |
| 9 | **Skills for reference** (read, don't install): `bitwize-music-studio/claude-ai-music-skills` (Suno workflow, CC0, 572★), `dexhunter/seedance2-skill` (4,356★), `mckruz/ComfyUI-Expert` (92★), `microsoft/playwright-cli` (14,401★), `mvanhorn/last30days-skill` (64,818★) | **Yes** — reading GitHub / skills.sh; nothing touches YouTube | Source repos checked via GitHub API today (stars, licence, push date) | Install counts are unreliable (fork farm, §2.1); read the repo first, install nothing in wave 1 |
| 10 | **`kirbah/mcp-youtube`** (MIT, 32★, pushed 2026-10-11) and **`eat-pray-ai/yutu`** (Apache-2.0, 700★, pushed 2026-10-18) for hand exploration | **No from home** — Data API calls run in the cloud / remote only; docs reading is fine | Same verdict as 2026-10-06: scripts call the API directly, MCP only for looking | They spend the shared key's quota — owner/lead OK for any call |

**Usable from the home network today (non-YouTube sources only):** #1 stored data, #5 Wayback CDX, #6 on synthetic/own-Suno audio, #7 and #9 reading GitHub/skills pages, plus docs pages, the GitHub API, the MCP registry and web search. **Remote server only** (a server in a different network that the owner picks): #2, #3, #4, #8, #10 and every YouTube audio/frame capture. Nothing in this file may be run against YouTube from this Mac, bee, the Mac mini or any other home device.

### Top 5 to avoid

| # | Avoid | Why |
|---|---|---|
| 1 | **Anything on a path robots.txt disallows**: `/results`, `/feeds/videos.xml`, `/youtubei/` (InnerTube), `/api/` (incl. `/api/timedtext`), `/timedtext_video`, `/get_video_info` — and `yt-dlp` / `agent-reach transcribe` / `youtube-transcript-api` / YouTube.js / scrapetube / Invidious / Piped (all reach those paths or download) | robots.txt fetched today (`Y 200`, 792 B) lists them; owner rules 2026-10-12/16. **Flag for the lead: the 2026-10-16 VPH check fetched channel RSS (`/feeds/videos.xml`) by hand (memory `free-vph-sources`); the shipped VPH column uses API stats, not RSS — keep it that way, robots.txt disallows the feed** |
| 2 | **Audio capture from YouTube before the owner's informed yes** (decision 1; 2026-10-20 answer: capture runs on a server later, dormant now; owner rule 2026-10-21: never from the home network) | Developer Policies III.E.1.a + III.I.7; YouTube ToS "Permissions and Restrictions" items 1–3; deleting afterwards does not cure it (§6.4) |
| 3 | **Dead or dying search/trends back doors**: Bing Search API (retired 2025-08-11), Google Custom Search JSON API (closed to new customers, shutdown 2027-01-01), `pytrends` (GitHub: archived, last push 2024-08-10), Google Trends API (alpha, gated) | Verified by web search / GitHub API today; do not build on them |
| 4 | **Automating third-party stats sites**: Playboard answered **429** to the very first anonymous request (today); NoxInfluencer ToS §10.2 bars crawling and reselling (read today); Social Blade's ToS could not be read (403) — assume the same; Algrow ToS bans bots (2026-10-06) | Use their data by eye if at all; never as a pipeline input |
| 5 | **Picking skills by install count; any stealth/anti-bot skill** (e.g. `liarjsdev/liarjs-skills@playwright-stealth-verify`, 95.5K installs) | 116 of 788 skill hits are the same skill copied under ≥ 3 owners; `101-skills/superpowers` has 813.7K installs on 8★. Stealth tooling is banned by Global Constraint 3 |

### Findings that change the plan
1. **No public path exists for impressions, CTR, retention %, Test & Compare, regional thumbnails** (§5). Every conclusion must say "proxy for CTR/retention" (contract §3).
2. **The Analytics API metrics page lists no thumbnail-impression or CTR metric** (fetched today; only `cardClickRate` etc.). Impressions/CTR live in Studio's Reach tab. Retention curve metrics (`audienceWatchRatio`, `elapsedVideoTimeRatio`, `averageViewPercentage`) exist but only for the owner's own channels.
3. **Watch page is the most fragile source**: lead 200 (earlier), S3 429 at 07:52:35Z. oEmbed and `i.ytimg.com` answered 200 at 07:49Z (3 requests, 12 s).
4. **Search is closed from every side**: web search lost date sort on 2026-01-08 (2026-10-06); Bing API gone; Google CSE ending; DuckDuckGo has no search API. The only legitimate search is the daily run's `search.list`.
5. **Storyboards** may replace most of S4's browser frame capture (§4, row Y9) — measure before relying on it, and only on the remote server.
6. **Third-party free APIs exist for crowd data** (DeArrow titles/thumbnail alternatives, Return YouTube Dislike estimates, SponsorBlock segments) but SponsorBlock/DeArrow data is CC BY-NC-SA 4.0 (non-commercial) and RYD mixes scraped data with the API — fine for the owner's private research, **not** for the rental product (S8).
7. **Owner rule 2026-10-21:** every YouTube-host source in this file is remote-server-only; from home only the non-YouTube sources are usable (see the "From home?" column above and §0).

## 2. Agent skills (Find Skills mass check)

### 2.1 Method and caveats
- Command: `npx -y skills find "<query>"` (the skills CLI from `find-skills`), 58 queries run on 2026-10-20 (brief asked ≥ 40), sequentially, stdin closed, nothing installed (`npx skills add …` appears only as text).
- **58 queries → 980 raw hits → 788 unique skills.** The CLI returns at most 20 hits per query: 29 queries hit the cap, 3 queries returned 0 (`tubebuddy`, `social blade`, `grok imagine`).
- Quality gate from `find-skills`: **G** ≥ 1K installs (278 unique), **O** 100–999 (266), **C** < 100 = caution (244).
- **Install counts are not trustworthy.** 116 unique hits are the same skill name published under ≥ 3 different owners (flag **F** in Appendix A). `101-skills/superpowers@ai-video-generation` shows 813.7K installs while its repo has 8 stars; `gencraft-labs/skills@ai-music` shows 189.7K on a 0★ repo; `klingai-tech/skills@kling-cli` 10K on 1★. Second gate used here: GitHub stars/licence/last push of the source repo (GitHub API, today). Rule of thumb: trust a skill only when installs ≥ 1K **and** repo ≥ 100★ **and** not an F-cluster.
- Several broad queries return noise (`ctr`, `retention`, `heatmap`, `bpm`, `key detection`, `lofi`, `audio fingerprint`): SaaS churn, BPMN/draw.io, encryption keys, wireframes. They are logged anyway (raw count) and marked in the table.

### 2.2 Per-query log (raw hit counts)

| # | query | raw hits | top 3 hits (installs) | fit |
|---|---|---|---|---|
| Q01 | youtube | 20 | `higgsfield-ai/skills@higgsfield-youtube-thumbnail` 93.8K; `101-skills/superpowers@youtube-thumbnail-design` 51.5K; `mvanhorn/last30days-skill@last30days` 49.3K | on target |
| Q02 | youtube data api | 20 | `apify/agent-skills@apify-ultimate-scraper` 16.1K; `starchild-ai-agent/official-skills@web-crawler` 3.9K; `brightdata/skills@brightdata-cli` 2K | partial: scraper wrappers, no official Data API skill |
| Q03 | youtube analytics | 19 | `apify/agent-skills@apify-ultimate-scraper` 16.1K; `apify/agent-skills@apify-content-analytics` 2.5K; `openclaudia/openclaudia-skills@youtube-analytics` 568 | partial: Apify/marketing wrappers |
| Q04 | youtube transcript | 20 | `jimliu/baoyu-skills@baoyu-url-to-markdown` 30.2K; `openclaw/openclaw@summarize` 22.6K; `jimliu/baoyu-skills@baoyu-youtube-transcript` 21.4K | on target (transcripts: not needed, captions are robots-disallowed) |
| Q05 | youtube thumbnail | 19 | `101-skills/superpowers@ai-video-generation` 813.7K; `higgsfield-ai/skills@higgsfield-youtube-thumbnail` 93.8K; `jimliu/baoyu-skills@baoyu-youtube-transcript` 21.4K | on target (fork-farm cluster) |
| Q06 | thumbnail generator | 19 | `kostja94/marketing-skills@video-optimization` 1K; `jwynia/agent-skills@pptx-generator` 535; `dkyazzentwatwa/chatgpt-skills@thumbnail-generator` 66 | partial |
| Q07 | ctr | 19 | `coreyhaines31/marketingskills@seo-audit` 232.1K; `mbfinotti/advertising-skills@ad-creative-fatigue` 15.6K; `iannuttall/seo@seo` 6.1K | noise: SEO audits |
| Q08 | retention | 20 | `coreyhaines31/marketingskills@churn-prevention` 118.2K; `coreyhaines31/marketingskills@marketing-plan` 64.8K; `wshobson/agents@kpi-dashboard-design` 15.9K | noise: SaaS churn |
| Q09 | heatmap | 20 | `cathrynlavery/diagram-design@diagram-design` 16K; `grafana/skills@dashboarding` 7.9K; `markdown-viewer/skills@vega` 3.1K | noise: chart/diagram skills |
| Q10 | most replayed | 2 | `ytapi/youtube-skills@ytapi` 3; `ytapi/youtube-skills@ytapi-youtube-channel-analysis` 2 | noise: 2 hits, 2-3 installs |
| Q11 | channel analysis | 19 | `riekelt/technical-writer@writing-postmortems` 16.4K; `mbfinotti/partnerships-skills@partner-economics` 9.9K; `mbfinotti/partnerships-skills@partner-ecosystem` 9.9K | partial |
| Q12 | niche research | 20 | `mattpocock/skills@research` 687.8K; `lignertys/reddit-research-skills@reddit-research` 9.9K; `nexscope-ai/amazon-skills@amazon-keyword-research` 1.5K | partial: marketplace-niche skills |
| Q13 | vidiq | 3 | `leonvanzyl/skills@create-youtube-thumbnails` 8; `matt-j-penny/ai-video-marketing@yt-feed-research` 5; `richardbray/skills@title-score` 4 | noise: 3 hits, <=8 installs |
| Q14 | tubebuddy | 0 | - | none |
| Q15 | social blade | 0 | - | none |
| Q16 | music analysis | 19 | `charleswiltgen/axiom@axiom-media` 1.3K; `jwynia/agent-skills@musical-dna` 527; `sjy051/music-composition@music-composition` 258 | partial: no audio-feature skill |
| Q17 | bpm | 20 | `agents365-ai/drawio-skill@drawio-skill` 5.8K; `giuseppe-trisciuoglio/developer-kit@drawio-logical-diagrams` 3.9K; `markdown-viewer/skills@bpmn` 3.4K | noise: BPMN diagrams |
| Q18 | key detection | 20 | `forcedotcom/sf-skills@platform-encryption-configure` 3.6K; `nexscope-ai/ecommerce-skills@brand-monitoring` 1K; `meshy-dev/meshy-3d-agent@meshy-3d-agent` 908 | noise: encryption keys |
| Q19 | audio fingerprint | 3 | `liarjsdev/liarjs-skills@browser-fingerprint-audit` 95.8K; `alphaonedev/openclaw-graph@songsee` 50; `ivanwng97/pixtuoid@procedural-lofi` 2 | noise: browser fingerprint audit |
| Q20 | suno | 17 | `schwepps/skills@suno-music-creator` 1.3K; `samuraigpt/generative-media-skills@muapi-media-generation` 1.1K; `atlascloudai/atlas-cloud-skills@atlas-cloud` 729 | on target |
| Q21 | udio | 14 | `nunaught/suno-songwriting-skill@suno-songwriting` 151; `qu-skills/superpowers@ai-music-generation` 32; `magentosh/superpowers@ai-music-generation` 31 | partial: mostly Suno/fork farm |
| Q22 | music prompt | 19 | `heygen-com/hyperframes@hyperframes-media` 141.7K; `minimax-ai/minimax-h3@h3-prompt-writing` 11.1K; `elevenlabs/skills@music` 10K | partial |
| Q23 | lyrics | 20 | `heygen-com/hyperframes@hyperframes-media` 141.7K; `elevenlabs/skills@music` 10K; `minimax-ai/minimax-music3@music-caption-rewriter` 1.3K | partial |
| Q24 | comfyui | 20 | `mckruz/comfyui-expert@comfyui-workflow-builder` 2K; `mckruz/comfyui-expert@comfyui-api` 1.9K; `mckruz/comfyui-expert@comfyui-prompt-engineer` 1.3K | on target |
| Q25 | image animation | 11 | `101-skills/superpowers@ai-video-generation` 813.7K; `magentosh/superpowers@ai-video-generation` 671K; `qu-skills/superpowers@ai-video-generation` 496.3K | on target (fork-farm cluster) |
| Q26 | seedance | 16 | `101-skills/superpowers@ai-video-generation` 813.7K; `magentosh/superpowers@ai-video-generation` 671K; `qu-skills/superpowers@ai-video-generation` 496.3K | on target |
| Q27 | kling | 20 | `101-skills/superpowers@ai-video-generation` 813.7K; `magentosh/superpowers@ai-video-generation` 671K; `qu-skills/superpowers@ai-video-generation` 496.3K | on target |
| Q28 | grok imagine | 0 | - | none (no Grok Imagine skill) |
| Q29 | video loop | 20 | `mbfinotti/advertising-skills@ad-creative-brief` 15.6K; `layerai/skills@layer-video` 2.9K; `iart-ai/motion-design-skills@logo-animation` 2.3K | partial |
| Q30 | ffmpeg | 20 | `affaan-m/ecc@video-editing` 13.5K; `digitalsamba/claude-code-video-toolkit@ffmpeg` 11.1K; `zc277584121/marketing-skills@raw-video-processing` 3.9K | on target |
| Q31 | davinci | 20 | `terminalskills/skills@davinci-resolve` 145; `chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-social-editor` 113; `chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-titles-and-lower-thirds` 98 | partial: 1 skill, 145 installs |
| Q32 | video editing | 19 | `101-skills/superpowers@ai-video-generation` 813.7K; `magentosh/superpowers@ai-video-generation` 671K; `qu-skills/superpowers@ai-video-generation` 496.3K | on target |
| Q33 | telegram bot | 19 | `claude-office-skills/skills@telegram-bot` 6K; `vercel/chat@chat-sdk` 5.4K; `sickn33/agentic-awesome-skills@telegram-bot-builder` 3.6K | on target |
| Q34 | aiogram | 19 | `narumiruna/telegram-bot@aiogram-framework` 375; `aztech-1729/telegram-skills@telegram-bot-aiogram` 16; `ballisarium/aiogram-skills@aiogram-testing` 5 | on target (small) |
| Q35 | playwright | 20 | `microsoft/playwright-cli@playwright-cli` 190.3K; `anthropics/skills@webapp-testing` 181.9K; `101-skills/superpowers@agent-browser` 153.5K | on target |
| Q36 | scraping | 20 | `101-skills/superpowers@agent-browser` 153.5K; `magentosh/superpowers@agent-browser` 125.8K; `101-skills/superpowers@python-executor` 102.1K | on target (check stealth) |
| Q37 | serp | 19 | `brightdata/skills@search` 7.4K; `every-app/open-seo@keyword-research` 6.5K; `every-app/open-seo@link-prospecting` 6.2K | partial: paid SERP APIs, downloaders |
| Q38 | google trends | 20 | `apify/agent-skills@apify-ultimate-scraper` 16.1K; `apify/agent-skills@apify-trend-analysis` 2.7K; `postplusai/postplus-skills@google-trends-research` 1.2K | partial: Apify, Postplus |
| Q39 | youtube seo | 20 | `apify/agent-skills@apify-ultimate-scraper` 16.1K; `kostja94/marketing-skills@youtube-seo` 3.3K; `kostja94/marketing-skills@video-marketing` 3K | on target |
| Q40 | youtube title | 20 | `starchild-ai-agent/official-skills@web-crawler` 3.9K; `kostja94/marketing-skills@youtube-seo` 3.3K; `blacktwist/social-media-skills@hook-writer-sms` 2.1K | partial |
| Q41 | youtube channel | 19 | `samber/cc-skills-golang@golang-stay-updated` 37.6K; `coreyhaines31/marketingskills@influencer-marketing` 35.6K; `samber/developer-relations-skills@tech-podcast-interview-prep` 7.7K | partial |
| Q42 | youtube competitor | 20 | `apify/agent-skills@apify-ultimate-scraper` 16.1K; `samber/developer-relations-skills@tech-podcast-interview-prep` 7.7K; `apify/agent-skills@apify-competitor-intelligence` 2.6K | partial |
| Q43 | audio features | 20 | `google-gemini/gemini-skills@gemini-live-api-dev` 10K; `playableintelligence/game-creator@add-audio` 972; `asyrafhussin/agent-skills@laravel-ai-sdk` 632 | noise: realtime-API docs |
| Q44 | music generation | 20 | `prime-skills/runcomfy-agent-skills@elevenlabs-music-generation` 373.9K; `heygen-com/hyperframes@hyperframes-media` 141.7K; `101-skills/superpowers@seedance` 11.5K | on target |
| Q45 | lofi | 15 | `skyworkai/skywork-skills@skywork-music-maker` 340; `agilek/wireframer-skill@wireframer` 184; `cdeistopened/opened-vault@meta-ads-creative` 176 | noise: wireframes |
| Q46 | piano | 13 | `sjy051/music-composition@music-composition` 258; `membranedev/application-skills@piano` 131; `cam10001110101/claude-skills-base@code-to-music` 44 | noise: 1-2 music skills |
| Q47 | audio transcription whisper | 20 | `heygen-com/hyperframes@hyperframes-media` 141.7K; `guia-matthieu/clawfu-skills@whisper-transcription` 936; `calesthio/openmontage@azure-speech-to-text` 704 | on target |
| Q48 | thumbnail a/b test | 18 | `thecraighewitt/skills@title-craft` 80; `xianyu110/ecommerce-video-skills@cover-title-ab` 17; `inbharatai/claude-skills@thumbnail-designer` 16 | noise |
| Q49 | keyword research | 20 | `resciencelab/opc-skills@seo-geo` 53K; `lignertys/reddit-research-skills@reddapi` 12.8K; `samber/developer-relations-skills@docs-seo` 7.8K | partial: web SEO, not YouTube |
| Q50 | mcp server youtube | 19 | `pablostanley/efecto-plugin@efecto-social-media` 620; `arcmira/mcp@arcmira` 599; `jacob-bd/gemini-notebook-mcp-cli@nlm-skill` 346 | noise: few relevant |
| Q51 | youtube mcp | 19 | `pablostanley/efecto-plugin@efecto-social-media` 620; `arcmira/mcp@arcmira` 599; `arcmira/mcp@find-quotes` 585 | noise: few relevant |
| Q52 | content calendar | 20 | `coreyhaines31/marketingskills@content-strategy` 160K; `coreyhaines31/marketingskills@social` 80.7K; `coreyhaines31/marketingskills@social-content` 67K | partial |
| Q53 | video generation | 4 | `inference-sh/skills@ai-video-generation` 14; `inference-sh/skills@ai-image-generation` 14; `inference-sh/skills@ai-avatar-video` 14 | partial: 4 hits only |
| Q54 | text to video | 20 | `101-skills/superpowers@ai-video-generation` 813.7K; `101-skills/superpowers@ai-avatar-video` 812.2K; `magentosh/superpowers@ai-video-generation` 671K | on target (fork-farm cluster) |
| Q55 | image to video | 18 | `101-skills/superpowers@ai-video-generation` 813.7K; `magentosh/superpowers@ai-video-generation` 671K; `qu-skills/superpowers@ai-video-generation` 496.3K | on target |
| Q56 | youtube shorts | 20 | `samber/developer-relations-skills@technical-video-script` 7.8K; `agricidaniel/claude-ads@ads-youtube` 3.7K; `samuraigpt/generative-media-skills@muapi-youtube-shorts` 2.6K | partial |
| Q57 | ai music | 20 | `prime-skills/runcomfy-agent-skills@elevenlabs-music-generation` 373.9K; `prime-skills/runcomfy-agent-skills@ai-music` 366K; `gencraft-labs/skills@ai-music` 189.7K | on target |
| Q58 | music production | 20 | `101-skills/superpowers@storyboard-creation` 51.7K; `magentosh/superpowers@storyboard-creation` 42.1K; `qu-skills/superpowers@storyboard-creation` 31K | partial |

### 2.3 Skills worth knowing (curated from the 788; verdict for this project)

Install = installs shown by the CLI; ★ = source-repo stars (GitHub API 2026-10-20). "What it does" comes from the skill name and the repo description — nothing was installed, so skill bodies were not read. Verdict: **USE** (read/consider installing later), **REF** (read for ideas), **NO** (skip/avoid).

| Skill (`owner/repo@skill`) | Installs | ★ | What it does | Gate | Verdict |
|---|---|---|---|---|---|
| `apify/agent-skills@apify-ultimate-scraper` | 16.1K | 2,447 | Runs Apify actors (incl. YouTube, trends scrapers) from the agent | G | NO — paid third-party scraping; scraped data mixed with API data breaks III.E.6; `grow_media` actor uses a foreign token server (2026-10-06) |
| `apify/agent-skills@apify-content-analytics` / `-trend-analysis` / `-competitor-intelligence` | 2.5K / 2.7K / 2.6K | 2,447 | Wrappers over Apify analytics actors | G | NO — same as above |
| `zeropointrepo/youtube-skills@youtube-full` / `youtube-api` / `youtube-data` | 2.1K / 757 / 692 | 1,095 | "YouTube Transcript API skills": transcripts, search, channels via a third-party paid API | G/O | NO — transcripts not needed (lyrics text must not be stored); third-party API |
| `ytapi/youtube-skills@ytapi` (+ `-channel-analysis`) | 3 / 2 | 1 | The only hits for "most replayed"; a thin wrapper of a paid API | C | NO — 1★, 2–3 installs |
| `openclaudia/openclaudia-skills@youtube-analytics` | 568 | 717 | Marketing-style analytics prompts for a channel | O | REF |
| `jimliu/baoyu-skills@baoyu-youtube-transcript` | 21.4K | 26,783 | Pulls a video transcript into markdown | G | NO — uses caption endpoints that robots.txt disallows |
| `intellectronica/agent-skills@youtube-transcript` / `sickn33/…@youtube-summarizer` / `shipshitdev/skills@youtube-video-analyst` | 3.4K / 2.1K / 1.0K | 295 / 47,976 / 38 | Transcript → summary | G | NO — same |
| `kostja94/marketing-skills@youtube-seo` / `video-optimization` | 3.3K / 1.0K | 1,053 | Checklist skills for titles, descriptions, tags, thumbnails | G | REF — feeds S5 title/description rule ideas (hypotheses only) |
| `higgsfield-ai/skills@higgsfield-youtube-thumbnail` | 93.8K | 1,328 | Generates thumbnails through Higgsfield (paid image service) | G | REF — for the thumbnail-variation skill; paid, check ToS |
| `charlie947/social-media-skills@youtube-thumbnail` / `@niche-research` | 1.5K / 1.4K | 4,282 | Thumbnail brief and niche research prompts | G | REF |
| `101-skills/superpowers@youtube-thumbnail-design` (+ 5 identical forks) | 51.5K | 8 | Thumbnail design guidance | G (F) | NO — fork farm, 8★ |
| `mvanhorn/last30days-skill@last30days` | 49.3K | 64,818 | Researches a topic over the last 30 days across Reddit, X, YouTube, HN, web | G | USE for trend context (S5 season/function hypotheses); reads public pages through its own tools |
| `scrapecreators/social-media-research-skills@trend-discovery` / `transcript-intelligence` / `competitor-social-research` | ~1.1–1.2K each | 4,278 | Outlier posts, competitor teardown over the paid ScrapeCreators API | G | REF — paid API, creator data resale terms unknown |
| `postplusai/postplus-skills@youtube-research` / `google-trends-research` | 1.1K / 1.2K | 27 | YouTube research and Trends prompts | G | NO — 27★ |
| `resciencelab/opc-skills@seo-geo` | 53K | 1,870 | SEO/GEO checklist | G | REF — web SEO, not YouTube |
| `schwepps/skills@suno-music-creator` | 1.3K | 17 | Suno prompt crafting from documentation | G | REF — 17★ |
| `bitwize-music-studio/claude-ai-music-skills@suno-engineer` (+ researcher) | 433 | 572 | Full human+AI Suno production workflow: skills, templates, tools (CC0) | O | **USE as reference** for S6/S8 build sheets |
| `acedatacloud/skills@suno-music` / `mvanhorn/printing-press-library@pp-suno` | 270 / 123 | 17 / 2,069 | Calls a third-party paid Suno API | O | NO — automation of Suno download conflicts with "a human presses Download" |
| `nunaught/suno-songwriting-skill@suno-songwriting` | 151 | 29 | Lyrics + Suno style prompts | O | REF — for vocal lanes only |
| `jwynia/agent-skills@musical-dna` | 527 | 173 | Describes a piece's "musical DNA" in text | O | REF — closest hit to "music analysis"; text-only, no audio features |
| `minimax-ai/skills@minimax-music-gen` / `elevenlabs/skills@music` | 1.6K / 10K | 13,718 / 496 | Text → music via MiniMax / ElevenLabs APIs | G | REF — alternatives to Suno, paid; not in owner's rules |
| `gencraft-labs/skills@ai-music`, `prime-skills/runcomfy-agent-skills@ai-music` | 189.7K / 366K | 0 / 56 | Generic "AI music" wrappers | G (inflated) | NO |
| `dexhunter/seedance2-skill@seedance-prompt-en` | 3K | 4,356 | Writes good Seedance 2.0 video prompts | G | **USE as reference** for animation prompts (S6/S8) |
| `hexiaochun/seedance2-api@seedance2-api`, `klingai-tech/skills@kling-cli` | 11.9K / 10K | 3 / 1 | API runners for Seedance / Kling | G (inflated) | NO — 1–3★ |
| `mckruz/comfyui-expert@comfyui-workflow-builder` / `comfyui-api` / `comfyui-prompt-engineer` / `comfyui-video-pipeline` | 2K / 1.9K / 1.3K / 1.2K | 92 | ComfyUI workflow building, API, prompt, video pipeline | G | **USE as reference** for the ComfyUI factory (S8) |
| `affaan-m/ecc@video-editing`, `digitalsamba/claude-code-video-toolkit@ffmpeg`, `openclaw/openclaw@video-frames`, `fabriqaai/ffmpeg-analyse-video-skill` | 13.5K / 11.1K / 3.6K / 1.5K | 284,336 / 2,285 / — / 35 | ffmpeg cookbook, frame extraction | G | REF — ffmpeg is already installed; frame-extraction ideas for local files only |
| `iart-ai/motion-design-skills@beat-sync-editing` | 2.4K | 143 | Cuts timed to beats | G | REF — montage_spec idea |
| `heygen-com/hyperframes@hyperframes-media` | 141.7K | 67,927 | Media/audio helpers of the HyperFrames HTML→video framework (appears for the whisper/lyrics queries; not inspected) | G | REF — whisper CLI is already installed |
| `theplasmak/faster-whisper@faster-whisper` | 1.7K | 11 | Wraps faster-whisper transcription | G | NO — 11★; the library itself (25,985★) is fine |
| `claude-office-skills/skills@telegram-bot` / `sickn33/…@telegram-bot-builder` | 6K / 3.6K | 528 / 47,976 | Telegram bot scaffolds | G | REF — S8 |
| `narumiruna/telegram-bot@aiogram-framework` | 375 | 1 | aiogram patterns | O | NO — 1★; read aiogram docs instead |
| `microsoft/playwright-cli@playwright-cli` | 190.3K | 14,401 | Official Playwright CLI: record, selectors, screenshots | G | **USE** (S4's own fresh profile) |
| `currents-dev/playwright-best-practices-skill` | 96.2K | 403 | Playwright test best practices | G | REF |
| `liarjsdev/liarjs-skills@playwright-stealth-verify` | 95.5K | — | Verifies stealth/anti-detection setups | G | **NO — stealth is banned (Global Constraint 3)** |
| `brightdata/skills@search` | 7.4K | 266 | SERP via Bright Data (paid proxy network) | G | NO — proxies banned |

**Gaps (no usable skill found):** public heatmap / "most replayed" (2 noise hits), audio features (BPM/key/CLAP — no skill; `analyze.py` is the only tool), social-blade/tubebuddy (0 hits), Grok Imagine (0 hits), thumbnail A/B (noise), CTR/retention for *other people's* channels (impossible, §5). Full list of all 788 unique hits: Appendix A.

## 3. MCP servers and libraries

### 3.1 Claude MCP registry (`search_mcp_registry`, 5 keyword searches today; none connected in this session)

| Connector | What it offers | Relevance | Verdict |
|---|---|---|---|
| vidIQ (`mcp.vidiq.com/mcp`) | 43 tools: `vidiq_keyword_research`, `vidiq_outliers`, `vidiq_similar_thumbnails`, `vidiq_channel_stats`, `vidiq_trending_videos`, `vidiq_channel_search`, `vidiq_video_earnings_estimate`… | Closest to our need (outliers, similar thumbnails); needs a paid vidIQ login | REF — not connected (login); vendor ToS/data-reuse unread; (2026-10-06: "vidIQ Max $49") |
| Supermetrics (`mcp.supermetrics.com/mcp`) | Queries 200+ sources incl. YouTube analytics of **your own** channel | The legitimate path to **retention / CTR / impressions of the owner's own future channels** (§5) | USE later (own channels only), paid |
| Viberate music data | Artists, tracks, charts, Spotify playlists | Streaming-artist data, not YouTube AI channels | NO |
| OpusClip, Riverside, Restream, Orshot, Adobe | Clips, editing, streaming, templates | Montage later (S8); not data sources | NO for wave 1 |
| Metricool (schedule posts + analytics) | Scheduling uploads | Conflicts with "YouTube upload is 100 % manual" | NO |
| Ahrefs, Ubersuggest, OpenSEO, OpenRush | Web-search SEO keyword data | Google web, not YouTube search | REF |
| Context7 | Library docs for LLMs | Dev-time docs (aiogram, Playwright) | USE for development |
| *(nothing found)* | audio analysis, Suno, ComfyUI, Telegram-bot builder, Google Trends | — | see §3.3 for GitHub servers |

### 3.2 YouTube MCP servers (GitHub API, 2026-10-20; "2026-10-06" numbers in brackets)

| Repo | ★ | Last push | Licence | Backend / what | Verdict |
|---|---|---|---|---|---|
| `kirbah/mcp-youtube` | 32 [29] | 2026-10-11 | MIT | Data API key: search, videos, channels in batches; `order=date`, `recency` | **USE** for hand exploration; spends the shared quota |
| `eat-pray-ai/yutu` | 700 [697] | 2026-10-18 | Apache-2.0 | Data API **OAuth with write scopes**; CLI `--output json`; 20 results/page | REF — OAuth write scope is more than needed |
| `ZubeidHendricks/youtube-mcp-server` | 587 | 2026-08-08 | MIT | Data API, rotates up to 3 keys | NO — key rotation = quota circumvention |
| `anaisbetts/mcp-youtube` | 551 | 2026-08-16 | MIT | `yt-dlp` subtitles | NO — yt-dlp/captions |
| `kevinwatt/yt-dlp-mcp` | 291 | 2026-08-11 | MIT | `yt-dlp` search/download | NO |
| `serpapi/serpapi-mcp` | 180 | 2026-10-15 | MIT | Paid SERP scraping | NO — web search has no date sort |
| `apify/apify-mcp-server` (was actors-mcp-server) | 12,134 | 2026-10-20 | MIT | Runs Apify actors (paid) | NO for wave 1 |
| `pandich93/youtube-niche-finder` | 13 | 2026-10-19 | MIT | Postgres + worker niche finder | REF — compare design with `finder.py` |
| `coyaSONG/youtube-mcp-server`, `pauling-ai/youtube-mcp-server`, `tubeagentkit/youtube-mcp` | 26 / 28 / 27 | 2026-10-19 / 09-04 / 10-17 | MIT | Data API wrappers (not inspected) | NO — < 100★ |
| `mohamdben-yahia/youtube-mcp`, `node2flow-th/youtube-mcp-community`, `AdesiaHQ/bangermap-integrations`, `jikime/py-mcp-youtube-toolbox` | 2 / 0 / 0 / 19 | 2026-09 / 2026-02 / 2026-08 / 2025-06 | MIT / MIT / MIT / none | See 2026-10-06 | NO |
| YouTube-**Analytics** MCPs (`conorbronsdon/yt-analytics-mcp` 2★, `dogfrogfog/…` 4★, others ≤ 1★) | ≤ 4 | 2025-08 → 2026-10 | mixed | OAuth to a channel you own | REF — only useful after the owner has channels |

### 3.3 MCP servers for the other parts of the pipeline (GitHub)

| Area | Repo (★, last push, licence) | Note |
|---|---|---|
| Suno | `AceDataCloud/SunoMCP` (68, 2026-10-19, MIT), `CodeKeanu/suno-mcp` (14, 2026-07-11) | Wrappers of third-party Suno APIs — not official; conflicts with "human presses Download" |
| ComfyUI | `artokun/comfyui-mcp` (843, 2026-10-19, MIT), `ATH-MaaS/Pixelle-MCP` (1,131, 2025-12-17, MIT), `joenorton/comfyui-mcp-server` (411, 2026-02-17, Apache-2.0) | S8 candidate; `Comfy-Org/ComfyUI` itself 140,109★, GPL-3.0 |
| Telegram | `coderroleggg/telegram-bot-mcp` (37) and others ≤ 8★ | Not needed — build the bot on aiogram |
| Google Trends | `andrewlwn77/google-trends-mcp` (34, 2025-07-13), `trendsmcp-ai/google-trends-mcp` (15), `HasData/google-trends-mcp` (5) | Built on scraping/pytrends (archived) — NO |
| Audio / ffmpeg | `misbahsy/video-audio-mcp` (89, 2025-05-24, MIT) | Stale; ffmpeg CLI is installed |
| BPM / librosa / essentia / music-information-retrieval | **none found** (4 phrasings, 0 results) | Build as a local CLI (the `analyze.py` pattern) |
| Browser | `microsoft/playwright-mcp` (38,389, 2026-10-19, Apache-2.0) | Fine for the owner's dev work; **not** for YouTube (Global Constraint 3: own Playwright profile via S4's script, on the remote server only — owner rule 2026-10-21) |

### 3.4 Libraries and CLIs (GitHub API 2026-10-20)

| Tool | ★ | Last push | Licence | Use for | Verdict |
|---|---|---|---|---|---|
| `googleapis/google-api-python-client` | 8,949 | 2026-10-13 | Apache-2.0 | Official Data API client | USE (daily run already calls the API directly) |
| `googleapis/google-api-nodejs-client` | 12,270 | 2026-10-19 | Apache-2.0 | Same, Node | REF |
| `yt-dlp/yt-dlp` | 199,561 | 2026-10-10 | Unlicense | Reference for page JSON (`heatmap`, `storyboards`); guest limit ≈ 300 videos/h (2026-10-06 wiki) | **Do not run vs YouTube** |
| `jdepoix/youtube-transcript-api` | 8,482 | 2026-09-10 | MIT | Captions through undocumented endpoints | NO — `/api/` and `/timedtext_video` disallowed |
| `LuanRT/YouTube.js` | 5,385 | 2026-10-18 | MIT | InnerTube client | NO — `/youtubei/` disallowed |
| `JuanBindez/pytubefix`, `dermasmid/scrapetube` | 1,647 / 525 | 2026-10-16 / 2025-09-16 | MIT | Download / scrape | NO |
| `iv-org/invidious`, `TeamPiped/Piped` | 25,556 / 10,285 | 2026-10-19 / 10-18 | AGPL-3.0 | YouTube proxies with JSON APIs | NO — they fetch YouTube for you; AGPL |
| `ajayyy/SponsorBlock`, `ajayyy/DeArrow` | 13,945 / 2,320 | 2026-10-18 / 10-17 | GPL-3.0 | Client + crowd data | data CC BY-NC-SA (§4) |
| `Anarios/return-youtube-dislike` | 13,813 | 2026-10-19 | GPL-3.0 | Dislike estimates API | §4 |
| `GeneralMills/pytrends` | 3,727 | 2024-08-10 | NOASSERTION | Trends scraper | **archived** — NO |
| `librosa/librosa` | 8,692 | 2026-10-06 | ISC | BPM, chroma, loudness (used by `analyze.py`) | USE |
| `CPJKU/beat_this` | 429 | 2026-05-28 | MIT | More accurate beat/downbeat tracking (ISMIR 2024) | REF — try if librosa's octave errors are frequent |
| `MTG/essentia` | 3,776 | 2026-10-14 | AGPL-3.0 | Rhythm/key/tag models | REF — AGPL + model licences problematic for a rented service |
| `CPJKU/madmom` | 1,727 | 2026-03-20 | NOASSERTION | Beat tracking | REF — stale, licence unclear |
| `LAION-AI/CLAP` | 2,313 | 2025-05-15 | CC0-1.0 | Audio–text embeddings (zero-shot genre/mood) | USE (via `transformers`, as `analyze.py` does) |
| `openai/whisper`, `SYSTRAN/faster-whisper` | 110,904 / 25,985 | 2026-08-31 / 2026-10-16 | MIT | ASR → `vocals`, `lyrics_lang`, `words_per_min` | USE (whisper CLI installed) |
| `qiuqiangkong/audioset_tagging_cnn` (PANNs), `mir-aidj/all-in-one` | 1,787 / 863 | 2024 | MIT | Audio tagging / music structure | REF — stale |
| `microsoft/playwright` | 98,124 | 2026-10-20 | Apache-2.0 | Own fresh headless profile (S4) — **on the remote server only** (owner rule 2026-10-21) | USE |
| `browser-use/browser-use`, `browser-use/browser-harness` | 118,590 / 18,507 | 2026-10-20 / 10-17 | MIT | CDP browser control | NO for YouTube (attaches to the owner's Chrome — Global Constraint 3) |
| `aiogram/aiogram` | 5,898 | 2026-10-18 | MIT | Telegram bot (S8) | USE |
| `python-telegram-bot/python-telegram-bot` | 29,528 | 2026-10-19 | GPL-3.0 (per GitHub API) | Telegram bot | REF — check licence before a rented product |

### 3.5 Screeners / SaaS (not re-verified today)
vidIQ, TubeBuddy, TubeLab, Algrow, ChannelCrawler, CreatorDB, NexLev, Social Blade, Playboard, ViewStats, NoxInfluencer: survey, prices and API limits stay as in `research/2026-10-06-tools-limits-complexity.md` §2 (vendor pages, not run). Re-checked today only what §4 probes: Social Blade, Playboard, NoxInfluencer, ViewStats robots/first request; vidIQ appears as an MCP connector in the registry. Algrow's ToS clash (bots/API banned while selling an API) was found 2026-10-06 and not re-read.

## 4. Public sources

### 4.0 Request budget, rules and the log

- **Superseded for YouTube hosts by the owner rule 2026-10-21 (§0):** the budget below describes what was done on 2026-10-20, before the rule. No YouTube-host request (not even `robots.txt`) may be sent from the home network any more; the 3 YouTube-host requests in the log and the ToS read were all made from this Mac's IP.
- **Budget:** at most ONE content request per source from this Mac (own `urllib`, honest UA `niche-finder-research/1.0`, no cookies, redirects not followed); plus one `robots.txt` GET per host (the brief demands a robots verdict). 20 requests in total (10 `robots.txt` GETs — two hosts needed a second GET after a redirect to `www` — and 10 content GETs); the log is below. `DATA_DIR/YT_STOP` was checked before each YouTube request: absent at 07:49Z. **It exists now, written by S3 at 07:52:35Z** (`S3 … watch?v=… 429`), after S7's last YouTube request (07:49:15Z); S7 sent nothing to youtube.com / i.ytimg.com after that.
- **One more youtube.com read that is not in the table below (and not preceded by a `YT_STOP` check):** the fetch tool (`WebFetch`, not S7's own script) read the YouTube ToS page `youtube.com/static?template=terms&hl=en` once, to quote the "Permissions and Restrictions" clauses. It ran *before* the first probe (before 07:49:03Z); the exact UTC time was not recorded. No `YT_STOP` check was done for it; at that point `DATA_DIR` did not exist yet (listed earlier in the session), so no stop file could have been present. It was a legal-text page, not data, but it is a YouTube-host request and counts against the "YouTube only through your own script, with a stop-file check" rule — the lead may treat it as a deviation.
- **robots.txt is not permission.** YouTube ToS ("Your Use of the Service > Permissions and Restrictions", read today): bots, crawlers and scrapers are prohibited except public search engines that obey robots.txt; downloading/copying content needs written permission; bypassing technical measures is prohibited. So *every* anonymous automated read of youtube.com / i.ytimg.com — the watch page, the CDN — sits in a ToS grey zone the owner has accepted only at small scale (2026-10-13/16 decisions). Developer Policies III.E.6 (read today) bans scraping by an API client, with the same robots.txt exception.
- **Everything marked `not probed` was left alone on purpose.** "Throughput per video" for those rows is an estimate from public docs, never a measurement.

| UTC | method + URL (pattern) | status | content-type | bytes read | secs |
|---|---|---|---|---|---|
| 07:49:03Z | GET `https://www.youtube.com/robots.txt` | 200 | text/plain | 792 | 0.19 |
| 07:49:12Z | GET `https://www.youtube.com/oembed?url=https%3A%2F%2Fwww.youtube.com%2Fwatch%3Fv%3D<famous-id>&f…` | 200 | application/json | 868 | 0.29 |
| 07:49:15Z | GET `https://i.ytimg.com/vi/<famous-id>/hq1.jpg` | 200 | image/jpeg | 6753 | 0.25 |
| 07:49:28Z | GET `https://web.archive.org/robots.txt` | 404 | text/html | 146 | 0.7 |
| 07:49:31Z | GET `https://socialblade.com/robots.txt` | 200 | text/plain; charset=UTF-8 | 33 | 0.46 |
| 07:49:33Z | GET `https://playboard.co/robots.txt` | 200 | text/plain; charset=UTF-8 | 438 | 0.56 |
| 07:49:36Z | GET `https://noxinfluencer.com/robots.txt` | 301 | text/html | 166 | 0.57 |
| 07:49:38Z | GET `https://viewstats.com/robots.txt` | 308 | text/plain | 15 | 0.32 |
| 07:49:41Z | GET `https://sponsor.ajay.app/robots.txt` | 200 | text/plain; charset=utf-8 | 1248 | 0.71 |
| 07:49:43Z | GET `https://returnyoutubedislikeapi.com/robots.txt` | 200 | text/plain; charset=utf-8 | 1248 | 0.37 |
| 07:50:05Z | GET `https://www.noxinfluencer.com/robots.txt` | 200 | text/plain | 423 | 0.61 |
| 07:50:07Z | GET `https://www.viewstats.com/robots.txt` | 200 | text/plain | 357 | 0.26 |
| 07:50:10Z | GET `https://web.archive.org/cdx/search/cdx?url=i.ytimg.com/vi/<famous-id>/maxresdefault.jpg&outp…` | 200 | application/json | 281 | 1.12 |
| 07:50:14Z | GET `https://sponsor.ajay.app/api/skipSegments?videoID=<famous-id>` | 404 | text/plain; charset=utf-8 | 9 | 0.61 |
| 07:50:17Z | GET `https://sponsor.ajay.app/api/branding?videoID=<famous-id>` | 200 | application/json; charset=utf-8 | 1257 | 0.4 |
| 07:50:21Z | GET `https://returnyoutubedislikeapi.com/votes?videoId=<famous-id>` | 200 | application/json; charset=utf-8 | 202 | 0.63 |
| 07:50:25Z | GET `https://socialblade.com/youtube/handle/youtube` | 200 | text/html; charset=utf-8 | 89736 | 1.16 |
| 07:50:29Z | GET `https://playboard.co/en/channel/<famous-channel>` | 429 | text/html; charset=utf-8 | 20000 | 0.6 |
| 07:50:32Z | GET `https://www.noxinfluencer.com/youtube/channel/<famous-channel>` | 200 | text/html; charset=utf-8 | 169801 | 0.46 |
| 07:50:35Z | GET `https://www.viewstats.com/@YouTube` | 308 | text/plain | 15 | 0.2 |

### 4.1 Source table

Columns: **Y** = verified today (status), **limit** = documented or observed rate limit, **risk** = robots / ToS. Estimates are labelled *(est.)*.

| # | Source | URL pattern | Fields returned | Auth | Verified today | Limit | robots / ToS risk |
|---|---|---|---|---|---|---|---|
| Y1 | YouTube robots.txt | `youtube.com/robots.txt` | Disallow list: `/api/ /channel_picker /comment /feeds/videos.xml /file_download /get_video /get_video_info /get_midroll_info /live_chat /login /qr /results /signup /t/terms /timedtext_video /verify_age /watch_ajax /watch_fragments_ajax /watch_popup /watch_queue_ajax /youtubei/` | none | **Y 200**, text/plain, 792 B, `public, max-age=0` | — | **Remote server only (owner rule 2026-10-21).** Not disallowed: `/watch`, `/oembed`, `/embed`, `/channel`, `/@handle`, `/playlist`, `/shorts` |
| Y2 | **Watch page** | `youtube.com/watch?v=<id>` | `ytInitialPlayerResponse` (videoDetails: title, shortDescription, lengthSeconds, viewCount, channelId, keywords, isLiveContent; `microformat`: publishDate, category; captions list; `storyboards` spec; streamingData — never touch), `ytInitialData` (engagement panels: likes/comments counts; **heatmap** `macroMarkersListEntity` / `MARKER_TYPE_HEATMAP`, ~100 markers `startMillis, durationMillis, intensityScoreNormalized`; chapters `chapteredPlayerBarRenderer`) | none | **Y (lead)** 200 on 2026-10-20 (`S3-watch-heatmap.md:17-18`): player response present, no `google.com/sorry`, 100 markers × 49,370 ms. Not repeated. **S3 later got 429 at 07:52:35Z** | none documented; observed: 429 after a small run. ≈ 1 request, ≈ 1 MB HTML per video *(est.)*; memory 2026-10-16: a plain curl once returned no `viewCount` — what comes back varies, S3 should log what it gets | **Remote server only (owner rule 2026-10-21).** Allowed by robots; ToS item 3 (automated access) — **highest practical block risk**; one wall stops everyone (Global Constraint 3) |
| Y3 | **oEmbed** | `youtube.com/oembed?url=<watch-url>&format=json` | `title, author_name, author_url, type, height, width, version, provider_name, provider_url, thumbnail_height, thumbnail_width, thumbnail_url, html` (thumbnail is `hqdefault.jpg` 480×360) | none | **Y 200**, application/json, 868 B, 0.29 s | none documented | **Remote server only (owner rule 2026-10-21).** Not in robots; documented public endpoint — low |
| Y4 | **Thumbnail CDN** (stored `thumb`) | `i.ytimg.com/vi/<id>/maxresdefault.jpg` (1280×720, only some videos) / `hqdefault.jpg` (480×360 with bars) / `sddefault` 640×480 / `mqdefault` 320×180 / `default` 120×90 | JPEG image only | none | **Y 200** by lead + reviewer 2026-10-20 (`S2-thumbs.md:17`); S7 did not repeat | none documented; ≈ 1 request, 30–300 KB per video *(est.)* | **Remote server only (owner rule 2026-10-21).** **robots verdict: unknown** (`i.ytimg.com/robots.txt` was not fetched); ToS item 3 |
| Y5 | **Auto-frames** | `i.ytimg.com/vi/<id>/hq1.jpg`, `hq2.jpg`, `hq3.jpg` | JPEG 480×360 (bars) — 3 frames YouTube picks | none | **Y 200** (`hq1` of a famous non-corpus video): image/jpeg, 6,753 B, 480×360, 0.25 s, `public, max-age=7200` | as Y4; 3 requests per video | **Remote server only (owner rule 2026-10-21).** **robots verdict: unknown** (as Y4); ToS item 3 |
| Y6 | **Result-page row group: YouTube `/results`** | `youtube.com/results?search_query=…` | `ytInitialData` `videoRenderer` list: `videoId`, title runs, owner text, `viewCountText` ("1.2M views"), `publishedTimeText` ("3 days ago"), `lengthText`, thumbnails, badges, description snippet; filters Today/Week/Month/Year + Relevance/Popularity (date sort removed 2026-01-08) | none | **not probed — robots** (`Disallow: /results`, robots fetched today); 2026-10-06 note | block risk **high**: `google.com/sorry`, consent walls | **Remote server only (owner rule 2026-10-21).** **Verdict: do not use.** Legitimate search = the daily run's `search.list` (100/day) |
| Y7 | Channel RSS | `youtube.com/feeds/videos.xml?channel_id=UC…` | last 15 entries: videoId, title, published, updated, `media:statistics` views, description | none | **not probed — robots** (`Disallow: /feeds/videos.xml`, fetched today); 2026-10-06: 15 entries | — | **Remote server only (owner rule 2026-10-21).** **Flag:** the 2026-10-16 VPH check fetched this feed by hand (memory `free-vph-sources`); the shipped VPH column (cb0803a) computes from API views, not RSS. Do not put the feed into code or a loop |
| Y8 | Channel pages | `youtube.com/@handle`, `/channel/UC…/videos` | header: subscribers text (3 significant digits), video count; first ~30 `videoRenderer` with view text, age text, length | none | **not probed — outside S7's probe list** | continuation needs `/youtubei/` (disallowed) → first page only | **Remote server only (owner rule 2026-10-21).** ToS item 3 |
| Y9 | **Storyboards** *(new candidate)* | URL templates inside the watch-page JSON (`playerStoryboardSpecRenderer.spec`), served from `i.ytimg.com/sb/<id>/…` | Sprite sheets of many tiny frames across the whole video (yt-dlp exposes them as `sb0…sb3` formats) | none (signed URL from the page) | **not probed — needs the watch-page JSON first; not in S2/S3/S4 briefs**; yt-dlp source read today | one image per sheet; frame spacing on 1–3 h videos **unmeasured** | **Remote server only (owner rule 2026-10-21).** as Y4; **ask the lead** — would give static/loop/cut-rate without capture |
| Y10 | InnerTube API | `youtube.com/youtubei/v1/*` | JSON for browse/search/player | none | **not probed — robots** (`Disallow: /youtubei/`) | — | **Remote server only (owner rule 2026-10-21).** Never |
| Y11 | Captions | `/api/timedtext`, `/timedtext_video` | caption text | signed URL | **not probed — robots** (`Disallow: /api/`, `/timedtext_video`) | — | **Remote server only (owner rule 2026-10-21).** Never; lyrics text must not be stored anyway |
| Y12 | Embed / uploads playlist / suggest | `/embed/<id>`, `/playlist?list=UU…`, `suggestqueries.google.com/complete/search?client=youtube…` | limited player JSON / playlist HTML / keyword suggestions | none | **not probed — outside S7's probe list** (suggest endpoint is undocumented) | — | **Remote server only (owner rule 2026-10-21).** ToS item 3 |
| Y13 | YouTube Data API v3 | `googleapis.com/youtube/v3/…` | per `videos` resource (docs fetched today): parts snippet, contentDetails (ISO-8601 `duration`), status (`madeForKids`, `containsSyntheticMedia`), statistics (views/likes/comments; favorite = 0; dislikes private), topicDetails (`topicCategories` Wikipedia URLs), liveStreamingDetails, localizations, paidProductPlacementDetails; thumbnails default 120×90 … maxres 1280×720 (+ fhd/qhd/uhd listed, not guaranteed); **no heatmap, no retention** | API key | **docs only — no call** (quota belongs to the daily run) | `search.list` 100/day; all other 10,000 units/day, 1 unit per ≤ 50 ids (2026-10-06, Quota Calculator) | **Remote/cloud only (owner rule 2026-10-21):** the keyed API runs in the daily cloud run, not from the home network (conservative reading; lead to confirm). Developer Policies (page updated 2026-10-15): III.E.4.d 30-day store, III.E.4.h no derived metrics for non-authorized data, III.E.2.a aggregation only for one owner's channels, III.E.6 no scraping |
| Y14 | YouTube Analytics API | `youtubeanalytics.googleapis.com/v2/reports` | `averageViewDuration`, `averageViewPercentage`, `audienceWatchRatio` + `elapsedVideoTimeRatio`, `relativeRetentionPerformance`, `startedWatching`, `stoppedWatching`; thumbnail impressions/CTR **not listed** on the metrics page fetched today | OAuth of the **channel owner** | **docs only** | per project quota | **Remote/cloud only (owner rule 2026-10-21):** the keyed API runs in the daily cloud run, not from the home network (conservative reading; lead to confirm). creator-only — see §5 |
| W1 | **Wayback CDX** | `web.archive.org/cdx/search/cdx?url=<i.ytimg.com/vi/<id>/maxresdefault.jpg>&output=json&fl=timestamp,statuscode,mimetype,length&collapse=digest&limit=5` | header + rows `timestamp, statuscode, mimetype, length` (snapshot image URL: `web.archive.org/web/<ts>im_/<url>`) | none | **Y 200**, application/json, 281 B, 5 rows for a famous thumbnail (2014-07-24 → 2016-02-09; one `404`, one `warc/revisit`); `web.archive.org/robots.txt` = **404** | no official limit; community: ~15 req/min then 429; ≤ 1 req/s advised (secondhand, 2026) | Home OK by the rule (non-YouTube host; lead to confirm). Fine for polite research; Internet Archive terms not read |
| T1 | SponsorBlock segments | `sponsor.ajay.app/api/skipSegments?videoID=<id>` | segments with category (e.g. `music_offtopic`, `poi_highlight`) | none | **Y 404** (`Not Found` = no segments for that video), 9 B; `robots.txt` = Cloudflare content-signal comments only, no Disallow | not published | Home OK by the rule (non-YouTube host). Data licence **CC BY-NC-SA 4.0** (wiki page read today): non-commercial, attribution, share-alike → private research only |
| T2 | **DeArrow branding** | `sponsor.ajay.app/api/branding?videoID=<id>` | `titles`, `thumbnails` (crowd-submitted alternatives with votes), `casualVotes`, `randomTime`, `videoDuration` | none | **Y 200**, JSON, 1,257 B, 5 keys | not published | Home OK by the rule (non-YouTube host). same licence; signal = "community replaced this title/thumbnail" |
| T3 | Return YouTube Dislike | `returnyoutubedislikeapi.com/votes?videoId=<id>` | `id, dateCreated, likes, dislikes, rawLikes, rawDislikes, rating, viewCount, deleted` | none | **Y 200**, JSON, 202 B | **100/min and 10,000/day per client**, 429 when exceeded (repo README) | Home OK by the rule (non-YouTube host). dislikes are archive + extension estimates mixed with **scraped** data → never merge with API data (III.E.6); GPL-3.0 server |
| T4 | Social Blade | `socialblade.com/youtube/handle/<handle>` | subscriber/view history charts, ranks, grades, estimated earnings (docs/marketing) — **fields not inspected** (body not saved) | none | **Y 200**, text/html, 89,736 B; page embeds `__NEXT_DATA__`; robots: `Disallow: /cdn-cgi/` only | none published | Home OK by the rule (non-YouTube host), but not recommended. ToS page returned 403 to the fetch tool, not read; assume scraping banned; paid API exists |
| T5 | Playboard | `playboard.co/en/channel/<UC…>` | rankings, channel stats (docs) | none | **Y 429** on the very first anonymous request (text/html "ERROR", 20,000 B read, not retried); robots: `User-agent: *` Allow `/`, Googlebot barred from `/video/` | blocked at once | Home OK by the rule (non-YouTube host), but not recommended. ToS URL guess returned 404, not read — treat as a bot wall |
| T6 | NoxInfluencer | `www.noxinfluencer.com/youtube/channel/<UC…>` | channel analytics page (title "YouTube Channel Analytics and Report"; subscribers, views, estimated earnings per docs) — **fields not inspected** | none | **Y 200**, text/html, 169,801 B; robots allows channel pages (disallows `/youtube/video-tracker`, `/tools/…`, `/youtube/news/`, `/affiliate`); apex host 301 → `www` | none published | Home OK by the rule (non-YouTube host), but not recommended. ToS (read today): §10.2 bars crawling and reselling/integrating the data |
| T7 | ViewStats | `www.viewstats.com/@<handle>` | channel/video analytics (SPA) | none | **Y 308** (redirect not followed; likely JS-rendered); robots allows `/` except `/pro/`, `/mobile/`, `/iframe/`… | none published | Home OK by the rule (non-YouTube host), but not recommended. — |
| T8 | vidIQ / TubeBuddy (extensions, MCP) | extension overlays, `mcp.vidiq.com/mcp` | outliers, similar thumbnails, keyword scores, estimated earnings | paid login | **not probed — login/paywall** | plan quotas | Home OK by the rule (non-YouTube host), but not recommended. vendor ToS unread |
| T9 | Google Trends | `trends.google.com` (UI, undocumented RSS), Trends API (alpha) | relative interest 0–100; API: 5-year window (1,800 days), daily→yearly aggregation, consistent scaling across requests | none / approved tester | **not probed — outside S7's probe list**; web search today: API announced 2025-07-24, still alpha/gated | — | Home OK by the rule (non-YouTube host). `pytrends` archived 2024-08-10 |
| T10 | Invidious / Piped public instances | `<instance>/api/v1/videos/<id>` | YouTube metadata through a proxy | none | **not probed — mirrors YouTube access from third-party IPs; flaky; AGPL** | instance-specific | Home OK by the rule (non-YouTube host), but not recommended. Avoid |

**Search-results-page row group (from docs, nothing probed).**

| Engine | What a results page gives | Block risk | Verdict |
|---|---|---|---|
| YouTube `/results` (Y6) | video renderers with view/age text | high; robots-disallowed | No |
| Google web search HTML | snippets for `site:youtube.com` queries | CAPTCHA at `google.com/sorry` after bursts (also noted in `browser-use` skill: stop, never solve) | No |
| Bing | Search API **retired 2025-08-11** (Microsoft lifecycle notice, via search today); replacement "Grounding with Bing" returns agent answers, not raw results | HTML scraping bannable | No |
| DuckDuckGo HTML | `html.duckduckgo.com/html/?q=` snippets; no search API (Instant Answer only) | rate-limit/anomaly pages | No |
| Google Custom Search JSON API | whole-web search through an API | closed to new customers; **shutdown 2027-01-01** (web search today) | No |
| Brave/Exa/Firecrawl search | paid or keyed APIs | — | Possible for *non-YouTube* research (this session used Firecrawl/WebSearch only for docs and ToS pages) |

## 5. Public / creator-only / partial matrix

**Home rule (owner rule 2026-10-21):** every route below that goes through a YouTube host (CDN, watch page, capture, storyboards, the keyed APIs) runs on the remote server only; from home only stored data and non-YouTube sources work.

**Legend.** **PUBLIC** = any channel, from stored API data or a public page. **PARTIAL** = only a proxy, a subset of videos, or a gated route. **CREATOR-ONLY** = needs the channel owner's Studio / Analytics OAuth. "Replacement" = the contract §3 proxy to write next to the number.

### 5.1 Every §4 atom

| Atoms (contract §4) | Class | Route | Replacement / note |
|---|---|---|---|
| `video_id, channel_id, published, duration_s, views, likes, comments` | PUBLIC | Data API (stored 2026-10-15); `likes` null on 35, `comments` null on 2 (hidden/disabled) | — |
| `lane, canonical_niche, target, content_origin, vocal_label, persona_label` | PUBLIC (own labels) | `classification-272.csv`, `labels-2026-10-15.json` — labeller judgements from text, not YouTube fields | label: "labeller judgement" |
| `age_days, vpd, eligible, window, hit` | PUBLIC (derived) | from stored fields; `hit` is views-based | `hit` = "proxy for CTR" when set against thumbnail atoms |
| `premiere` | PARTIAL | `liveStreamingDetails` present = premiere/live **proxy** | always write "premiere proxy" |
| `title_len, title_has_year, title_template, season, function, mood, vocal_hint` | PUBLIC | title text | — |
| `has_chapters, track_count, tracks_source, desc_len, tags_count` | PUBLIC | description and `snippet.tags` | tracklists on only 22.5 % of eligible videos |
| `thumb_url` | PUBLIC | stored `thumb` | — |
| `thumb_res, w, h, phash, palette, red_share, warm_share, sat_mean, val_mean, contrast, has_text, text_share, face_count, layout, reuse_group, reuse_prev_dist` | PUBLIC (current image only) | CDN `i.ytimg.com` (Y4) | no history of earlier thumbnails; vs `hit` = "proxy for CTR" |
| `d12, d23, d13, static_proxy` | PUBLIC (proxy) | CDN auto-frames `hq1–3` (Y5) | "static proxy (3 auto-frames)" |
| `http_status, heat_n, heat_peak1_s, heat_peak2_s, heat_peak3_s, heat_peak1_score, heat_intro_drop, heat_mean` | PARTIAL | watch-page heatmap (Y2): only videos YouTube shows "Most replayed" for; 429 risk | relative replay intensity, **not** retention; "proxy for retention" |
| `chapters_n, track_at_60s, track_at_peak1, track_at_peak2, peak_track_is_first` | PARTIAL | chapters/timestamps from watch page or description | only where a tracklist exists |
| `probes, motion_mean, static, animated, visual_kind, loop_s, cuts_per_min, mascot_hint` | PARTIAL / gated | capture (owner decision 1) **or** storyboards (Y9, unmeasured) **or** `hq1–3` | `static_proxy` (3 frames) for the many; storyboards may add cut rate/loops; `mascot_hint` stays `""` |
| `clip_at_s, clip_reason, bpm, bpm_octave_flag, key, key_conf` | PARTIAL / gated | only from audio (§6); no API gives audio features | channel-level `vocal_label`, `vocal_hint`, `track_count` from text; BPM/key have **no** public substitute |
| `vocals, lyrics_lang, words_per_min, lyrics_theme, rhyme_scheme` | PARTIAL / gated | whisper over captured audio; captions endpoints are robots-disallowed and the API's `captions.download` is owner-only | `vocal_label`/`vocal_hint`; lyric atoms only for the pilot |
| `genre_tags, mood_tags, instrument_tags` | PARTIAL / gated | CLAP over captured audio | title mood/function tags (S1) |

### 5.2 Items the owner named that are not atoms

| Item | Class | Why | What replaces it |
|---|---|---|---|
| **Retention % / average view duration / audience retention curve** | CREATOR-ONLY | Analytics API `averageViewPercentage`, `audienceWatchRatio` + `elapsedVideoTimeRatio` need the owner's OAuth (metrics page fetched today) | "Most replayed" heatmap (relative replay intensity) + likes per 1k = "proxy for retention"; later the owner's *own* channels via Studio or Supermetrics |
| **CTR / impressions** | CREATOR-ONLY | Studio → Reach tab; no thumbnail-impression/CTR metric on the Analytics API metrics page fetched today | `hit` (views-based) and thumbnail atoms vs `hit` = "proxy for CTR" |
| **Test & Compare thumbnails** | CREATOR-ONLY | Results (Winner / Preferred / None, by watch-time share) live in Studio's Reach report; no API found | `reuse_group`/`reuse_prev_dist` (does a channel keep or rotate a thumbnail), DeArrow alternatives (T2), Wayback captures |
| **Thumbnail change history** | NOT PUBLIC → own snapshots | YouTube shows only the current image | own re-fetch of the CDN image on later dates (pHash drift — remote server only; start the clock when the server exists), Wayback CDX (W1; sparse for tail videos) |
| **Regional / language thumbnails** | CREATOR-ONLY | "Localized thumbnails" per language, broadly rolled out from March 2026 (news, via search today); viewers get the version for their language; an anonymous fetch from this Mac sees one variant | none — owner set it as non-priority; do not use proxies/VPN to probe |
| Dislikes | CREATOR-ONLY (private) | `dislikeCount` returned only to the owner | RYD estimate (T3), private research only |
| Traffic sources, audience country/age, subscribers gained, revenue | CREATOR-ONLY | Analytics API, owner OAuth | channel `country`, comment `lang`, title language |
| Subscriber count | PARTIAL | public but rounded to 3 significant digits; can be hidden | — |

## 6. Browser audio analysis (no official API)

### 6.1 What exists on this Mac (read today; nothing run)
- `~/.claude/skills/browser-use/youtube-audio/capture.js` (52 lines): runs in the open watch tab, `video.captureStream()` → `MediaRecorder` (audio/webm, opus, 160 kbps) → base64 back to the caller. **Real time** (a 45 s clip takes 45 s), element muted but still captured, waits out pre-roll ads (≤ 120 s), throws `ad during clip`, fails if < 80 % of the requested seconds played.
- `analyze.py` (160 lines, `uv` inline deps librosa, numpy, torch, transformers): per clip BPM (librosa beat tracker), key (+ confidence), loudness, spectral brightness, CLAP zero-shot tags (genre 48 / mood 20 / instrument 25 / vocals 7 / production 10 labels; no bedroom-R&B, no function or season labels), whisper lyrics with `has_vocals` (≥ 8 words after dropping `no_speech_prob ≥ 0.6`). First run downloads ~1.5 GB (`laion/clap-htsat-unfused`). `--selftest` exists.
- Status: "not tested on real YouTube". The `browser-use` CLI is not on PATH here; `uv`, `ffmpeg`, `whisper`, `yt-dlp`, `node` are.

### 6.2 How each method works

| Method | Mechanism | Output | Strength | Weakness |
|---|---|---|---|---|
| **A. `captureStream` + `MediaRecorder`** (capture.js) | Record the playing `<video>` element's audio in page; hand the blob to local Python | a clip (opus/webm) | exact bytes YouTube plays; any second can be targeted (peaks, minute 1) | real time; ads; a headless profile must autoplay; the file exists at least in memory |
| **B. Web Audio `AnalyserNode` in the page** | `createMediaElementSource(video)` → `AnalyserNode`/`AudioWorklet`; compute RMS, spectral centroid, onset envelope, chroma in JavaScript during playback (e.g. Meyda-style features) | **numbers only** — no audio file ever exists | strongest data-minimisation story | still real-time and still "capture"; BPM/key less accurate than librosa; CLAP/whisper not possible in-page without heavy WASM |
| **C. Offline librosa** | beat tracking, chroma → Krumhansl-Kessler key, loudness on the clip | `bpm`, `key`, `key_conf` | mature, ISC licence | octave errors ×2 / ×0.5 → keep `bpm_octave_flag` and check against genre windows (R&B 60–95, lo-fi 70–90, house 118–128) |
| **D. CLAP** | zero-shot similarity between 10 s windows and text labels | `genre_tags`, `mood_tags`, `instrument_tags` | no training | fixed label list; add labels (bedroom R&B, dance R&B, sleep, study…) in `GROUPS`; the larger music CLAP gave near-random embeddings (2026-10-16 note) |
| **E. whisper** | ASR on the clip | `vocals`, `lyrics_lang`, `words_per_min`, then theme/rhyme from text that is never saved | already installed | invents words on instrumentals → trust `has_vocals` only |
| **F. `yt-dlp -x --download-sections`** (not run) | downloads the audio track | a file | fast: seconds per clip *(est.)* | a **download**: owner rule 2026-10-12, ToS item 1, III.E.1.a; bot check noted 2026-10-16; never against YouTube here |
| **G. `agent-reach transcribe <url>`** (not run) | yt-dlp + whisper | transcript | convenient | same as F |
| **H. No audio at all** | heatmap peaks (Y2), chapters/tracklists, title/description words, labeller `vocal`, storyboards/hq1–3 for visuals | text-level atoms | no capture risk | no BPM/key/lyrics |

### 6.3 Throughput per video (estimates — nothing was captured)
- Capture: 4 clips × 45 s (minute 1, peak 1, peak 2, middle) = **3.0 min** real time, plus page load and ad waits (0.5–2 min typical, up to 2 min per pre-roll) → **3.5–5 min per video**, one tab at a time (one shared lane; two agents in one browser capture each other's tab).
- Analysis (CPU, after capture): librosa ≈ 2–5 s per clip, CLAP ≈ 5–15 s, whisper `small` ≈ 10–30 s per 45 s clip → **1–3 min per video**, so **≈ 4.5–8 min per video** end to end. Not measured here (installing torch/CLAP is forbidden for S7).
- Totals *(est.)*: 20-video pilot ≈ 1.5–2.7 h; 123 replicable channels × 1 video ≈ 9–16 h; the 502 core pairs ≈ 38–67 h. At S4's cap of 20 videos/day the full core sample would take 25 days. So audio is a **sample**, never a census; atoms for the rest come from text, heatmap, hq1–3.

### 6.4 Legal and rule notes (read today unless marked)
- **Developer Policies III.E.1.a** (page updated 2026-10-15): API clients may not download, cache or store copies of YouTube audiovisual content without YouTube's written approval. **III.I.7**: may not separate, isolate or modify the audio or video component — an audio-only clip is exactly that. Both are written for API clients: the finder uses the shared API key, so a capture tool run by the same owner is not clearly separable (the earlier research flagged a possible reach to the key, unproven).
- **YouTube ToS** (Permissions and Restrictions): no copying/downloading without permission; no bypassing features that restrict copying; no bots/crawlers except search engines under robots.txt. An anonymous headless browser does not change this.
- **Temporary clips do not make capture compliant.** Deleting a clip after feature extraction fixes storage, not the act of capturing; the project research rejected "capture, then delete" (`docs/2026-10-14-project-context-course.md:1212-1213`). The risk is the owner's to accept (decision 1).
- **Lyrics:** transcripts are never printed, logged or saved; never pasted into Suno (the skill's own rule). Only derived labels (`lyrics_theme`, `rhyme_scheme`, `words_per_min`) are kept.
- **Content red lines still apply** to anything learned from audio: no artist names in prompts, never feed reference audio to Suno, new music only.

### 6.5 Recommended path
1. **Now, from home (no YouTube access at all):** run only method H on stored data, plus the heatmap/chapters/storyboards **only after** they are collected on the remote server; calibrate `analyze.py` on *synthetic* audio made locally with `ffmpeg` (known BPM and key — its `--selftest` does this) and on the owner's own Suno files. Add the missing CLAP labels (bedroom R&B, dance R&B, sleep, study, driving, Christmas…) before any real run.
2. **If the owner says yes (decision 1) — later, on a server:** S4 pilot only — 20 videos, fresh never-logged-in headless Playwright profile on **a remote server in a different network that the owner picks (D15 in `product-architecture.md`)** — never this Mac, bee, the Mac mini or any other device on the home network (owner rule 2026-10-21; this Mac's IP already hit a wall, S3's 429 at 07:52:35Z). Owner answer 2026-10-20 (b): real capture runs on a server later; until then it stays dormant (build and offline tests only). No login, ≤ 20 videos/day, stop at the first wall (`YT_STOP`). Prefer **in-memory** handling: pipe the recorded blob into `ffmpeg -i pipe:0` / numpy so no audio file touches disk, and consider method B (numbers computed in the page) as the lower-footprint variant. Compare 4 clips per video; report BPM as a sampled range with `bpm_n_clips`.
3. **Do not scale** past the pilot without a second owner decision; do not use F/G (downloads) at all; do not use Browser Use Cloud, proxies or the owner's Chrome (Global Constraint 3).
4. **Storyboards (Y9) first** for the visual atoms (remote server only): if measured spacing is fine, `static/loop/cuts` need no capture at all, which removes half of what S4 would otherwise record.

## Appendix A — all unique Find-Skills hits

Format: `installs | gate | farm | skill id | query numbers (Qnn above)`. Gate **G** ≥ 1K, **O** 100–999, **C** < 100. Farm **F** = same skill name under ≥ 3 owners (install counts suspect). 788 unique of 980 raw hits, sorted by installs.

```text
installs | gate | farm | skill id | queries
813.7K | G | F | 101-skills/superpowers@ai-video-generation | 5,25,26,27,32,54,55
812.2K | G | - | 101-skills/superpowers@ai-avatar-video | 54
687.8K | G | - | mattpocock/skills@research | 12
671K | G | F | magentosh/superpowers@ai-video-generation | 25,26,27,32,54,55
506.4K | G | - | heygen-com/hyperframes@faceless-explainer | 54
496.3K | G | F | qu-skills/superpowers@ai-video-generation | 25,26,27,32,54,55
435K | G | F | prime-skills/runcomfy-agent-skills@image-to-video | 55
433.1K | G | F | prime-skills/runcomfy-agent-skills@seedance-v2 | 26
410.2K | G | - | prime-skills/runcomfy-agent-skills@kling-3-0 | 27
373.9K | G | - | prime-skills/runcomfy-agent-skills@elevenlabs-music-generation | 44,57
366K | G | - | prime-skills/runcomfy-agent-skills@ai-music | 57
352K | G | F | skills-shell/superpowers@ai-video-generation | 25,26,27,32,54,55
345.2K | G | F | its-a-skill-issue/superpowers@ai-video-generation | 25,26,27,32,54,55
330.4K | G | F | bankai-skills/superpowers@ai-video-generation | 25,26,27,32,54,55
232.1K | G | F | coreyhaines31/marketingskills@seo-audit | 7
190.3K | G | - | microsoft/playwright-cli@playwright-cli | 35
189.7K | G | - | gencraft-labs/skills@ai-music | 57
186.6K | G | F | gencraft-labs/skills@image-to-video | 55
181.9K | G | - | anthropics/skills@webapp-testing | 35
160K | G | - | coreyhaines31/marketingskills@content-strategy | 52
153.5K | G | F | 101-skills/superpowers@agent-browser | 35,36
141.7K | G | - | heygen-com/hyperframes@hyperframes-media | 22,23,44,47
130.6K | G | - | coreyhaines31/marketingskills@ad-creative | 54
130.2K | G | - | antibrow/anti-detect-browser-skills@anti-detect-browser | 35
125.8K | G | F | magentosh/superpowers@agent-browser | 35,36
118.2K | G | - | coreyhaines31/marketingskills@churn-prevention | 8
102.1K | G | F | 101-skills/superpowers@python-executor | 32,36
102.1K | G | F | 101-skills/superpowers@web-search | 36
99.8K | G | - | antibrow/anti-detect-browser-skills@browser-mcp-agent | 35
97.6K | G | - | browser-use/browser-use@browser-use | 35,36
96.2K | G | - | currents-dev/playwright-best-practices-skill@playwright-best-practices | 35
95.8K | G | - | liarjsdev/liarjs-skills@browser-fingerprint-audit | 19
95.6K | G | - | liarjsdev/liarjs-skills@fingerprint-ci-gate | 36
95.5K | G | - | liarjsdev/liarjs-skills@playwright-stealth-verify | 35
94K | G | F | qu-skills/superpowers@agent-browser | 35,36
93.8K | G | - | higgsfield-ai/skills@higgsfield-youtube-thumbnail | 1,5
83.5K | G | F | magentosh/superpowers@python-executor | 32,36
83K | G | F | magentosh/superpowers@web-search | 36
82.8K | G | F | coreyhaines31/marketingskills@video | 27
80.7K | G | - | coreyhaines31/marketingskills@social | 52
67K | G | - | coreyhaines31/marketingskills@social-content | 52
66.2K | G | F | skills-shell/superpowers@agent-browser | 36
64.9K | G | F | its-a-skill-issue/superpowers@agent-browser | 36
64.8K | G | - | coreyhaines31/marketingskills@marketing-plan | 8
62.4K | G | F | qu-skills/superpowers@python-executor | 32
62.1K | G | F | qu-skills/superpowers@web-search | 36
61.7K | G | F | bankai-skills/superpowers@agent-browser | 36
60.8K | G | - | firecrawl/skills@firecrawl-build-interact | 36
53K | G | - | resciencelab/opc-skills@seo-geo | 49
51.7K | G | F | 101-skills/superpowers@storyboard-creation | 58
51.5K | G | F | 101-skills/superpowers@youtube-thumbnail-design | 1
49.3K | G | - | mvanhorn/last30days-skill@last30days | 1
45.4K | G | - | clerk/skills@clerk-testing | 35
44K | G | F | skills-shell/superpowers@web-search | 36
42.1K | G | F | magentosh/superpowers@storyboard-creation | 58
42.1K | G | F | magentosh/superpowers@youtube-thumbnail-design | 1
41K | G | - | google-labs-code/stitch-skills@remotion | 54
38.3K | G | - | nextlevelbuilder/ui-ux-pro-max-skill@design | 1,1
37.6K | G | - | samber/cc-skills-golang@golang-stay-updated | 1,41
36.6K | G | - | nextlevelbuilder/ui-ux-pro-max-skill@banner-design | 1,1
35.6K | G | - | coreyhaines31/marketingskills@influencer-marketing | 1,41
31.6K | G | - | minimax-ai/cli@mmx-cli | 54
31K | G | F | qu-skills/superpowers@storyboard-creation | 58
30.9K | G | F | qu-skills/superpowers@youtube-thumbnail-design | 1
30.2K | G | - | jimliu/baoyu-skills@baoyu-url-to-markdown | 1,4
22.6K | G | - | openclaw/openclaw@summarize | 1,4
21.4K | G | - | jimliu/baoyu-skills@baoyu-youtube-transcript | 1,4,5
18.1K | G | - | github/awesome-copilot@playwright-generate-test | 35
16.4K | G | - | riekelt/technical-writer@writing-postmortems | 11
16.1K | G | - | apify/agent-skills@apify-ultimate-scraper | 2,3,38,39,42
16K | G | - | cathrynlavery/diagram-design@diagram-design | 9
15.9K | G | - | wshobson/agents@kpi-dashboard-design | 8
15.7K | G | - | cloudflare/skills@k2 | 8
15.6K | G | - | mbfinotti/advertising-skills@ad-creative-brief | 29
15.6K | G | - | mbfinotti/advertising-skills@ad-creative-fatigue | 7
14.8K | G | - | github/awesome-copilot@playwright-explore-website | 35
13.7K | G | - | github/awesome-copilot@playwright-automation-fill-in-form | 35
13.5K | G | - | affaan-m/ecc@video-editing | 30,32
12.8K | G | - | lignertys/reddit-research-skills@reddapi | 49
12.2K | G | - | volcengine/mediakit-cli@byted-mediakit-shared | 32
11.9K | G | - | hexiaochun/seedance2-api@seedance2-api | 32
11.5K | G | F | 101-skills/superpowers@seedance | 44,57
11.1K | G | - | digitalsamba/claude-code-video-toolkit@ffmpeg | 30
11.1K | G | - | minimax-ai/minimax-h3@h3-prompt-writing | 22,44,57
10K | G | - | elevenlabs/skills@music | 22,23,44,57
10K | G | - | google-gemini/gemini-skills@gemini-live-api-dev | 43
10K | G | - | klingai-tech/skills@kling-cli | 27
9.9K | G | - | lignertys/reddit-research-skills@reddit-research | 12
9.9K | G | - | mbfinotti/partnerships-skills@partner-economics | 11
9.9K | G | - | mbfinotti/partnerships-skills@partner-ecosystem | 11
9.5K | G | - | affaan-m/ecc@fal-ai-media | 27
8.9K | G | F | magentosh/superpowers@seedance | 44,57
8.8K | G | - | ljagiello/ctf-skills@ctf-forensics | 11
8.3K | G | - | openai/skills@playwright | 35
7.9K | G | - | grafana/skills@dashboarding | 9
7.8K | G | - | samber/developer-relations-skills@developer-keyword-research | 49
7.8K | G | - | samber/developer-relations-skills@devrel-content-calendar | 52
7.8K | G | - | samber/developer-relations-skills@docs-seo | 49
7.8K | G | - | samber/developer-relations-skills@technical-video-script | 56
7.7K | G | - | samber/developer-relations-skills@tech-podcast-interview-prep | 41,42
7.4K | G | - | brightdata/skills@search | 37
7.2K | G | - | rorkai/app-store-connect-cli-skills@asc-build-lifecycle | 8
6.9K | G | F | qu-skills/superpowers@seedance | 44,57
6.8K | G | F | aaron-he-zhu/seo-geo-claude-skills@keyword-research | 49
6.7K | G | F | lackeyjb/playwright-skill@playwright-skill | 35
6.5K | G | F | every-app/open-seo@keyword-research | 37,49
6.2K | G | - | every-app/open-seo@link-prospecting | 37
6.2K | G | - | samber/developer-platform-skills@integration-partnership-strategy | 8
6.2K | G | F | testdino-hq/playwright-skill@playwright-skill | 35
6.1K | G | - | claude-office-skills/skills@google-ads-manager | 49
6.1K | G | - | iannuttall/seo@seo | 7,49
6K | G | - | claude-office-skills/skills@telegram-bot | 33
6K | G | - | wondelai/skills@hooked-ux | 8
5.8K | G | - | affaan-m/ecc@marketing-campaign | 52
5.8K | G | - | agents365-ai/drawio-skill@drawio-skill | 17
5.4K | G | - | openai/skills@playwright-interactive | 35
5.4K | G | - | vercel/chat@chat-sdk | 33
5.4K | G | - | wondelai/skills@improve-retention | 8
5.3K | G | - | trailofbits/skills@constant-time-analysis | 11
5.1K | G | - | jeffallan/claude-skills@playwright-expert | 35
5K | G | - | wondelai/skills@drive-motivation | 8
4.9K | G | - | aaron-he-zhu/seo-geo-claude-skills@serp-analysis | 37
4.7K | G | - | claude-office-skills/skills@seo-optimizer | 49
4.7K | G | F | skills-shell/superpowers@seedance | 44,57
4.6K | G | - | affaan-m/ecc@taste | 44,57,58
4.6K | G | - | claude-office-skills/skills@customer-success | 8
4.5K | G | - | grafana/skills@mimir | 8
4.5K | G | F | its-a-skill-issue/superpowers@seedance | 44,57
4.4K | G | - | appeeky/aso-skills@aso-audit | 49
4.1K | G | - | lobehub/lobehub@hotkey | 7
4K | G | - | agricidaniel/claude-ads@ads-competitor | 49
4K | G | F | bankai-skills/superpowers@seedance | 44,57
3.9K | G | - | giuseppe-trisciuoglio/developer-kit@drawio-logical-diagrams | 17
3.9K | G | - | samber/dev-event-organizer-skills@corporate-event-strategy | 8
3.9K | G | - | samber/dev-event-organizer-skills@event-social-media | 52
3.9K | G | - | samber/dev-event-organizer-skills@tech-podcast-youtube-channel | 41
3.9K | G | F | sickn33/agentic-awesome-skills@playwright-skill | 35
3.9K | G | - | starchild-ai-agent/official-skills@web-crawler | 2,4,40
3.9K | G | - | zc277584121/marketing-skills@raw-video-processing | 30
3.8K | G | - | nomadamas/k-skill@naver-ad-performance | 7
3.8K | G | - | samber/cc-skills@site-launch-checklist | 49
3.8K | G | - | samber/dev-event-organizer-skills@event-volunteers | 8
3.7K | G | - | agricidaniel/claude-ads@ads-youtube | 56
3.6K | G | F | anthropics/knowledge-work-plugins@seo-audit | 49
3.6K | G | F | appeeky/aso-skills@keyword-research | 49
3.6K | G | - | appeeky/aso-skills@monetization-strategy | 8
3.6K | G | - | forcedotcom/sf-skills@platform-encryption-configure | 18
3.6K | G | - | openclaw/openclaw@video-frames | 30
3.6K | G | - | sickn33/agentic-awesome-skills@telegram-bot-builder | 33
3.5K | G | - | appeeky/aso-skills@competitor-analysis | 49
3.5K | G | - | appeeky/aso-skills@metadata-optimization | 49
3.4K | G | F | intellectronica/agent-skills@youtube-transcript | 4
3.4K | G | - | markdown-viewer/skills@bpmn | 17
3.3K | G | - | appeeky/aso-skills@app-analytics | 8
3.3K | G | - | appeeky/aso-skills@retention-optimization | 8
3.3K | G | - | kostja94/marketing-skills@youtube-seo | 5,39,40,41
3.3K | G | - | minimax-ai/minimax-h3@brand-promo-video-generator | 57
3.3K | G | - | minimax-ai/minimax-h3@music-video-subtitle-generator | 57
3.2K | G | - | anthropics/knowledge-work-plugins@campaign-plan | 52
3.2K | G | - | appeeky/aso-skills@review-management | 8
3.1K | G | - | markdown-viewer/skills@vega | 9
3K | G | - | dexhunter/seedance2-skill@seedance-prompt-en | 22,44,57
3K | G | - | kostja94/marketing-skills@video-marketing | 39
3K | G | - | samuraigpt/generative-media-skills@muapi-cinema-director | 27
3K | G | - | wshobson/agents@before-you-build | 8
2.9K | G | - | anthropics/knowledge-work-plugins@performance-report | 11
2.9K | G | - | layerai/skills@layer-audio | 22,44
2.9K | G | - | layerai/skills@layer-video | 29
2.8K | G | - | anthropics/knowledge-work-plugins@comp-analysis | 8
2.8K | G | - | noizai/skills@characteristic-voice | 44
2.7K | G | - | apify/agent-skills@apify-trend-analysis | 38
2.7K | G | - | nexu-io/open-design@ai-music-album | 57
2.6K | G | - | apify/agent-skills@apify-competitor-intelligence | 42
2.6K | G | - | nexu-io/open-design@fal-kling-o3 | 27
2.6K | G | - | samuraigpt/generative-media-skills@muapi-youtube-shorts | 56
2.5K | G | - | agricidaniel/claude-blog@blog-outline | 37
2.5K | G | - | apify/agent-skills@apify-content-analytics | 3
2.4K | G | - | davila7/claude-code-templates@markitdown | 4
2.4K | G | - | iart-ai/motion-design-skills@beat-sync-editing | 17,57
2.4K | G | - | samuraigpt/generative-media-skills@muapi-youtube-thumbnail | 5,7
2.3K | G | - | iart-ai/motion-design-skills@logo-animation | 29
2.3K | G | - | marketcalls/vectorbt-backtesting-skills@optimize | 9
2.3K | G | - | triggerdotdev/skills@trigger-config | 30
2.2K | G | - | blacktwist/social-media-skills@content-calendar-sms | 52
2.2K | G | - | lingzhi227/agent-research-skills@figure-generation | 9
2.2K | G | - | refoundai/lenny-skills@retention-engagement | 8
2.2K | G | - | starchild-ai-agent/official-skills@tg-bot-binding | 33
2.1K | G | - | blacktwist/social-media-skills@hook-writer-sms | 5,40
2.1K | G | - | sickn33/agentic-awesome-skills@youtube-summarizer | 4
2.1K | G | - | zeropointrepo/youtube-skills@youtube-full | 4,41
2K | G | - | blacktwist/social-media-skills@content-strategy-sms | 52
2K | G | - | brightdata/skills@brightdata-cli | 2,37
2K | G | - | calm-north/seojuice-skills@target-serp | 37
2K | G | - | k-dense-ai/scientific-agent-skills@seaborn | 9
2K | G | - | mckruz/comfyui-expert@comfyui-workflow-builder | 24
2K | G | - | n8n-io/skills@n8n-agents-official | 33
2K | G | - | nashsu/autocli-skill@autocli | 7
2K | G | F | styleof/superpowers@ai-video-generation | 27
1.9K | G | - | atxp-dev/cli@atxp | 44,57
1.9K | G | - | google-gemini/gemini-skills@gemini-omni-flash-api | 30
1.9K | G | - | kostja94/marketing-skills@google-search-console | 7
1.9K | G | - | mckruz/comfyui-expert@comfyui-api | 24
1.8K | G | F | aaron-he-zhu/aaron-marketing-skills@keyword-research | 49
1.8K | G | - | appeeky/aso-skills@creator-ugc-marketing | 56
1.8K | G | - | blacktwist/social-media-skills@caption-writer-sms | 40,56
1.8K | G | - | brightdata/skills@bright-data-best-practices | 37
1.8K | G | F | brightdata/skills@seo-audit | 37
1.8K | G | - | iart-ai/tiktok-video-skills@short-form-video | 29,56
1.8K | G | - | k-dense-ai/scientific-agent-skills@deeptools | 9
1.7K | G | - | intellectronica/agent-skills@markdown-converter | 4
1.7K | G | - | nodeops-app/skills@createos | 33
1.7K | G | - | theplasmak/faster-whisper@faster-whisper | 4
1.6K | G | - | minimax-ai/skills@minimax-music-gen | 44
1.6K | G | - | recoupable/release-management@release-management | 58
1.5K | G | F | charlie947/social-media-skills@youtube-thumbnail | 5
1.5K | G | - | fabriqaai/ffmpeg-analyse-video-skill@ffmpeg-analyse-video | 30
1.5K | G | - | github/awesome-copilot@threat-model-analyst | 9
1.5K | G | - | nexscope-ai/amazon-skills@amazon-keyword-research | 12,49
1.5K | G | - | sundial-org/awesome-openclaw-skills@ffmpeg-video-editor | 30
1.4K | G | - | aaron-he-zhu/aaron-marketing-skills@content-gap-analysis | 52
1.4K | G | - | anthropics/knowledge-work-plugins@run-campaign | 11
1.4K | G | - | charlie947/social-media-skills@niche-research | 12
1.4K | G | F | kostja94/marketing-skills@keyword-research | 49
1.4K | G | - | nexscope-ai/ecommerce-skills@ecommerce-growth-strategy | 11
1.3K | G | - | aaron-he-zhu/aaron-marketing-skills@serp-analysis | 37
1.3K | G | - | aaron-he-zhu/aaron-marketing-skills@serp-markup-builder | 37
1.3K | G | - | aaron-he-zhu/aaron-marketing-skills@short-video-scripter | 29
1.3K | G | - | ai-native-camp/camp-2@content-digest | 4
1.3K | G | - | antvis/chart-visualization-skills@antv-g2-chart | 9
1.3K | G | - | charleswiltgen/axiom@axiom-media | 16
1.3K | G | - | curiositech/some_claude_skills@video-processing-editing | 30
1.3K | G | - | iart-ai/tiktok-video-skills@countdown-video | 29
1.3K | G | - | kostja94/marketing-skills@content-strategy | 52
1.3K | G | - | mckruz/comfyui-expert@comfyui-prompt-engineer | 24
1.3K | G | - | minimax-ai/minimax-music3@music-caption-rewriter | 22,23
1.3K | G | - | nexscope-ai/ecommerce-skills@ecommerce-competitor-analysis | 11
1.3K | G | - | nexscope-ai/ecommerce-skills@ecommerce-keyword-research | 49
1.3K | G | - | schwepps/skills@suno-music-creator | 20,58
1.2K | G | - | charlie947/motion-graphics-skills@motion-effects | 29
1.2K | G | - | kostja94/marketing-skills@content-marketing | 52
1.2K | G | - | kostja94/marketing-skills@traffic-analysis | 11
1.2K | G | - | mckruz/comfyui-expert@comfyui-video-pipeline | 24
1.2K | G | - | meowa-ai/meowa-skills@game-assets | 22,58
1.2K | G | - | nexscope-ai/amazon-skills@amazon-niche-finder | 12
1.2K | G | - | nexscope-ai/amazon-skills@amazon-sales-estimator | 12
1.2K | G | - | nexscope-ai/ecommerce-skills@ecommerce-content-marketing | 39,42
1.2K | G | - | nexscope-ai/ecommerce-skills@ecommerce-social-media-marketing | 52
1.2K | G | - | postplusai/postplus-skills@google-trends-research | 38
1.2K | G | - | rehan-remade/universal-modder@showcase-video | 40
1.2K | G | - | scrapecreators/social-media-research-skills@trend-discovery | 12
1.2K | G | - | thedotmack/claude-mem@mode-creator | 33
1.1K | G | - | charlie947/motion-graphics-skills@milestone-reveal | 29
1.1K | G | - | kostja94/marketing-skills@serp-features | 37
1.1K | G | - | kostja94/marketing-skills@youtube-ads | 39
1.1K | G | - | nvidia/skills@jetson-customize-clocks | 17
1.1K | G | - | postplusai/postplus-skills@youtube-research | 41
1.1K | G | - | samuraigpt/generative-media-skills@muapi-media-generation | 20,27
1.1K | G | - | scrapecreators/social-media-research-skills@competitor-social-research | 12
1.1K | G | - | scrapecreators/social-media-research-skills@content-repurposing | 52
1.1K | G | - | scrapecreators/social-media-research-skills@social-listening-brief | 12
1.1K | G | - | scrapecreators/social-media-research-skills@transcript-intelligence | 4
1.1K | G | - | serpdownloaders/skills@bilibili-downloader | 37
1.1K | G | - | serpdownloaders/skills@instagram-downloader | 37
1.1K | G | - | serpdownloaders/skills@serp-image-downloader | 37
1.1K | G | - | serpdownloaders/skills@skool-video-downloader | 37
1.1K | G | - | serpdownloaders/skills@tiktok-video-downloader | 37
1.1K | G | - | serpdownloaders/skills@unsplash-downloader | 37
1.1K | G | - | serpdownloaders/skills@vimeo-video-downloader | 37
1K | G | - | aaron-he-zhu/aaron-marketing-skills@audience-mapper | 12
1K | G | - | aaron-he-zhu/aaron-marketing-skills@content-amplifier | 52
1K | G | - | calesthio/openmontage@character-animation-qa | 30
1K | G | - | davila7/claude-code-templates@plotly | 9
1K | G | - | kostja94/marketing-skills@video-optimization | 6
1K | G | - | nexscope-ai/ecommerce-skills@brand-monitoring | 18,42
1K | G | - | nexscope-ai/ecommerce-skills@social-media-monitor | 42
1K | G | - | playableintelligence/game-creator@make-game | 29
1K | G | - | scrapecreators/social-media-research-skills@influencer-prospecting | 12
1K | G | - | shipshitdev/skills@youtube-video-analyst | 4
984 | O | - | pixverseai/skills@pixverse-ai-image-and-video-generator | 58
975 | O | - | calesthio/openmontage@acestep | 58
974 | O | - | aaron-he-zhu/aaron-marketing-skills@fatigue-frequency-manager | 7
972 | O | - | playableintelligence/game-creator@add-audio | 43
967 | O | - | mckruz/comfyui-expert@comfyui-troubleshooter | 24
963 | O | - | zeropointrepo/youtube-skills@youtube-search | 41
936 | O | - | guia-matthieu/clawfu-skills@whisper-transcription | 47
914 | O | - | alirezarezvani/claude-skills@content-creator | 52
909 | O | - | omer-metin/skills-for-antigravity@crypto-trading-bots | 33
908 | O | - | googlemaps/agent-skills@google-maps-platform | 9
908 | O | - | meshy-dev/meshy-3d-agent@meshy-3d-agent | 18
868 | O | - | aahl/skills@trendspyg | 38
856 | O | - | open-agent-power/oh-my-disk-cleaner@disk-cleaner | 18
837 | O | - | calesthio/openmontage@comfyui | 24
813 | O | - | zeropointrepo/youtube-skills@transcriptapi | 4,41
795 | O | - | zeropointrepo/youtube-skills@transcript | 4
792 | O | - | digitalsamba/claude-code-video-toolkit@acestep | 58
776 | O | - | apidojo-io/apidojo-skills@analyzing-youtube-competitor-channel-strategy | 41,42
764 | O | - | bryanwhl/ffmpeg-video-editor@ffmpeg-video-editor | 30
759 | O | - | apidojo-io/apidojo-skills@analyzing-competitor-youtube-content-strategy | 42
757 | O | - | zeropointrepo/youtube-skills@youtube-api | 2,4,41
755 | O | - | leonxlnx/cinetic@cinetic | 29
752 | O | - | anycap-ai/anycap@anycap-media-production | 58
752 | O | - | ecliptic-ai/skills@beat-sync-video-editing | 30
749 | O | - | davila7/claude-code-templates@browser-automation | 18
743 | O | - | mpstats-io/claude-code-skills@mpstats | 12
738 | O | - | apidojo-io/apidojo-skills@scraping-youtube-channel-info | 41
729 | O | - | atlascloudai/atlas-cloud-skills@atlas-cloud | 20
726 | O | - | zeropointrepo/youtube-skills@youtube-channels | 41
711 | O | - | apidojo-io/apidojo-skills@finding-youtube-channels-by-growth-rate | 41
708 | O | - | apidojo-io/apidojo-skills@scraping-youtube-channel-data | 2,41
704 | O | - | calesthio/openmontage@azure-speech-to-text | 47
704 | O | - | drshailesh88/integrated_content_os@social-media-trends-research | 12,38
702 | O | - | alirezarezvani/claude-skills@content-production | 52
701 | O | - | alirezarezvani/claude-skills@demo-video | 30
698 | O | - | syncfusion/react-ui-components-skills@syncfusion-react-diagram | 17
694 | O | - | zeropointrepo/youtube-skills@youtube-playlist | 4
692 | O | - | zeropointrepo/youtube-skills@youtube-data | 2,4,11,41
690 | O | - | calesthio/openmontage@lyria | 22,23
686 | O | - | social-media-skills/skills@content-calendar | 52
677 | O | F | badlogic/pi-skills@youtube-transcript | 4
674 | O | - | zeropointrepo/youtube-skills@yt | 41
671 | O | - | openclaudia/openclaudia-skills@content-calendar | 52
670 | O | - | mckruz/comfyui-expert@comfyui-character-gen | 24
660 | O | - | samuraigpt/generative-media-skills@muapi-social-pack | 56
658 | O | - | alchaincyf/huashu-skills@huashu-video-check | 7
657 | O | - | gasserane/personal-skills@video-content-analysis | 29
655 | O | - | joellewis/finance_skills@operational-risk | 18
645 | O | - | social-media-skills/skills@youtube-shorts | 56
638 | O | - | syncfusion/react-ui-components-skills@syncfusion-react-heatmap | 9
632 | O | - | asyrafhussin/agent-skills@laravel-ai-sdk | 43
631 | O | - | joellewis/finance_skills@workflow-automation | 17
622 | O | - | anycap-ai/anycap@anycap-human-interaction | 29
622 | O | - | coreyhaines31/makerskills@watch-video | 30
620 | O | - | pablostanley/efecto-plugin@efecto-social-media | 5,50,51
613 | O | - | badlogic/pi-skills@transcribe | 30
599 | O | - | arcmira/mcp@arcmira | 50,51
594 | O | - | every-app/open-seo@ai-prompt-research | 12
587 | O | - | alirezarezvani/claude-skills@autoresearch-agent | 7
585 | O | - | arcmira/mcp@company-watch | 51
585 | O | - | arcmira/mcp@compare-shows | 51
585 | O | - | arcmira/mcp@find-quotes | 51
578 | O | - | iart-ai/youtube-video-skills@youtube-intro-outro | 41
568 | O | F | openclaudia/openclaudia-skills@youtube-analytics | 2,3,11,39,41
567 | O | - | marks97/youtube-transcribe@youtube-transcribe | 4
558 | O | - | arcmira/mcp@person-research | 51
550 | O | - | convex/agent-skills@mike-convex-thumbnail | 5
543 | O | - | arcmira/mcp@sponsor-research | 51
543 | O | - | nousresearch/hermes-agent@songwriting-and-ai-music | 22
539 | O | - | mckruz/comfyui-expert@comfyui-inventory | 24
535 | O | - | jwynia/agent-skills@pptx-generator | 6
527 | O | - | hkuds/cli-anything@cli-anything-comfyui | 24
527 | O | - | jwynia/agent-skills@musical-dna | 16
524 | O | - | aviz85/claude-skills-library@youtube-uploader | 40
524 | O | - | mukul975/anthropic-cybersecurity-skills@analyzing-apt-group-with-mitre-navigator | 9
522 | O | - | mckruz/comfyui-expert@comfyui-lora-training | 24
521 | O | - | liang121/video-summarizer@video-summarizer | 30
518 | O | - | guia-matthieu/clawfu-skills@sound-design-film | 58
512 | O | - | social-media-skills/skills@suno | 20
511 | O | - | spotware/ctrader-skills@ctrader-mcp-servers | 7
497 | O | - | agiprolabs/claude-trading-skills@trading-visualization | 9
495 | O | - | ttfake92-lab/skills@yyl-video-thumbnail | 5
489 | O | - | openclaudia/openclaudia-skills@telegram-bot | 33
488 | O | - | iart-ai/freelance-motion-skills@video-delivery-specs | 40
487 | O | - | upload-post/upload-post-skill@upload-post | 3,30
484 | O | - | sugarforever/01coder-agent-skills@video-script | 40
481 | O | - | jwynia/agent-skills@lyric-diagnostic | 23
480 | O | - | glebis/claude-skills@pdf-generation | 33
477 | O | - | hummingbot/skills@hummingbot-deploy | 33
477 | O | - | oxbshw/watch-skill@watching-videos | 40
476 | O | F | openclaudia/openclaudia-skills@keyword-research | 12
476 | O | - | yoanbernabeu/supabase-pentest-skills@supabase-extract-service-key | 18
475 | O | - | bitwize-music-studio/claude-ai-music-skills@lyric-writer | 23
465 | O | - | runpod/runpod-plugins-official@runpod-comfyui-models | 24
461 | O | - | thedivergentai/game-dev-agentic-skills@godot-audio-systems | 17
453 | O | - | scenario-labs/skills@scenario-sprite-animation | 29
450 | O | - | josiahsiegel/claude-plugin-marketplace@ffmpeg-captions-subtitles | 30
446 | O | - | oxbshw/watch-skill@the-loop | 29
433 | O | - | bitwize-music-studio/claude-ai-music-skills@suno-engineer | 20,22
426 | O | - | wix/skills@wix-manage | 52
423 | O | - | mckruz/comfyui-expert@comfyui-video-production | 24
413 | O | - | mvanhorn/printing-press-library@pp-youtube | 2,5,11,12,42
402 | O | - | mckruz/comfyui-expert@comfyui-prompt-interview | 24
402 | O | - | remotion-dev/remotion@update-remotion-rust-ffmpeg | 30
393 | O | - | scenario-labs/skills@scenario-audio | 23,29
391 | O | - | linkfox-ai/linkfox-skills@linkfox-junglescout-product-database | 12
389 | O | - | nousresearch/hermes-agent@comfyui | 24
389 | O | - | scenario-labs/skills@scenario-video | 22
386 | O | - | mckruz/comfyui-expert@comfyui-research | 24
376 | O | - | fal-ai-community/skills@fal-regenerate-3d | 29
375 | O | - | mckruz/comfyui-expert@comfyui-voice-pipeline | 24
375 | O | - | narumiruna/telegram-bot@aiogram-framework | 33,34
374 | O | - | maxazure/video-editing-skill@video-editing | 29
373 | O | - | tondevrel/scientific-agent-skills@matplotlib | 9
372 | O | - | syncfusion/blazor-ui-components-skills@syncfusion-blazor-diagram | 17
363 | O | - | davila7/claude-code-templates@shap | 9
359 | O | - | noizai/skills@sound-fx | 23
355 | O | - | metabase/agent-skills@metabase-react-sdk-setup | 18
350 | O | - | tryflask/skills@flask-review | 29
347 | O | - | bitwize-music-studio/claude-ai-music-skills@plagiarism-checker | 23
346 | O | - | jacob-bd/gemini-notebook-mcp-cli@nlm-skill | 50,51
340 | O | - | skyworkai/skywork-skills@skywork-music-maker | 23,45
339 | O | - | mindmorass/reflex@ffmpeg-patterns | 30
337 | O | - | scenario-labs/skills@scenario-seedance-music-video | 23
336 | O | - | eachlabs/skills@youtube-video-generation | 56
335 | O | - | scenario-labs/skills@scenario-seedance | 22
333 | O | - | coreyhaines31/makerskills@deep-research | 42
333 | O | - | scenario-labs/skills@scenario-formats | 5
331 | O | - | wdkns/wdkns-skills@youtube-render-pdf | 40
329 | O | - | scenario-labs/skills@scenario-video-ads | 56
327 | O | - | alexander-zuev/agent-skills@product-research | 12
326 | O | - | scenario-labs/skills@scenario-elevenlabs | 22,29
326 | O | - | syncfusion/blazor-ui-components-skills@syncfusion-blazor-heatmap-chart | 9
325 | O | - | alirezarezvani/claude-skills@process-mapper | 17
325 | O | - | outscal/video-generator@shorts-script-personality | 56
322 | O | - | scenario-labs/skills@scenario-ace-step | 17,23
322 | O | - | scenario-labs/skills@scenario-minimax-music | 17,22,23
321 | O | - | coreyhaines31/makerskills@skillify | 29
320 | O | - | kamskans/pandastudio-skills@pandastudio | 50,51,56
318 | O | - | sanky369/vibe-building-skills@tweet-writer | 12
316 | O | - | indranilbanerjee/digital-marketing-pro@video-script | 5,40
313 | O | - | adamos486/skills@song-lyrics | 23
311 | O | - | bitwize-music-studio/claude-ai-music-skills@lyric-reviewer | 23
311 | O | - | scenario-labs/skills@scenario-caption-studio | 51,56
309 | O | - | liangdabiao/tikhub_api_skill@tikhub-api-helper | 2
305 | O | - | eachlabs/skills@eachlabs-voice-audio | 47
305 | O | - | syncfusion/angular-ui-components-skills@syncfusion-angular-diagram | 17
299 | O | - | beshuaxian/higgsfield-seedance2-jineng@seedance-social-hook | 56
292 | O | - | bytedance/deer-flow@music-generation | 22,23
292 | O | - | jimlee2048/skills@comfyui-nodes-dev | 24
289 | O | - | travisjneuman/.claude@audio-production | 58
282 | O | - | pbnicad/telegram-bot-grammy-skill@telegram-bot-grammy | 33
276 | O | - | casper-studios/casper-marketplace@video-production | 40
276 | O | - | martinholovsky/claude-skills-generator@speech-to-text | 47
270 | O | - | acedatacloud/skills@suno-music | 20,23
266 | O | - | patricio0312rev/skills@secrets-scanner | 18
262 | O | - | casper-studios/casper-marketplace@slack-automation | 11
260 | O | - | sparklabx/drawio-ai-kit@drawio-bpmn | 17
259 | O | - | dengineproblem/agents-monorepo@video-marketing | 39
258 | O | - | sjy051/music-composition@music-composition | 16,46
256 | O | - | decentraland/sdk-skills@audio-analysis | 16
256 | O | - | iamzhihuix/happy-claude-skills@video-processor | 47
254 | O | - | eachlabs/skills@google-ad-creative-generation | 5
254 | O | - | syncfusion/angular-ui-components-skills@syncfusion-angular-heatmap | 9
253 | O | - | anthropics/knowledge-work-plugins@performance-analytics | 11
250 | O | - | elementalsouls/claude-bughunter@hunt-api-misconfig | 18
249 | O | - | jakeschincariol/youtube-agent-skill@yt-shorts | 56
247 | O | - | jakeschincariol/youtube-agent-skill@yt-seo | 39
246 | O | - | bitwize-music-studio/claude-ai-music-skills@album-art-director | 22
246 | O | - | linkfox-ai/linkfox-skills@linkfox-google-trend-get-trend-by-keys | 38
243 | O | - | elementalsouls/claude-bughunter@hunt-saml | 18
240 | O | - | bitwize-music-studio/claude-ai-music-skills@pronunciation-specialist | 23
240 | O | - | s15039733700-cpu/pongfi-skills@pongfi-research | 51
237 | O | - | kajisho5/ffmpeg-skill@ffmpeg-skill | 40
237 | O | - | linkfox-ai/linkfox-skills@linkfox-google-trend-get-trend-by-time | 38
236 | O | - | stvlynn/dingtalk-wukong-skills@ctrip-flight-search | 7
235 | O | - | thedivergentai/game-dev-agentic-skills@godot-genre-rhythm | 17
234 | O | - | guia-matthieu/clawfu-skills@ai-video-concept | 56
233 | O | - | sugarforever/01coder-agent-skills@video-planner | 40
231 | O | - | bitwize-music-studio/claude-ai-music-skills@lyric-refiner | 23
229 | O | - | ada20204/qwen-voice@qwen-voice | 43
227 | O | - | bitwize-music-studio/claude-ai-music-skills@pre-generation-check | 22,23
225 | O | - | bitwize-music-studio/claude-ai-music-skills@clipboard | 22
223 | O | - | sugarforever/01coder-agent-skills@cover-design | 5
222 | O | - | dojocodinglabs/remotion-superpowers@remotion-production | 16,58
221 | O | - | yan-labs/yan-skills@rankup | 38
219 | O | - | finsilabs/awesome-ecommerce-skills@sales-reporting-dashboard | 11
218 | O | - | bitwize-music-studio/claude-ai-music-skills@researchers-security | 16
217 | O | - | nexu-io/open-design@hyperframes | 58
216 | O | - | publora/skills@telegram-post | 33
215 | O | - | bitwize-music-studio/claude-ai-music-skills@researcher | 16
215 | O | - | krusemediallc/arcads-claude-code@generate-youtube-thumbnail | 5
214 | O | - | nowork-studio/notfair-plugin@google-ads-landing | 7
212 | O | - | bitwize-music-studio/claude-ai-music-skills@researchers-verifier | 58
212 | O | - | nowork-studio/notfair-plugin@google-ads-copy | 7
211 | O | - | guia-matthieu/clawfu-skills@youtube-downloader | 42
209 | O | F | acedatacloud/skills@youtube | 2
209 | O | F | guimatheus92/mcp-video-analyzer@video | 51
205 | O | - | answerzhao/agent-skills@ASR | 43
205 | O | - | linkfox-ai/linkfox-skills@linkfox-google-trends-keyword | 38
204 | O | - | curiositech/some_claude_skills@bot-developer | 33
203 | O | - | camunda/skills@camunda-bpmn | 17
201 | O | - | guia-matthieu/clawfu-skills@revenue-attribution | 11
201 | O | - | manojbajaj95/claude-gtm-plugin@youtube-content | 5,40
200 | O | - | boraoztunc/skills@hyperframes | 58
199 | O | - | diskd-ai/groq-api@groq-api | 47
190 | O | - | spotware/ctrader-skills@ctrader-cli | 7
188 | O | - | boraoztunc/skills@hyperframes-media | 47
187 | O | - | hyperfx-ai/marketing-skills@seo-research | 38
186 | O | - | beatmagic/acestudio_agent_plugin@ace-studio-features | 43
185 | O | - | beatmagic/acestudio_agent_plugin@ace-studio-workflows | 43
184 | O | - | agilek/wireframer-skill@wireframer | 45
183 | O | - | manojbajaj95/claude-gtm-plugin@youtube-research | 2,42
181 | O | - | beatmagic/acestudio_agent_plugin@ace-studio-audio-plugins | 43
176 | O | - | cdeistopened/opened-vault@meta-ads-creative | 45
175 | O | - | hoodini/ai-agents-skills@fal-ai | 43
175 | O | - | melvynx/video-agent-skills@codex-images | 5
174 | O | - | acedatacloud/skills@google-search-console | 7
174 | O | - | nikhilbhansali/dataforseo-skill-claude@dataforseo | 38
173 | O | - | chanjing-ai/framevideo@framevideo-media | 47
170 | O | F | bmad-labs/skills@ai-multimodal | 2,16
169 | O | - | ace-step/ace-step-1.5@acestep-songwriting | 17
169 | O | - | proffesor-for-testing/agentic-qe@n8n-security-testing | 18
167 | O | - | linkfox-ai/linkfox-skills@linkfox-google-trends-rising | 38
166 | O | - | oakoss/agent-skills@tanstack-hotkeys | 18
164 | O | - | veniceai/skills@venice-audio-transcription | 47
162 | O | - | pawbytes/skill-suites@paw-mkt-video | 39
161 | O | - | finsilabs/awesome-ecommerce-skills@profit-margin-analysis | 11
157 | O | F | j-star-films-studios/vibecode-protocol-suite@google-trends | 38
155 | O | - | eliasmalmsandberg/google-ads-skills@google-ads-quality-score | 7
155 | O | - | twilio/ai@twilio-conversation-intelligence | 11
154 | O | - | posthog/ai-plugin@assessing-heatmaps | 9
151 | O | - | nunaught/suno-songwriting-skill@suno-songwriting | 20,21
150 | O | - | calesthio/generative-media-skills@social-short-production | 3
147 | O | - | syncfusion/wpf-ui-components-skills@syncfusion-wpf-heatmap | 9
145 | O | - | terminalskills/skills@davinci-resolve | 31
139 | O | - | bbeierle12/skill-mcp-claude@audio-analysis | 43
138 | O | - | even-realities/everything-evenhub@device-features | 43
134 | O | F | hyperfx-ai/marketing-skills@youtube | 39,40,42
132 | O | - | calesthio/generative-media-skills@music-supervision-scoring | 22
132 | O | - | jtydhr88/comfyui-custom-node-skills@comfyui-node-advanced | 24
132 | O | - | jtydhr88/comfyui-custom-node-skills@comfyui-node-packaging | 24
132 | O | - | zanecole10/software-tailor-skills@niche-research | 12
131 | O | - | melvynx/video-agent-skills@studio-script | 42
131 | O | - | membranedev/application-skills@piano | 46
129 | O | - | jtydhr88/comfyui-custom-node-skills@comfyui-node-basics | 24
128 | O | F | finpeakinc/frevana-skills@google-trends | 38
127 | O | - | contentstudioio/contentstudio-agent@contentstudio | 3
126 | O | - | dataforseo/dataforseo-toolkit-skill@dataforseo-toolkit | 38
124 | O | - | danielmiessler/lifeos@Apify | 2,51
124 | O | - | nicepkg/ai-workflow@content-trend-researcher | 3,38
123 | O | - | mvanhorn/printing-press-library@pp-suno | 20
119 | O | - | okou-ai/okou-skills@supadata | 2
118 | O | - | 101-skills/superpowers@speech-to-text | 47
116 | O | - | omnisocials/omnisocials-agent-skills@omnisocials | 3
113 | O | - | chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-social-editor | 31
112 | O | - | illyism/seo-skills@scribiz | 39
105 | O | - | sergebulaev/youtube-skills@youtube-marketing | 39,40,56
104 | O | - | calesthio/generative-media-skills@suno-music | 20
103 | O | - | manojbajaj95/claude-gtm-plugin@youtube-plan-new-video | 40
102 | O | - | clipcat-ai/clipcat-skill@clipcat | 16
101 | O | - | bbeierle12/skill-mcp-claude@audio-reactive | 16
101 | O | - | j-star-films-studios/vibecode-protocol-suite@youtube-pipeline | 56
100 | O | - | mathews-tom/armory@youtube-search | 40
100 | O | - | mmcmedia/openclaw-agents@shorts-creator | 56
100 | O | - | nikiandr/goose-skills@google-ad-scraper | 42
99 | C | - | ssheleg/telegram-dev@telegram-bots | 33
98 | C | - | chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-titles-and-lower-thirds | 31
98 | C | - | datadrivenconstruction/ddc_skills_for_ai_agents_in_construction@telegram-field-bot | 33
97 | C | - | composiohq/awesome-claude-skills@youtube-automation | 3,51
95 | C | - | calesthio/generative-media-skills@audio-reactive-video-composition | 43
92 | C | - | calesthio/generative-media-skills@assemblyai-transcription | 18
90 | C | - | dkyazzentwatwa/chatgpt-skills@audio-analyzer | 18
90 | C | - | ericosiu/ai-marketing-skills@closed-loop-analytics-upgrade | 3
90 | C | - | mahanaicoach/google-maps-scraper-kit@google-maps-scraper | 2
88 | C | - | chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-export-multi-platform | 31
87 | C | - | snailsploit/claude-red@offensive-api-abuse | 18
86 | C | - | ctrlcarlitos/skills@code-search | 7
84 | C | - | chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-audio-cleanup-podcast | 31
84 | C | - | chrisgliddon/bevy-skills@bevy-cargo-features | 43
84 | C | - | i18next/i18next-cli@i18next-localization | 18
83 | C | F | membranedev/application-skills@youtube-analytics | 3
81 | C | - | davincievans/bilibili-subtitle-download-skill@bilibili-subtitle-downloader | 31
81 | C | - | mvanhorn/printing-press-library@pp-google-trends | 38
80 | C | - | proffesor-for-testing/agentic-qe@qe-n8n-security-testing | 18
80 | C | - | thecraighewitt/skills@title-craft | 48
79 | C | - | chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-color-grade-webcam | 31
79 | C | - | genius-cai/finance-ai@python-telegram-bot | 33
79 | C | - | glebis/claude-skills@coaching-session-summarizer | 18
79 | C | - | mukul975/anthropic-cybersecurity-skills@configuring-snort-ids-for-intrusion-detection | 18
79 | C | - | rijans/agent-skills@telegram-serverless-bot | 33
78 | C | - | chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-troubleshooting | 31
77 | C | - | wellapp-ai/well@bpmn-workflow | 17
76 | C | F | eat-pray-ai/yutu@youtube | 2,3,39
74 | C | F | ibigqiang/feedgrab@video | 47
73 | C | - | chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-setup | 31
71 | C | - | oxylabs/agent-skills@video-data | 2
70 | C | - | chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-cut-screen-recording | 31
69 | C | - | nicepkg/ai-workflow@transcribe-and-analyze | 47
66 | C | - | alterlab-ieu/alterlab-academic-skills@alterlab-markitdown | 50,51
66 | C | - | bbeierle12/skill-mcp-claude@audio-router | 16
66 | C | - | bluzir/claude-code-design@wireframe | 45
66 | C | - | dkyazzentwatwa/chatgpt-skills@thumbnail-generator | 6
64 | C | F | ovachiever/droid-tings@whisper | 47
63 | C | - | oxylabs/agent-skills@oxylabs-video-data | 2
62 | C | - | jeffercb1/skill-bpmn-architect@bpmn-architect | 17
62 | C | - | nicepkg/ai-workflow@youtube-seo-optimizer | 39,42
61 | C | - | chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-devrel-project-template | 31
61 | C | - | kenneth-liao/ai-launchpad-marketplace@youtube-data | 2
61 | C | - | nicepkg/ai-workflow@thumbnail-concept-generator | 6
61 | C | - | nicepkg/ai-workflow@video-analytics-interpreter | 3
60 | C | - | architawr/claude-bpmn-skill@bpmn | 17
60 | C | F | samhvw8/dot-claude@ai-multimodal | 16,43
59 | C | - | ace-step/ace-step-1.5@acestep-lyrics-transcription | 47
59 | C | - | alphaonedev/openclaw-graph@openai-whisper | 47
59 | C | - | danielmiessler/lifeos@AudioEditor | 47
59 | C | - | mukul975/anthropic-cybersecurity-skills@detecting-deepfake-audio-in-vishing-attacks | 43
58 | C | - | diskd-ai/gemini-api@gemini-api | 43
57 | C | - | chaiwithjai/davinci-resolve-claude-skills@davinci-resolve-computer-use-training | 31
56 | C | - | archive-dot-com/creator-marketing-skills@metrics-normalization-formatter | 3
56 | C | - | joeseesun/qiaomu-suno-master@qiaomu-suno-master | 20
56 | C | - | maxgent-ai/maxgent-plugin@audio-transcribe | 47
56 | C | - | textops/textops-skills@transcription-speech-to-text-hebrew | 43
54 | C | - | frankxai/claude-skills-library@suno-ai-mastery | 20
54 | C | - | kenneth-liao/ai-launchpad-marketplace@youtube-research-video-topic | 42
53 | C | - | aiagentwithdhruv/skills@thumbnail-generator | 6
52 | C | - | cdeistopened/skill-stack@youtube-title-creator | 40
52 | C | - | syncfusion/javascript-ui-controls-skills@syncfusion-javascript-speech-to-text | 43
50 | C | - | alphaonedev/openclaw-graph@songsee | 19
50 | C | F | trpc-group/trpc-agent-go@whisper | 47
48 | C | - | aiagentwithdhruv/skills@youtube-outliers | 42
48 | C | - | tmoroney/auto-subs@davinci-resolve-fusion | 31
46 | C | - | alphaonedev/openclaw-graph@youtube-full | 3
44 | C | - | cam10001110101/claude-skills-base@code-to-music | 46
43 | C | - | aaaaqwq/agi-super-team@youtube-automation | 3,51
42 | C | F | hyperfx-ai/marketing-skills@youtube-transcript | 42
42 | C | - | pingidentity/ping-sdk-agent-skills@ping-orchestration-reactjs-davinci-sdk | 31
40 | C | - | fdarkaou/genviral-skill@genviral | 3
39 | C | - | nuwa-skills/davinci-skill@davinci-perspective | 31
38 | C | F | ezcat207/google-trends-skill@google-trends | 38
37 | C | - | sales-skills/sales@sales-lobstr | 50,51
37 | C | F | terryds/google-trends-skill@google-trends | 38
35 | C | - | varnan-tech/opendirectory@blog-cover-generator | 6
33 | C | F | firecrawl/ai-research-skills@whisper | 47
33 | C | F | qu-skills/superpowers@ai-social-media-content | 6
32 | C | - | binjuhor/shadcn-lar@ck:ai-multimodal | 16
32 | C | - | browser-act/skills@youtube-comments-api-skill | 42
32 | C | F | qu-skills/superpowers@ai-music-generation | 21
31 | C | F | magentosh/superpowers@ai-music-generation | 21
31 | C | F | magentosh/superpowers@ai-social-media-content | 6
30 | C | - | liuluhaixiu/davinci-autoedit-agent@davinci-resolve-editor | 31
29 | C | - | firecrawl/ai-research-skills@nemo-curator | 43
29 | C | - | microsoft/skills@podcast-generation | 43
28 | C | F | inference-sh/agent-skills@ai-social-media-content | 6
27 | C | - | 5mghost/skills-mmmmmghost-collections@use-youtube-data-mcp | 50,51
27 | C | - | adeonir/agent-skills@craft-ui | 45
27 | C | - | crawlora-org/crawlora-skills@google-trends-research | 38
26 | C | - | ciprianspiridon/davinci-resolve-mcp@davinci-resolve | 31
25 | C | - | ciprianspiridon/davinci-resolve-mcp@davinci-resolve-generate-plugin-list | 31
25 | C | - | ciprianspiridon/davinci-resolve-mcp@davinci-resolve-remove-silences-bad-takes-and-umms | 31
25 | C | - | jacob-bd/notebooklm-mcp@nlm-skill | 50
24 | C | - | ciprianspiridon/davinci-resolve-mcp@davinci-resolve-use-plugins | 31
22 | C | F | binhmuc/autobot-review@ai-multimodal | 16
22 | C | - | cdeistopened/content-os@meta-ads-creative | 45
22 | C | - | glincker/ableton-skills@chord-pro | 46
22 | C | - | secondwindai/creator-plugins@create-thumbnail | 6
21 | C | - | runapi-ai/suno@suno | 20
20 | C | - | 43college/43-agent-skills@kaiyu-suno-songwriter | 20
20 | C | - | deeployco/youtube-seo-skills@youtube-seo-thumbnail | 39
20 | C | - | frankxai/claude-skills-library@suno-prompt-architect | 20
20 | C | F | inference-sh/agent-skills@ai-music-generation | 21
19 | C | - | anysiteio/agent-skills@anysite-trend-analysis | 50
19 | C | F | binjuhor/shadcn-lar@ai-multimodal | 16
19 | C | - | deeployco/youtube-seo-skills@youtube-seo-competitor | 39
19 | C | - | glincker/ableton-skills@groove-builder | 45
19 | C | - | glincker/ableton-skills@tempo-coach | 45
19 | C | F | refly-ai/refly-skills@youtube | 3
19 | C | - | secondwindai/creator-plugins@create-song | 45
19 | C | - | sonilo-ai/skills@video-analysis | 16
18 | C | - | glincker/ableton-skills@producer-mode | 45
18 | C | - | ninehills/skills@music-listener | 16
17 | C | - | deeployco/youtube-seo-skills@youtube-seo | 39
17 | C | F | openclaw/skills@youtube-analytics | 3
17 | C | - | xianyu110/ecommerce-video-skills@cover-title-ab | 48
16 | C | - | aztech-1729/telegram-skills@telegram-bot-aiogram | 34
16 | C | - | coroboros/agent-skills@suno-produce | 20
16 | C | - | deeployco/youtube-seo-skills@youtube-seo-keywords | 39
16 | C | - | deeployco/youtube-seo-skills@youtube-seo-optimize | 39
16 | C | - | deeployco/youtube-seo-skills@youtube-seo-video | 39
16 | C | - | inbharatai/claude-skills@thumbnail-designer | 48
16 | C | - | ismail9k/skill-reel-cover-generator@reel-cover-generator | 6
16 | C | - | sam6dvpte34/social-media-skill@social-trend-monitor | 16
16 | C | F | the1studio/theone-training-skills@ai-multimodal | 16
15 | C | - | piapi-1/piapi-cli@piapi-cli | 21
14 | C | F | fabriqaai/fabriqaai-youtube-transcript@youtube-transcript | 51
14 | C | - | inference-sh/skills@ai-avatar-video | 53,54,55
14 | C | - | inference-sh/skills@ai-image-generation | 6,25,53,55
14 | C | F | inference-sh/skills@ai-video-generation | 1,2,6,25,26,27,32,53,54,55
14 | C | - | inference-sh/skills@remotion-render | 25,32,53,55
13 | C | - | cnemri/programmatic-music-skill@programmatic-music | 45
13 | C | F | genmedia-labs/skills@image-to-video | 55
13 | C | - | genmedia-labs/skills@seedance-2-5-image-to-video | 26,55
13 | C | - | genmedia-labs/skills@seedance-2-5-reference-to-video | 26
13 | C | - | jst-well-dan/skill-box@nlm-skill | 50
13 | C | F | skills-101/superpowers@ai-video-generation | 25,26,27,32,54,55
12 | C | F | doany-ai/skills@image-to-video | 55
12 | C | F | doany-ai/skills@seedance-v2 | 26
12 | C | - | frankxai/creator-skills@suno-ai-mastery | 20
12 | C | - | frankxai/creator-skills@suno-prompt-architect | 20
12 | C | - | hassancs91/claude-youtube-editor@youtube-packaging | 48
12 | C | F | inference-sh/skills@agent-browser | 36
12 | C | - | inference-sh/skills@agent-tools | 26
12 | C | - | inference-sh/skills@infsh-cli | 26
12 | C | F | inference-sh/skills@python-executor | 32,36
12 | C | F | inference-sh/skills@web-search | 36
12 | C | - | mutonby/openshorts@openshorts | 50
12 | C | - | runcomfy-com/skills@elevenlabs-music-generation | 44
12 | C | F | runcomfy-com/skills@image-to-video | 55
12 | C | - | runcomfy-com/skills@kling-3-0 | 27
12 | C | F | runcomfy-com/skills@seedance-v2 | 26
11 | C | F | halt-catch-fire/mutiny@ai-video-generation | 27,32,54
11 | C | F | halt-catch-fire/superpowers@ai-video-generation | 27,32,54
11 | C | F | inference-sh/skills@image-to-video | 25,26,55
11 | C | F | inference-sh/skills@storyboard-creation | 58
11 | C | - | inference-sh/skills@video-ad-specs | 1
11 | C | F | inference-sh/skills@youtube-thumbnail-design | 1,5,48
11 | C | - | skillmedev/creator-studio@video-hook-writer | 6
11 | C | F | skills-101/superpowers@agent-browser | 36
11 | C | F | skills-101/superpowers@web-search | 36
11 | C | - | vyralcontent/content-skills@viral-captions-and-ctas | 54
11 | C | - | vyralcontent/content-skills@viral-hooks | 54
11 | C | - | vyralcontent/content-skills@viral-short-form | 1
11 | C | - | vyralcontent/content-skills@viral-short-form-ideas | 1
11 | C | - | vyralcontent/content-skills@viral-youtube-shorts | 1,56
10 | C | - | delorenj/skills@flstudio-scripting | 46
10 | C | F | hassancs91/claude-youtube-editor@youtube-thumbnail | 6,48
10 | C | - | inference-sh/skills@p-video | 54
10 | C | F | inference-sh/skills@seedance | 44,54,57
10 | C | - | matematicsolutions/awesome-matematic-skills-pl@markitdown | 50
10 | C | - | noizai/skills@text-to-music | 45
9 | C | - | aabrole/claude-video-thumbnail-skill@video-thumbnail | 6
9 | C | - | anysiteio/agent-skills@anysite-brand-reputation | 50
9 | C | - | broomva/skills@livecoding | 45
9 | C | F | inference-sh/agent-skills@youtube-thumbnail-design | 48
9 | C | - | inference-sh/skills@happyhorse | 32
9 | C | F | its-a-skill-issue/superpowers@ai-music-generation | 21
9 | C | F | its-a-skill-issue/superpowers@ai-social-media-content | 6
9 | C | F | skills-shell/superpowers@ai-music-generation | 21
9 | C | F | sundial-org/awesome-openclaw-skills@youtube | 50
8 | C | - | anysiteio/agent-skills@anysite-influencer-discovery | 50
8 | C | F | bankai-skills/superpowers@ai-music-generation | 21
8 | C | F | bankai-skills/superpowers@ai-social-media-content | 6
8 | C | - | leonvanzyl/skills@create-youtube-thumbnails | 13,48
8 | C | - | octolens/skill@octolens | 50
8 | C | F | skills-101/superpowers@seedance | 44,57
8 | C | F | skills-shell/superpowers@ai-social-media-content | 6
7 | C | - | anysiteio/agent-skills@anysite-competitor-intelligence | 50
7 | C | - | anysiteio/agent-skills@anysite-content-analytics | 50
7 | C | F | halt-catch-fire/superpowers@seedance | 44
7 | C | - | sergebulaev/youtube-skills@yt-title-optimizer | 48
6 | C | - | anosatsuk124/piakura@piakura | 46
6 | C | - | anosatsuk124/piakura@piakura-arranger | 46
6 | C | - | anosatsuk124/piakura@piakura-review | 46
6 | C | - | inference-sh/skills@ai-content-pipeline | 58
6 | C | F | inference-sh/skills@ai-music-generation | 21
6 | C | - | inference-sh/skills@ai-podcast-creation | 58
6 | C | - | inference-sh/skills@video-prompting-guide | 27
5 | C | - | ballisarium/aiogram-skills@aiogram-callback-data | 34
5 | C | - | ballisarium/aiogram-skills@aiogram-errors | 34
5 | C | - | ballisarium/aiogram-skills@aiogram-formatting | 34
5 | C | - | ballisarium/aiogram-skills@aiogram-fsm | 34
5 | C | - | ballisarium/aiogram-skills@aiogram-keyboards | 34
5 | C | - | ballisarium/aiogram-skills@aiogram-middlewares | 34
5 | C | - | ballisarium/aiogram-skills@aiogram-testing | 34
5 | C | - | google-ai-edge/gallery@virtual-piano | 46
5 | C | - | khanhhuyenngo985-sys/character-scene-design-skills@ai-music-generator | 21
5 | C | - | matt-j-penny/ai-video-marketing@yt-feed-research | 13
5 | C | - | mikefluff/skills@music-prompt | 21
4 | C | - | ballisarium/aiogram-skills@aiogram-files | 34
4 | C | - | ballisarium/aiogram-skills@aiogram-filters | 34
4 | C | - | ballisarium/aiogram-skills@aiogram-media-groups | 34
4 | C | - | ballisarium/aiogram-skills@aiogram-rate-limits | 34
4 | C | - | ballisarium/aiogram-skills@aiogram-routing | 34
4 | C | - | ballisarium/aiogram-skills@aiogram-scenes | 34
4 | C | - | ballisarium/aiogram-skills@aiogram-streaming | 34
4 | C | - | ballisarium/aiogram-skills@aiogram-webhooks | 34
4 | C | - | ballisarium/aiogram-skills@using-aiogram | 34
4 | C | - | ericrisco/rsc-harness@youtube-thumbnails | 48
4 | C | F | inference-sh/agent-skills-registry@ai-music-generation | 21
4 | C | - | leonvanzyl/skills@agent-music-video | 21
4 | C | - | lofi-monk/lofi-gate@lofi-gate-checkpoint | 45
4 | C | - | richardbray/skills@title-score | 13
4 | C | - | sergebulaev/youtube-skills@yt-thumbnail-brief | 48
3 | C | F | alebgl77/claude-inc@youtube-thumbnail | 48
3 | C | F | goodlocal-co/superpowers@youtube-thumbnail-design | 48
3 | C | - | jeremylongworth-source/agentskills@thumbnail-title-brief | 48
3 | C | - | openclaw/skills@ai-music-prompts | 21
3 | C | - | ytapi/youtube-skills@ytapi | 10
2 | C | F | 3d-ai-studio/superpowers@youtube-thumbnail-design | 48
2 | C | - | artvision-agency/claude-code-settings@aiogram-patterns | 34
2 | C | - | clawic/skills@Piano | 46
2 | C | - | crealwork/ai-marketing-kit@thumbnail-maker | 48
2 | C | - | flobo3/midi-pianoroll-render@midi-pianoroll-render | 46
2 | C | - | ivanwng97/pixtuoid@procedural-lofi | 19,45
2 | C | - | juken666/qiushi-skills-2.0@piano-method | 46
2 | C | - | micooz/skills@publish-piano-sheet | 46
2 | C | F | moltbot/skills@youtube | 50
2 | C | F | namtanmk/claude-skills-ultimate-bundle@youtube-thumbnail | 48
2 | C | - | pottertech/claude-skills@title-craft | 48
2 | C | - | ytapi/youtube-skills@ytapi-youtube-channel-analysis | 10
```

## Appendix B — what was not done
- Owner rule 2026-10-21 applied (§0): no YouTube-host request from the home network any more; the 2026-10-20 probes are history.
- No YouTube Data API call, no `yt-dlp`, no `agent-reach transcribe`, no `/results`, no `/feeds/videos.xml`, no skill installed, no login, no cookies, no CAPTCHA, no proxy.
- Not probed: watch page (lead's 2026-10-20 GET reused), storyboards, channel pages, InnerTube, captions, Trends, suggest endpoint, vidIQ/TubeBuddy, Invidious/Piped, any search-results page.
- Not measured: audio throughput, storyboard spacing, Wayback coverage of tail videos, Social Blade / NoxInfluencer field lists (bodies were not saved), Internet Archive and Social Blade/Playboard ToS text.
