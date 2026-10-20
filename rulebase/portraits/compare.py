#!/usr/bin/env python3
"""Comparisons on top of the portraits (brief S9): six modes, every rate printed with its n.

    python3 rulebase/portraits/compare.py --lane L --split hit|channel [--scope all|replicable]
    python3 rulebase/portraits/compare.py --keywords | --lanes a,b,c | --intersections | --facet-cross --lane L
"""
import argparse
import csv
import io
import json
import math
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations, product

import portrait
from portrait import DATA_DIR, LEAF_KEYS, LEAF_SOURCE, leaves

# contract §6 season vocabulary (duplicated on purpose; only used to name the tags that have no video)
SEASONS = ("new_year new_years_eve mlk_day valentines presidents_day st_patricks easter mothers_day memorial_day "
           "fathers_day juneteenth july_4th summer back_to_school labor_day autumn halloween thanksgiving black_friday "
           "winter christmas_eve christmas hanukkah kwanzaa spring").split()


def known_limits(vs):
    """Contract §3 'Known limits' with every countable number computed from the table (the contract's own counts came
    from a cruder regex than S1's axis lists)."""
    el = [v for v in vs if v["eligible"] == 1]
    months = Counter(v["published"].strftime("%Y-%m") for v in vs if v["published"])
    recent = sum(c for m, c in months.items() if m >= "2026-07")
    season = Counter(t for v in el for t in set(v["season"]))
    lanes = defaultdict(set)
    for v in vs:
        lanes[v["lane"]].add(v["channel_id"])
    sizes = sorted(len(c) for c in lanes.values())
    big = max(lanes, key=lambda ln: (len(lanes[ln]), ln))
    chap = sum(v["has_chapters"] == 1 for v in el)
    bed = [v for v in el if v["lane"] == "bedroom_dark_rnb"]
    return (
        "survivor set (110 of 385 Sheet channels never fetched → no failing-channel control group); views are "
        "cumulative, not the owner's keyword-relative VPH; uploads by publish month: "
        + ", ".join(f"{m} {c}" for m, c in sorted(months.items()))
        + f" ({recent}/{len(vs)} uploads from 2026-07 on), so no prior-year or winter/spring curve; season tags found "
        "in titles of eligible videos: "
        + (", ".join(f"{t} {season[t]}" for t in sorted(season, key=lambda t: (-season[t], t))) or "none")
        + "; no eligible video tagged: " + ", ".join(t for t in SEASONS if not season[t])
        + " (rules on those are hypotheses with no corpus n); "
        f"channels per lane: smallest {sizes[0]}, median {sizes[len(sizes) // 2]}, largest {sizes[-1]} ({big}); "
        f"no lo-fi lane, no dance-R&B lane; tracklists (≥ 3 timestamp lines) on {chap}/{len(el)} eligible videos"
        f" ({len(bed) and sum(v['has_chapters'] == 1 for v in bed)}/{len(bed)} in bedroom_dark_rnb).")


def wilson(k, n, z=1.96):
    """Wilson 95 % interval of k/n. None when n == 0."""
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def rate_cell(k, n):
    """'12.5 % (3/24; 95 % CI 4.4–31.0)' — a rate never appears without its k/n."""
    if not n:
        return "— (0/0)"
    lo, hi = wilson(k, n)
    return f"{100 * k / n:.1f} % ({k}/{n}; 95 % CI {100 * lo:.1f}–{100 * hi:.1f})"


def nopremiere(vs):
    """(hits, window videos) without the premiere proxy (a live-metadata proxy, contract §3)."""
    w = [v for v in vs if v["window"] == 1 and v["premiere"] != 1]
    return sum(v["hit"] == 1 for v in w), len(w)


def no_premiere_cell(vs):
    return rate_cell(*nopremiere(vs))


NOPREM = "hit rate without premieres (premiere proxy)"


def pair_rule(vs):
    """§3 pair rule. vs = window videos (any scope). Hits in video_id order; the partner of a hit is the not-yet-used
    window non-hit of the SAME channel with the closest age_days, only if |Δage| <= 5 (tie: smaller video_id).
    -> [(hit, partner | None)]"""
    pool = defaultdict(list)
    for v in vs:
        if v["window"] == 1 and v["hit"] == 0:
            pool[v["channel_id"]].append(v)
    out = []
    for h in sorted((v for v in vs if v["window"] == 1 and v["hit"] == 1), key=lambda v: v["video_id"]):
        cands = [p for p in pool[h["channel_id"]] if abs(p["age_days"] - h["age_days"]) <= 5]
        best = min(cands, key=lambda p: (abs(p["age_days"] - h["age_days"]), p["video_id"]), default=None)
        if best:
            pool[h["channel_id"]].remove(best)
        out.append((h, best))
    return out


