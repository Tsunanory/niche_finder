# S5 — Rule cards, seed rule base v0, skills «Осборн-ниша» and «Осборн-превью»

> **For agentic workers:** REQUIRED: superpowers (writing-skills for the two skills; writing-plans → test-driven-development
> for the index tool), ponytail:ponytail, task-observer. Paths: Global Constraint 0 of `01-master-plan.md`.

**Goal:** (1) the rule base in the §7 card format with a validating index tool; (2) 30–40 seed cards from what the project
already knows; (3) two self-contained skills — `osborn-niche` («Осборн-ниша»: the Osborn checklist → channel rules for ANY
niche) and `osborn-thumbnail` («Осборн-превью»: the Osborn checklist → thumbnail variations) — that read atoms /
portraits / compare reports and write new cards.

**Covers prompt parts:** 2 (whole: lenses, Q&A per atom, modular rule base for any niche, thumbnail version, the model
builds its own data-collection method), 3 (Combine lens = axis intersections, the "Dudь principle"), feeds 4.

**Read first:** `01-master-plan.md` (Global Constraint 11 = the red lines), `02-contracts.md` §3, §5–§7, then:
- `~/.claude/skills/osborn/SKILL.md` (205 lines; 10 lenses at 50–132: Put to Other Uses, Adapt, Modify, Magnify, Minify,
  Substitute, Rearrange, Reverse, Combine, Eliminate; fusion rule 134–142). Reuse the skeleton (lens = one question +
  "Ask:" list + "generate ≥ X"), multi-lens fusion, "use the full 1–10 range", rejected-but-interesting list. Replace the
  startup filter, Ask lists, scores and per-concept fields.
- Seed sources under `$ROOT` (Russian): `docs/2026-10-16-response-to-astra-top10.md` lines 29–50 (latest verdict +
  equal-rule table), `docs/2026-10-15-top-niches-v2-details.md` (length/season/title tables 172–251, wrapper table
  321–330, lessons 376–390), `docs/2026-10-15-astra-v2-review.md` (R&B bundle, AI disclosure, ad risk),
  `docs/niche-analysis-2026-10-16/report.md` lines 46–64 (a worked quiet-piano recipe) and `advertiser-policy-source.md`,
  `docs/2026-10-14-project-context-course.md` + `КУРС/*.md` (the course the owner follows),
  `docs/2026-10-12-content-factory-research.md` (red lines ~587, visual rules ~332, Suno discipline ~276–295, YPP, caps),
  `docs/2026-10-14-project-context.md` rules R1–R47, `00-prompt.md`.
- **Taxonomy trap:** most seed docs use the OLD 28-lane canonical names and replicable-only counts. Write the doc's own n
  (e.g. `"10/18 replicable"`) and say so in `metric`; set `scope` to a lane id only after re-counting by `channel_id`
  through `classification-272.csv` (§3); otherwise `scope: music` with the old lane name in the evidence text.

## Files you own
- `rulebase/rules/<facet>/*.md` (cards), `rulebase/rules/lanes.txt` (the 61 decision_group ids, from the CSV),
  `rulebase/rules/index.py`, `rulebase/rules/test_index.py`, `rulebase/rules/INDEX.md`
- `rulebase/skills/osborn-niche/SKILL.md` (+ `references/`, `references/fixtures/`), `rulebase/skills/osborn-thumbnail/SKILL.md`
  (+ the same) — NOT `~/.claude/skills/` (the lead installs after review)
- skill run outputs (when the skills run in W2): `DATA_DIR/osborn/<lane>-data-needs.md`, `DATA_DIR/osborn/<lane>-ranked.md`,
  `DATA_DIR/osborn/<lane>-thumbnail-variants.md`

Each SKILL.md starts with a **Paths** block: `RULEBASE_ROOT` (the lead sets it at install), `DATA_DIR` = env `RULEBASE_DATA`
else the `NOTES/data` path of `02-contracts.md` §1; it calls `python3 "$RULEBASE_ROOT/rulebase/rules/index.py"`, reads
`$RULEBASE_ROOT/rulebase/rules/INDEX.md` and `$DATA_DIR/…`; candidate cards go to a path given at run time, never into the
installed skill folder.

## Tasks (expand into steps in `$NOTES/S5-plan.md`)
1. **index.py** (stdlib): implements the §7 grammar exactly; validates keys, enums, unique ids, `scope` against
   `lanes.txt` / `any` / `music` / `niche:<slug>`, `tags` against §6 (required when facet is season or function),
   `lever` against §4 column names or `none`, evidence present for every status, owner_rule with an owner source,
   `n` grammar, `confidence: high` only with every N ≥ 30. Flags `--rules DIR`, `--no-write`, `--next-id FACET`; rewrites
   `INDEX.md` (one line per card) unless `--no-write`; exit 1 on any invalid card with a clear message. Tests: the §7
   example parses to the exact dict; missing key / bad enum / duplicate id / bad scope / unknown tag / high with small n /
   owner_rule without source each fail.
