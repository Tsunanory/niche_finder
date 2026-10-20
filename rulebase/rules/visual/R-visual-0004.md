---
id: R-visual-0004
facet: visual
scope: music
tags: []
statement: "A typical loop segment is about 30 seconds"
lever: [loop_s]
direction: set
value: "~30 s"
status: hypothesis
confidence: low
evidence:
  - source: "00-prompt.md:22"
    n: "owner statement"
    metric: "owner's figure, no sample: typical loop fragment about 30 seconds"
  - source: "КУРС/04 — Простые ролики: картинка плюс музыка.md:22"
    n: "course statement"
    metric: "course: one image segment stretched about 30-40 seconds before the music is added"
osborn: none
test: "atoms_frames.loop_s per lane (S4 pilot is 20 videos only): median and share in 25-40 s; report n clips and that frames are processed in memory."
conflicts: []
created: 2026-10-20
---
The owner's figure and the course agree on 30-40 s, but both describe how channels are made, not what makes a video win. Rejected if loop_s shows no pattern, or if loop length does not separate hit from non-hit pairs.
