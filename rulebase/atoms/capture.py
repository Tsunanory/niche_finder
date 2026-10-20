"""S4 capture: frame + audio atoms for the 20 pilot videos from a FRESH, never-logged-in headless browser.

  python3 rulebase/atoms/capture.py sample            # build DATA_DIR/capture_sample.csv (offline, prints the §3 expected values)
  python3 rulebase/atoms/capture.py run --go <machine> [--max N]   # real capture: ONLY after the lead's "S4 pilot: <machine>"
  python3 rulebase/atoms/capture.py summary           # descriptive hit-vs-partner tables from the written atoms

Rules baked in (master plan Global Constraints 3, 5, 6): no owner browser/profile/cookies; a fresh temp profile; YT_STOP is checked
before every video and tripped on google.com/sorry, consent wall, 403, 429; <= 20 videos per UTC day; clips live in one temp dir
that is removed in `finally`; frames stay in memory; the transcript is never printed, logged or saved.
`run` needs the audio deps, so launch it with:
  uv run --python 3.13 --with pillow --with numpy --with playwright --with librosa --with torch --with 'transformers>=5' \\
      python rulebase/atoms/capture.py run --go <machine>
"""
import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

DATA_DIR = Path(os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Desktop/niche_finder/analysis_inputs/rulebase"))
ROOT = Path(os.environ.get("RULEBASE_ROOT", "/Users/tsunanory/Desktop/niche_finder"))  # inputs, read-only
AS_OF = datetime(2026, 10, 15, 13, 30, tzinfo=timezone.utc)

PILOT_LANES = ["bedroom_dark_rnb", "quiet_instrumental_reading", "coffee_neosoul_chill_rnb", "night_cozy_instrumental_jazz",
               "cozy_indie_folk"]
# 02-contracts.md §3 expected values (lead + two reviewers reproduced them 2026-10-20)
EXPECTED = {"uploads": 12026, "eligible": 10924, "window": 4066, "hits": 633, "channels_with_window": 263, "lanes": 61,
            "premiere_window": 435, "premiere_hits": 82, "replicable_window": 2022, "replicable_hits": 294, "partners": 208,
            "pairs.bedroom_dark_rnb": 24, "pairs.quiet_instrumental_reading": 19, "pairs.coffee_neosoul_chill_rnb": 3,
            "pairs.night_cozy_instrumental_jazz": 14, "pairs.cozy_indie_folk": 7}
SAMPLE_COLS = ["lane", "pair", "role", "video_id", "channel_id", "age_days", "views", "premiere", "duration_s", "chapter_starts_s"]
CLIP_S = 45
PROBE_S = 60


# ---------------------------------------------------------------- sample (§3 rule), offline

def chapter_starts(description):
    """Start seconds of description timestamp lines (>= 3 lines starting m:ss / mm:ss / h:mm:ss, the first 0:00), else [].
    Starts only: titles are raw text and are not stored."""
    starts = []
    for line in description.splitlines():
        m = re.match(r"\s*(?:(\d+):)?(\d{1,2}):(\d{2})(?!\d)", line)
        if m:
            h, mi, s = int(m.group(1) or 0), int(m.group(2)), int(m.group(3))
            starts.append(h * 3600 + mi * 60 + s)
    return starts if len(starts) >= 3 and starts[0] == 0 else []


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
                out.append({"video_id": u["id"], "channel_id": ch["channel_id"], "lane": c["decision_group"], "replicable": rep,
                            "age_days": age, "views": views, "duration_s": dur, "eligible": elig, "window": win,
                            "hit": (1 if views >= 10000 else 0) if win else "", "premiere": int(u.get("live") is not None),
                            "chapters": chapter_starts(u.get("description") or "")})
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
            "age_days": round(v["age_days"], 4), "views": v["views"], "premiere": v["premiere"], "duration_s": v["duration_s"],
            "chapter_starts_s": ";".join(map(str, v["chapters"]))}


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
         "replicable_hits": sum(v["hit"] == 1 for v in rw), "partners": sum(1 for _, p in pairs if p)}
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

    def groups(rs):
        g = {}
        for r in rs:
            g.setdefault((r["lane"], str(r["pair"])), set()).add(r["video_id"])
        return {frozenset(v) for v in g.values()}

    with open(s3, newline="", encoding="utf-8") as f:
        theirs = list(csv.DictReader(f))
    mine, other = groups(rows), groups(theirs)
    if mine == other:
        print("pilot_pairs.csv (S3) equals capture_sample.csv: yes")
        return
    print("pilot_pairs.csv (S3) differs from capture_sample.csv:", file=sys.stderr)
    print("  only in capture_sample:", sorted(map(sorted, mine - other)), file=sys.stderr)
    print("  only in S3 file       :", sorted(map(sorted, other - mine)), file=sys.stderr)
    sys.exit(1)


# ---------------------------------------------------------------- planning

def probe_starts(duration_s):
    """3 probes x 60 s at 10 %, 50 %, 85 % of the video, clamped so a probe fits."""
    last = max(0, int(duration_s) - PROBE_S - 1)
    return [int(min(duration_s * f, last)) for f in (0.10, 0.50, 0.85)]


def plan_clips(duration_s, heat, chapters):
    """-> [(clip_reason, clip_at_s)]: 60s; peak1/peak2 when the heatmap has them, else pct25/mid; then up to 5 chapter clips
    (chapter start + 5 s), dropped when within 22.5 s of an earlier clip. Starts are clamped so a 45 s clip fits."""
    last = max(0, int(duration_s) - CLIP_S - 1)
    clamp = lambda t: int(min(max(0, t), last))
    heat = heat or {}
    peak = lambda k: heat.get(k) if heat.get("heat_n") else None
    plan = [("60s", clamp(60))]
    for reason, key, fall, frac in (("peak1", "heat_peak1_s", "pct25", 0.25), ("peak2", "heat_peak2_s", "mid", 0.5)):
        plan.append((reason, clamp(peak(key))) if peak(key) is not None else (fall, clamp(duration_s * frac)))
    for i, st in enumerate(chapters[:5], 1):
        t = clamp(st + 5)
        if all(abs(t - u) >= CLIP_S / 2 for _, u in plan):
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


# ---------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample", help="build capture_sample.csv from the stored data (offline)")
    s.add_argument("--uploads", type=Path, default=ROOT / "analysis_inputs/uploads-2026-10-15.jsonl")
    s.add_argument("--classification", type=Path, default=ROOT / "docs/niche-analysis-2026-10-16/data/classification-272.csv")
    s.set_defaults(fn=cmd_sample)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