# ------------------------------------------------------------------------------------------- shared output parts
def replicable(v):
    return v["target"] == "target" and v["content_origin"] == "ai_original"


def make_ctx(videos, sources, scope="all"):
    """scope 'all' keeps every channel; 'replicable' keeps target + ai_original only (§3). `all` stays for the head."""
    vs = [v for v in videos if scope == "all" or replicable(v)]
    return {"all": videos, "vs": vs, "sources": sources, "scope": scope}


def channels_of(vs):
    by = defaultdict(list)
    for v in vs:
        by[v["channel_id"]].append(v)
    return by


def head(ctx, title, lane=None):
    """Title, scope, corpus counts, sources with row count + mtime, provisional legend, Known limits, then '---'.
    Replicable scope (default): all-channel numbers appear only on the line labelled 'Reference, not replicable'."""
    pool = [v for v in ctx["all"] if lane is None or v["lane"] == lane]
    chans = channels_of(pool)
    n_rep = sum(replicable(vs[0]) for vs in chans.values())
    win = lambda vs: [v for v in vs if v["window"] == 1]
    counts = lambda vs: (f"window videos {len(win(vs))}, hit rate {rate_cell(sum(v['hit'] == 1 for v in win(vs)), len(win(vs)))}; "
                         f"without premieres (premiere proxy) {no_premiere_cell(vs)}")
    where = f"Lane {lane}: {len(chans)} channels in lane, {n_rep} replicable" if lane \
        else f"Corpus: {len(chans)} channels, {n_rep} replicable"
    scoped = [v for v in pool if ctx["scope"] == "all" or replicable(v)]
    if ctx["scope"] == "replicable":
        lines = [f"Scope: replicable (target + ai_original only). {where}; in scope: {counts(scoped)}.",
                 f"Reference, not replicable (all channels): {counts(pool)}."]
    else:
        lines = [f"Scope: all (every channel) — REFERENCE, NOT REPLICABLE. {where}; {counts(pool)}."]
    lines = [f"# {title}", ""] + lines
    lines += ["As of 2026-10-15T13:30:00Z. hit = 1 if a window video (eligible, age 7–30 d) has ≥ 10,000 views; "
              "premiere = live-metadata proxy.", "", "Sources used:"]
    lines += [f"- atoms_{k}.csv: {s['rows']:,} rows, mtime {s['mtime']}" for k, s in ctx["sources"].items()]
    lines += ["", "† = leaf comes from a non-meta atom file: provisional until W2 re-runs. `—` = no source rows.",
              "", f"Known limits (counts computed from atoms_meta.csv): {known_limits(ctx['all'])}", "", "---", ""]
    return "\n".join(lines)


def fmt(val):
    """One leaf value as markdown cell text; '|' (title templates have it) is escaped so a table row stays intact."""
    if val is None:
        return "—"
    if isinstance(val, dict):
        text = ", ".join(f"{k if len(k) <= 48 else k[:47] + '…'} {v:.2f}" for k, v in val.items()) or "{}"
    elif isinstance(val, list):
        text = "[" + ", ".join(f"{x:.4g}" for x in val) + "]"
    elif isinstance(val, float):
        text = f"{val:.4g}"
    else:
        text = str(val)
    return text.replace("|", "\\|")


def cells_videos(videos):
    """leaf -> (value, 'n=N')"""
    return {k: (v, f"n={n}") for k, (v, n) in leaves(videos).items()}


def cells_lane(lane, block="facets"):
    """leaf -> (value, 'k ch / N v') from a portrait.build_lane object (block facets = eligible, facets_hit = hits)."""
    out = {}
    for key in LEAF_KEYS:
        b, k = key.split(".", 1)
        n = lane["n"][block][key]
        out[key] = (lane[block][b][k], f"{n['channels']} ch / {n['videos']} v")
    return out


# channel-level leaves: on a pooled set of videos they track group size / the biggest channel, not a property of the videos
CHANNEL_LEVEL = {"cadence.uploads_per_week", "sound.vocal_label", "visual.persona_label"}
CHANNEL_LEVEL_NOTE = ("Channel-level leaves (cadence.uploads_per_week, sound.vocal_label, visual.persona_label) are left "
                      "out of video-level tables: pooled over videos they only reflect group size. See the channel split.")


