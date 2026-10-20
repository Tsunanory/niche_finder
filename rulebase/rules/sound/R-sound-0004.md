---
id: R-sound-0004
facet: sound
scope: any
tags: []
statement: "Never strip, alter or hide Suno/Grok metadata, watermark or C2PA; keep the original Suno files unmodified next to the montage"
lever: [none]
direction: exclude
value: "keep originals untouched"
status: owner_rule
confidence: low
evidence:
  - source: "01-master-plan.md:80"
    n: "owner statement"
    metric: "adopted by the lead from the research red lines (checklist H, research doc line 587, and the line cited with this card); the owner has not said it in the stored messages"
  - source: "docs/2026-10-12-content-factory-research.md:282"
    n: "vendor statement"
    metric: "Suno terms: no removing or hiding fingerprint, watermark, metadata; do not process to hide the trace"
osborn: none
test: "Check every ffmpeg command in the pipeline: no -map_metadata -1, no re-encode of the original; the source files stay in incoming/<video_id>/."
conflicts: []
created: 2026-10-20
---
The montage may re-encode its own output, but the downloaded originals are archived untouched.
