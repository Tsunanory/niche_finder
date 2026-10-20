---
id: R-channel-0001
facet: channel
scope: any
tags: []
statement: "Never use a logged-in browser, the owner's profile, cookies or tokens for YouTube; anonymous public access only"
lever: [none]
direction: exclude
value: "anonymous public access only"
status: owner_rule
confidence: high
evidence:
  - source: "docs/2026-10-16-youtube-access-rule.md:3"
    n: "owner statement"
    metric: "owner decision 2026-10-16: authorised browser is a business risk, not even for reading pages or checking covers"
osborn: none
test: "Audit every collector before it runs: no cookie, profile or token use; a DATA_DIR/YT_STOP check before each request; stop on the first sorry/consent/403/429 page."
conflicts: []
created: 2026-10-20
---
Applies to every atom collector and to the Telegram product. If anonymous access is not confirmed for a source, say so and work from stored exports instead. What would end this rule: only the owner's written decision.
