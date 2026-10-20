---
id: R-cadence-0005
facet: cadence
scope: music
tags: []
statement: "Window hit rate does not rise with uploads per week (Spearman -0.15 over 108 channels), and 6 of the 21 channels with a hit rate of 30 % or more post 3 times a week or less, so the owner cap of about 2 long uploads a week is not shown to cost hits"
lever: [published]
direction: set
value: "at or below the owner cap of about 2 long uploads a week"
status: hypothesis
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:114"
    n: "108"
    metric: "replicable channels with 5+ window videos: rank correlation between stored rows per week and window hit rate = -0.15; ASSUMPTION: the stored rows are all of a channel's uploads (no file says so)"
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:115"
    n: "6/21"
    metric: "channels with a window hit rate of 30 percent or more that post 3 a week or less; median uploads per week 4.9 for those channels vs 6.6 for channels under 10 percent"
  - source: "rulebase/rules/evidence/bedroom_dark_rnb-analysis.txt:87-94"
    n: "3/6"
    metric: "bedroom R&B: the only channel under 3 uploads a week (2.73) hit 3 of its 6 window videos; the hit-rich daily posters (about 7 a week) are not copyable at the cap (R-cadence-0001)"
osborn: minify
test: "Own channel at 2 long uploads a week: hit rate per upload over 20+ window videos, same-age comparison with stored channels that post 2-3 a week."
conflicts: []
created: 2026-10-21
---
Why it matters: the hit-rich bedroom and night-jazz channels post about daily, which the owner cap forbids copying, and Suno caps the same way (R-cadence-0003). The stored counts say that posting more does not sort channels into hit and no-hit, which is weak support that a low cadence can work. Caveats: rows per week come from stored uploads only, and n per channel is 4-23 window videos. Folded in: the cadence card of the bedroom run.
