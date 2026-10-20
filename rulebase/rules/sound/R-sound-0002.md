---
id: R-sound-0002
facet: sound
scope: any
tags: []
statement: "New music for every video: describe the sound in words; never upload a reference recording or use Cover/Remix to make a 'similar' song"
lever: [none]
direction: exclude
value: "no reference audio"
status: owner_rule
confidence: low
evidence:
  - source: "OM:1747"
    n: "owner statement"
    metric: "owner 2026-10-13: new videos get new music"
  - source: "memory:content-factory-2026-10-12"
    n: "owner statement"
    metric: "owner: copy level A = same genre, BPM, key, mood, palette, with new music"
  - source: "docs/2026-10-12-content-factory-research.md:276"
    n: "research statement"
    metric: "do not feed YouTube reference audio to Suno; YouTube API terms forbid separating and storing audio, Suno screens uploads"
osborn: none
test: "Check every prompt package: genre, BPM, key, mood words only; no audio file attached."
conflicts: []
created: 2026-10-20
---
Copy the atoms (genre, tempo, key, mood), not the recording. This also protects against Content ID matches.
