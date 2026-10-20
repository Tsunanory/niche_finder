---
id: R-cadence-0001
facet: cadence
scope: any
tags: []
statement: "At most about 2 long uploads per week per channel"
lever: [none]
direction: set
value: "<= 2 per week"
status: owner_rule
confidence: high
evidence:
  - source: "fixture:owner (synthetic)"
    n: "owner statement"
    metric: "fixture (synthetic, not a finding)"
osborn: none
test: "fixture: no test, synthetic card"
conflicts: []
created: 2026-10-20
---
Synthetic fixture card. Why it might work: none, it only exercises pack.py.
