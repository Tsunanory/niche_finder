---
id: R-title-0003
facet: title
scope: music
tags: []
statement: "An hours count in the title does not help: those videos did worse than the same channel's other videos"
lever: [title_template]
direction: decrease
value: "hours count in title"
status: hypothesis
confidence: low
evidence:
  - source: "docs/2026-10-15-top-niches-v2-details.md:203"
    n: "229"
    metric: "videos; median ratio 0.81; 40 percent beat neighbours; 42 channels (hours_in_title cue); settled 14+ days; no atoms_meta column yet, derive from title_template"
osborn: none
test: "Per lane: hit rate for titles with an hours pattern in title_template vs without, within channel; n channels."
conflicts: []
created: 2026-10-20
---
Long videos often carry the hours in the title, so the cue may stand in for length. Rejected if the effect disappears after fixing duration_s.
