# NAME.json (02-contracts.md §9)

```json
{"lane": "<lane>", "tags": ["<season>", "<function>", "<mood>"],
 "jobs": [{"job": "suno_track", "n": 1, "prompt": "...", "rule_ids": ["R-..."], "depends_on": []}]}
```
`tags` = the requested season, function, mood that are not null. `rule_ids` = ids that appear in `pack.json` `rules`. `depends_on` entries are `"<job>:<n>"`.

| job | n | prompt holds | depends_on |
|---|---|---|---|
| `suno_track` | one job per track, 1..N | the one-line style prompt; then `Lyrics box:` (instrumental: `[Intro] [Verse] [Interlude] [Verse] [Outro]`; vocal: lyric brief with theme + rhyme + "new lyrics only"); then `Exclude:` only if a card asks | none |
| `cover` | 1 | the cover prompt | none |
| `loop` | 1, only if the visual kind is a loop | the loop prompt | `cover:1` |
| `thumbnail` | 1 | the thumbnail brief + "variants: «Осборн-превью»" | none |
| `titles` | 1 | the 5 variants, numbered | none |
| `description` | 1 | the description text with chapter lines | every `suno_track:k` |
| `montage_spec` | 1 | order, crossfades, loop length, duration, export | `loop:1` (or `cover:1` for a still) and every `suno_track:k` |

No job presses Suno Download or uploads to YouTube - a human does both. No prompt contains an artist name or "in the style of".
Prompts are plain text; JSON strings may hold `\n`.
