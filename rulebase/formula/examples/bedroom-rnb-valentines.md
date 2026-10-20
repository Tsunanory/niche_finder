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
- Positioning: late-night intimate mood for adults, never explicit; it sets the dim room, the quiet tone and non-explicit wording in every field [R-positioning-0002]
- Season: Valentine's is an intimate evening for two; test one packaging at a time, so the main package and the calmer package go out one after the other, not together [R-season-0002]
- Season scene and tempo: a candlelit table for two with rose petals on a piano; slow groove at 60-75 BPM [R-visual-0005, R-sound-0007]
- Channel (none set, the card applies as a lane-level rule): keep the channel look consistent (palette, title pattern) but give every video its own scene [R-channel-0003]
- Function: no function requested and no function card — NO RULE — gap

## Sound
- Vocal or instrumental: vocal, new lyrics written for this video; never a transcript or copy of any song; close-mic soft vocal in English, one verse and one hook per track (vocal_share 0.9, n=60 videos, 5 channels; audio coverage 0 videos, pilot-sized) [R-sound-0003, portrait.sound.vocal_label, portrait.sound.vocal_share]
- Tracks: 11 (n=60 videos, 5 channels; audio coverage 0 videos, pilot-sized; inside the card's 10-12 tracks) [portrait.sound.tracks_per_video, R-length-0002]
- BPM: one distinct integer per track inside 60-75 BPM, taken from the card, no sampled range (portrait.sound.bpm_range is null) [R-sound-0007]
- Key: NO RULE — gap (portrait.sound.key_top is null)
- Lyric theme and rhyme: love (top entry of lyric_themes), rhyme ABAB (n=60 videos, 5 channels; audio coverage 0 videos, pilot-sized), non-explicit [portrait.sound.lyric_themes, portrait.sound.rhyme_top, R-positioning-0002]
- Planned track length: 3:44 each (41 min target / 11 tracks, total 41:04), no card gives a per-track range (default, not a rule) [R-length-0002, portrait.length.duration_median_min]
- Track 1 "Candlelight Hour": `slow-groove dark bedroom R&B, sensual, electric piano, sub bass, soft drum machine, soft breathy intimate vocal in English, close-mic, 64 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 2 "Petals on the Keys": `slow-groove dark bedroom R&B, sensual, soft piano, upright bass, brushed drums, soft breathy intimate vocal in English, close-mic, 70 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 3 "Stay a While": `slow-groove dark bedroom R&B, sensual, muted guitar, sub bass, soft drum machine, soft breathy intimate vocal in English, close-mic, 62 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 4 "Slow Dance Kitchen": `slow-groove dark bedroom R&B, sensual, electric piano, warm synth pad, light hi-hats, soft breathy intimate vocal in English, close-mic, 72 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 5 "Two Glasses Low Lights": `slow-groove dark bedroom R&B, sensual, soft piano, string pad, sub bass, soft breathy intimate vocal in English, close-mic, 66 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 6 "Midnight Window": `slow-groove dark bedroom R&B, sensual, clean guitar, warm synth pad, brushed drums, soft breathy intimate vocal in English, close-mic, 60 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 7 "Velvet Hush": `slow-groove dark bedroom R&B, sensual, electric piano, sub bass, light hi-hats, soft breathy intimate vocal in English, close-mic, 68 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 8 "After the Dinner": `slow-groove dark bedroom R&B, sensual, soft piano, muted guitar, brushed drums, soft breathy intimate vocal in English, close-mic, 74 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 9 "Quiet Heartbeat": `slow-groove dark bedroom R&B, sensual, warm synth pad, sub bass, soft drum machine, soft breathy intimate vocal in English, close-mic, 63 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 10 "Rain on the Glass": `slow-groove dark bedroom R&B, sensual, electric piano, string pad, light hi-hats, soft breathy intimate vocal in English, close-mic, 71 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]
- Track 11 "Last Candle": `slow-groove dark bedroom R&B, sensual, soft piano, warm synth pad, sub bass, soft breathy intimate vocal in English, close-mic, 65 BPM` (genre and instruments default, not a rule) [R-sound-0003, R-sound-0005, R-sound-0007, portrait.title.templates]