def facet_table(headers, cols, skip=()):
    """Markdown table: one row per leaf with data in at least one column; each cell value + its n."""
    lines = ["| facet | " + " | ".join(headers) + " |", "|---|" + "---|" * len(headers)]
    empty = []
    for key in LEAF_KEYS:
        if key in skip:
            continue
        if all(c[key][0] is None for c in cols):
            empty.append(key)
            continue
        mark = " †" if key in LEAF_SOURCE else ""
        label = "sound.bpm_range (sampled range, n clips)" if key == "sound.bpm_range" else key
        lines.append(f"| {label}{mark} | " + " | ".join(
            f"{fmt(c[key][0])} ({c[key][1]})" if c[key][0] is not None else "—" for c in cols) + " |")
    if empty:
        lines += ["", f"No data in any column ({len(empty)} leaves): " + ", ".join(empty)]
    return lines


def channel_table(chans):
    """Per-channel hit table: chans = {cid: [videos]}"""
    lines = [f"| channel | replicable | window videos | hits | hit rate | {NOPREM} |", "|---|---|---|---|---|---|"]
    for cid in sorted(chans):
        w = [v for v in chans[cid] if v["window"] == 1]
        h = sum(v["hit"] == 1 for v in w)
        lines.append(f"| {cid} | {'yes' if replicable(chans[cid][0]) else 'no'} | {len(w)} | {h} | {rate_cell(h, len(w))} | "
                     f"{no_premiere_cell(chans[cid])} |")
    return lines


