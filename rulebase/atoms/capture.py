"""S4 capture: frame + audio atoms for the 20 pilot videos from a FRESH, never-logged-in headless browser.
DORMANT functionality (owner decision 2026-10-20: real capture runs on a server later): built and proven offline only.

  python3 rulebase/atoms/capture.py sample            # build DATA_DIR/capture_sample.csv (offline, prints the §3 expected values)
  RULEBASE_REMOTE_COLLECTOR=1 python3 rulebase/atoms/capture.py run --go <machine> [--max N]
                                                      # real capture: ONLY on a remote collector, ONLY after the lead's "S4 pilot: <machine>"
  python3 rulebase/atoms/capture.py summary           # descriptive hit-vs-partner tables from the written atoms

OWNER RULE 2026-10-21: no YouTube access from this Mac or ANY device on the home network (his own channel will live here). `run`
exits 3 unless RULEBASE_REMOTE_COLLECTOR=1 AND the hostname is not a home-network name (denylist + any *.lan / *.local);
loopback URLs (the offline browser tests) are exempt. This is in addition to the --go gate.
DATA_DIR = $RULEBASE_DATA, default the notes folder's data/ (contract §1); every subcommand refuses a DATA_DIR inside the owner's checkout.
Rules baked in (master plan Global Constraints 3, 5, 6): no owner browser/profile/cookies; a fresh temp profile; YT_STOP is checked
before every video and tripped on google.com/sorry, consent wall, 403, 429; <= 20 videos per UTC day; clips live in one temp dir
that is removed in `finally`; frames stay in memory; the transcript is never printed, logged or saved.
`run` needs only Pillow/numpy/Playwright here; BPM/key/tags run in a `uv run` subprocess (analyze_rb.py), lyrics via the whisper CLI:
  RULEBASE_REMOTE_COLLECTOR=1 uv run --with pillow --with numpy --with playwright python rulebase/atoms/capture.py run --go <machine>
"""
import argparse
import base64
import contextlib
import csv
import json
import os
import random
import re
import shutil
import socket
import sys
import tempfile
import statistics
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

