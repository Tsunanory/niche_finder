# S6 — "Success formula": `pack.py` + skill «niche-formula» (modular prompt assembly)

> **For agentic workers:** REQUIRED: superpowers (writing-plans → test-driven-development; writing-skills for the skill),
> ponytail:ponytail, task-observer. Paths: Global Constraint 0 of `01-master-plan.md`.

**Goal:** not one static prompt — one module per facet that picks the right rule cards for a lane / channel / season /
function / mood and assembles a **build sheet** for one new video (Suno style prompts per track, cover image + loop
prompt, thumbnail brief, titles, description, video spec, ad-safety check) plus a machine-readable `build-sheet.json` of
independent jobs that parallel agents can run. Every line cites rule ids or says `gap`.

**Covers prompt parts:** 4 (whole), feeds 6 (the bot shows the sheet; agents run its jobs in parallel).

**Read first:** `01-master-plan.md` (Global Constraint 11), `02-contracts.md` §5–§9, `~/.claude/skills/browser-use/SKILL.md`
lines 285–301 (Suno inputs: genre/sub-genre first, then mood, 2–3 instruments, vocal type, production, BPM, key; NEVER
artist names; new lyrics only, never transcribed ones; instrumental → Instrumental on + section tags),
`$ROOT/docs/niche-analysis-2026-10-16/report.md` lines 46–64 and `advertiser-policy-source.md` (limited ads for
sexualised titles/thumbnails/themes).

## Files you own
- `rulebase/formula/pack.py`, `rulebase/formula/test_pack.py`, `rulebase/formula/fixtures/` (SYNTHETIC rule cards in the
  exact §7 format incl. the §7 example verbatim, a synthetic `portraits_lane.json` and one channel portrait — S5 writes the
  real cards in parallel, S9 the real portraits)
- `rulebase/skills/niche-formula/SKILL.md` (+ `templates/` per module if useful)
- examples: `rulebase/formula/examples/quiet-reading-thanksgiving.{md,json}`, `rulebase/formula/examples/bedroom-rnb-valentines.{md,json}`
  (headers say "FIXTURE EXAMPLE — not real data")

## Tasks (expand into steps in `$NOTES/S6-plan.md`)
1. **pack.py** (stdlib; §8 exactly): the §7 grammar parser (same assertions on the §7 example as S5's tests); scope
   inheritance `any ⊃ music ⊃ lane` (+ `niche:`), status ≠ rejected, `tags` matching, ordering, one module per facet +
   `adsafety`, `owner_rules` copy, conflict handling, `facets_hit` vs `facets` rule, exit 1 on unknown facet, exit 2 on
   unknown lane (with the list). Tests: scope inheritance; rejected excluded; a christmas-tagged card appears only with
   `--season christmas`; a `tags: []` card always appears; an owner_rule in facet `channel` is in `modules.channel` and in
   `owner_rules` and survives a conflict; empty facet → `gaps`; a lane with 40 hit videos from 3 channels uses
   `facets_hit`, a lane with 5 does not; a `sensual`-tagged card and a `limited ads` card with `tags: []` both land in
   `adsafety` on a run without `--mood`; a `niche:slow-living-cooking` card is returned for `--lane niche:slow-living-cooking`
   and for no music lane.
2. **skill `niche-formula`**: run `pack.py` → fill each module from its template → write `<name>.md` + `<name>.json` (§9).
   Modules: `sound` (Suno style prompt per track, BPM/key spread from the portrait, vocal vs instrumental from cards, lyric
   theme + rhyme guidance, new lyrics only), `visual` (still / subtle loop / slideshow choice, loop length, scene prompt; a
   season wrap is a scene, e.g. "Christmas 1950 at the Grand Hotel"; never one loop for a whole channel), `thumbnail`
   (brief + hand-off to «Осборн-превью» for variants), `title` (5 variants following the template cards and the
   season/function words), `description` (chapters with track names; AI-music disclosure line), `length`/`edit` (duration,
   track count, loop/cut tempo), `cadence` (publish window for the season, ≤ about 2 long uploads/week), `owner_rules`
   (printed first), `adsafety` (last section: a pre-publishing checklist for cover, title, lyric theme, sounds, visuals;
   any sensual / explicit lever prints "limited-ads risk — also test a calmer package"). A field with no card prints
   `NO RULE — gap`, never a guess. Scripts are called as `python3 "$RULEBASE_ROOT/rulebase/formula/pack.py"`, where the
   skill states `RULEBASE_ROOT` (the lead sets it at install time).
3. **pressure test** (writing-skills; one baseline + one with-skill Sonnet run, `model: "sonnet"`) on the fixtures: every
   line has a rule id or `gap`; no artist names; owner-rule cards respected (Suno download is manual, AI disclosed);
   `adsafety` present in both examples; in `build-sheet.json` every `depends_on` id exists and the job graph has no cycle.
4. **two examples** from fixtures (paths above).

## Done when
- `python3 -m unittest discover -s rulebase/formula -p 'test_pack.py' -v` green;
- skill pressure test recorded; two example sheets (`.md` + `.json`) written;
- `$NOTES/S6-report.md` written (contract change needs go under "Contract requests").
