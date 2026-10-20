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
- Season thanksgiving: a calm home evening, not a party; it changes scene and title, not the genre; slower tempo with a warm acoustic pad, an autumn kitchen evening scene, the holiday named once in the title [R-season-0001, R-sound-0006, R-visual-0004, R-title-0004]
- Function reading: no vocals, steady volume, tracks of 3-6 minutes, no sudden peaks [R-function-0001]
- Positioning: promise one concrete listener situation in the title and on the cover - reading on a quiet Thanksgiving evening in the kitchen [R-positioning-0001]
- Channel look (lane-level, no channel given): keep palette and title pattern consistent, give this video its own scene [R-channel-0003]

## Sound
- Vocal or instrumental: instrumental, Instrumental on, section tags only, no lyrics (portrait vocal_label instrumental, n=40 videos, 3 channels) [R-sound-0002, R-function-0001, portrait.sound.vocal_label]
- Tracks: 11 (all-video value, n=120 videos, 4 channels; hit n=4 videos, 1 channels) [portrait.sound.tracks_per_video, R-length-0001]
- BPM: 11 distinct integers inside 56-70 BPM, the overlap of the sampled range 56-80 (n=40 videos, 3 channels; sampled range, n clips = 22) and R-sound-0006 "<= 70"; audio coverage 8 of 190 videos (4.2%), pilot-sized [portrait.sound.bpm_range, R-sound-0006]
- Key: C major for every track (n=40 videos, 3 channels; audio coverage 8 of 190 videos (4.2%), pilot-sized) [portrait.sound.key_top]
- Planned track length: 5:16 per track (316 s = 58 min / 11 tracks, rounded; total 57:56; inside the 3-6 minutes per track of R-function-0001) (planned length default, not a rule) [R-function-0001, R-length-0001]
- Exclude: drums [R-sound-0004]
- Track 1 "Kettle Warm": `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 66 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 2 "Quiet Table": `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 62 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 3 "Candle Hour": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 58 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 4 "First Chapter": `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 68 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 5 "Steam on Glass": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 60 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 6 "Porch Dusk": `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 64 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 7 "Page Turn": `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 57 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 8 "Folded Blanket": `quiet instrumental piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 70 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 9 "Window Frost": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 59 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 10 "Last Candle": `quiet instrumental piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 65 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 11 "Soft Goodnight": `quiet instrumental piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 61 BPM, C major` (genre default, not a rule; mood: lane habit) [R-sound-0004, R-sound-0006, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]

## Visual
- Kind: subtle loop (portrait.visual.visual_kind_top, n=40 videos, 3 channels; frames coverage 8 of 190 videos (4.2%), pilot-sized; static proxy (3 auto-frames) 0.72, autoframes coverage 60 of 190 videos (31.6%)) [R-visual-0002, portrait.visual.visual_kind_top]
- Loop length: 30 s, inside the 20-40 s of R-visual-0002 (portrait.visual.loop_s_median, pilot rows only, frames coverage 8 of 190 videos (4.2%), pilot-sized; all-video value, n=120 videos, 4 channels) [R-visual-0002, portrait.visual.loop_s_median]
- Scene: an autumn kitchen evening, one candle, warm window light [R-visual-0004]
- Difference from the channel's earlier scenes: no channel given, no earlier scenes to compare — NO RULE — gap
- Cover prompt: `16:9 stylised illustration, an autumn kitchen evening, one lit candle on the table, a kitchen window with warm evening light, palette warm sand #d9c3a5, brown #7a5c3e, dark brown #2b2118, no people, no characters, no watermark, no text` (palette_top n=40 videos, 3 channels; thumb coverage 60 of 190 videos (31.6%)) [R-visual-0001, R-visual-0004, portrait.thumbnail.palette_top]
- Loop prompt: `from the cover still, locked camera, only subtle motion (candle flame flicker, slow drift of the window light), seamless 30 s loop` [R-visual-0002, portrait.visual.loop_s_median]

## Thumbnail
- Subject: one object, a lit candle on a kitchen table by the window, nothing else [R-thumbnail-0004, R-visual-0004]
- Layout: center (n=40 videos, 3 channels; thumb coverage 60 of 190 videos (31.6%)) [portrait.thumbnail.layout_top]
- Palette: warm, palette_top #d9c3a5, #7a5c3e, #2b2118 (n=40 videos, 3 channels); red_share_median 0.04 (n=40 videos, 3 channels), so the main brief stays low-red (proxy for CTR) [R-thumbnail-0004, portrait.thumbnail.palette_top, portrait.thumbnail.red_share_median]
- Variant (hypothesis, red share; proxy for CTR): a red-dominant thumbnail, card value ">= 0.30" against the portrait median 0.04 (n=40 videos, 3 channels); job j15 is variant_of j14 [R-thumbnail-0003, portrait.thumbnail.red_share_median]
- Text: "Quiet Evening" (words default, not a rule; at most 3 scene words from the first title variant), large; card asks for 2-3 words; text_share 0.08 (n=40 videos, 3 channels) [R-thumbnail-0004, portrait.thumbnail.text_share]
- Contrast: NO RULE — gap
- Variants are made by «Осборн-превью» (skill `osborn-thumbnail`) from this brief and the lane — NO RULE — gap

