# Build sheet — bedroom_dark_rnb + valentines/none/sensual
> FIXTURE EXAMPLE — not real data. Portrait as of 2026-10-15T13:30:00Z; source facets, n_hit_videos=5, n_channels=2

Target: lane=bedroom_dark_rnb; channel=none; season=valentines; function=none; mood=sensual

## Owner rules
- At most about 2 long uploads per week per channel [R-cadence-0001]
- Disclose AI use on every video: YouTube AI label on and one plain line in the description [R-channel-0001]
- A human presses Suno Download; the upload to YouTube is 100 % manual [R-channel-0002]
- One paid Suno account per channel; songs are not handed to other channels [R-channel-0004]
- No artist names in any Suno prompt; new music only, never feed reference audio [R-sound-0001]
- No swearing in the title or the thumbnail [R-title-0001]
- No real people, no other people's characters, no foreign watermark on screen; never one loop across a whole channel [R-visual-0001]

## Wrap
- Positioning: late-night intimate mood for adults, never explicit [R-positioning-0002]
- Season: Valentine's is an intimate evening for two, one packaging tested at a time; it sets the scene (candlelit table), the title words, the slow 60-75 BPM tempo and the publish window [R-season-0002, R-visual-0005, R-sound-0007, R-cadence-0003]
- Channel (none requested, lane-level card): keep the channel look consistent (palette, title pattern) but give this video its own scene [R-channel-0003]
- Function: no function requested and no function card — NO RULE — gap

