# S8 — Product pipeline architecture (document only)

> **For agentic workers:** REQUIRED: superpowers (brainstorming discipline: options with trade-offs, a recommendation,
> no code), ponytail:ponytail (YAGNI on every box in the diagram), task-observer. **Write no code.**
> Paths: Global Constraint 0 of `01-master-plan.md`.

**Goal:** describe the service from the prompt's Part 6 so the owner can decide what to build first: instances, the
renter's own API key (with the onboarding instruction), Codex init, the Telegram bot with ComfyUI ("conf.UI" in the prompt
= ComfyUI, installed at `~/ComfyUI`), edit buttons per parameter, generation after approval (Suno, animation, loop
sources), auto-montage as the next step after approval, and the build sheet (`02-contracts.md` §9) dispatched to parallel
agents on one or several machines.

**Covers prompt parts:** 6 (whole).

**Read first:** `01-master-plan.md`, `00-prompt.md` Part 6, `02-contracts.md` §8–§9, and under `$ROOT`:
`docs/2026-10-12-content-factory-research.md` (bot = aiogram + long polling + SQLite outbox; card = picture + 2 song clips
+ reference + numbers + why, buttons ✅ ❌ ✏️ 🔁; learning from every user's votes; Grok via subscription + computer-use
breaks xAI AUP, Grok API ≈ $0.30 per 10 s loop; Suno discipline ~276–295; ComfyUI rules ~413–425; no LLM in the
bot/scheduler path ~467, ~880; YPP from 2027-02-01 = 1,000 subs + 8,000 h), `docs/research-2026-10-12/topic-bot.md` (full
Telegram card/vote/comment/outbox design with SQL schema — extend it with the edit buttons, don't redesign),
`docs/research-2026-10-12/topic-comfy.md`, `docs/2026-10-12-selling-research.md` (Developer Policies: BYO key per
customer vs III.D.1.c, aggregation III.E.2.a, derived metrics need approval, 30-day storage, no "YouTube/YT" in the
product name), `docs/niche-analysis-2026-10-16/advertiser-policy-source.md`, `docs/2026-10-14-project-context.md` (machines:
Mac M1 8 GB, macmini M1 16 GB (another project's host), bee Core Ultra 9 + 96 GB = "the cloud"; rules R1–R47).

## Fixed owner constraints (inputs, not options)
1. Every LLM step is labelled interactive (a human pressed a button) or scheduled. Scheduled, token-heavy or digest steps
   run only on `gpt-5.6-luna`, pinned in the model call AND in the scheduler/task setting; no Sol/Terra/Astra/Claude/Qwen/
   Gemini fallback; if Luna is unavailable, log the error and defer the job. Luna runs via Codex, which is not installed
   here; Qwen-on-bee is a deferred intention, not an exception. Default: no LLM in the bot/scheduler path. Owner decision
   to list: does a bot-button LLM step count as scheduled?
2. Quota-spending jobs ship DISABLED and need the owner's separate yes; each renter has their own Google project; no pooled keys.
3. One paid Suno account per channel; a human presses Download; stop at any captcha; no unofficial wrappers; never strip
   or alter Suno/Grok metadata or watermarks; no speed/pitch change to disguise a song; the ffmpeg recipe keeps originals
   and metadata (no `-map_metadata -1`).
4. Browser/computer-use workers run in a dedicated fresh profile on bee, never in the owner's daily Chrome (it holds
   Google/YouTube logins); no proxies, VPN toggling, stealth plugins or cloud browsers to avoid captchas.
5. ComfyUI on 127.0.0.1 only, core nodes only; bot token, keys and DBs outside the ComfyUI process; dev and prod bots
   separate; token only in `.env` (chmod 600); keys never in URLs, logs or chat; the bot writes only to users who pressed Start.
6. No cloud budget: bee is the cloud; a VPS appears only as a priced option marked "needs owner budget".
7. Upload to YouTube is manual; AI use = Yes on every video; any edit that raises sensuality shows the limited-ads warning.

## Output (files you own)
- `rulebase/docs/product-architecture.md`:
  1. one-page summary: the smallest version worth building first and the one owner decision it needs;
  2. component diagram (mermaid) + data flow for one video from "user sends a channel" to "upload-ready folder";
  3. bot UX: card layout, every edit button (thumbnail direction with free text, title, description, each build-sheet
     field), the re-generate loop, the montage step as a state after approval (what the user sees, retry), how edits
     become new rule-card candidates (learning);
  4. tenancy: renter onboarding (a numbered instruction, English + Russian draft: create a Google project, enable the
     YouTube Data API, create and restrict a key, paste it into the bot), how the key is stored and used (per-tenant
     quota, encryption at rest, never logged), the instance model (one per tenant vs shared workers; bee only), what
     "Codex init" sets up exactly;
  5. generation workers: Suno (prompt prepared, human presses Download), animation options compared (Grok API, Seedance,
     Kling, Hailuo, local ComfyUI image-to-video on bee — free tiers, cost per 10 s, licence, ToS for automation), loop
     sources (Loopforge and alternatives: what each is, licence of the material), montage (ffmpeg recipe: loop × length,
     chapters, crossfades), the job queue for `build-sheet.json` jobs (one queue, idempotent jobs, agents on several machines);
  6. risk table: each risk (Developer Policies clauses, Suno/xAI/Seedance terms, YouTube templated/repetitive content and
     AI-disclosure rules, 30-day storage, the "add more eroticism" button → limited ads and image-tool refusals — design: a
     capped "more sensual" level with a warning, free text checked against the policy word list) → effect on the design →
     mitigation → owner decision;
  7. build order in waves with what each wave proves.
- `$NOTES/S8-report.md`.

## Rules
- No API calls, no logins, no sign-ups, no purchases, nothing installed. Web research is fine (vendor docs / terms pages);
  cite URLs with the date read; anything older than this month is marked "to re-check".

## Done when
- the document has all 7 sections with sources and the fixed constraints honoured; the summary names the first build and
  its decision; report written.