# ------------------------------------------------------------------------------------- mode 1: --split hit
def render_split_hit(ctx, lane):
    """Hit vs non-hit window videos of the lane's channels that have at least one hit, facet by facet; then the
    same comparison on §3 age-matched pairs (same channel, |Δage| <= 5 d)."""
    vs = [v for v in ctx["vs"] if v["lane"] == lane]
    win = [v for v in vs if v["window"] == 1]
    out = [head(ctx, f"Lane {lane}: hit vs non-hit window videos", lane)]
    if not win:
        return out[0] + f"Lane `{lane}` has no window videos in this scope: no hit verdict, nothing to compare.\n"
    hits = [v for v in win if v["hit"] == 1]
    out.append(f"Lane hit rate in this scope: {rate_cell(len(hits), len(win))}; "
               f"without premieres (premiere proxy): {no_premiere_cell(win)}\n")
    out += channel_table(channels_of(vs)) + [""]
    if not hits:
        return "\n".join(out) + "\nNo hit video in this lane/scope: nothing to compare.\n"
    hit_ch = {v["channel_id"] for v in hits}
    non = [v for v in win if v["hit"] == 0 and v["channel_id"] in hit_ch]
    out += [f"## All window videos of the {len(hit_ch)} channel(s) that have a hit",
            f"Hit videos {len(hits)} vs non-hit videos {len(non)}. Video-level facets; not age-matched. "
            + CHANNEL_LEVEL_NOTE, ""]
    out += facet_table(["hit", "non-hit"], [cells_videos(hits), cells_videos(non)], CHANNEL_LEVEL) + [""]
    pairs = pair_rule(win)
    done = [(h, p) for h, p in pairs if p]
    out += [f"## Age-matched pairs (§3 pair rule: same channel, |Δage| ≤ 5 d, closest age)",
            f"Matched pairs: {len(done)} (unpaired hits: {len(pairs) - len(done)}). "
            f"Pair rule applied to all window hits of this scope."]
    if done:
        out += [""] + facet_table(["hit (paired)", "partner non-hit"],
                                  [cells_videos([h for h, _ in done]), cells_videos([p for _, p in done])], CHANNEL_LEVEL)
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------------- mode 2: --split channel
def render_split_channel(ctx, lane):
    """Channels with >= 5 window videos: top third vs bottom third by hit rate; channel-level facets (lane aggregation
    of the channels' eligible-video portraits)."""
    vs = [v for v in ctx["vs"] if v["lane"] == lane]
    chans = channels_of(vs)
    stats = {}
    for cid, cv in chans.items():
        w = [v for v in cv if v["window"] == 1]
        stats[cid] = (len(w), sum(v["hit"] == 1 for v in w))
    qual = sorted((c for c in stats if stats[c][0] >= 5), key=lambda c: (-stats[c][1] / stats[c][0], -stats[c][0], c))
    small = sorted(c for c in stats if stats[c][0] < 5)
    out = [head(ctx, f"Lane {lane}: top vs bottom channels by hit rate", lane)]
    if small:
        out.append("Too few window videos (< 5), left out: " + ", ".join(f"{c} ({stats[c][0]})" for c in small) + "\n")
    if len(qual) < 3:
        return "\n".join(out) + (f"Lane `{lane}` has fewer than 3 channels with ≥ 5 window videos "
                                  f"({len(qual)}): no thirds to compare.\n")
    k = max(1, len(qual) // 3)
    top, bottom = qual[:k], qual[::-1][:k]
    out += [f"| channel | window videos | hits | hit rate | {NOPREM} |", "|---|---|---|---|---|"]
    out += [f"| {c} | {stats[c][0]} | {stats[c][1]} | {rate_cell(stats[c][1], stats[c][0])} | {no_premiere_cell(chans[c])} |"
            for c in qual]
    pooled = lambda g: (f"{rate_cell(sum(stats[c][1] for c in g), sum(stats[c][0] for c in g))}; without premieres "
                        f"(premiere proxy): {no_premiere_cell([v for c in g for v in chans[c]])}")
    out += ["", f"Top third ({k} channels): {', '.join(top)} — pooled {pooled(top)}",
            f"Bottom third ({k} channels): {', '.join(bottom)} — pooled {pooled(bottom)}"]
    if stats[top[-1]][1] / stats[top[-1]][0] <= stats[bottom[-1]][1] / stats[bottom[-1]][0]:
        out.append("Note: the best bottom channel has the same hit rate as the worst top channel (ties are broken by "
                   "window size, then id).")
    out.append("")
    ports = lambda g: portrait.build_lane([portrait.build_channel(c, chans[c]) for c in g], only_replicable=False)
    out += facet_table([f"top third", "bottom third"], [cells_lane(ports(top)), cells_lane(ports(bottom))])
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------ mode 4: --lanes
def build_lane_of(vs, lane):
    """Lane portrait from scoped videos, or None when the lane has no video in scope."""
    chans = channels_of([v for v in vs if v["lane"] == lane])
    if not chans:
        return None
    return portrait.build_lane([portrait.build_channel(c, chans[c]) for c in sorted(chans)], only_replicable=False)


def render_lanes(ctx, lanes):
    """One column per lane, one row per facet: median over the lane's channels with (k channels / N videos)."""
    built = {ln: build_lane_of(ctx["vs"], ln) for ln in lanes}
    have = [ln for ln in lanes if built[ln]]
    out = [head(ctx, "Lanes side by side: " + ", ".join(lanes))]
    for ln in lanes:
        if not built[ln]:
            out.append(f"Lane `{ln}`: no channels in this scope — no column.\n")
    if not have:
        return "\n".join(out)
    out += [f"| lane | channels in scope | channels with a hit | window videos | hits | hit rate | {NOPREM} |",
            "|---|---|---|---|---|---|---|"]
    out += [f"| {ln} | {built[ln]['n_channels']} | {built[ln]['n_hit_channels']} | {built[ln]['n_window']} | "
            f"{built[ln]['hits']} | {rate_cell(built[ln]['hits'], built[ln]['n_window'])} | "
            f"{no_premiere_cell([v for v in ctx['vs'] if v['lane'] == ln])} |" for ln in have]
    out += ["", "Cells: value over the lane's channels (median / top-3 / mode) with (channels with a value / videos). "
            "Equal weight per channel.", "", "## Eligible videos"]
    out += facet_table(have, [cells_lane(built[ln]) for ln in have])
    out += ["", "## Hit videos only"]
    out += facet_table(have, [cells_lane(built[ln], "facets_hit") for ln in have])
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------- mode 6: --facet-cross
FLAGS = [  # (name, function video -> 1 / 0 / None); None = no value (source missing or hint empty)
    ("vocal_hint", lambda v: {"vocal": 1, "instrumental": 0}.get(v["vocal_hint"])),
    ("title_has_year", lambda v: v["title_has_year"]),
    ("has_chapters", lambda v: v["has_chapters"]),
    ("red_share>=0.30", lambda v: None if v.get("red_share") is None else int(v["red_share"] >= 0.30)),
    ("has_text", lambda v: v.get("has_text")),
    ("static_proxy", lambda v: v.get("static_proxy")),
    ("static", lambda v: v.get("static")),
    ("premiere", lambda v: v["premiere"]),
]


def cross_cell(group):
    n = len(group)
    if n < 20:
        return f"skipped (n={n})"
    h = sum(v["hit"] == 1 for v in group)
    return f"{rate_cell(h, n)}; hit channels {len({v['channel_id'] for v in group if v['hit'] == 1})}"


def render_facet_cross(ctx, lane):
    """2×2 hit tables for pairs of binary flags over the lane's window videos; cells under 20 videos are skipped."""
    win = [v for v in ctx["vs"] if v["lane"] == lane and v["window"] == 1]
    out = [head(ctx, f"Lane {lane}: binary flags × hit", lane)]
    if not win:
        return out[0] + f"Lane `{lane}` has no window videos in this scope.\n"
    val = {name: {v["video_id"]: f(v) for v in win} for name, f in FLAGS}
    live = [n for n, _ in FLAGS if any(x is not None for x in val[n].values())]
    dead = [n for n, _ in FLAGS if n not in live]
    out.append(f"Window videos {len(win)}, hits {sum(v['hit'] == 1 for v in win)}. Cells with fewer than 20 videos are "
               "skipped. Flags: premiere = live-metadata proxy; static_proxy = 3 auto-frames only.\n")
    if dead:
        out.append("Flags with no data in this lane/scope: " + ", ".join(dead) + "\n")
    out += ["## Single flags", "", "| flag | value | result |", "|---|---|---|"]
    for n in live:
        for x in (0, 1):
            out.append(f"| {n} | {x} | {cross_cell([v for v in win if val[n][v['video_id']] == x])} |")
    out += ["", "## Pairs (rows: first flag, columns: second flag)"]
    shown = 0
    for i, a in enumerate(live):
        for b in live[i + 1:]:
            cells = {(x, y): [v for v in win if val[a][v["video_id"]] == x and val[b][v["video_id"]] == y]
                     for x in (0, 1) for y in (0, 1)}
            if all(len(c) < 20 for c in cells.values()):
                continue
            shown += 1
            out += ["", f"### {a} × {b}", f"| {a} \\ {b} | {b}=0 | {b}=1 |", "|---|---|---|"]
            out += [f"| {a}={x} | {cross_cell(cells[(x, 0)])} | {cross_cell(cells[(x, 1)])} |" for x in (0, 1)]
    if not shown:
        out.append("\nNo pair has a cell with 20 or more videos.")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------- mode 5: --intersections
DIMS = ("lane", "season", "function", "mood")
CSV_COLS = ("combo lane n_videos hits hit_rate baseline best_single_rate lift_over_best_single hit_channels "
            "independent_units label hit_rate_ci_lo hit_rate_ci_hi").split()


def channel_units(videos):
    """channel_id -> unit id. Channels that share a reuse_group (same artwork bundle) are ONE independent unit."""
    parent = {v["channel_id"]: v["channel_id"] for v in videos}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    groups = defaultdict(set)
    for v in videos:
        if v.get("reuse_group"):
            groups[v["reuse_group"]].add(v["channel_id"])
    for chans in groups.values():
        first, *rest = sorted(chans)
        for c in rest:
            parent[find(c)] = find(first)
    return find


def intersections(vs, min_n=20, all_videos=None):
    """Pairs and triples of lane / season / function / mood tags over window videos with >= min_n videos.
    -> list of dicts (the intersections.csv columns + `_`-prefixed extras for the markdown)."""
    win = [v for v in vs if v["window"] == 1]
    find = channel_units(all_videos if all_videos is not None else vs)
    singles = defaultdict(lambda: [0, 0])  # (dim, tag) -> [n, hits]
    acc = defaultdict(lambda: [0, 0, set()])  # key -> [n, hits, hit channels]
    for v in win:
        hit = v["hit"] == 1
        opts = {"lane": [v["lane"]], "season": sorted(set(v["season"])), "function": sorted(set(v["function"])),
                "mood": sorted(set(v["mood"]))}
        for d in DIMS:
            for t in opts[d]:
                singles[(d, t)][0] += 1
                singles[(d, t)][1] += hit
        for r in (2, 3):
            for dims in combinations(DIMS, r):
                for tags in product(*(opts[d] for d in dims)):
                    a = acc[tuple(zip(dims, tags))]
                    a[0] += 1
                    a[1] += hit
                    if hit:
                        a[2].add(v["channel_id"])
    all_hits = sum(v["hit"] == 1 for v in win)
    rows = []
    for key, (n, hits, hch) in acc.items():
        if n < min_n:
            continue
        lane = dict(key).get("lane", "")
        if lane:
            base_n, base_k = singles[("lane", lane)]  # the lane's own window hit rate
        else:
            base_k, base_n = all_hits, len(win)       # overall rate of this scope
        best = max(key, key=lambda dt: (singles[dt][1] / singles[dt][0], dt))
        best_n, best_k = singles[best]
        rate, base, best_rate = hits / n, base_k / base_n, best_k / best_n
        lift = rate - best_rate
        units = len({find(c) for c in hch})
        label = [x for x, on in (("amplifies", lift > 1e-9 and n >= min_n and units >= 2),
                                 ("one_channel", units == 1), ("two_channel", units == 2)) if on]
        lo, hi = wilson(hits, n)
        rows.append({"combo": " × ".join(f"{d}={t}" for d, t in key), "lane": lane, "n_videos": n, "hits": hits,
                     "hit_rate": portrait.r4(rate), "baseline": portrait.r4(base),
                     "best_single_rate": portrait.r4(best_rate), "lift_over_best_single": portrait.r4(lift),
                     "hit_channels": len(hch), "independent_units": units, "label": ";".join(label),
                     "hit_rate_ci_lo": portrait.r4(lo), "hit_rate_ci_hi": portrait.r4(hi),
                     "_baseline_kn": (base_k, base_n), "_best": (f"{best[0]}={best[1]}", best_k, best_n),
                     "_raw_gap": rate - base})
    return sorted(rows, key=lambda r: r["combo"])


def top_ranked(rows, k=10):
    """Top k by (hit rate − baseline) among combos with >= 3 independent units."""
    ok = [r for r in rows if r["independent_units"] >= 3]
    return sorted(ok, key=lambda r: (-r["_raw_gap"], -r["n_videos"], r["combo"]))[:k]


def intersections_csv(rows):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLS)
    for r in rows:
        w.writerow([r[c] for c in CSV_COLS])
    return buf.getvalue()


