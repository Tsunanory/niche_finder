# Length, edit, cadence

## Length and edit (sources: `length`, `edit` cards; portrait `length`, `visual.cuts_per_min`)
- Duration: the `length` card; else `portrait.length.duration_median_min` with the IQR and n. Track count x planned track length must fit it.
- Cut tempo: `edit` card (crossfade seconds, hard cuts) or `portrait.visual.cuts_per_min`; else gap.
- Export (resolution, loudness): no card means `default, not a rule` plus a Gaps line. Loudness work applies to the video mix only; the
  original Suno files stay unmodified.
A card with a lever you cannot map to a number (for example "cuts per minute <= 1") is quoted as written, not reinterpreted.

## Cadence (sources: `cadence` cards of the requested season, owner rule, portrait `cadence`)
- Window: the season's cadence card (date window or "N days before"), converted to dates only when the card names the holiday date.
  A holiday date without a year takes the next occurrence after today; list that assumption under Gaps.
- Rhythm: at most about 2 long uploads per week per channel (owner rule id).
- Lane habit: `portrait.cadence.weekday_mode` and `hour_mode_utc` (UTC), labelled "lane habit", not a rule.
- No season requested -> "NO RULE — gap" for the window.
