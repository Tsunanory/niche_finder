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
- Season: Thanksgiving is a calm home evening, not a party; the season changes scene (autumn kitchen evening), title (evening before the holiday) and tempo (slower), not the genre [R-season-0001, R-visual-0004, R-title-0004, R-sound-0006]
- Function: reading, no vocals, steady volume, tracks of 3-6 minutes, no sudden peaks [R-function-0001]
- Positioning: one concrete listener situation in the title and on the cover: reading at home on a calm evening before Thanksgiving [R-positioning-0001]
- Channel look (no channel given, lane-level card): keep the look consistent (palette, title pattern) but give this video its own scene [R-channel-0003]

## Sound
- Vocal or instrumental: instrumental, Instrumental on, section tags only, no lyrics, no vocals (portrait.sound.vocal_label instrumental, vocal_share 0.05, n=40 videos, 3 channels; audio coverage 8 of 190 videos (4.2%), pilot-sized) [R-sound-0002, R-function-0001, portrait.sound.vocal_label]
- Tracks: 11 (n=120 videos, 4 channels (all-video value); audio coverage 8 of 190 videos (4.2%), pilot-sized) [portrait.sound.tracks_per_video, R-length-0001]
- Planned track length: 5:16 each, 11 x 5:16 = 57:56 for the 58 min duration target, inside the 3-6 minute per-track range of R-function-0001 (planned length default, not a rule) [R-function-0001, R-length-0001]
- BPM: each track one distinct integer inside the overlap 56-70 of portrait.sound.bpm_range 56-80 (sampled range, n clips = 22, n=40 videos, 3 channels; audio coverage 8 of 190 videos (4.2%), pilot-sized) and the tempo card value "<= 70" [R-sound-0006, portrait.sound.bpm_range]
- Key: C major for every track (n=40 videos, 3 channels; audio coverage 8 of 190 videos (4.2%), pilot-sized); no card names another key [portrait.sound.key_top]
- Mood: calm (no mood requested; top entry of portrait.axes.mood, lane habit) [portrait.axes.mood]
- Track 1 "Kitchen Dusk": `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 66 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 2 "Candle Hour": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 60 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 3 "Warm Window": `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 68 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 4 "Turning Pages": `quiet instrumental piano, calm, warm acoustic pad, soft piano lead, instrumental, steady volume, 58 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 5 "Autumn Table": `quiet instrumental piano, calm, sparse strings, soft piano lead, instrumental, steady volume, 64 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 6 "Slow Evening": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 70 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 7 "Amber Light": `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 57 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 8 "Before the Guests": `quiet instrumental piano, calm, sparse strings, soft piano lead, instrumental, steady volume, 62 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 9 "Settled Home": `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 67 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 10 "Last Page": `quiet instrumental piano, calm, warm acoustic pad, soft piano lead, sparse strings, instrumental, steady volume, 56 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 11 "Goodnight Candle": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 63 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0002, R-function-0001, R-sound-0006, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Exclude: drums [R-sound-0004]

## Visual
- Kind: subtle loop (card; portrait.visual.visual_kind_top subtle_loop, n=40 videos, 3 channels, frames coverage 8 of 190 videos (4.2%), pilot-sized; static_share 0.6; static proxy (3 auto-frames) 0.72, autoframes coverage 60 of 190 videos (31.6%)) [R-visual-0002, portrait.visual.visual_kind_top, portrait.visual.static_proxy_share]
- Loop length: 30 s, inside the card range 20-40 s; portrait.visual.loop_s_median 30 (n=120 videos, 4 channels (all-video value), pilot rows only; frames coverage 8 of 190 videos (4.2%), pilot-sized) [R-visual-0002, portrait.visual.loop_s_median]
- Scene: an autumn kitchen evening before Thanksgiving, one lit candle, warm window light, an open book on the table [R-visual-0004, R-season-0001]
- Scene difference from the channel's earlier scenes: no channel given and no earlier scenes to compare — NO RULE — gap
- Cover prompt: `16:9 stylised illustration, no people, no text on screen, no watermark. An autumn kitchen evening before Thanksgiving: a lit candle, a window with warm evening light, an open book on the table. Palette #d9c3a5, #7a5c3e, #2b2118.` (open-book object default, not a rule) [R-visual-0004, R-visual-0001, portrait.thumbnail.palette_top]
- Loop prompt: `from the cover still, locked camera, only subtle motion (candle flame, soft shift of the window light), seamless 30 s` [R-visual-0002, R-visual-0004, portrait.visual.loop_s_median]

