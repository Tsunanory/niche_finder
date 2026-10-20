# Variation brief - the exact shape

`$DATA_DIR/osborn/<lane>-thumbnail-variants.md` has, in this order: (1) a header: lane, date, files read, validator exit
code and card count; (2) an *Asks* table (only requests that break an owner rule or need an unmeasurable number: ask - answer - why; "no asks" if none; constraints go in the header); (3) the baseline thumbnail (palette,
accent share, layout, text share, each with its leaf n) and whether two levers move together in the sample; (4) the
control C0 (the baseline thumbnail described as a prompt); (5) N briefs (default 8); (6) a *Lens log*: each of the ten
lenses used (brief id) or parked (reason); (7) *Rejected but interesting* (idea - owner-rule card id); (8) *Data needs*.

One brief:

```
### V3 - <short name>
- Lens: modify
- Lever changed (only one): red_share
- Baseline -> variant: 0.36 (facets_hit, n=28) -> a lower accent: red used only for one small element
- Tests card: R-thumbnail-0012 (new candidate) or an existing id
- Why it might work / what else could explain it: <one or two sentences, from the atoms>
- Image prompt: <ready to paste; scene, subject (made-up persona or object), palette words, layout, text if any; no artist names,
  no real person, no foreign mark, no swearing, no brand>
- Ads note: <only when sensuality rises> "May earn limited or no ad revenue (YouTube advertiser-friendly guidelines)."
- Check: owner's own channel, Test & Compare with the baseline thumbnail; success is the owner's own CTR/views, no predicted number.
```

Rules for the set: each brief differs from the others in lever or direction; at least one brief moves a lever DOWN or
removes an element (so the test can fail); the lane's top thumbnails are described by what they share, not copied.

Stopped run (the thumbnail leaves are all `null`): the file holds only (1) the header with "validator: not run, 0 cards", (2) the
*Asks* table, (3) the line "No baseline - nothing to vary", (4) *Data needs* as a table `Atom | Collector | State`
(State: missing / blocked by `YT_STOP` / needs a rebuild of the portraits) and a *Doubts* list. No cards are written.

Candidate cards: one per tested lever (not per brief), facet `thumbnail`, `status: hypothesis`, `confidence: low`,
`osborn: <lens>`, evidence from the portrait leaf or the `lane-<lane>-hit.md` line with its n, `test` = the within-lane
comparison on the window videos. Validate them (see `card-format.md`).
