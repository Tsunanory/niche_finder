#!/usr/bin/env python3
"""Channel and lane portraits (contract §5): join every atom CSV that exists, one merged record per video.

    python3 rulebase/portraits/portrait.py build [--lanes]
"""
import csv
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median, quantiles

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


# ---------------------------------------------------------------------------------------------- leaves (§5)
LEAF_KEYS = (
    "sound.vocal_label sound.vocal_share sound.bpm_median sound.bpm_range sound.bpm_n_clips sound.key_top "
    "sound.tracks_per_video sound.lyric_themes sound.rhyme_top "
    "visual.static_share visual.static_proxy_share visual.visual_kind_top visual.loop_s_median visual.cuts_per_min "
    "visual.animated_share visual.persona_label "
    "thumbnail.red_share_median thumbnail.palette_top thumbnail.text_share thumbnail.layout_top "
    "thumbnail.reuse_inside thumbnail.reuse_cross_group "
    "title.len_median title.year_share title.templates "
    "length.duration_median_min length.duration_iqr_min "
    "cadence.uploads_per_week cadence.weekday_mode cadence.hour_mode_utc "
    "axes.base axes.season axes.function axes.mood "
    "engagement.heat_intro_drop_median engagement.heat_peak_rel_median engagement.likes_per_1k "
    "engagement.comments_per_1k engagement.premiere_share").split()

# leaves that come from a non-meta atom file -> that file ("provisional" until W2 re-runs)
LEAF_SOURCE = {
    **dict.fromkeys("sound.bpm_median sound.bpm_range sound.bpm_n_clips sound.key_top sound.lyric_themes "
                    "sound.rhyme_top".split(), "audio"),
    **dict.fromkeys("visual.static_share visual.visual_kind_top visual.loop_s_median visual.cuts_per_min "
                    "visual.animated_share".split(), "frames"),
    "visual.static_proxy_share": "autoframes",
    **{k: "thumb" for k in LEAF_KEYS if k.startswith("thumbnail.")},
    "engagement.heat_intro_drop_median": "watch", "engagement.heat_peak_rel_median": "watch",
}

# leaves whose value is a map {key: share} / a plain string / a number, for the lane aggregation
MAP_LEAVES = {"sound.lyric_themes", "thumbnail.palette_top", "title.templates", "axes.base", "axes.season",
              "axes.function", "axes.mood"}
STR_LEAVES = {"sound.vocal_label", "sound.key_top", "sound.rhyme_top", "visual.visual_kind_top",
              "thumbnail.layout_top", "cadence.weekday_mode"}

HEX = re.compile(r"#?([0-9a-fA-F]{6})")


def r4(x):
    return None if x is None else round(x, 4)


def _med(xs):
    xs = [x for x in xs if x is not None]
    return (r4(median(xs)), len(xs)) if xs else (None, 0)


def _share(flags):
    flags = [f for f in flags if f is not None]
    return (r4(sum(bool(f) for f in flags) / len(flags)), len(flags)) if flags else (None, 0)


def _mode(items):
    items = [i for i in items if i is not None]
    return (mode(items), len(items)) if items else (None, 0)


def _dist(items, n, top=None):
    """{value: share of the n videos}; most common first, ties alphabetical."""
    c = Counter(items)
    keys = sorted(c, key=lambda k: (-c[k], str(k)))[:top]
    return ({k: r4(c[k] / n) for k in keys}, n) if n else (None, 0)


