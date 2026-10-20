#!/usr/bin/env python3
"""Channel and lane portraits (contract §5): join every atom CSV that exists, one merged record per video.

    python3 rulebase/portraits/portrait.py build [--lanes]
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median, quantiles

AS_OF = datetime(2026, 10, 15, 13, 30, tzinfo=timezone.utc)
NOTES = "/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956"
DATA_DIR = Path(os.environ.get("RULEBASE_DATA", NOTES + "/data"))
UPLOADS = "/Users/tsunanory/Desktop/niche_finder/analysis_inputs/uploads-2026-10-15.jsonl"  # read-only, handles + titles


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
            "has_chapters": whole(r["has_chapters"]),
        }
        if v["published"]:  # §3 float age from `published`; the csv age_days is rounded to 4 places (flips |Δage| <= 5 ties)
            v["age_days"] = (AS_OF - v["published"]).total_seconds() / 86400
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
        "reuse_prev_dist": ("reuse_prev_dist", num),
        "has_text": ("has_text", whole)})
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


# ------------------------------------------------------------------------------------- portraits (§5)
AS_OF_ISO = "2026-10-15T13:30:00Z"
SOURCES = ["meta", "thumb", "autoframes", "watch", "frames", "audio"]


def _nest(L):
    """{"block.key": (value, n)} -> ({block: {key: value}}, {"block.key": n})"""
    facets, ns = {}, {}
    for k, (val, n) in L.items():
        block, key = k.split(".", 1)
        facets.setdefault(block, {})[key] = val
        ns[k] = n
    return facets, ns


def build_channel(cid, vs, handle=""):
    """One channel portrait. vs = every video of the channel (eligible ones feed `facets`, hit == 1 ones `facets_hit`)."""
    elig = [v for v in vs if v["eligible"] == 1]
    hits = [v for v in vs if v["hit"] == 1]
    n_window = sum(v["window"] == 1 for v in vs)
    facets, n_f = _nest(leaves(elig))
    facets_hit, n_h = _nest(leaves(hits))
    first = vs[0]
    return {
        "channel_id": cid, "handle": handle, "lane": first["lane"], "target": first["target"],
        "content_origin": first["content_origin"], "as_of": AS_OF_ISO,
        "n_videos": len(vs), "n_eligible": len(elig), "n_window": n_window, "hits": len(hits),
        "hit_rate": r4(len(hits) / n_window) if n_window else None,
        "vpd_median": _med(v["vpd"] for v in elig)[0],
        "coverage": {s: sum(1 for v in elig if s == "meta" or v.get(f"has_{s}")) for s in SOURCES},
        "facets": facets, "facets_hit": facets_hit, "n": {"facets": n_f, "facets_hit": n_h},
    }


def _agg(key, items):
    """Lane value of one leaf from the channels' (value, n) pairs. -> (value, n_videos, n_channels)"""
    have = [(v, n) for v, n in items if v is not None]
    if not have:
        return None, 0, 0
    vals, n_vid, k = [v for v, _ in have], sum(n for _, n in have), len(have)
    if key in MAP_LEAVES:  # top-3 by mean share over the channels that have the leaf (absent entry = 0)
        names = {t for m in vals for t in m}
        mean = {t: sum(m.get(t, 0) for m in vals) / k for t in names}
        top = sorted(mean, key=lambda t: (-mean[t], t))[:3]
        return {t: r4(mean[t]) for t in top}, n_vid, k
    if key in STR_LEAVES:
        return mode(vals), n_vid, k
    if key == "sound.bpm_range":  # sampled range over the lane
        return [min(v[0] for v in vals), max(v[1] for v in vals)], n_vid, k
    if key == "length.duration_iqr_min":
        return [r4(median(v[i] for v in vals)) for i in (0, 1)], n_vid, k
    if key == "sound.bpm_n_clips":
        return sum(vals), n_vid, k
    if key == "visual.persona_label":  # channel label 0/1 -> share of persona channels
        return r4(sum(vals) / k), n_vid, k
    return r4(median(vals)), n_vid, k


def build_lane(ps, only_replicable=True):
    """Lane portrait from the channel portraits of ONE lane (contract §5). By default only REPLICABLE channels
    (target + ai_original) feed it; compare.py passes only_replicable=False for groups it picked itself.
    Numeric leaf = median over the channels with a value, map leaf = top-3 by mean share, string leaf = mode.
    Counts are sums; n.<block>[leaf] = {"videos": N, "channels": M}."""
    use = [p for p in ps if p["target"] == "target" and p["content_origin"] == "ai_original"] if only_replicable else ps
    n_window, hits = sum(p["n_window"] for p in use), sum(p["hits"] for p in use)
    out = {"lane": ps[0]["lane"], "as_of": AS_OF_ISO, "n_channels": len(use),
           "n_hit_channels": sum(p["hits"] > 0 for p in use), "n_channels_all": len(ps),
           "n_videos": sum(p["n_videos"] for p in use), "n_eligible": sum(p["n_eligible"] for p in use),
           "n_window": n_window, "hits": hits, "hit_rate": r4(hits / n_window) if n_window else None,
           "vpd_median": _med(p["vpd_median"] for p in use)[0],
           "coverage": {s: sum(p["coverage"][s] for p in use) for s in SOURCES}}
    n = {"facets": {}, "facets_hit": {}}
    for block in ("facets", "facets_hit"):
        out[block] = {}
        for key in LEAF_KEYS:
            b, k = key.split(".", 1)
            val, n_vid, n_ch = _agg(key, [(p[block][b][k], p["n"][block][key]) for p in use])
            out[block].setdefault(b, {})[k] = val
            n[block][key] = {"videos": n_vid, "channels": n_ch}
    out["n"] = n
    return out