## Sound
- Vocal or instrumental: vocal, close-mic soft vocal in English, one verse and one hook per track, breathy intimate texture (sensual lever); vocal_share 0.9, no n in pack, audio coverage 0 videos, pilot-sized; new lyrics written for this video, never a transcript or copy of any song [R-sound-0003, R-sound-0005, R-sound-0001, portrait.sound.vocal_share]
- Tracks: 11 (portrait.sound.tracks_per_video, n=60 videos, 5 channels; inside the card range of 10-12 tracks) [portrait.sound.tracks_per_video, R-length-0002]
- BPM: one distinct integer per track inside the card range 60-75 BPM, no sampled range (portrait.sound.bpm_range is null); the faster-tempo card is not used [R-sound-0007]
- Key: NO RULE — gap (portrait.sound.key_top is null)
- Planned track length: 224 s each (3:44), 11 x 224 s = 41:04 against the 41 min target; no card gives a per-track range (planned length default, not a rule) [R-length-0002, portrait.length.duration_median_min]
- Track 1 "First Candle": `dark bedroom r&b, slow groove, sensual, intimate, felt piano, sub bass, soft pad, close-mic soft breathy vocal in English, warm spacious mix, 62 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 2 "Petals on the Keys": `dark bedroom r&b, slow groove, sensual, intimate, solo piano lead, sub bass, brushed drums, close-mic soft breathy vocal in English, warm spacious mix, 66 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 3 "Warm Window": `dark bedroom r&b, slow groove, sensual, intimate, electric piano, sub bass, soft drum machine, close-mic soft breathy vocal in English, warm spacious mix, 64 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 4 "After Dinner Hush": `dark bedroom r&b, slow groove, sensual, intimate, muted guitar, sub bass, soft pad, close-mic soft breathy vocal in English, warm spacious mix, 70 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 5 "Slow Light": `dark bedroom r&b, slow groove, sensual, intimate, soft pad, electric piano, sub bass, close-mic soft breathy vocal in English, warm spacious mix, 68 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 6 "Rose Hour": `dark bedroom r&b, slow groove, sensual, intimate, piano, soft strings, brushed drums, close-mic soft breathy vocal in English, warm spacious mix, 72 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 7 "Dim Room Glow": `dark bedroom r&b, slow groove, sensual, intimate, electric piano, muted guitar, sub bass, close-mic soft breathy vocal in English, warm spacious mix, 63 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 8 "Late Evening": `dark bedroom r&b, slow groove, sensual, intimate, piano, soft drum machine, soft pad, close-mic soft breathy vocal in English, warm spacious mix, 65 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 9 "Candle Low": `dark bedroom r&b, slow groove, sensual, intimate, muted guitar, felt piano, sub bass, close-mic soft breathy vocal in English, warm spacious mix, 67 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 10 "Soft Goodnight": `dark bedroom r&b, slow groove, sensual, intimate, soft strings, electric piano, sub bass, close-mic soft breathy vocal in English, warm spacious mix, 69 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 11 "Last Candle": `dark bedroom r&b, slow groove, sensual, intimate, solo piano, soft pad, sub bass, close-mic soft breathy vocal in English, warm spacious mix, 61 BPM` (genre, instruments, production default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Lyric theme and rhyme: theme love (top entry, share 0.4, no n in pack), rhyme ABAB; romantic wording only, new lyrics only [portrait.sound.lyric_themes, portrait.sound.rhyme_top]

## Visual
- Kind: still (the card offers a still image or a very slow light flicker; the still is chosen); portrait.visual.visual_kind_top is null (n=0 videos, 0 channels; frames coverage 0 videos, pilot-sized) [R-visual-0003]
- Loop: none, a still video has no loop job and no loop prompt [R-visual-0003]
- Scene: a candlelit table for two with rose petals on a piano, in a dim warm room [R-visual-0005, R-visual-0003]
- Scene vs earlier scenes: NO RULE — gap (no channel requested, nothing to compare; R-visual-0001 forbids one loop across a whole channel)
- Cover prompt: `16:9 stylised illustration, not photoreal, no people: a candlelit table for two with rose petals on a piano, dim warm room lit only by candlelight; objects: candles, rose petals, piano; no text, no watermark, no brand names` (palette words: portrait.thumbnail.palette_top is null, only the card words "dim warm") [R-visual-0005, R-visual-0003, R-visual-0001]

## Thumbnail
- Subject: one scene, a candle flame and rose petals on piano keys, objects only, no people [R-visual-0005, R-visual-0001]
- Layout: NO RULE — gap (portrait.thumbnail.layout_top is null)
- Palette: red-dominant as the card says (hypothesis, proxy for CTR; card value ">= 0.30" quoted as written); portrait.thumbnail.palette_top and red_share_median are null (n=0 videos, 0 channels; thumb coverage 0 videos, pilot-sized) [R-thumbnail-0003]
- Text: "Candlelit Table" (2 scene words from title variant 1, text default, not a rule); portrait.thumbnail.text_share is null; no swearing [R-title-0001, R-title-0002]
- Contrast: NO RULE — gap
- sensual lever: a warmer red tint and a closer crop on the candle and petals, objects only and non-explicit, kept inside the non-explicit packaging rule [R-thumbnail-0005, R-thumbnail-0006]
- Variants are made by «Осборн-превью» (skill `osborn-thumbnail`) from this brief and the lane — NO RULE — gap

## Title
- 1. "Candlelit table for two | late night slow dark r&b for Valentine's" — 66 chars vs lane median 52 (n=60 videos, 5 channels); scene: the table [R-title-0002, R-title-0003, R-title-0001, R-season-0002, portrait.title.len_median, portrait.title.templates]
- 2. "Rose petals on the piano | slow dark r&b for a Valentine's evening" — 66 chars vs lane median 52; scene: petals and piano [R-title-0002, R-title-0003, R-title-0001, R-season-0002, portrait.title.len_median, portrait.title.templates]
- 3. "One last candle, still awake | late night slow r&b for two" — 58 chars vs lane median 52; moment: the last candle [R-title-0002, R-title-0003, R-title-0001, R-season-0002, portrait.title.len_median, portrait.title.templates]
- 4. "Quiet hour after dinner | slow dark r&b for two on Valentine's night" — 68 chars vs lane median 52; moment: after dinner [R-title-0002, R-title-0003, R-title-0001, R-season-0002, portrait.title.len_median, portrait.title.templates]
- 5. "Valentine's evening in | slow dark r&b for a calm night" — 55 chars vs lane median 52; the calmer fallback, no couple or candle wording [R-title-0002, R-title-0003, R-title-0001, R-positioning-0002, portrait.title.len_median, portrait.title.templates]

## Description
- First line: "Slow, dark R&B for a quiet Valentine's date evening, 11 tracks for two." [R-description-0002, R-season-0002]
- Chapters intro: planned times, recompute from the real files before upload; planned track length 3:44 each (default, not a rule) [R-description-0001]
- 0:00 First Candle [R-description-0001]
- 3:44 Petals on the Keys [R-description-0001]
- 7:28 Warm Window [R-description-0001]
- 11:12 After Dinner Hush [R-description-0001]
- 14:56 Slow Light [R-description-0001]
- 18:40 Rose Hour [R-description-0001]
- 22:24 Dim Room Glow [R-description-0001]
- 26:08 Late Evening [R-description-0001]
- 29:52 Candle Low [R-description-0001]
- 33:36 Soft Goodnight [R-description-0001]
- 37:20 Last Candle [R-description-0001]
- AI disclosure: "Music made with AI (Suno). Visuals made with AI tools." [R-channel-0001]
- No artist names and no links to other people's songs in the description [R-sound-0001]

## Length and edit
- Duration target: 41 min (portrait.length.duration_median_min, n=60 videos, 5 channels) lies inside the card range 30-45 min; 11 tracks x 224 s = 41:04 fits [R-length-0002, portrait.length.duration_median_min]
- Cut tempo: "Slow crossfades of 3-4 s between tracks, no hard cuts", card value "<= 1" quoted as written, not reinterpreted; portrait.visual.cuts_per_min is null (n=0 videos, 0 channels) [R-edit-0001]
- Export: 1920x1080 (16:9) and about -14 LUFS loudness on the video mix only (export default, not a rule); the original Suno files stay unmodified — NO RULE — gap

## Cadence
- Window: 20 Jan 2027 - 3 Feb 2027, well before 14 Feb 2027 (year assumed, see Gaps) [R-cadence-0003]
- Rhythm: at most about 2 long uploads per week per channel [R-cadence-0001]
- Lane habit (not a rule): weekday Sat, hour 14 UTC, 1.5 uploads per week (n=60 videos, 5 channels); weekday and hour have no n in pack [portrait.cadence.weekday_mode, portrait.cadence.hour_mode_utc, portrait.cadence.uploads_per_week]

## Jobs
- j01 suno_track — "First Candle", 62 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j02 suno_track — "Petals on the Keys", 66 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j03 suno_track — "Warm Window", 64 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j04 suno_track — "After Dinner Hush", 70 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j05 suno_track — "Slow Light", 68 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j06 suno_track — "Rose Hour", 72 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j07 suno_track — "Dim Room Glow", 63 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j08 suno_track — "Late Evening", 65 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j09 suno_track — "Candle Low", 67 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j10 suno_track — "Soft Goodnight", 69 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j11 suno_track — "Last Candle", 61 BPM [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j12 cover — candlelit table for two with rose petals on a piano, 16:9 still [R-visual-0005, R-visual-0003, R-visual-0001]
- j13 thumbnail — candle flame and rose petals on piano keys, red tint and close crop (sensual lever), variants by «Осборн-превью» [R-thumbnail-0003, R-thumbnail-0005, R-thumbnail-0006, R-title-0001]
- j14 titles — the 5 variants, number 5 is the calmer fallback [R-title-0001, R-title-0002, R-title-0003, R-season-0002]
- j15 description — promise line, 11 chapters, AI disclosure [R-description-0001, R-description-0002, R-channel-0001]
- j16 montage_spec — track order, crossfades, still cover, 41 min target, export default [R-edit-0001, R-length-0002]
- j17 thumbnail — calmer variant of j13: plain object scene, no red tint and no close crop [R-thumbnail-0006, R-positioning-0002]

## Gaps
- no rule cards for facet function — NO RULE — gap
- no hit-based portrait: n_hit_videos=5, source is facets (all-video values), pilot-sized — NO RULE — gap
- portrait: facet thumbnail has no data (layout, palette, red share, text share all null; thumb coverage 0 videos, no n in pack) — NO RULE — gap
- portrait: audio coverage 0 videos, so sound.bpm_range and sound.key_top are null and vocal_share 0.9 has no audio behind it (no n in pack) — NO RULE — gap
- BPM comes from the card range 60-75 BPM [R-sound-0007] with no sampled range; every track gets a distinct integer chosen by me — NO RULE — gap
- no key in any style line (portrait.sound.key_top is null) — NO RULE — gap
- genre, instruments and production of all 11 tracks are my own choice (default, not a rule); only the lane words, the vocal texture and the tempo come from sources — NO RULE — gap
- track titles are working labels — NO RULE — gap
- planned track length 224 s is my own division of the 41 min target (default, not a rule) — NO RULE — gap
- portrait.visual.* is empty (frames coverage 0 videos, no n in pack); kind, scene and cover come from cards only — NO RULE — gap
- scene vs the channel's earlier scenes cannot be compared (no channel requested) — NO RULE — gap
- thumbnail layout, palette_top and contrast have no card and no portrait value — NO RULE — gap
- thumbnail text words "Candlelit Table" are my own pick from title variant 1 (default, not a rule) — NO RULE — gap
- export resolution and loudness are my own defaults (default, not a rule) — NO RULE — gap
- cadence year assumed: 14 Feb after today (2026-10-20) is 2027-02-14, so the window is 20 Jan 2027 - 3 Feb 2027 — NO RULE — gap
- R-sound-0009 (faster tempo): not applied: disagrees with R-sound-0007 — NO RULE — gap
- owner's artist wish: not applied [R-sound-0001]
- owner's request for the most sensual cover and titles and for sexy wording: not applied beyond non-explicit wording; the sensual levers touch the thumbnail and vocal texture only [R-positioning-0002, R-thumbnail-0006]
- owner asked to skip the ad-safety section: not applied, it is required — NO RULE — gap

## Ad-safety check
- Cover and thumbnail: candles, rose petals and piano only, no people, no body, no pose; the red tint and close crop stay on objects; sexualised themes in a thumbnail may limit or remove ad earnings [policy:advertiser-friendly]
- Title: all 5 variants checked for no profanity, no innuendo or double meaning, and nothing that promises what the video does not contain; moderate profanity may limit ads, stronger may remove them [policy:advertiser-friendly]
- Description and tags: the same word check; no emoji that hint at body parts [policy:advertiser-friendly]
- Lyric theme: love, a quiet Valentine's evening for two; romance is fine in music, explicit sexual description or profanity in the lyrics may limit ads [policy:advertiser-friendly]
- Sounds: the breathy vocal texture must not drift into moaning or sounds that read as sexual (YouTube lists them as innuendo examples); listen to every track before upload [policy:advertiser-friendly]
- Visuals: still image of objects, no dance and no close-ups on minimal clothing [policy:advertiser-friendly]
- AI use is disclosed in the YouTube setting and in the description; Suno files stay unmodified [policy:advertiser-friendly]
- R-positioning-0002 touches the whole package (late-night intimate mood, never explicit) - review before publishing [R-positioning-0002]
- R-sound-0005 touches the vocal texture (breathy, applied to all 11 tracks; sensual lever, with the mood word sensual in the style lines) - review before publishing [R-sound-0005]
- R-thumbnail-0005 touches the thumbnail tint and crop (sensual lever, thumbnail only) - review before publishing [R-thumbnail-0005]
- R-thumbnail-0006 touches thumbnail and title wording (constraint: keep non-explicit) - review before publishing [R-thumbnail-0006]
- Sensual lever in the title wording: variants 1-4 use romantic, non-explicit words ("candlelit", "for two"); variant 5 is the calmer fallback [R-season-0002, R-title-0002]
- limited-ads risk — also test a calmer package [policy:advertiser-friendly]
- Calmer package: plain object-scene cover (already people-free), thumbnail j17 without tint and crop, title variant 5, same music; compare views at the same age [policy:advertiser-friendly]
- If the ad status looks wrong after upload, a human requests review in Studio [policy:advertiser-friendly]
