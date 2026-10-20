---
id: R-season-0001
facet: season
scope: music
tags: [autumn]
statement: "An autumn word in the title goes with a higher hit rate: 25/130 vs 269/1892 (+5.0 points, 20 channels), but inside channels the gap is positive in only 3 of 8 and negative in none (5 equal)"
lever: [season]
direction: increase
value: "autumn word in title"
status: hypothesis
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:16"
    n: "25/130 vs 269/1892"
    metric: "replicable window videos with the autumn tag vs without; leave-one-channel-out min +2.7 pp; 11 channels hold tagged hits; median age 15.7 vs 18.6 days"
  - source: "rulebase/rules/evidence/cozy_indie_folk-recount.txt:22-38"
    n: "6/34 vs 6/16"
    metric: "cozy indie folk: autumn-worded titles hit less than the rest of the lane, and only one channel has hits among them"
osborn: adapt
test: "Within channels with 3+ videos on both sides: hit rate and views per day for autumn-worded vs other titles on same-age pairs; the snapshot covers July-mid-October only, so the demand curve itself is unobserved."
conflicts: []
created: 2026-10-20
---
Revised 2026-10-21 (rule base v1, re-scored on the stored atoms; replicable channels, window videos, hit = 10,000 views at 7-30 days). Numbers replaced by the replicable window counts (the 2026-10-20 version used an older all-niche multiplier table). The pooled gap is +5.0 points and survives leaving out any one channel, but the within-channel check (3 of 8 positive) does not reach the support rule, and the snapshot sits on the autumn peak (99.4 percent of uploads are July-October). Folded in: the cozy indie folk autumn card (a lower rate in that lane).