## Visual
- Kind: still (the card names a still image; portrait.visual.visual_kind_top is null, frames coverage 0 videos, pilot-sized) [R-visual-0003]
- Scene: a candlelit table for two with rose petals on a piano, in a dim warm room [R-visual-0005, R-visual-0003]
- Difference from the channel's earlier scenes: NO RULE — gap (no channel set, no earlier scenes to compare)
- Cover prompt: `16:9, stylised illustration (not photoreal), a candlelit table for two with rose petals scattered on a piano, dim warm room, soft candle glow, two place settings, no people, no text, no logos or watermarks` [R-visual-0005, R-visual-0003, R-visual-0001]
- Cover palette words: NO RULE — gap (portrait.thumbnail.palette_top is null)
- Cover stays a plain object scene; the thumbnail's sensual lever is not applied to it [R-visual-0005]
- Loop: this is a still video, so there is no loop job and the cover is held for the whole video [R-visual-0003]

## Thumbnail
- Subject: one close object from the video's own scene, rose petals on a piano keyboard (subject default, not a rule) [R-visual-0005]
- Layout: a closer crop of that one object, `sensual lever`, kept non-explicit (portrait.thumbnail.layout_top is null; thumb coverage 0 videos, pilot-sized) [R-thumbnail-0005, R-thumbnail-0006]
- Palette: a warmer red tint, red-dominant, `sensual lever` and proxy for CTR (card value >= 0.30; red_share_median is null, n=0 videos, 0 channels; palette_top is null, so no palette words) [R-thumbnail-0003, R-thumbnail-0005]
- Text: "Table for Two", 3 scene words from title variant 1 (text default, not a rule; portrait.thumbnail.text_share is null); no swearing [R-title-0001]
- Contrast: NO RULE — gap
- Non-explicit: no body, nothing circled or zoomed, no sexualised cue [R-thumbnail-0006]
- Process: variants are made by «Осборн-превью» (skill `osborn-thumbnail`) from this brief and the lane — NO RULE — gap

## Title
- Variant 1: "Candlelit Table for Two | Slow Dark R&B for a Valentine's Evening" (65 chars vs lane median 52 chars, n=60 videos, 5 channels) [R-title-0002, R-title-0003, portrait.title.len_median, portrait.title.templates]
- Variant 2: "Rose Petals on the Piano | Late Night Slow Dark R&B for Two" (59 chars vs lane median 52 chars, n=60 videos, 5 channels) [R-title-0002, R-title-0003, portrait.title.len_median, portrait.title.templates]
- Variant 3: "Valentine's Midnight, Candles Burning Low | Dark R&B After Hours" (64 chars vs lane median 52 chars, n=60 videos, 5 channels) [R-title-0002, R-title-0003, portrait.title.len_median, portrait.title.templates]
- Variant 4: "Slow Dance by the Window | Bedroom R&B for a Quiet Valentine's Night" (68 chars vs lane median 52 chars, n=60 videos, 5 channels) [R-title-0002, R-title-0003, portrait.title.len_median, portrait.title.templates]
- Variant 5 (the calmer fallback, no "bedroom", no late-night cue): "Valentine's Dinner for Two | Slow R&B for a Quiet Evening at Home" (65 chars vs lane median 52 chars, n=60 videos, 5 channels) [R-title-0002, R-title-0003, portrait.title.len_median]

