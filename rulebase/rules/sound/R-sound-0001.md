---
id: R-sound-0001
facet: sound
scope: any
tags: []
statement: "A human presses Download in Suno for every track; no script or agent downloads, records or rips Suno audio"
lever: [none]
direction: exclude
value: "human download"
status: owner_rule
confidence: high
evidence:
  - source: "OM:1757"
    n: "owner statement"
    metric: "owner 2026-10-13: a person does the download"
  - source: "OM:1820"
    n: "owner statement"
    metric: "owner 2026-10-13: the bot writes prompts, Suno makes the music, downloading is done by a person"
  - source: "memory:content-factory-2026-10-12"
    n: "owner statement"
    metric: "owner decisions 2026-10-13: human presses Suno Download"
  - source: "docs/2026-10-12-content-factory-research.md:281"
    n: "vendor statement"
    metric: "Suno terms: commercial rights only for songs downloaded the normal way; recording or stream ripping is banned"
osborn: none
test: "Check that the montage input folder is filled only by files a person downloaded; no browser-automation step touches the Download button."
conflicts: []
created: 2026-10-20
---
Prompt packages and settings can be automated; the Download click cannot. Automating Suno generation itself waits for Suno's written reply (research :292).
