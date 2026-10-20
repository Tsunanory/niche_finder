---
id: R-sound-0007
facet: sound
scope: music
tags: []
statement: "About 10 tracks per video is enough for a new channel; tracks should be longer than 3-4 minutes"
lever: [track_count]
direction: set
value: "~10 tracks"
status: rejected
confidence: low
evidence:
  - source: "КУРС/03 — Генерация музыки на сайте Suno.md:49"
    n: "course statement"
    metric: "course: for a new channel the target is 10 tracks, 15 used rarely; author's practice, no sample size"
  - source: "КУРС/03 — Генерация музыки на сайте Suno.md:24"
    n: "course statement"
    metric: "course: ask for a track longer than 3 minutes, preferably about 4; the author says there is no exact measurement of the effect of length"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:43"
    n: "18/204 vs 50/286"
    metric: "replicable window videos with a track count of 15 or fewer vs more than 15 (track count comes from timestamp lines in the description: 490 of 2,022 window videos); claimed direction: 15 or fewer is enough, observed 8.8 percent vs 17.5 percent; within-channel (3+ each side) 4 channels: +0 -2, 2 equal"
osborn: none
test: "atoms_meta.track_count per lane and inside channels with both sides; track count also stands in for video length (see R-length-0002)."
conflicts: []
created: 2026-10-20
---
Revised 2026-10-21 (rule base v1, re-scored on the stored atoms; replicable channels, window videos, hit = 10,000 views at 7-30 days). Moved from hypothesis to rejected on the stored counts: videos with 15 or fewer tracks hit about half as often as videos with more tracks. The caveat is that track count rises with duration (90-120 minute videos hit most) and covers only a quarter of the window videos, so the effect may be length, not tracks; the course's '10 is enough' is not supported either way.