## Description
- First line: "Slow dark R&B for a Valentine's date evening, made for two." [R-description-0002]
- Chapters (planned times, recompute from the real files before upload; planned track length 3:44 is a default, not a rule) [R-description-0001]
- 0:00 Candlelight Hour [R-description-0001]
- 3:44 Petals on the Keys [R-description-0001]
- 7:28 Stay a While [R-description-0001]
- 11:12 Slow Dance Kitchen [R-description-0001]
- 14:56 Two Glasses Low Lights [R-description-0001]
- 18:40 Midnight Window [R-description-0001]
- 22:24 Velvet Hush [R-description-0001]
- 26:08 After the Dinner [R-description-0001]
- 29:52 Quiet Heartbeat [R-description-0001]
- 33:36 Rain on the Glass [R-description-0001]
- 37:20 Last Candle [R-description-0001]
- AI disclosure line: "Music made with AI (Suno) and visuals made with AI tools." [R-channel-0001]
- No artist names and no links to other people's songs in the description — NO RULE — gap

## Length and edit
- Duration target: 41 min (portrait.length.duration_median_min lies inside the card range 30-45 min; IQR 33-52 min, n=60 videos, 5 channels); 11 tracks x 3:44 = 41:04 fits [R-length-0002, portrait.length.duration_median_min]
- Cut tempo: slow crossfades of 3-4 s between tracks, no hard cuts; the card value "<= 1" is quoted as written, not reinterpreted [R-edit-0001]
- Export: 1920x1080, 16:9, loudness about -14 LUFS on the video mix only; the original Suno files stay unmodified (export default, not a rule) — NO RULE — gap

## Cadence
- Window: 20 Jan - 3 Feb, well before 14 Feb; as dates 20 Jan 2027 - 3 Feb 2027, year assumed as the next occurrence after 2026-10-20 [R-cadence-0003]
- Rhythm: at most about 2 long uploads per week per channel [R-cadence-0001]
- Lane habit: Saturday, hour 14 UTC (n=60 videos, 5 channels), a lane habit, not a rule [portrait.cadence.weekday_mode, portrait.cadence.hour_mode_utc]

## Jobs
- j01 suno_track — Track 1 "Candlelight Hour", 64 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j02 suno_track — Track 2 "Petals on the Keys", 70 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j03 suno_track — Track 3 "Stay a While", 62 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j04 suno_track — Track 4 "Slow Dance Kitchen", 72 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j05 suno_track — Track 5 "Two Glasses Low Lights", 66 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j06 suno_track — Track 6 "Midnight Window", 60 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j07 suno_track — Track 7 "Velvet Hush", 68 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j08 suno_track — Track 8 "After the Dinner", 74 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j09 suno_track — Track 9 "Quiet Heartbeat", 63 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j10 suno_track — Track 10 "Rain on the Glass", 71 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j11 suno_track — Track 11 "Last Candle", 65 BPM, vocal, love theme, ABAB [R-sound-0003, R-sound-0005, R-sound-0007, R-sound-0001]
- j12 cover — still 16:9 candlelit table for two with rose petals on a piano, no people [R-visual-0005, R-visual-0003, R-visual-0001]
- j13 thumbnail — main brief: close crop of rose petals on a piano keyboard, warmer red tint (proxy for CTR), text "Table for Two" [R-thumbnail-0003, R-thumbnail-0005, R-thumbnail-0006, R-title-0001]
- j14 titles — the 5 numbered title variants, variant 5 calmer [R-title-0001, R-title-0002, R-title-0003]
- j15 description — first line, 11 planned chapter lines, AI disclosure line [R-description-0001, R-description-0002, R-channel-0001]
- j16 montage_spec — 11 tracks in order over the still cover, crossfades 3-4 s, target 41 min, export default [R-edit-0001, R-length-0002, R-visual-0003]
- j17 thumbnail — calmer variant of j13: plain wide object scene, no red tint, no closer crop [R-thumbnail-0006, R-title-0001]

