---
id: R-title-0006
facet: title
scope: quiet_instrumental_reading
tags: []
statement: "Quiet-reading lane: titles with a bird, water or rain word hit 24/59 vs 13/94 and the gap survives leaving out any one channel (+10.5 points), but only one channel has both kinds of title"
lever: [title_template]
direction: include
value: "one nature-sound word (bird, water or rain) in the title"
status: hypothesis
confidence: low
evidence:
  - source: "rulebase/rules/evidence/rescore-2026-10-21.txt:28"
    n: "24/59 vs 13/94"
    metric: "regex on the lowercase title_template, whole words bird*, water*, rain*; 4 channels hold tagged videos, 3 hold tagged hits; leave-one-channel-out min +10.5 pp; within-channel (3+ each side) 1 channel: positive"
  - source: "rulebase/rules/evidence/quiet_instrumental_reading-recount.txt:86-96"
    n: "8/35 vs 1/11"
    metric: "one channel with a water word vs without, the only inside-channel contrast; median age 18.15 vs 18.27 days"
osborn: substitute
test: "Inside the channel with both kinds of title and any new lane channel, same-age pairs: hit rate and views per day for a nature-sound word vs none; later add the ambience kind as an atom. Own channel: one upload with and one without the word."
conflicts: []
created: 2026-10-21
---
Why it might work: a sound word promises something concrete to listen to on top of the piano. Caveats: four channels, the word is a channel habit in two of them, and 15 of the 24 hits belong to one channel. Lens: substitute (swap the title word); the same test applies to voice and ambience niches, where the word names the ambience. Source: quiet reading real-data run.
