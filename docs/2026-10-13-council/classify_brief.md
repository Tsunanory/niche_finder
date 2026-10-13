# Brief: assign every YouTube channel to ONE niche

Input: `/Users/tsunanory/Desktop/niche_finder/analysis_inputs/profiles-2026-10-13.json` — 119 channel profiles
(found_by = search phrases that found it; suggest_terms = tags seen on it; top_long = its most viewed 20+ min videos as
"views | date | title"; latest_long; description; keywords; langs). Read the WHOLE file. Read-only: write nothing.

Goal: group channels into music niches a NEW YouTube channel could enter (long 1–4 h music videos). A niche = genre +
era + mood/use that a viewer would search for and that the channels really share in their videos (look at ALL the
top_long titles, not only one hit). Use found_by, suggest_terms, titles, description, keywords together.

Start from this draft taxonomy (key — meaning). Use it when it fits; you MAY split a draft niche or add a new key when
≥2 channels clearly share something the draft misses; say so in `new_niches`. Don't create one-channel niches unless the
channel fits nothing (then use the closest key, or `other_<short>`).

- outlaw_country_rap — dark/outlaw country RAP, explicit, "F*CK…" titles, Hellfire/biker-rap
- dark_country_gothic — dark country / western gothic / southern gothic / biker rock WITHOUT rap
- vintage_country_instrumental — vintage/classic country & western instrumentals (banjo, pedal steel, harmonica, "Western vibes")
- folk_oldtime_gospel — folk, appalachian, old-time, country gospel songs
- romantic_oldies_50s60s — "Golden Era of Love Songs", romantic 50s–60s oldies, crooners, girl-pop
- love_songs_70s90s — "Romantic Love Songs 70s 80s 90s" compilations, soft rock love ballads
- rock_n_roll_50s — 1950s rock'n'roll, rockabilly, doo-wop, jukebox
- nostalgia_scenes — "A cozy morning in a 1959 town", "Vintage café in 1955", old radio jazz ambience: scene/story + period music
- g_funk_lowrider — G-funk, West Coast, lowrider, chicano rap grooves
- rap_classics_90s00s — 90s/2000s rap compilations: Southern, Memphis, Houston, gangsta, East/West Coast
- smooth_jazz_sax — smooth jazz & soul R&B instrumental, saxophone, lounge
- vintage_jazz — vintage/old jazz records, organ jazz, 50s–60s jazz
- balearic_chillout — Café del Mar, Ibiza, Mediterranean beach lounge
- blues — delta blues, boogie, electric/live blues, blues-rock
- flamenco_fusion — flamenco/Spanish guitar fusion
- classic_rock_live — classic rock tributes, live archives, music-history docs
- oldies_hits_mix — general 70s/80s/90s hits mixes, Motown/soul classics, reggae oldies
- electronic_dance — techno, trance, house, rave, EDM
- synth_cyberpunk — darksynth, cyberpunk, chillwave, retrowave
- dark_trap_horror — dark trap, horrorcore
- christmas_oldies — Christmas classics/carols
- relax_ambient — piano + nature, sleep, healing, cozy seasonal ambience without a period story
- out_of_ta_<lang> — the main audience is NOT USA/Germany/France: Hindi/Indian, OPM/Filipino, Korean, Chinese, Spanish-language
  (Latin/pentecostal), Nigerian; also kids/nursery rhymes → `out_of_ta_kids`. Use the language/region in the key.

Return JSON only:
{"channels": {"<channel_id>": {"niche": "<key>", "confidence": 0.0-1.0, "why": "<≤15 words: the evidence>"}},
 "new_niches": [{"key": "...", "meaning": "...", "channels": n}],
 "hard_cases": ["<channel_id>: <why it could go two ways>"]}
Every one of the 119 channel ids must appear exactly once.
