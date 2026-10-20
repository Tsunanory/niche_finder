---
id: R-title-0002
facet: title
scope: music
tags: []
statement: "A current-year number in the title does not raise the hit rate: 40/371 vs 254/1651 (-4.6 points, 39 channels); inside channels 4 gaps are positive, 2 negative, 5 equal (11 channels)"
lever: [title_has_year]
direction: increase
value: "current year in title"
status: rejected
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:31"
    n: "40/371 vs 254/1651"
    metric: "replicable window videos with title_has_year = 1 vs 0; leave-one-channel-out min -6.2 pp; 17 channels hold tagged hits; median age 18.1 vs 18.3 days"
osborn: none
test: "No further test; reopen only if a year-in-title test on the owner's own channel is wanted."
conflicts: []
created: 2026-10-20
---
Revised 2026-10-21 (rule base v1, re-scored on the stored atoms; replicable channels, window videos, hit = 10,000 views at 7-30 days). Moved from hypothesis to rejected: the older all-niche table showed a 1.32 median multiplier, but with replicable window videos the tagged group hits less, and inside channels fewer than half of the gaps are positive (rejection rule: 30+ videos from 5+ channels on each side, gap at or below +1 point, within-channel gaps positive in at most half of the channels with both sides).
