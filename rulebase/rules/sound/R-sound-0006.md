---
id: R-sound-0006
facet: sound
scope: music
tags: []
statement: "Vocal tracks get picked up by the algorithm more often than instrumental ones"
lever: [vocal_label, vocal_hint, vocals]
direction: increase
value: "vocal"
status: hypothesis
confidence: low
evidence:
  - source: "00-prompt.md:11"
    n: "owner statement"
    metric: "owner's figures, no denominators: about 1 in 17 vocal channels takes off vs 1 in 100 without vocals"
osborn: none
test: "Per lane (replicable channels only): share of channels with >= 1 window hit for vocal_label == vocal vs instrumental, n channels per group; then hit rate per video; count shared-cover bundles as one unit; vocal also from atoms_audio.vocals where present."
conflicts: []
created: 2026-10-20
---
Could be true because vocals add searchable lyrics and emotion; could also be the genre mix (R&B is vocal, piano is instrumental). Rejected if, inside one lane, the vocal and instrumental channels hit at the same rate.
