---
id: R-sound-0006
facet: sound
scope: music
tags: []
statement: "Vocal channels are picked up more often than instrumental ones: 32 of 50 vocal channels have a window hit against 31 of 56 instrumental channels (64.0 % vs 55.4 %), but only one lane has 2+ channels of each label"
lever: [vocal_label, vocal_hint, vocals]
direction: increase
value: "vocal"
status: hypothesis
confidence: low
evidence:
  - source: "00-prompt.md:11"
    n: "owner statement"
    metric: "owner's figures, no denominators: about 1 in 17 vocal channels takes off vs 1 in 100 without vocals; the stored data have a different base (channels that made the stored candidate list), so the ratio cannot be reproduced"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:35-36"
    n: "32/50 vs 31/56"
    metric: "replicable channels with a window video: share with at least one window hit, vocal vs instrumental label (labeller judgement from text, not audio); window videos 16.5 percent vs 13.9 percent"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:38"
    n: "0/26 vs 6/106"
    metric: "electronic_dance, the one lane with 2+ channels of each label: vocal vs instrumental window videos (the vocal side is worse)"
osborn: none
test: "Inside lanes that have both labels: channel-level share with a hit and video-level hit rate (needs new lanes with both vocal and instrumental channels); vocal also from atoms_audio.vocals where present."
conflicts: []
created: 2026-10-20
---
Revised 2026-10-21 (rule base v1, re-scored on the stored atoms; replicable channels, window videos, hit = 10,000 views at 7-30 days). The label is a channel-level text judgement and the two groups sit in different lanes (R&B is vocal, piano is instrumental), so a +2.6 point gap is mostly lane mix; the single lane with both labels points the other way. Not enough to support or reject.
