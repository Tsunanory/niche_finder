# The real files differ from tidy examples - read before step 1

Found by running this skill on the project's real data folder (as of 2026-10-15). Check each point against the files in
front of you; the folder changes as collectors finish.

- **Definitions for a recount script** (contract section 3): replicable = `target == "target"` and `content_origin == "ai_original"` (columns of `atoms_meta.csv`); eligible = category 10 and `duration_s >= 1200`; window = eligible and age 7-30 days; hit = window and views >= 10,000. Check your script against the corpus totals before using it: window 4,066 / hits 633; replicable window 2,022 / hits 294. A working example is `rulebase/rules/evidence/recount-2026-10-20.py` (reads the uploads file; with `atoms_meta.csv` use the same rules on its columns). Cite your output as `<output file>:<lines>`; at promotion the lead copies it next to the cards (`rulebase/rules/evidence/`) and fixes the cites.
- **Which files exist.** Often only `atoms_meta.csv` (32 columns), `portraits.csv`, `portraits_lane.json`, `portraits/`,
  `compare/`. No `atoms_thumb`, `atoms_watch`, `atoms_frames`, `atoms_audio`, `atoms_autoframes`: a missing file is "no"
  in the data-needs table. `pilot_pairs.csv`, `capture_sample.csv`, `watch_sample.csv` are sample plans, not atoms.
  `compare/lanes-*.md` may be a single file (`lanes-rnb.md`) or absent: the Adapt lens then uses `compare/facet-cross-<lane>.md` and the portraits of sibling lanes. Also useful: `compare/intersections.md` (its header says what is provisional), `compare/facet-cross-<lane>.md` (splits such as
  premiere and chapters), `compare/lane-<lane>-channel.md`, `compare/lane-<lane>-hit.md`.
- **Lane rows.** In `atoms_meta.csv` a lane is `lane == <lane>`; `canonical_niche` is an older taxonomy and gives different rows.
- **Lane leaves are channel aggregates.** A lane portrait leaf is a median / mode / mean over the lane's channels, so a share can be
  a share of channels (e.g. `visual.persona_label`), a value such as `0.8667` is not `k/N` of the hit videos, and `n` can differ from the
  compare files (`uploads_per_week`, `tracks_per_video` from two channels). Treat a lane leaf as a pointer, not as a video-level
  count; when it contradicts an atoms or compare file, use the file closer to the raw videos and list the contradiction in
  Table 1 block A. A leaf of `0` or `0.0` next to rows that carry the flag is a doubt, not a measurement.
- **Lane leaves include 1-video channels.** A lane mean / median is taken over channels whatever their size: a share of 0.2 can be one channel with a single window video, a duration median can include a 21.6-minute one-video channel, `premiere_share` 0.9783 is a median of channel shares. When such a leaf matters, recount without channels under 5 window videos (or state the channel count and their videos).
- **`n` keys** are flat dotted strings: `n.facets["sound.tracks_per_video"]` = `{videos, channels}` in a lane object.
- **`independent_units`** is not in `portraits_lane.json`; it is a column of `compare/intersections.csv` and equals `hit_channels`
  while reuse groups are unknown ("provisional" in `intersections.md`). Use a bundle card (`R-positioning-0002`-style) for the real
  independence of a lane, and call the csv value provisional.
- **`intersections.csv`.** `combo` may contain a `lane=<lane>` axis next to `season`/`function`/`mood`; rows with an empty `lane`
  column are cross-lane: context, never support for this lane. `baseline` and `best_single_rate` can both equal the lane rate on
  lane rows, so `lift_over_best_single` is then a lift over the lane, not over the best single tag. `label` is `;`-joined.
- **`lane-<lane>-hit.md`** compares hit videos with non-hit videos of the channels that HAVE a hit only; channels with no hit are
  missing from the non-hit side. Read the n it prints.
- **Raw text in leaves.** `title.templates` can hold a real title (seen twice) instead of a template, and `handle` columns hold names: do not copy them; note "leaf holds raw text" in Table 1 block A. Mood and function tags are title wording, not audience research.
- **Lane quirks seen.** One zero-hit channel can drive the whole lane contrast (and is missing from the hit report's non-hit side); `eligible` can be 0 on many rows of one channel (check the 1200-second floor first, then flag what is left); premiere rows can all sit in one channel while the lane leaf says 0.0; a hitting channel's hour, length and title length can be constants; some lane leaves are the median of channel shares or the mean over hit channels only (e.g. `premiere_share`, `axes.function`). Before trusting an `amplifies` row, leave one channel out (lens 9).
- **Label traps.** `rain_cozy` fires on the word "cozy", not on rain; check what a tag really matched before reading it as audience. A shared-asset bundle can hide in the data: with no `atoms_thumb.csv`, count rows that share one masked `title_template` across channels. A hit channel that publishes daily is outside the owner cap (about 2 long uploads a week): say so in the filter section and in the card caveat; it does not lower Evidence. If a compare file is older than `atoms_meta.csv`, redo its numbers from your recount.
- **Templates** that differ only by spacing (`vol.#` / `vol. #`) are one template: sum them.
- **Names.** `portraits.csv` (`handle`) and some reports carry artist-like handles. Refer to channels by id or "channel A/B",
  never by handle or title (the no-artist-name rule covers them).
- **Collectors blocked.** If `$DATA_DIR/YT_STOP` exists every YouTube collector is blocked (only the lead deletes it): blocker
  `YT_STOP` in the data-needs table.
