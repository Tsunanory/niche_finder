---
id: R-sound-0007
facet: sound
scope: music
tags: []
statement: "About 10 tracks per video is enough for a new channel; tracks should be longer than 3-4 minutes"
lever: [track_count]
direction: set
value: "~10 tracks"
status: hypothesis
confidence: low
evidence:
  - source: "КУРС/03 — Генерация музыки на сайте Suno.md:49"
    n: "course statement"
    metric: "course: for a new channel the target is 10 tracks, 15 used rarely; author's practice, no sample size"
  - source: "КУРС/03 — Генерация музыки на сайте Suno.md:24"
    n: "course statement"
    metric: "course: ask for a track longer than 3 minutes, preferably about 4; the author says there is no exact measurement of the effect of length"
osborn: none
test: "atoms_meta.track_count (chapters) per lane and its relation to hit within lane; compare with the 10-15 songs on loop the owner chose (OM:1663)."
conflicts: []
created: 2026-10-20
---
Track count in the corpus comes from timestamp lines in 22.5 percent of eligible videos only. Rejected if hits do not differ by track_count inside a lane.
