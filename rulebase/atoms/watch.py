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
