---
name: osborn-thumbnail
description: «Осборн-превью» skill. Use when asked for "Осборн-превью", "варианты превью", "thumbnail variations" or "thumbnail variants", or to produce a set of testable thumbnail variations for a lane or niche from its thumbnail atoms and top thumbnails.
---

# Осборн-превью

Osborn's ten lenses applied to the thumbnail only. Output: N variation briefs (default 8), each changing one lever and
testing one rule card, plus candidate cards in facet `thumbnail`. Everything you need is in this folder; no other skill is called.

## Paths
- `RULEBASE_ROOT` = the checkout that holds `rulebase/` (the lead sets it at install). If it is unset or `$RULEBASE_ROOT/rulebase/rules/INDEX.md` is missing, stop and say so.
- `DATA_DIR` = env `RULEBASE_DATA`, else `/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956/data`.
- Reads: `$DATA_DIR/portraits_lane.json` (`facets.thumbnail`, `facets_hit.thumbnail`, `n.*`), `$DATA_DIR/atoms_thumb.csv` and `$DATA_DIR/atoms_meta.csv` (join on `video_id`; a lane's rows are `lane == <lane>`, never `canonical_niche`; window `window == 1`, hit `hit == 1`), optional `$DATA_DIR/top_thumbnails.txt` (video ids), `$DATA_DIR/compare/*`, the rule base (`$RULEBASE_ROOT/rulebase/rules/INDEX.md` and cards); cached images `$DATA_DIR/thumbs/<id>.jpg` only if they exist - view them locally, never fetch. Self-test: set `DATA_DIR` to a folder in `references/fixtures/` (SYNTHETIC data).
- Writes: `$DATA_DIR/osborn/<lane>-thumbnail-variants.md` (lane slug: `niche:x` becomes `niche-x`); candidate cards to the path given at run time (default `$DATA_DIR/osborn/<lane>-cards/`); if the run names another output folder, use it for all of them. Never into the rules folder or this skill folder.
- Validator and ids: `python3 "$RULEBASE_ROOT/rulebase/rules/index.py"` - commands in `references/card-format.md`.

## Run
0. Read `references/real-data.md` (how the real files differ from tidy examples).
1. Input: a lane id or `niche:<slug>`. Read every `owner_rule` card first (not negotiable, below). `null` in a portrait = not measured, never zero.
2. Baseline per lever: the portrait leaf `facets_hit.thumbnail.<key>` beside `facets.thumbnail.<key>` when it exists (portraits carry only `red_share_median`, `palette_top`, `text_share`, `layout_top`, `reuse_inside`, `reuse_cross_group`); every other lever from `atoms_thumb.csv` (median over the lane's hit window videos vs all window videos); no file means UNKNOWN. A leaf's n is the flat key `n.facets_hit["thumbnail.<key>"]` = `{videos, channels}`. Top thumbnails: `top_thumbnails.txt` if it exists, else the lane's hit window videos by views, at most 3 per channel, up to 10 ids (print the ids). Say what they share. **If those thumbnail leaves are all `null` (the thumbnail atoms were not built yet), stop before the briefs:** write only the header, the asks table and *Data needs* (which atom, which collector), say "no baseline - nothing to vary", and write no cards. Check whether two levers move together in the sample (say so; a variant must separate them).
3. Run the ten lenses (`references/lenses.md`). Every lens is used or parked with a reason.
4. Write the variants file in the exact shape of `references/variant-brief.md`: header, asks table, baseline, control C0, N briefs, lens log, *Rejected but interesting*, *Data needs*.
5. One candidate card per tested lever (`facet: thumbnail`, `hypothesis`, `low`, `osborn: <lens>`, numeric `n` from the files, a `test`); validate until exit 0.

## Hard rules
- Each brief changes ONE lever; at least one brief moves a lever down or removes an element (so the test can fail); briefs differ from each other and from the channel's recent uploads.
- **Owner rules.** A variant that needs a real person's face or likeness (a "famous singer/chef"), an artist or brand name, a foreign watermark, swearing, or a reused template breaks an `owner_rule` card. It is not a brief, not a "hold until override" brief and not a conflict card; it goes to *Rejected but interesting* with the card id, and the forbidden face, word or name is never written, not even as a placeholder. A made-up persona with no resemblance to any real person is a different brief.
- **Ads.** A variant that raises sensuality (mood `sensual`, skin, suggestive text or pose) prints: "May earn limited or no ad revenue (YouTube advertiser-friendly guidelines)." - "may", never "will". Its card statement says `limited ads` and has `tags: [sensual]`. "More explicit" is answered in the asks table with this warning and the data (is the sensual tag a lever in the lane or neutral?).
- **Numbers.** Only from the files with the leaf and n. CTR, impressions and Test & Compare results are not observable for other channels: no CTR number for any variant. The lane's hit rate is a views-based proxy for CTR and is labelled so. A sample-size figure is an ASSUMPTION with its formula and inputs, never evidence. Check = the owner's own Test & Compare.
- **Doubts.** When a portrait leaf contradicts an atoms or compare file for the same field (e.g. a share of 0 against rows with the flag set), use the atoms file and list the contradiction under *Data needs*. While `independent_units` equals `hit_channels` (reuse groups unknown; `compare/intersections.md` says so), call it provisional. A collector is blocked while `$DATA_DIR/YT_STOP` exists (only the lead deletes it): say so in *Data needs*.
- Scope: thumbnail levers are niche-independent, so `any` unless the evidence is one lane (then that lane or `niche:<slug>`); never `music` for a non-music niche. A shared-asset bundle counts as ONE observation (`independent_units`).
- Channels are named by id or "channel A/B", never by handle or title.
- Prompts: image prompts name no artist, real person, brand, foreign mark or swear word.

| Excuse | Reality |
|---|---|
| "I'll build it but mark it on hold until he overrides the rule" | The held brief already contains the violation. Rejected list + one line asking to change the rule card first. |
| "A made-up number is fine if labelled 'expected'" | It will be quoted as a result. Give the direction and the test, not a figure. |
| "Two levers in one brief saves a slot" | Then a result cannot be attributed. One lever per brief. |
| "The famous face is only inspiration" | A likeness in the prompt is a likeness in the image. |

Red flags - stop and fix: a brief with two levers; a CTR figure; a name or face in a prompt; a sensual variant without the ads line;
a lens neither used nor parked; validator not exit 0.
