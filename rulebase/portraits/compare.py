#!/usr/bin/env python3
"""Comparisons on top of the portraits (brief S9): six modes, every rate printed with its n.

    python3 rulebase/portraits/compare.py --lane L --split hit|channel [--scope all|replicable]
    python3 rulebase/portraits/compare.py --keywords | --lanes a,b,c | --intersections | --facet-cross --lane L
"""
import math
from collections import defaultdict

import portrait
from portrait import DATA_DIR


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
