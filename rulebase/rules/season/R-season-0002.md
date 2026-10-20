---
id: R-season-0002
facet: season
scope: music
tags: [christmas]
statement: "Christmas-word videos published before the demand window (every stored one is August-October) hit 2/46 vs 292/1976 (-10.4 points, 8 channels), but only one channel has both kinds of title"
lever: [season]
direction: decrease
value: "Christmas title before its demand window"
status: hypothesis
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:18"
    n: "2/46 vs 292/1976"
    metric: "replicable window videos with the Christmas tag vs without, claimed direction: tagged hit less; leave-one-channel-out min -6.4 pp in that direction; 2 channels hold the 2 hits; within-channel check not possible (1 channel with both sides)"
  - source: "docs/2026-10-15-top-niches-v2-details.md:192"
    n: "10"
    metric: "older all-niche table (settled videos, same-channel same-age neighbours): median ratio 0.21, 9 channels; immature - the Christmas season had not started (doc line 371)"
osborn: none
test: "Re-run after December data exists: Christmas-word videos by publish week vs same-channel neighbours; atoms_meta.season; n per week."
conflicts: []
created: 2026-10-20
---
Revised 2026-10-21 (rule base v1, re-scored on the stored atoms; replicable channels, window videos, hit = 10,000 views at 7-30 days). Counts replaced by the replicable window counts; the direction is the same as in the older table. Early publishing is not the same as a weak season, and the tagged videos sit on seasonal channels, so there is no within-channel contrast yet. Rejected or reversed if a December snapshot shows early uploads matching their neighbours.
