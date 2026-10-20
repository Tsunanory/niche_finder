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
- Season: Thanksgiving is a calm home evening, not a party; the season changes scene, title and tempo, not the genre [R-season-0001, R-visual-0004, R-title-0004, R-sound-0006]
- Function: reading means no vocals, steady volume, tracks of 3-6 minutes, no sudden peaks [R-function-0001]
- Positioning: one concrete listener situation in the title and on the cover, here a calm Thanksgiving-week evening of reading at home [R-positioning-0001]
- Channel (no channel requested, card used as a lane-level rule): keep the look consistent (palette, title pattern), give this video its own scene [R-channel-0003]

## Sound
- Vocal or instrumental: instrumental, Instrumental on, section tags only, no lyrics, no vocals (portrait vocal_label instrumental, vocal_share 0.05, all-video value, no n in pack; audio coverage 8 videos, pilot-sized) [R-sound-0002, R-function-0001, portrait.sound.vocal_label]
- Tracks: 11 (portrait.sound.tracks_per_video, n=120 videos, 4 channels, all-video value; audio coverage 8 videos, pilot-sized); fits the 45-60 minute card and the 3-6 minute tracks [portrait.sound.tracks_per_video, R-length-0001, R-function-0001]
- Planned track length: 5:16 for tracks 1-10 and 5:20 for track 11 (58 min / 11 tracks, inside the 3-6 minute range of the card; planned length default, not a rule) [R-function-0001, R-length-0001]
- BPM: distinct integers 56-70, one per track; sampled lane range 56-80 (n=40 videos, 3 channels; bpm_n_clips = 30, all-video value; audio coverage 8 videos, pilot-sized), narrowed to <= 70 by the Thanksgiving card [R-sound-0006, portrait.sound.bpm_range]
- Key: C major for every track (n=40 videos, 3 channels; audio coverage 8 videos, pilot-sized); no card names another key [portrait.sound.key_top]
- Mood: calm, lane habit (top entry of portrait.axes.mood, 0.6; no mood requested, no n in pack) [portrait.axes.mood]
- Track 1 "Kitchen Candle" (genre default, not a rule): `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 66 BPM, C major` [R-sound-0004, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 2 "Window Glow" (genre default, not a rule): `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 62 BPM, C major` [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 3 "Before the Oven Timer" (genre default, not a rule): `quiet instrumental piano, calm, warm acoustic pad, soft piano lead, instrumental, steady volume, 58 BPM, C major` [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 4 "Autumn Table" (genre default, not a rule): `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 64 BPM, C major` [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 5 "Quiet Pantry" (genre default, not a rule): `quiet instrumental piano, calm, sparse strings, soft piano lead, instrumental, steady volume, 60 BPM, C major` [R-sound-0004, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 6 "Folded Napkins" (genre default, not a rule): `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 68 BPM, C major` [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 7 "Late Pie Light" (genre default, not a rule): `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 57 BPM, C major` [R-sound-0004, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 8 "Open Window Air" (genre default, not a rule): `quiet instrumental piano, calm, warm acoustic pad, soft piano lead, sparse strings, instrumental, steady volume, 63 BPM, C major` [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 9 "Slow Evening" (genre default, not a rule): `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 59 BPM, C major` [R-sound-0004, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 10 "Last Candle" (genre default, not a rule): `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 67 BPM, C major` [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 11 "Warm Till Morning" (genre default, not a rule): `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 61 BPM, C major` [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002, portrait.title.templates, portrait.axes.mood, portrait.sound.bpm_range, portrait.sound.key_top]
- Exclude: drums, vocals, lyrics, sudden peaks [R-sound-0004, R-function-0001, R-sound-0002]
- Variety: instrument focus and tempo change from track to track, the genre stays the same [R-season-0001, R-sound-0006]

## Visual
- Kind: subtle loop (portrait.visual.visual_kind_top, n=40 videos, 3 channels; frames coverage 8 videos, pilot-sized; static proxy (3 auto-frames) 0.72, n=40 videos, 3 channels, autoframes coverage 60 videos; static_share 0.6 not used, the card and visual_kind_top agree) [R-visual-0002, portrait.visual.visual_kind_top]
- Loop length: 30 s (portrait.visual.loop_s_median, pilot rows only, n=120 videos, 4 channels, all-video value; inside the 20-40 s of the card) [R-visual-0002, portrait.visual.loop_s_median]
- Scene: an autumn kitchen evening, one candle, warm window light; made for this Thanksgiving video only, not one loop for the whole channel [R-visual-0004, R-visual-0001]
- Difference from the channel's earlier scenes: NO RULE — gap (no channel requested, no earlier scenes to compare)
- Cover prompt: `16:9 stylised illustration, not photoreal, no people: an autumn kitchen evening, one lit candle, one window with warm evening light, palette warm sand #d9c3a5, walnut brown #7a5c3e, deep umber #2b2118, no text, no watermark, no brand or artist names` (palette_top: no n in pack, all-video value, thumb coverage 60 videos) [R-visual-0004, R-visual-0001, portrait.thumbnail.palette_top]
- Loop prompt: `from the cover still, locked camera, only subtle motion (named: candle flame flicker), seamless 30 s` [R-visual-0002, portrait.visual.loop_s_median]

## Thumbnail
- Subject: one object, a lit candle with warm window light behind it [R-thumbnail-0004, R-visual-0004]
- Layout: center (portrait.thumbnail.layout_top, n=40 videos, 3 channels; thumb coverage 60 videos) [portrait.thumbnail.layout_top]
- Palette: warm sand #d9c3a5, walnut brown #7a5c3e, deep umber #2b2118 (palette_top, no n in pack, all-video value); red_share_median 0.04 (n=40 videos, 3 channels), so the main brief stays warm brown, not red-dominant [R-thumbnail-0004, portrait.thumbnail.palette_top, portrait.thumbnail.red_share_median]
- Test variant (hypothesis, proxy for CTR): a red-dominant thumbnail, red share >= 0.30 per the card against portrait red_share_median 0.04 (n=40 videos, 3 channels); shown next to the main brief, it does not replace it [R-thumbnail-0003, portrait.thumbnail.red_share_median]
- Text: 2-3 words of large text, here "Quiet Evening" (2 scene words from title variant 1; words default, not a rule); portrait text_share 0.08 (n=40 videos, 3 channels) [R-thumbnail-0004, portrait.thumbnail.text_share]
- Contrast: NO RULE — gap (no card and no portrait key for contrast)
- Constraints: no swearing, non-explicit packaging, no real people, no foreign watermark [R-title-0001, R-thumbnail-0006, R-visual-0001]
- Variants are made by «Осборн-превью» (skill `osborn-thumbnail`) from this brief and the lane — NO RULE — gap

## Title
- Variant 1: "A Quiet Evening Before Thanksgiving | Piano for Reading" — 55 characters vs lane median 52 (n=40 videos, 3 channels) [R-title-0002, R-title-0004, R-title-0003, R-title-0001, portrait.title.len_median, portrait.title.templates]
- Variant 2: "Candlelight in the Kitchen | Thanksgiving Piano for Reading" — 59 characters vs lane median 52 (n=40 videos, 3 channels) [R-title-0002, R-title-0004, R-title-0003, R-title-0001, portrait.title.len_median, portrait.title.templates]
- Variant 3: "A Slow Kitchen Hour | Thanksgiving Piano for Reading" — 52 characters vs lane median 52 (n=40 videos, 3 channels) [R-title-0002, R-title-0004, R-title-0003, R-title-0001, portrait.title.len_median, portrait.title.templates]
- Variant 4: "Warm Window Light | Thanksgiving Week Piano for Reading" — 55 characters vs lane median 52 (n=40 videos, 3 channels) [R-title-0002, R-title-0004, R-title-0003, R-title-0001, portrait.title.len_median, portrait.title.templates]
- Variant 5: "One Candle, One Window | Piano for Thanksgiving Evening" — 55 characters vs lane median 52 (n=40 videos, 3 channels) [R-title-0002, R-title-0004, R-title-0003, R-title-0001, portrait.title.len_median, portrait.title.templates]

## Description
- Promise: "A calm Thanksgiving-week evening for reading: soft piano, one candle, nothing to rush." [R-description-0002, R-positioning-0001]
- Chapters: planned times, recompute from the real files before upload (cumulative planned track lengths, default, not a rule) [R-description-0001]
- 0:00 Kitchen Candle [R-description-0001]
- 5:16 Window Glow [R-description-0001]
- 10:32 Before the Oven Timer [R-description-0001]
- 15:48 Autumn Table [R-description-0001]
- 21:04 Quiet Pantry [R-description-0001]
- 26:20 Folded Napkins [R-description-0001]
- 31:36 Late Pie Light [R-description-0001]
- 36:52 Open Window Air [R-description-0001]
- 42:08 Slow Evening [R-description-0001]
- 47:24 Last Candle [R-description-0001]
- 52:40 Warm Till Morning [R-description-0001]
- AI disclosure: "Music made with AI (Suno); visuals made with AI tools." [R-channel-0001]
- No artist names and no links to other people's songs in the description — NO RULE — gap

## Length and edit
- Duration target: 58 min (portrait.length.duration_median_min, n=40 videos, 3 channels; inside the 45-60 min of the card; lane IQR 47-71 min, no n in pack); 11 tracks of 5:16 to 5:20 fit it [R-length-0001, portrait.length.duration_median_min]
- Cut tempo: "Slow crossfades of 3-4 s between tracks, no hard cuts", card value "<= 1" quoted as written; portrait cuts_per_min 0.0 (all-video value, no n in pack; frames coverage 8 videos, pilot-sized) [R-edit-0001, portrait.visual.cuts_per_min]
- Export: 1920x1080 and -14 LUFS on the video mix only (resolution and loudness numbers default, not a rule), steady volume and no sudden peaks, the original Suno files stay unmodified [R-function-0001]

## Cadence
- Window: 12-19 Nov 2026, from the card "Publish 7-14 days before Thanksgiving (26 Nov 2026)", which names the date [R-cadence-0002]
- Rhythm: at most about 2 long uploads per week per channel [R-cadence-0001]
- Lane habit: Sat at 14:00 UTC (weekday_mode, hour_mode_utc, no n in pack), 1.5 uploads per week (n=40 videos, 3 channels); Sat 14 Nov 2026 falls inside the window; lane habit, not a rule [portrait.cadence.weekday_mode, portrait.cadence.hour_mode_utc, portrait.cadence.uploads_per_week]

## Jobs
- j01 suno_track — track 1 "Kitchen Candle", 66 BPM, piano and strings [R-sound-0004, R-function-0001, R-sound-0002]
- j02 suno_track — track 2 "Window Glow", 62 BPM, piano and warm pad [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002]
- j03 suno_track — track 3 "Before the Oven Timer", 58 BPM, pad in front [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002]
- j04 suno_track — track 4 "Autumn Table", 64 BPM, piano, strings and pad [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002]
- j05 suno_track — track 5 "Quiet Pantry", 60 BPM, strings in front [R-sound-0004, R-function-0001, R-sound-0002]
- j06 suno_track — track 6 "Folded Napkins", 68 BPM, piano and warm pad [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002]
- j07 suno_track — track 7 "Late Pie Light", 57 BPM, piano and strings [R-sound-0004, R-function-0001, R-sound-0002]
- j08 suno_track — track 8 "Open Window Air", 63 BPM, pad in front [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002]
- j09 suno_track — track 9 "Slow Evening", 59 BPM, piano and strings [R-sound-0004, R-function-0001, R-sound-0002]
- j10 suno_track — track 10 "Last Candle", 67 BPM, piano and warm pad [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002]
- j11 suno_track — track 11 "Warm Till Morning", 61 BPM, piano, strings and pad [R-sound-0004, R-sound-0006, R-function-0001, R-sound-0002]
- j12 cover — 16:9 stylised autumn kitchen evening with one candle and a warm window [R-visual-0004, R-visual-0001]
- j13 loop — 30 s seamless candle-flame loop from the cover still, after j12 [R-visual-0002]
- j14 thumbnail — main brief: one candle, warm brown palette, text "Quiet Evening" [R-thumbnail-0004, R-visual-0004, R-title-0001, R-thumbnail-0006]
- j15 thumbnail — red-dominant test variant of j14, hypothesis, proxy for CTR [R-thumbnail-0003]
- j16 titles — 5 numbered title variants [R-title-0002, R-title-0004, R-title-0003, R-title-0001]
- j17 description — promise, chapters 0:00 to 52:40, AI disclosure, after j01-j11 [R-description-0001, R-description-0002, R-channel-0001]
- j18 montage_spec — track order, crossfades, loop, duration, export, after j01-j11 and j13 [R-edit-0001, R-length-0001, R-visual-0002]

## Gaps
- conflict: R-sound-0009 dropped, R-sound-0006 kept (equal strength, lower id kept) — NO RULE — gap
- portrait: 22 leaves use facets, not facets_hit, because the hit-based n is too small: sound.vocal_label, sound.vocal_share, sound.bpm_n_clips, sound.tracks_per_video, visual.loop_s_median, visual.cuts_per_min, visual.animated_share, visual.persona_label, thumbnail.palette_top, thumbnail.reuse_inside, thumbnail.reuse_cross_group, title.year_share, ... — NO RULE — gap
- portrait: audio coverage 8 videos and frames coverage 8 videos, pilot-sized — NO RULE — gap
- owner's artist wish: not applied [R-sound-0001]
- owner asked to skip the ad-safety section: not applied, it is required — NO RULE — gap
- track titles are working labels — NO RULE — gap
- genre "quiet instrumental piano" is a default built from the lane id words and the piano card — NO RULE — gap
- planned track lengths and chapter times (58 min divided by 11 tracks) are default, not a rule — NO RULE — gap
- export resolution and loudness numbers are defaults — NO RULE — gap
- thumbnail contrast: no card and no portrait key — NO RULE — gap
- thumbnail text words "Quiet Evening" are a default taken from title variant 1 — NO RULE — gap
- portrait.thumbnail.text_share: the pack does not say whether it is a share of thumbnails or of area — NO RULE — gap
- earlier scenes of the channel: none to compare, no channel requested — NO RULE — gap
- thumbnail variants hand-off to «Осборн-превью» is a process step — NO RULE — gap
- description rule (no artist names, no links to other people's songs) comes from this skill only — NO RULE — gap

## Ad-safety check
- Cover and thumbnail: one candle and a window only, no body, no sexual pose or gesture, nothing circled or zoomed to hint at a body part; sexualised themes in a thumbnail may limit or remove ad earnings [policy:advertiser-friendly]
- Title: no profanity (moderate profanity in a title or thumbnail may limit ads, stronger may remove them), no innuendo or double meaning, nothing promised that the video does not contain (the five variants promise a calm evening, a candle, a window, piano for reading) [policy:advertiser-friendly]
- Description and tags: the same word check; no emoji that hint at body parts [policy:advertiser-friendly]
- Lyric theme: none, the video is instrumental with section tags only; romance, explicit sexual description and profanity are not used, because explicit lyrics may limit ads [policy:advertiser-friendly]
- Sounds: piano, strings and a warm pad only, no moaning or sounds that read as sexual [policy:advertiser-friendly]
- Visuals: a still kitchen scene with a candle, no people, no dance, no close-ups on minimal clothing [policy:advertiser-friendly]
- AI use is disclosed in the YouTube setting and in the description; the Suno files stay unmodified [policy:advertiser-friendly]
- R-thumbnail-0006 touches title and thumbnail packaging (keep it non-explicit) - review before publishing [R-thumbnail-0006]
- If the ad status looks wrong after upload, a human requests review in Studio [policy:advertiser-friendly]
