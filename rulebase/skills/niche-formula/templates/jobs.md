# NAME.json (02-contracts.md §9)

```json
{"lane": "<lane>", "tags": ["<season>", "<function>", "<mood>"],
 "jobs": [{"id": "j01", "job": "suno_track", "prompt": "...", "rule_ids": ["R-..."], "depends_on": []}]}
```
`tags` = the requested season, function, mood that are not null. `id` = `j01`, `j02`, ... unique in the file; `depends_on` lists ids.
`rule_ids` = ids that appear in `pack.json` `rules` (applied cards only). No `n` key. Idempotency key of a job = `<lane>/<sorted tags>/<id>`.

| job | how many | prompt holds | depends_on (hard rules marked *) |
|---|---|---|---|
| `suno_track` | one job per track | the one-line style prompt; then `Lyrics box:` (instrumental: `[Intro] [Verse] [Interlude] [Verse] [Outro]`; vocal: lyric brief with theme + rhyme + "new lyrics only"); then `Exclude:` only if a card asks | none |
| `cover` | 1 | the cover prompt | none |
| `loop` | 1, only if the visual kind is a loop | the loop prompt | the `cover` id * |
| `thumbnail` | 1 | the thumbnail brief + "variants: «Осборн-превью»" | none |
| `titles` | 1 | the 5 variants, numbered | none |
| `description` | 1 | the description text with chapter lines | every `suno_track` id |
| `montage_spec` | 1 | order, crossfades, loop length, duration, export | every `suno_track` id * and the `loop` id * (a still video: the `cover` id instead of the loop) |

The calmer package (adsafety.md) is always a second `thumbnail` job with `variant_of` the main thumbnail. Optional `"variant_of": "<job id>"` marks an A/B variant (a red-dominant thumbnail next to the main one, a calmer title set): it points to another
job of the SAME kind; variants are alternatives, so `montage_spec` does not depend on a `suno_track` variant. No cycles. No job presses Suno Download or uploads to YouTube - a human does both. No prompt contains an artist name or "in the style of".
Prompts are plain text; JSON strings may hold `\n`. In the Markdown `Jobs` section each job is one bullet: `- j01 suno_track — <summary> [<ids>]`.
