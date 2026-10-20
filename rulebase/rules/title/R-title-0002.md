---
id: R-title-0002
facet: title
scope: music
tags: []
statement: "A current-year number in the title goes with more views than the same channel's same-age videos"
lever: [title_has_year]
direction: increase
value: "current year in title"
status: hypothesis
confidence: low
evidence:
  - source: "docs/2026-10-15-top-niches-v2-details.md:200"
    n: "474"
    metric: "videos; median ratio 1.32; 59 percent beat neighbours; 62 channels (year_2026 cue); settled 14+ days; same-channel same-age pairs"
osborn: none
test: "Per lane, window videos: hit rate and vpd for title_has_year == 1 vs 0 within channel; n channels."
conflicts: []
created: 2026-10-20
---
A year can signal freshness, but it also dates the video. Rejected if the within-channel gap vanishes in the window.
