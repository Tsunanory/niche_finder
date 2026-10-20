# Judgement rules (read once, apply everywhere)

## Line endings and defaults
- A line ends with the citation of what sourced it: `[R-…, portrait.<facet>.<key>]`.
- Part of a line is your own choice: put `(<what> default, not a rule)` INSIDE the line, e.g. `(genre default, not a rule)`, keep the ids at the end,
  and list the choice once under Gaps.
- A line that is ONLY your own choice, or a process step no card covers (hand-offs), ends with `NO RULE — gap`.
- Process reminders that an owner rule already states (human presses Download, no speed or pitch trick) live in Owner rules; do not repeat them elsewhere.

## n and coverage
- A number's n is the pack `portrait.n[<facet>.<key>]` = `{videos, channels}`: write "n=<videos> videos, <channels> channels". No entry -> write "no n in pack".
- Coverage label "coverage <x>, pilot-sized" when the value in `portrait.coverage` is below 0.1:

| portrait keys | coverage key |
|---|---|
| `sound.*` | `audio` |
| `visual.visual_kind_top`, `static_share`, `loop_s_median`, `cuts_per_min`, `animated_share` | `frames` |
| `visual.static_proxy_share` (say "static proxy (3 auto-frames)") | `autoframes` |
| `thumbnail.*` | `thumb` |
| `engagement.heat_*` | `watch` |
| `title`, `length`, `cadence`, `axes`, likes / comments | `meta` (no label) |

## Disagreements
- Conflicts `pack.py` already resolved (its gap line says which card was dropped): copy that line, do not re-decide.
- Card vs card, `pack.py` kept both: the stronger wins (status, then confidence; equal -> the card whose tags match a requested tag; still equal -> both stay as labelled test variants).
  The loser is listed under Gaps as "not applied: disagrees with <id>".
- Card vs a portrait number (a portrait number has no status): the brief follows the stronger CARD; a card that contradicts the portrait median is
  kept as ONE labelled test variant ("hypothesis, proxy for CTR") and shown with both numbers. Doing both is allowed.
- A sensual-tagged card applies to its own facet only (a thumbnail lever shapes the thumbnail, not the cover); a requested mood word goes into
  a prompt only when a selected card carries that tag; sensual wording stays non-explicit.

## Gaps
- Copy each `pack.gaps` line (shortened), then add the lines you wrote. Every Gaps line (conflict lines included) ends with `NO RULE — gap` or, for an owner request
  that was not applied, with the id of the rule that stops it - e.g. `owner's artist wish: not applied [R-sound-0001]` (never the name).
- Owner requests that were not applied are listed too (an artist name, skipping the ad-safety section, explicit wording). End each with the id of the
  rule that stops it, or with `NO RULE — gap` when only this skill stops it, e.g. `owner asked to skip the ad-safety section: not applied, it is required — NO RULE — gap`.

## Channel cards without a channel
`--channel` unset: cards of facet `channel` with scope `any` still apply as lane-level rules and are used in Wrap.
