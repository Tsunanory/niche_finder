---
id: R-season-0003
facet: season
scope: music
tags: [summer, autumn, christmas]
statement: "Season words as a wrapper on a regular channel vs a whole seasonal channel: summer favours the wrapper, autumn is equal, Christmas favours the seasonal channel"
lever: [season]
direction: set
value: "decide wrapper vs seasonal channel per season"
status: hypothesis
confidence: low
evidence:
  - source: "docs/2026-10-15-top-niches-v2-details.md:242"
    n: "21/119"
    metric: "summer wrapper on a regular channel: hits (10k+)/videos"
  - source: "docs/2026-10-15-top-niches-v2-details.md:243"
    n: "4/90"
    metric: "summer seasonal channel: hits/videos"
  - source: "docs/2026-10-15-top-niches-v2-details.md:244"
    n: "24/125"
    metric: "autumn wrapper on a regular channel"
  - source: "docs/2026-10-15-top-niches-v2-details.md:245"
    n: "25/132"
    metric: "autumn seasonal channel"
  - source: "docs/2026-10-15-top-niches-v2-details.md:248"
    n: "23/288"
    metric: "Christmas seasonal channel"
  - source: "docs/2026-10-15-top-niches-v2-details.md:249"
    n: "2/55"
    metric: "Christmas wrapper on a regular channel"
osborn: none
test: "Per season tag with atoms_meta.season: hit rate for videos on channels where that season share is high vs low, same lane; n channels per group."
conflicts: []
created: 2026-10-20
---
Counts are pooled across niches and channels, so channel quality is mixed in. Rejected if a within-lane split shows no consistent direction.
