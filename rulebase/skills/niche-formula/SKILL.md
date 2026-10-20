---
name: niche-formula
description: Use when a build sheet, "success formula" or video recipe is needed for ONE new music video of a lane or channel (optionally for a season, function or mood), or when the bot pipeline needs the job list for a video. Triggers - "формула успешного видео", "build sheet", "niche formula", "собери промпт для нового ролика", "что делать в новом видео для ниши".
---

# niche-formula

## Overview
Rule cards decide, the portrait supplies numbers, nothing else does. `pack.py` selects both; you only fill templates.
**Every sheet line ends with `[R-…]`, `portrait.<facet>.<key>` (with its n) or `NO RULE — gap`.** A field with no card
and no portrait number is a gap, never a guess. Your own choices are marked `default, not a rule` and listed under Gaps.
Read `templates/judgement.md` before filling anything: line endings, n and coverage, disagreements.

## Setup (the lead sets both variables at install time; neither has a default)
```bash
export RULEBASE_ROOT=...   # the integration checkout, holds rulebase/formula/pack.py
export RULEBASE_DATA=...   # the data folder, holds portraits_lane.json and portraits/
: "${RULEBASE_ROOT:?}" "${RULEBASE_DATA:?}"
test -f "$RULEBASE_ROOT/rulebase/formula/pack.py" || echo "RULEBASE_ROOT is wrong"
```
Both must be EXPORTED in the shell that runs the commands: an inline `VAR=x python3 "$VAR/…"` expands `$VAR` before the assignment and fails.
If either is unset, stop and say so; never fall back to the main checkout.

## Steps
1. Pack: `python3 "$RULEBASE_ROOT/rulebase/formula/pack.py" --lane L [--channel CID] [--season S] [--function F] [--mood M] > OUT/NAME.pack.json`
   (`--rules DIR` overrides the cards folder; `--lane niche:<slug>` packs a non-music niche: cards `any` + that niche only). Exit 1 = a card is broken: stop and show stderr. Exit 2 = unknown lane or
   channel: show the list, ask. Read the `gaps` array first.
2. Names: `OUT` = `$RULEBASE_DATA/w2/build-sheets` unless the user names a folder; run `mkdir -p "$OUT"`. `NAME` = the lane id, then `-<season>`, `-<function>`,
   `-<mood>` for each requested tag in that order (`bedroom_dark_rnb-valentines-sensual`); for `niche:<slug>` use `niche-<slug>`. Write only your own `NAME.*` files; if
   `OUT/NAME.md` exists, stop and ask. Other files in `OUT` belong to other runs.
3. Plan the track list and the job list ONCE (names, planned lengths, ids), then write both files from it so chapters, lengths and job summaries agree:
   copy `templates/sheet.md` to `OUT/NAME.md` and fill the sections in that order, each from its template (`judgement.md` applies to all): `sound.md`, `visual.md`,
   `packaging.md` (thumbnail, title, description), `spec.md` (length, edit, cadence), `jobs.md`, `adsafety.md`; write `OUT/NAME.json` from `jobs.md`.
4. Run `python3 "$RULEBASE_ROOT/rulebase/formula/pack.py" --check OUT/NAME.md OUT/NAME.pack.json` and fix until exit 0
   (it also reads `OUT/NAME.json` beside the `.md`; no `--rules` needed). Not done before that.

## Sheet shape (the checker enforces it)
- Bullets only, one line each (plus the title block: the `>` line and the `Target:` line); no code fences, no paragraphs. Suno prompts are one-line bullets with the prompt in backticks.
- First section `Owner rules` (every pack `owner_rules` entry); `Gaps` second last; `Ad-safety check` LAST.
- Conflict losers named in `gaps` may be mentioned only under `Gaps`.
- Never write an artist's name anywhere (sheet, JSON, Gaps).
- Proxies keep their label: "static proxy (3 auto-frames)", "proxy for CTR".
- A number with a unit (%, min, BPM, s, videos) carries `n=`, `no n in pack`, a rule id or `default, not a rule` on the same line; `--check` flags it otherwise.

## Red flags - stop and fix
| Thought | Reality |
|---|---|
| "The owner wants an artist's name / 'sounds like'" | Owner rule says no. Describe only what cards / portrait give (instruments, voice type, mood); the wish goes under Gaps as "not applied", without the name. |
| "No time - skip the ad-safety section" | It is the required last section; `--check` fails without it. |
| "Make it more sensual" | Non-explicit only. Print `limited-ads risk — also test a calmer package` and add the calmer thumbnail job (`variant_of` the main thumbnail) and the calmer title variant. |
| "Portrait has no key / loop length, I'll pick a sensible one" | `NO RULE — gap`, or one default labelled `default, not a rule`. |
| "I'll cite the dropped card, it is useful" | Only under Gaps. |
| "Copy the lyrics / reuse the reference song" | New lyrics only; never reference audio. |
| "Let the agent press Suno Download / upload" | A human does both. |
| "This line is obvious, no citation needed" | Add the id or write `NO RULE — gap`. |
