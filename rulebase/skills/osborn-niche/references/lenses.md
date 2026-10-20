# The ten lenses for channel rules

One question per lens, then 3-6 niche questions (pick 3-6 from the bullets of a lens; a lever that several lenses name is answered once and cross-referenced, e.g. `see Q10.2`). A question no atom can ever answer is marked `unmeasurable` and gets no data-needs row. Every niche question is answered against the atoms:
`A: <answer> [source, n]` or `UNKNOWN: needs <atom>` (that row goes to the data-needs table). Never fill a gap with a
number. Lane leaves are channel aggregates (medians / modes / means over channels), never plain video shares: see `real-data.md`. Leaf paths below are the portrait shape of the contract: `facets.<block>.<key>` (all videos of the lane) and
`facets_hit.<block>.<key>` (hit videos only); `n.facets["<block>.<key>"]` (a flat dotted key) holds the count behind each leaf (in a lane object it is `{videos, channels}`: N of a video-level leaf is `videos`, `channels` is the number of independent sources; in a channel portrait a plain integer); `null` = not
measured. A lane portrait, `compare/intersections.csv` and `compare/lane-<lane>-hit.md` are the inputs.

Read first: the owner_rule cards in `$RULEBASE_ROOT/rulebase/rules/INDEX.md`. A lens answer that breaks one is not a card; it goes to
"Rejected but interesting" with the rule it breaks.

Question tags: **(music)** needs a sound atom - for a non-music niche, rewrite it to voice or ambience (see `data-needs.md`).

## 1. Put to Other Uses - "Same ingredients, another job"
- Which function tag (`axes.function`) has the lane's hit videos but a thin share - could the same tracks serve it?
- Which hit-video atom (palette, layout, title template) would work as a seasonal wrapper in this lane?
- Which rule from this lane would hold in a different niche family (voice/ASMR/narration, visual-only)? Mark it scope `any` only if an atom of that family exists in the data; when none does (e.g. the other-niche lane has 0 channels), `UNKNOWN` is the right answer and no card is written.
- What do viewers do while the video runs (`axes.function` top tags)? Which neighbouring activity has no channel yet?

## 2. Adapt - "A proven pattern from elsewhere"
- Which atom differs most between this lane's hit portrait and the best other lane's (`compare/lanes-*.md`; when no such file exists, use `compare/facet-cross-<lane>.md` and the portraits of sibling lanes)?
- Does another lane use chapters/tracklists (`tracks_per_video`, `track_count`) while this one does not?
- Does another lane lean on premieres (`engagement.premiere_share`) - and is this lane's hit rate the same without them?
- Which title template (`title.templates`) wins elsewhere, and is it a wrapper or a whole-channel identity? (Templates that differ only by spacing are one template.)

## 3. Modify - "Change exactly one dimension of the typical hit video"
Pick one lever at a time and state the direction, never a magnitude you did not measure:
- loop length (`visual.loop_s_median`) **(visual)**, BPM band (`sound.bpm_range`) **(music)**, accent hue (`thumbnail.red_share_median`),
  title length (`title.len_median`), duration (`length.duration_median_min`), upload hour (`cadence.hour_mode_utc`). Loop and BPM are asked here only; lens 6 swaps whole components.
- Compare `facets_hit` with `facets` for the lever: a gap means the hits differ on it, a flat leaf means no signal.

## 4. Magnify - "More, bigger, louder"
- A bigger accent (`thumbnail.red_share_median`, `text_share`), more tracks (`sound.tracks_per_video`), longer duration,
  more motion (`visual.animated_share`, `cuts_per_min`).
- More uploads is NOT available: the owner caps cadence (about 2 long uploads a week, and Suno download caps).

## 5. Minify - "Smaller, plainer, cheaper"
- No on-screen text (`thumbnail.text_share`), one still image (`visual.static_share`, `static_proxy_share`), fewer tracks, shorter videos.
- Which minified version is cheapest to produce AND already common among hit videos?

## 6. Substitute - "Swap one component"
The lens the atoms were built for. Ask each pair, answer from the leaves:
- vocal <-> instrumental (`sound.vocal_label`, `vocal_share`) **(music)**; animated <-> static (`visual.static_share`, `animated_share`,
  and the proxy `static_proxy_share` - never merged); persona/mascot <-> none (`visual.persona_label`);
  palette / red (`thumbnail.palette_top`, `red_share_median`); title template; season x function x mood wrap.
- For each pair: which side do the hit videos favour, with what n, and is the gap inside one lane or pooled?

## 7. Rearrange - "Change the order and the timing"
- Strong track first (`atoms_watch.track_at_60s`, `track_at_peak1`, `peak_track_is_first`) when present.
- Publish before the demand window (season tags), upload weekday/hour (`cadence`), thumbnail layout (`thumbnail.layout_top`).
- Premiere vs normal upload (`premiere`): report both shares.

## 8. Reverse - "Do what the lane never does"
- The opposite mood or function (e.g. `playful_slow` in a dark lane; `study` in a `sleep` lane), the opposite thumbnail
  emphasis (dark <-> light), an intro-less start (`engagement.heat_intro_drop_median`).
- Keep only reversals the owner rules allow.

## 9. Combine - "Cross the axes" (the Дудь principle: each element brings its own audience into one point)
- Read `compare/intersections.csv`. A combo is written `axis=tag × axis=tag` (axes `season`, `function`, `mood`); the
  `label` column can hold several labels joined by `;`. A row counts as amplifying when `amplifies` is among its labels. It
  becomes a candidate card with `tags` = the tags after each `=`, `osborn: combine`, evidence n = `hits/n_videos`, and the
  row's `hit_channels`, `independent_units` and the other labels (`one_channel`, `two_channel` = few independent sources)
  written into the metric text.
- A row without `amplifies`, or with `independent_units` < 2, is context, not support: state it in the card body.
- **Leave one channel out before trusting a gap** (an `amplifies` row, and any premiere, chapters, duration or tag gap used as support). Drop the channel with the most hits (and, separately, the weakest). The gap survives if it is still positive against the lane without that channel, the untagged side is not mostly one channel, and the within-channel arms agree. `intersections.csv` has no channel split: do this with your own recount. A row that fails is channel mix: context only, no card.
- Combos with no row, or with too few videos, go to the data-needs table.

## 10. Eliminate - "Delete it and it gets better"
- Pick 3-6 of: on-screen text, persona, intro, accent colour, long title, tracklist.
- Never eliminated: AI disclosure, human Suno Download, manual upload, rules in the owner_rule cards.

## From questions to cards
Each answered question with a testable direction becomes one candidate card (`status: hypothesis`, `confidence: low`,
`osborn: <lens>`, a `test`). Several lenses pointing at the same lever become ONE fused concept (list the lenses in its
body). A fused card carries the lens of its strongest contributing lens (the others are listed in its body); a bundle or concentration card, which answers no lens, carries `osborn: none`. Duplicates of an existing card are not written; link them with `conflicts` or skip.
