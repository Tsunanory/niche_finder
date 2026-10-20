---
id: R-sound-0003
facet: sound
scope: any
tags: []
statement: "No artist names in Suno, image or title prompts; describe era, instruments and recording instead"
lever: [none]
direction: exclude
value: "no artist names"
status: owner_rule
confidence: low
evidence:
  - source: "01-master-plan.md:77"
    n: "owner statement"
    metric: "adopted by the lead from the research red lines (checklist H, research doc line 587, and the line cited with this card); the owner has not said it in the stored messages"
  - source: "docs/2026-10-12-content-factory-research.md:275"
    n: "vendor statement"
    metric: "Suno community rules forbid imitating artists; describe sound in words"
  - source: "docs/2026-10-12-content-factory-research.md:587"
    n: "research statement"
    metric: "research red lines H: no artist names"
osborn: none
test: "Grep every generated prompt, title and description against a list of artist names; none may appear."
conflicts: []
created: 2026-10-20
---
Applies to competitor channel names too when they are artist-like handles. 'Sounds like' phrasing counts as a name.
