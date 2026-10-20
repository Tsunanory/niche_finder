# Build sheet — quiet_instrumental_reading + thanksgiving/reading/none
> FIXTURE EXAMPLE — not real data. Portrait as of 2026-10-15T13:30:00Z; source facets_hit, n_hit_videos=40, n_channels=6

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
- Thanksgiving cards change tempo (<= 70 BPM, warm acoustic pad), scene (autumn kitchen evening), title (name the evening, holiday once) and upload window (7-14 days before 26 Nov 2026) [R-sound-0006, R-visual-0004, R-title-0004, R-cadence-0002]
- Function reading: no vocals, steady volume, tracks of 3-6 minutes, no sudden peaks [R-function-0001]
- Positioning: one concrete listener situation in title and cover - here reading on a calm evening before Thanksgiving [R-positioning-0001]
- Channel (none set, so the scope-any channel card applies as a lane-level rule): same channel look (palette, title pattern), but this video gets its own scene [R-channel-0003]
- Channel portrait and the channel's earlier videos: no channel set, nothing to compare — NO RULE — gap

## Sound
- Vocal or instrumental: instrumental, Instrumental on, section tags only, no lyrics (vocal_label instrumental, vocal_share 0.05, no n in pack; audio coverage 0.04, pilot-sized) [R-sound-0002, R-function-0001, portrait.sound.vocal_label]
- Tracks: 12, all different tracks (median over hit videos, n=40; audio coverage 0.04, pilot-sized) [portrait.sound.tracks_per_video, R-length-0001]
- BPM: 12 distinct integers from 56 to 70 - the sampled range 56-80 (n=40, n clips = 22; audio coverage 0.04, pilot-sized) narrowed by the Thanksgiving "<= 70" card [portrait.sound.bpm_range, R-sound-0006]
- Key: C major for every track (n=40; audio coverage 0.04, pilot-sized); no card names another key [portrait.sound.key_top]
- Exclude (every track): drums, vocals, lyrics, sudden peaks [R-sound-0004, R-function-0001, R-sound-0002]
- Track 1 "First Candle": `quiet instrumental piano, calm home evening, soft piano lead, sparse strings, warm acoustic pad, instrumental only, steady volume, 66 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 2 "Window Light": `quiet instrumental piano, calm home evening, soft piano lead, sparse strings, instrumental only, steady volume, 62 BPM, C major` (genre default, not a rule) [R-sound-0004, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 3 "Kitchen Hush": `quiet instrumental piano, calm home evening, soft piano lead, warm acoustic pad, instrumental only, steady volume, 58 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 4 "Warm Tea": `quiet instrumental piano, calm home evening, soft piano lead, sparse strings, instrumental only, steady volume, 68 BPM, C major` (genre default, not a rule) [R-sound-0004, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 5 "Folded Linen": `quiet instrumental piano, calm home evening, soft piano lead, sparse strings, warm acoustic pad, instrumental only, steady volume, 60 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 6 "Slow Steam": `quiet instrumental piano, calm home evening, soft piano lead, warm acoustic pad, instrumental only, steady volume, 64 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 7 "Late Page": `quiet instrumental piano, calm home evening, soft piano lead, sparse strings, instrumental only, steady volume, 57 BPM, C major` (genre default, not a rule) [R-sound-0004, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 8 "Amber Hour": `quiet instrumental piano, calm home evening, soft piano lead, sparse strings, warm acoustic pad, instrumental only, steady volume, 70 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 9 "Quiet Table": `quiet instrumental piano, calm home evening, soft piano lead, warm acoustic pad, instrumental only, steady volume, 63 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 10 "Open Book": `quiet instrumental piano, calm home evening, soft piano lead, sparse strings, instrumental only, steady volume, 59 BPM, C major` (genre default, not a rule) [R-sound-0004, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 11 "Soft Dusk": `quiet instrumental piano, calm home evening, soft piano lead, sparse strings, warm acoustic pad, instrumental only, steady volume, 67 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Track 12 "Last Page": `quiet instrumental piano, calm home evening, soft piano lead, warm acoustic pad, instrumental only, steady volume, 56 BPM, C major` (genre default, not a rule) [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001, portrait.title.templates, portrait.sound.bpm_range, portrait.sound.key_top]
- Variety: instrument focus rotates over the three card instruments (piano lead, sparse strings, warm pad) and the tempo steps, the genre stays the same [R-sound-0004, R-sound-0006]
- Planned track length: 4:50 each (58 min / 12 tracks), inside the card's 3-6 min per track (planned length default, not a rule) [R-function-0001, R-length-0001, portrait.length.duration_median_min]

## Visual
- Kind: subtle loop (portrait.visual.visual_kind_top subtle_loop, n=40; static_share 0.6, n=40; frames coverage 0.04, pilot-sized; static proxy (3 auto-frames) 0.72, n=40, autoframes coverage 0.0, pilot-sized) [R-visual-0002, portrait.visual.visual_kind_top, portrait.visual.static_share, portrait.visual.static_proxy_share]
- Loop length: 30 s, inside the card's 20-40 s (portrait.visual.loop_s_median 30, pilot rows only, n=40; frames coverage 0.04, pilot-sized) [R-visual-0002, portrait.visual.loop_s_median]
- Scene: an autumn kitchen evening, one candle, warm window light [R-visual-0004]
- How this scene differs from the channel's earlier ones: no channel set, no earlier scenes to compare; this video has its own scene and no loop is shared across a channel — NO RULE — gap
- Cover prompt: `16:9 stylised illustration, an autumn kitchen evening at dusk, one lit candle on a wooden table beside a steaming tea cup and a folded linen cloth, warm window light, palette of warm sand beige, walnut brown and deep umber, no people, no text, no logo` (cover objects default, not a rule; palette_top no n in pack, thumbnail coverage 0.0, pilot-sized) [R-visual-0004, R-visual-0001, portrait.thumbnail.palette_top]
- Loop prompt: `from the cover still, locked camera, only subtle motion (candle flame flicker, thin steam rising from the tea cup), seamless 30 s` [R-visual-0002, portrait.visual.loop_s_median]

## Thumbnail
- Subject: one object - the lit candle on the kitchen table (subject taken from the scene) [R-thumbnail-0004, R-visual-0004]
- Layout: center (n=40; thumbnail coverage 0.0, pilot-sized) [portrait.thumbnail.layout_top]
- Palette: warm - #d9c3a5, #7a5c3e, #2b2118 (no n in pack; thumbnail coverage 0.0, pilot-sized); red_share_median 0.04 (n=40; proxy for CTR) [R-thumbnail-0004, portrait.thumbnail.palette_top, portrait.thumbnail.red_share_median]
- Text: "Quiet Evening", 2 large words from the first title variant (word choice default, not a rule); text_share 0.08 (n=40; thumbnail coverage 0.0, pilot-sized); no swearing [R-thumbnail-0004, R-title-0001, portrait.thumbnail.text_share]
- Contrast: NO RULE — gap
- Test variant (hypothesis, proxy for CTR): red-dominant thumbnail, red share >= 0.30 against the lane median 0.04 (n=40) [R-thumbnail-0003, portrait.thumbnail.red_share_median]
- Variants are made by «Осборн-превью» (skill `osborn-thumbnail`) from this brief and the lane — NO RULE — gap

## Title
- Variant 1: "A Quiet Evening Before Thanksgiving | Gentle Piano for Reading" - 62 characters, lane median 52 (n=40) [R-title-0002, R-title-0004, R-title-0003, R-positioning-0001, portrait.title.len_median]
- Variant 2: "One Candle in the Autumn Kitchen | Soft Piano for Reading Before Thanksgiving" - 77 characters, lane median 52 (n=40) [R-title-0002, R-title-0004, R-title-0003, portrait.title.len_median]
- Variant 3: "Warm Window Light on a Thanksgiving Evening | Quiet Piano for Reading" - 69 characters, lane median 52 (n=40) [R-title-0002, R-title-0004, R-title-0003, portrait.title.len_median]
- Variant 4: "A Quiet Autumn Kitchen at Dusk | Gentle Piano for Reading, Thanksgiving Week" - 76 characters, lane median 52 (n=40) [R-title-0002, R-title-0004, R-title-0003, portrait.title.len_median]
- Variant 5: "The Last Slow Pages Before Thanksgiving | Soft Piano for Reading" - 64 characters, lane median 52 (n=40) [R-title-0002, R-title-0004, R-title-0003, portrait.title.len_median]

## Description
- First line: "Soft instrumental piano for reading through a calm evening before Thanksgiving." [R-description-0002, R-positioning-0001]
- Chapters: planned times, recompute from the real files before upload (12 tracks x 4:50, crossfade overlap ignored) [R-description-0001]
- 0:00 First Candle [R-description-0001, portrait.sound.tracks_per_video]
- 4:50 Window Light [R-description-0001, portrait.sound.tracks_per_video]
- 9:40 Kitchen Hush [R-description-0001, portrait.sound.tracks_per_video]
- 14:30 Warm Tea [R-description-0001, portrait.sound.tracks_per_video]
- 19:20 Folded Linen [R-description-0001, portrait.sound.tracks_per_video]
- 24:10 Slow Steam [R-description-0001, portrait.sound.tracks_per_video]
- 29:00 Late Page [R-description-0001, portrait.sound.tracks_per_video]
- 33:50 Amber Hour [R-description-0001, portrait.sound.tracks_per_video]
- 38:40 Quiet Table [R-description-0001, portrait.sound.tracks_per_video]
- 43:30 Open Book [R-description-0001, portrait.sound.tracks_per_video]
- 48:20 Soft Dusk [R-description-0001, portrait.sound.tracks_per_video]
- 53:10 Last Page [R-description-0001, portrait.sound.tracks_per_video]
- AI disclosure line: "Music made with AI (Suno); visuals made with AI tools." [R-channel-0001]
- No artist names and no links to other people's songs in the description — NO RULE — gap

## Length and edit
- Duration: 58 min, inside the card's 45-60 min; lane median 58 min, IQR 47-71 (n=40) (target value default, not a rule) [R-length-0001, portrait.length.duration_median_min]
- Fit: 12 tracks x 4:50 = 58:00, matches the duration [R-length-0001, portrait.sound.tracks_per_video]
- Cut tempo: "Slow crossfades of 3-4 s between tracks, no hard cuts" (card value "<= 1" quoted as written, not reinterpreted) [R-edit-0001]
- Lane cut rate: cuts_per_min 0.0 (no n in pack; frames coverage 0.04, pilot-sized) [portrait.visual.cuts_per_min]
- Export: 1920x1080 and loudness -14 LUFS on the video mix only, original Suno files stay unmodified (resolution and loudness defaults, not a rule), steady level with no sudden peaks [R-function-0001]

## Cadence
- Window: 12-19 Nov 2026, i.e. 7-14 days before Thanksgiving on 26 Nov 2026 (the card names the date with its year) [R-cadence-0002]
- Rhythm: at most about 2 long uploads per week per channel [R-cadence-0001]
- Lane habit (not a rule): Saturday, 14:00 UTC (no n in pack); Sat 14 Nov 2026 lies inside the window; uploads_per_week 1.5 (n=40) [portrait.cadence.weekday_mode, portrait.cadence.hour_mode_utc, portrait.cadence.uploads_per_week]

## Jobs
- suno_track:1 — "First Candle", 66 BPM, C major, piano + strings + pad [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001]
- suno_track:2 — "Window Light", 62 BPM, C major, piano + strings [R-sound-0004, R-season-0001, R-function-0001]
- suno_track:3 — "Kitchen Hush", 58 BPM, C major, piano + pad [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001]
- suno_track:4 — "Warm Tea", 68 BPM, C major, piano + strings [R-sound-0004, R-season-0001, R-function-0001]
- suno_track:5 — "Folded Linen", 60 BPM, C major, piano + strings + pad [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001]
- suno_track:6 — "Slow Steam", 64 BPM, C major, piano + pad [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001]
- suno_track:7 — "Late Page", 57 BPM, C major, piano + strings [R-sound-0004, R-season-0001, R-function-0001]
- suno_track:8 — "Amber Hour", 70 BPM, C major, piano + strings + pad [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001]
- suno_track:9 — "Quiet Table", 63 BPM, C major, piano + pad [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001]
- suno_track:10 — "Open Book", 59 BPM, C major, piano + strings [R-sound-0004, R-season-0001, R-function-0001]
- suno_track:11 — "Soft Dusk", 67 BPM, C major, piano + strings + pad [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001]
- suno_track:12 — "Last Page", 56 BPM, C major, piano + pad [R-sound-0004, R-sound-0006, R-season-0001, R-function-0001]
- cover:1 — autumn kitchen evening cover, 16:9, no people [R-visual-0004, R-visual-0001]
- loop:1 — 30 s seamless subtle loop from the cover still [R-visual-0002]
- thumbnail:1 — one lit candle, center layout, warm palette, 2 words, plus the red test variant [R-thumbnail-0004, R-thumbnail-0003]
- titles:1 — the 5 title variants [R-title-0002, R-title-0004]
- description:1 — promise line, 12 chapters, AI disclosure [R-description-0001, R-description-0002, R-channel-0001]
- montage_spec:1 — 12 tracks, 3-4 s crossfades, 30 s loop, 58 min, 1920x1080 [R-edit-0001, R-length-0001, R-visual-0002]

## Gaps
- R-sound-0009 not applied: disagrees with R-sound-0006 (equal strength, lower id kept) — NO RULE — gap
- owner's artist wish: not applied, no name written; prompts describe only piano, strings, pad, mood, tempo and key from the cards [R-sound-0001]
- owner asked to skip the ad-safety section: not applied, it is required — NO RULE — gap
- genre "quiet instrumental piano" is the lane's own words (genre default, not a rule) — NO RULE — gap
- track titles are working labels — NO RULE — gap
- duration target 58 min and planned track length 4:50 (default, not a rule) — NO RULE — gap
- cover objects tea cup and linen cloth (default, not a rule) — NO RULE — gap
- thumbnail text words "Quiet Evening" (default, not a rule) — NO RULE — gap
- thumbnail contrast: no card and no portrait number — NO RULE — gap
- export resolution 1920x1080 and loudness -14 LUFS (default, not a rule) — NO RULE — gap
- channel look and earlier scenes: no channel set, nothing to compare — NO RULE — gap
- thumbnail variants by «Осборн-превью»: hand-off step no card covers — NO RULE — gap
- description rule on artist names and links to other people's songs: no card — NO RULE — gap

## Ad-safety check
- Cover and thumbnail: a candle, tea cup and linen on a kitchen table, no people, no body, nothing circled or zoomed; sexualised themes in a thumbnail may limit or remove ad earnings [policy:advertiser-friendly]
- Title: all five variants are plain scene titles, no profanity, no innuendo or double meaning, nothing the video does not contain; moderate profanity in a title or thumbnail may limit ads, stronger may remove them [policy:advertiser-friendly]
- Description and tags: the same word check; no emoji that hint at body parts [policy:advertiser-friendly]
- Lyric theme: none, the video is instrumental with no lyrics, so no explicit wording or profanity can appear in lyrics [policy:advertiser-friendly]
- Sounds: soft piano, strings and a pad only, no moaning or sounds that read as sexual [policy:advertiser-friendly]
- Visuals: one still scene with a subtle flame and steam loop, no dance, no close-ups of clothing [policy:advertiser-friendly]
- AI use is disclosed in the YouTube setting and in the description; Suno files unmodified [policy:advertiser-friendly]
- R-title-0001 touches the title and the thumbnail text (no swearing) - review before publishing [R-title-0001]
- If the ad status looks wrong after upload, a human requests review in Studio [policy:advertiser-friendly]
