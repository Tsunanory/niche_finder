---
id: R-visual-0003
facet: visual
scope: any
tags: []
statement: "Never one loop across a whole channel: every video gets its own scene, palette and world"
lever: [none]
direction: exclude
value: "new scene per video"
status: owner_rule
confidence: low
evidence:
  - source: "01-master-plan.md:81"
    n: "owner statement"
    metric: "red line in the master plan Global Constraint 11 (no direct owner message found; owner confirms in W2)"
  - source: "docs/2026-10-12-content-factory-research.md:335"
    n: "research statement"
    metric: "practice: a new picture, palette and world for each video; the repeated-content risk is the template, not the format"
osborn: none
test: "Per channel: phash distance between consecutive uploads' main visuals must not be <= 8 (atoms_thumb.reuse_prev_dist) and the loop source files differ."
conflicts: []
created: 2026-10-20
---
YouTube's repetitive-content rule targets templates and near-copies between videos (research :330). The same loop on every upload is the clearest violation.
