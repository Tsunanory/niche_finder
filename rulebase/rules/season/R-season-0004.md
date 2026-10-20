---
id: R-season-0004
facet: season
scope: bedroom_dark_rnb
tags: [valentines, winter]
statement: "Bedroom R&B has no seasonal-title data, so a couples-season wrapper (Valentine's, winter night) is untested"
lever: [season]
direction: include
value: "couples-season wrapper (Oct-Feb)"
status: hypothesis
confidence: low
evidence:
  - source: "docs/2026-10-16-response-to-astra-top10.md:38"
    n: "0/82"
    metric: "window videos in the lane with a seasonal title: 0 of 82 (doc); the doc names couples season October-March as the natural season"
  - source: "analysis_inputs/rulebase/osborn/recount-2026-10-20.txt:3"
    n: "0/82"
    metric: "same count reproduced with a rough season-word regex on titles; not a substitute for atoms_meta.season"
osborn: none
test: "atoms_meta.season in the lane after S1 runs; then test a Valentine's wrapper as one own upload with the same-age comparison."
conflicts: []
created: 2026-10-20
---
The natural wrapper is the analyst's judgement (details table :326), not data. Christmas with sleigh bells is the doc's example of an absurd wrapper for this lane.