def _bucket(palette):
    m = HEX.search(palette or "")
    if not m:
        return None
    rgb = [int(m.group(1)[i:i + 2], 16) // 32 * 32 for i in (0, 2, 4)]
    return "#%02x%02x%02x" % tuple(rgb)


def leaves(vs):
    """All 39 §5 leaves over the videos given -> {"block.key": (value, n)}. n = videos behind the value; null -> n 0.
    The caller filters (eligible / hit == 1)."""
    L = dict.fromkeys(LEAF_KEYS, (None, 0))
    if not vs:
        return L

    def has(v, src):
        return v.get(f"has_{src}")

    L["sound.vocal_label"] = _mode(v["vocal_label"] for v in vs)
    L["sound.vocal_share"] = _share(v["vocal"] for v in vs)
    bpm = [v["bpm"] for v in vs if v.get("bpm") is not None]
    if bpm:
        L["sound.bpm_median"] = _med(bpm)
        L["sound.bpm_range"] = ([r4(min(bpm)), r4(max(bpm))], len(bpm))
        L["sound.bpm_n_clips"] = (sum(v["bpm_n_clips"] for v in vs if v.get("bpm") is not None), len(bpm))
    L["sound.key_top"] = _mode(v.get("key") for v in vs)
    L["sound.tracks_per_video"] = _med(v["track_count"] for v in vs)
    themes = [v["lyrics_theme"] for v in vs if v.get("lyrics_theme")]
    L["sound.lyric_themes"] = _dist(themes, len(themes))
    L["sound.rhyme_top"] = _mode(v.get("rhyme_scheme") for v in vs)

    L["visual.static_share"] = _share(v.get("static") for v in vs)
    L["visual.static_proxy_share"] = _share(v.get("static_proxy") for v in vs)
    L["visual.visual_kind_top"] = _mode(v.get("visual_kind") for v in vs)
    L["visual.loop_s_median"] = _med(v.get("loop_s") for v in vs)
    L["visual.cuts_per_min"] = _med(v.get("cuts_per_min") for v in vs)
    L["visual.animated_share"] = _share(v.get("animated") for v in vs)
    L["visual.persona_label"] = _mode(v["persona_label"] for v in vs)

    L["thumbnail.red_share_median"] = _med(v.get("red_share") for v in vs)
    buckets = [b for b in (_bucket(v.get("palette")) for v in vs) if b]
    L["thumbnail.palette_top"] = _dist(buckets, len(buckets), top=3)
    L["thumbnail.text_share"] = _med(v.get("text_share") for v in vs)
    L["thumbnail.layout_top"] = _mode(v.get("layout") for v in vs)
    L["thumbnail.reuse_inside"] = _share(None if v.get("reuse_prev_dist") is None else v["reuse_prev_dist"] <= 8
                                         for v in vs)
    L["thumbnail.reuse_cross_group"] = _share(v["reuse_cross"] for v in vs if has(v, "thumb"))

    L["title.len_median"] = _med(v["title_len"] for v in vs)
    L["title.year_share"] = _share(v["title_has_year"] for v in vs)
    tpl = [v["title_template"] for v in vs if v["title_template"]]
    c = Counter(tpl)
    rep = [t for t in tpl if c[t] >= 2]  # singletons are noise
    L["title.templates"] = _dist(rep, len(tpl), top=3) if rep else (None, 0)

    mins = [v["duration_s"] / 60 for v in vs if v["duration_s"] is not None]
    if mins:
        L["length.duration_median_min"] = _med(mins)
        q = quantiles(mins, n=4, method="inclusive") if len(mins) > 1 else [mins[0]] * 3
        L["length.duration_iqr_min"] = ([r4(q[0]), r4(q[2])], len(mins))

    pubs = sorted(v["published"] for v in vs if v["published"])
    if pubs:
        L["cadence.weekday_mode"] = _mode(p.strftime("%a") for p in pubs)
        L["cadence.hour_mode_utc"] = _mode(p.hour for p in pubs)
        span = (pubs[-1] - pubs[0]).total_seconds() / 86400
        if len(pubs) >= 3 and span >= 7:
            L["cadence.uploads_per_week"] = (r4((len(pubs) - 1) / (span / 7)), len(pubs))

    base = [v["lane"] for v in vs]
    L["axes.base"] = _dist(base, len(vs))
    for ax in ("season", "function", "mood"):
        L[f"axes.{ax}"] = _dist([t for v in vs for t in set(v[ax])], len(vs))

    L["engagement.heat_intro_drop_median"] = _med(v.get("heat_intro_drop") for v in vs)
    L["engagement.heat_peak_rel_median"] = _med(
        v["heat_peak1_s"] / v["duration_s"] for v in vs if v.get("heat_peak1_s") is not None and v["duration_s"])
    L["engagement.likes_per_1k"] = _med(v["likes"] / v["views"] * 1000 for v in vs
                                         if v["likes"] is not None and v["views"])
    L["engagement.comments_per_1k"] = _med(v["comments"] / v["views"] * 1000 for v in vs
                                            if v["comments"] is not None and v["views"])
    L["engagement.premiere_share"] = _share(v["premiere"] for v in vs)
    return L
