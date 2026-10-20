---
id: R-title-0003
facet: title
scope: music
tags: []
statement: "An hours count in the title goes with a lower hit rate: 9/105 vs 285/1917 (-6.3 points, 13 channels), but inside channels the gap points the other way (tagged hit more in 3 of 8 channels, less in 1)"
lever: [title_template]
direction: decrease
value: "hours count in title"
status: hypothesis
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:32"
    n: "9/105 vs 285/1917"
    metric: "replicable window videos whose title_template carries an hours count vs the rest; claimed direction: tagged hit less; leave-one-channel-out min -4.7 pp in that direction; within-channel (3+ each side) 8 channels: supports the claim in 1, contradicts it in 3, 4 equal; the cue is derived from title_template, there is no hours column"
osborn: none
test: "Per lane: hit rate for hours-in-title vs not, inside channels, with duration_s held in the same band."
conflicts: []
created: 2026-10-20
---
Revised 2026-10-21 (rule base v1, re-scored on the stored atoms; replicable channels, window videos, hit = 10,000 views at 7-30 days). Counts replaced by the replicable window counts. The hours count often rides on a very long video, so it may stand in for length (see R-length-0002); the within-channel contrast does not support the pooled gap, so the status stays hypothesis.
