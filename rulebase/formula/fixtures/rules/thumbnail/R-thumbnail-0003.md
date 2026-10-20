---
id: R-thumbnail-0003
facet: thumbnail
scope: any
tags: []
statement: "Red-dominant thumbnails get more hits"
lever: [red_share]
direction: increase
value: ">= 0.30"
status: hypothesis
confidence: low
evidence:
  - source: "docs/2026-10-15-top-niches-v2.md:120"
    n: "29/120"
    metric: "hit (views-based proxy for CTR)"
osborn: none
test: "within-lane: hit rate red_share >= 0.30 vs < 0.30, window videos, n per group"
conflicts: []
created: 2026-10-20
---
Why it might work, caveats, what would reject it.
