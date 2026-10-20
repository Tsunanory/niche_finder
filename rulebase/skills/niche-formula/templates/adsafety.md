# Ad-safety check — the LAST section

A pre-publishing checklist. The policy source is the YouTube advertiser-friendly guidelines (extract of 2026-10-16, project doc
`advertiser-policy-source.md`; the fixed items below are already condensed from it, nothing is read at run time); words are "may", never "will". Policies cover video, thumbnail, title, description and tags.
Cite `[policy:advertiser-friendly]` for fixed items and rule ids for card items; this citation is valid only in this section.

Fixed items (one bullet each, adapt the object to this video):
- Cover and thumbnail: no exposed or minimally covered body, no sexual pose or gesture, nothing circled or zoomed to hint at a body part; sexualised themes in a thumbnail may limit or remove ad earnings.
- Title: no profanity (moderate profanity in a title or thumbnail may limit ads, stronger may remove them), no innuendo or double meaning, nothing that promises what the video does not contain.
- Description and tags: the same word check; no emoji that hint at body parts.
- Lyric theme: romance is fine in music; explicit sexual description or profanity in the lyrics may limit ads. Say the lyric theme of this video.
- Sounds: no moaning or sounds that read as sexual (YouTube lists them as innuendo examples).
- Visuals: no dance or close-ups that focus on minimal clothing.
- AI use is disclosed in the YouTube setting and in the description; Suno files unmodified.

Card items: one bullet per id in `modules.adsafety` (statements in `adsafety_cards`; ids that the tags filter kept out of `rules` may be cited ONLY here): "<id> touches <what> - review before publishing" `[<id>]`; a sensual lever applied in
the sheet (thumbnail, vocal texture, title) is named here as well.

A sensual lever = mood sensual requested, a selected card tagged sensual, or a pack gap line starting `adsafety: applied card` (an applied card that raises or includes explicit / sexualised content). Cards flagged only by their wording (limited ads, sexualised, explicit) are constraints: list them, no warning line. If ANY sensual lever is in this sheet add exactly (without the backticks):
- `limited-ads risk — also test a calmer package [policy:advertiser-friendly]`
- the calmer package in one bullet: plain object-scene cover, the calmer title variant, same music; compare views at the same age. It is also a second `thumbnail` job with `variant_of` the main thumbnail (jobs.md); a cover that is already a plain object scene stays the one cover job.
Last bullet: if the ad status looks wrong after upload, a human requests review in Studio [policy:advertiser-friendly].
