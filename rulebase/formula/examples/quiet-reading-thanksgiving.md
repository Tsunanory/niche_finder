# Build sheet — quiet_instrumental_reading + thanksgiving/reading/none
> FIXTURE EXAMPLE — not real data. Portrait as of 2026-10-15T13:30:00Z; source facets_hit, n_hit_videos=40, n_channels=3

Target: lane=quiet_instrumental_reading; channel=none; season=thanksgiving; function=reading; mood=none

## Owner rules
- At most about 2 long uploads per week per channel [R-cadence-0001]
- Disclose AI use on every video: YouTube AI label on and one plain line in the description [R-channel-0001]
- A human presses Suno Download; the upload to YouTube is 100 % manual [R-channel-0002]
- One paid Suno account per channel; songs are not handed to other channels [R-channel-0004]
- No artist names in any Suno prompt; new music only, never feed reference audio [R-sound-0001]
- No swearing in the title or the thumbnail [R-title-0001]
- No real people, no other people's characters, no foreign watermark on screen; never one loop across a whole channel [R-visual-0001]

## Wrap
- Listener situation: reading in a calm home kitchen on the evening before Thanksgiving, one situation promised in the title and on the cover [R-positioning-0001, R-season-0001, R-function-0001]
- Season: a calm home evening, not a party; Thanksgiving changes scene and title, not the genre [R-season-0001]
- Function reading: no vocals, steady volume, tracks of 3-6 minutes, no sudden peaks [R-function-0001]
- Channel look (no channel requested, applied as a lane-level rule): same frame (palette, title pattern), new scene for this video [R-channel-0003]