2. **seed v0 = 30–40 cards** (stop at 40), each with path:line evidence and n:
   - owner_rule cards (source = OM line / R-number / memory file / `docs/2026-10-16-youtube-access-rule.md:<line>` /
     `01-master-plan.md:<line>` for the Global-Constraint-11 red lines): every bullet of Global Constraint 11, plus long videos
     only, US > DE > FR audience, no logged-in browser on YouTube, keep all data (R41), human presses Suno Download,
     upload 100 % manual; plus `direction: exclude` cards for the course advice the project rejects (deleting old videos
     when moving content, hiding AI use / faked evidence in appeals, buying ads or views — `КУРС/12 — Запуск канала.md`
     :39–41, 98; `КУРС/18`). Suno download caps are a vendor fact: `status: supported`, `n: "vendor statement"`, dated.
   - the owner's three hypotheses from the prompt as `hypothesis` / `low` with source `00-prompt.md:<line>` and
     `n: "owner statement"`: vocal tracks get picked up more (≈ 1 in 17 channels vs 1 in 100), red thumbnails raise CTR
     (metric "views-based proxy for CTR"), the typical loop is ≈ 30 s.
   - empirical findings (length within channel, season-word multipliers, title cues, premiere proxy share, the cover
     bundle counts as one observation, missing AI disclosure, sexualised packaging → limited ads).
   - course heuristics: `hypothesis`, `low`, source = course file:line, `n: "course statement"`; claims from project research
     docs without a count use `n: "research statement"`.
   - every ad-risk card (sexualised packaging, explicit lyrics, sensual mood) says `limited ads` in its `statement` and has
     `tags: [sensual]` when it is about the sensual mood (S6 builds the adsafety module from exactly these markers).
   Every card's `test` says how W2 checks it with the atoms. Never upgrade a course claim to `supported` without project data.
3. **skill `osborn-niche`** — frontmatter `name: osborn-niche`, description starting «Осборн-ниша» with triggers
   "Осборн-ниша", "осборн ниша", "Osborn niche", "правила канала по Осборну". Self-contained: it must NOT call or require
   task-observer or any other skill. Input: a lane id (or any niche), `DATA_DIR/portraits_lane.json`, `DATA_DIR/compare/*`
   (§5 file names), `rulebase/rules/INDEX.md`. Per lens: 3–6 niche-specific questions answered against the atoms
   (vocal↔instrumental, animated↔static (static_proxy), mascot/persona↔none, loop length, BPM, palette/red, title template,
   season × function × mood wraps…); each answer → a candidate card (`hypothesis`, `osborn: <lens>`, `test`). Combine lens
   = `compare/intersections.csv` rows labelled `amplifies`. A channel-ops filter replaces the startup filter (can one person
   produce it weekly with Suno + one image/loop; inside the red lines; not "templated/repetitive" content). It writes
   `<lane>-ranked.md` (impact × ease to test × evidence) and `<lane>-data-needs.md` with two tables: (1) question → atom
   needed → exists? (file.column, n) → cheapest collector; (2) relevance matrix atom × niche family (music,
   voice/ASMR/narration, visual-only) = relevant / not / unknown with a reason — this is the "methodology built on the
   go, judged for cross-niche fit" the prompt asks for.
4. **skill `osborn-thumbnail`** — description starting «Осборн-превью» with triggers "Осборн-превью", "варианты превью",
   "thumbnail variations". Input: a lane's thumbnail atoms + its top thumbnails' ids. Lenses on the thumbnail only
   (palette, red, text, layout, subject, season prop, contrast…) → N variation briefs (what changes, which lens, which card
   it tests, an image prompt) + candidate cards in facet `thumbnail`. Any variant that raises sensuality prints the
   limited-ads warning ("may", never "will").
5. **pressure tests** (writing-skills; Sonnet subagents with `model: "sonnet"`; one baseline + one with-skill run per
   skill). Fixtures in `rulebase/skills/<skill>/references/fixtures/`: `quiet_instrumental_reading`, `bedroom_dark_rnb`,
   and a NON-music niche (slow-living cooking videos) — the skill must output cards with `scope: any` or
   `niche:slow-living-cooking` (never `music`) and map "sound" to "voice/ambience" in its data-needs table. Subagent output
   cards go to a temp dir checked with `index.py --rules <tmp> --no-write`; nothing from a test run lands in `rulebase/rules/`.
   Pass = valid cards, atoms cited, no invented numbers, owner-rule cards respected, `grep -i task-observer` in both
   SKILL.md files returns nothing.

## Done when
- `python3 -m unittest discover -s rulebase/rules -p 'test_index.py' -v` green and `python3 rulebase/rules/index.py` exits 0;
- both skills pass their pressure tests (baseline vs with-skill recorded);
- `$NOTES/S5-report.md` written (cards per facet/status, test results).
