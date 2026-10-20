---
id: R-channel-0006
facet: channel
scope: any
tags: []
statement: "Delete the old videos when moving content to another channel"
lever: [none]
direction: exclude
value: "do not delete"
status: rejected
confidence: low
evidence:
  - source: "КУРС/12 — Запуск канала.md:39"
    n: "course statement"
    metric: "course author's advice (no sample): publish on channel 1, and if it fails delete the material and move it to the next channel"
  - source: "КУРС/12 — Запуск канала.md:98"
    n: "course statement"
    metric: "slide clarifies: delete when the same content is moved at once; hide when a channel changes topic after resting"
  - source: "R41"
    n: "owner statement"
    metric: "owner rule keeps all data; the course digest itself marks this as a conflict (line 41)"
osborn: none
test: "No test: rejected by the owner's keep-all-data rule. If ever reopened, compare hit rate of channels that moved content vs stayed, same lane, age-aligned."
conflicts: []
created: 2026-10-20
---
Hiding or privatising a video is not deleting data, and the course digest keeps that distinction; the delete-and-move step is rejected here. Reject any pipeline step that removes published videos as a tactic.
