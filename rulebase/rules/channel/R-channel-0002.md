---
id: R-channel-0002
facet: channel
scope: any
tags: []
statement: "Never delete stored data: keep every file, archive or hide instead"
lever: [none]
direction: exclude
value: "no deletion"
status: owner_rule
confidence: high
evidence:
  - source: "R41"
    n: "owner statement"
    metric: "owner 2026-10-13: do not delete data, keep everything"
  - source: "OM:1753"
    n: "owner statement"
    metric: "owner message 2026-10-13 12:23, point 1"
osborn: none
test: "Check that no collector or cleanup step removes stored atoms, raw exports or snapshots; temporary media clips are the one exception (rule: no media kept, deleted right after feature extraction)."
conflicts: []
created: 2026-10-20
---
This collides with Google's 30-day limit on stored API data (first rows expire 2026-11-06) and with the 30-day default for cached thumbnails; the lead brings that choice to the owner (master plan, owner decision 4). Until the owner decides, no card or tool here deletes anything.
