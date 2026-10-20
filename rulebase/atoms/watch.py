#!/usr/bin/env python3
"""S3 watch-page atoms: anonymous watch-page GET -> "most replayed" heatmap, chapters, track at minute 1 / peaks.

Heatmap = relative replay intensity, a proxy for retention, NOT retention.
Subcommands: sample | run | atoms | summary   (see --help). Contract: 02-contracts.md §4.3.
Access rules: plain GET, no cookies/login/browser/API, 1 page / 8 s +- 2 s, 20 pages per UTC day, stop file DATA_DIR/YT_STOP.
Owner rule 2026-10-21: NO YouTube access from this Mac or any home-network device. `run` (and the HTTP clients themselves)
refuse unless RULEBASE_REMOTE_COLLECTOR=1 is set AND the hostname is not a home host (tsunanory, bee, MacBookAir.lan,
Ivans-Mac-mini.local, any *.lan / *.local). sample / atoms / summary read local files only and are not guarded.
"""
import argparse
import csv
import json
import os
import re
import random
import socket
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956/data"))

# substrings counted in every page and kept (as numbers) in watch/<id>.json, so a parser gap is visible without raw HTML
PROBE = ("MARKER_TYPE_HEATMAP", "heatMarkerRenderer", "chapterRenderer", "macroMarkersListItemRenderer",
         "DESCRIPTION_CHAPTERS", "AUTO_CHAPTERS", "chapteredPlayerBarRenderer")


# ---------------------------------------------------------------- parser
def extract_json(html, marker):
    """First JSON object that follows `marker =` in the page (raw_decode, no slicing); None if there is none."""
    dec = json.JSONDecoder()
    for m in re.finditer(r"\b" + re.escape(marker) + r"[\"'\]]*\s*=\s*", html):
        try:
            obj, _ = dec.raw_decode(html, m.end())
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    return None


def _walk(o):
    """Yield every dict inside o."""
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _text(t):
    if isinstance(t, dict):
        return t.get("simpleText") or "".join(r.get("text", "") for r in t.get("runs", []))
    return t if isinstance(t, str) else ""


def parse_heatmap(data):
    """[(startMillis, durationMillis, score)] from the heatmap marker list. The entity form wins; the old
    heatMarkerRenderer form is used only when there is no entity list (a page may carry both for the same video)."""
    ent, leg = [], []
    for d in _walk(data):
        if d.get("markerType") == "MARKER_TYPE_HEATMAP":
            for m in d.get("markers", []):
                try:
                    ent.append((int(m["startMillis"]), int(m.get("durationMillis", 0)), float(m["intensityScoreNormalized"])))
                except (KeyError, TypeError, ValueError):
                    pass
        elif "heatMarkerRenderer" in d:
            m = d["heatMarkerRenderer"]
            try:
                leg.append((int(m["timeRangeStartMillis"]), int(m.get("markerDurationMillis", 0)),
                            float(m["heatMarkerIntensityScoreNormalized"])))
            except (KeyError, TypeError, ValueError):
                pass
    return sorted(ent or leg)


