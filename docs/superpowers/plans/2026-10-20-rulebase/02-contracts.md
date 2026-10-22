# Shared contracts — rule base for YouTube music channels (v2, after the 5-lens review)

Every wave-1 session builds against THIS file, so the pieces fit without waiting on each other. Sessions never edit
it: a needed change goes under "Contract requests" in the session report and the lead decides.
Missing value = `""` in CSV and `null` in JSON — never 0. Review that shaped v2: `context/review-2026-10-20.md`.

## 1. Paths

`ROOT` = `/Users/tsunanory/Desktop/niche_finder` (the owner's MAIN checkout). `PLAN_DIR` = `ROOT/docs/superpowers/plans/2026-10-20-rulebase`.
`NOTES` = `/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956` — writable by sessions (the worktree hook blocks writes into ROOT). `DATA_DIR` = `NOTES/data/`.

| What | Where | In git? |
|---|---|---|
| This plan | `PLAN_DIR/` | no |
| Session plans / reports | `$NOTES/Sx-plan.md`, `$NOTES/Sx-report.md` (absolute paths, never in the worktree) | no |
| Code | `rulebase/` inside the session's own worktree (own branch, cut from `main`) | yes, own paths only |
| Input data | `ROOT/analysis_inputs/`, `ROOT/docs/niche-analysis-2026-10-16/data/` — read-only | no |
| Output data | `DATA_DIR` = `$NOTES/data/` (outside git), only the files your brief names | no |

**Path rule.** Any repo-relative path in this folder that starts with `docs/`, `analysis_inputs/`, `КУРС/`, `output/`,
`tmp/`, or is `finder.db`, exists ONLY in `ROOT` (untracked or gitignored) — NOT in your worktree, which is cut from
`main` (6 files). Read it as `ROOT/<path>`. `research/...` exists in both. `~/.claude/...` is under the home directory.
`rulebase/...` is the only path relative to your worktree. Never copy inputs into the worktree, never `git show` them
from other branches. Tests never depend on these paths: they use generated, synthetic fixtures.

Every script starts with the same line (duplicated on purpose — no shared module, no merge conflicts):
```python
DATA_DIR = Path(os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956/data"))
```
- CLI shape: `python3 rulebase/<dir>/<name>.py <subcommand> [flags]`, `--help` works. Network scripts have `run --max N`
  and resume from what is already in `DATA_DIR`.
- Third-party packages only through `uv run --with <pkg> ...` (no requirements.txt, no install into the system Python).
  PEP 723 headers are NOT read when `unittest` imports a module, so test commands pass `--with` explicitly.
- Never name a file after a stdlib module (`select.py`, `queue.py`, `json.py`, `test.py` …).
- Every atom CSV is written as `<name>.tmp` then `os.replace`d onto the final name (no half files).
- No `__init__.py`; tests are `rulebase/<dir>/test_<name>.py`, stdlib `unittest`, run with `-p` for your own file only.

## 2. Source data (as-of 2026-10-15 13:30 UTC)

- `analysis_inputs/uploads-2026-10-15.jsonl` — one line per channel: `channel_id`, `url`, `sheet`, `channel` (API channel
  resource), `uploads`: list of `{id, title, published, duration (s), views, likes (null on 35), comments (null on 2),
  category (string, "10"), tags, description (always present, 88 empty), live (dict or null), thumb (URL: maxresdefault
  on 11,871, hqdefault on 170), lang, title_lang, topics}`, `source`, `live_tab`.
- `docs/niche-analysis-2026-10-16/data/classification-272.csv` — `channel_id, title, url, canonical_niche,
  decision_group, source_basis, target_status, content_origin_label, ai_disclosure_status, notes` (272 rows).
- `analysis_inputs/labels-2026-10-15.json` — `channels[cid]`: `vocal` ∈ {vocal, instrumental, mixed}, `persona` (bool),
  `ai_disclosed` (bool), `explicit` (bool), `season_theme` … — channel-level labeller judgements from text, not audio.
- Do NOT read `niche_canon-*.json` or old lane tables as a lane source. Never RUN any `.py` in `analysis_inputs/` or
  `docs/niche-analysis-2026-10-16/data/` (fetch_*.py spend API units; build_*.py, verify.py, merge_labels.py, niches*.py
  overwrite inputs). To reuse a regex, copy it into your file with a comment naming the source line.

## 3. The one hit rule, lanes, pairs (every step uses these — lesson 3)

- **channels** = exactly the 272 ids in `classification-272.csv` (it already drops the two 404s and Latin Vibe Nation).
- **lane** = `decision_group` verbatim (61 ids). No aliases: relax piano / quiet piano = `quiet_instrumental_reading`,
  bedroom R&B = `bedroom_dark_rnb`, night jazz = `night_cozy_instrumental_jazz`, neo-soul = `coffee_neosoul_chill_rnb`,
  indie folk = `cozy_indie_folk`. Older docs, `lanes_equal_2026_10_16.py` and `docs/2026-10-16-top10-lanes.json` use
  `canonical_niche` names (36 of 272 channels differ; e.g. canonical `relax_ambient` 13 ch = `quiet_instrumental_reading`
  5 + `relax_ambient` 8). Map old numbers by `channel_id` through the CSV, never by name.
- **replicable** = `target_status == "target"` and `content_origin_label == "ai_original"` (123 channels, 41 lanes).
  Analyses filter; they never delete rows.
- **eligible video** = `category == "10"` and `duration >= 1200`.
- **age_days** = `(AS_OF - published).total_seconds() / 86400` as a FLOAT, written unrounded (never `timedelta.days`, which gives 664/4,247),
  AS_OF = `2026-10-15T13:30:00Z`. 2 uploads have age < 0 → `hit`, `vpd` = `""`.
- **window** = eligible and `7 <= age_days <= 30`. **hit** = `1` if window and `views >= 10000`; `0` if window and below;
  `""` outside the window (no verdict, never 0). **vpd** = `views / age_days` for `age_days >= 1`.
- **premiere** = `1` if `live` is non-null. It is a live-metadata PROXY (build_metrics.py:62; verified-evidence.md:29),
  every report writes "premiere proxy" next to any share and also gives the share without them.
- **Expected values** (lead and two reviewers reproduced them 2026-10-20) — any script that builds its own video list
  prints them before doing anything else and stops if they differ: uploads 12,026; eligible 10,924; window 4,066;
  hits 633 (15.57 %, = `docs/niche-analysis-2026-10-16/methodology.md`); channels with window videos 263; lanes 61;
  premiere proxy in window 435 (82 hits); `target` 525/3,636; replicable 294/2,022; all categories 648/4,103.
- **pair rule** (S3, S4, S9): go through the replicable window hits sorted by `video_id`; the partner of a hit is the
  not-yet-used window non-hit of the SAME channel with the closest `age_days`, only if `|Δage| <= 5` days (tie: smaller
  `video_id`). Unpaired hits stay unpaired. Expected (lead, 2026-10-20): 294 hits, 208 partners → 502 core pages.
  Pairs per pilot lane: bedroom_dark_rnb 24 (5 ch), quiet_instrumental_reading 19 (6 ch), coffee_neosoul_chill_rnb 3 (2 ch),
  night_cozy_instrumental_jazz 14 (3 ch, 13 hit premieres), cozy_indie_folk 7 (2 ch).
- **pilot pairs** (S3 fetches them first, S4 captures them): from the pair-rule pairs, 2 pairs in each of `bedroom_dark_rnb`,
  `quiet_instrumental_reading`, `coffee_neosoul_chill_rnb`, `night_cozy_instrumental_jazz`, `cozy_indie_folk` = 20 videos.
  Inside a lane take the first pairs by hit `video_id`, from two different channels when the lane has two. Written once
  by S3 to `DATA_DIR/pilot_pairs.csv` (`lane, pair, role, video_id, channel_id, age_days, views, premiere`); S4 builds the
  same list with the same rule and checks it equals S3's file if that file exists.
- **Known limits** (copy into every report that draws conclusions): survivor set (110 of 385 Sheet channels never
  fetched → no failing-channel control group); views are cumulative, not the owner's keyword-relative VPH; 99.4 % of
  uploads are from 2026-07-01..10-15 (Jul 626, Aug 3,265, Sep 5,320, Oct 2,800), so no prior-year or winter/spring
  curve; season words in titles exist mainly for christmas, autumn, summer, halloween, winter; most other US holidays have
  ~0 titles (exact counts: S1's axes in `atoms_meta.csv`, printed by S9 in every compare head — rules on empty tags are
  hypotheses with no corpus n); 1–12 channels per lane except out_of_ta (32) and electronic_dance (19); no lo-fi lane, no dance-R&B lane;
  tracklists only on 22.5 % of eligible videos (9 of 212 in bedroom_dark_rnb).
- **Not observable for other people's channels** (creator-only): impressions, CTR, average view duration, retention %,
  Test & Compare thumbnail results, per-region thumbnails. Proxies, always labelled in the `metric` text: CTR → `hit`
  (views-based) and thumbnail atoms vs hit = "proxy for CTR"; retention → the "Most replayed" heatmap (relative replay
  intensity, NOT retention) + likes per 1k = "proxy for retention".

## 4. Atom files (one row per `video_id` unless said; join key `video_id`, plus `channel_id`)

CSV, UTF-8, header row, comma, RFC 4180 quoting. Lists `;`-joined. Times in seconds.

### 4.1 `atoms_meta.csv` — S1 (stored data only, no network)
`video_id, channel_id, lane, canonical_niche, target, content_origin, vocal_label, persona_label, published, age_days,
duration_s, views, likes, comments, vpd, eligible, window, hit, premiere, title_len, title_has_year, title_template,
season, function, mood, vocal_hint, has_chapters, track_count, tracks_source, desc_len, tags_count, thumb_url`
- `target` = `target_status` value; `content_origin` = `content_origin_label` verbatim; `vocal_label` ∈ {vocal,
  instrumental, mixed}; `persona_label` ∈ {0, 1}. No raw title text is stored in this file (privacy + 30-day rule):
  only derived columns. `thumb_url` = the jsonl `thumb`.
- `season`, `function`, `mood`: `;`-joined §6 tags matched in the **title only** (whole word). Description and tags are
  keyword-stuffed (e.g. "reading" in 26.5 % of window descriptions vs 0.6 % of titles) and are NOT used for axes in v1.
- `vocal_hint`: `vocal` | `instrumental` | `""` from title words (instrumental / no vocals / piano only vs lyrics / feat. / vocal).
- `has_chapters` = 1 if the description has ≥ 3 timestamp lines (`m:ss`, `mm:ss`, `h:mm:ss` at line start) and the first is
  `0:00`, else 0; `track_count` = number of those lines when `has_chapters`, else `""`; `tracks_source` = `desc` or `""`.
- `title_template` = lowercased title, digit runs → `#`, whitespace collapsed, nothing else (so `Vol.51` ≡ `Vol.7`).
  (It is derived text, kept in DATA_DIR only.)

### 4.2 `atoms_thumb.csv` — S2 (public CDN `i.ytimg.com`, no login)
`video_id, channel_id, fetched_at, thumb_res, w, h, phash, palette, red_share, warm_share, sat_mean, val_mean,
contrast, has_text, text_share, face_count, layout, reuse_group, reuse_prev_dist`
- Image = the stored `thumb` URL. `thumb_res` = `maxres` | `hq`; for `hq` (4:3 with bars) crop to the central 16:9 area
  (480×270: 45 px off top and bottom) before ANY measurement.
- `palette` = top-5 hex (Pillow median-cut quantize). `red_share` = share of pixels with hue in [345°, 15°] and S ≥ 0.35
  and V ≥ 0.25; `warm_share` = hue in [345°, 60°], same floors. `contrast` = std of luma / 255. `sat_mean`, `val_mean` in 0–1.
- `phash` = 64-bit DCT pHash hex on the 16:9 area resized to 32×32. `reuse_group` = `""` for singletons, else `g<n>`:
  union-find over ALL measured thumbnails across channels with Hamming ≤ 8. `reuse_prev_dist` = Hamming distance to the
  previous MEASURED upload of the same channel by publish time (`""` for the first).
- `has_text`, `text_share`: tesseract word boxes with conf ≥ 60, area share. `face_count` = `""` in v1 (not in the prompt).
- `layout` ∈ {`center`, `thirds`, `full-bleed`, `split`} from edge-mass centre (S2 documents the thresholds).

### 4.3 `atoms_watch.csv` — S3 (anonymous watch-page GET, no login, no browser)
`video_id, channel_id, fetched_at, http_status, heat_n, heat_peak1_s, heat_peak2_s, heat_peak3_s, heat_peak1_score,
heat_intro_drop, heat_mean, chapters_n, track_at_60s, track_at_peak1, track_at_peak2, peak_track_is_first`
- Heatmap: in the page's JSON, the entity mutation `payload.macroMarkersListEntity.markersList` with
  `markerType == "MARKER_TYPE_HEATMAP"`, markers `{startMillis, durationMillis, intensityScoreNormalized}` (~100; lead
  verified on `jwtCme-Xpc8` 2026-10-20). Peaks = top-3 local maxima ≥ 2 markers apart, marker 0 skipped; `heat_peakN_s`
  = marker start in seconds; `heat_intro_drop` = marker[0] − mean(markers[1:5]). No markers → `heat_n = 0`, rest `""`.
- Chapter titles: player-data chapters first, else description timestamps. `track_at_*` = the title of the chapter
  covering that second. Track titles ARE stored here (they are needed for "which track plays where"); they stay in
  `DATA_DIR`, never in git.
- Raw HTML is never stored; per video only the extracted JSON `DATA_DIR/watch/<video_id>.json` =
  `{"video_id", "fetched_at", "http_status", "duration_s", "heat_n", "heat_markers": [[start_ms, duration_ms, score], …],
  "chapters": [{"start_s": 0, "title": "…"}], "chapters_source": "player|desc|none", "probe": {…}}` (markers and chapters kept so
  peaks and tracks can be re-derived offline). `watch.py run` rewrites `atoms_watch.csv` atomically from all `watch/*.json`
  after every page.

### 4.4 `atoms_frames.csv`, `atoms_audio.csv` — S4 (fresh headless browser, no login; real runs only after the lead's go)
`atoms_frames.csv`: `video_id, channel_id, fetched_at, probes, motion_mean, static, animated, visual_kind, loop_s,
cuts_per_min, mascot_hint`
- Frames are pHashed and differenced IN MEMORY — no frame image is ever written to disk.
- `motion_mean` = mean absolute pixel difference between consecutive sampled frames inside one shot (grayscale,
  downscaled to 64×36, frames across a cut excluded). Threshold `T` documented by S4.
- `static` = 1 if consecutive phash distance ≤ 4 AND `motion_mean < T`; `animated` = 1 if `motion_mean >= T`.
- `visual_kind` ∈ {`still`, `subtle_loop`, `slideshow`, `full_motion`}: still = static; subtle_loop = phash ≤ 4 but
  motion ≥ T; slideshow = cuts > 0 and motion < T; full_motion = motion ≥ T and phash varies.
- `loop_s` = smallest period P with frames t and t+P near-identical across the window (`""` if none); `cuts_per_min` =
  phash jumps ≥ 20 per sampled minute; `mascot_hint` = `""` in v1.
`atoms_audio.csv` (one row per CLIP): `video_id, channel_id, fetched_at, clip_at_s, clip_reason, bpm, bpm_octave_flag,
key, key_conf, vocals, genre_tags, mood_tags, instrument_tags, lyrics_lang, lyrics_theme, rhyme_scheme, words_per_min`
- `clip_reason` ∈ {`60s`, `peak1`, `peak2`, `pct25`, `mid`, `chapterN`}: peak1/peak2 only from the video's `atoms_watch.csv`
  row when `heat_n > 0` (`clip_at_s = heat_peakN_s`); chapter starts from `watch/<id>.json` `chapters[].start_s`; fallbacks `60s`, `pct25`, `mid` (= 50 %); `chapterN` = one clip per chapter for up to 5
  chapters when the video has chapters (so a BPM range means tracks, not positions).
- `bpm_octave_flag` = 1 if the raw beat-tracker value was halved/doubled to fit the genre window; `vocals` = 1/0 from the
  transcript (≥ 8 words after dropping segments with no_speech_prob ≥ 0.6); `key_conf < 0.5` → key `""`.
- `lyrics_theme` ∈ {love, heartbreak, longing, desire, night, nostalgia, faith, nature, travel, party, self_worth, none};
  `rhyme_scheme` ∈ {AABB, ABAB, ABCB, free, ""}. The transcript text is never printed, logged or saved.

### 4.5 `atoms_autoframes.csv` — S2 (public CDN, 3 auto-frames YouTube makes for every video)
`video_id, channel_id, fetched_at, d12, d23, d13, static_proxy`
- Images `https://i.ytimg.com/vi/<id>/hq1.jpg`, `hq2.jpg`, `hq3.jpg` (bars cropped as in §4.2), pHash each;
  `dXY` = Hamming distances; `static_proxy` = 1 if all three ≤ 4. A PROXY: three frames only, blind to loops and small
  motion — every report says "static proxy (3 auto-frames)". It is what makes the animated-vs-static comparison possible
  beyond S4's 20-video pilot.

## 5. Portraits — S9

Files: `DATA_DIR/portraits/<channel_id>.json` (shape below), `DATA_DIR/portraits_lane.json` (`{lane: portrait-shaped
object}`), `DATA_DIR/portraits.csv` (one row per channel: `channel_id, handle, lane, target, content_origin, n_videos,
n_eligible, n_window, hits, hit_rate, vpd_median, cov_meta, cov_thumb, cov_autoframes, cov_watch, cov_frames,
cov_audio`, then one column `<block>.<facet>.<key>` per leaf, dict/list leaves JSON-encoded).

```json
{
  "channel_id": "UC…", "handle": "@…", "lane": "quiet_instrumental_reading", "target": "target",
  "content_origin": "ai_original", "as_of": "2026-10-15T13:30:00Z",
  "n_videos": 0, "n_eligible": 0, "n_window": 0, "hits": 0, "hit_rate": null, "vpd_median": null,
  "coverage": {"meta": 0, "thumb": 0, "autoframes": 0, "watch": 0, "frames": 0, "audio": 0},
  "facets": {
    "sound":     {"vocal_label": null, "vocal_share": null, "bpm_median": null, "bpm_range": null, "bpm_n_clips": null, "key_top": null, "tracks_per_video": null, "lyric_themes": null, "rhyme_top": null},
    "visual":    {"static_share": null, "static_proxy_share": null, "visual_kind_top": null, "loop_s_median": null, "cuts_per_min": null, "animated_share": null, "persona_label": null},
    "thumbnail": {"red_share_median": null, "palette_top": null, "text_share": null, "layout_top": null, "reuse_inside": null, "reuse_cross_group": null},
    "title":     {"len_median": null, "year_share": null, "templates": null},
    "length":    {"duration_median_min": null, "duration_iqr_min": null},
    "cadence":   {"uploads_per_week": null, "weekday_mode": null, "hour_mode_utc": null},
    "axes":      {"base": null, "season": null, "function": null, "mood": null},
    "engagement":{"heat_intro_drop_median": null, "heat_peak_rel_median": null, "likes_per_1k": null, "comments_per_1k": null, "premiere_share": null}
  },
  "facets_hit": {"…": "same keys as facets, computed only over hit == 1 videos"},
  "n": {"facets": {"<facet>.<key>": 0}, "facets_hit": {"<facet>.<key>": 0}}
}
```
**Leaf definitions** (videos = eligible videos of the channel unless said):
- `vocal_share` = share of videos with vocal = 1, where vocal = `atoms_audio.vocals` (any clip) if the video has audio
  rows, else `vocal_hint == "vocal"` → 1, `"instrumental"` → 0, `""` → excluded. `vocal_label` = the channel label.
- Audio rows are collapsed to one value per video first (median bpm, any-vocal). `bpm_range` = [min, max] of per-video
  bpm with `bpm_n_clips`; printed as "sampled range". `key_top` = most common key.
- `tracks_per_video` = median `track_count` where non-empty. `static_share` from `atoms_frames`, `static_proxy_share`
  from `atoms_autoframes` — never merged into one number.
- `reuse_inside` = share with `reuse_prev_dist <= 8`; `reuse_cross_group` = share whose `reuse_group` holds ≥ 2 channels.
- `heat_peak_rel_median` = median `heat_peak1_s / duration_s`. `axes.base` = `{lane: 1.0}`; other `axes.*` = `{tag: share
  of videos whose title has the tag}` (a video may carry several tags).
- Lane portrait (`portraits_lane.json[lane]`) aggregates REPLICABLE channels only (`target` + `ai_original`); a lane with
  none gets null leaves and `n_channels: 0`. Per-channel portraits are still written for all 272. Facet leaves: numeric =
  median over those channels with a non-null value; map/list = top-3 entries by mean share. Top-level counts are SUMS (never
  medians): `n_videos`, `n_eligible`, `n_window`, `hits`; plus `n_channels` (replicable channels in the lane),
  `n_hit_channels` (of them with ≥ 1 hit), `n_channels_all` (all channels in the lane, reference). In a lane object each
  value of `n.facets[k]` / `n.facets_hit[k]` is `{"videos": N, "channels": M}`. A facet with no source rows stays `null`.

**Compare outputs** (S9): `DATA_DIR/compare/lane-<lane>-hit.md`, `lane-<lane>-channel.md`, `keywords.md`, `lanes-<name>.md`,
`intersections.md` + `intersections.csv` (`combo, lane, n_videos, hits, hit_rate, baseline, best_single_rate,
lift_over_best_single, hit_channels, independent_units, label`), `facet-cross-<lane>.md`. Every number with its `n`.
Every ranked list and `--split hit` uses replicable channels only; baselines are replicable (lane rate; a combo without a lane
uses 294/2,022 = 14.54 %). All-channel rows (15.57 %) may follow in a table labelled "reference, not replicable".

## 6. Axis vocabulary ("arteries") — fixed; extend only via the lead

- **base** = the lane (§3).
- **season** (US calendar): `new_year, new_years_eve, mlk_day, valentines, presidents_day, st_patricks, easter,
  mothers_day, memorial_day, fathers_day, juneteenth, july_4th, summer, back_to_school, labor_day, autumn, halloween,
  thanksgiving, black_friday, winter, christmas_eve, christmas, hanukkah, kwanzaa, spring`.
- **function**: `sleep, study, reading, work_focus, driving, relax, morning_coffee, late_night, rain_cozy, cooking,
  workout, meditation_yoga, date_night, party, gaming, cleaning, spa_massage, baby_sleep`.
- **mood**: `calm, sad, romantic, sensual, dark, dreamy, happy, uplifting, nostalgic, energetic, playful_slow, mysterious, epic`.
  (`sensual` carries an ad-suitability warning wherever it is recommended — §8 `adsafety`.)
Word lists per tag: `rulebase/atoms/axes.json` (S1; whole word, case-insensitive, multi-word phrases; "Santa" ≠ Santana,
"carol" ≠ Carolina, "fall asleep" → sleep, "fall vibes" → autumn). Tags are unique across the three lists.

## 7. Rule card — S5 (`rulebase/rules/<facet>/<id>.md`, tracked in git)

```markdown
---
id: R-thumbnail-0003
facet: thumbnail
scope: any
tags: []
statement: "Red-dominant thumbnails get more hits"
lever: [red_share]
direction: increase
value: ">= 0.30"
status: hypothesis
confidence: low
evidence:
  - source: "docs/2026-10-15-top-niches-v2.md:120"
    n: "29/120"
    metric: "hit (views-based proxy for CTR)"
osborn: none
test: "within-lane: hit rate red_share >= 0.30 vs < 0.30, window videos, n per group"
conflicts: []
created: 2026-10-20
---
Why it might work, caveats, what would reject it.
```
- `facet` ∈ {sound, visual, edit, thumbnail, title, description, length, cadence, season, function, positioning, channel}.
- `scope` ∈ {`any`, `music`, one lane id from `rulebase/rules/lanes.txt` (the 61 decision_group ids, written by S5 from the
  CSV), `niche:<slug>` for a non-music niche}. A card whose evidence is an old-taxonomy row gets `scope: music` and names
  the old lane and its n in the evidence text.
- `tags` = list of §6 season/function/mood tags the card is about; `[]` = applies regardless of axis. Required non-empty
  when `facet` is `season` or `function`.
- `lever` = list of atom column names (§4) or `[none]`. `direction` ∈ {increase, decrease, set, include, exclude}.
- `status` ∈ {hypothesis, supported, rejected, owner_rule}; `confidence` ∈ {low, medium, high}; `osborn` ∈ {substitute,
  combine, adapt, modify, magnify, minify, put_to_other_use, eliminate, reverse, rearrange, none}.
- `evidence` is required for every status. `owner_rule` needs an owner source (`OM:<line>` of
  `docs/2026-10-14-project-context-sources/owner_messages.md`, a project-context `R<n>`, a memory file, `00-prompt.md:<line>`,
  `docs/2026-10-16-youtube-access-rule.md:<line>`, or `01-master-plan.md:<line>` for a Global-Constraint-11 red line the lead
  adopted); without one the card is a `hypothesis`.
- `n` grammar: `"k/N"` (one group), `"k1/N1 vs k2/N2"` (comparison), a bare integer `"N"`, or a no-sample value:
  `"owner statement"`, `"vendor statement"`, `"course statement"`, `"research statement"` — only with `confidence: low`, and
  never with `status: supported` except a vendor statement. `confidence: high` needs every N ≥ 30, within lane, age-aligned.
- **Frontmatter grammar** (S5 `index.py` and S6 `pack.py` implement exactly this, stdlib only): the block between the
  first two `---` lines; one `key: value` per line; value = bare scalar (word, number, `YYYY-MM-DD`), a double-quoted
  string (no escapes), or an inline list `[a, b]` / `[]`; ` #` outside quotes starts a comment; `evidence:` is the only
  block list: items `  - source: "…"` followed by `    n: "…"` and `    metric: "…"`. Files named `INDEX.md` are skipped.
  Both test suites parse the example above verbatim and assert: `id == "R-thumbnail-0003"`, `tags == []`,
  `lever == ["red_share"]`, `conflicts == []`, `created == "2026-10-20"`, `evidence == [{"source":
  "docs/2026-10-15-top-niches-v2.md:120", "n": "29/120", "metric": "hit (views-based proxy for CTR)"}]`.
- Index: `rulebase/rules/INDEX.md`, rewritten by `python3 rulebase/rules/index.py` (`--rules DIR`, `--no-write`, `--next-id FACET`).

## 8. Formula pack — S6 (`python3 rulebase/formula/pack.py --lane <id> [--channel <cid>] [--season T] [--function T] [--mood T]`)

```json
{"target": {"lane": "…", "channel": null, "season": null, "function": null, "mood": null},
 "portrait": {"source": "facets_hit | facets", "n_hit_videos": 0, "n_channels": 0, "…": "portrait blocks"},
 "owner_rules": [{"id": "R-…", "facet": "…", "statement": "…"}],
 "rules": [{"id": "R-…", "facet": "…", "statement": "…", "status": "…", "confidence": "…", "value": "…", "tags": []}],
 "modules": {"sound": [], "visual": [], "edit": [], "thumbnail": [], "title": [], "description": [], "length": [],
             "cadence": [], "season": [], "function": [], "positioning": [], "channel": [], "adsafety": []},
 "gaps": ["…"]}
```
- Card selection: scope `any` ⊃ `music` ⊃ the lane (a `niche:` card only for that niche); status ≠ rejected; a card with
  non-empty `tags` passes only if one requested `--season/--function/--mood` value is in its tags; a card with `tags: []`
  always passes. Order inside a module: owner_rule → supported → hypothesis, then confidence high → low.
- Every §7 facet has its module key; a card with an unknown facet is an error (exit 1), never dropped. All owner_rule
  cards are also copied to `owner_rules` (printed first in every build sheet). Conflict (same lever, opposite direction):
  keep the stronger, list the other in `gaps`; an owner_rule is never dropped.
- `modules.adsafety` = ids of in-scope, non-rejected cards (the `tags` filter does NOT apply here) whose `tags` contain
  `sensual` OR whose `statement`/`value` contains (case-insensitive) `limited ads`, `sexualised`, `sexualized` or `explicit`.
  Such a card appears in its facet module only if it also passes the tags filter.
- `--lane` also accepts `niche:<slug>`: then select scope `any` + that exact `niche:<slug>` (never `music`, never a lane);
  portrait = `portraits_lane.json["niche:<slug>"]` if present, else a `gaps` line and exit 0.
- Portrait: without `--channel` → `portraits_lane.json[lane]`; use `facets_hit` iff lane `hits` ≥ 30 and `n_hit_channels` ≥ 3;
  output `n_hit_videos` = `hits`, `n_channels` = `n_hit_channels`. With `--channel` → `portraits/<cid>.json`, `facets_hit` only if
  its own `hits` ≥ 30. Otherwise `facets` + a `gaps` line `no hit-based portrait: n_hit_videos=<k>`. Unknown lane (not a
  known lane and not `niche:`) → exit 2 with the list of known lanes. Never glob `portraits*`.

## 9. Build-sheet jobs — S6 (`build-sheet.json`, next to every build-sheet `.md`)

```json
{"lane": "…", "tags": [], "jobs": [
  {"id": "j03", "job": "suno_track | cover | loop | thumbnail | titles | description | montage_spec",
   "prompt": "…", "rule_ids": ["R-…"], "depends_on": ["j01"]}]}
```
`id` unique inside the file; `depends_on` lists ids; one `suno_track` job per track; `loop` depends on `cover`; `montage_spec`
depends on every `suno_track` and the `loop`; no cycles. Idempotency key of a job = `<lane>/<sorted tags>/<id>`. S8's queue and
the bot consume this shape.
