#!/usr/bin/env python3
"""S3 watch-page atoms: anonymous watch-page GET -> "most replayed" heatmap, chapters, track at minute 1 / peaks.

Heatmap = relative replay intensity, a proxy for retention, NOT retention.
Subcommands: sample | run | atoms | summary   (see --help). Contract: 02-contracts.md §4.3.
Access rules: plain GET, no cookies/login/browser/API, 1 page / 8 s +- 2 s, 20 pages per UTC day, stop file DATA_DIR/YT_STOP.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

DATA_DIR = Path(os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Desktop/niche_finder/analysis_inputs/rulebase"))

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
    """[(startMillis, score)] from the heatmap marker list (entity form; old heatMarkerRenderer form as fallback)."""
    out = []
    for d in _walk(data):
        if d.get("markerType") == "MARKER_TYPE_HEATMAP":
            for m in d.get("markers", []):
                try:
                    out.append((int(m["startMillis"]), float(m["intensityScoreNormalized"])))
                except (KeyError, TypeError, ValueError):
                    pass
        elif "heatMarkerRenderer" in d:
            m = d["heatMarkerRenderer"]
            try:
                out.append((int(m["timeRangeStartMillis"]), float(m["heatMarkerIntensityScoreNormalized"])))
            except (KeyError, TypeError, ValueError):
                pass
    return sorted(out)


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
        return [], ""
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


def atoms_row(j):
    """One atoms_watch.csv row from a watch/<id>.json dict. No heatmap -> heat_n 0 and every heat/peak column ''."""
    sc, st, ch, dur = j["heat_score"], j["heat_start_ms"], j["chapters"], j.get("duration_s")
    r = {k: "" for k in COLUMNS}
    r.update(video_id=j["video_id"], channel_id=j["channel_id"], fetched_at=j["fetched_at"], http_status=j["http_status"],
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