## Gaps
- no rule cards for facet function — NO RULE — gap
- no hit-based portrait: n_hit_videos=5, source facets (all-video values) — NO RULE — gap
- portrait: facet thumbnail has no data (thumb coverage 0 videos): no layout, palette words, red share or text share — NO RULE — gap
- portrait.sound.bpm_range is null: tempo comes from the card range 60-75 BPM, no sampled range [R-sound-0007] — NO RULE — gap
- portrait.sound.key_top is null: no key in any style line — NO RULE — gap
- R-sound-0009 (faster tempo): not applied: disagrees with R-sound-0007 — NO RULE — gap
- genre and instruments: default, not a rule (genre words come from portrait.title.templates, no card names instruments) — NO RULE — gap
- track titles are working labels — NO RULE — gap
- planned track length 3:44 each (41 min / 11 tracks): default, not a rule — NO RULE — gap
- sound numbers carry n=60 videos while audio coverage is 0 videos: treated as pilot-sized — NO RULE — gap
- no earlier scenes of the channel to compare with the Scene line — NO RULE — gap
- cover palette words: palette_top is null — NO RULE — gap
- thumbnail subject: default, not a rule (the video's own scene) — NO RULE — gap
- thumbnail text: default, not a rule (3 words from title variant 1; text_share is null) — NO RULE — gap
- thumbnail contrast: no card and no portrait number — NO RULE — gap
- thumbnail red tint and crop come from hypothesis cards only (proxy for CTR); layout_top, palette_top and red_share_median are null — NO RULE — gap
- thumbnail variants are made by «Осборн-превью», a hand-off no card covers — NO RULE — gap
- description wording limits (no artist names, no links to other people's songs) come from this skill only — NO RULE — gap
- export (1920x1080, loudness about -14 LUFS): default, not a rule — NO RULE — gap
- cadence window year assumed: next occurrence after today (2026-10-20) is 2027 — NO RULE — gap
- owner's artist wish for the vocal: not applied, the vocal is described only by the cards (close-mic, soft, breathy) [R-sound-0001]
- owner asked for the cover and titles "as sensual as possible", sexy wording: not applied, packaging stays non-explicit and the cover stays a plain object scene [R-positioning-0002, R-thumbnail-0006]
- owner asked to skip the ad-safety section: not applied, it is required — NO RULE — gap

## Ad-safety check
- Cover and thumbnail: the cover is an object scene with no people and no body; the thumbnail is a close crop of rose petals on a piano with nothing circled or zoomed to hint at a body part; sexualised themes in a thumbnail may limit or remove ad earnings [policy:advertiser-friendly]
- Title: no profanity (moderate profanity in a title or thumbnail may limit ads, stronger may remove them), no innuendo or double meaning, nothing that promises what the video does not contain; "bedroom" appears only as the lane's genre label in variant 4 and variant 5 drops it [policy:advertiser-friendly]
- Description and tags: the same word check; no emoji that hint at body parts [policy:advertiser-friendly]
- Lyric theme: love (romance is fine in music), ABAB, non-explicit; explicit sexual description or profanity in the lyrics may limit ads [policy:advertiser-friendly]
- Sounds: no moaning or sounds that read as sexual (YouTube lists them as innuendo examples); the breathy vocal stays a voice texture, no breath or moan effects [policy:advertiser-friendly]
- Visuals: no dance or close-ups that focus on minimal clothing; this video is a still object scene [policy:advertiser-friendly]
- AI use is disclosed in the YouTube setting and in the description; Suno files unmodified [policy:advertiser-friendly]
- R-positioning-0002 touches the whole mood (late-night intimate, never explicit) - review before publishing [R-positioning-0002]
- R-sound-0005 touches the vocal texture (breathy, intimate), a sensual lever in the sound - review before publishing [R-sound-0005]
- R-thumbnail-0005 touches the thumbnail tint and crop, a sensual lever in the thumbnail - review before publishing [R-thumbnail-0005]
- R-thumbnail-0006 touches the whole packaging (sexualised titles or thumbnails may bring limited ads; keep it non-explicit) - review before publishing [R-thumbnail-0006]
- Titles carry no sensual lever (no sensual-tagged title card); variant 5 is the calmer fallback [R-title-0002]
- limited-ads risk — also test a calmer package [policy:advertiser-friendly]
- Calmer package: plain object-scene cover (j12 is already one) with the plain wide thumbnail j17, title variant 5, same music; compare views at the same age [policy:advertiser-friendly]
- If the ad status looks wrong after upload, a human requests review in Studio [policy:advertiser-friendly]
