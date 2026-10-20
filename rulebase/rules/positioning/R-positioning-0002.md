---
id: R-positioning-0002
facet: positioning
scope: bedroom_dark_rnb
tags: []
statement: "Bedroom R&B: four of six channels carry 31 of the 32 hits but share cover files and title templates, so count them as one observation"
lever: [none]
direction: set
value: "independent_units = 1"
status: hypothesis
confidence: low
evidence:
  - source: "docs/2026-10-15-astra-v2-review.md:23"
    n: "4/6"
    metric: "channels with >= 3 window hits whose cover files are the same (ids checked by eye in the review); shared cover and title templates"
  - source: "rulebase/rules/evidence/recount-2026-10-20.txt:5-9"
    n: "31/32"
    metric: "hits of the lane that come from those four channels (13+9+6+3), lane bedroom_dark_rnb, 32/82 window hits overall; own recount by channel_id via classification-272.csv with the contract section 3 rule, as-of 2026-10-15 (script and output committed next to the cards, channels as letters)"
osborn: none
test: "atoms_thumb.reuse_group and reuse_prev_dist across the four channels; compute independent_units in compare/intersections.csv; keep the lane's hit rate beside its independent-unit count."
conflicts: []
created: 2026-10-20
---
Shared covers show copying or one author, not proof of one owner. Success of the bundle may still be real demand; it just is not four independent confirmations. Rejected if perceptual hashing shows the covers are distinct.