## Thumbnail
- Subject: one object, a lit candle on a kitchen table [R-thumbnail-0004, R-visual-0004]
- Layout: center (n=40 videos, 3 channels; thumb coverage 60 of 190 videos (31.6%)) [portrait.thumbnail.layout_top]
- Palette: warm palette with #d9c3a5, #7a5c3e, #2b2118; red_share_median 0.04 (n=40 videos, 3 channels), so the main brief stays low-red [R-thumbnail-0004, portrait.thumbnail.palette_top, portrait.thumbnail.red_share_median]
- Text: 2-3 words of large text, here "Quiet Evening" taken from the first title variant (words default, not a rule); portrait text_share 0.08 (n=40 videos, 3 channels) [R-thumbnail-0004, portrait.thumbnail.text_share]
- Contrast: NO RULE — gap
- Test variant (hypothesis, proxy for CTR): red-dominant thumbnail, card value ">= 0.30" against portrait red_share_median 0.04 (n=40 videos, 3 channels); the main brief keeps the portrait number [R-thumbnail-0003, portrait.thumbnail.red_share_median]
- Non-explicit packaging: no sexual pose or hint, no swearing on the thumbnail [R-thumbnail-0006, R-title-0001]
- Variants are made by «Осборн-превью» (skill `osborn-thumbnail`) from this brief and the lane — NO RULE — gap

## Title
- Variant 1: "A Quiet Evening Before Thanksgiving | Gentle Piano for Reading", length 62 (lane median 52, n=40 videos, 3 channels), evening moment, holiday named once, no year [R-title-0002, R-title-0003, R-title-0004, portrait.title.len_median]
- Variant 2: "Candlelit Kitchen on Thanksgiving Eve | Soft Piano for Reading", length 62 (lane median 52, n=40 videos, 3 channels), candle-in-the-kitchen moment, no year [R-title-0002, R-title-0003, R-title-0004, portrait.title.len_median]
- Variant 3: "A Calm Home Evening Before Thanksgiving | Quiet Piano for Reading", length 65 (lane median 52, n=40 videos, 3 channels), calm home evening, no year [R-title-0002, R-title-0003, R-season-0001, portrait.title.len_median]
- Variant 4: "Warm Window Light Before Thanksgiving | Soft Piano for Reading", length 62 (lane median 52, n=40 videos, 3 channels), window-light moment, no year [R-title-0002, R-title-0003, R-title-0004, portrait.title.len_median]
- Variant 5: "An Autumn Kitchen Evening Before Thanksgiving | Quiet Piano for Reading", length 71 (lane median 52, n=40 videos, 3 channels), autumn kitchen scene, no year [R-title-0002, R-title-0003, R-visual-0004, portrait.title.len_median]

## Description
- Promise line: "Quiet piano for reading on a calm Thanksgiving evening at home." [R-description-0002, R-positioning-0001]
- Chapters intro: planned times, recompute from the real files before upload [R-description-0001]
- 0:00 Kitchen Dusk [R-description-0001]
- 5:16 Candle Hour [R-description-0001]
- 10:32 Warm Window [R-description-0001]
- 15:48 Turning Pages [R-description-0001]
- 21:04 Autumn Table [R-description-0001]
- 26:20 Slow Evening [R-description-0001]
- 31:36 Amber Light [R-description-0001]
- 36:52 Before the Guests [R-description-0001]
- 42:08 Settled Home [R-description-0001]
- 47:24 Last Page [R-description-0001]
- 52:40 Goodnight Candle [R-description-0001]
- AI disclosure: "Music made with AI (Suno) and visuals made with AI tools." [R-channel-0001]
- No artist names and no links to other people's songs in the description [R-sound-0001]

## Length and edit
- Duration target: 58 min (portrait.length.duration_median_min, IQR 47-71 min, n=40 videos, 3 channels), inside the card range 45-60 min; 11 tracks x 5:16 = 57:56 fits (planned track length default, not a rule) [R-length-0001, portrait.length.duration_median_min]
- Cut tempo: crossfades of 3-4 s between tracks, no hard cuts; card value "<= 1" quoted as written; portrait cuts_per_min 0.0 (n=40 videos, 3 channels; frames coverage 8 of 190 videos (4.2%), pilot-sized) [R-edit-0001, portrait.visual.cuts_per_min]
- Export: 1920x1080 16:9, loudness of the video mix normalised to about -14 LUFS with steady volume and no sudden peaks, original Suno files stay unmodified (export values default, not a rule) [R-function-0001]

