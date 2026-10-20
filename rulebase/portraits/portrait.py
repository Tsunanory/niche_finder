#!/usr/bin/env python3
"""Channel and lane portraits (contract §5): join every atom CSV that exists, one merged record per video.

    python3 rulebase/portraits/portrait.py build [--lanes]
"""
import csv
import os
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

DATA_DIR = Path(os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Desktop/niche_finder/analysis_inputs/rulebase"))


def num(x):
    """'' -> None, else float."""
    try:
        return float(x) if str(x).strip() != "" else None
    except ValueError:
        return None


def whole(x):
    v = num(x)
    return None if v is None else int(v)


def tags(x):
    return [t for t in str(x).split(";") if t]


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def mode(items):
    """Most common item, ties -> the smallest (deterministic). None for an empty list."""
    c = Counter(items)
    return min(c, key=lambda k: (-c[k], str(k))) if c else None


def load_table(data_dir):
    """-> (videos, sources). videos = one dict per atoms_meta row, optional atom files merged in by video_id.
    sources = {name: {"rows", "mtime", "orphans"}} for the files that exist. Audio clips are collapsed per video."""
    data_dir = Path(data_dir)
    meta_rows = read_csv(data_dir / "atoms_meta.csv")
    videos, by_id = [], {}
    for r in meta_rows:
        v = {
            "video_id": r["video_id"], "channel_id": r["channel_id"], "lane": r["lane"], "target": r["target"],
            "content_origin": r["content_origin"], "vocal_label": r["vocal_label"] or None,
            "persona_label": whole(r["persona_label"]), "published": datetime.fromisoformat(
                r["published"].replace("Z", "+00:00")).astimezone(timezone.utc) if r["published"] else None,
            "age_days": num(r["age_days"]), "duration_s": num(r["duration_s"]), "views": num(r["views"]),
            "likes": num(r["likes"]), "comments": num(r["comments"]), "vpd": num(r["vpd"]),
            "eligible": whole(r["eligible"]), "window": whole(r["window"]), "hit": whole(r["hit"]),
            "premiere": whole(r["premiere"]), "title_len": num(r["title_len"]),
            "title_has_year": whole(r["title_has_year"]), "title_template": r["title_template"] or None,
            "season": tags(r["season"]), "function": tags(r["function"]), "mood": tags(r["mood"]),
            "vocal_hint": r["vocal_hint"], "track_count": num(r["track_count"]),
        }
        v["vocal"] = {"vocal": 1, "instrumental": 0}.get(v["vocal_hint"])  # fallback; audio overrides below
        videos.append(v)
        by_id[v["video_id"]] = v
    sources = {"meta": _info(data_dir / "atoms_meta.csv", len(meta_rows), 0)}

    def merge(name, fields):
        path = data_dir / f"atoms_{name}.csv"
        if not path.exists():
            return []
        rows, orphans = read_csv(path), 0
        for r in rows:
            v = by_id.get(r["video_id"])
            if v is None:
                orphans += 1
                continue
            v[f"has_{name}"] = True
            for out, (col, cast) in fields.items():
                v[out] = cast(r.get(col, ""))
        sources[name] = _info(path, len(rows), orphans)
        return rows

    text = lambda x: x or None
    thumb_rows = merge("thumb", {
        "red_share": ("red_share", num), "palette": ("palette", text), "text_share": ("text_share", num),
        "layout": ("layout", text), "reuse_group": ("reuse_group", text),
        "reuse_prev_dist": ("reuse_prev_dist", num)})
    merge("autoframes", {"static_proxy": ("static_proxy", whole)})
    merge("watch", {"heat_n": ("heat_n", whole), "heat_peak1_s": ("heat_peak1_s", num),
                    "heat_intro_drop": ("heat_intro_drop", num)})
    merge("frames", {"static": ("static", whole), "animated": ("animated", whole),
                     "visual_kind": ("visual_kind", text), "loop_s": ("loop_s", num),
                     "cuts_per_min": ("cuts_per_min", num)})

    # reuse_cross: the video's reuse group holds >= 2 distinct channels (over ALL measured thumbnails)
    group_channels = defaultdict(set)
    for r in thumb_rows:
        if r.get("reuse_group"):
            group_channels[r["reuse_group"]].add(r["channel_id"])
    for v in videos:
        if v.get("has_thumb"):
            v["reuse_cross"] = bool(v["reuse_group"]) and len(group_channels[v["reuse_group"]]) >= 2

    # audio: one row per CLIP -> collapse to one value per video (median bpm, any-vocal, modal key / theme / rhyme)
    clips = defaultdict(list)
    path = data_dir / "atoms_audio.csv"
    if path.exists():
        rows = read_csv(path)
        orphans = 0
        for r in rows:
            if r["video_id"] in by_id:
                clips[r["video_id"]].append(r)
            else:
                orphans += 1
        sources["audio"] = _info(path, len(rows), orphans)
        for vid, cs in clips.items():
            v = by_id[vid]
            v["has_audio"] = True
            bpms = [b for b in (num(c["bpm"]) for c in cs) if b is not None]
            v["bpm"] = median(bpms) if bpms else None
            v["bpm_n_clips"] = len(bpms)
            voc = [x for x in (whole(c["vocals"]) for c in cs) if x is not None]
            if voc:  # audio beats the title hint only when it carries a verdict
                v["vocal"] = int(any(voc))
            v["key"] = mode([c["key"] for c in cs if c["key"]])
            v["lyrics_theme"] = mode([c["lyrics_theme"] for c in cs if c["lyrics_theme"]])
            v["rhyme_scheme"] = mode([c["rhyme_scheme"] for c in cs if c["rhyme_scheme"]])
    return videos, sources


def _info(path, rows, orphans):
    mtime = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return {"rows": rows, "mtime": mtime, "orphans": orphans}
