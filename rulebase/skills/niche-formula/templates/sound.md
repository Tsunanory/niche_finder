# Sound — fill in this order

Sources: pack modules `sound`, `function`, `season` (tempo, mood); portrait `sound` and `length` blocks. BPM, key, lyric themes and rhyme come from the
audio file (vocal label / share and tracks per video come from titles and descriptions: no coverage label): when `portrait.coverage.audio` / `portrait.coverage.meta` (counts of videos) is below 10 % say "audio coverage <x> of <meta> videos (<share>%), pilot-sized" next to them.

1. **Vocal or instrumental.** A card about vocals first; else `portrait.sound.vocal_label` / `vocal_share`; else gap.
   Instrumental -> "Instrumental on, section tags only, no lyrics". Vocal -> "new lyrics written for this video; never a transcript or copy of any song".
2. **Track count.** `portrait.sound.tracks_per_video` (n) and any `length` card; else gap. Round to the nearest whole number, halves up (20.5 -> 21); say "rounded half up from <x>" only when rounding changed it.
3. **BPM per track.** Distinct integers INSIDE `portrait.sound.bpm_range` (say "sampled range, n clips = bpm_n_clips"); a tempo card
   (season / function) narrows it - cite both; its `value` ("<= 70", "60-75") may be used and is quoted as written. Cases: range and card -> their overlap;
   range only -> the range; card only -> the card's range, cited, "no sampled range"; neither -> one gap bullet and no BPM token in any style line
   (shape: `- BPM: NO RULE — gap (portrait.sound.bpm_range is null)`), never "BPM unknown" inside a style line.
4. **Key.** `portrait.sound.key_top` for every track unless a card names another key. A key spread is never invented. `key_top` null -> the same: one gap bullet, no key token in the style lines.
5. **One style line per track**, order: genre / sub-genre, mood, 2-3 instruments, vocal type, production, BPM, key.
   Every word comes from a card or the portrait. Genre with no card: the lane id's own words (quiet instrumental reading -> "quiet instrumental
   piano" only if a card names the piano), cited to `portrait.title.templates` when they appear there, and the track bullet carries
   `(genre default, not a rule)`; the same for instruments or production with no source. Mood word: the requested `--mood` only in a facet whose selected card carries that tag (if the only tagged card belongs to another facet, this facet gets no mood word;
   one Gaps line `mood <m> not applied in <facets>`); with NO mood requested, the top entry of `portrait.axes.mood` (cite it, say "lane habit"); neither -> gap. Never an artist name;
   never "in the style of", "sounds like", "inspired by". `Exclude:` words come from SOUND cards that name a sound to avoid ("no drums"); prompt-hygiene rules such as "no artist names" are not Exclude
   words (no such card: no Exclude bullet and no gap line) (the pack carries statements, not the `direction` field)
   (then X is not repeated in the style line). The sheet shows the style line and, in its own bullet, the `Exclude:` words; the `Lyrics box:`
   text lives only in the JSON job prompt (`jobs.md`).
5b. **Working titles and length.** Each track gets a short invented working title (a label, not a claim; Gaps lists "track titles
   are working labels" once). Planned track length = the duration target of spec.md / track count, inside any per-track range a card gives (say if none does);
   `default, not a rule`. Whole seconds: round down; the total may fall a few seconds short of the target - say so, no more.
6. **Lyric theme and rhyme** (vocal tracks only): `portrait.sound.lyric_themes` top entry, `rhyme_top`; else gap. Instrumental: skip.
7. **Variety between tracks:** change instrument focus and tempo inside steps 3-5, not the genre.

Bullet shapes (one line each):
- `- Vocal or instrumental: instrumental, Instrumental on, section tags only [R-sound-0002]`
- `- Tracks: 12 (median over hit videos, n=40) [portrait.sound.tracks_per_video, R-length-0001]`
- `- Track 1 "Window Light": `<genre from card>, <mood from card>, <instruments from card>, <vocal type>, <production from card>, 66 BPM, C major` [<card ids>, portrait.sound.bpm_range, portrait.sound.key_top]` (placeholders show the order only; fill every slot from a source)
- `- Key: NO RULE — gap (portrait.sound.key_top is null)`
