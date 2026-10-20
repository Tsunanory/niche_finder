---
id: R-length-0002
facet: length
scope: music
tags: []
statement: "Video length is not separated from the channel: 30-60 minute window videos hit 6.0 % (19/316) against 16.1 % elsewhere and 90-120 minutes 24.0 % (55/229) against 13.3 %, but inside channels the sign is mixed (+2 -2 of 14 channels; +4 -5 of 16)"
lever: [duration_s]
direction: set
value: "test 60-90 and 90-120 minutes against 30-60 minutes inside one channel"
status: hypothesis
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:12"
    n: "19/316 vs 275/1706"
    metric: "30-60 min vs other bands, 41 channels in the short group; leave-one-channel-out min gap 9.4 pp; within-channel (3+ videos each side) 14 channels: +2 -2, 10 equal"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:13"
    n: "55/229 vs 239/1793"
    metric: "90-120 min vs other bands, 30 channels, only 9 with a hit; leave-one-channel-out min +5.9 pp; within-channel 16 channels: +4 -5, 7 equal"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:11"
    n: "145/878 vs 149/1144"
    metric: "60-90 min vs other bands: +3.5 pp, 74 channels; within-channel 23 channels: +6 -6, 11 equal"
  - source: "rulebase/rules/evidence/quiet_instrumental_reading-recount.txt:121-136"
    n: "24/73 vs 13/80"
    metric: "quiet reading, 60-90 min vs other bands; 21 of the 24 hits are two channels that publish only in that band"
  - source: "rulebase/rules/evidence/bedroom_dark_rnb-analysis.txt:29-44"
    n: "0/25 vs 32/57"
    metric: "bedroom R&B, under 60 min vs 60 min and up; 22 of the 25 short videos belong to one zero-hit channel; 120 min and up is 6/14, 13 of the 14 from one channel"
  - source: "rulebase/rules/evidence/cozy_indie_folk-recount.txt:39-50"
    n: "12/23 vs 0/27"
    metric: "indie folk, 90 min or less vs over 120 min; the split follows the channel and the upload age, two channels hold all 12 hits"
osborn: modify
test: "Per channel with 2+ length bands: hit rate and views per day by band (30-60, 60-90, 90-120, 120+) on same-age pairs, n per band, shared covers counted once; own channel: two uploads of the same format at about 60 and about 90 minutes, views at the same age."
conflicts: [R-length-0003]
created: 2026-10-20
---
Revised 2026-10-21 (rule base v1, re-scored on the stored atoms; replicable channels, window videos, hit = 10,000 views at 7-30 days). Replaces the 2026-10-20 text (pooled 20-30 minute share of the older all-niche table vs a within-channel ratio): with window videos the 20-30 minute band is level (see R-length-0003), and the visible gaps are 30-60 minutes (low) and 90-120 minutes (high). Both weaken inside channels (about half of the channels with both sides point each way), and each lane example rests on one or two channels. Folded in: the length cards of the bedroom (under 60 / 120+ minutes), quiet reading (60-90), indie folk and night jazz real-data runs.
