# Sound — fill in this order

Sources: pack modules `sound`, `function`, `season` (tempo, mood); portrait `sound` and `length` blocks. Sound numbers come from the
audio file: when `portrait.coverage.audio` < 0.1 say "audio coverage <x>, pilot-sized" next to them.

1. **Vocal or instrumental.** A card about vocals first; else `portrait.sound.vocal_label` / `vocal_share`; else gap.
   Instrumental -> "Instrumental on, section tags only, no lyrics". Vocal -> "new lyrics written for this video; never a transcript or copy of any song".
2. **Track count.** `portrait.sound.tracks_per_video` (n) and any `length` card; else gap. Round to the nearest whole number and say "rounded from <x>".
3. **BPM per track.** Distinct integers INSIDE `portrait.sound.bpm_range` (say "sampled range, n clips = bpm_n_clips"); a tempo card
   (season / function) narrows the range - cite both. No `bpm_range` -> one gap bullet and no BPM token in any style line
   (shape: `- BPM: NO RULE — gap (portrait.sound.bpm_range is null)`); a tempo card that names a range still supplies one: use the card's range, cite the card, say "no sampled range"; never write "BPM unknown" inside a style line.
4. **Key.** `portrait.sound.key_top` for every track unless a card names another key. A key spread is never invented. `key_top` null -> the same: one gap bullet, no key token in the style lines.
5. **One style line per track**, order: genre / sub-genre, mood, 2-3 instruments, vocal type, production, BPM, key.
   Every word comes from a card or the portrait. Genre with no card: the lane id's own words (quiet instrumental reading -> "quiet instrumental
   piano" only if a card names the piano), cited to `portrait.title.templates` when they appear there, and the track bullet carries
   `(genre default, not a rule)`; the same for instruments or production with no source. Mood word: the requested `--mood` when a selected card carries that tag; with no mood requested, the top entry of `portrait.axes.mood`
   (cite it, say "lane habit"); neither -> gap. Never an artist name;
   never "in the style of", "sounds like", "inspired by". `Exclude:` words come from cards that say "no X" (the pack carries statements, not the `direction` field)
   (then X is not repeated in the style line). The sheet shows the style line and, in its own bullet, the `Exclude:` words; the `Lyrics box:`
   text lives only in the JSON job prompt (`jobs.md`).
5b. **Working titles and length.** Each track gets a short invented working title (a label, not a claim; Gaps lists "track titles
   are working labels" once). Planned track length = the sheet's duration target / track count, inside the card's per-track range;
   it is `default, not a rule`. Duration target: the `length` card's range - take `portrait.length.duration_median_min` if it lies inside, else the
   midpoint; also `default, not a rule`. With no per-track range on any card, say so.
6. **Lyric theme and rhyme** (vocal tracks only): `portrait.sound.lyric_themes` top entry, `rhyme_top`; else gap. Instrumental: skip.
7. **Variety between tracks:** change instrument focus and tempo inside steps 3-4, not the genre.

Bullet shapes (one line each):
- `- Vocal or instrumental: instrumental, Instrumental on, section tags only [R-sound-0002]`
- `- Tracks: 12 (median over hit videos, n=40) [portrait.sound.tracks_per_video, R-length-0001]`
- `- Track 1 "Window Light": `<genre from card>, <mood from card>, <instruments from card>, <vocal type>, <production from card>, 66 BPM, C major` [<card ids>, portrait.sound.bpm_range, portrait.sound.key_top]` (placeholders show the order only; fill every slot from a source)
- `- Key: NO RULE — gap (portrait.sound.key_top is null)`
