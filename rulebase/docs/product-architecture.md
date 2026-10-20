# Product architecture — Telegram pipeline for new AI-music YouTube channels

Status: design document, written 2026-10-20 by session S8. No code, no API calls, nothing installed or signed up.
Scope: Part 6 of the owner's prompt (`00-prompt.md`). Inputs: the rule base (S1–S6, S9) and `build-sheet.json`
(`02-contracts.md` §9). Language: English (work); the owner summary is in the report.

Source marks used below:
- **[read]** — page or file opened by S8 on 2026-10-20.
- **[report]** — taken from the 2026-10-12 research files in the main checkout (`docs/2026-10-12-content-factory-research.md`,
  `docs/research-2026-10-12/*`, `docs/2026-10-12-selling-research.md`), not re-opened today. Vendor facts in them are
  perishable: **re-check on build day**.
- **[unread]** — I could not read it; the claim is open, not a finding.

---

## 1. Summary (one page)

**What the product is.** A Telegram bot that takes a lane (or a channel) plus the rule base, shows one *card* (picture,
title, music plan, visual plan, why, ad-safety badge), lets the user edit any parameter with buttons, and after approval
builds an *upload-ready folder*: Suno prompt pack → (human downloads the songs) → cover / loop / thumbnail → ffmpeg
montage → checks → folder with video, thumbnail, description with chapters, manifest and an upload checklist. Upload
to YouTube stays manual; AI use = Yes on every video.

**The smallest version worth building first — B0 (owner-only):**
- bot skeleton from `topic-bot.md` (aiogram, long polling, SQLite outbox, whitelist, token mask, `job_runs`);
- a card rendered from a `build-sheet.json` that was **authored beforehand** (a fixture first, then a real sheet from S6's
  niche-formula skill, dropped into an inbox folder), with the **edit buttons for text fields** (title, description,
  thumbnail direction as free text, each job prompt), the ad-safety check on every free text, and **Approve / Drop**;
- Suno prompt pack as a checklist message; the human generates and presses Download; files go into `incoming/<card>/`;
- one ffmpeg montage worker (loop × length, crossfades, chapters) + checks → `out/<card>/`;
- **zero LLM calls inside the bot or any scheduler, zero paid APIs, zero YouTube Data API calls, zero renters, zero
  scheduler, no quota job.** Picture for B0 = a still the owner supplies or a ComfyUI image after the bee speed test (T5).

**Where the LLM really is (corrected after the full test, checked 2026-10-20 in the integration worktree).** S6's `pack.py`
only *selects* rule cards (deterministic) and *validates* a sheet (`--check`). The sheet `.md` and `build-sheet.json` are
**filled by an LLM following the niche-formula skill**. So the "no LLM" claim holds for the bot, not for the sheet. In B0
the fill is an *interactive* session run by a person, outside the bot; the bot consumes the finished files. **Re-cost of
B0:** cash cost stays $0 beyond Suno, but **every card needs one such authoring session first** (the owner's time and
tokens — not quantified here). Ways to remove that step: a deterministic template filler (not built; contract request) or
a Luna-pinned fill once Codex works (parking lot).

**What B0 proves:** one full video can go from card to upload-ready folder with only two human clicks that matter
(Approve, Suno Download) and one human upload; the state machine, the idempotent queue and the montage recipe work
(private test upload T8).

**The one owner decision B0 needs:** *"Build for the owner only first; rental waits for Google's written answer on
renters' own API keys."* Default taken: **yes**. Reason: the rental question is legal, not technical (§4, §6 row 1),
and B0–B3 do not need it.

**Five findings that shape everything**
1. Split the product in two. **Generation** (cards, Suno pack, visuals, montage) needs *no Google key at all* and can be
   rented first. **Research** (the renter runs niche analyses with their own YouTube Data API key) is the part that
   collides with Developer Policies III.D.1.b/c, III.E.2.a, III.E.4.h — it goes last and only after Google answers.
2. **No LLM in the bot/scheduler path — but the sheet fill is an LLM step.** Every LLM step in §5.6 is labelled
   interactive or scheduled; scheduled ones are `gpt-5.6-luna` only, pinned twice, deferred (never swapped) when Luna is
   unavailable. Codex (the route to Luna) is not installed, so in B0–B3 the fill happens in an interactive session outside
   the bot and the optional-LLM buttons are hidden.
3. **"Loopforge" is not one thing.** At least seven unrelated products carry the name (§5.3). The one that matches "long video
   from short material" (loopforge.net) is an *audio* looper with a still image — it does **not** animate. Needs the
   owner's word on which one he meant.
4. **The "add more eroticism" button is a money button.** Sexualised titles/thumbnails → *limited* ad earnings;
   arousing thumbnails → *no* ad earnings; image tools refuse or still bill. Design: a capped ladder (default cap L2)
   with a warning and a word list (§3.4).
5. **YouTube-touching workers run only on a remote server in another network — never on bee, the Mac, the Mac mini or any
   home device** (owner rule 2026-10-21: his own channel will live on that network; this Mac already met a 429 /
   `google.com/sorry`). They are a separate, dormant class: a guard refuses to run without `RULEBASE_REMOTE_COLLECTOR=1`
   on a non-home hostname, one global `YT_STOP` file stops everything at the first wall, only a human deletes it, results
   come back as pulled CSV files, never for tenants (§5.7). bee keeps bot, queue, ComfyUI and montage. The job queue follows
   the contract's job ids and `depends_on` (§5.5).

**Cost lines (read 2026-10-20 / 2026-10-21):** B0 marginal cost $0 beyond the Suno plan the owner already pays for.
The remote box for YouTube work is separate and **needs owner budget**: ≈ € 6/month for a Hetzner CX23 (EU only, shown
"currently unavailable") up to $24/month for a DigitalOcean 4 GiB box; $0 while the class is dormant (§5.7). One 10 s loop at
720p: Grok lite $0.30, Kling 3.0 $0.84, Hailuo 2.3-Fast $0.32, Seedance 2.0 Mini ≈ $0.76–0.80 (region-limited), local
Wan/LTX $0 (speed unmeasured). A 1-hour video with 4 loops ≈ $1.2–3.4 with Grok lite, Hailuo, Seedance 2.0 Mini or
Kling; more with the premium models.

---

## 2. Components and data flow

### 2.1 Component diagram

```mermaid
flowchart LR
  user(["User in Telegram"])
  subgraph bee["bee: one host, one trust zone"]
    bot["Bot process<br/>aiogram, long polling"]
    db[("factory.db<br/>SQLite WAL")]
    queue["Job queue<br/>leases, hash ids"]
    cpu["CPU worker<br/>ffmpeg and checks"]
    gpu["GPU worker<br/>one GPU lock"]
    cui["ComfyUI<br/>127.0.0.1 only, core nodes"]
    files[("Tenant folder<br/>incoming, work, out")]
  end
  subgraph authoring["Authoring: interactive session in B0"]
    pack["pack.py from S6<br/>deterministic rule pack"]
    fill["Sheet fill, niche-formula skill<br/>LLM step"]
    rules[("rulebase files<br/>rules and portraits, read-only")]
  end
  suno["Suno website<br/>human logs in and presses Download"]
  api["Optional animation API<br/>Grok, Seedance, Kling, Hailuo"]
  yt["YouTube Studio<br/>manual upload"]
  subgraph srv["Remote capture server: another network, dormant, own IP, no logins"]
    capw["yt-class workers<br/>watch page, thumbnails, capture"]
    wall["YT_STOP file<br/>first wall stops all"]
  end
  ytpub["YouTube public pages<br/>no login"]
  user <--> bot
  bot <--> db
  pack --> rules
  pack --> fill
  fill -. "sheet .md and build-sheet.json into the inbox" .-> bot
  bot --> queue
  db <--> queue
  queue --> cpu
  queue --> gpu
  gpu --> cui
  gpu -.-> api
  cpu --> files
  gpu --> files
  user -. "pastes prompts, downloads songs" .-> suno
  suno -. "audio files" .-> files
  files -. "upload-ready folder" .-> yt
  queue -. "job file over ssh, only after owner ENABLE" .-> capw
  capw -. "CSV files pulled over ssh, no YouTube traffic home" .-> files
  capw --> wall
  capw -. "anonymous reads" .-> ytpub
```

Why each box exists (ponytail check — one line each):

| Box | Why it must exist | What replaces it if cut |
|---|---|---|
| Bot process | the only UI; buttons, whitelist, outbox | nothing |
| `factory.db` | state, edits, jobs, outbox, votes; survives restarts | nothing (ComfyUI queue is in-memory and lost on crash [report]) |
| `pack.py` | deterministic rule selection (S6): prints the rule pack; `--check` validates a sheet | nothing |
| Sheet fill | turns the rule pack into the sheet `.md` and `build-sheet.json` (Suno prompts, titles, description, jobs) — **an LLM following the niche-formula skill** | a deterministic template filler (not built) or hand-written sheets |
| Job queue | idempotent jobs, leases, human-wait state | a plain function call (fails the "human takes a day" case) |
| CPU worker | ffmpeg montage, track checks | — |
| GPU worker + one lock | LLM/diffusion/video encode must not overlap on the shared-memory Arc GPU [report] | — |
| ComfyUI | picture and (later) clip generation only — 3 of ~20 steps [report] | ffmpeg-only motion for B0 |
| Optional animation API | paid clip source, off by default | local Wan/LTX or ffmpeg motion |
| Remote capture server (dormant) | the **only** place YouTube pages are read by a machine — never bee or any home device (owner rule 2026-10-21); own IP in another network, no login, code guard, global stop file (§5.7); owner corpus only, never tenants | nothing in B0–B5; the rule base keeps using its stored data |

**Boxes deliberately not drawn** (the factory report already rejected them [report] §3.4): FastAPI, Redis, Docker,
Telegram webhook, tunnels, APScheduler, n8n, Telegram nodes inside ComfyUI, RSS. (An LLM controller on bee is a
deferred item, not rejected: §5.6.)
`# ponytail: one host + SQLite; ceiling ≈ 10 users (topic-bot design ceiling [report]); upgrade path §5.5.`

### 2.2 Data flow for one video

```mermaid
flowchart TD
  A["1 User sends a channel handle or picks a lane"] --> B["2 Lane found: corpus lookup, lane menu, or tenant key read"]
  B --> C["3 User confirms lane plus season, function, mood tags"]
  C --> D1["4a pack.py prints the rule pack, deterministic"]
  D1 --> D2["4b Sheet fill by an LLM: sheet .md and build-sheet.json, checked by pack.py --check"]
  D2 --> E["5 Card v1 is built and sent: picture, title, music plan, visual plan, why, ad badge"]
  E --> F{"6 User action"}
  F -- "Edit field" --> G["Edit event stored, dirty jobs re-run, card v plus 1"]
  G --> E
  F -- "Drop" --> X["Dropped"]
  F -- "Approve" --> H["7 Jobs queued from build-sheet.json"]
  H --> I["8a Human: Suno Create and Download into incoming"]
  H --> J["8b cover, loop, thumbnail, titles, description jobs"]
  I --> K["9 Track check: length, silence, BPM, duplicates"]
  J --> L["10 Montage plan card: length, loops, crossfades, chapters"]
  K --> L
  L --> M{"11 User: Build montage"}
  M --> N["12 ffmpeg montage and QC"]
  N -- "pass" --> O["13 Upload-ready folder and checklist"]
  N -- "fail" --> P["Retry or edit plan"]
  P --> L
  O --> Q["14 Human uploads to YouTube, AI use = Yes"]
```

