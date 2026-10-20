# The real files differ from tidy examples - read before step 1

Found by running the sibling skill on the project's real data folder (as of 2026-10-15).

- **Which files exist.** Often only `atoms_meta.csv` (32 columns), `portraits.csv`, `portraits_lane.json`, `compare/`. `atoms_thumb.csv`
  appears only after the thumbnail collector has run (it is blocked while `$DATA_DIR/YT_STOP` exists; only the lead deletes it). A
  missing file is "no baseline" for its levers. `thumb_url` in `atoms_meta.csv` is the collector's input, not a measurement.
- **Lane rows.** In `atoms_meta.csv` a lane is `lane == <lane>`; `canonical_niche` is an older taxonomy.
- **Portrait thumbnail leaves** are only `red_share_median`, `palette_top`, `text_share`, `layout_top`, `reuse_inside`,
  `reuse_cross_group`; all other levers come from `atoms_thumb.csv`. Lane leaves are channel aggregates (medians / modes): a
  pointer, not a video-level count. `n` keys are flat dotted strings: `n.facets_hit["thumbnail.red_share_median"]` =
  `{videos, channels}`; all `{0, 0}` with `null` leaves means the atoms were not built.
- **`top_thumbnails.txt`** may not exist: derive it (the lane's hit window videos by views, at most 3 per channel, up to 10).
- **Collinear levers.** The collector's warm-hue range contains its red range, so `red_share` and `warm_share` move together by
  construction; a variant must separate them.
- **`independent_units`** is a column of `compare/intersections.csv` and equals `hit_channels` while reuse groups are unknown
  (provisional). Combos can carry a `lane=<lane>` axis; rows with an empty `lane` column are cross-lane context.
- **Names.** Refer to channels by id or "channel A/B", never by handle or title.