def _player_chapters(data):
    """Creator chapters from the player bar (markersMap DESCRIPTION_CHAPTERS) or the description-chapters panel.
    AUTO_CHAPTERS are YouTube-generated, not tracks, and are ignored."""
    for d in _walk(data):
        if d.get("key") == "DESCRIPTION_CHAPTERS":
            got = [(int(c["chapterRenderer"]["timeRangeStartMillis"]) // 1000, _text(c["chapterRenderer"].get("title")))
                   for c in d.get("value", {}).get("chapters", []) if "chapterRenderer" in c]
            if got:
                return got
        if "description-chapters" in str(d.get("targetId", "")):
            got = []
            for it in _walk(d):
                r = it.get("macroMarkersListItemRenderer")
                if r:
                    start = r.get("onTap", {}).get("watchEndpoint", {}).get("startTimeSeconds")
                    if start is not None:
                        got.append((int(start), _text(r.get("title"))))
            if got:
                return got
    return []


# first group: h:mm:ss or m:ss at line start (optional bracket), then the title; same idea as S1 has_chapters
_TS = re.compile(r"^\s*[\[(]?(?:(\d{1,2}):)?(\d{1,2}):(\d{2})[\])]?[\s\-–—:|.)]*(.*)$")


def _desc_chapters(desc):
    got = []
    for line in (desc or "").splitlines():
        m = _TS.match(line)
        if m:
            h, mi, s, title = m.groups()
            got.append((int(h or 0) * 3600 + int(mi) * 60 + int(s), title.strip()))
    return got if len(got) >= 3 and got[0][0] == 0 else []


def parse_chapters(player, data):
    got = _player_chapters(data or {})
    src = "player"
    if not got:
        got = _desc_chapters(((player or {}).get("videoDetails") or {}).get("shortDescription"))
        src = "desc"
    if not got:
        return [], "none"
    return [{"start_s": s, "title": t} for s, t in sorted(got, key=lambda x: x[0])], src


def parse_page(html):
    player = extract_json(html, "ytInitialPlayerResponse")
    data = extract_json(html, "ytInitialData")
    details = (player or {}).get("videoDetails") or {}
    try:
        duration_s = int(details.get("lengthSeconds"))
    except (TypeError, ValueError):
        duration_s = None
    chapters, src = parse_chapters(player, data)
    return {"ok": player is not None, "duration_s": duration_s,
            "playability": ((player or {}).get("playabilityStatus") or {}).get("status"),
            "heat": parse_heatmap(data or {}), "chapters": chapters, "chapters_source": src,
            "probe": {k: html.count(k) for k in PROBE}}


# ---------------------------------------------------------------- peaks, tracks, atoms row
COLUMNS = ["video_id", "channel_id", "fetched_at", "http_status", "heat_n", "heat_peak1_s", "heat_peak2_s", "heat_peak3_s",
           "heat_peak1_score", "heat_intro_drop", "heat_mean", "chapters_n", "track_at_60s", "track_at_peak1",
           "track_at_peak2", "peak_track_is_first"]


def find_peaks(scores):
    """Up to 3 marker indices, best first: local maxima (>= both neighbours), marker 0 skipped, >= 2 markers apart."""
    n = len(scores)
    if n < 3 or max(scores) == min(scores):
        return []
    cand = [i for i in range(1, n) if scores[i] >= scores[i - 1] and (i == n - 1 or scores[i] >= scores[i + 1])]
    peaks = []
    for i in sorted(cand, key=lambda i: (-scores[i], i)):  # ponytail: greedy by score, ties -> earlier marker
        if all(abs(i - j) >= 2 for j in peaks):
            peaks.append(i)
        if len(peaks) == 3:
            break
    return peaks


def _chapter_idx(chapters, t, duration_s):
    if not chapters or (duration_s is not None and t >= duration_s):
        return None
    idx = [i for i, c in enumerate(chapters) if c["start_s"] <= t]
    return idx[-1] if idx else None


def track_at(chapters, t, duration_s):
    i = _chapter_idx(chapters, t, duration_s)
    return "" if i is None else chapters[i]["title"]


def atoms_row(j, channel_id=""):
    """One atoms_watch.csv row from a watch/<id>.json dict (channel_id comes from watch_sample.csv, not from the page). No heatmap -> heat_n 0 and every heat/peak column ''."""
    st, sc = [m[0] for m in j["heat_markers"]], [m[2] for m in j["heat_markers"]]
    ch, dur = j["chapters"], j.get("duration_s")
    r = {k: "" for k in COLUMNS}
    r.update(video_id=j["video_id"], channel_id=channel_id, fetched_at=j["fetched_at"], http_status=j["http_status"],
             heat_n=len(sc), chapters_n=len(ch), track_at_60s=track_at(ch, 60, dur))
    if not sc:
        return r
    r["heat_mean"] = round(sum(sc) / len(sc), 4)
    if len(sc) >= 2:
        tail = sc[1:5]
        r["heat_intro_drop"] = round(sc[0] - sum(tail) / len(tail), 4)
    peaks = find_peaks(sc)
    for n, i in enumerate(peaks, 1):
        r["heat_peak%d_s" % n] = round(st[i] / 1000, 2)
    if peaks:
        r["heat_peak1_score"] = round(sc[peaks[0]], 4)
        r["track_at_peak1"] = track_at(ch, st[peaks[0]] / 1000, dur)
        if ch:
            r["peak_track_is_first"] = int(_chapter_idx(ch, st[peaks[0]] / 1000, dur) == 0)
    if len(peaks) > 1:
        r["track_at_peak2"] = track_at(ch, st[peaks[1]] / 1000, dur)
    return r


# ---------------------------------------------------------------- sample (pair rule, 02-contracts.md §3)
ROOT = Path("/Users/tsunanory/Desktop/niche_finder")
UPLOADS = ROOT / "analysis_inputs/uploads-2026-10-15.jsonl"
CLASSIFICATION = ROOT / "docs/niche-analysis-2026-10-16/data/classification-272.csv"
AS_OF = datetime(2026, 10, 15, 13, 30, tzinfo=timezone.utc)
PILOT_LANES = ["bedroom_dark_rnb", "quiet_instrumental_reading", "coffee_neosoul_chill_rnb",
               "night_cozy_instrumental_jazz", "cozy_indie_folk"]
# §3 expected values (lead + two reviewers reproduced them 2026-10-20) and the pair-rule expectations
EXPECTED = {"uploads": 12026, "eligible": 10924, "window": 4066, "hits": 633, "channels_with_window": 263, "lanes": 61,
            "premiere_window": 435, "premiere_hits": 82, "target_hits": 525, "target_window": 3636,
            "replicable_hits": 294, "replicable_window": 2022, "allcat_hits": 648, "allcat_window": 4103,
            "pair_hits": 294, "pair_partners": 208,
            "pilot_lane_pairs": {"bedroom_dark_rnb": 24, "quiet_instrumental_reading": 19, "coffee_neosoul_chill_rnb": 3,
                                 "night_cozy_instrumental_jazz": 14, "cozy_indie_folk": 7}}


def load_videos(uploads_path=UPLOADS, class_path=CLASSIFICATION):
    """Every upload of the 272 classified channels with the §3 flags. Read-only on the inputs."""
    with open(class_path, encoding="utf-8", newline="") as f:
        cls = {r["channel_id"]: r for r in csv.DictReader(f)}
    vids = []
    with open(uploads_path, encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            c = cls.get(d["channel_id"])
            if c is None:
                continue
            for u in d["uploads"]:
                age = (AS_OF - datetime.fromisoformat(u["published"])).total_seconds() / 86400  # float, never timedelta.days
                elig = u["category"] == "10" and u["duration"] >= 1200
                win = elig and 7 <= age <= 30
                vids.append({"video_id": u["id"], "channel_id": d["channel_id"], "lane": c["decision_group"],
                             "category": u["category"], "duration": u["duration"], "views": u["views"], "age_days": age,
                             "premiere": int(u["live"] is not None), "eligible": elig, "window": win,
                             "hit": (int(u["views"] >= 10000) if win else None),
                             "replicable": c["target_status"] == "target" and c["content_origin_label"] == "ai_original",
                             "target": c["target_status"] == "target"})
    return vids, len({c["decision_group"] for c in cls.values()})


def compute_stats(vids, n_lanes):
    win = [v for v in vids if v["window"]]
    allcat = [v for v in vids if v["duration"] >= 1200 and 7 <= v["age_days"] <= 30]
    hit = lambda xs: sum(v["hit"] == 1 for v in xs)
    return {"uploads": len(vids), "eligible": sum(v["eligible"] for v in vids), "window": len(win), "hits": hit(win),
            "channels_with_window": len({v["channel_id"] for v in win}), "lanes": n_lanes,
            "premiere_window": sum(v["premiere"] for v in win), "premiere_hits": sum(v["premiere"] for v in win if v["hit"] == 1),
            "target_hits": hit([v for v in win if v["target"]]), "target_window": sum(v["target"] for v in win),
            "replicable_hits": hit([v for v in win if v["replicable"]]), "replicable_window": sum(v["replicable"] for v in win),
            "allcat_hits": sum(v["views"] >= 10000 for v in allcat), "allcat_window": len(allcat)}


def check_expected(stats):
    return ["%s: expected %r, got %r" % (k, e, stats.get(k)) for k, e in EXPECTED.items() if stats.get(k) != e]


def build_pairs(vids):
    """Pair rule: replicable window hits by video_id; partner = unused window non-hit of the SAME channel with the closest
    age_days, only if |dage| <= 5 (tie: smaller video_id). Returns [{"pair": hit_id, "lane", "channel_id", "hit", "partner"|None}]."""
    nonhits = {}
    for v in vids:
        if v["hit"] == 0:
            nonhits.setdefault(v["channel_id"], []).append(v)
    used, out = set(), []
    for h in sorted((v for v in vids if v["hit"] == 1), key=lambda v: v["video_id"]):
        best = None
        for n in nonhits.get(h["channel_id"], []):
            d = abs(n["age_days"] - h["age_days"])
            if n["video_id"] not in used and d <= 5 and (best is None or (d, n["video_id"]) < best[0]):
                best = ((d, n["video_id"]), n)
        if best:
            used.add(best[1]["video_id"])
        out.append({"pair": h["video_id"], "lane": h["lane"], "channel_id": h["channel_id"], "hit": h,
                    "partner": best[1] if best else None})
    return out


def pick_pilot(pairs, lanes):
    """Per lane: first pair (with a partner) by hit id, then the next pair from a different channel if the lane has one."""
    got = []
    for lane in lanes:
        lp = [p for p in pairs if p["lane"] == lane and p["partner"]]  # build_pairs output is sorted by hit id
        if not lp:
            continue
        second = next((p for p in lp[1:] if p["channel_id"] != lp[0]["channel_id"]), lp[1] if len(lp) > 1 else None)
        got += [{"lane": lane, "n": n, "pair": p} for n, p in enumerate([lp[0]] + ([second] if second else []), 1)]
    return got


def _row(v, role, lane, pair, extra):
    return dict(extra, lane=lane, pair=pair, role=role, video_id=v["video_id"], channel_id=v["channel_id"],
                age_days="%.4f" % v["age_days"], views=v["views"], premiere=v["premiere"])


PILOT_COLS = ["lane", "pair", "role", "video_id", "channel_id", "age_days", "views", "premiere"]
SAMPLE_COLS = ["priority"] + PILOT_COLS


def pilot_rows(pilot):
    return [_row(v, role, g["lane"], g["n"], {}) for g in pilot for role, v in (("hit", g["pair"]["hit"]), ("partner", g["pair"]["partner"]))]


def sample_rows(pairs, pilot):
    pid = {g["pair"]["pair"] for g in pilot}
    rows = []
    for p in pairs:
        prio = 1 if p["pair"] in pid else 2 if p["lane"] in PILOT_LANES else 3
        for role, v in (("hit", p["hit"]), ("partner", p["partner"])):
            if v:
                rows.append(_row(v, role, p["lane"], p["pair"], {"priority": prio}))
    return sorted(rows, key=lambda r: (r["priority"], r["lane"], r["pair"], r["role"]))


def write_csv(path, cols, rows):
    """.tmp + os.replace, RFC 4180 quoting."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def cmd_sample(_args):
    vids, n_lanes = load_videos()
    stats = compute_stats(vids, n_lanes)
    pairs = build_pairs([v for v in vids if v["replicable"] and v["window"]])
    stats.update(pair_hits=len(pairs), pair_partners=sum(1 for p in pairs if p["partner"]),
                 pilot_lane_pairs={l: sum(1 for p in pairs if p["lane"] == l and p["partner"]) for l in PILOT_LANES})
    print("§3 expected vs computed:")
    for k, e in EXPECTED.items():
        print("  %-22s expected %-12s computed %s" % (k, e if not isinstance(e, dict) else "", stats[k] if not isinstance(e, dict) else ""))
        if isinstance(e, dict):
            for kk, ee in e.items():
                print("    %-30s expected %-4s computed %s" % (kk, ee, stats[k][kk]))
    bad = check_expected(stats)
    if bad:
        print("MISMATCH - nothing written:\n  " + "\n  ".join(bad))
        return 1
    pilot = pick_pilot(pairs, PILOT_LANES)
    prows, srows = pilot_rows(pilot), sample_rows(pairs, pilot)
    write_csv(DATA_DIR / "pilot_pairs.csv", PILOT_COLS, prows)
    write_csv(DATA_DIR / "watch_sample.csv", SAMPLE_COLS, srows)
    print("pilot_pairs.csv: %d videos; watch_sample.csv: %d pages" % (len(prows), len(srows)))
    counts = {}
    for r in srows:
        counts[(r["lane"], r["priority"])] = counts.get((r["lane"], r["priority"]), 0) + 1
    print("%-34s %s %s %s" % ("lane", "p1", "p2", "p3"))
    for lane in sorted({k[0] for k in counts}):
        print("%-34s %2d %3d %3d" % (lane, *(counts.get((lane, q), 0) for q in (1, 2, 3))))
    print("total by priority:", {q: sum(c for (l, qq), c in counts.items() if qq == q) for q in (1, 2, 3)})
    return 0


# ---------------------------------------------------------------- fetcher
URL = "https://www.youtube.com/watch?v=%s"
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/130.0.0.0 Safari/537.36",
           "Accept-Language": "en-US,en;q=0.9",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
PACE_S, JITTER_S = 8, 2


HOME_HOSTS = {"macbookair.lan", "tsunanory", "ivans-mac-mini.local", "bee"}


def remote_collector_problem(host=None, env=None):
    """None if this machine may talk to YouTube, else the reason it may not (owner rule 2026-10-21: only a remote
    collector in another network; this Mac and every home-network device are out)."""
    host = (socket.gethostname() if host is None else host).strip().lower()
    env = os.environ if env is None else env
    if env.get("RULEBASE_REMOTE_COLLECTOR") != "1":
        return "RULEBASE_REMOTE_COLLECTOR=1 is not set (network modes run only on the remote collector)"
    if not host or host in HOME_HOSTS or host.endswith((".lan", ".local")):
        return "host %r is on the home network" % host
    return None


def _require_remote_collector():
    why = remote_collector_problem()
    if why:  # RuntimeError, not OSError: fetch_run would log an OSError as a retryable neterr
        raise RuntimeError("YouTube access refused: " + why)


def http_get(url, timeout=30):
    """Anonymous GET -> (status, final_url, body). urlopen has no cookie jar; redirects are followed so a consent/sorry
    redirect shows up in final_url."""
    _require_remote_collector()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout) as r:
            return r.status, r.geturl(), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.geturl(), ""


def curl_get(url, timeout=30):
    """Same contract as http_get through the system curl (the client the lead verified on 2026-10-20). `-q` = ignore
    ~/.curlrc; no -b/-c = no cookies; no -f = a 403/429 still returns its status."""
    _require_remote_collector()
    cmd = ["curl", "-q", "-sS", "-L", "--max-time", str(timeout), "-w", "\n__CURL__%{http_code} %{url_effective}"]
    for k, v in HEADERS.items():
        cmd += ["-H", "%s: %s" % (k, v)]
    r = subprocess.run(cmd + [url], capture_output=True, timeout=timeout + 10)
    if r.returncode:
        raise OSError("curl rc=%d %s" % (r.returncode, r.stderr.decode("utf-8", "replace").strip()))
    body, _, tail = r.stdout.rpartition(b"\n__CURL__")
    status, _, final = tail.decode().partition(" ")
    return int(status), final.strip(), body.decode("utf-8", "replace")


def _utc(now):
    return now().astimezone(timezone.utc)


MAX_HARD = 3  # an id with this many noparse / http5xx log lines is skipped (it never parses; do not burn requests on it)


def _read_log(today):
    """(lines dated today, {id: noparse/http5xx lines}). Every line of today counts toward the cap, whatever its status
    (a timed-out request may have reached YouTube). Resume is separate: only a stored watch/<id>.json marks a page done."""
    used, hard = 0, {}
    log = DATA_DIR / "watch.log"
    for line in (log.read_text().splitlines() if log.exists() else []):
        f = line.split()
        if len(f) >= 3:
            used += f[0] == today
            if f[2] == "noparse" or re.fullmatch(r"http5\d\d", f[2]):  # wall / neterr / other 4xx are not "never parses"
                hard[f[1]] = hard.get(f[1], 0) + 1
    return used, hard


def _write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False))
    os.replace(tmp, path)


def build_atoms():
    """Rewrite atoms_watch.csv (atomically) from every watch/*.json."""
    sample = DATA_DIR / "watch_sample.csv"
    chan = {}
    if sample.exists():
        with open(sample, encoding="utf-8", newline="") as f:
            chan = {r["video_id"]: r["channel_id"] for r in csv.DictReader(f)}
    js = [json.loads(f.read_text()) for f in sorted((DATA_DIR / "watch").glob("*.json"))]
    rows = [atoms_row(j, chan.get(j["video_id"], "")) for j in js]
    if rows:
        write_csv(DATA_DIR / "atoms_watch.csv", COLUMNS, rows)
    return len(rows)


def fetch_run(max_n, cap, opener=http_get, sleep=time.sleep, now=lambda: datetime.now(timezone.utc)):
    """Fetch up to max_n pages, never more than cap per UTC day (counted from watch.log), never past a stop signal."""
    today = _utc(now).strftime("%Y-%m-%d")
    stop_file, out = DATA_DIR / "YT_STOP", {"fetched": 0, "stopped": None}
    used, hard = _read_log(today)
    with open(DATA_DIR / "watch_sample.csv", encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if not (DATA_DIR / "watch" / (r["video_id"] + ".json")).exists()]  # stored = done
    skipped = [r["video_id"] for r in rows if hard.get(r["video_id"], 0) >= MAX_HARD]
    # priority tiers stay; inside a tier untried ids go before ids that failed to parse (stable sort = sample order)
    todo = sorted((r for r in rows if r["video_id"] not in skipped), key=lambda r: (int(r["priority"]), hard.get(r["video_id"], 0)))
    budget = min(max_n, cap - used)
    out.update(used_today=used, cap=cap, left_in_sample=len(todo), skipped=skipped)
    bad = 0
    for i, r in enumerate(todo[:max(budget, 0)]):
        if i:
            sleep(PACE_S + random.uniform(-JITTER_S, JITTER_S))
        if stop_file.exists():
            out["stopped"] = "YT_STOP exists: " + stop_file.read_text().strip()
            break
        vid, url, stamp = r["video_id"], URL % r["video_id"], _utc(now).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            status, final, body = opener(url)
        except OSError as e:
            status, final, body, err = 0, url, "", e
        else:
            err = None
        page = parse_page(body) if err is None else None
        wall = (status in (403, 429) or "google.com/sorry" in final or "consent.youtube.com" in final
                or (err is None and status == 200 and not page["ok"] and "consent.youtube.com" in body))
        if wall:
            word = "wall"
        elif err is not None:
            word = "neterr"
        elif status != 200:
            word = "http%d" % status
        elif not page["ok"]:
            word = "noparse"
        else:
            word = "ok" if page["playability"] in (None, "OK") else "unplayable"
        heat_n = len(page["heat"]) if page and page["ok"] else 0
        chap_n = len(page["chapters"]) if page and page["ok"] else 0
        with open(DATA_DIR / "watch.log", "a") as f:
            f.write("%s %s %s %d %d %d\n" % (today, vid, word, len(body.encode()), heat_n, chap_n))
        if wall:
            try:  # one line; never overwrite another session's stop
                with open(stop_file, "x") as f:
                    f.write("S3 %s %s %s\n" % (stamp, url, status))
            except FileExistsError:
                pass
            out["stopped"] = "wall: HTTP %s %s" % (status, final)
            break
        if word in ("ok", "unplayable"):
            bad = 0
            out["fetched"] += 1
            _write_json(DATA_DIR / "watch" / (vid + ".json"), {  # contract §4.3 shape (+ playability)
                "video_id": vid, "fetched_at": stamp, "http_status": status, "duration_s": page["duration_s"],
                "heat_n": heat_n, "heat_markers": [list(h) for h in page["heat"]], "chapters": page["chapters"],
                "chapters_source": page["chapters_source"], "probe": page["probe"], "playability": page["playability"]})
            out["atoms_rows"] = build_atoms()  # atoms_watch.csv is rewritten after every page
        else:
            bad += 1
            if bad >= 2:
                out["stopped"] = "two bad pages in a row (last: %s)" % word
                break
    if skipped and out["stopped"]:
        out["stopped"] += "; skipped after %d noparse/http5xx lines: %s" % (MAX_HARD, ", ".join(skipped))
    out["atoms_rows"] = build_atoms()  # also when nothing new was fetched
    return out


# ---------------------------------------------------------------- summary (descriptive; n next to every number)
def _med(xs):
    return round(statistics.median(xs), 4) if xs else None


def summary_data(js, lane_of):
    groups = {}
    for j in js:
        groups.setdefault(lane_of.get(j["video_id"], "?"), []).append(j)
    groups["ALL"] = list(js)
    out = {}
    for name, g in groups.items():
        rows = [(atoms_row(j), j.get("duration_s")) for j in g]  # channel_id is not needed here
        heat = [(r, d) for r, d in rows if r["heat_n"]]
        p1 = [(r["heat_peak1_s"], d) for r, d in heat if r["heat_peak1_s"] != ""]
        first = [r["peak_track_is_first"] for r, _ in heat if r["peak_track_is_first"] != ""]
        buckets = {"<1": 0, "1-3": 0, "3-10": 0, "10+": 0}
        for s, _ in p1:
            buckets["<1" if s < 60 else "1-3" if s < 180 else "3-10" if s < 600 else "10+"] += 1
        rel = [s / d for s, d in p1 if d]
        drops = [r["heat_intro_drop"] for r, _ in heat if r["heat_intro_drop"] != ""]
        chap = [r["chapters_n"] for r, _ in rows if r["chapters_n"]]
        out[name] = {"pages": len(rows), "with_heat": len(heat), "intro_drop_median": _med(drops), "intro_drop_n": len(drops),
                     "peak1_minutes": buckets, "peak1_n": len(p1), "peak1_rel_median": _med(rel), "peak1_rel_n": len(rel),
                     "peak_first_k": sum(first), "peak_first_n": len(first), "chapters_median": _med(chap),
                     "with_chapters": len(chap)}
    return out


def summary_lines(js, lane_of):
    lines = ["heatmap = relative replay intensity, proxy for retention, not retention (n = pages read, descriptive only)"]
    for name, g in sorted(summary_data(js, lane_of).items(), key=lambda kv: (kv[0] == "ALL", kv[0])):
        pct = lambda k, n: "%d/%d" % (k, n) + (" (%.0f%%)" % (100 * k / n) if n else "")
        lines += ["%s  n=%d pages" % (name, g["pages"]),
                  "  heatmap present: %s, n=%d" % (pct(g["with_heat"], g["pages"]), g["pages"]),
                  "  intro drop (marker0 - mean of markers 1-4) median: %s, n=%d" % (g["intro_drop_median"], g["intro_drop_n"]),
                  "  peak1 by minute %s, n=%d; peak1 / duration median %s, n=%d"
                  % (g["peak1_minutes"], g["peak1_n"], g["peak1_rel_median"], g["peak1_rel_n"]),
                  "  peak track is the first track: %s, n=%d (videos with chapters and a peak)"
                  % (pct(g["peak_first_k"], g["peak_first_n"]), g["peak_first_n"]),
                  "  chapters per video (videos that have any) median: %s, n=%d of %d pages"
                  % (g["chapters_median"], g["with_chapters"], g["pages"])]
    return lines


# ---------------------------------------------------------------- CLI
def cmd_run(a):
    why = remote_collector_problem()
    if why:
        print("REFUSED (exit 3): %s.\nOwner rule 2026-10-21: no YouTube access from this Mac or any home-network device; "
              "`run` works only on a remote collector with RULEBASE_REMOTE_COLLECTOR=1." % why)
        return 3
    r = fetch_run(a.max, a.cap, curl_get if a.client == "curl" else http_get)
    print("fetched %(fetched)d; counted today %(used_today)d of cap %(cap)d before this run; %(left_in_sample)d pages left in "
          "watch_sample.csv; atoms rows %(atoms_rows)d" % r)
    if r["skipped"]:
        print("SKIPPED (%d noparse/http5xx lines each, not asked again): %s" % (MAX_HARD, ", ".join(r["skipped"])))
    if r["stopped"]:
        print("STOPPED:", r["stopped"])
    return 0


def cmd_atoms(_a):
    print("atoms_watch.csv rows:", build_atoms())
    return 0


def cmd_summary(_a):
    js = [json.loads(f.read_text()) for f in sorted((DATA_DIR / "watch").glob("*.json"))]
    with open(DATA_DIR / "watch_sample.csv", encoding="utf-8", newline="") as f:
        lane_of = {r["video_id"]: r["lane"] for r in csv.DictReader(f)}
    print("\n".join(summary_lines(js, lane_of)))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sample", help="check §3 expected values, write pilot_pairs.csv + watch_sample.csv").set_defaults(fn=cmd_sample)
    r = sub.add_parser("run", help="fetch pages (resumes; daily cap counted from watch.log). REFUSES (exit 3) unless "
                                   "RULEBASE_REMOTE_COLLECTOR=1 and the host is not a home-network host")
    r.add_argument("--max", type=int, default=20, help="pages in this call (keep a call under 10 min: <= 60)")
    r.add_argument("--cap", type=int, default=20, help="pages per UTC day; raise only after the lead's 'S3 full: <N>/day'")
    r.add_argument("--client", choices=("curl", "urllib"), default="curl",
                   help="plain GET client (default curl, the one verified on 2026-10-20; urllib got a 429 sorry page on 2026-10-20)")
    r.set_defaults(fn=cmd_run)
    sub.add_parser("atoms", help="rebuild atoms_watch.csv from watch/*.json").set_defaults(fn=cmd_atoms)
    sub.add_parser("summary", help="descriptive summary of what was fetched").set_defaults(fn=cmd_summary)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