| # | Actor | Input → output | LLM? | YouTube quota? | Stored in |
|---|---|---|---|---|---|
| 1–3 | user + bot | handle/lane + tags → confirmed target | no | B0–B4: none (corpus alias table for the owner's 272 channels, otherwise the 41-lane menu). B5 only: one read of the tenant's own channel with the tenant's key | `cards` |
| 4a | `pack.py` | lane, tags → `pack.json` (selected cards, owner rules, gaps) | no (deterministic) | none | `cards.payload` |
| 4b | **sheet fill** (niche-formula skill) | `pack.json` → sheet `.md` + `build-sheet.json`, then `pack.py --check` | **yes** — B0: interactive session outside the bot; later: deterministic filler, or Luna-pinned | none | inbox → `cards.payload` |
| 5 | bot | build sheet → card message | no | none | `cards`, `deliveries` |
| 6 | user | button → `edit_events`, new card version | no | none | `edit_events` |
| 7–8b | queue + workers | `build-sheet.json` jobs → files | no | none | `jobs`, `work/` |
| 8a | **human** | prompt pack → Suno songs → `incoming/` | no | none | `incoming/`, `manifest.json` |
| 9 | CPU worker | audio files → track report | no | none | `qc.json` |
| 10–12 | CPU worker | plan → mp4 + chapters + QC | no | none | `out/<card>/` |
| 13–14 | bot + **human** | checklist → manual upload | no | none | `out/<card>/` |

Entry "user sends a channel": for the owner, the 272-channel corpus gives the lane by `channel_id`
(`decision_group`, contracts §3). For anyone else B0–B4 use the **lane menu** (41 replicable lanes) — no API read, no
scraping. A key-based read of an unknown channel exists only in B5, deterministic (S1 axes word lists), no LLM; the user
confirms the lane with a button.

**B0 reality:** steps 1–4 happen at authoring time — the owner picks lane and tags when he asks for a sheet, an interactive
session runs `pack.py` and fills the sheet, and the bot starts at step 5 with a finished, checked sheet from its inbox.
From B1 the bot can take steps 1–3 itself and call `pack.py`; step 4b then needs the deterministic filler.

---

## 3. Bot UX

This section **extends** `docs/research-2026-10-12/topic-bot.md` (card, votes, comments with ForceReply, outbox,
whitelist, `/start own_` and `/invite`); it does not redesign it. Base facts [report, Bot API 10.3, 2026-10-12]:
`callback_data` ≤ 64 bytes; `sendMediaGroup` has no `reply_markup`; photo caption ≤ 1,024; 1 message/s/chat;
`file_id` does not move between bots; the bot cannot write before the user pressed Start. Whether `sendRichMessage`
(photo + audio + buttons in one bubble) renders on iOS/Android/Desktop is **unknown** (gate test T3); the default is the
2-message fallback.

### 3.1 Card layout

```
#128 · bedroom_dark_rnb · valentines · sensual ⚠            ← header: lane · tags · ad badge
[ picture: cover sketch 16:9 ]                                ← photo message, caption below
Title    "…" (alt 2, alt 3 via Edit)
Music    12 tracks · felt 72–84 BPM · minor · vocal yes
Visual   subtle loop 10 s × 4 · slow rain on window · palette #…
Length   60 min · chapters on · crossfade 3 s
Why      R-sound-0001 (owner rule) · R-thumbnail-0001 (hypothesis, owner statement) · R-thumbnail-0002 (supported)   ← expandable blockquote
Ads      ⚠ limited-ads risk: sensual mood in title/thumbnail
Cost     $0 local   |   ≈ $1.20 with Grok lite (confirm)
[✅ Approve] [❌ Drop]
[✏️ Edit ▸] [🔁 Redo ▸]
```
- The card above is a **mock-up**. Rule ids are real cards of the integration checkout (2026-10-20); the card shows a card's
  status and, to the owner only, the evidence `n` that card itself carries — no number is invented in this document.
- Callback data: `cv:<card>:<act>[:<field>[:<value>]]` (≤ 64 bytes; long values live in the DB, the button carries an id).
- Rules shown in "Why" are rule-card ids with status (hypothesis / supported / owner_rule) so the user sees what is
  evidence and what is a guess. Evidence numbers are shown only to the owner (§6 row 2).
- B0 carries no audio clips: a "track pair" is two Suno-ready prompts (Style, Exclude, BPM word, key, vocal flag). Optional
  later: an honest "sketch" clip from a local music model (P-C in the factory report [report]).

### 3.2 Edit buttons (every build-sheet field is editable)

`✏️ Edit ▸` opens a one-level menu; each entry is a field group mapped to build-sheet jobs (`02-contracts.md` §9).

| Button | Build-sheet job(s) re-run | Preset chips (closed lists) | Free text | Notes |
|---|---|---|---|---|
| 🖼 Thumbnail | `thumbnail` (+`cover` if the scene changes) | warmer / cooler · more red *(hypothesis R-thumbnail-0001)* · darker / lighter · close-up / wide · text none / 2–4 words · layout center / thirds / full-bleed / split · character on / off · **sensual ladder** (§3.4) | **Direction** — e.g. "window light, lonely mood" | the prompt's example button lives here |
| 🏷 Title | `titles` | 3 lane templates (`title_template` shapes) · year on/off · add tag word (season / function / mood from contracts §6) | full title | policy check on every text |
| 📝 Description | `description` | toggle: human line · chapters · AI line · ≤ 3 hashtags | the human line | "AI line" cannot be turned off (locked) |
| 🎵 Music | `suno_track` ×N | track count · BPM window (felt) · major/minor · vocal yes/no/mixed · instrument chips · mood chips · Exclude chips | extra Style words (≤ 120 chars) | artist names rejected (deny list) |
| 🎞 Visual | `cover`, `loop` | still / subtle loop / animated · loop seconds · motion chip (rain, steam, dust, leaves…) · palette chip · scene chip | scene sentence | cost line updates |
| ⏱ Length & montage | `montage_spec` | 30 / 60 / 90 / 120 / 180 min · crossfade s · loop rotation 3–6 · chapters on/off · max repeats per track | — | repeat cap default 2 |
| 🗓 Tags | rebuild pack → new card | season / function / mood tags | — | re-runs `pack.py`, resets edits that no longer apply (shown as a diff line) |

**B0 vs B1.** The sheet carries `prompt` strings only, so B0 edit buttons are **text edits**: the user rewrites a job's
prompt, a title variant, the description or the thumbnail direction. Chips (BPM window, vocal, loop seconds, sensual
level…) need the structured `params` object from the contract request plus a deterministic renderer — B1. In B0 the
🗓 Tags button files a **new-card request** for the owner (another authoring session); from B1 it re-runs `pack.py`
and the deterministic filler.

Second level per field: `[chips…] [✏️ Free text] [↩ Reset] [◀ Back]`. Free text uses the existing ForceReply +
`pending_comment` mechanism (survives restarts). After any edit the bot sends a new card version with a diff line
("changed: thumbnail direction → 'warmer, window light'").

**Locked fields** (owner rules, contracts §7 `owner_rule`): AI disclosure line, no artist names, no real people, no
foreign watermark, human-presses-Download. The button shows "locked by R-…" instead of an editor.

### 3.3 Re-generate loop

- Every edit creates card version N+1 (`parent_id`). The queue re-runs only **dirty jobs**: a job's `input_hash` covers its
  own prompt/params, the model/recipe versions **and the hashes of the jobs it depends on**, so an unchanged input is a
  cache hit and costs nothing, and an edit to `cover` automatically makes `loop` and `montage_spec` dirty while an edit to
  `titles` touches nothing else (§5.5).
- `🔁 Redo ▸ [Picture] [Loop] [Music brief] [All]` re-rolls the seed for generative jobs. **Redo cap: 5 generative redos
  per card** (default; owner decision) so a bad prompt cannot burn money or GPU time; text edits are unlimited.
- Suno songs already downloaded are **never** regenerated by the bot; "Music brief" only re-opens the text edit for tracks
  not yet delivered (an AI rewrite would be the hidden ✨ step). The human decides whether to generate more.
- Edits after Approve are allowed for jobs that have not finished; the card shows "locked, already built" otherwise.

### 3.4 Free text checks and the "more sensual" ladder

Every free text (and every title/description edit) goes through the ad-safety check before it enters a prompt:
- **BLOCK** (rejected with the reason): nudity or sex-act words, "18+/21+/adult only/porn" style words, minors or
  school/young-age descriptors, real-person or artist names (deny list from the rule base), slurs, strong profanity in a
  title or thumbnail text.
- **WARN** (accepted, amber badge, line "may get limited ads"): sexualised themes in a title/thumbnail, "sexy / seductive /
  hot" class words, moderate profanity in a title/thumbnail.
- **OK**: everything else.
The lists are heuristics (a word list, not a classifier); they come from S6's `adsafety` module and the advertiser
policy page. `# ponytail: word list, upgrade to a classifier only if false negatives show up in review.`

Policy basis [read 2026-10-20, local copy `docs/niche-analysis-2026-10-16/advertiser-policy-source.md`, fetched 2026-10-16]:
- *Can earn ad revenue:* romance or kissing, discussion of romantic relationships, lyrics about passion/desire/lust.
- *Limited ad earnings:* titles or thumbnails with sexualised themes, **including for music videos**; implicit sexual
  references; dance with a focus on minimal clothing.
- *No ad earnings:* exposed or minimally covered sexual body parts, sexually arousing scenes/gestures, a thumbnail with
  sexual content, titles with "18+" etc., and **computer-generated visuals are in scope**.

**Rule (fixed constraint 7): any edit that raises sensuality shows the limited-ads warning.** The card carries a
`sensual_level` (0–2) = the highest level reached by any field: the thumbnail ladder, a `sensual` mood tag, a mood chip,
a scene chip, or a WARN-class free text. **Every edit that raises that level — including L0→L1 — shows the warning with
the edit confirmation**, and the level and badge stay on the card. A card built with the mood tag `sensual` starts at L2
and shows the warning on card v1. All wording is "may", as in the rule cards (R-thumbnail-0002: "may get limited ads (or
none)") — the policy page does not promise an outcome.

**Ladder behind the button `Thumbnail ▸ more sensual`:**

| Level | Meaning | Warning shown on the raise | Policy effect |
|---|---|---|---|
| L0 | neutral | — (default) | none |
| L1 | romantic / intimate (warm light, closeness, dusk) | **soft note:** "Sensual packaging may affect ad suitability. Romance can earn ads; sexualised titles or thumbnails may get limited ads." | can earn ads; may be limited |
| **L2 (cap, default)** | sensual mood: late night, soft light, silhouettes, clothed, adult only | **amber:** "This title/thumbnail may get limited ad earnings (or none)." Thumbnail L2 needs one extra tap "I understand" | may get limited ads |
| L3 | explicit or arousing | **not offered**; typed text that asks for it is BLOCKED | may get no ads + tool refusal |

Image tools add their own wall: xAI bills a blocked generation and charges a $0.05 fee when the violation is caught
before generation [read: docs.x.ai/developers/pricing]; BytePlus does not bill generations that fail moderation
[read: docs.byteplus.com model-pricing]. So the ladder changes **mood and styling words**, never asks for nudity, and
all characters are adult, original, non-photoreal and not real people. The ad badge stays on the card through the
montage and appears in the upload checklist ("check the self-certification questionnaire; run the pre-publication check
of cover, title, lyrics, sounds, visuals").

### 3.5 States, montage step, retry

```mermaid
stateDiagram-v2
  [*] --> DRAFT
  DRAFT --> DRAFT: edit makes a new card version
  DRAFT --> DROPPED: drop
  DRAFT --> APPROVED: approve
  APPROVED --> BUILDING: jobs queued
  BUILDING --> NEED_TRACKS: pictures done, tracks missing
  NEED_TRACKS --> MONTAGE_PLAN: tracks accepted
  BUILDING --> MONTAGE_PLAN: all inputs present
  MONTAGE_PLAN --> MONTAGE_PLAN: edit plan
  MONTAGE_PLAN --> MONTAGE_QUEUED: user presses Build
  MONTAGE_QUEUED --> MONTAGE_RUNNING
  MONTAGE_RUNNING --> QC
  QC --> READY: pass
  QC --> MONTAGE_FAILED: fail
  MONTAGE_RUNNING --> MONTAGE_FAILED: error
  MONTAGE_FAILED --> MONTAGE_QUEUED: retry
  MONTAGE_FAILED --> HOLD: 3 failures
  READY --> [*]
  DROPPED --> [*]
```

| State | What the user sees | Buttons |
|---|---|---|
| DRAFT | the card | Approve · Drop · Edit · Redo |
| BUILDING | one status message edited in place: ☑ prompts sent · ☐ tracks 0/12 · ☑ cover · ☐ loop · ☐ montage | Edit (unfinished jobs) · Cancel |
| NEED_TRACKS | "Waiting for your Suno downloads: 7/12" + the prompt pack again; reminder after 24 h, then every 72 h, max 3 | Resend pack · Add 2 more prompts |
| **MONTAGE_PLAN** | **the next UI step after approval:** summary — N tracks, total minutes, loop rotation (e.g. 4 loops, no immediate repeat), crossfade, chapter list with timestamps, repeat cap, expected size | **Build montage** · Edit plan · Length |
| MONTAGE_QUEUED / RUNNING | "Building…" with elapsed time; no spam | Cancel |
| QC | "Checking: duration, silence, black frames, loudness, seam" | — |
| **READY** | file list, durations, chapter list, QC numbers, ad badge, upload checklist (AI use = Yes · private test upload first · title/description/thumbnail files · manual upload only); a ≤ 20 MB seam preview clip | Open folder path · Make another |
| MONTAGE_FAILED | one-line cause class (missing asset · ffmpeg error · duration off · seam · loudness) | **Retry** · Edit plan · Log (owner only) |
| HOLD | "failed 3 times, owner alerted" | Retry once more · Drop |

Retry rule: a retry reuses all finished inputs (same hashes) and only re-runs the failed step; one automatic retry after
60 s for transient errors (disk busy), everything else is a user tap; three failures → HOLD + owner alert (direct HTTP, as
in the watchdog design [report]).

### 3.6 How edits become rule-card candidates (learning)

1. Every edit is a row: `edit_events(card, version, field, before, after, level, user, ts)`; every ✅/❌ vote is kept in
   `vote_events` as in `topic-bot.md`. Nothing is overwritten.
2. A manual command (`python run.py rollup`, not a scheduler) groups edits by `(lane, field, direction)` and counts
   *distinct cards* and *distinct users*. A pattern becomes a candidate only if it appears on ≥ 5 cards (≥ 8 in a lane
   that has any other evidence) and the user who made it is not the only one when more than one user exists.
3. The script writes **candidate files**, not rules: `rulebase/rules/_candidates/C-<facet>-<n>.md` in the contracts §7
   shape — `status: hypothesis`, `confidence: low`, `evidence: - source: "factory.db edit_events"`, `n: "k/N"` (k cards
   with the edit out of N cards in the lane), `metric: "user edit frequency — taste, not audience outcome"`,
   `test: "alternate-video test on a live channel, ≥ 8 videos per arm"`.
4. The lead/owner reviews candidates; accepted ones are moved into `rulebase/rules/<facet>/` by a person. Nothing
   enters the rule base automatically. Edits that try to change a locked field are rejected and not learned.
5. Taste ≠ outcome: votes and edits teach what *the users like*, not what YouTube rewards [report §2.7]. The outcome loop
   (own-channel analytics 28 days after upload) is a later wave and the only thing allowed to raise a card above
   `hypothesis`.

---

## 4. Tenancy, renter onboarding, instances, Codex init

### 4.1 Rental models compared

Policy facts [report: `docs/2026-10-12-selling-research.md`, reviewer-checked against Google pages on 2026-10-12;
re-check before any contract]: Developer Policies **III.D.1.c** one API project per API client, credentials used
exclusively by that client; **III.D.1.b** use only credentials assigned to you; the Policies Guide says not to spread API
access across several or unknown projects; API ToS §15 bans circumventing quota; **III.E.2.a** no aggregation of API data
except channels under one content owner; **III.E.4.h** no derived metrics unless the project has the Analytics &
Reporting amendment (effective for audited developers only since 2026-06-01); **III.E.4** non-authorised stats stored ≤ 30
days; **III.E.6/III.I p.14** no scraping / other access technology; **III.G.2.a** selling an API client is permitted;
no "YouTube/YT" in the product name or domain. The reviewer rated "client's own key" as **understated as a gray zone**:
the text points against it.

| Model | What it is | Policy fit | Operational cost | Verdict |
|---|---|---|---|---|
| **T0 owner-only** | the owner's bee, the owner's channels | clean | lowest | **B0–B3** |
| **T1 renter-hosted** ("software licence") | renter runs the bundle on their own PC/VM with their own project and key; we never see the key | selling a client is allowed; one project per client holds; 30-day TTL and "no scores without approval" are shipped inside the bundle | support, ComfyUI install on foreign machines, GPL notices if ComfyUI is bundled | first Research option (B5) |
| **T2 hosted per-tenant on bee** ("rented instance") | we run the client; the renter's key sits on our box | we operate the client with someone else's credentials (III.D.1.b); several projects behind one client looks like quota sharding | one home machine; trust and capacity | only after Google's written answer (audit form) |
| **T3 shared multi-tenant, pooled keys** | one DB, one key pool | breaks the owner's no-pooled-keys rule, III.E.2.a, III.D.1.c | — | **rejected** |

**Recommendation.** Rent **Generation** first (no Google key, no YouTube data in the tenant's instance at all, §4.2). Offer
**Research** later as T1, and T2 only with Google's answer. This turns the hardest policy question into a later,
separable wave.

What a Generation tenant gets: lane-level *rule statements and prompt packs* (text), never per-channel tables, hit rates
or portraits derived from API data (those are derived metrics and cross-channel aggregation; the owner's corpus also
reaches Google's 30-day limit on 2026-11-14 — master plan decision 4). What the tenant must bring: own Telegram account,
own channel(s), **one paid Suno account per channel**, own Google/AdSense for monetisation.

### 4.2 Instance model ("ППС" = instances, not proxies)

The prompt's "ППС (proxy-like servers/instances)" is read as **instances**. The product uses **no proxies, IP rotation,
VPN toggling, stealth plugins or cloud browsers anywhere** (owner constraint 4). If proxies were meant, that conflicts
with the rules and the owner must say so.

| Option | Isolation | Cost | Verdict |
|---|---|---|---|
| (a) one bot, one process; per-tenant folder + SQLite file + secret slot; workers get the tenant dir as their only writable path | file-level; separate OS user per tenant is an upgrade | $0 | **recommended** |
| (b) one bot token and process per tenant | process-level | N BotFather bots, N pollers | only if a tenant demands its own bot name |
| (c) container/VM per tenant | strong | Docker was rejected in the factory report [report]; heavier on a Windows mini PC | no |
| (d) VPS per tenant | strong | **needs owner budget** — e.g. Hetzner CX23 € 5.99/month excl. VAT [read hetzner.com/cloud/cost-optimized, 2026-10-21] per server; GPU work stays on bee, so a VPS could host only bot + queue and bee would pull jobs outbound | marked option, not recommended now. (A *different* remote box, for YouTube-touching work only, is covered in §5.7.) |

bee hosts the bot, queue, ComfyUI, montage and Suno prompt packs — **no YouTube traffic of any kind leaves bee** (§5.7).
Layout (outside `~/Desktop` on the Mac because of the launchd TCC trap [report]):
```
factory/                 (code, shared, read-only for tenants)
tenants/<tid>/factory.db  tenants/<tid>/secrets.enc  tenants/<tid>/{incoming,work,out}/<card>/
```
`tid` is derived from the Telegram numeric user id (whitelist by id, never by username [report]). Bee only; tenants never
share files; a tenant's job input contains paths inside `tenants/<tid>/` only. `# ponytail: file-level isolation;
separate OS users per tenant when the second paying tenant arrives.`

### 4.3 How the renter's key is stored and used (Research tenants only)

| Concern | Design |
|---|---|
| Entry | **No chat paste, ever** (fixed constraint 5: keys never in chat). **T1:** `python run.py setup` on the renter's own machine prompts with hidden input and writes the encrypted store there. **T2 (hosted):** a key goes in only through a **local web form on `127.0.0.1` reached by an SSH port-forward**, or as a **file dropped into the tenant's `inbox/`** — to be designed only if T2 is approved. Telegram is never the channel, so there is no `/setkey`. The key is also restricted (below) so a leak can only burn quota. |
| Validation | one 1-unit call (e.g. `videos.list` for one public id), key sent as header `X-Goog-Api-Key`, **never in a URL** (project rule R20) |
| At rest | encrypted file per tenant. Options: Windows DPAPI via `ctypes` (no dependency, tied to the Windows user — good for bee) or `cryptography` Fernet with a master key in a file only the service user can read (cross-platform). Not in `factory.db`, not in env of ComfyUI, not in job JSON, not in the outbox. Decision at B5. |
| In use | passed to the single `research` worker at spawn through its environment; never on a command line; never logged. Log filter masks `AIza[0-9A-Za-z_-]{35}` (Google key shape) as the bot-token filter does; a test greps all logs for the key after a run → 0 matches |
| Quota | per-tenant ledger `quota_ledger(tid, day_pt, units, searches)`; day = **Pacific midnight** reset [report]; the tenant's own project has the default 10,000 units and 100 `search.list` per day [read: developers.google.com/youtube/v3/getting-started]; the worker stops at 90 %; `quotaExceeded` → job state `blocked_quota` until the next Pacific day; **no retries that burn units, no key rotation, no pooling** |
| Quota jobs | ship **disabled**; each is enabled by the *tenant* with a typed "ENABLE" per job (owner rule R1, 2026-10-08); the owner's own key (daily cloud run) is never used for tenants |
| 30-day rule | every non-authorised stat row, title, description carries `expires_at = fetched + 30 d`; `purge_expired` runs at worker start (not a scheduler); thumbnails images the same |
| Derived metrics | Research tabs show **raw numbers and cohort tables only**; no Score/z/ratio until the tenant's project holds Google's amendment (III.E.4.h) |
| Exit | `python run.py forgetkey` (T1) or deleting the inbox file and the store (T2) removes the secret; the bot only reminds the tenant to delete the key in Google Cloud console too; offboarding wipes `tenants/<tid>/` |

### 4.4 Renter onboarding instruction (draft)

Steps 1–6 are shown by the bot at first start, after a screen with links to the YouTube Terms of Service and the Google
Privacy Policy, how to revoke access, and a contact; the user taps "I accept" (required by III.A.1/III.A.2 [report]).
**Step 7, entering the key, happens outside Telegram.** Steps checked against Google's pages on 2026-10-20 [read: developers.google.com/youtube/v3/getting-started; docs.cloud.google.com
… /api-keys]. Console menu names change — **re-check before sending**.

**English**
1. Use a Google account you control, with 2-step verification on. Never use someone else's account.
2. Open the Google Cloud console and create a **New project** (for example `my-music-research`). Use this project only
   for this tool. Do not create extra projects to get more quota — that breaks Google's rules.
3. In the project open **APIs & Services → Library**, find **YouTube Data API v3**, press **Enable**.
4. Open **APIs & Services → Credentials → Create credentials → API key**. Copy the key once. Never post it in a group,
   a screenshot or a public file.
5. Open the key and press **Restrict key**. Under *API restrictions* choose **YouTube Data API v3** only. Under
   *Application restrictions* choose **IP addresses** and add the address we give you (hosted) — or leave it empty only if
   the tool runs on your own PC. Google calls unrestricted keys insecure.
6. Know the limits: your project gets 10,000 units and 100 searches per day. The bot shows your usage and stops at 90 %.
7. **Never paste the key into Telegram or any chat.** On your own PC run `python run.py setup`; when it asks for the
   YouTube API key, paste it there (the screen shows nothing while you type). The tool tests it with a 1-unit call and
   answers "Key OK, ends …AB12". (Hosted option, if ever offered: a local web form through an SSH port-forward, or a file
   in your `inbox/` folder — we will send exact steps then.)
8. Nothing runs by itself. Each job that uses quota needs your own typed `ENABLE`. `/pause` in the bot stops everything.
   `python run.py forgetkey` removes the key from our side — then delete the key in the Google console too.

**Русский (черновик, простые слова)**
1. Возьми свой Google-аккаунт. Включи в нём двойную проверку. Чужой аккаунт не бери.
2. Открой Google Cloud console. Нажми **New project**. Назови, например, `my-music-research`. Этот проект — только для
   этого бота. Не делай лишних проектов ради квоты — Google это запрещает.
3. В проекте: **APIs & Services → Library**. Найди **YouTube Data API v3**. Нажми **Enable**.
4. Дальше: **APIs & Services → Credentials → Create credentials → API key**. Скопируй ключ один раз. Не показывай его
   никому: ни в группе, ни на скриншоте.
5. Открой ключ, нажми **Restrict key**. В *API restrictions* выбери только **YouTube Data API v3**. В *Application
   restrictions* выбери **IP addresses** и впиши адрес, который даст бот. Если бот стоит у тебя на своём ПК — можно
   оставить пусто, но API-ограничение всё равно нужно.
6. Лимиты: 10 000 единиц и 100 поисков в день на проект. Бот показывает расход и останавливается на 90 %.
7. **Никогда не вставляй ключ в Telegram или в любой чат.** На своём ПК запусти `python run.py setup`; когда спросит
   YouTube API key — вставь его там (при вводе на экране пусто, это нормально). Программа проверит ключ (1 единица) и
   ответит «Ключ ок, конец …AB12». (Если будет хост-вариант: локальная веб-форма через SSH-проброс порта или файл в
   папке `inbox/` — тогда пришлём точные шаги.)
8. Сам бот ничего не запускает. Каждая задача с квотой ждёт твоего слова `ENABLE`. `/pause` в боте — всё стоп.
   `python run.py forgetkey` — убрать ключ у нас. Потом удали ключ и в Google console.

### 4.5 What "Codex init" sets up exactly

Facts: Codex is **not installed** on this Mac (`codex not found` — project health digest; the master plan says the same).
Installing it is a download and needs the owner's yes; this document installs nothing. Config facts [read:
developers.openai.com/codex/config-reference and /config-file/config-advanced, 2026-10-20]: user config
`~/.codex/config.toml`; named profiles are overlay files `~/.codex/<name>.config.toml` chosen with `--profile`; keys
`model`, `approval_policy`, `sandbox_mode`; `codex exec` is the non-interactive entry; `$CODEX_HOME` sets the home;
the docs state that managed `[models.new_thread]` values "supply defaults, not enforcement" and that an explicit
`--model`/`--config`/`--profile` overrides them — so **our wrapper must verify the model itself**.

Init, per instance (a tenant folder, or the owner's bee), in order:
1. **Install** a pinned Codex CLI version into an instance-scoped location. *Owner yes needed; not done.*
2. `$CODEX_HOME` = `tenants/<tid>/.codex/` so tenants never share config or history.
3. `config.toml`: `model = "gpt-5.6-luna"`, `approval_policy = "on-request"`, `sandbox_mode = "workspace-write"`,
   network off for the sandbox.
4. A **scheduled profile** `luna-scheduled.config.toml`: the same `model`, an `approval_policy` that cannot block an
   unattended run (the docs say managed requirements may forbid `never` — verify on build day),
   `sandbox_mode = "workspace-write"`. The scheduler/task entry (if one is ever created) calls
   `codex exec --profile luna-scheduled --model gpt-5.6-luna …` — the model is pinned **in the config, on the command
   line, and in the task's own settings** (global model policy 2026-09-21).
5. The wrapper reads the model id the run reports; anything other than `gpt-5.6-luna` → the job is marked `deferred` with
   the error logged. **No fallback to Sol/Terra/Astra/Claude/Qwen/Gemini, ever.**
6. `AGENTS.md` at the workspace root: the global constraints that matter to an agent (absolute paths; no secrets in
   output; stop at captcha; never push/merge; no media kept; red lines from constraints 11); skills copied read-only from
   `rulebase/skills/`.
7. **Login** is a human step (the owner's account); no agent types credentials.
8. **Smoke test:** one tiny `codex exec` call that prints the model id; failure = log + defer.
What it does **not** do: it is not in the bot or scheduler path by default; it does not push, deploy or touch the
owner's browser; Qwen-on-bee stays a deferred intention, not an exception.

---

## 5. Generation workers

### 5.1 Suno (music)

| Stage | What happens | Gate |
|---|---|---|
| **S0 (default)** | The bot sends a **prompt pack**: per track Style, Exclude, Instrumental switch, title, model v6, Variety 0, Max Mode, BPM + feel word, key hint, expected length. The human pastes into Suno, listens (two songs per generation), presses **Download** on the chosen ones, and drops files into `incoming/<card>/` (or sends an MP3 ≤ 20 MB to the bot — a bot can download only 20 MB [report: topic-bot.md:98]; larger files go by folder drop). | none |
| **Track check** | length, silence, clipping, loudness, BPM within ±6 % after octave folding, near-duplicate fingerprint; originals are copied unmodified and hashed into `manifest.json` (Suno song id, prompt, date, sha256, receipt note) | none |
| **S1 (optional)** | A computer-use worker in a **dedicated fresh browser profile on bee** (never the owner's daily Chrome, which holds Google/YouTube logins) pastes prompts and presses **Create** at human speed, only on a button press; the human logged in once by hand; it **stops at any captcha, login or consent screen** (`blocked_human`) and **never presses Download**. | Suno's **written** reply to the support questions 6.1–6.4 [report] **and** the owner's yes |

Facts [report, Suno terms 2026-08-10 effective 2026-09-03, perishable]: no public API; unofficial wrappers use cookies and
a captcha-solving service → **never used**; commercial rights attach to songs downloaded through the normal channel within
the quota; robots and screen recording are forbidden; removing or hiding Suno marks/metadata is forbidden; a violation can
cost the licence of **all** already-downloaded files; results can coincide between users; one paid account per channel.
Download budget: Premier $30/month = 60 downloads → 4 videos of 15 songs or 2 of 30; Studio exports may not count
against the limit but this is **unconfirmed** (gate T6). The bot keeps a per-account counter and warns when one Suno
label is attached to two channels.

**Do not wire in** the browser-use tool built on 2026-10-16 that feeds YouTube audio into Suno (project memory;
"not tested on real YouTube"): it contradicts constraint 11 (new music only, never feed reference audio) and Developer
Policies III.E.1.a / III.I p.7.

### 5.2 Animation options compared

Prices read on 2026-10-20 from vendor pages; **per 10 s of 720p unless noted**; vendor terms are summarised only where I
could read them. Every option takes an **original image of ours** as the first frame; no real people, no artist names, no
foreign characters; vendor marks and metadata are never stripped.

| Option | Free tier | Cost / 10 s @720p | Output rights / licence | Automation terms | Watermark / metadata | Verdict |
|---|---|---|---|---|---|---|
| **ffmpeg-only motion** (Ken Burns, grain, procedural rain/dust) | n/a | $0 | ours | n/a | none | **Default B0–B1.** Risk: slideshow/templated look if reused → new scene per video |
| **Local ComfyUI image-to-video: Wan 2.2** (`I2V-A14B`, `TI2V-5B`) [read github.com/Wan-Video/Wan2.2] | open weights | $0 marginal | Apache-2.0; "we claim no rights" over outputs | self-hosted | none | README says TI2V-5B 720p@24 fps wants ≥ 24 GB VRAM on one GPU; bee shares 96 GB system memory, **speed unmeasured** → gate T5. Preferred if T5 passes |
| **Local: LTX-Video** [read github.com/Lightricks/LTX-Video] | open weights | $0 marginal | code Apache; weights OpenRAIL-M; LTX-2 terms **[unread]** | self-hosted | none | small-VRAM distilled variants exist; same T5 gate; re-check licence before use |
| **Grok Imagine API**, `grok-imagine-video-1.5-lite` [read docs.x.ai/developers/pricing, page dated 2026-10-10] | none listed | **$0.30** (+ $0.01 per input image); 480p $0.20; 1080p $1.40 | Enterprise Terms [report]: customer owns output, may not present it as human-made or train AI on it | API is the automated path; the consumer app/subscription bans bots (AUP 2026-08-14 [report]) → **API only** | watermark/C2PA in API files **unknown** → T4 | **First paid option** after T4 (≈ $0.93 for 3 clips). Lite has no `last_frame` → seam by ffmpeg crossfade. Full `1.5` 720p = $1.40; older `grok-imagine-video` 720p $0.70. Docs are titled "SpaceXSI Docs" — re-check the contracting entity |
| **Seedance via BytePlus ModelArk** [read docs.byteplus.com/en/docs/modelark/model-pricing, updated 2026-10-19] | none found | 2.0 Mini ≈ $0.76–0.80 · 2.0 Fast ≈ $1.20 · 2.0 ≈ $1.52 · 2.5 ≈ $2.31 · older `seedance-1-0-pro-fast` 720p/10 s **$0.21** · 1.5 Pro silent ≈ $0.26 | charged only for successful generations; ToS clauses on output ownership/automation **[unread]** (the ToS page I fetched returned no usable text) | API | unknown | **BytePlus "is not available in the United States"** [read byteplus.com blog]; 2.0 series needs account balance > $30 to activate [read seedance-2-0 tutorial, 2026-09-29]; clip length 4–15 s. Region for the owner's location **not confirmed** |
| **Kling API** [read kling.ai/dev/pricing] | none found | 3.0 no audio **$0.84** · 2.6 / 2.5 Turbo **$0.42** | terms **[unread]**; prepaid resource packages, size of the cheapest unknown | API | request field `watermark_info.enabled` exists in the docs | Candidate; compare quality in a T4-like gate |
| **Hailuo (MiniMax API)** [read platform.minimax.io/docs/guides/pricing-video] | none for video (first 5 *images* free on one model) | 2.3-Fast 768p **$0.32** · 2.3 768p $0.56 · 02 512p $0.15 | terms **[unread]** | API | unknown | Candidate |
| **Third-party loop sites** (Loopa: one image → seamless loop 1080p/4K; Melies: loop an uploaded clip, 12 credits) [read] | unknown | unknown | licence not on the pages read | accounts needed, no API stated | unknown | **manual only**; do not automate |

Common rules: cost shown on the card before Approve; **budget guard** per card (default $3) and per month; a paid job is
`disabled` until the user taps its confirm; vendor prices change weekly — re-read on build day.

### 5.3 Loop sources and what "Loopforge" is

The name matches at least seven unrelated products (searched 2026-10-20):

| Product | What it is | Fit |
|---|---|---|
| **loopforge.net** | web **audio** looper: upload one track (30 s–60 min), get 10 min–8 h audio or an MP4 with **your own still image**; 1 free render ≤ 1 h; 8 h / 4K are paid; files deleted after 24 h; "no animated scenes, pans or zooms"; the user keeps rights to Output, no guarantee about monetisation or Content ID; sign-in needed [read loopforge.net, /terms] | Does the same job as our ffmpeg concat/crossfade — **redundant**; useful only as a manual cross-check |
| loopforge.ai | placeholder page "Launching Soon" [read] | none |
| "Loop Forge" (Superhive/Blender add-on) | procedural looping motion inside Blender [read] | only if the owner works in Blender |
| LoopForge (itch.io) | generative **music** loop composer | not video |
| LoopForge on nefas.tv | web app for seamless looping **3D** animations with visual effects (search excerpt) | only for 3D-style scenes; terms not read |
| `loopforge` seller on Booth.pm | paid animated stream-background loop packs (¥500 each); listing titles mention commercial use — truncated | licence **per listing**, re-check |
| @loop.forge (Instagram/TikTok) | "pick what to animate, motion style, timing" — product not identified | **unidentified** |
**Owner question:** which one did you mean? Default: loopforge.net as an optional manual tool, nothing automated.

Loop material policy (from the factory report [report] and the red lines):
- 3–6 compatible loops per video, rotated in random order with **no immediate repeat**; a new image/world for **each**
  video; **never one loop across a whole channel**.
- Sources, in order: ffmpeg motion (B0) → local Wan/LTX (B2, if T5 passes) → one paid API (B2, after T4) → bought packs
  only with a read licence. Stock overlays are avoided; procedural noise/rain is generated.
- The owner's hypothesis is a loop of **~30 s (unmeasured; R-visual-0004 is an owner statement with no sample)**; API clips are ≤ 10–15 s, so a 30 s loop = three clips with
  crossfades; the actual length comes from the rule cards (`loop_s`, S4).

### 5.4 Montage recipe (ffmpeg, design sketch — not run)

Source: factory report §2.4 tests on M1 8 GB with a synthetic source, **corrected** for YouTube's upload guidance
[report; re-check]. Originals are never modified; **no `-map_metadata -1` anywhere**; crossfade and loudness are production
steps, not pitch/speed changes.

1. **Encode the loop once** with YouTube-friendly settings, because `-c copy` later cannot change them: constant fps
   (25 or 30 gives an integer-frame period; 24 needs care), closed GOP of fps/2 (`-g 12 -x264-params open-gop=0` at 24
   fps), 2 consecutive B-frames, `-movflags +faststart`.
2. **Make the seam:** cross-dissolve the last `d` seconds onto the first `d` (`xfade=fade`, `d` = 1–2 s) so loop length is
   `T − d`; check **PSNR of last→first frame ≥ 30 dB** (measured 33.2 dB in the 2026-10-12 test vs 9.2 dB for a hard cut
   [report]).
3. **Rotate:** build a concat list of loop ids covering the target length, random order, never the same loop twice in a
   row; join with `-f concat -c copy` (≈ 1 s per hour of output, ~270 MB [report]).
4. **Mix audio:** tracks in plan order with `acrossfade` (2–4 s) into AAC 48 kHz stereo 384 kbit/s; a track may repeat at
   most `max_repeats` times (default 2) and never back-to-back; if the plan needs more minutes than the tracks give, the
   bot asks for more Suno songs instead of looping one song.
5. **Mux:** video copy + audio copy, `-use_editlist 0` (removes the edit list YouTube can mishandle; video then starts
   ≈ 0.083 s after audio [report]), `-t <audio length>`.
6. **Chapters:** track start offsets → `description.txt` lines `m:ss Title` (they replace the *planned* chapter times in the
   sheet's `description` text), first `0:00`, ≥ 3 lines, each ≥ 10 s
   (chapters need the channel's advanced features [report]).
7. **QC** → `qc.json`: `ffprobe` duration within ±1 s of plan; `silencedetect`; `blackdetect`; `ebur128` integrated
   loudness reported (gain only, no pitch/speed); seam PSNR; **cover sameness guard**: pHash Hamming distance > 8 to the
   tenant's last 20 covers (S2's definition of reuse, contracts §4.2).
8. **Output folder** `out/<card>/`: `video.mp4`, `thumbnail.jpg`, `description.txt`, `tracklist.json`, `manifest.json`
   (hashes, Suno ids, prompts, model versions, costs), `qc.json`, `upload-checklist.md`.
9. A **private test upload** of the first video per recipe version (gate T8) before any public one.
Time estimate [report]: loop crossfade 2.2 s, 1 h concat 1.0 s, so the mux is seconds; the mix is the slow step (minutes).
A visualizer overlay forces a re-encode (≈ 17 min per hour at a normal preset) and is out of B0.

### 5.5 Job queue

Built on the contract as updated on 2026-10-20 (`02-contracts.md` §9): every job in `build-sheet.json` has an `id`
(`j01`…, unique inside the sheet) and `depends_on` (a list of ids); one `suno_track` job per track; `loop` depends on
`cover`; `montage_spec` depends on **every** `suno_track` and on the `loop`; no cycles; the contract's idempotency key of a
job is `<lane>/<sorted tags>/<id>`. The queue adds two things the contract does not state: a card namespace and an input
hash (see "Contract gap" below).

One SQLite table in `factory.db` (extends `work`/`job_runs` from `topic-bot.md`):
```
jobs(row_id PK, card_id, tid,
     job_key,      -- "<card_id>|<lane>/<sorted tags>/<id>"  (contract key + card namespace)
     input_hash,   -- sha256(prompt + params + recipe/model version + input_hash of every dependency)
     kind, class, deps,           -- deps = sheet ids, as in depends_on
     state, lease_until, worker, attempts, cost_usd, result_path, error, created, updated,
     UNIQUE(job_key, input_hash))
state: queued | leased | done | failed | blocked_human | blocked_quota | blocked_wall | disabled | deferred | superseded
```
- **Idempotent:** same `job_key` + same `input_hash` returns the existing row (a finished one is a cache hit, which is
  what makes "re-run only dirty jobs" free). Same `job_key` + a **new** hash (the user edited something) inserts a new row
  and marks the older one `superseded`; old rows are kept as history for the learning log (§3.6).
- **Dependencies are a Merkle chain:** because a job's hash includes its dependencies' hashes, the contract graph does the
  invalidation: edit `cover` → `loop` and `montage_spec` re-hash; edit one `suno_track` prompt → `description` and
  `montage_spec` re-hash; edit `titles` or `thumbnail` → nothing else. A job is leasable only when every id in its `deps` has a `done` row whose hash
  matches the one this job's hash was computed from.
- **Enqueue check:** reject a sheet with a duplicate id, an unknown dependency id or a cycle (the contract says none exist),
  and a `loop` without `cover` or a `montage_spec` that misses a track — a malformed sheet is a bug in S6, not a retry.
- **Claim:** `BEGIN IMMEDIATE` + `UPDATE … WHERE state='queued' AND all deps done`; lease 10 min, extended by heartbeat;
  an expired lease returns the job to `queued` with `attempts+1`; max 3 attempts → `failed` + alert.
- **Classes and locks:** `cpu` (ffmpeg, checks; parallel), `gpu` (ComfyUI, local video; **one lock** shared with any LLM on
  the box [report]), `net` (paid API; budget guard), `human` (waits for a person; never blocks other cards), `research`
  (tenant key; quota ledger), `yt` (YouTube public pages; **capture server only, dormant, never for tenants**; §5.7).
- **Mapping** of the S6 job kinds (contracts §9):

| `job` | contract dependencies | class | worker | LLM | Default |
|---|---|---|---|---|---|
| `suno_track` | none | human | prompt pack message; done = file accepted by the track check | none | on |
| `cover` | none | gpu or net | ComfyUI core nodes / API | none | on (local) |
| `loop` | `cover` | cpu / gpu / net | ffmpeg motion / Wan-LTX / API (first frame = the cover) | none | ffmpeg on; API `disabled` |
| `thumbnail` | none (`jobs.md`) | gpu / net, then cpu | the sheet's thumbnail brief → image, then text overlay | none | on |
| `titles` | none | cpu | **content is already in the sheet** (5 numbered variants); the bot shows them, the user edits | none (LLM polish `deferred`) | on |
| `description` | every `suno_track` | cpu | the sheet's text; chapter lines are **recomputed from the real files** at montage (§5.4 step 6) | none | on after tracks |
| `montage_spec` | every `suno_track` + `loop` (a still video: `cover` instead of `loop`, per `jobs.md`) | cpu | §5.4 | none | on after tracks |

The queue follows `depends_on` only; it never infers an order of its own.

**Contract gap (request in the report).** `<lane>/<sorted tags>/<id>` identifies a job *inside one sheet*. Two videos of the
same lane and tags both contain `j01…jNN`, so the key alone would make the second video a cache hit of the first.
The queue therefore prefixes the card id. If the lead meant the key to be global, the sheet needs a sheet or run id.

**Several machines.** Options: (1) one host, several worker processes — works with SQLite WAL on one machine;
(2) **SSH claim** — a worker on another machine runs `ssh bee "python run.py job claim --class cpu"` and copies results
back; SQLite never crosses the network (a shared SQLite over a network is unsafe [report]); ssh to bee works (project
memory); (3) a small HTTP job server — a new daemon with auth, not worth it; (4) a mailbox folder with `.tmp` + `rename`
[report] — only for card hand-off between a Mac producer and a bee bot.
**Recommendation:** (1) in B0–B3, (2) when a second machine does real work. The Mac M1 8 GB is a conductor/ffmpeg worker,
not a GPU worker; the Mac mini belongs to another project and is not used. `# ponytail: SSH claim, no daemon.`

### 5.6 LLM steps: interactive or scheduled

Rule (global policy 2026-09-21, project rules R8–R10): scheduled, token-heavy or digest steps run only on
`gpt-5.6-luna`, pinned in the call and in the scheduler setting; no fallback; Luna unavailable → log and defer. Luna runs
through Codex, which is not installed. Qwen-on-bee is a deferred intention.
**Open owner decision: does a step started by a bot button count as scheduled?** Default taken: **yes, it counts** — so
nothing below runs on a button either until Luna is reachable.

| Step | Trigger | Label | Model | Default state |
|---|---|---|---|---|
| rule-pack selection (`pack.py`) | authoring session / later a button | none (deterministic code) | — | **on** |
| **sheet fill** (niche-formula skill: sheet `.md` + `build-sheet.json`) | a person in an interactive session (B0) | **interactive** | the session's model | B0: outside the bot. If the bot ever starts it: treated as **scheduled → `gpt-5.6-luna`, Codex missing → deferred** (D2, D17). Replacement path: deterministic filler |
| titles / description (content from the sheet) | job | none | — | **on** |
| titles / description "polish" | button ✨ | interactive → treated as scheduled | `gpt-5.6-luna` via Codex | hidden / `deferred` |
| image-prompt expansion | job | none (templates) | — | on |
| edit roll-up → candidates | manual command | none (SQL/Python) | — | on |
| Osborn runs (S5 skills) | the owner in a Claude Code session | interactive development, not covered | session model | n/a |
| Osborn / digest as a **recurring job** | scheduler | scheduled | `gpt-5.6-luna` | off |
| Codex worker agents (Part 6 "agents in parallel") | queue | scheduled | `gpt-5.6-luna` pinned twice | off |
| computer-use Suno worker (S1) | button | interactive → treated as scheduled | Luna (if the agent runs on Codex) | off (S0 manual) |
| Qwen controller on bee | — | deferred intention | not an exception | off |

Agents in the sense of the prompt ("prompts sent to agents that work in parallel") are, in B0–B3, plain **workers**
claiming jobs; LLM agents are the B-parking-lot items.

### 5.7 YouTube-touching workers: a remote server in another network only, dormant, stop on the first wall

**Owner rules.**
1. 2026-10-20: YouTube audio/frame capture runs on a server later; dormant now.
2. **2026-10-21, critical:** no YouTube access of any kind — watch pages, `i.ytimg.com`, audio/frame capture, `yt-dlp`, RSS,
   `curl` probes — from the owner's Mac or **any device on his home network, including bee and the Mac mini**. His own
   channel will live there; automated YouTube traffic from that network could get the channel flagged or removed. (On
   2026-10-20 the first anonymous watch-page request from this Mac got HTTP 429 / `google.com/sorry`; `YT_STOP` stays in
   place there.) Conservative reading used here: the owner's phone hotspot counts as the home network.

So every YouTube-touching worker runs on a **remote server in a different network, which the owner picks and pays for**.
**bee keeps all non-YouTube work** — bot, queue, ComfyUI, montage, Suno prompt packs — and never talks to YouTube.

**Scope.** "YouTube-touching" = S2 thumbnails and auto-frames from `i.ytimg.com`, S3 anonymous watch-page reads, S4 capture
(fresh headless browser, frames in memory, temporary audio clips). This is **corpus-building for the owner's rule base,
not a tenant feature**: no `yt` job is ever created for a tenant and a tenant's key is never used by one. Developer
Policies III.E.6 / III.I p.14 / III.E.1.a and the YouTube ToS still apply; the "capture, then delete" objection remains the
owner's accepted risk (master decision 1) — these jobs stay `disabled` until his informed yes **and** a budgeted box.
What the *product* does about YouTube: nothing from bee. The upload is a person using YouTube Studio on his own device; the
card's evidence/reference links are url-buttons a person taps; the bot never fetches, embeds or caches YouTube media (not even
a thumbnail URL passed to Telegram).

| Topic | Design |
|---|---|
| **Placement** | The `yt` class exists only on the remote box. The queue on bee **never leases a `yt` job to a home worker**; it exports a job file and the box runs it (below). The box has **its own public IP in a different network**, no route into the home LAN, no login to anything Google/YouTube/Suno, **no YouTube Data API key** (a wall on this box then cannot be tied to the finder key — an unproven link [report] that costs nothing to avoid), a dedicated OS user, and a browser profile created fresh by the worker and deleted after each run. The Suno profile lives on bee, never here. |
| **Which box** | The owner's choice and budget (D15). Options and list prices below. Mac mini, bee, the Mac, any home device: **forbidden**. Default: none chosen; the class stays dormant and costs nothing. |
| **Code guard** | Every YouTube-touching script refuses to run unless `RULEBASE_REMOTE_COLLECTOR=1` **and** the hostname is not a home machine (sketch below). |
| **Job in** | The owner types `ENABLE yt <class> <N>` on bee. bee writes one small `jobs/<run_id>.json` (class, list of `video_id`s from the corpus, cap, UTC time of the ENABLE; it expires after 24 h) and copies it to the box over ssh. The box refuses to start without a valid file. Direction is always **home → box**; the box never connects into the home network. |
| **Results back** | The box writes `outbox/<run_id>/`: the atom CSVs (S2/S3/S4 contract shapes), `manifest.json` (file names, sha256, row counts, UTC start/end, guard host id, wall status) and a `run.log` without response bodies. bee **pulls** it over ssh (`rsync -a` or `scp`, a dedicated read-only key and an unprivileged account on the box), verifies the sha256, then a local script merges the CSVs into `DATA_DIR`. That ssh session carries **files only — no YouTube traffic**. After a verified pull the box deletes the run folder. |
| **Forbidden plumbing** | No `ssh -D`/`-L`/`-R`, no SOCKS or HTTP proxy, no VPN or tunnel between home and the box, in either direction; home devices never browse YouTube *through* the box; the box is not a "proxy-like server" for anything. |
| Dormant | every `yt` job ships `disabled`; no scheduler (constraint 5); one finite foreground run per ENABLE (`run --max N`, resume from disk, each shell call under 10 minutes); one worker, concurrency 1; `yt_budget(day, class, used, cap)`; **caps per class:** S3 watch pages 20/day until the owner sets a number (master decision 2); S4 capture the owner's 10–20 videos/day (master decision 1); S2 CDN images no daily cap — a finite run, S2 plans ≈ 12k requests ≈ 1.7 h — but the same stop file |
| **Wall rule** | A wall = the first `google.com/sorry`, consent wall, HTTP 403 or 429 from `youtube.com` or `i.ytimg.com`. The worker writes **`YT_STOP`** in the box's data dir (one line: worker, UTC time, URL, status), stops and exits non-zero. **Every `yt` script checks the file before each request.** Before pushing any job, bee reads the box's stop file (`ssh box test -e …`, a file check, not YouTube traffic) and parks all queued `yt` jobs in `blocked_wall` (not `failed`; attempts unchanged). The bot alerts the owner once (direct HTTP). The **local** `YT_STOP` (from the Mac, 2026-10-20) stays where it is and keeps every home script refused; the box has its own file. |
| After a wall | nothing retries, rotates the IP, toggles a VPN, uses a proxy, stealth plugin or cloud browser, or solves a captcha. **No script re-provisions a box to get a fresh IP** — that is IP rotation; a new box after a wall is the owner's explicit decision. **Only a human deletes `YT_STOP`**, by hand, after deciding; no timer removes it. The next run after deletion starts with a one-video canary; a second wall → file again, the owner is told the IP is burned. |
| Not a wall | timeouts and 5xx are retried with backoff (max 3); only the wall conditions stop everything |
| Data kept | numbers only: CSV rows keyed by `video_id`; no media, no HTML, no transcript or lyric text (constraints 6, 8); temporary audio in one `mkdtemp` directory removed in `finally`; cached thumbnails (S2) stay **on the box** and are deleted after 30 days (decision 4) — images never travel home |
| Observability | `job_runs` + `yt_budget` on bee (mirrored from `manifest.json`); `/status` shows one line: `yt: dormant` · `yt: box ready` · `yt: enabled 7/20` · `yt: WALL since <UTC time>` |

**Cheapest suitable remote box — all "needs owner budget"** (list prices read 2026-10-21; VAT and tax not included unless a
provider says so; hourly billing and "destroy after use" not verified today):

| Box | Spec | List price | Fit for |
|---|---|---|---|
| Hetzner CX23 [read hetzner.com/cloud/cost-optimized] | 2 vCPU, 4 GB RAM, 40 GB NVMe, 20 TB traffic | **€ 5.99 / month**, excl. VAT; page lists **EU locations only** (NBG1, HEL1) and its button says "currently unavailable" | S2, S3 and S4 (4 GB is enough for Playwright + ffmpeg + librosa; a whisper step may need CX33) |
| Hetzner CX33 | 4 vCPU, 8 GB, 80 GB | € 8.99 / month excl. VAT, EU only listed | S4 with comfortable headroom |
| DigitalOcean Basic [read digitalocean.com/pricing/droplets] | 1 GiB / 1 vCPU / 25 GiB / 1,000 GiB transfer | **$6 / month** | S2 + S3 only (plain HTTP, no browser) — tight |
| DigitalOcean Basic | 2 GiB / 1 vCPU / 50 GiB / 2,000 GiB | $12 / month | S2 + S3 comfortably |
| DigitalOcean Basic | 4 GiB / 2 vCPU / 80 GiB / 4,000 GiB | $24 / month | S4 |
Cheapest that fits all three classes on one box: **≈ € 6 / month (Hetzner CX23, EU only, availability to check)** or
**$24 / month (DigitalOcean 4 GiB, region not read)**; the light classes alone: $6–12. **Dormant = no box = $0**; the
cost starts only when the owner approves a box. Location matters: anonymous requests from EU addresses are commonly sent to
a cookie-consent page, and the stop rule counts a consent wall as a wall — an EU box may therefore stop on its first
request (known behaviour of YouTube, **not tested here**); US locations exist at Hetzner (Ashburn, Hillsboro) but their
plans and prices are not on the pages I read. Datacenter IPs may also be challenged more than home IPs (hypothesis,
unmeasured). Expect that the box may be walled at once; the answer is then "class stays dormant", never a workaround.

**Code guard (design sketch, not run).** Duplicated at the top of `main()` of every script that touches a YouTube host
(S2, S3, S4, S7 probes; no shared module — contracts §1), so it is the first thing that runs:
```
1  if os.environ.get("RULEBASE_REMOTE_COLLECTOR") != "1":                      exit 3  "refused: not a remote collector"
2  if socket.gethostname().lower().split(".")[0] in HOME_HOSTS:                exit 3  "refused: home machine"
3  if (DATA_DIR / "YT_STOP").exists():                                         exit 4  "refused: stop file present"
HOME_HOSTS = constant tuple with the host names of the owner's Mac, bee and Mac mini (the lead fills the names)
```
- The variable is set **only** in the box's runner script or service unit — never in a shell profile, `.env` or repo file on a
  home machine. An optional line 2b (recommended): accept only if the hostname equals the box name recorded at provisioning
  (`RULEBASE_COLLECTOR_HOST`).
- Honest limit: a hostname list is a **tripwire against accidents, not a security boundary** (renaming a machine or a VPN on a
  home laptop passes it). It stops "I ran the collector on the wrong machine", which is the realistic failure.
- One stdlib test per script: run it with no variable → exit 3; with the variable and a home hostname (patched) → exit 3;
  with a stop file → exit 4. A repo-wide grep test lists every file that mentions `youtube.com`, `ytimg.com`, `googlevideo`,
  `yt-dlp` or `playwright` and fails if the file lacks the guard. S8 writes no code; this is a **contract request** to the lead.

**Open question (D18).** The official **YouTube Data API** (key-based, `googleapis.com`) is not named in the owner's list. The
product's Research path (§4.3) calls it with the renter's key from bee (T2) or from the renter's own machine (T1); the owner's
daily finder already runs from a cloud session. Default taken: the API is **not** covered by the 2026-10-21 rule (it names
pages, images, capture, yt-dlp, RSS — parsing). If the owner reads "any kind" to include the API, the `research` class moves
to a remote box too, and the "no API key on the capture box" rule above must then be re-decided.

`# ponytail: a plain file is the stop flag and a plain env var is the guard — every script can read them, a human can see them; no daemon.`

---

## 6. Risk table

"Owner decision" column: D-numbers refer to §8.

| # | Risk | Source / clause | Effect on design | Mitigation | Owner decision |
|---|---|---|---|---|---|
| 1 | Renters' own API keys vs one-project-per-client, own-credentials, no quota sharing | Dev. Policies III.D.1.b/c, Policies Guide, API ToS §15 [report]; reviewer: "text points against" | Split Generation (no key) from Research; T1 first, T2 only after Google answers; T3 rejected; no pooled keys | key never leaves the tenant's side in T1; ledger and 90 % stop in T2 | D1, D6 |
| 2 | Sharing derived data (hit rates, portraits, medians, scores) with renters = aggregation + derived metrics | III.E.2.a, III.E.4.h, Derived Metrics page [report]; master plan decision 4 | Generation tenants see rule *statements* and prompt packs, not per-channel/lane tables; evidence numbers owner-only | review by lead before any renter sees a number | D7 |
| 3 | 30-day storage of non-authorised API data | III.E.4.b–d [report]; corpus expires 2026-11-14 | `expires_at` on every foreign stat; `purge_expired` at worker start; thumbnails 30 d | tested purge; research tabs raw only | master decision 4 |
| 4 | Scraping / other technology to get YouTube data; walls (the first anonymous watch-page request from this Mac's IP got 429 / `google.com/sorry`, 2026-10-20) | III.E.6, III.I p.14, YouTube ToS/robots [report]; owner access rule 2026-10-16 [read]; lead message 2026-10-20 | product and tenant paths use only the official API with the tenant's key, no RSS; owner-corpus capture is a separate **dormant `yt` class on a remote server** with its own IP, no login, no API key on the box, and a global `YT_STOP` (§5.7) | allowed domains per worker class (product workers: Suno + vendor sites only); the dispatcher never leases `yt` jobs to a home worker; code guard | D15, D16 |
| 5 | Templated / repetitive / "inauthentic" content → demonetisation of the whole channel; cluster termination of linked channels | YouTube monetisation policy page; S-CTS paper (secondary) [report] | per-video new world, 3–6 rotating loops, human layer (own selection, titles, comments), cadence ≤ 2 long uploads/week/channel, a tenant's channels must differ; cover sameness guard in QC; no auto-upload | refuse a second channel with the same template for one tenant; checklist | D12 |
| 6 | AI disclosure and metadata | "Disclosing use of GenAI" page; C2PA [report] | `AI use = Yes` line locked in the description and checklist; no metadata stripping; stylised non-photoreal visuals | checklist; recipe forbids `-map_metadata -1` | — |
| 7 | Suno terms: robots, hCaptcha, licence loss on violation, results may coincide, one account per channel | Suno terms 2026-08-10/-09-03 [report] | S0 manual; S1 gated by written reply; stop at captcha; counters per account | receipts + hashes in `manifest.json`; private upload first | D5 |
| 8 | xAI / Grok: consumer app bans bots; API charges blocked generations; "not human-made" clause; marks unknown | AUP 2026-08-14, Enterprise Terms [report]; pricing page [read] | API only, never the subscription; budget guard; T4 inspects mark and C2PA | cost shown before Approve | D3 |
| 9 | Seedance / BytePlus: not sold in the US; activation > $30; ToS unread; may differ per region | BytePlus blog, Seedance tutorial [read]; ToS **[unread]** | optional adapter, off by default; US renters excluded | read ToS before use | D3, D8 |
| 10 | Kling / Hailuo terms unread; prepaid packages | pricing pages [read]; terms **[unread]** | optional adapters, off by default | read terms first | D3 |
| 11 | "Add more eroticism" button → limited / no ads, tool refusals and billing | Advertiser-friendly guidelines, Adult content [read local copy]; xAI violation fee [read] | capped ladder, warning, word list, adult original characters only (§3.4) | ad badge through checklist | **D4** |
| 12 | Earlier tool that feeds YouTube audio into Suno | project memory 2026-10-16; constraint 11; III.E.1.a [report] | never integrated | listed in §5.1 | — |
| 13 | Bot token / key leak; token or key in logs; (a key pasted into chat would sit in Telegram history — **designed out**) | topic-bot §5.6 [report]; fixed constraint 5 | **keys never go through Telegram** (§4.3 Entry); log mask for tokens and `AIza…` keys; restricted keys; `.env` chmod 600; dev and prod bots differ | grep logs = 0 test | D11 (= no) |
| 14 | Bot writes only to users who pressed Start; blocked users | Bot API [report] | outbox marks `blocked`; no retries to blocked chats | — | — |
| 15 | ComfyUI attack surface (malicious nodes, CVEs, miners on open ports) | factory report §2.5 [report]; ComfyUI is GPL-3.0 [read] | `127.0.0.1` only; core nodes only; secrets outside its process and OS user; version pinned; no "Update All" | if a bundle is shipped to renters (T1) check GPL notices | — |
| 16 | Luna/Codex not installed or unavailable | global policy; Codex missing [read digest] | all LLM steps default off; the sheet fill (an LLM step) is an interactive session outside the bot in B0; wrapper verifies the model; defer, never swap | §4.5 smoke test | D2, D17 |
| 17 | Owner quota rule: no unasked quota jobs | rule R1 (2026-10-08), R1a [report] | every quota job ships `disabled`; per-tenant typed ENABLE; owner's key never lent | audit list of schedulers printed at install | — |
| 18 | bee is one home machine: power, sleep, GPU speed unmeasured, no backup | factory report §2.5 [report] | gate T5/T7 first; sleep off; nightly local backup of `factory.db` by `.backup` (manual until the owner allows a scheduler); VPS = priced option | design ceiling ≈ 10 users | D9 |
| 19 | Cross-tenant leakage | — | per-tenant folder/DB/secret; workers get only the tenant dir; isolation test in B4 | OS user per tenant upgrade | — |
| 20 | Product name / brand | selling research: no "YouTube"/"YT" in name or domain [report] | neutral name; attribution wording | check before launch | D10 |
| 21 | Promising income | YPP thresholds change 2027-02-01 [report] | no income claims in the bot or marketing | — | — |
| 22 | **YouTube traffic from the owner's network could flag or remove his own channel** | owner rule 2026-10-21 (lead message; project memory `youtube-no-local-scraping`) | no YouTube access from the Mac, bee, the Mac mini or any home device; bee's role is bot, queue, ComfyUI, montage; YouTube-touching work only on a remote box in another network; results return as pulled files; no tunnels or proxies between home and box | the guard (`RULEBASE_REMOTE_COLLECTOR=1` + non-home hostname + no stop file) in every YouTube-touching script; a repo grep test; the local `YT_STOP` stays | D15, D18 |
| 23 | The remote box is walled at once (datacenter or EU address; consent page counts as a wall) | master rule 3 (stop rule); YouTube consent behaviour for EU IPs, untested here | class stays dormant; non-EU region preferred; no workaround | one-video canary after any stop | D15 |

---

## 7. Build order (waves B0–B5; "B" avoids a clash with the master plan's waves)

| Wave | Content | Proves | Gate |
|---|---|---|---|
| **B0** owner-only skeleton | §1: bot, card from a **pre-authored** `build-sheet.json` (fixture, then sheets filled in interactive sessions), text edit buttons + free-text ad-safety check and the "may" warning on any sensuality-raising edit, Approve/Drop, states incl. MONTAGE_PLAN, Suno prompt pack + manual drop, ffmpeg montage + QC, upload-ready folder; reliability tests from `topic-bot.md` §10 (kill -9, double click, offline 5 min, second instance, token grep) | the whole path works with two human clicks + upload; idempotent queue; recipe passes a private YouTube test (T8) | owner: bot token + D1; contracts §9 frozen; gate tests T3 (optional), T8 |
| **B1** local pictures and loops | ComfyUI cover/thumbnail worker (core nodes, 127.0.0.1), ffmpeg motion loops, redo loop with cap, sensual ladder chips, `edit_events` log; **chips need the contract's `params`; the bot calling `pack.py` needs a deterministic sheet filler (new build item, size unknown — prose quality is the risk)** | bee can render covers in acceptable time; edit loop converges (edits per accepted card, redo count) | **T5** (1 h bee test), T7 (sleep/memory) |
| **B2** optional animated clips | one paid adapter (Grok lite first) with budget guard and cost on the card; local Wan/LTX if T5 allows | cost per finished video; seam QC; is animated worth its price — compare with S9's animated-vs-static data | **T4** (≈ $0.93), D3 |
| **B3** learning | `rollup` → candidate rule cards, vote lift; owner review flow | candidates are sensible and not just taste noise (≥ 30 cards of data) | enough cards; D2 not needed |
| **B4** Generation rental pilot (no Google key) | tenant folders, onboarding for Telegram users, one-Suno-account-per-channel check, isolation tests, ToS/privacy screen | isolation, onboarding in 15 min, support load for 1–2 friends | owner yes; D7 (what renters may see); Suno answer 6.4 |
| **B5** Research tenants with own key | T1 first: key store, quota ledger, TTL purge, raw-only tabs, §4.4 onboarding | the key path is safe and quota-bounded | **Google's/owner's answer on BYO keys** (master decision 5), D6 |
| parking lot — each only on its own owner yes | SSH multi-machine workers; Suno S1 computer-use; Codex/Luna agents; Qwen; VPS; **YouTube capture on a remote box (dormant `yt` class, §5.7)** | — | D2, D5, D9, **D15** (box, **owner budget**) + the owner's informed yes (master decision 1) |

Effort sizes are my guesses, not measurements: B0 ≈ L (a week+; plus one authoring session per card), B1 ≈ M (+ the filler, unknown), B2 ≈ S–M, B3 ≈ S, B4 ≈ M, B5 ≈ L.

---

## 8. Owner decisions (defaults already taken)

| # | Question | Default taken |
|---|---|---|
| **D1** | Build for the owner only first; rental waits for Google's answer on renters' keys? | **yes** |
| D2 | Does an LLM step started by a bot button count as "scheduled" (Luna-only)? | **yes — so no LLM until Luna works** |
| D3 | First animation path? | ffmpeg motion + local image; paid API only after T4; Grok lite first, Seedance/Kling/Hailuo after their terms are read |
| **D4** | Cap level of the "more sensual" ladder, and may L2 appear in a thumbnail? | cap **L2**; thumbnail L2 only after the "limited ads" tap |
| D5 | Suno computer-use (S1)? | **no** until Suno's written reply and the owner's yes; S0 manual |
| D6 | Research tenants: T1 renter-hosted first, T2 after Google? | yes |
| D7 | What may a Generation tenant see? | rule statements + prompt packs; no per-channel/lane numbers |
| D8 | Seedance region for the owner's location | not used until confirmed |
| D9 | VPS for bot / queue / tenants | none; bee only (a VPS needs owner budget). The remote box for YouTube-touching work is a separate item: D15 |
| D10 | Product name without "YouTube/YT" | owner picks |
| D11 | Key entry through a Telegram chat message (`/setkey`) | **no** — constraint 5 (keys never in chat). T1: hidden input on the renter's machine; T2: local form via SSH port-forward or file drop, designed only if T2 is approved. Any chat paste would need the owner's explicit yes |
| D17 | Is a human-run Claude Code session that fills a sheet "interactive" (not covered by the Luna rule)? | yes; if the bot ever triggers the fill it counts as scheduled → Luna-pinned → deferred |
| D18 | Does the official YouTube Data API (key-based) count as "YouTube access" under the 2026-10-21 rule? | **no** — the rule names pages, images, capture, yt-dlp, RSS; if yes, the `research` class moves to a remote box (§5.7) |
| D12 | Max uploads advice per channel | ≤ 2 long videos/week |
| D13 | Redo cap per card | 5 |
| D14 | Which "Loopforge"? | loopforge.net as an optional manual tool |
| **D15** | Which **remote** box, provider and location for YouTube-touching work? (bee, the Mac and the Mac mini are forbidden — owner rule 2026-10-21) | none chosen; the `yt` class stays dormant at $0; a box needs owner budget (≈ € 6–24/month, §5.7) and a non-EU location is preferred |
| D16 | Daily caps for `yt` classes | S3 watch pages 20/day until the owner sets a number (master decision 2); S4 the owner's 10–20 videos/day; S2 thumbnails: finite runs only |

---

## 9. Sources (date read; "re-check" = perishable)

Read on 2026-10-20 (web):
- xAI pricing — https://docs.x.ai/developers/pricing (page says "Last updated October 10, 2026")
- BytePlus ModelArk pricing — https://docs.byteplus.com/en/docs/ModelArk/1544106 (page: updated 19 Oct 2026); Seedance 2.0 tutorial https://docs.byteplus.com/en/docs/ModelArk/seedance-2-0 (updated 2026-09-29); BytePlus blog https://www.byteplus.com/en/blog/dreamina-seedance2-0 ("not available in the United States")
- Kling API pricing — https://kling.ai/dev/pricing , https://kling.ai/document-api/productBilling/prePaidResourcePackage
- MiniMax Hailuo pricing — https://platform.minimax.io/docs/guides/pricing-video (read via search excerpt; re-check the page)
- LoopForge — https://loopforge.net/ , https://loopforge.net/about , https://loopforge.net/guides/make-long-ambient-videos , https://loopforge.net/terms (answer extracted by query; terms not read in full) , https://loopforge.ai ; Superhive https://superhivemarket.com/products/loopforge/docs ; Loopa https://loopa.art/how-to-make-money-on-youtube (pricing/licence not on the page); Melies https://melies.co/ai-video-loop ; nefas.tv https://nefas.tv/ (search excerpt only)
- Wan 2.2 — https://github.com/Wan-Video/Wan2.2 ; LTX-Video — https://github.com/Lightricks/LTX-Video ; ComfyUI — https://github.com/Comfy-Org/ComfyUI (GPL-3.0)
- YouTube Data API getting started — https://developers.google.com/youtube/v3/getting-started ; Google API keys — https://docs.cloud.google.com/docs/authentication/api-keys
- Codex config — https://developers.openai.com/codex/config-reference , https://developers.openai.com/codex/config-file/config-advanced
- Hetzner Cloud — https://www.hetzner.com/cloud/ and https://www.hetzner.com/cloud/cost-optimized/ (read 2026-10-21: CX23 € 5.99/month excl. VAT, EU locations listed, "currently unavailable"); DigitalOcean Droplets — https://www.digitalocean.com/pricing/droplets (read 2026-10-21, "Regular" CPU plans)
- Owner rule 2026-10-21 (lead message; project memory `youtube-no-local-scraping`)

From the project files (main checkout, not in git):
- `docs/2026-10-12-content-factory-research.md` (§2.3 Suno, §2.4 Grok/loops/ffmpeg, §2.5 ComfyUI/bee, §2.6 bot, §2.7 learning, §5 node map, §6 risks, §7 questions)
- `docs/research-2026-10-12/topic-bot.md`, `topic-comfy.md`
- `docs/2026-10-12-selling-research.md` (+ reviewer corrections)
- `docs/niche-analysis-2026-10-16/advertiser-policy-source.md` (fetched 2026-10-16)
- `docs/2026-10-14-project-context.md` (R1–R47, §10), `docs/2026-10-16-youtube-access-rule.md`
- integration worktree, read 2026-10-20: `rulebase/skills/niche-formula/SKILL.md` and `templates/jobs.md`, `rulebase/formula/pack.py` (header), `formula/examples/bedroom-rnb-valentines.json`, rule cards `R-thumbnail-0001/0002`, `R-sound-0001…0007`
- review: `context/full-test-2026-10-20.md` (S8 findings, fixed in this revision)
- plan folder: `01-master-plan.md`, `02-contracts.md` §7–§9 (§9 re-read 2026-10-20 after the lead's update: job ids, `depends_on` ids, idempotency key), `00-prompt.md` Part 6, `context/review-2026-10-20.md` items 5, 19

**Not read / still open:** BytePlus, Kling, MiniMax and LTX-2 terms of service; Suno's reply (questions 6.1–6.4); whether
Grok API files carry a visible mark or C2PA; bee GPU speed; Seedance region for the owner; how `sendRichMessage`
renders on clients; Telegram `deleteMessage` scope for incoming private messages; Google console menu names on build day.

---

## Appendix A — fixed owner constraints honoured (quoted in full from the S8 brief)

| # | Constraint (verbatim) | Where honoured | What would break it |
|---|---|---|---|
| 1 | Every LLM step is labelled interactive (a human pressed a button) or scheduled. Scheduled, token-heavy or digest steps run only on `gpt-5.6-luna`, pinned in the model call AND in the scheduler/task setting; no Sol/Terra/Astra/Claude/Qwen/Gemini fallback; if Luna is unavailable, log the error and defer the job. Luna runs via Codex, which is not installed here; Qwen-on-bee is a deferred intention, not an exception. Default: no LLM in the bot/scheduler path. Owner decision to list: does a bot-button LLM step count as scheduled? | §4.5, §5.6 (the **sheet fill is an LLM step**: B0 interactive, outside the bot), D2, D17 | any LLM call without a label; a fallback model; the bot starting the sheet fill on a schedule before Luna works |
| 2 | Quota-spending jobs ship DISABLED and need the owner's separate yes; each renter has their own Google project; no pooled keys. | §4.1, §4.3, §6 rows 1, 17 | enabling a job by default; reusing the owner's key for tenants |
| 3 | One paid Suno account per channel; a human presses Download; stop at any captcha; no unofficial wrappers; never strip or alter Suno/Grok metadata or watermarks; no speed/pitch change to disguise a song; the ffmpeg recipe keeps originals and metadata (no `-map_metadata -1`). | §5.1, §5.4 | `-map_metadata -1`; automated Download; a second channel on one Suno label |
| 4 | Browser/computer-use workers run in a dedicated fresh profile on bee, never in the owner's daily Chrome (it holds Google/YouTube logins); no proxies, VPN toggling, stealth plugins or cloud browsers to avoid captchas. | §4.2, §5.1 (Suno browser work on bee); **YouTube-touching workers run only on a remote server in another network** (owner rules 2026-10-20 and 2026-10-21: never bee, the Mac, the Mac mini or any home device) with the same fresh-profile / no-login / no-proxy rules, the code guard and the stop-on-wall file — §5.7 | using the owner's Chrome; any IP rotation; deleting `YT_STOP` by a timer; a Suno or Google login in the capture profile |
| 5 | ComfyUI on 127.0.0.1 only, core nodes only; bot token, keys and DBs outside the ComfyUI process; dev and prod bots separate; token only in `.env` (chmod 600); keys never in URLs, logs or chat; the bot writes only to users who pressed Start. | §2.1, §4.3 (**keys never go through Telegram**: no `/setkey`), §6 rows 13–15, D11 = no | a chat paste of a key; `--listen`; secrets in node fields; keys in a URL or log |
| 6 | No cloud budget: bee is the cloud; a VPS appears only as a priced option marked "needs owner budget". | §4.2 (d), §5.7 cost table, D9, D15. The 2026-10-21 rule makes a remote box **mandatory for any YouTube-touching work**, so it appears as a priced option marked "needs owner budget" and the class stays dormant until the owner approves it | planning around a paid server; running YouTube work on bee "because it is free" |
| 7 | Upload to YouTube is manual; AI use = Yes on every video; any edit that raises sensuality shows the limited-ads warning. | §3.4 (warning on **every** raise incl. L0→L1, "may" wording), §3.5, §5.4 step 8 | auto-upload; hiding the badge; a raise without a warning |