def _rows_table(rows):
    out = ["| combo | hit rate | baseline | best single tag | lift (pp) | hit channels | units | label |",
           "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        bk, bn = r["_baseline_kn"]
        name, k, n = r["_best"]
        out.append(f"| {r['combo']} | {rate_cell(r['hits'], r['n_videos'])} | {rate_cell(bk, bn)} | "
                   f"{name}: {rate_cell(k, n)} | {100 * r['lift_over_best_single']:+.1f} | "
                   f"{r['hit_channels']} | {r['independent_units']} | {r['label'] or '—'} |")
    return out


def render_intersections(ctx, cap=30):
    rows = intersections(ctx["vs"], all_videos=ctx["all"])
    by = lambda lab: [r for r in rows if lab in r["label"].split(";")]
    amp = sorted(by("amplifies"), key=lambda r: (-r["lift_over_best_single"], -r["n_videos"], r["combo"]))
    out = [head(ctx, "Axis intersections: lane × season × function × mood"),
           "Combo = a pair or triple of tags from different dimensions; a video with several tags of one dimension counts "
           "in each. Only window videos; combos need ≥ 20 of them. Baseline = the lane's window hit rate when the combo "
           "has a lane, else the overall rate of this scope. Best single tag = highest window hit rate among the combo's "
           "tags taken alone. Lift = combo hit rate − best single rate (percentage points). Independent units = distinct "
           "hit channels, where channels that share a thumbnail reuse group count as one. Labels: `amplifies` (lift > 0, "
           "n ≥ 20, ≥ 2 units), `one_channel` (hits from one unit), `two_channel` (two units). Intervals are Wilson, 95 percent.", "",
           f"{len(rows)} combos: amplifies {len(amp)}, one_channel {len(by('one_channel'))}, "
           f"two_channel {len(by('two_channel'))}. Full list: intersections csv.", ""]
    if "thumb" not in ctx["sources"]:
        out.insert(2, "**Provisional:** atoms_thumb.csv is missing, so thumbnail reuse groups unknown: independent units "
                      "= hit channels (an artwork cluster counts as several units). W2 re-runs with the thumbnail atoms.\n")
    top = top_ranked(rows)
    out += ["## Top 10 by (hit rate − baseline), combos with ≥ 3 independent units"]
    out += _rows_table(top) if top else ["", "No combo has ≥ 3 independent units."]
    for lab, lst in (("amplifies", amp), ("one_channel", sorted(by("one_channel"), key=lambda r: (-r["n_videos"], r["combo"]))),
                     ("two_channel", sorted(by("two_channel"), key=lambda r: (-r["n_videos"], r["combo"])))):
        out += ["", f"## {lab}" + (f" (first {cap} of {len(lst)})" if len(lst) > cap else f" ({len(lst)})")]
        out += _rows_table(lst[:cap]) if lst else ["", "None."]
    if ctx["scope"] == "replicable" and top:
        allrows = {r["combo"]: r for r in intersections(ctx["all"], all_videos=ctx["all"])}
        out += ["", "## Reference, not replicable: the top-10 combos over all channels",
                "| combo | hit rate (all channels) | baseline (all channels) | hit channels | units |", "|---|---|---|---|---|"]
        for r in top:
            a = allrows[r["combo"]]
            bk, bn = a["_baseline_kn"]
            out.append(f"| {r['combo']} | {rate_cell(a['hits'], a['n_videos'])} | {rate_cell(bk, bn)} | "
                       f"{a['hit_channels']} | {a['independent_units']} |")
    return "\n".join(out) + "\n", rows


# ----------------------------------------------------------------------------------------- mode 3: --keywords
STOP = set("a an the and or of for to in on at by with from your you my me our this that is it its as be are was vs "
           "feat ft music playlist mix best songs song hour hours hrs hr vol volume official video audio full album "
           "hd".split())


def title_tokens(title):
    """Lowercase letter-only words (digits, punctuation and a short stop-list dropped; r&b -> rnb)."""
    t = title.lower().replace("&", "n").replace("'", "")
    return [w for w in re.findall(r"[^\W\d_]+", t) if len(w) > 1 and w not in STOP]


def channel_tokens(uploads_path, eligible_ids):
    """channel_id -> set of unigrams + bigrams that occur in >= 2 titles of the channel's eligible videos.
    Titles are read from the uploads jsonl (read-only); nothing of them is stored."""
    out = {}
    with open(uploads_path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            counts = Counter()
            for u in r["uploads"]:
                if u["id"] in eligible_ids:
                    w = title_tokens(u.get("title") or "")
                    counts.update(set(w) | {" ".join(pair) for pair in zip(w, w[1:])})
            out[r["channel_id"]] = {t for t, c in counts.items() if c >= 2}
    return out


def jaccard(a, b):
    return len(a & b) / len(a | b) if a | b else 0.0


def keyword_groups(tokens, thr=0.3):
    """Single-linkage groups of channels with Jaccard >= thr (members may be linked through a chain).
    -> lists of channel ids, each sorted; biggest group first."""
    parent = {c: c for c in tokens}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    ids = sorted(tokens)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if tokens[a] and tokens[b] and jaccard(tokens[a], tokens[b]) >= thr:
                parent[find(b)] = find(a)
    groups = defaultdict(list)
    for c in ids:
        groups[find(c)].append(c)
    return sorted(groups.values(), key=lambda g: (-len(g), g[0]))


def render_keywords(ctx, uploads_path, thr=0.3, max_groups=25, facet_min=3):
    vs = ctx["vs"]
    chans = channels_of(vs)
    tokens = channel_tokens(uploads_path, {v["video_id"] for v in vs if v["eligible"] == 1})
    tokens = {c: t for c, t in tokens.items() if c in chans}
    groups = keyword_groups(tokens, thr)
    multi = [g for g in groups if len(g) > 1]
    out = [head(ctx, "Keyword-similar channels across lanes"),
           f"Channels are grouped when the Jaccard overlap of their title vocabulary (lowercase unigrams + bigrams from "
           f"eligible-video titles, digits and a short stop-list removed, tokens seen in ≥ 2 titles) is ≥ {thr}. "
           "Single linkage: members can be linked through a chain. Titles come from the uploads file and are not stored. "
           f"{len(tokens)} channels with a vocabulary; {len(multi)} groups of 2 or more; "
           f"{len(groups) - len(multi)} channels without a neighbour.", ""]
    for gi, g in enumerate(multi[:max_groups], 1):
        stats = {}
        for c in g:
            w = [v for v in chans[c] if v["window"] == 1]
            stats[c] = (len(w), sum(v["hit"] == 1 for v in w))
        sims = [jaccard(tokens[a], tokens[b]) for i, a in enumerate(g) for b in g[i + 1:]]
        lanes = sorted({chans[c][0]["lane"] for c in g})
        out += [f"## Group {gi}: {len(g)} channels, {len(lanes)} lane(s): {', '.join(lanes)}",
                f"Pairwise Jaccard {min(sims):.2f}–{max(sims):.2f}."]
        cnt = Counter(t for c in g for t in tokens[c])
        shared = sorted((t for t in cnt if cnt[t] >= 2), key=lambda t: (-cnt[t], t))[:12]
        out.append("Shared tokens: " + (", ".join(f"{t} ({cnt[t]}/{len(g)})" for t in shared) or "none") + "\n")
        out += [f"| channel | lane | replicable | window videos | hits | hit rate | {NOPREM} |", "|---|---|---|---|---|---|---|"]
        out += [f"| {c} | {chans[c][0]['lane']} | {'yes' if replicable(chans[c][0]) else 'no'} | {stats[c][0]} | "
                f"{stats[c][1]} | {rate_cell(stats[c][1], stats[c][0])} | {no_premiere_cell(chans[c])} |" for c in g]
        qual = sorted((c for c in g if stats[c][0] >= 5), key=lambda c: (-stats[c][1] / stats[c][0], -stats[c][0], c))
        if len(qual) >= 2:
            k = max(1, len(qual) // 3)
            best, rest = qual[:k], qual[k:]
            out += ["", f"Best ({k} of {len(qual)} qualifying channels): {', '.join(best)}",
                    f"Rest ({len(rest)}): {', '.join(rest)}"]
            if len(qual) >= facet_min:
                ports = lambda cs: portrait.build_lane([portrait.build_channel(c, chans[c]) for c in cs], only_replicable=False)
                out += [""] + facet_table(["best", "rest"], [cells_lane(ports(best)), cells_lane(ports(rest))])
        else:
            out.append("\nFewer than 2 channels with ≥ 5 window videos: no best-vs-rest split.")
        out.append("")
    if len(multi) > max_groups:
        out.append(f"{len(multi) - max_groups} more groups not shown (smallest).")
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------------------ CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description="Portrait comparisons (contract §5); choose exactly one mode")
    ap.add_argument("--lane", help="lane id (decision_group) for --split and --facet-cross")
    ap.add_argument("--split", choices=["hit", "channel"], help="hit vs non-hit videos, or top vs bottom third of channels")
    ap.add_argument("--keywords", action="store_true", help="group channels across lanes by title-token overlap")
    ap.add_argument("--lanes", help="comma-separated lane ids, one column per lane")
    ap.add_argument("--name", help="file name part for --lanes (default: the lane ids joined by +)")
    ap.add_argument("--intersections", action="store_true", help="lane × season × function × mood pairs and triples")
    ap.add_argument("--facet-cross", action="store_true", help="2×2 hit tables of binary flags (needs --lane)")
    ap.add_argument("--scope", choices=["all", "replicable"], default="replicable",
                    help="replicable (default) = target + ai_original only; all = reference, file names get an -all suffix")
    ap.add_argument("--uploads", default=portrait.UPLOADS,
                    help="uploads jsonl, read-only, only for --keywords titles")
    ap.add_argument("--no-check", action="store_true", help="skip the §3 expected-values check (synthetic data only)")
    a = ap.parse_args(argv)
    if sum([bool(a.split), a.keywords, bool(a.lanes), a.intersections, a.facet_cross]) != 1:
        ap.error("choose exactly one of --split, --keywords, --lanes, --intersections, --facet-cross")
    if (a.split or a.facet_cross) and not a.lane:
        ap.error("--lane is required for --split and --facet-cross")
    videos, sources = portrait.load_table(DATA_DIR)
    print(f"DATA_DIR {DATA_DIR}")
    portrait.print_sources(sources)
    if not a.no_check:
        try:
            portrait.check_expected(videos)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 3
    ctx = make_ctx(videos, sources, a.scope)
    suf = "-all" if a.scope == "all" else ""
    out = DATA_DIR / "compare"
    files = {}
    if a.split == "hit":
        files[f"lane-{a.lane}-hit{suf}.md"] = render_split_hit(ctx, a.lane)
    elif a.split == "channel":
        files[f"lane-{a.lane}-channel{suf}.md"] = render_split_channel(ctx, a.lane)
    elif a.keywords:
        files[f"keywords{suf}.md"] = render_keywords(ctx, a.uploads)
    elif a.lanes:
        lanes = [x for x in a.lanes.split(",") if x]
        files[f"lanes-{a.name or '+'.join(lanes)}{suf}.md"] = render_lanes(ctx, lanes)
    elif a.intersections:
        text, rows = render_intersections(ctx)
        files[f"intersections{suf}.md"] = text
        files[f"intersections{suf}.csv"] = intersections_csv(rows)
    else:
        files[f"facet-cross-{a.lane}{suf}.md"] = render_facet_cross(ctx, a.lane)
    for name, text in files.items():
        portrait.atomic_write(out / name, text)
        print(f"wrote {out / name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
