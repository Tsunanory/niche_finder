# data-needs.md - template and the starter relevance matrix

The run writes `$DATA_DIR/osborn/<lane>-data-needs.md` with exactly these two tables, in this order. This is the
data-collection method built on the go: the questions you could not answer decide what to collect next, and the
matrix judges every atom for the niche family you are in and for the others.

## Table 1 - questions -> atoms -> collector

Two blocks in the one table (first column `Block` = A or B, then the row id A1.. / B1..):
- **A. Disagreements and doubts**: files that contradict each other or a card (channel / hit / video counts that do
  not match, a leaf whose n exceeds the coverage behind it), placeholder or constant columns, undefined labels. State
  which side you used and why (the leaf with its n).
- **B. Missing atoms**: one row per ATOM, listing every question id (lens log) that needs it; plus one row for each test the stored atoms cannot run at all (an experiment on the owner's own channel). The cheapest collector and blocker are written once per atom.

| Block | Row | Question (lens) | Atom needed | Exists? (file.column, n) | Cheapest collector | Blocker |
|---|---|---|---|---|---|---|
| B | B1 | does loop length separate hits? (modify) | `loop_s` | no - `atoms_frames.csv`, pilot only | S4 capture (needs the owner's informed yes) or the owner's own channel test | owner decision |

- "Exists?" names the file and column and the count behind it, or `no`. A leaf that is `null` in the portrait is `no`.
- An atom outside the contract (e.g. channel size, a demand measure) has no collector in this order: write "new collector (name it)" or "owner's own channel".
- Cheapest collector, in this order: stored data already on disk (`atoms_meta`) -> public CDN thumbnails (`atoms_thumb`,
  `atoms_autoframes`) -> one anonymous watch-page read per video, at most the owner's daily number (`atoms_watch`) ->
  browser capture of frames/audio (`atoms_frames`, `atoms_audio`; only after the owner's informed yes) -> an experiment
  on the owner's own channel. Never a logged-in browser, never the API search, never stored media.
- Blocker: owner decision, quota, access rule, `YT_STOP` (the stop file exists; it blocks every YouTube collector, the CDN thumbnail fetch included), none.

## Table 2 - relevance matrix: atom x niche family

Families: **music** (instrumental or vocal background music), **voice** (voice / ASMR / narration: "sound" becomes voice
and ambience), **visual** (visual-only: scenery, ambient, screen content). Cells: `relevant`, `not`, `unknown`, each with
a reason. A cell says whether the atom MATTERS for that family (design); whether the lane has the data is a separate question (a `null` leaf makes a Table 1 row, never a `not`). Tag each Reason `[design]` or `[data]` when both apply. A music-lane run adds Table 1 rows for unknowns in the music column only; voice and visual columns create rows when the niche is in that family. Start from this matrix, change a cell only with a reason, and add atoms the niche needs.

| Atom | music | voice | visual | Reason (one line) |
|---|---|---|---|---|
| `vocal_label`, `vocals` | relevant | relevant (voice present, who speaks) | not | the sung/spoken layer is the product |
| `bpm`, `key`, `bpm_octave_flag` | relevant | not (speech rate `words_per_min` instead) | not | tempo and key describe music only |
| `track_count`, `track_at_*` | relevant | unknown (segment count?) | not | tracklists exist for music mixes |
| `lyrics_theme`, `rhyme_scheme` | relevant if vocal | unknown (topic of the speech) | not | needs a transcript the project must not store |
| ambience kind (rain, kitchen, room) | unknown | relevant | unknown | not in the contract; a new atom |
| `static`, `animated`, `visual_kind`, `loop_s` | relevant | relevant | relevant | the picture exists in every family |
| `cuts_per_min` | unknown | relevant | relevant | pacing of edits matters when the picture moves |
| `persona_label`, `mascot_hint` | relevant | relevant | unknown | a face or character is a lane-level choice |
| `red_share`, `palette`, `layout`, `text_share`, `contrast` | relevant | relevant | relevant | the thumbnail is the same object in every family |
| `title_template`, `title_len`, `title_has_year` | relevant | relevant | relevant | titles are text everywhere |
| `season`, `function`, `mood` tags | relevant | relevant (check the vocabulary fits) | relevant | the three axes are niche-independent by design |
| `duration_s` | relevant | unknown (viewer pattern differs) | unknown | long-form is a music-channel owner rule, not a law |
| `uploads_per_week`, weekday, hour | relevant | relevant | relevant | cadence is channel-level |
| `heat_*` (most-replayed shape) | relevant | relevant | relevant | replay intensity is not retention; same caveat everywhere |
| `premiere` | relevant | unknown | unknown | live metadata is only a proxy |
| `likes_per_1k`, `comments_per_1k` | relevant | relevant (comments may matter more) | relevant | engagement proxies |

Rules for the table: "unknown" is an honest answer and creates a Table 1 row; never write `relevant` for an atom that
nothing in the data supports; for a non-music niche every music-only atom is `not`, and the cards that use it must not
exist with scope `music`.
