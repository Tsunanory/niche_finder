# S2 — Thumbnail atoms, cover reuse, and the 3-auto-frame static proxy

> **For agentic workers:** REQUIRED: superpowers (writing-plans → test-driven-development → verification-before-completion),
> ponytail:ponytail, task-observer. Paths: Global Constraint 0 of `01-master-plan.md` (`$ROOT`, `$PLAN_DIR`).

**Goal:** measure every stored video's thumbnail (palette, red share, text, layout, pHash), find cover reuse inside and
across channels (`atoms_thumb.csv`, §4.2), and build a cheap static-vs-moving proxy from the three auto-frames YouTube
publishes for every video (`atoms_autoframes.csv`, §4.5).

**Covers prompt parts:** 1 (thumbnail palette, the owner's red → CTR hypothesis as a views-based proxy, composition,
change history; static vs animated at scale), feeds 2 (osborn-thumbnail) and S9 portraits.

**Read first:** `01-master-plan.md`, `02-contracts.md` §1–§4.2 and §4.5, `$ROOT/docs/niche-analysis-2026-10-16/verified-evidence.md`
lines 7–18 (the cover-sharing evidence).

## Access
- Only `https://i.ytimg.com/vi/<id>/...` (public CDN; HTTP 200 without login from this Mac, lead + reviewer checked
  2026-10-20). The thumbnail URL is the stored `thumb` field — no probing of other sizes. Auto-frames: `hq1.jpg`,
  `hq2.jpg`, `hq3.jpg`.
- ≤ 2 requests/s, one connection, retry 2× on 5xx; any 403/429 → write `DATA_DIR/YT_STOP` and stop (Global Constraint 3);
  check `YT_STOP` before each request.
- Cache in `DATA_DIR/thumbs/<id>.jpg` and `DATA_DIR/thumbs/<id>_hq{1,2,3}.jpg` (gitignored, never committed).

## Fetch order (`thumbs.py run --max N`, resumable)
1. The 5 acceptance ids, whatever their age: `SgEckAFV-os`, `XB-vj_VnfEA`, `sDx0K-z6bHA` (the same "LOSE CONTROL"
   picture on velvetnight9 / moanrvvm / afterlove6699) and `CJMEJRYAFik`, `tV2PAYcjgBQ` (yrvne "OBSESSION" / afterlove6699
   "DON'T STOP": same base photo, different captions).
2. All 4,066 window videos of the 272 channels (≈ 34 min at 2/s).
3. The other 6,858 eligible videos, then the remaining uploads, if time allows (≈ 100 min total).
Auto-frames only for steps 1–2 (≈ 12k requests ≈ 1.7 h); not for step 3. Build the list yourself from §2–§3 (do not wait for S1); print the §3 expected values first.

## Files you own
- `rulebase/atoms/thumbs.py`, `rulebase/atoms/test_thumbs.py` (synthetic images generated inside the test; no real
  thumbnails in git)
- outputs: `DATA_DIR/atoms_thumb.csv`, `DATA_DIR/atoms_autoframes.csv`, `DATA_DIR/thumbs/`, `DATA_DIR/thumb_history.csv`

## Tasks (expand into TDD steps in `$NOTES/S2-plan.md`)
1. **colour atoms** (§4.2): palette, red/warm share, sat/val means, contrast; `hq` images cropped to 16:9 first.
   Deps Pillow + numpy only (no OpenCV; `face_count` stays `""`). Tests on generated images: red square → red_share ≈ 1;
   half red / half blue ≈ 0.5; grey → 0; orange is warm, not red; a letterboxed 480×360 copy measures like the original.
2. **pHash + reuse**: DCT pHash; union-find across ALL measured thumbnails at Hamming ≤ 8 → `reuse_group`;
   `reuse_prev_dist` per channel by publish time. Tests: an image and its 10 %-darker re-encoded copy share a group; two
   unrelated generated images do not; the letterboxed copy joins the original's group.
3. **text + layout**: tesseract word boxes (conf ≥ 60) → `has_text`, `text_share`; `layout` heuristic with documented
   thresholds. Tests on generated images with drawn text and with a centred vs left-third blob.
4. **auto-frames** (§4.5): pHash of hq1/hq2/hq3, distances, `static_proxy`. Tests: three identical images → 1; one changed
   image → 0. Report the share of `static_proxy = 1` per lane (n) and state plainly what the proxy cannot see.
5. **history**: every run appends `video_id, fetched_at, phash` to `thumb_history.csv`; a later run that sees a new phash
   for an id reports a thumbnail change. `thumbs.py wayback <id>` asks the public Wayback CDX API
   (`http://web.archive.org/cdx/search/cdx?url=i.ytimg.com/vi/<id>/*&output=json`) how many captures exist — run it on
   20 hit videos and report coverage; no bulk download. Regional thumbnails: not observable (creator-only) — one line.
6. **real run** in the order above. Report: counts, failures, the acceptance check (the three LOSE CONTROL ids share one
   `reuse_group`; the OBSESSION / DON'T STOP pair's Hamming distance and whether it groups at ≤ 8), the 5 largest groups
   with their channels (eyeball 3 pairs, say if any group chains unrelated covers), red_share median for hits vs non-hits
   per lane with n — labelled "views-based proxy for CTR; CTR itself is creator-only".

## Done when
- `uv run --with pillow --with numpy python -m unittest discover -s rulebase/atoms -p 'test_thumbs.py' -v` green;
- `atoms_thumb.csv` and `atoms_autoframes.csv` cover ≥ 95 % of the 4,066 window videos and all 5 acceptance ids;
- `$NOTES/S2-report.md` written.
