---
id: R-thumbnail-0001
facet: thumbnail
scope: any
tags: []
statement: "Red-dominant thumbnails raise the click-through rate"
lever: [red_share, warm_share]
direction: increase
value: "top quartile of red_share vs rest"
status: hypothesis
confidence: low
evidence:
  - source: "00-prompt.md:30"
    n: "owner statement"
    metric: "owner hypothesis, no data; CTR is not observable for other channels, so the test uses hit (views-based proxy for CTR)"
osborn: none
test: "Within lane, window videos: hit rate for red_share in the lane's top quartile vs the rest (n per group, replicable only, shared covers counted once); also warm_share as a control. Label the result 'proxy for CTR'."
conflicts: []
created: 2026-10-20
---
Red draws the eye on a feed, but a lane whose genre is cool-toned may lose to contrast instead. Rejected if the hit rate is equal across red_share quartiles inside two or more lanes.
