---
id: R-cadence-0004
facet: cadence
scope: music
tags: []
statement: "Upload hour is a channel habit (the median channel posts 78 % of its videos in one UTC hour); a video at its channel's usual hour hits 16.0 % vs 9.6 % elsewhere, but inside channels the sign is mixed (+10 -8 of 33)"
lever: [published]
direction: set
value: "treat the upload hour as part of the channel; test one hour at a time on the owner's channel"
status: hypothesis
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:117"
    n: "244/1527 vs 46/477"
    metric: "replicable window videos published at their channel's modal UTC hour vs another hour; pooled gap +6.3 pp, leave-one-channel-out min +5.5 pp, 109 channels in the first group; within-channel (3+ each side) 33 channels: +10 -8, 15 equal"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:116"
    n: "117"
    metric: "replicable channels with 10+ stored rows and a 14+ day span: median share of rows at the modal UTC hour 0.78, at the modal weekday 0.17"
  - source: "rulebase/rules/evidence/bedroom_dark_rnb-analysis.txt:17-28"
    n: "21/36 vs 11/46"
    metric: "bedroom R&B: window videos at 16 UTC vs other hours; 35 of the 36 belong to two channels that post at 16 UTC on almost every upload"
  - source: "rulebase/rules/evidence/cozy_indie_folk-recount.txt:81-90"
    n: "4/7 vs 2/16"
    metric: "indie folk, one channel: window videos on Wednesday or Sunday vs other days (the strongest channel posts only on those days); found after looking at 7 weekday cells, post hoc"
osborn: rearrange
test: "Own channel: matched uploads (same length, cover style, wording) alternated between two hours or weekdays, n per group, same-age comparison; convert to US times first (US first, R-positioning-0001)."
conflicts: []
created: 2026-10-21
---
Why it might work: the hit-rich channels post at one slot, which may be when the target audience browses. Caveat: the hour barely varies inside a channel (78 percent at the modal hour), so the pooled gap is a gap between channels, and the zero-hit bedroom channel also differs in length, premiere use and wording. Folded in: the hour card of the bedroom run and the weekday card of the indie folk run.
