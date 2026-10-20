---
id: R-description-0003
facet: description
scope: music
tags: []
statement: "A tracklist with timestamps in the description does not raise the hit rate: 68/490 vs 226/1532 (-0.9 points, 42 channels); lanes disagree and inside channels 3 gaps are positive, 3 negative (8 channels)"
lever: [has_chapters, track_count]
direction: include
value: "timestamped tracklist in the description"
status: rejected
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:44"
    n: "68/490 vs 226/1532"
    metric: "replicable window videos with a tracklist (has_chapters = 1) vs without; leave-one-channel-out min -2.4 pp; within-channel (3+ each side) 8 channels: +3 -3, 2 equal; 17 channels hold tagged hits"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:51"
    n: "14/25 vs 13/57"
    metric: "night jazz: tracklist videos hit more (56.0 percent vs 22.8 percent)"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:52"
    n: "6/65 vs 31/88"
    metric: "quiet reading: the other direction (9.2 percent vs 35.2 percent), one channel with both sides"
  - source: "rulebase/rules/evidence/bedroom_dark_rnb-analysis.txt:95-99"
    n: "3/4 vs 29/78"
    metric: "bedroom R&B: 4 tracklist window videos from two channels, contrasts inside each point opposite ways"
osborn: adapt
test: "No further stored test; own channel: the same format with tracklist timestamps on vs off on alternate uploads, six or more per arm."
conflicts: []
created: 2026-10-21
---
Rejected on the stored counts (rejection rule: 30+ videos from 5+ channels on each side, gap at or below +1 point, within-channel gaps positive in at most half of the channels). A tracklist gives viewers chapters and searchable titles, so it may still matter for retention, which no stored atom measures. Folded in: the tracklist cards of the bedroom (include) and quiet reading (exclude) runs.
