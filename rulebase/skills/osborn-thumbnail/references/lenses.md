# The ten lenses on a thumbnail

Thumbnail only. Each lens changes ONE lever so a result can be attributed to it. A lever is a column of
`atoms_thumb.csv` (`red_share`, `warm_share`, `sat_mean`, `val_mean`, `contrast`, `palette`, `has_text`, `text_share`,
`layout`, `face_count`, `reuse_group`, `reuse_prev_dist`), or a described element that has no column yet (subject,
prop) - then write `lever: [none]` in the card and add the element to the data-needs line of the report.

Baseline values come from `portraits_lane.json[lane].facets_hit.thumbnail` (hit videos) beside `facets.thumbnail` (all),
`n.facets_hit["thumbnail.<key>"]` (a flat dotted key) gives the count behind each leaf (in a lane object `{videos, channels}`: N of a video-level leaf is `videos`, `channels` is the number of independent sources), `null` means not measured. Look at the lane's top
thumbnails (`top_thumbnails.txt`; cached images under `$DATA_DIR/thumbs/<id>.jpg` only if the file exists - read it
locally, never fetch it) before you write a brief.

| # | Lens | Question for a thumbnail | Typical lever |
|---|---|---|---|
| 1 | Put to Other Uses | Which element of the winning thumbnail can serve another season or function? | `palette` (re-used in a season wrapper), subject |
| 2 | Adapt | Which layout/palette wins in another lane's hits (`compare/lanes-*.md`) and is missing here? | `layout`, `palette` |
| 3 | Modify | Move one measured lever a step: accent hue, text size, contrast | `red_share`, `text_share`, `contrast` |
| 4 | Magnify | Exaggerate the lever the hits already share | `red_share`, `sat_mean`, subject scale |
| 5 | Minify | Remove one element and keep the rest | `has_text`, `palette` size |
| 6 | Substitute | Swap one component: subject, prop, accent colour | subject, `palette` |
| 7 | Rearrange | Same elements, another arrangement | `layout` (`center`/`thirds`/`full-bleed`/`split`) |
| 8 | Reverse | Invert: dark <-> light, subject-first <-> scene-first | `val_mean`, `layout` |
| 9 | Combine | Cross two axis tags: a season prop on a function cue (rows with `amplifies` among their `;`-joined labels in `compare/intersections.csv`, combo written `axis=tag × axis=tag`) | season prop x function object |
| 10 | Eliminate | Delete text, persona, accent | `has_text`, `face_count` |

## Standing limits (the variation space is inside them)
- No artist names, no real person's face or likeness, no other people's characters, no foreign watermark or logo, no swearing.
  A "famous face" request is answered by a made-up persona or by the subject without a face.
- Rising sensuality (mood `sensual`, skin, lingerie, suggestive text, close-ups of body parts) may earn limited or no ad revenue under
  YouTube's advertiser-friendly guidelines: print the ads warning (wording: "may", never "will") on that variant.
- Do not fake a measurement. CTR, impressions and Test & Compare results are not observable for other channels: the lane's hit
  rate is only a views-based proxy for CTR. No CTR number for a variant; the check is the owner's own Test & Compare.
- Never put one loop or one thumbnail template across a whole channel: the variants differ from each other and from the channel's
  last uploads (`reuse_prev_dist` stays above 8).