DATA_DIR = Path(os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956/data"))
ROOT = Path("/Users/tsunanory/Desktop/niche_finder")  # inputs, read-only (RULEBASE_ROOT is the skills' code root, not this)
OWNER_CHECKOUT = Path("/Users/tsunanory/Desktop/niche_finder")  # no output may land here (hard-coded: the env cannot lift it)
REMOTE_ENV = "RULEBASE_REMOTE_COLLECTOR"
HOME_HOSTS = {"macbookair.lan", "tsunanory", "ivans-mac-mini.local", "bee"}  # the owner's devices (owner rule 2026-10-21)
AS_OF = datetime(2026, 10, 15, 13, 30, tzinfo=timezone.utc)

PILOT_LANES = ["bedroom_dark_rnb", "quiet_instrumental_reading", "coffee_neosoul_chill_rnb", "night_cozy_instrumental_jazz",
               "cozy_indie_folk"]
# 02-contracts.md §3 expected values (lead + two reviewers reproduced them 2026-10-20)
EXPECTED = {"uploads": 12026, "eligible": 10924, "window": 4066, "hits": 633, "channels_with_window": 263, "lanes": 61,
            "premiere_window": 435, "premiere_hits": 82, "target_hits": 525, "target_window": 3636, "replicable_window": 2022,
            "replicable_hits": 294, "allcat_hits": 648, "allcat_window": 4103, "partners": 208,
            "pairs.bedroom_dark_rnb": 24, "pairs.quiet_instrumental_reading": 19, "pairs.coffee_neosoul_chill_rnb": 3,
            "pairs.night_cozy_instrumental_jazz": 14, "pairs.cozy_indie_folk": 7}
SAMPLE_COLS = ["lane", "pair", "role", "video_id", "channel_id", "age_days", "views", "premiere"]  # = S3 pilot_pairs.csv
CLIP_S = 45
PROBE_S = 60
DAILY_CAP = 20  # videos per UTC day (brief); counted from capture.log
FRAMES_COLS = ["video_id", "channel_id", "fetched_at", "probes", "motion_mean", "static", "animated", "visual_kind", "loop_s",
               "cuts_per_min", "mascot_hint"]


# ---------------------------------------------------------------- sample (§3 rule), offline

def load_videos(jsonl, classification):
    """Every upload of the 272 classified channels with the §3 derived fields."""
    with open(classification, newline="", encoding="utf-8") as f:
        cls = {r["channel_id"]: r for r in csv.DictReader(f)}
    out = []
    with open(jsonl, encoding="utf-8") as f:
        for line in f:
            ch = json.loads(line)
            c = cls.get(ch["channel_id"])
            if not c:
                continue
            rep = c["target_status"] == "target" and c["content_origin_label"] == "ai_original"
            for u in ch["uploads"]:
                age = (AS_OF - datetime.fromisoformat(u["published"].replace("Z", "+00:00"))).total_seconds() / 86400
                dur, views = u.get("duration") or 0, u.get("views") or 0
                elig = u.get("category") == "10" and dur >= 1200
                win = elig and 7 <= age <= 30
                allcat = dur >= 1200 and 7 <= age <= 30  # §3 "all categories": any category
                out.append({"video_id": u["id"], "channel_id": ch["channel_id"], "lane": c["decision_group"], "replicable": rep,
                            "age_days": age, "views": views, "duration_s": dur, "eligible": elig, "window": win, "target": c["target_status"] == "target",
                            "allcat": allcat,
                            "hit": (1 if views >= 10000 else 0) if win else "", "premiere": int(u.get("live") is not None)})
    return out


def pair_rule(videos):
    """§3 pair rule -> [(hit, partner|None)] over replicable window hits sorted by video_id. The partner is the not-yet-used window
    non-hit of the SAME channel with the closest age_days, only if |delta| <= 5 days (tie: smaller video_id)."""
    win = [v for v in videos if v["replicable"] and v["window"]]
    free = {}
    for v in win:
        if v["hit"] == 0:
            free.setdefault(v["channel_id"], []).append(v)
    out = []
    for h in sorted((v for v in win if v["hit"] == 1), key=lambda v: v["video_id"]):
        cand = [v for v in free.get(h["channel_id"], []) if abs(v["age_days"] - h["age_days"]) <= 5]
        p = min(cand, key=lambda v: (abs(v["age_days"] - h["age_days"]), v["video_id"]), default=None)
        if p:
            free[h["channel_id"]].remove(p)
        out.append((h, p))
    return out


def _row(lane, pair, role, v):
    return {"lane": lane, "pair": pair, "role": role, "video_id": v["video_id"], "channel_id": v["channel_id"],
            "age_days": round(v["age_days"], 4), "views": v["views"], "premiere": v["premiere"]}


def pilot_rows(pairs, lanes=None):
    """2 pairs per pilot lane: the first pair by hit video_id, then the first pair from a different channel (next pair if the
    lane has only one channel). Pairs without a partner are skipped."""
    rows = []
    for lane in lanes or PILOT_LANES:
        lp = [p for p in pairs if p[0]["lane"] == lane and p[1]]
        if not lp:
            continue
        rest = lp[1:]
        chosen = [lp[0]] + ([q for q in rest if q[0]["channel_id"] != lp[0][0]["channel_id"]] or rest)[:1]
        for n, (h, p) in enumerate(chosen, 1):
            rows += [_row(lane, n, "hit", h), _row(lane, n, "partner", p)]
    return rows


def stats(videos, pairs):
    win = [v for v in videos if v["window"]]
    rw = [v for v in win if v["replicable"]]
    s = {"uploads": len(videos), "eligible": sum(v["eligible"] for v in videos), "window": len(win),
         "hits": sum(v["hit"] == 1 for v in win), "channels_with_window": len({v["channel_id"] for v in win}),
         "lanes": len({v["lane"] for v in videos}), "premiere_window": sum(v["premiere"] for v in win),
         "premiere_hits": sum(v["premiere"] for v in win if v["hit"] == 1), "replicable_window": len(rw),
         "replicable_hits": sum(v["hit"] == 1 for v in rw), "partners": sum(1 for _, p in pairs if p),
         "target_window": sum(v["target"] for v in win), "target_hits": sum(v["target"] and v["hit"] == 1 for v in win),
         "allcat_window": sum(v["allcat"] for v in videos), "allcat_hits": sum(v["allcat"] and v["views"] >= 10000 for v in videos)}
    for lane in PILOT_LANES:
        s["pairs." + lane] = sum(1 for h, p in pairs if p and h["lane"] == lane)
    return s


def print_expected(videos, pairs, expected):
    got, bad = stats(videos, pairs), []
    for k, want in expected.items():
        mark = "ok" if got.get(k) == want else "DIFFERS"
        print(f"  {k:36s} got {got.get(k)!s:>7}  expected {want!s:>7}  {mark}")
        if got.get(k) != want:
            bad.append(k)
    return not bad


def cmd_sample(args, expected=EXPECTED):
    videos = load_videos(args.uploads, args.classification)
    pairs = pair_rule(videos)
    if expected is not None:
        print("§3 expected values (the build stops if any differs):")
        if not print_expected(videos, pairs, expected):
            print("STOP: the stored data does not reproduce the §3 numbers", file=sys.stderr)
            sys.exit(1)
    rows = pilot_rows(pairs)
    write_csv(DATA_DIR / "capture_sample.csv", SAMPLE_COLS, rows)
    print(f"capture_sample.csv: {len(rows)} videos, lanes {sorted({r['lane'] for r in rows})}")
    s3 = DATA_DIR / "pilot_pairs.csv"
    if not s3.exists():
        print("S3 pilot_pairs.csv not there yet: equality not checked")
        return

    with open(s3, newline="", encoding="utf-8") as f:
        theirs = list(csv.DictReader(f))
    key = lambda rs: {(r["lane"], r["role"], r["video_id"]) for r in rs}
    mine, other = key(rows), key(theirs)
    if mine == other:
        print("pilot_pairs.csv (S3) equals capture_sample.csv on (lane, role, video_id): yes")
        return
    print("pilot_pairs.csv (S3) differs from capture_sample.csv:", file=sys.stderr)
    print("  only in capture_sample:", sorted(mine - other), file=sys.stderr)
    print("  only in S3 file       :", sorted(other - mine), file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------- planning

def probe_starts(duration_s, probe_s=PROBE_S):
    """3 probes x 60 s at 10 %, 50 %, 85 % of the video, clamped so a probe fits."""
    last = max(0, int(duration_s) - probe_s - 1)
    return [int(min(duration_s * f, last)) for f in (0.10, 0.50, 0.85)]


def plan_clips(duration_s, heat, chapters, clip_s=CLIP_S):
    """-> [(clip_reason, clip_at_s)]: 60s; peak1/peak2 when the heatmap has them, else pct25/mid; then up to 5 chapter clips
    (chapter start + 5 s), dropped when within 22.5 s of an earlier clip. Starts are clamped so a 45 s clip fits."""
    last = max(0, int(duration_s) - clip_s - 1)
    clamp = lambda t: int(min(max(0, t), last))
    heat = heat or {}
    peak = lambda k: heat.get(k) if heat.get("heat_n") else None
    plan = [("60s", clamp(60))]
    for reason, key, fall, frac in (("peak1", "heat_peak1_s", "pct25", 0.25), ("peak2", "heat_peak2_s", "mid", 0.5)):
        plan.append((reason, clamp(peak(key))) if peak(key) is not None else (fall, clamp(duration_s * frac)))
    for i, st in enumerate(chapters[:5], 1):
        t = clamp(st + 5)
        if all(abs(t - u) >= clip_s / 2 for _, u in plan):
            plan.append((f"chapter{i}", t))
    return plan


def read_watch():
    """S3's atoms_watch.csv (contract §4.3) -> {video_id: {heat_n, heat_peak1_s, heat_peak2_s}}; {} when not there yet."""
    p = DATA_DIR / "atoms_watch.csv"
    if not p.exists():
        return {}

    def num(r, k):
        try:
            return int(float(r[k]))
        except (KeyError, ValueError):
            return None

    with open(p, newline="", encoding="utf-8") as f:
        return {r["video_id"]: {"heat_n": num(r, "heat_n") or 0, "heat_peak1_s": num(r, "heat_peak1_s"),
                                "heat_peak2_s": num(r, "heat_peak2_s")} for r in csv.DictReader(f)}


def read_chapters(video_id):
    """Chapter start seconds from S3's watch/<id>.json (chapters[].start_s), sorted; [] when missing or unreadable."""
    try:
        j = json.loads((DATA_DIR / "watch" / f"{video_id}.json").read_text(encoding="utf-8"))
        return sorted({int(c["start_s"]) for c in j.get("chapters") or []})
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


# ---------------------------------------------------------------- guards, log, writers

def _utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def wall_reason(url, status):
    """The walls that stop everyone (Global Constraint 3). Only the main document counts for 403/429."""
    if "google.com/sorry" in url:
        return "sorry"
    if urlparse(url).hostname == "consent.youtube.com":
        return "consent"
    return str(status) if status in (403, 429) else None


def check_stop():
    p = DATA_DIR / "YT_STOP"
    if p.exists():
        print(f"YT_STOP present, stopping: {p.read_text().strip()}", file=sys.stderr)
        raise SystemExit(4)


def check_data_dir():
    """Exit 2 if DATA_DIR is inside the owner's checkout: all output goes outside the repo (owner rule 2026-10-20)."""
    norm = lambda p: os.path.normcase(os.path.realpath(p)).casefold()  # APFS ignores case: /users/... is the same folder
    d, owner = norm(DATA_DIR), norm(OWNER_CHECKOUT)
    if d == owner or d.startswith(owner + os.sep):
        print(f"refusing to run: DATA_DIR {DATA_DIR} is inside {OWNER_CHECKOUT}; set RULEBASE_DATA to a folder outside it",
              file=sys.stderr)
        raise SystemExit(2)


def collector_refusal(url):
    """None if this machine may open `url`, else the reason. Owner rule 2026-10-21: no YouTube access from this Mac or any device
    on the home network; only a remote collector (RULEBASE_REMOTE_COLLECTOR=1, not a home-network hostname). Loopback URLs
    (the offline browser tests) are always fine: they cannot reach YouTube."""
    if (urlparse(url).hostname or "") in ("127.0.0.1", "localhost", "::1"):
        return None
    if os.environ.get(REMOTE_ENV) != "1":
        return f"{REMOTE_ENV}=1 is not set: capture runs only on a remote collector in another network"
    host = socket.gethostname().strip().lower()
    if not host or host in HOME_HOSTS or host.split(".")[0] in {h.split(".")[0] for h in HOME_HOSTS} or host.endswith((".lan", ".local")):
        return f"this machine ({socket.gethostname() or 'unknown host'}) is on the home network"
    return None


def require_remote_collector(url):
    why = collector_refusal(url)
    if why:
        print(f"refusing to open {urlparse(url).hostname or url}: {why}. Owner rule 2026-10-21: no YouTube access from this Mac or "
              f"any device on the home network.", file=sys.stderr)
        raise SystemExit(3)


def is_wall_error(exc):
    """A page.goto exception that means a wall: Chromium raises ERR_HTTP_RESPONSE_CODE_FAILURE for a 403/429 with an empty body.
    Timeouts, DNS failures and dropped connections are plain errors (they must not write the shared YT_STOP)."""
    return "ERR_HTTP_RESPONSE_CODE_FAILURE" in str(exc)


def trip_stop(url, status):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    p = DATA_DIR / "YT_STOP"
    tmp = p.with_name("YT_STOP.tmp")
    tmp.write_text(f"S4 {_utc()} {url} {status}\n")
    os.replace(tmp, p)


def log_line(video_id, status, seconds):
    """capture.log holds only: utc video_id status seconds."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(DATA_DIR / "capture.log", "a", encoding="utf-8") as f:
        f.write(f"{_utc()} {video_id} {str(status).replace(' ', '_')} {int(seconds)}\n")


def _log_rows():
    p = DATA_DIR / "capture.log"
    return [l.split() for l in p.read_text().splitlines()] if p.exists() else []


def today_count():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return sum(1 for r in _log_rows() if r[0].startswith(today))


def done_ids():
    return {r[1] for r in _log_rows() if r[2] == "ok"}


def write_csv(path, cols, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def merge_csv(path, cols, rows, key):
    """Add rows, replacing existing rows with the same key columns (a re-run overwrites, never duplicates)."""
    old = []
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            old = list(csv.DictReader(f))
    new = {tuple(str(r[k]) for k in key) for r in rows}
    write_csv(path, cols, [r for r in old if tuple(r[k] for k in key) not in new] + rows)


# ---------------------------------------------------------------- browser (fresh temp profile, anonymous)

class SignedInError(Exception):
    """The page is not a signed-out page: stop, never capture."""


class AdError(Exception):
    """An ad is showing in the player."""


# In-page JS. READY_JS / CLIP_JS are ported from ~/.claude/skills/browser-use/youtube-audio/capture.js (read-only source):
# ad wait + skip, captureStream + MediaRecorder in real time, error on an ad during the clip or < 80 % played.
_PRE = r"""
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const once = (el, ev) => new Promise(r => el.addEventListener(ev, r, { once: true }));
  const player = document.querySelector('#movie_player');
  const isAd = () => !!player && player.classList.contains('ad-showing');
  const video = () => document.querySelector('#movie_player video') || document.querySelector('video');
"""
_WAIT_ADS = r"""
  let v = video();
  if (!v) throw new Error('no <video> on page');
  for (const t0 = Date.now(); isAd() || !(v.duration > 0); await sleep(500)) {
    document.querySelector('.ytp-skip-ad-button, .ytp-ad-skip-button-modern, .ytp-ad-skip-button')?.click();
    if (v.paused) v.muted = true, v.play().catch(() => {});
    if (Date.now() - t0 > MAXMS) throw new Error('ad / player did not finish loading');
    v = video();
  }
"""
READY_JS = "async (MAXMS) => {" + _PRE + _WAIT_ADS + "  v.pause(); return v.duration; }"
CLIP_JS = "async ([start, secs]) => {\n  const MAXMS = 120000;" + _PRE + _WAIT_ADS + r"""
  v.muted = true;   // muting the element does not silence captureStream
  if (start < 0) start = v.duration + start;
  v.pause();
  v.currentTime = Math.max(0, Math.min(start, v.duration - secs - 1));
  await once(v, 'seeked');
  await v.play();
  for (const t0 = Date.now(); v.readyState < 3; await sleep(100))
    if (Date.now() - t0 > 30000) throw new Error('buffering > 30 s');
  const tracks = v.captureStream().getAudioTracks();
  if (!tracks.length) throw new Error('video has no audio track');
  const rec = new MediaRecorder(new MediaStream(tracks), { mimeType: 'audio/webm;codecs=opus', audioBitsPerSecond: 160000 });
  const chunks = [];
  rec.ondataavailable = e => e.data.size && chunks.push(e.data);
  const stopped = once(rec, 'stop');
  const from = v.currentTime;
  rec.start(1000);
  let ad = false;
  for (const t0 = Date.now(); Date.now() - t0 < secs * 1000; await sleep(250)) ad ||= isAd();
  rec.stop();
  await stopped;
  v.pause();
  if (ad) throw new Error('ad during clip');
  if (v.currentTime - from < secs * 0.8) throw new Error('playback stalled: ' + (v.currentTime - from).toFixed(1) + ' s of ' + secs + ' s');
  const buf = new Uint8Array(await new Blob(chunks).arrayBuffer());
  let s = '';
  for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
  return btoa(s);
}"""
SEEK_JS = "async (t) => {" + _PRE + r"""
  const v = video();
  v.muted = true; v.pause();
  if (Math.abs(v.currentTime - t) > 0.05) {
    const done = once(v, 'seeked');
    // a presented frame after the seek (not just the seeked event) = the screenshot cannot show the old picture
    const shown = new Promise(r => v.requestVideoFrameCallback ? v.requestVideoFrameCallback(() => r()) : r());
    v.currentTime = t;
    await Promise.race([done, sleep(15000)]);
    await Promise.race([shown, sleep(3000)]);
  }
  for (const t0 = Date.now(); v.readyState < 2 && Date.now() - t0 < 20000; ) await sleep(100);
  await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  return isAd();
}"""
# Best-effort: hide player chrome so the moving progress bar / overlays do not count as motion (uncalibrated on real YouTube).
HIDE_CSS = (".ytp-chrome-bottom,.ytp-chrome-top,.ytp-gradient-top,.ytp-gradient-bottom,.ytp-pause-overlay,.ytp-ce-element,"
            ".ytp-cards-teaser,.ytp-paid-content-overlay,.ytp-watermark,.ytp-spinner{display:none !important}")


@contextlib.contextmanager
def browser_session():
    """Fresh headless Chrome (installed binary, brand-new temp profile, never the owner's) -> (context, page). The profile
    dir is removed on exit. Falls back to Playwright's own Chromium (needs `playwright install chromium`)."""
    from playwright.sync_api import sync_playwright
    profile = tempfile.mkdtemp(prefix="s4prof-")
    try:
        with sync_playwright() as p:
            kw = dict(user_data_dir=profile, headless=True, viewport={"width": 1280, "height": 800},
                      args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"])
            try:
                ctx = p.chromium.launch_persistent_context(channel="chrome", **kw)
            except Exception:
                ctx = p.chromium.launch_persistent_context(**kw)
            try:
                yield ctx, (ctx.pages[0] if ctx.pages else ctx.new_page())
            finally:
                ctx.close()
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def video_ready(page, timeout_s=120):
    """Wait out pre-roll ads (clicks Skip) until a real video with a duration is there; -> duration in seconds."""
    return page.evaluate(READY_JS, timeout_s * 1000)


def record_clip(page, start, secs, dest):
    """Record `secs` of audio from `start` in real time into the file `dest` (webm/opus). Raises on an ad or a stall."""
    Path(dest).write_bytes(base64.b64decode(page.evaluate(CLIP_JS, [start, secs])))


def shot_gray(page, t):
    """Seek the paused video to t, screenshot the video element IN MEMORY -> (36, 64) gray frame. Raises AdError during ads."""
    import frames
    if page.evaluate(SEEK_JS, t):
        raise AdError()
    return frames.gray_from_png(page.locator("#movie_player video, video").first.screenshot(type="png"))


def probe(page, start, seconds=PROBE_S):
    """`seconds` frames at 1 frame/s starting at `start`; an ad is waited out and the frame retried (3 tries)."""
    out = []
    for t in range(start, start + seconds):
        for _ in range(3):
            try:
                out.append(shot_gray(page, t))
                break
            except AdError:
                video_ready(page)
        else:
            raise AdError(f"ad kept showing at {t} s")
    return out


def assert_signed_out(page, wait_ms=10000):
    """The page must show a Sign-in button and no avatar, else stop (owner rule: never an account)."""
    sign_in = page.locator("a, button").filter(has_text=re.compile(r"^\s*sign in\s*$", re.I))
    avatar = page.locator("#avatar-btn, button[aria-label^='Account menu']")
    try:
        sign_in.first.wait_for(timeout=wait_ms)
    except Exception:
        raise SignedInError("no Sign-in button on the page")
    if avatar.count():
        raise SignedInError("an account avatar is on the page")


def close_consent(page):
    """Decline a cookie/consent dialog in the page (most privacy-preserving option). True if one was closed."""
    btn = page.locator("button[aria-label*='Reject all'], button:has-text('Reject all')")
    if not btn.count():
        return False
    btn.first.click()
    page.wait_for_timeout(1000)
    return True


# ---------------------------------------------------------------- run

class Wall(Exception):
    """google.com/sorry, consent wall, 403 or 429: YT_STOP is written and everything stops."""


def process_video(page, row, analyze, url, check_signed_out=False, t_motion=None, probe_s=PROBE_S, clip_s=CLIP_S, watch=None):
    """One video: frames (3 probes) + audio clips -> rows in atoms_frames.csv / atoms_audio.csv. -> status for the log.
    `analyze(clips, tmp, clip_s) -> [(acoustic, lyric features)]` is audio_atoms.analyze_clips in real runs (one batch per video).
    Clips live in ONE temp dir removed in `finally`; frames stay in memory; no transcript leaves the analyzer."""
    import audio_atoms
    import frames
    require_remote_collector(url)  # defence in depth: no caller can navigate a home-network machine to YouTube
    vid, started = row["video_id"], _utc()
    tmp = tempfile.mkdtemp(prefix="s4clips-")
    try:
        check_stop()
        try:
            resp = page.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            if is_wall_error(e):  # empty-body 403/429: Chromium raises before we can read the status
                trip_stop(url, "goto-failed")
                raise Wall("goto-failed")
            raise  # timeout / DNS / dropped connection: a plain error for this video (logged and counted by cmd_run)
        code = resp.status if resp else None
        why = wall_reason(page.url, code)
        if why:
            trip_stop(page.url, code or why)
            raise Wall(why)
        if close_consent(page) and wall_reason(page.url, None):
            trip_stop(page.url, "consent")
            raise Wall("consent")
        if check_signed_out:
            assert_signed_out(page)
        dur = video_ready(page)
        page.add_style_tag(content=HIDE_CSS)
        fr = frames.analyze([probe(page, s, probe_s) for s in probe_starts(dur, probe_s)], t_motion or frames.T_MOTION)
        merge_csv(DATA_DIR / "atoms_frames.csv", FRAMES_COLS,
                  [{"video_id": vid, "channel_id": row["channel_id"], "fetched_at": started, **fr}], ("video_id",))
        plan = plan_clips(dur, watch, read_chapters(vid), clip_s)
        got, failed = [], 0
        for i, (reason, at) in enumerate(plan):
            clip = Path(tmp) / f"c{i}.webm"
            try:
                for attempt in range(3):
                    try:
                        record_clip(page, at, clip_s, clip)
                        break
                    except Exception as e:
                        if "ad during clip" not in str(e) or attempt == 2:
                            raise
                got.append((reason, at, clip))
            except Exception:  # one bad clip must not lose the others; the log keeps only the count
                failed += 1
        if got:
            try:
                results = analyze([c for _, _, c in got], tmp, clip_s)
            except Exception:  # ponytail: class and text are not logged (stderr of the tools may echo audio-derived text)
                return "partial_audio"  # the frames row is already written
            merge_csv(DATA_DIR / "atoms_audio.csv", audio_atoms.AUDIO_COLS,
                      [audio_atoms.clip_row({"video_id": vid, "channel_id": row["channel_id"], "fetched_at": started,
                                             "clip_at_s": at, "clip_reason": reason}, ac, lyr)
                       for (reason, at, _), (ac, lyr) in zip(got, results)], ("video_id",))  # a re-run replaces the whole video
        return "ok" if not failed else f"partial_{failed}of{len(plan)}"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def cmd_run(args, analyze=None):
    """The real capture. Exit codes: 0 done / nothing to do / cap reached, 2 no --go (or DATA_DIR refused), 3 not a remote collector,
    4 YT_STOP, 5 wall, 6 not signed out."""
    require_remote_collector(args.base_url)
    if not args.go:
        print("waiting for owner: `run` needs --go <machine>, given only after the lead's message 'S4 pilot: <machine>'")
        return 2
    check_stop()
    with open(DATA_DIR / "capture_sample.csv", newline="", encoding="utf-8") as f:
        todo = [r for r in csv.DictReader(f) if r["video_id"] not in done_ids()]
    left = DAILY_CAP - today_count()
    if left <= 0:
        print(f"daily cap of {DAILY_CAP} videos reached for this UTC day: stopping")
        return 0
    todo = todo[:min(args.max, left)]
    if not todo:
        print("nothing to do: every sampled video is already ok in capture.log")
        return 0
    if analyze is None:
        import audio_atoms
        analyze = lambda clips, tmp, clip_s: audio_atoms.analyze_clips(clips, tmp, clip_s, args.whisper_model, not args.no_tags)
    watch = read_watch()
    on_youtube = urlparse(args.base_url).hostname == "www.youtube.com"
    with browser_session() as (ctx, page):
        for i, row in enumerate(todo):
            check_stop()  # before the clock starts: a refused video is not a visited page
            vid, t0, status, stop = row["video_id"], time.time(), "aborted", 0
            try:
                status = process_video(page, row, analyze, f"{args.base_url}/watch?v={vid}", check_signed_out=on_youtube and i == 0,
                                       t_motion=args.motion_t, probe_s=args.probe_s, clip_s=args.clip_s, watch=watch.get(vid))
            except Wall as w:
                status, stop = f"wall:{w}", 5
                print(f"STOP: wall ({w}); YT_STOP written. Only the lead removes it.", file=sys.stderr)
            except SignedInError:
                status, stop = "not_signed_out", 6
                print("STOP: the page is not signed out", file=sys.stderr)
            except Exception as e:  # ponytail: the class name only; a message could echo page text
                status = "error:" + type(e).__name__
            finally:  # every visited page is logged (cap + resume), even when a SystemExit/Ctrl-C leaves the loop
                secs = time.time() - t0
                log_line(vid, status, secs)
            if stop:
                return stop
            print(f"{vid} {status} {int(secs)}s")
            if i + 1 < len(todo):
                time.sleep(random.uniform(args.sleep * 0.67, args.sleep * 1.33))
    return 0


# ---------------------------------------------------------------- summary

def _read(name):
    p = DATA_DIR / name
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _med(xs):
    return round(statistics.median(xs), 1) if xs else "-"


def _clipstats(clips):
    n = len(clips)
    bpm = [float(c["bpm"]) for c in clips if c["bpm"] != ""]
    tags = Counter(t for c in clips for t in c["genre_tags"].split(";") if t)
    themes = Counter(c["lyrics_theme"] for c in clips if c["lyrics_theme"])
    return (f"n={n}: vocal {sum(c['vocals'] == '1' for c in clips)}/{n}; BPM median {_med(bpm)}; "
            f"top genre tags {dict(tags.most_common(3))}; themes {dict(themes)}")


def summarize(sample, fr, au, auto):
    """Descriptive markdown: per lane hit vs partner, peak vs 60 s clips of the same videos, static vs S2's static_proxy,
    motion_mean distribution (calibration of T). Every number carries its n."""
    role = {r["video_id"]: (r["lane"], r["role"]) for r in sample}
    frb = {r["video_id"]: r for r in fr}
    aub = {}
    for r in au:
        aub.setdefault(r["video_id"], []).append(r)
    L = ["# S4 pilot summary (descriptive)", "",
         "n = 10 pairs proves nothing: this calibrates the method, it is not a finding. Visual kind, tags, theme and rhyme are "
         "classifier/keyword output; BPM is a beat-tracker value (folded into the genre window when the CLAP genre fits).", ""]
    if not fr:
        L.append("no frames rows yet")
    for lane in sorted({lr[0] for lr in role.values()}):
        L.append(f"## {lane}")
        for rl in ("hit", "partner"):
            vids = [v for v, lr in role.items() if lr == (lane, rl)]
            f = [frb[v] for v in vids if v in frb]
            a = {v: aub[v] for v in vids if v in aub}
            bpm = [statistics.median(float(c["bpm"]) for c in cl if c["bpm"] != "") for cl in a.values() if any(c["bpm"] != "" for c in cl)]
            loops = [float(r["loop_s"]) for r in f if r["loop_s"] != ""]
            cuts = [float(r["cuts_per_min"]) for r in f if r["cuts_per_min"] != ""]
            L.append(f"- {rl}: videos {len(vids)}; frames n={len(f)}: {dict(Counter(r['visual_kind'] for r in f))}; "
                     f"loop_s median {_med(loops)} (n={len(loops)}); cuts/min median {_med(cuts)} (n={len(cuts)}); "
                     f"audio n={len(a)}: vocal {sum(any(c['vocals'] == '1' for c in cl) for cl in a.values())}/{len(a)}; "
                     f"BPM per-video median {_med(bpm)}" + (f", range {min(bpm)}-{max(bpm)}" if bpm else ""))
        L.append("")
    both = [v for v, cl in aub.items() if any(c["clip_reason"] in ("peak1", "peak2") for c in cl)]
    pk = [c for v in both for c in aub[v] if c["clip_reason"] in ("peak1", "peak2")]
    base = [c for v in both for c in aub[v] if c["clip_reason"] == "60s"]
    L += ["## Peak clips vs 60 s clips (same videos)", f"- videos with a peak clip: {len(both)}",
          f"- peak clips {_clipstats(pk)}", f"- 60s clips of those videos {_clipstats(base)}", ""]
    proxy = {r["video_id"]: r["static_proxy"] for r in auto}
    pair = Counter((frb[v]["static"], proxy[v]) for v in frb if v in proxy and frb[v]["static"] != "" and proxy[v] != "")
    L += ["## static (S4, 60 s probes x3) vs static proxy (S2, 3 auto-frames)", f"- videos with both: {sum(pair.values())}"]
    L += [f"- static={a} & proxy={b}: {pair[(a, b)]}" for a in "01" for b in "01"]
    mm = sorted(float(r["motion_mean"]) for r in fr if r["motion_mean"] != "")
    L += ["", "## Motion calibration (T = 0.30 is uncalibrated)", f"- motion_mean n={len(mm)}: {mm}"]
    return "\n".join(L)


def cmd_summary(args):
    text = summarize(_read("capture_sample.csv"), _read("atoms_frames.csv"), _read("atoms_audio.csv"), _read("atoms_autoframes.csv"))
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)


# ---------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample", help="build capture_sample.csv from the stored data (offline)")
    s.add_argument("--uploads", type=Path, default=ROOT / "analysis_inputs/uploads-2026-10-15.jsonl")
    s.add_argument("--classification", type=Path, default=ROOT / "docs/niche-analysis-2026-10-16/data/classification-272.csv")
    s.set_defaults(fn=cmd_sample)
    m = sub.add_parser("summary", help="descriptive tables from the written atoms")
    m.add_argument("--out", help="also write the markdown to this file")
    m.set_defaults(fn=cmd_summary)
    r = sub.add_parser("run", help="real capture of the sampled videos: only on a remote collector (RULEBASE_REMOTE_COLLECTOR=1, "
                       "not a home-network host; exit 3 otherwise) and only after the lead's go (--go)")
    r.add_argument("--go", metavar="MACHINE", help="required; the machine named in the lead's 'S4 pilot: <machine>'")
    r.add_argument("--max", type=int, default=DAILY_CAP, help="videos in this call (the UTC-day cap still applies)")
    r.add_argument("--base-url", default="https://www.youtube.com")
    r.add_argument("--whisper-model", default="small")
    r.add_argument("--no-tags", action="store_true", help="skip CLAP tags")
    r.add_argument("--motion-t", type=float, default=None, help="motion threshold T (default frames.T_MOTION)")
    r.add_argument("--sleep", type=float, default=15, help="mean seconds between videos")
    r.add_argument("--probe-s", type=int, default=PROBE_S, help="test knob")
    r.add_argument("--clip-s", type=int, default=CLIP_S, help="test knob")
    r.set_defaults(fn=cmd_run)
    a = ap.parse_args(argv)
    check_data_dir()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
