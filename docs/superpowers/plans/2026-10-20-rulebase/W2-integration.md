# W2 — Integration (NOT started; starts only after the lead's review and the owner's word "merge")

**Goal:** turn the nine wave-1 pieces into the first real rule base and two build sheets, and answer the prompt's
headline comparison with numbers. Outputs go to `DATA_DIR/w2/`.

**Inputs:** wave-1 branches (names in `$NOTES/Sx-report.md`), `02-contracts.md`, all reports.

## Steps
1. Lead review of every branch: full diff read, tests run by the lead, contract and owner-rule compliance; fixes go back
   to the same session (SendMessage), not a new one.
2. With the owner's "merge": branch `rulebase/integration` from `main`; merge S1, S9, S2, S3, S4, S5, S6, S7, S8 (no file
   overlaps by design — a conflict means a session wrote outside its paths: stop and find out). Run every test command:
   S1 `python3 -m unittest discover -s rulebase/atoms -p 'test_meta.py'` and `-p 'test_axes.py'`; S9 `… -s rulebase/portraits
   -p 'test_portrait.py'` and `-p 'test_compare.py'`; S2 `uv run --with pillow --with numpy python -m unittest discover -s
   rulebase/atoms -p 'test_thumbs.py'`; S3 `python3 -m unittest discover -s rulebase/atoms -p 'test_watch.py'`; S4
   `uv run --with pillow --with numpy --with playwright python -m unittest discover -s rulebase/atoms -p 'test_frames.py'`
   (+ `test_capture.py`, `test_audio_atoms.py`; audio tests never import analyze.py in-process); S5 `python3 -m unittest discover -s rulebase/rules -p 'test_index.py'`;
   S6 `python3 -m unittest discover -s rulebase/formula -p 'test_pack.py'`.
3. Full runs: `meta.py build` → `thumbs.py run` (all eligible) → `watch.py run` (remaining sample, within the owner's cap)
   → `capture.py run` (only if the owner released it; ≤ 20/day) → `portrait.py build` + `--lanes` → all `compare.py`
   modes. Re-run `thumbs.py` on the same list ≥ 7 days after the first run (owner-triggered, no scheduler) for thumbnail
   history; otherwise the report says "thumbnail history = Wayback only".
4. **Headline comparison** (prompt Part 1) → `DATA_DIR/w2/headline-comparison.md`: channels "animated + vocal + steady
   views" vs "static + instrumental". Define "steady views" in one line first (e.g. ≥ 3 window hits and hit rate ≥ lane
   baseline). Animated/static at channel level = `atoms_frames` where it exists, else `static_proxy` (label the source and
   n per group); vocal = `vocal_label` / `vocal_hint` / audio as §5 says. A group with < 5 channels → "not computable".
   4b. The owner's three hypotheses, one line each with n: vocal (share of channels with ≥ 1 and with ≥ 3 window hits,
   vocal vs instrumental — the prompt's "1 of 17 vs 1 of 100"); red (hit rate red_share ≥ 0.30 vs < 0.30 inside each lane
   with ≥ 100 window videos — "proxy for CTR"); loop (loop_s distribution on the pilot rows, descriptive).
   4c. R&B sub-niche table (`compare.py --lanes bedroom_dark_rnb,coffee_neosoul_chill_rnb,rnb_slow_jams_90s,smooth_jazz_instrumental_rnb`);
   state "dance R&B and lo-fi: no data until wave 3".
5. Rule base v1: run «Осборн-ниша» on `quiet_instrumental_reading`, `night_cozy_instrumental_jazz`, `bedroom_dark_rnb`,
   `cozy_indie_folk` (≥ 3 replicable channels); `coffee_neosoul_chill_rnb` only as a flagged small-n probe (2 replicable
   channels, 18 window videos). Re-score seed cards with the atoms (status moves only on data: supported / rejected);
   `index.py` must pass. Collect every `<lane>-data-needs.md` into one wave-3 collection plan.
6. «Осборн-превью» on `bedroom_dark_rnb` and `quiet_instrumental_reading` → `DATA_DIR/osborn/<lane>-thumbnail-variants.md`.
7. «niche-formula» → `DATA_DIR/w2/build-sheets/`: quiet piano for reading (+ Thanksgiving and Christmas wraps) and bedroom
   R&B (+ Valentine's wrap). Thanksgiving/Valentine's lines are `gap`/hypothesis (0 corpus titles), not data.
8. Install the three skills into `~/.claude/skills/` by symlink after the owner sees them; set `RULEBASE_ROOT` and `DATA_DIR`
   in all three skills to the integration checkout and the data folder.
9. One-page owner report in Russian (lead): what the data says; what it cannot say; "Asked, not obtainable: retention %,
   CTR, Test & Compare, regional thumbnails — used instead: …"; the next decision.
