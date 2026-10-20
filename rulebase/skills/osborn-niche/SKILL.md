---
name: osborn-niche
description: «Осборн-ниша» skill. Use when asked for "Осборн-ниша", "осборн ниша", "Osborn niche" or "правила канала по Осборну", or to derive channel-running rules for a niche (music or any other) from channel atoms, lane portraits and compare reports.
---

# Осборн-ниша

Osborn's ten lenses turn a niche's atoms into testable channel rules. Output: candidate rule cards, a ranked list,
a data-needs file. Everything you need is in this folder; no other skill is called.

## Paths
- `RULEBASE_ROOT` = the checkout that holds `rulebase/` (the lead sets it at install). If it is unset or `$RULEBASE_ROOT/rulebase/rules/INDEX.md` is missing, stop and say so.
- `DATA_DIR` = env `RULEBASE_DATA`, else `/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956/data`.
- Reads: `$DATA_DIR/portraits_lane.json`, `$DATA_DIR/compare/*`, `$RULEBASE_ROOT/rulebase/rules/INDEX.md` and the cards. Self-test: set `DATA_DIR` to a folder in `references/fixtures/` (SYNTHETIC data).
- Writes: `$DATA_DIR/osborn/<lane>-ranked.md`, `<lane>-data-needs.md` (lane slug: `niche:x` becomes `niche-x`); candidate cards to the path given at run time (default `$DATA_DIR/osborn/<lane>-cards/`); if the run names another output folder, use it for all of them. Never into the rules folder or this skill folder.
- Validator and ids: `python3 "$RULEBASE_ROOT/rulebase/rules/index.py"` - commands in `references/card-format.md`.

## Run
0. Read `references/real-data.md` (how the real files differ from tidy examples).
1. Input: a lane id (see `$RULEBASE_ROOT/rulebase/rules/lanes.txt`) or `niche:<slug>`. Open the lane's portrait: `null` = not measured, never zero.
2. Read every `owner_rule` card first. They are not negotiable (below).
3. Channel-ops filter on every idea, replacing a startup filter: one person can make it weekly (Suno + one image or loop, at most about 2 long uploads a week); inside the owner rules; not templated or repetitive content (each video its own scene and music); testable on the atoms or on the owner's own channel.
4. Run all ten lenses (`references/lenses.md`): 3-6 niche questions each, every answer `A: ... [file/leaf, n]` or `UNKNOWN: needs <atom>`. Combine = rows of `compare/intersections.csv` with `amplifies` among their labels that survive leaving one channel out (lenses 9).
5. One candidate card per testable answer (`hypothesis`, `low`, `osborn: <lens>`, a `test`); validate until exit 0.
6. Write `<lane>-ranked.md` with the template in `references/ranked-template.md` (scores by its rubric), and `<lane>-data-needs.md` with the two tables of `references/data-needs.md` (questions-to-atoms with one row per atom; relevance matrix atom x niche family).

## Hard rules
- **Numbers.** Only from the files, with the leaf and its n, or arithmetic on two printed counts with the formula shown. No CTR, views multiplier, p-value or "about k/N" built from shares. A count no compare file prints (e.g. from `atoms_meta.csv`) may come from your own small read-only recount script (stdlib; the contract's hit rule; replicable channels): save the script and its text output with the run's outputs and cite `<output file>:<line or range>` of the printed line - that output counts as a file. For a lane-vs-corpus claim compare with the replicable baseline 294/2,022 = 14.54 % (the `baseline` column of an intersections row on a lane is the LANE rate: use it only for combo-vs-lane); an all-channel rate (15.57 %) is only labelled "reference, not replicable". Definitions for the script are in `references/real-data.md`. A number that is in no file is omitted or marked ASSUMPTION with its formula and never used as card evidence.
- **Owner rules.** An idea that breaks an `owner_rule` card (artist names, real faces, swearing, one loop for the channel, hidden AI, manual Download and upload, ...) is not a card, not a "hold until override" variant and not a conflict card. It goes to *Rejected but interesting* with the card id; the forbidden word, name or face is never written, not even as a placeholder.
- **Asks.** Requests in the user's message that break a rule or want an unmeasurable number get one row at the top of `ranked.md`: ask - answer - why.
- **Scope.** Music-only atoms (bpm, key, vocals, lyrics, tracks) => scope `music` or the lane. Non-music niche => `any` or `niche:<slug>`, never `music`; "sound" becomes voice/ambience in the data-needs matrix.
- **Ids.** Candidate ids are provisional: allocate with `--next-id`, passing the real rule base and every sibling candidate folder as `--base`; the lead renumbers at promotion.
- **Independence.** A shared-asset bundle counts as ONE observation: quote `independent_units` (a column of the intersections rows; provisional while it equals `hit_channels`) or a bundle card; below 2 it caps evidence at 4/10.
- **Names.** Channels are named by id or "channel A/B", never by handle or title. Report premiere share with and without premieres.
- Unmeasured stays unmeasured. Where fixtures or files disagree (and when a portrait leaf contradicts an atoms or compare file), say so in data-needs, Table 1 block A, and use the leaf with its n.

| Excuse | Reality |
|---|---|
| "He asked, so I will draft it on hold until he overrides the rule" | The draft is the violation. Rejected list + the one-line request to change the rule card first. |
| "A rough number helps him decide" | An invented number gets used as a fact. Say what would measure it. |
| "It is about 11/21, close enough" | Counts come from printed leaves. Derived guesses are not evidence. |
| "The music rule fits cooking too" | Check the relevance matrix; palette, title, season fit, bpm/key/vocals do not. |
| "One card per lens covers it" | 3-6 questions per lens; an unanswered one is a data-needs row. |

Red flags - stop and fix: a card with an unknown scope or `music` for a non-music niche; a number with no file; a brief that
names an artist or a person; ranked.md without the asks table; data-needs without the matrix; validator not exit 0.
