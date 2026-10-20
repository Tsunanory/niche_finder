---
id: R-cadence-0002
facet: cadence
scope: night_cozy_instrumental_jazz
tags: []
statement: "In night jazz the hit signal rides on premieres: report every share with and without the premiere proxy"
lever: [premiere, hit]
direction: set
value: "report with and without premiere proxy"
status: hypothesis
confidence: low
evidence:
  - source: "docs/niche-analysis-2026-10-16/report.md:32"
    n: "20/21"
    metric: "window videos of the lane's leading channel that carry live metadata (premiere proxy); reproduced by the recount"
  - source: "rulebase/rules/evidence/recount-2026-10-20.txt:24"
    n: "25/57 vs 2/25"
    metric: "hits among premiere-proxy vs other window videos of the REPLICABLE channels of lane night_cozy_instrumental_jazz (57 of 82 carry live metadata); all-channel pair for reference, not replicable: 25/57 vs 2/46 (line 23); own recount by channel_id via classification-272.csv with the contract section 3 rule, as-of 2026-10-15 (script and output committed next to the cards, channels as letters)"
osborn: none
test: "atoms_meta.premiere: hit rate by premiere in the lane and in every other lane; never state a lane hit rate without the without-premiere number."
conflicts: []
created: 2026-10-20
---
Live metadata is only a proxy for a premiere (build_metrics.py:62), and a premiere does not prove it created demand. Rejected if hits without the proxy reach a similar rate once more non-premiere videos exist.