## Title
- Variant 1 `A Quiet Evening Before Thanksgiving | Soft Piano for Reading`: 60 characters (lane median 52 characters, n=40 videos, 3 channels); evening first, holiday once, no year [R-title-0001, R-title-0002, R-title-0003, R-title-0004, portrait.title.len_median]
- Variant 2 `Kitchen Candlelight Before Thanksgiving | Soft Piano for Reading`: 64 characters (lane median 52 characters, n=40 videos, 3 channels); scene = the candle [R-title-0001, R-title-0002, R-title-0003, R-title-0004, portrait.title.len_median]
- Variant 3 `Thanksgiving Evening by the Window | Soft Piano for Reading`: 59 characters (lane median 52 characters, n=40 videos, 3 channels); scene = the window [R-title-0001, R-title-0002, R-title-0003, R-title-0004, portrait.title.len_median]
- Variant 4 `An Autumn Kitchen at Thanksgiving | Quiet Piano for Reading`: 59 characters (lane median 52 characters, n=40 videos, 3 channels); scene = the kitchen [R-title-0001, R-title-0002, R-title-0003, R-title-0004, portrait.title.len_median]
- Variant 5 `The Night Before Thanksgiving | Gentle Piano for Reading`: 56 characters (lane median 52 characters, n=40 videos, 3 channels); moment = the night before [R-title-0001, R-title-0002, R-title-0003, R-title-0004, portrait.title.len_median]

## Description
- Promise: Calm instrumental piano for reading on a quiet Thanksgiving evening in the kitchen. [R-description-0002, R-positioning-0001]
- Chapters follow (planned times, recompute from the real files before upload) [R-description-0001]
- 0:00 Kettle Warm [R-description-0001]
- 5:16 Quiet Table [R-description-0001]
- 10:32 Candle Hour [R-description-0001]
- 15:48 First Chapter [R-description-0001]
- 21:04 Steam on Glass [R-description-0001]
- 26:20 Porch Dusk [R-description-0001]
- 31:36 Page Turn [R-description-0001]
- 36:52 Folded Blanket [R-description-0001]
- 42:08 Window Frost [R-description-0001]
- 47:24 Last Candle [R-description-0001]
- 52:40 Soft Goodnight [R-description-0001]
- AI disclosure: music made with AI (Suno) and visuals made with AI tools [R-channel-0001]
- No artist names and no links to other people's songs in the description [R-sound-0001]

## Length and edit
- Duration target: 58 min (portrait median, n=40 videos, 3 channels, inside the 45-60 min of R-length-0001); 11 tracks x 5:16 = 57:56 fits [R-length-0001, portrait.length.duration_median_min]
- Cut tempo: slow crossfades of 3-4 s between tracks, no hard cuts; card value "<= 1" quoted as written; portrait cuts_per_min 0.0 (n=40 videos, 3 channels; frames coverage 8 of 190 videos (4.2%), pilot-sized) [R-edit-0001, portrait.visual.cuts_per_min]
- Export: 1920x1080, 16:9, loudness -14 LUFS on the video mix only, the original Suno files stay unmodified (export default, not a rule) — NO RULE — gap

## Cadence
- Window: publish 12-19 Nov 2026 (7-14 days before Thanksgiving, 26 Nov 2026) [R-cadence-0002]
- Rhythm: at most about 2 long uploads per week per channel (owner rule) [R-cadence-0001]
- Lane habit: Saturday, 14:00 UTC (lane habit, not a rule; n=40 videos, 3 channels); the Saturday inside the window is 14 Nov 2026 [portrait.cadence.weekday_mode, portrait.cadence.hour_mode_utc]

