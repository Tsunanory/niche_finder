# Length, edit, cadence

## Length and edit (sources: `length`, `edit` cards; portrait `length`, `visual.cuts_per_min`)
- Duration target (the single rule): the `length` card's range - take `portrait.length.duration_median_min` if it lies inside, else the midpoint; no card: the median with its IQR and n. A target you computed is `default, not a rule`. Track count x planned track length must fit it.
- Cut tempo: `edit` card (crossfade seconds, hard cuts) or `portrait.visual.cuts_per_min`; else gap.
- Export (resolution, loudness): no card means `default, not a rule` plus a Gaps line. Loudness work applies to the video mix only; the
  original Suno files stay unmodified.
A card with a lever you cannot map to a number (for example "cuts per minute <= 1") is quoted as written, not reinterpreted.

## Cadence (sources: `cadence` cards of the requested season, owner rule, portrait `cadence`)
- Window: the season's cadence card (date window or "N days before"), converted to dates only when the card names the holiday date.
  A holiday date without a year takes the next occurrence on or after today (today = the day you run); name the year you chose under Gaps.
  No cadence card for the season: write `- Window: NO RULE — gap` and, in a second bullet, the holiday's own date (a calendar fact, not a rule):
  fixed - valentines 14 Feb, st_patricks 17 Mar, juneteenth 19 Jun, july_4th 4 Jul, halloween 31 Oct, christmas_eve 24 Dec, christmas 25 Dec,
  new_years_eve 31 Dec, new_year 1 Jan; floating - mlk_day 3rd Mon Jan, presidents_day 3rd Mon Feb, mothers_day 2nd Sun May, memorial_day last Mon May,
  fathers_day 3rd Sun Jun, labor_day 1st Mon Sep, thanksgiving 4th Thu Nov, black_friday the day after. Easter, Hanukkah, Kwanzaa and the weather seasons
  (summer, autumn, winter, spring, back_to_school): gap, no date.
- Rhythm: at most about 2 long uploads per week per channel (owner rule id).
- Lane habit: `portrait.cadence.weekday_mode` and `hour_mode_utc` (UTC), labelled "lane habit", not a rule.
- No season requested -> "NO RULE — gap" for the window.
