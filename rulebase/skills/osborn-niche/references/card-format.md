# Card format (rule base)

A card is one Markdown file `<rules-dir>/<facet>/<id>.md`. Validate every file you write; the validator is the spec.

```markdown
---
id: R-thumbnail-0012
facet: thumbnail
scope: bedroom_dark_rnb
tags: []
statement: "Accent-red thumbnails: hit videos carry a higher red share than the lane"
lever: [red_share]
direction: increase
value: "top quartile of red_share"
status: hypothesis
confidence: low
evidence:
  - source: "portraits_lane.json#bedroom_dark_rnb.facets_hit.thumbnail.red_share_median"
    n: "28"
    metric: "value 0.36 on hit videos vs 0.28 on all (leaf n); proxy for CTR, not CTR"
osborn: substitute
test: "within lane, window videos: hit rate for red_share top quartile vs rest, n per group, shared covers counted once"
conflicts: []
created: 2026-10-20
---
Why it might work, the caveat (what else could explain the gap), what would reject it.
```

Grammar: the block between the first two `---` lines; one `key: value` per line; a value is a bare word/number/date, a
double-quoted string (no escapes, so no `"` inside), or an inline list `[a, b]` / `[]`; ` #` outside quotes starts a
comment; `evidence:` is the only block list with `source`, `n`, `metric` per item. All 15 keys are required, nothing else.

| Key | Allowed |
|---|---|
| `facet` | sound, visual, edit, thumbnail, title, description, length, cadence, season, function, positioning, channel |
| `scope` | `any`; `music`; a lane id from `$RULEBASE_ROOT/rulebase/rules/lanes.txt`; `niche:<slug>` for a non-music niche. Music-only atoms (bpm, key, vocals, lyrics) => `music` or a lane. A non-music niche => `any` or `niche:<slug>`, never `music`. |
| `tags` | season / function / mood tags of the fixed vocabulary; `[]` = applies regardless; required (non-empty) for facet `season` and `function` |
| `lever` | atom column names (e.g. `red_share`, `static_proxy`, `bpm`, `loop_s`, `vocal_label`, `season`) or exactly `[none]`. A title word class (nature words, numbers, a template) has no column: use `title_template` and write the word list in the metric text. |
| `direction` | increase, decrease, set, include, exclude |
| `status` | candidates from a run are always `hypothesis` (never `supported`, `rejected`, `owner_rule`) |
| `confidence` | `low` for candidates (`high` is the validator's call: every N >= 30, one lane) |
| `osborn` | substitute, combine, adapt, modify, magnify, minify, put_to_other_use, eliminate, reverse, rearrange; `none` for a bundle / concentration card that answers no lens. A fused card carries its strongest lens (others in the body). |
| evidence `n` | `k/N`, `k1/N1 vs k2/N2`, a bare integer N, `owner statement`, `vendor statement`; never an invented count |

Ids and validation (`CARDS` = the candidate-cards folder named at run time; default `$DATA_DIR/osborn/<lane>-cards`):
- Next id: `python3 "$RULEBASE_ROOT/rulebase/rules/index.py" --rules "$CARDS" --base "$RULEBASE_ROOT/rulebase/rules" [--base <sibling candidate folder> ...] --next-id <facet>`.
  It counts the candidate folder, the real rule base and every extra `--base` (pass the current candidate folders `$DATA_DIR/osborn/*-cards`, not scratch or old test copies, so parallel runs collide less; the validator still catches a clash only afterwards). Ids stay provisional: the lead renumbers at promotion. It returns the same id until the card file exists, so write each
  card file before asking for the next id.
- Validate the batch: `python3 "$RULEBASE_ROOT/rulebase/rules/index.py" --rules "$CARDS" --base "$RULEBASE_ROOT/rulebase/rules" --no-write`
  (exit 0 = valid; otherwise it prints the failing file and why). `--base` lets `conflicts` name cards of the real rule base.
  A run is not finished until this exits 0.
- Never write into `$RULEBASE_ROOT/rulebase/rules/` or the installed skill folder; the lead promotes candidates after review.

Evidence from your own recount outside the repo: write the source as `DATA_DIR/<path under the data folder>:<line or range>` (e.g. `DATA_DIR/osborn/jazz-recount.txt:27-30`); at promotion the lead copies the file to `rulebase/rules/evidence/` and fixes the cites. A count the `n` grammar cannot express (e.g. 2 premiere-free videos outside one channel) goes in as a bare integer N, with what it counts in the `metric` text.

A `test` on the owner's own channel compares views (or views per day) at the same age per arm, not `hit` (10,000 views at 7-30 days is out of reach for a new channel).

Candidate cards use numeric `n` copied from the files (`k/N`, `k1/N1 vs k2/N2`, a bare N). The statement values
(`owner|vendor|course|research statement`) belong to cards that quote a person or a document, not to a run's output.
Ad-risk (sexualised packaging, explicit lyrics, mood `sensual`): the `statement` says `limited ads` and `tags: [sensual]`
when about the sensual mood.
