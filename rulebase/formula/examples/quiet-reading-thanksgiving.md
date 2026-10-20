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
- Season: Thanksgiving is a calm home evening, not a party; the season changes scene and title, not the genre [R-season-0001]
- Function: reading means no vocals, steady volume, tracks of 3-6 minutes, no sudden peaks [R-function-0001]
- Positioning: promise one concrete listener situation (reading on a calm Thanksgiving evening) in the title and on the cover [R-positioning-0001]
- Channel look: keep the channel look consistent (palette, title pattern) but give this video its own scene; no channel is set, so this applies at lane level [R-channel-0003]

## Sound
- Vocal or instrumental: instrumental, Instrumental on, section tags only, no lyrics (portrait.sound.vocal_label instrumental, n=40 videos, 3 channels; audio coverage 8 videos, pilot-sized) [R-sound-0002, R-function-0001, portrait.sound.vocal_label]
- Tracks: 11 (all-video value, n=120 videos, 4 channels; audio coverage 8 videos, pilot-sized) [portrait.sound.tracks_per_video, R-length-0001]
- Planned track length: 5:17 for tracks 1-4 and 5:16 for tracks 5-11 (3480 s over 11 tracks, whole seconds, sums to 58:00), inside the 3-6 minutes of R-function-0001 (planned length default, not a rule) [R-function-0001, R-length-0001]
- BPM: one distinct integer per track, 56-70 BPM: sampled range 56-80 BPM (n clips = 22; n=40 videos, 3 channels; audio coverage 8 videos, pilot-sized) narrowed by the card's value "<= 70" (slower tempo) [portrait.sound.bpm_range, portrait.sound.bpm_n_clips, R-sound-0006]
- Key: C major for every track, no card names another key (n=40 videos, 3 channels; audio coverage 8 videos, pilot-sized) [portrait.sound.key_top]
- Mood word: calm (no mood requested; lane habit, top of portrait.axes.mood, and the calm home evening of the season card) [portrait.axes.mood, R-season-0001]
- Exclude: drums, vocals, lyrics, sudden peaks [R-sound-0004, R-function-0001, R-sound-0002]
- Variety: instrument focus and tempo change from track to track, the genre stays the same [R-season-0001]
- Track 1 "Candle on the Sill": `quiet piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 66 BPM, C major` (genre default, not a rule; planned length 5:17 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 2 "Window Light": `quiet piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 60 BPM, C major` (genre default, not a rule; planned length 5:17 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 3 "Kettle Warm": `quiet piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 64 BPM, C major` (genre default, not a rule; planned length 5:17 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 4 "Pie Cooling": `quiet piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 58 BPM, C major` (genre default, not a rule; planned length 5:17 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 5 "Rain on the Glass": `quiet piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 68 BPM, C major` (genre default, not a rule; planned length 5:16 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 6 "Folded Napkins": `quiet piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 62 BPM, C major` (genre default, not a rule; planned length 5:16 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 7 "Late Table": `quiet piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 56 BPM, C major` (genre default, not a rule; planned length 5:16 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 8 "Steam and Pages": `quiet piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 70 BPM, C major` (genre default, not a rule; planned length 5:16 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 9 "Porch Lantern": `quiet piano, calm, soft piano lead, warm acoustic pad, instrumental, steady volume, 63 BPM, C major` (genre default, not a rule; planned length 5:16 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 10 "Quiet Dishes": `quiet piano, calm, soft piano lead, sparse strings, warm acoustic pad, instrumental, steady volume, 59 BPM, C major` (genre default, not a rule; planned length 5:16 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 11 "After Supper": `quiet piano, calm, soft piano lead, sparse strings, instrumental, steady volume, 65 BPM, C major` (genre default, not a rule; planned length 5:16 default, not a rule; audio coverage 8 videos, pilot-sized) [R-sound-0004, R-sound-0006, R-sound-0002, R-function-0001, portrait.axes.mood, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]

## Visual
- Kind: subtle loop (portrait.visual.visual_kind_top, n=40 videos, 3 channels; frames coverage 8 videos, pilot-sized; static proxy (3 auto-frames) 0.72, autoframes coverage 60 videos) [R-visual-0002, portrait.visual.visual_kind_top, portrait.visual.static_proxy_share]
- Loop length: 30 s, inside the card's 20-40 s (portrait.visual.loop_s_median 30, pilot rows only, all-video value, n=120 videos, 4 channels) [R-visual-0002, portrait.visual.loop_s_median]
- Scene: Thanksgiving, an autumn kitchen evening with a candle and warm window light [R-visual-0004]
- Scene difference: no channel is set, so there are no earlier scenes to compare; never one loop across a whole channel — NO RULE — gap
- Cover prompt: `Stylised 16:9 illustration of an autumn kitchen evening at Thanksgiving: one lit candle on a wooden table, an open book beside it, a window with warm evening light falling across the table. Palette: warm beige #d9c3a5, walnut brown #7a5c3e, dark umber #2b2118. Calm and still. No people, no characters, no text, no logos, no watermark.` (objects default, not a rule) [R-visual-0004, R-visual-0001, R-positioning-0001, portrait.thumbnail.palette_top]
- Loop prompt: `From the cover still, locked camera, only subtle motion (candle flame flicker, a slow soft shift of the window light), seamless 30 s loop.` (motion words default, not a rule) [R-visual-0002, portrait.visual.loop_s_median]

## Thumbnail
- Subject: one object, a lit candle on a wooden table by a window, the same autumn kitchen evening as the cover scene [R-thumbnail-0004, R-visual-0004, R-positioning-0001]
- Layout: center (n=40 videos, 3 channels) [portrait.thumbnail.layout_top]
- Palette: warm; beige #d9c3a5, brown #7a5c3e, dark brown #2b2118; red_share_median 0.04 (n=40 videos, 3 channels) [R-thumbnail-0004, portrait.thumbnail.palette_top, portrait.thumbnail.red_share_median]
- Text: "Quiet Evening", 2 words in large letters, no swearing; text_share 0.08 (n=40 videos, 3 channels); words from the first title variant (text words default, not a rule) [R-thumbnail-0004, R-title-0001, portrait.thumbnail.text_share]
- Contrast: NO RULE — gap
- Test variant: red-dominant with red share 0.30 or more (card value ">= 0.30") against the lane median 0.04; hypothesis, proxy for CTR; the main brief keeps the portrait number [R-thumbnail-0003, portrait.thumbnail.red_share_median]
- Variants are made by «Осборн-превью» (skill `osborn-thumbnail`) from this brief and the lane — NO RULE — gap

## Title
- Title 1: "A Quiet Evening Before Thanksgiving | Soft Piano for Reading" — 60 characters, lane median 52 (n=40 videos, 3 channels); scene: the evening before the holiday; no year, no swearing [R-title-0004, R-title-0002, R-title-0003, R-title-0001, portrait.title.len_median, portrait.title.templates]
- Title 2: "Candlelit Kitchen Evening | Soft Piano for Thanksgiving Reading" — 63 characters, lane median 52 (n=40 videos, 3 channels); scene: the candlelit kitchen; no year, no swearing [R-title-0002, R-title-0004, R-title-0003, R-title-0001, portrait.title.len_median, portrait.title.templates]
- Title 3: "Warm Window Light | Gentle Piano for a Thanksgiving Reading Evening" — 67 characters, lane median 52 (n=40 videos, 3 channels); scene: the window light; no year, no swearing [R-title-0002, R-title-0004, R-title-0003, R-title-0001, portrait.title.len_median, portrait.title.templates]
- Title 4: "After the Thanksgiving Supper | Soft Piano for Reading" — 54 characters, lane median 52 (n=40 videos, 3 channels); scene: after supper; no year, no swearing [R-title-0002, R-title-0004, R-title-0003, R-title-0001, portrait.title.len_median, portrait.title.templates]
- Title 5: "One Candle, One Book | Gentle Piano for a Quiet Thanksgiving Evening" — 68 characters, lane median 52 (n=40 videos, 3 channels); scene: one candle and one book; no year, no swearing [R-title-0002, R-title-0004, R-title-0003, R-title-0001, portrait.title.len_median, portrait.title.templates]

## Description
- First line: "Calm piano for reading through a quiet Thanksgiving evening at home." [R-description-0002, R-function-0001, R-season-0001]
- Chapters: planned times, recompute from the real files before upload [R-description-0001]
- 0:00 Candle on the Sill [R-description-0001]
- 5:17 Window Light [R-description-0001]
- 10:34 Kettle Warm [R-description-0001]
- 15:51 Pie Cooling [R-description-0001]
- 21:08 Rain on the Glass [R-description-0001]
- 26:24 Folded Napkins [R-description-0001]
- 31:40 Late Table [R-description-0001]
- 36:56 Steam and Pages [R-description-0001]
- 42:12 Porch Lantern [R-description-0001]
- 47:28 Quiet Dishes [R-description-0001]
- 52:44 After Supper [R-description-0001]
- AI disclosure line: "Music made with AI (Suno) and visuals made with AI tools." [R-channel-0001]
- No artist names and no links to other people's songs [R-sound-0001]

## Length and edit
- Duration target: 58 min, the lane median (n=40 videos, 3 channels; IQR 47-71 min) inside the card's 45-60 minutes; 11 tracks of 5:16-5:17 fit it [R-length-0001, portrait.length.duration_median_min]
- Cut tempo: slow crossfades of 3-4 s between tracks, no hard cuts (card value "<= 1" quoted as written); portrait.visual.cuts_per_min 0.0 (n=40 videos, 3 channels; frames coverage 8 videos, pilot-sized) [R-edit-0001, portrait.visual.cuts_per_min]
- Export resolution: 1920x1080 (default, not a rule) — NO RULE — gap
- Export loudness: steady volume, no sudden peaks; no numeric target; loudness work on the video mix only, the original Suno files stay unmodified (loudness target default, not a rule) [R-function-0001]

## Cadence
- Window: 12 Nov to 19 Nov 2026, that is 7-14 days before Thanksgiving on 26 Nov 2026 [R-cadence-0002]
- Rhythm: at most about 2 long uploads per week per channel [R-cadence-0001]
- Lane habit: Saturday at 14:00 UTC (not a rule; n=40 videos, 3 channels) [portrait.cadence.weekday_mode, portrait.cadence.hour_mode_utc]

## Jobs
- j01 suno_track — Track 1 "Candle on the Sill", 66 BPM, soft piano lead, sparse strings, warm acoustic pad; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j02 suno_track — Track 2 "Window Light", 60 BPM, soft piano lead, sparse strings; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j03 suno_track — Track 3 "Kettle Warm", 64 BPM, soft piano lead, warm acoustic pad; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j04 suno_track — Track 4 "Pie Cooling", 58 BPM, soft piano lead, sparse strings, warm acoustic pad; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j05 suno_track — Track 5 "Rain on the Glass", 68 BPM, soft piano lead, sparse strings; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j06 suno_track — Track 6 "Folded Napkins", 62 BPM, soft piano lead, warm acoustic pad; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j07 suno_track — Track 7 "Late Table", 56 BPM, soft piano lead, sparse strings, warm acoustic pad; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j08 suno_track — Track 8 "Steam and Pages", 70 BPM, soft piano lead, sparse strings; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j09 suno_track — Track 9 "Porch Lantern", 63 BPM, soft piano lead, warm acoustic pad; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j10 suno_track — Track 10 "Quiet Dishes", 59 BPM, soft piano lead, sparse strings, warm acoustic pad; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j11 suno_track — Track 11 "After Supper", 65 BPM, soft piano lead, sparse strings; the full prompt is in the JSON file [R-sound-0002, R-sound-0004, R-sound-0006, R-function-0001]
- j12 cover — still cover of the autumn kitchen evening [R-visual-0004, R-visual-0001]
- j13 loop — 30 s seamless loop from the cover still, depends on j12 [R-visual-0002]
- j14 thumbnail — main brief: one candle, center, warm palette, "Quiet Evening" [R-thumbnail-0004, R-thumbnail-0006]
- j15 thumbnail — red-dominant test variant of j14 (hypothesis, proxy for CTR) [R-thumbnail-0003]
- j16 titles — the 5 title variants [R-title-0002, R-title-0004]
- j17 description — promise line, 11 chapter lines, AI line; depends on j01 to j11 [R-description-0001, R-description-0002, R-channel-0001]
- j18 montage_spec — track order, 3-4 s crossfades, 30 s loop, 58 min, export; depends on j01 to j11 and j13 [R-edit-0001, R-length-0001]

## Gaps
- conflict: R-sound-0009 dropped, R-sound-0006 kept (equal strength, lower id kept) — NO RULE — gap
- portrait: sound.tracks_per_video and visual.loop_s_median use all-video values (hit-based n too small) — NO RULE — gap
- owner's artist wish: not applied [R-sound-0001]
- owner asked to skip the ad-safety section: not applied, it is required — NO RULE — gap
- genre "quiet piano": no genre card, words from the lane id and portrait.title.templates (genre default, not a rule) — NO RULE — gap
- track titles are working labels — NO RULE — gap
- planned track length 5:16-5:17: no card gives it, only the 3-6 minutes range (planned length default, not a rule) — NO RULE — gap
- R-sound-0006 says "slower tempo" without a number; its value "<= 70" was used to narrow the BPM range — NO RULE — gap
- cover objects (the open book) and loop motion words are my own choice (objects default, not a rule; motion words default, not a rule) — NO RULE — gap
- thumbnail text words "Quiet Evening" come from the first title variant (text words default, not a rule) — NO RULE — gap
- thumbnail contrast has no card and no portrait number — NO RULE — gap
- scene difference from the channel's earlier scenes: no channel set, nothing to compare — NO RULE — gap
- thumbnail variants by «Осборн-превью» is a process step no card covers — NO RULE — gap
- export resolution 1920x1080 and a numeric loudness target: no card (export resolution default, not a rule) — NO RULE — gap

## Ad-safety check
- Cover and thumbnail: an empty kitchen scene with a candle and a book, no people, no body, pose or gesture, nothing circled or zoomed; sexualised themes in a thumbnail may limit or remove ad earnings [policy:advertiser-friendly]
- Title: all five variants use plain scene words, no profanity, no innuendo or double meaning, nothing the video does not contain; moderate profanity in a title or thumbnail may limit ads, stronger may remove them [policy:advertiser-friendly]
- Description and tags: the same word check on the description text and every tag; no emoji that hint at body parts [policy:advertiser-friendly]
- Lyric theme: none, this video is instrumental with no lyrics; explicit sexual description or profanity in lyrics may limit ads, romance is fine in music [policy:advertiser-friendly]
- Sounds: calm piano, strings and pad only; no moaning or sounds that read as sexual (YouTube lists them as innuendo examples) [policy:advertiser-friendly]
- Visuals: a still kitchen scene with only candle flame and window light moving; no dance, no close-ups on minimal clothing [policy:advertiser-friendly]
- AI use is disclosed in the YouTube setting and in the description; Suno files stay unmodified [policy:advertiser-friendly]
- R-thumbnail-0006 touches the thumbnail and title wording (sexualised packaging may bring limited ads; keep it non-explicit) - review before publishing [R-thumbnail-0006]
- If the ad status looks wrong after upload, a human requests review in Studio [policy:advertiser-friendly]
