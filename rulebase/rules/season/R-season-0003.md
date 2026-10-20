---
id: R-season-0003
facet: season
scope: music
tags: [summer, autumn, christmas]
statement: "Autumn works equally as a wrapper on a regular channel and as a whole autumn channel (13/67 in 16 channels vs 12/63 in 4); summer and Christmas have too few window videos to compare"
lever: [season]
direction: set
value: "decide wrapper vs seasonal channel per season"
status: hypothesis
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:24"
    n: "13/67 vs 12/63"
    metric: "autumn-worded window videos: regular channels (a channel counts as seasonal when 50+ percent of its 10+ stored rows carry the tag) vs seasonal channels"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:23"
    n: "0/4 vs 0/4"
    metric: "summer: 4 tagged window videos on regular channels (2 channels), 4 on one seasonal channel; too few to read"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:25"
    n: "1/12 vs 1/34"
    metric: "Christmas: regular channels (5) vs seasonal channels (3); too few hits to read"
osborn: none
test: "atoms_meta.season by channel type once December data exists; per season tag the hit rate of wrapper videos vs seasonal-channel videos inside the same lane; n channels per group."
conflicts: []
created: 2026-10-20
---
Revised 2026-10-21 (rule base v1, re-scored on the stored atoms; replicable channels, window videos, hit = 10,000 views at 7-30 days). The 2026-10-20 card quoted the older all-niche table (summer wrapper 21/119 vs seasonal channel 4/90; autumn equal; Christmas favouring the seasonal channel). With replicable window videos only the autumn comparison has enough videos, and it is level, so the card no longer claims a direction for summer or Christmas.
