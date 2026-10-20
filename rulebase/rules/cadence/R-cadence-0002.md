---
id: R-cadence-0002
facet: cadence
scope: music
tags: []
statement: "The premiere proxy (live metadata) marks the channel, not the video: pooled it goes with +6.1 points (55/278 vs 239/1744), but that rests on night jazz (25/57 vs 2/25); outside it the split is level (30/221 vs 237/1719)"
lever: [premiere]
direction: set
value: "report every share with and without the premiere proxy; not shown to be a lever"
status: hypothesis
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:60"
    n: "55/278 vs 239/1744"
    metric: "all replicable lanes: window videos with the live-metadata premiere proxy vs without; 19 of 121 channels have any proxy video; gap +6.1 pp, leave-one-channel-out min +2.2 pp; only 4 channels have 3+ window videos on both sides (+1 -0, 3 equal): rule-based verdict hypothesis"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:66"
    n: "30/221 vs 237/1719"
    metric: "the same split outside night jazz: 13.6 percent vs 13.8 percent"
  - source: "rulebase/rules/evidence/night_cozy_instrumental_jazz-recount.txt:4-5"
    n: "25/57 vs 2/25"
    metric: "night jazz, replicable channels: proxy videos vs the rest of the lane; the proxy belongs to three channels (hit counts 14 of 20, 11 of 23, 0 of 14 in lines 10-13) and the premiere-free videos are almost all one channel; all-channel pair for reference, not replicable: 25/57 vs 2/46 (line 6)"
  - source: "rulebase/rules/evidence/quiet_instrumental_reading-recount.txt:20-29"
    n: "9/46 vs 28/107"
    metric: "quiet reading: 45 of the 46 proxy window videos belong to one channel (9 hits among them), so the lane gap is a channel difference"
  - source: "rulebase/rules/evidence/bedroom_dark_rnb-analysis.txt:14-16"
    n: "0/10"
    metric: "bedroom R&B: all 10 proxy window videos belong to the one zero-hit channel (0 of 10 vs 0 of 12 for that channel's other window videos)"
  - source: "rulebase/rules/evidence/cozy_indie_folk-recount.txt:7"
    n: "0/142"
    metric: "cozy indie folk: no stored video of the lane carries the proxy (0 of 142 rows)"
osborn: none
test: "atoms_meta.premiere: hit rate with and without the proxy inside channels that have 3+ window videos on both sides, per lane and pooled; own channel: alternate a premiere and a normal upload of the same format on the same weekday, views at the same age per arm."
conflicts: []
created: 2026-10-20
---
Revised 2026-10-21 (rule base v1, re-scored on the stored atoms; replicable channels, window videos, hit = 10,000 views at 7-30 days). Replaces the 2026-10-20 text that read the night-jazz gap as 'the hit signal rides on premieres'. Folded in: the premiere cards of the bedroom (exclude), indie folk (include), night jazz (newer run) and quiet reading real-data runs. The proxy is live metadata, not a measured premiere, and the lead lane's gap sits in three channels; the status stays hypothesis because only 4 channels have a within-channel contrast. A within-channel contrast on the owner's own channel would settle it; a pooled gap near zero outside jazz and no gap in three of the four lanes with data argue against a lever.