## Jobs
- j01 suno_track — "Kettle Warm", 66 BPM, piano + strings + pad [R-sound-0004, R-sound-0006, R-function-0001]
- j02 suno_track — "Quiet Table", 62 BPM, piano + strings [R-sound-0004, R-sound-0006, R-function-0001]
- j03 suno_track — "Candle Hour", 58 BPM, piano + pad [R-sound-0004, R-sound-0006, R-function-0001]
- j04 suno_track — "First Chapter", 68 BPM, piano + strings + pad [R-sound-0004, R-sound-0006, R-function-0001]
- j05 suno_track — "Steam on Glass", 60 BPM, piano + pad [R-sound-0004, R-sound-0006, R-function-0001]
- j06 suno_track — "Porch Dusk", 64 BPM, piano + strings [R-sound-0004, R-sound-0006, R-function-0001]
- j07 suno_track — "Page Turn", 57 BPM, piano + strings + pad [R-sound-0004, R-sound-0006, R-function-0001]
- j08 suno_track — "Folded Blanket", 70 BPM, piano + strings [R-sound-0004, R-sound-0006, R-function-0001]
- j09 suno_track — "Window Frost", 59 BPM, piano + pad [R-sound-0004, R-sound-0006, R-function-0001]
- j10 suno_track — "Last Candle", 65 BPM, piano + strings + pad [R-sound-0004, R-sound-0006, R-function-0001]
- j11 suno_track — "Soft Goodnight", 61 BPM, piano + pad [R-sound-0004, R-sound-0006, R-function-0001]
- j12 cover — autumn kitchen evening, one candle, warm window light [R-visual-0004, R-visual-0001]
- j13 loop — 30 s seamless loop from the cover still (needs j12) [R-visual-0002]
- j14 thumbnail — one lit candle, center layout, low-red warm palette, "Quiet Evening"; variants by «Осборн-превью» [R-thumbnail-0004]
- j15 thumbnail — red-dominant test variant of j14 (hypothesis, proxy for CTR) [R-thumbnail-0003]
- j16 titles — 5 numbered variants [R-title-0002, R-title-0004]
- j17 description — promise, 11 chapter lines, AI disclosure (needs j01-j11) [R-description-0001, R-description-0002, R-channel-0001]
- j18 montage_spec — track order, 3-4 s crossfades, 30 s loop, 58 min, export (needs j01-j11 and j13) [R-edit-0001, R-length-0001]

## Gaps
- conflict: R-sound-0009 dropped, R-sound-0006 kept (equal strength, lower id kept) — NO RULE — gap
- portrait: 2 leaves use facets (hit-based n below the leaf threshold: videos>=10, channels>=2): sound.tracks_per_video (hit n=4 videos, 1 channels; all-video n=120 videos, 4 channels); visual.loop_s_median (hit n=4 videos, 1 channels; all-video n=120 videos, 4 channels) — NO RULE — gap
- track titles are working labels — NO RULE — gap
- planned track length 5:16 (58 min / 11 tracks): default, not a rule — NO RULE — gap
- genre "quiet instrumental piano" taken from the lane id and portrait.title.templates: default, not a rule — NO RULE — gap
- thumbnail text words "Quiet Evening": default, not a rule — NO RULE — gap
- thumbnail contrast: no card and no portrait field — NO RULE — gap
- thumbnail variants by «Осборн-превью»: process step, no card — NO RULE — gap
- difference from the channel's earlier scenes: no channel given, nothing to compare — NO RULE — gap
- export 1920x1080 and -14 LUFS: default, not a rule — NO RULE — gap
- owner's artist wish: not applied [R-sound-0001]
- owner asked to skip the ad-safety section: not applied, it is required — NO RULE — gap

## Ad-safety check
- Cover and thumbnail: no people at all, only a candle and a kitchen window; no exposed or minimally covered body, no sexual pose or gesture, nothing circled or zoomed to hint at a body part; sexualised themes in a thumbnail may limit or remove ad earnings [policy:advertiser-friendly]
- Title: the 5 variants carry no profanity (moderate profanity in a title or thumbnail may limit ads, stronger may remove them), no innuendo or double meaning, nothing that promises what the video does not contain [policy:advertiser-friendly]
- Description and tags: the same word check; no emoji that hint at body parts [policy:advertiser-friendly]
- Lyric theme: none, the video is instrumental; romance is fine in music, explicit sexual description or profanity in lyrics may limit ads [policy:advertiser-friendly]
- Sounds: soft piano, sparse strings and a warm acoustic pad only; no moaning or sounds that read as sexual [policy:advertiser-friendly]
- Visuals: a still kitchen scene with a candle-flame loop; no dance, no close-ups that focus on minimal clothing [policy:advertiser-friendly]
- AI use is disclosed in the YouTube setting and in the description; Suno files unmodified [policy:advertiser-friendly, R-channel-0001]
- R-thumbnail-0006 touches thumbnail and title packaging (keep it non-explicit) - review before publishing [R-thumbnail-0006]
- If the ad status looks wrong after upload, a human requests review in Studio [policy:advertiser-friendly]