def load_handles(path):
    """channel_id -> '@handle' from the uploads jsonl (`url` field). {} when the file is missing."""
    handles = {}
    if path and Path(path).exists():
        with open(path, encoding="utf-8") as f:
            for line in f:
                r = json.loads(line)
                m = re.search(r"/(@[^/?#]+)", r.get("url", ""))
                handles[r["channel_id"]] = m.group(1) if m else ""
    return handles


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


BASE_COLS = ("channel_id handle lane target content_origin n_videos n_eligible n_window hits hit_rate vpd_median "
             "cov_meta cov_thumb cov_autoframes cov_watch cov_frames cov_audio").split()


def _cell(v):
    if v is None:
        return ""
    return json.dumps(v, ensure_ascii=False, separators=(",", ":")) if isinstance(v, (dict, list)) else v


def write_all(data_dir, handles=None, lanes=False):
    """portraits/<cid>.json, portraits.csv, and with lanes=True portraits_lane.json. -> (channel portraits, lane dict)"""
    data_dir, handles = Path(data_dir), handles or {}
    videos, _ = load_table(data_dir)
    by_channel = defaultdict(list)
    for v in videos:
        by_channel[v["channel_id"]].append(v)
    ps = [build_channel(c, by_channel[c], handles.get(c, "")) for c in sorted(by_channel)]
    for p in ps:
        atomic_write(data_dir / "portraits" / f"{p['channel_id']}.json", json.dumps(p, ensure_ascii=False, indent=1))
    cols = BASE_COLS + [f"{b}.{k}" for b in ("facets", "facets_hit") for k in LEAF_KEYS]
    tmp = data_dir / "portraits.csv.tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for p in ps:
            base = [p["channel_id"], p["handle"], p["lane"], p["target"], p["content_origin"], p["n_videos"],
                    p["n_eligible"], p["n_window"], p["hits"], p["hit_rate"], p["vpd_median"]]
            base += [p["coverage"][s] for s in SOURCES]
            leaf_cells = [_cell(p[b][k.split(".")[0]][k.split(".", 1)[1]]) for b in ("facets", "facets_hit")
                          for k in LEAF_KEYS]
            w.writerow([_cell(c) for c in base] + leaf_cells)
    os.replace(tmp, data_dir / "portraits.csv")
    lane_dict = {}
    if lanes:
        by_lane = defaultdict(list)
        for p in ps:
            by_lane[p["lane"]].append(p)
        lane_dict = {ln: build_lane(by_lane[ln]) for ln in sorted(by_lane)}
        atomic_write(data_dir / "portraits_lane.json", json.dumps(lane_dict, ensure_ascii=False, indent=1))
    return ps, lane_dict


# ------------------------------------------------------------------------------- expected values (§3)
EXPECTED = {"uploads": 12026, "eligible": 10924, "window": 4066, "hits": 633, "channels_with_window": 263,
            "lanes": 61, "premiere_window": 435, "premiere_hits": 82, "target_window": 3636, "target_hits": 525,
            "replicable_window": 2022, "replicable_hits": 294}


def expected_stats(vs):
    win = [v for v in vs if v["window"] == 1]
    rep = lambda v: v["target"] == "target" and v["content_origin"] == "ai_original"
    return {"uploads": len(vs), "eligible": sum(v["eligible"] == 1 for v in vs), "window": len(win),
            "hits": sum(v["hit"] == 1 for v in vs), "channels_with_window": len({v["channel_id"] for v in win}),
            "lanes": len({v["lane"] for v in vs}), "premiere_window": sum(v["premiere"] == 1 for v in win),
            "premiere_hits": sum(v["premiere"] == 1 and v["hit"] == 1 for v in win),
            "target_window": sum(v["target"] == "target" for v in win),
            "target_hits": sum(v["target"] == "target" and v["hit"] == 1 for v in win),
            "replicable_window": sum(rep(v) for v in win),
            "replicable_hits": sum(rep(v) and v["hit"] == 1 for v in win)}


def check_expected(vs):
    """Print the §3 expected values next to the table's; ValueError when any differs."""
    got = expected_stats(vs)
    bad = []
    for k, want in EXPECTED.items():
        print(f"  {k:22s} {got[k]:>7,} (expected {want:,}){'' if got[k] == want else '  <-- DIFFERS'}")
        if got[k] != want:
            bad.append(k)
    if bad:
        raise ValueError("§3 expected values differ: " + ", ".join(bad))


def print_sources(sources):
    for name, s in sources.items():
        print(f"  atoms_{name}.csv: {s['rows']:,} rows, mtime {s['mtime']}, orphans {s['orphans']}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Channel and lane portraits (contract §5)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="write portraits/*.json, portraits.csv (and portraits_lane.json with --lanes)")
    b.add_argument("--lanes", action="store_true", help="also write portraits_lane.json")
    b.add_argument("--uploads", default=UPLOADS,
                   help="uploads jsonl, read-only, only for channel handles")
    b.add_argument("--no-check", action="store_true", help="skip the §3 expected-values check (synthetic data only)")
    a = ap.parse_args(argv)
    videos, sources = load_table(DATA_DIR)
    print(f"DATA_DIR {DATA_DIR}")
    print_sources(sources)
    if not a.no_check:
        try:
            check_expected(videos)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 3
    ps, lane_dict = write_all(DATA_DIR, load_handles(a.uploads), lanes=a.lanes)
    print(f"wrote {len(ps)} channel portraits, portraits.csv" + (f", portraits_lane.json ({len(lane_dict)} lanes)"
                                                                 if a.lanes else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
