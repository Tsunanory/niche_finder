---
id: R-length-0001
facet: length
scope: music
tags: []
statement: "Long music videos only: 20 minutes and up; Shorts are never counted"
lever: [none]
direction: set
value: ">= 20 min"
status: owner_rule
confidence: low
evidence:
  - source: "R23"
    n: "owner statement"
    metric: "owner: video length threshold 20 minutes, no upper limit"
  - source: "R22"
    n: "owner statement"
    metric: "owner: Shorts are strictly never counted"
  - source: "memory:content-factory-2026-10-12"
    n: "owner statement"
    metric: "owner 2026-10-12: content is long music videos only"
osborn: none
test: "Filter check: eligible = category 10 and duration_s >= 1200 in every analysis; no Short in any denominator."
conflicts: []
created: 2026-10-20
---
Shorts-as-trailers are a different question the owner has not opened. The rule is the owner's for music channels (category 10); a non-music niche needs his written word before it inherits the 20-minute floor (found by a with-skill run on a cooking fixture whose videos start at 16 minutes).
