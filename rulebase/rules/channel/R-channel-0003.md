---
id: R-channel-0003
facet: channel
scope: any
tags: []
statement: "Every upload to YouTube is done by hand by the owner; no tool uploads a video"
lever: [none]
direction: exclude
value: "manual upload"
status: owner_rule
confidence: high
evidence:
  - source: "OM:1663"
    n: "owner statement"
    metric: "owner 2026-10-12 night, answer 16: 10-15 songs on a random loop, upload by hand 100 percent"
osborn: none
test: "Check that no pipeline step, worker or bot button calls an upload endpoint or drives the YouTube upload page."
conflicts: []
created: 2026-10-20
---
The bot may prepare files, titles, descriptions and a checklist; the owner presses upload. Reject any design that adds an upload step even as 'optional'.
