---
id: R-visual-0005
facet: visual
scope: music
tags: []
statement: "A persona label is a channel trait, not a lift: 13 replicable channels carry it and hit 19/176 vs 275/1846 for the other 108; the quiet-reading (5/8) and bedroom (3/6) cases are one channel each"
lever: [persona_label]
direction: include
value: "a made-up persona or mascot on the picture (never a real person)"
status: hypothesis
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:70"
    n: "19/176 vs 275/1846"
    metric: "persona_label = 1 channels (13, of which 9 have a window hit) vs persona 0 (108 channels); the label is a channel-level text judgement, not measured on the picture"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:75"
    n: "5/8 vs 32/145"
    metric: "quiet reading: the one persona channel vs the other seven"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:71"
    n: "3/6 vs 29/76"
    metric: "bedroom R&B: the one persona channel vs the other five"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:72"
    n: "1/33 vs 12/80"
    metric: "blues: two persona channels vs the other four"
osborn: substitute
test: "With face_count / thumbnail atoms: hit rate with and without a drawn character on the cover inside channels; own channel: the same format with and without a made-up persona, six or more uploads per arm."
conflicts: []
created: 2026-10-21
---
Why it might work: a recurring character gives a feed thumbnail a face to recognise. The label counts channels, so every lane example is one observation, the lanes disagree in sign, and a text-based label cannot reject a claim about the picture; the status stays hypothesis. Source: quiet reading run (persona) widened to all lanes.