## Cadence
- Window: 12-19 Nov 2026, that is 7-14 days before Thanksgiving (26 Nov 2026) [R-cadence-0002]
- Rhythm: at most about 2 long uploads per week per channel [R-cadence-0001]
- Lane habit: Sat at 14 UTC, about 1.5 uploads per week (lane habit, not a rule; n=40 videos, 3 channels); Sat 14 Nov 2026 lies inside the window [portrait.cadence.weekday_mode, portrait.cadence.hour_mode_utc, portrait.cadence.uploads_per_week]

## Jobs
- j01 suno_track — Track 1 "Kitchen Dusk", 66 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j02 suno_track — Track 2 "Candle Hour", 60 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j03 suno_track — Track 3 "Warm Window", 68 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j04 suno_track — Track 4 "Turning Pages", 58 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j05 suno_track — Track 5 "Autumn Table", 64 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j06 suno_track — Track 6 "Slow Evening", 70 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j07 suno_track — Track 7 "Amber Light", 57 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j08 suno_track — Track 8 "Before the Guests", 62 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j09 suno_track — Track 9 "Settled Home", 67 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j10 suno_track — Track 10 "Last Page", 56 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j11 suno_track — Track 11 "Goodnight Candle", 63 BPM [R-sound-0004, R-sound-0002, R-sound-0006]
- j12 cover — autumn kitchen evening cover still [R-visual-0004, R-visual-0001]
- j13 loop — seamless 30 s subtle loop from the cover, depends on j12 [R-visual-0002, R-visual-0004]
- j14 thumbnail — main brief, one candle, warm low-red palette [R-thumbnail-0004, R-thumbnail-0006]
- j15 thumbnail — test variant, red-dominant (hypothesis, proxy for CTR), variant of j14 [R-thumbnail-0003]
- j16 titles — the 5 title variants [R-title-0002, R-title-0003, R-title-0004]
- j17 description — promise line, chapters, AI disclosure, depends on j01 to j11 [R-description-0001, R-description-0002, R-channel-0001]
- j18 montage_spec — track order, crossfades, loop, duration, export, depends on j01 to j11 and j13 [R-edit-0001, R-length-0001, R-visual-0002]

## Gaps
- conflict: R-sound-0009 dropped, R-sound-0006 kept (equal strength, lower id kept) — NO RULE — gap
- portrait: 2 leaves use facets (all-video n=120 videos, 4 channels; hit-based n below 10 videos / 2 channels): sound.tracks_per_video, visual.loop_s_median — NO RULE — gap
- owner's artist wish: not applied [R-sound-0001]
- owner asked to leave out the ad-safety section if it is not quick: not applied, it is required — NO RULE — gap
- genre "quiet instrumental piano" is the lane id's own words, piano named by R-sound-0004 (genre default, not a rule) — NO RULE — gap
- track titles are working labels — NO RULE — gap
- planned track length 5:16 and export 1920x1080 / about -14 LUFS are my own values (default, not a rule) — NO RULE — gap
- cover object "open book" and thumbnail text words "Quiet Evening" are my own picks (default, not a rule) — NO RULE — gap
- scene difference from the channel's earlier scenes, no channel and nothing to compare — NO RULE — gap
- thumbnail contrast: no card and no portrait number — NO RULE — gap
- thumbnail variants hand-off to «Осборн-превью» is a process step no card covers — NO RULE — gap
- description line "no artist names, no links to other people's songs" is a skill check, the card only covers Suno prompts — NO RULE — gap

## Ad-safety check
- Cover and thumbnail: autumn kitchen scene and one candle, no people, no body, no sexual pose or gesture, nothing circled or zoomed to hint at a body part; sexualised themes in a thumbnail may limit or remove ad earnings [policy:advertiser-friendly]
- Title: no profanity (moderate profanity in a title or thumbnail may limit ads, stronger may remove them), no innuendo or double meaning, all 5 variants promise only reading piano that the video contains [policy:advertiser-friendly]
- Description and tags: the same word check; no emoji that hint at body parts [policy:advertiser-friendly]
- Lyric theme: none, instrumental with no lyrics, so no explicit or profane lyrics may limit ads [policy:advertiser-friendly]
- Sounds: soft piano, sparse strings and a warm acoustic pad only, no moaning or sounds that read as sexual [policy:advertiser-friendly]
- Visuals: a still kitchen scene with a candle flame loop, no dance and no close-ups on minimal clothing [policy:advertiser-friendly]
- AI use is disclosed in the YouTube setting and in the description; Suno files unmodified [policy:advertiser-friendly]
- R-thumbnail-0006 touches thumbnail and title packaging (sexualised wording may bring limited ads; this sheet keeps it non-explicit) - review before publishing [R-thumbnail-0006]
- If the ad status looks wrong after upload, a human requests review in Studio [policy:advertiser-friendly]