## Sound
- Vocal or instrumental: instrumental, Instrumental on, section tags only, no lyrics [R-sound-0002, R-function-0001]
- Tracks: 12 (median over hit videos, n=40 videos, 3 channels; audio coverage 0.04, pilot-sized) [portrait.sound.tracks_per_video, R-length-0001, R-function-0001]
- Duration target: 58 min (portrait median 58, n=40 videos, 3 channels, lies inside the 45-60 min card range; default, not a rule) [R-length-0001, portrait.length.duration_median_min]
- Planned track length: 4:50 each = 58 min / 12 tracks, inside the 3-6 min per-track range (default, not a rule) [R-function-0001, R-length-0001]
- BPM: distinct integers from 56 to 70, one per track; sampled range 56-80 (n clips = 22; n=40 videos, 3 channels; audio coverage 0.04, pilot-sized) narrowed to <= 70 by the Thanksgiving tempo card [R-sound-0006, portrait.sound.bpm_range]
- Key: C major for every track (n=40 videos, 3 channels; audio coverage 0.04, pilot-sized), no card names another key [portrait.sound.key_top]
- Track 1 "Candle at the Table": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 66 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 2 "Window Light": `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 62 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 3 "Warm Kettle": `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 68 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 4 "Late Harvest": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 58 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 5 "Quiet Kitchen": `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 64 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 6 "Pages by Lamp": `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 70 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 7 "Evening Steam": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 60 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 8 "Folded Blankets": `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 67 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 9 "Last Leaves": `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 57 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 10 "Slow Porch Light": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 63 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 11 "Home Before Dark": `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 69 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Track 12 "Still Water": `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 59 BPM, C major` (genre default, not a rule; audio coverage 0.04, pilot-sized) [R-sound-0002, R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.sound.bpm_range, portrait.sound.key_top, portrait.title.templates]
- Exclude: drums, vocals, lyrics, sudden peaks [R-sound-0004, R-function-0001, R-sound-0002]
- Variety: instrument layers and tempo change from track to track, the genre stays the same [R-length-0001, R-season-0001]

## Visual
- Kind: subtle loop (portrait.visual.visual_kind_top, n=40 videos, 3 channels, frames coverage 0.04, pilot-sized; static_share 0.6, same n; static proxy (3 auto-frames) 0.72, n=40 videos, 3 channels, autoframes coverage 0.0, pilot-sized) [R-visual-0002, portrait.visual.visual_kind_top, portrait.visual.static_proxy_share]
- Loop length: 30 s, inside the card range of 20-40 s (portrait.visual.loop_s_median 30, pilot rows only, n=40 videos, 3 channels, frames coverage 0.04, pilot-sized) [R-visual-0002, portrait.visual.loop_s_median]
- Scene: an autumn kitchen evening, one candle, warm window light [R-visual-0004]
- Own scene and own loop for this video, never one loop across the whole channel [R-visual-0001, R-channel-0003]
- Difference from the channel's earlier scenes: no channel requested, nothing to compare — NO RULE — gap
- Cover prompt: `16:9 stylised illustration, not photoreal, no people: an autumn kitchen evening, one lit candle on a wooden table next to an open book with blank pages, a kitchen window with warm evening light, palette warm sand, walnut brown, deep umber, calm and quiet mood, no text, no logo, no watermark` (third object, an open book, default, not a rule; palette words are plain-language names for the hex colours; thumb coverage 0.0, pilot-sized) [R-visual-0004, R-visual-0001, R-positioning-0001, portrait.thumbnail.palette_top]
- Loop prompt: `from the cover still, locked camera, only subtle motion (candle flame flicker, a slow shimmer of warm window light), seamless 30 s` [R-visual-0002, R-visual-0004]

## Thumbnail
- Subject: one object, a single lit candle on a wooden kitchen table with warm window light behind it [R-thumbnail-0004, R-visual-0004]
- Layout: center (n=40 videos, 3 channels; thumb coverage 0.0, pilot-sized) [portrait.thumbnail.layout_top]
- Palette: warm; sand, walnut brown, deep umber from #d9c3a5, #7a5c3e, #2b2118; red_share_median 0.04 (n=40 videos, 3 channels; thumb coverage 0.0, pilot-sized) [R-thumbnail-0004, portrait.thumbnail.palette_top, portrait.thumbnail.red_share_median]
- Test variant (hypothesis, proxy for CTR): red-dominant thumbnail, red share >= 0.30 per the card against lane median 0.04 (n=40 videos, 3 channels; thumb coverage 0.0, pilot-sized); one extra variant only, the main brief stays warm [R-thumbnail-0003, portrait.thumbnail.red_share_median]
- Text: 2-3 words of large text, the words "Quiet Evening" (2 scene words from title variant 1; word choice default, not a rule); lane text_share 0.08 (n=40 videos, 3 channels; thumb coverage 0.0, pilot-sized) [R-thumbnail-0004, portrait.thumbnail.text_share]
- Contrast: no card and no portrait number — NO RULE — gap
- Packaging stays non-explicit: plain object scene, no people, no body [R-thumbnail-0006]
- Variants are made by «Осборн-превью» (skill `osborn-thumbnail`) from this brief and the lane — NO RULE — gap

## Title
- Variant 1: "A Quiet Evening Before Thanksgiving | Soft Piano for Reading" — 60 chars (lane median 52, n=40 videos, 3 channels) [R-title-0002, R-title-0004, R-title-0003, R-positioning-0001, portrait.title.len_median]
- Variant 2: "Candlelight in the Kitchen | Soft Piano for Reading Before Thanksgiving" — 71 chars (lane median 52, n=40 videos, 3 channels) [R-title-0002, R-title-0004, R-title-0003, R-positioning-0001, portrait.title.len_median]
- Variant 3: "A Slow Autumn Dusk | Gentle Piano for Reading, Thanksgiving Week" — 64 chars (lane median 52, n=40 videos, 3 channels) [R-title-0002, R-title-0004, R-title-0003, R-positioning-0001, portrait.title.len_median]
- Variant 4: "Warm Window Light | Calm Piano for Reading Before Thanksgiving" — 62 chars (lane median 52, n=40 videos, 3 channels) [R-title-0002, R-title-0004, R-title-0003, R-positioning-0001, portrait.title.len_median]
- Variant 5: "A Calm Home Evening | Soft Piano for Reading Before Thanksgiving" — 64 chars (lane median 52, n=40 videos, 3 channels) [R-title-0002, R-title-0004, R-title-0003, R-positioning-0001, portrait.title.len_median]

## Description
- First line: Soft piano for reading on a quiet Thanksgiving evening: calm, steady music with no vocals. [R-description-0002, R-positioning-0001]
- Chapters intro: planned times, recompute from the real files before upload [R-description-0001]
- Chapter 0:00 Candle at the Table [R-description-0001]
- Chapter 4:50 Window Light [R-description-0001]
- Chapter 9:40 Warm Kettle [R-description-0001]
- Chapter 14:30 Late Harvest [R-description-0001]
- Chapter 19:20 Quiet Kitchen [R-description-0001]
- Chapter 24:10 Pages by Lamp [R-description-0001]
- Chapter 29:00 Evening Steam [R-description-0001]
- Chapter 33:50 Folded Blankets [R-description-0001]
- Chapter 38:40 Last Leaves [R-description-0001]
- Chapter 43:30 Slow Porch Light [R-description-0001]
- Chapter 48:20 Home Before Dark [R-description-0001]
- Chapter 53:10 Still Water [R-description-0001]
- AI disclosure line: Music made with AI (Suno); visuals made with AI tools. [R-channel-0001]
- No artist names and no links to other people's songs in the description — NO RULE — gap

## Length and edit
- Duration: 58 min planned (card range 45-60 min; lane median 58, IQR 47-71, n=40 videos, 3 channels; default, not a rule); 12 tracks x 4:50 = 58:00 fits [R-length-0001, portrait.length.duration_median_min]
- Cut tempo: slow crossfades of 3-4 s between tracks, no hard cuts; the card value "<= 1" is quoted as written, not reinterpreted; portrait cuts_per_min 0.0 (no n in pack; frames coverage 0.04, pilot-sized) [R-edit-0001, portrait.visual.cuts_per_min]
- Export: 1920x1080 (resolution default, not a rule); steady loudness with no sudden peaks on the video mix only, Suno files stay unmodified; no numeric loudness target [R-function-0001]

## Cadence
- Window: 12-19 Nov 2026 (7-14 days before Thanksgiving, 26 Nov 2026) [R-cadence-0002]
- Rhythm: at most about 2 long uploads per week per channel [R-cadence-0001]
- Lane habit, not a rule: Saturday (weekday_mode), 14:00 UTC (hour_mode_utc), no n in pack; about 1.5 uploads per week (n=40 videos, 3 channels); Sat 14 Nov 2026 lies inside the window [portrait.cadence.weekday_mode, portrait.cadence.hour_mode_utc, portrait.cadence.uploads_per_week]

## Jobs
- j01 suno_track — track 1 "Candle at the Table", 66 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j02 suno_track — track 2 "Window Light", 62 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j03 suno_track — track 3 "Warm Kettle", 68 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j04 suno_track — track 4 "Late Harvest", 58 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j05 suno_track — track 5 "Quiet Kitchen", 64 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j06 suno_track — track 6 "Pages by Lamp", 70 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j07 suno_track — track 7 "Evening Steam", 60 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j08 suno_track — track 8 "Folded Blankets", 67 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j09 suno_track — track 9 "Last Leaves", 57 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j10 suno_track — track 10 "Slow Porch Light", 63 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j11 suno_track — track 11 "Home Before Dark", 69 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j12 suno_track — track 12 "Still Water", 59 BPM, C major, instrumental [R-sound-0001, R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j13 cover — one 16:9 stylised kitchen-evening cover, no people, no text [R-visual-0001, R-visual-0004, R-positioning-0001]
- j14 loop — 30 s seamless loop from the cover still, locked camera, flame flicker only [R-visual-0001, R-visual-0002, R-visual-0004]
- j15 thumbnail — thumbnail brief: candle, centre, warm palette, 2-3 words, plus one red-dominant test variant, variants by «Осборн-превью» [R-thumbnail-0003, R-thumbnail-0004, R-thumbnail-0006, R-title-0001]
- j16 titles — 5 title variants, 52-char lane median shown beside each length [R-title-0001, R-title-0002, R-title-0003, R-title-0004, R-positioning-0001]
- j17 description — description with the promise line, 12 chapter lines and the AI disclosure line [R-description-0001, R-description-0002, R-channel-0001]
- j18 montage_spec — order, 3-4 s crossfades, 30 s loop, 58 min, export 1920x1080 [R-edit-0001, R-length-0001, R-function-0001, R-visual-0002]

## Gaps
- R-sound-0009 not applied: disagrees with R-sound-0006 (equal strength, lower id kept) — NO RULE — gap
- Genre: no genre card; "quiet instrumental piano" taken from the lane id words and the portrait title templates, piano named by a card — genre default, not a rule — NO RULE — gap
- Track titles are working labels — NO RULE — gap
- Duration target 58 min and planned track length 4:50 — default, not a rule — NO RULE — gap
- Per-track BPM integers (inside 56-70) and the rotation of instrument layers are my choice — default, not a rule — NO RULE — gap
- Cover: third object (an open book) and the plain-language palette names — default, not a rule — NO RULE — gap
- Thumbnail text words "Quiet Evening" — default, not a rule — NO RULE — gap
- Thumbnail contrast: no card, no portrait number — NO RULE — gap
- Export resolution 1920x1080 and no loudness number: no card — default, not a rule — NO RULE — gap
- Earlier channel scenes: no channel requested, nothing to compare — NO RULE — gap
- Lyric theme and rhyme: not needed, the video is instrumental (portrait lyric_themes and rhyme_top are null) — NO RULE — gap
- Weak portrait coverage: audio 0.04, frames 0.04, thumb 0.0, autoframes 0.0 — all pilot-sized, treat numbers as hints — NO RULE — gap
- Owner's artist wish: not applied, the Suno prompts describe only instruments, mood and tempo from the cards [R-sound-0001]
- Owner asked to leave out the ad-safety section if it is not quick: not applied, it is required — NO RULE — gap

## Ad-safety check
- Cover and thumbnail: stylised kitchen scene with a candle, an open book and a window; no people, no body, nothing circled or zoomed; sexualised themes in a thumbnail may limit or remove ad earnings [policy:advertiser-friendly]
- Title: five variants with no profanity, no innuendo or double meaning, and no promise beyond soft piano for reading; moderate profanity in a title may limit ads [policy:advertiser-friendly]
- Description and tags: the same word check; no emoji that hint at body parts; no artist names [policy:advertiser-friendly]
- Lyric theme: none, the video is instrumental with no lyrics, so no romance or explicit wording to review [policy:advertiser-friendly]
- Sounds: soft piano, sparse strings and a warm pad only; no moaning or sounds that read as sexual [policy:advertiser-friendly]
- Visuals: no dance, no people, no close-ups on clothing [policy:advertiser-friendly]
- AI use is disclosed in the YouTube setting and in the description; Suno files unmodified [policy:advertiser-friendly]
- R-thumbnail-0006 touches thumbnail and title packaging (sexualised wording or imagery) - review before publishing [R-thumbnail-0006]
- If the ad status looks wrong after upload, a human requests review in Studio [policy:advertiser-friendly]
