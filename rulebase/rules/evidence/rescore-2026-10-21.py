# S5 rule base v1 re-score (2026-10-21): tests the seed cards' levers on the stored atoms (atoms_meta.csv). Stdlib, read-only.
# usage: RULEBASE_DATA=<data folder> python3 -I rulebase/rules/evidence/rescore-2026-10-21.py > rulebase/rules/evidence/rescore-2026-10-21.txt
# Population: REPLICABLE channels (target + ai_original), window videos (eligible, age 7-30 d), hit = views >= 10,000 (contract section 3).
# Output prints counts only: no channel ids, handles or title text. Channels are counted, never named.
#
# Status rules (printed with every verdict, applied by hand to the cards; a status moves ONLY on these):
#   SUPPORTED  : each group has >= 30 window videos from >= 5 channels, pooled gap >= +5 pp, the gap keeps its sign when any one
#                channel is left out (LOO), and in >= 70 % of the channels that have >= 3 videos on both sides the within-channel
#                gap is positive (at least 3 such channels).
#   REJECTED   : same sample sizes, pooled gap <= +1 pp, and within-channel gaps positive in <= 50 % of the channels with both sides.
#   otherwise  : stays hypothesis (the card says which condition failed).
# Observational data, survivor set, no thumbnail/audio atoms: even SUPPORTED stays confidence low unless N >= 30 inside one lane.
import csv
import math
import os
import re
import statistics
from collections import Counter, defaultdict

DATA = os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956/data")
rows = list(csv.DictReader(open(os.path.join(DATA, "atoms_meta.csv"), encoding="utf-8")))
rep = [r for r in rows if r["target"] == "target" and r["content_origin"] == "ai_original"]
W = [r for r in rep if r["window"] == "1"]
H = lambda r: r["hit"] == "1"
AGE = lambda r: float(r["age_days"])
BASE_K, BASE_N = sum(map(H, W)), len(W)
print(f"POPULATION replicable rows {len(rep)} | window {BASE_N} | hits {BASE_K} = {BASE_K / BASE_N * 100:.2f} % (expected 2022 / 294 = 14.54 %)")
assert (BASE_N, BASE_K) == (2022, 294)


def rate(rs):
    k = sum(map(H, rs))
    return k, len(rs)


def fmt(rs):
    k, n = rate(rs)
    return f"{k}/{n}" + (f" = {k / n * 100:.1f} %" if n else "")


def pp(a, b):
    ka, na = rate(a)
    kb, nb = rate(b)
    return (ka / na - kb / nb) * 100 if na and nb else float("nan")


def by(rs, key):
    d = defaultdict(list)
    for r in rs:
        d[key(r)].append(r)
    return d


def within(rs, pred, min_each=3):
    """per channel with >= min_each videos on both sides: gap sign. returns (channels, positive, negative, zero)"""
    pos = neg = zero = ch = 0
    for c, v in by(rs, lambda r: r["channel_id"]).items():
        a = [r for r in v if pred(r)]
        b = [r for r in v if not pred(r)]
        if len(a) >= min_each and len(b) >= min_each:
            ch += 1
            g = rate(a)[0] / len(a) - rate(b)[0] / len(b)
            pos += g > 0
            neg += g < 0
            zero += g == 0
    return ch, pos, neg, zero


def loo(rs, pred, sign=1):
    """smallest pooled gap (pp, in the claimed direction) over leave-one-channel-out, with the number of channels that hold tagged hits"""
    chans = {r["channel_id"] for r in rs}
    worst = float("inf")
    for c in chans:
        sub = [r for r in rs if r["channel_id"] != c]
        a = [r for r in sub if pred(r)]
        b = [r for r in sub if not pred(r)]
        if a and b:
            worst = min(worst, sign * pp(a, b))
    hit_ch = len({r["channel_id"] for r in rs if pred(r) and H(r)})
    return worst, hit_ch


def verdict(rs, pred, label, extra="", sign=1):
    """sign = +1 when the card claims the tagged videos hit MORE, -1 when it claims they hit LESS (gaps below are in the claimed direction)"""
    a = [r for r in rs if pred(r)]
    b = [r for r in rs if not pred(r)]
    ca = len({r["channel_id"] for r in a})
    cb = len({r["channel_id"] for r in b})
    raw_gap = pp(a, b)
    gap = sign * raw_gap
    ch, p, n_, z = within(rs, pred)
    if sign < 0:
        p, n_ = n_, p
    worst, hch = loo(rs, pred, sign)
    medage = lambda x: f"{statistics.median(map(AGE, x)):.1f}" if x else "-"
    big = len(a) >= 30 and len(b) >= 30 and ca >= 5 and cb >= 5
    sup = big and gap >= 5 and worst > 0 and ch >= 3 and p / ch >= 0.7
    rej = big and gap <= 1 and (ch == 0 or p / ch <= 0.5)
    v = "SUPPORTED" if sup else ("REJECTED" if rej else "hypothesis")
    why = []
    if not big:
        why.append(f"sample (tagged {len(a)} videos/{ca} ch, untagged {len(b)}/{cb} ch)")
    if worst <= 0:
        why.append(f"LOO min gap {worst:+.1f} pp")
    if ch < 3:
        why.append(f"only {ch} channels with both sides")
    print(f"{label} (claim: tagged hit {'more' if sign > 0 else 'less'}): tagged {fmt(a)} [{ca} ch] vs untagged {fmt(b)} [{cb} ch] | gap in the claimed direction {gap:+.1f} pp (raw {raw_gap:+.1f}) | median age {medage(a)} vs {medage(b)} d | "
          f"within-channel (>=3 each side, claimed direction): {ch} ch, +{p} -{n_} 0:{z} | LOO min gap {worst:+.1f} pp, hit channels in tagged {hch} | VERDICT {v}"
          + (f" ({'; '.join(why)})" if why and v == "hypothesis" else "") + (f" | {extra}" if extra else ""))
    return v


print("\n== A. LENGTH (R-length-0002, R-length-0003): duration bands, replicable window videos")
bands = [(20, 30), (30, 45), (45, 60), (60, 90), (90, 120), (120, 10**6)]
for lo, hi in bands:
    sel = [r for r in W if lo * 60 <= float(r["duration_s"]) < hi * 60]
    print(f"band {lo}-{hi if hi < 10**6 else 'inf'} min: {fmt(sel)} | channels {len({r['channel_id'] for r in sel})} | channels with a hit {len({r['channel_id'] for r in sel if H(r)})}")
verdict(W, lambda r: float(r["duration_s"]) < 30 * 60, "S-LEN-20-30 (course: 20-30 min best) 20-30 min vs longer")
verdict(W, lambda r: 60 * 60 <= float(r["duration_s"]) < 90 * 60, "S-LEN-60-90 60-90 min vs other bands")
verdict(W, lambda r: 30 * 60 <= float(r["duration_s"]) < 60 * 60, "S-LEN-30-60 30-60 min vs other bands", sign=-1)
verdict(W, lambda r: 90 * 60 <= float(r["duration_s"]) < 120 * 60, "S-LEN-90-120 90-120 min vs other bands")

print("\n== B. SEASON WORDS in the title (R-season-0001..0003)")
for tag in ("autumn", "summer", "christmas", "halloween", "winter", "spring"):
    verdict(W, lambda r, t=tag: t in (r["season"] or "").split(";"), f"S-SEASON-{tag}", sign=(-1 if tag == "christmas" else 1))
# christmas published before the demand window: videos with the christmas tag published up to 2026-10-15 (all of them are early)
print("wrapper vs seasonal channel (a channel is seasonal for a tag when >= 50 % of its stored rows carry the tag and it has >= 10 rows):")
allrows_by_ch = by(rep, lambda r: r["channel_id"])
for tag in ("summer", "autumn", "christmas"):
    seasonal = {c for c, v in allrows_by_ch.items() if len(v) >= 10 and sum(tag in (r["season"] or "").split(";") for r in v) / len(v) >= 0.5}
    tagged = [r for r in W if tag in (r["season"] or "").split(";")]
    sa = [r for r in tagged if r["channel_id"] in seasonal]
    wr = [r for r in tagged if r["channel_id"] not in seasonal]
    print(f"  {tag}: tagged window videos on regular channels (wrapper) {fmt(wr)} [{len({r['channel_id'] for r in wr})} ch] vs on seasonal channels {fmt(sa)} [{len({r['channel_id'] for r in sa})} ch]")

print("\n== B2. NATURE-SOUND WORD in the title, quiet_instrumental_reading only (candidate from the quiet-reading run)")
nature = re.compile(r"\b(bird|water|rain)\w*")
Q = [r for r in W if r["lane"] == "quiet_instrumental_reading"]
verdict(Q, lambda r: bool(nature.search(r["title_template"])), "S-TITLE-nature-word (bird*/water*/rain*) in quiet_instrumental_reading")

print("\n== C. TITLE CUES (R-title-0002 year, R-title-0003 hours)")
verdict(W, lambda r: r["title_has_year"] == "1", "S-TITLE-year")
hours = re.compile(r"#\s*-?\s*hours?\b|#\s*hrs?\b")
verdict(W, lambda r: bool(hours.search(r["title_template"])), "S-TITLE-hours-count", sign=-1)

print("\n== D. VOCAL (R-sound-0006): channel level, replicable channels with a window video")
chs = by(W, lambda r: r["channel_id"])
for lab in ("vocal", "instrumental", "mixed"):
    cs = [c for c, v in chs.items() if v[0]["vocal_label"] == lab]
    withhit = [c for c in cs if any(H(r) for r in chs[c])]
    vids = [r for c in cs for r in chs[c]]
    print(f"vocal_label {lab}: channels {len(cs)}, with a window hit {len(withhit)} ({len(withhit) / len(cs) * 100 if cs else 0:.1f} %) | window videos {fmt(vids)}")
lanes = by(W, lambda r: r["lane"])
both = 0
for lane, v in sorted(lanes.items()):
    labs = Counter()
    for c in {r["channel_id"] for r in v}:
        labs[[r for r in v if r["channel_id"] == c][0]["vocal_label"]] += 1
    if labs["vocal"] >= 2 and labs["instrumental"] >= 2:
        both += 1
        a = [r for r in v if r["vocal_label"] == "vocal"]
        b = [r for r in v if r["vocal_label"] == "instrumental"]
        print(f"  lane with >= 2 channels of each label: {lane}: vocal {fmt(a)} vs instrumental {fmt(b)}")
print(f"lanes with >= 2 channels of both labels: {both}")

print("\n== E. TRACKS / TRACKLIST (R-sound-0007, description card)")
tc = [r for r in W if r["track_count"] != ""]
print(f"window videos with a track_count: {len(tc)} of {len(W)}")
verdict(tc, lambda r: int(float(r["track_count"])) <= 15, "S-TRACKS-<=15 tracks vs more")
verdict(W, lambda r: r["has_chapters"] == "1", "S-TRACKLIST-in-description")
print("tracklist by lane (>= 8 videos on the tracklist side):")
for lane, v in sorted(lanes.items()):
    a = [r for r in v if r["has_chapters"] == "1"]
    b = [r for r in v if r["has_chapters"] != "1"]
    if len(a) >= 8 and len(b) >= 8:
        ch, p, n_, z = within(v, lambda r: r["has_chapters"] == "1")
        print(f"  {lane}: tracklist {fmt(a)} vs none {fmt(b)} | within-channel {ch} ch +{p} -{n_}")

print("\n== F. PREMIERE PROXY (live metadata) pooled and inside channels (R-cadence-0002)")
verdict(W, lambda r: r["premiere"] == "1", "S-PREMIERE all replicable lanes")
for lane, v in sorted(lanes.items()):
    a = [r for r in v if r["premiere"] == "1"]
    if len(a) >= 20:
        b = [r for r in v if r["premiere"] != "1"]
        ch, p, n_, z = within(v, lambda r: r["premiere"] == "1", min_each=3)
        print(f"  {lane}: premiere-proxy {fmt(a)} [{len({r['channel_id'] for r in a})} ch] vs other {fmt(b)} | within-channel {ch} ch +{p} -{n_}")
others = [r for r in W if r["lane"] != "night_cozy_instrumental_jazz"]
a = [r for r in others if r["premiere"] == "1"]
b = [r for r in others if r["premiere"] != "1"]
print(f"outside night_cozy_instrumental_jazz: premiere-proxy {fmt(a)} vs other {fmt(b)}")
print(f"premiere share of channels: channels with any premiere-proxy window video {len({r['channel_id'] for r in W if r['premiere'] == '1'})} of {len(chs)}")

print("\n== G. PERSONA LABEL (channel-level label)")
pc = [c for c, v in chs.items() if v[0]["persona_label"] == "1"]
pv = [r for c in pc for r in chs[c]]
npv = [r for r in W if r["channel_id"] not in set(pc)]
print(f"persona_label 1: channels {len(pc)}, window {fmt(pv)}, channels with a hit {len([c for c in pc if any(H(r) for r in chs[c])])} | persona 0: channels {len(chs) - len(pc)}, window {fmt(npv)}")
for lane, v in sorted(lanes.items()):
    a = [r for r in v if r["persona_label"] == "1"]
    b = [r for r in v if r["persona_label"] != "1"]
    if a and b and len({r["channel_id"] for r in a}) >= 1 and len({r["channel_id"] for r in b}) >= 2:
        print(f"  {lane}: persona {fmt(a)} [{len({r['channel_id'] for r in a})} ch] vs none {fmt(b)} [{len({r['channel_id'] for r in b})} ch]")

print("\n== H. FUNCTION / MOOD WORDS per lane: pooled gap vs leave-one-channel-out (Combine lens, all replicable lanes)")
cand = surv = cells = 0
fail_examples = []
for lane, v in sorted(lanes.items()):
    if len({r["channel_id"] for r in v}) < 3 or rate(v)[0] < 10:
        continue
    tags = Counter(t for r in v for t in ((r["function"] or "") + ";" + (r["mood"] or "")).split(";") if t)
    for t, cnt in sorted(tags.items()):
        pred = lambda r, t=t: t in ((r["function"] or "") + ";" + (r["mood"] or "")).split(";")
        a = [r for r in v if pred(r)]
        b = [r for r in v if not pred(r)]
        if len(a) < 10 or len(b) < 10:
            continue
        cells += 1
        g = pp(a, b)
        if g >= 5:
            cand += 1
            worst, hch = loo(v, pred)
            ok = worst > 0 and hch >= 3
            surv += ok
            fail_examples.append((lane, t, len(a), rate(a)[0], g, worst, hch, ok))
print(f"lane x word cells with >= 10 videos on both sides: {cells}; pooled gap >= +5 pp: {cand}; of those keeping a positive gap when any one channel is left out AND >= 3 channels holding tagged hits: {surv}")
for lane, t, na, ka, g, worst, hch, ok in fail_examples:
    print(f"  {lane} x {t}: tagged {ka}/{na}, pooled gap {g:+.1f} pp, LOO min {worst:+.1f} pp, hit channels {hch} -> {'survives' if ok else 'channel mix'}")

print("\n== I. CONCENTRATION: share of a lane's window hits that come from its two channels with most hits (replicable lanes with >= 3 channels and >= 5 window hits)")
tot_h = tot_top = n_l = n_top70 = n_below = 0
for lane, v in sorted(lanes.items()):
    cs = by(v, lambda r: r["channel_id"])
    kh = rate(v)[0]
    if len(cs) < 3 or kh < 5:
        continue
    order = sorted(cs.values(), key=lambda x: (-rate(x)[0], -len(x)))
    top = order[0] + order[1]
    rest = [r for r in v if r not in top]
    kt = rate(top)[0]
    n_l += 1
    tot_h += kh
    tot_top += kt
    n_top70 += kt / kh >= 0.7
    kr, nr = rate(rest)
    n_below += (kr / nr <= BASE_K / BASE_N) if nr else 0
    print(f"  {lane}: {len(cs)} ch, lane {kh}/{len(v)}; top-2 channels carry {kt}/{kh}; lane without them {kr}/{nr}" + (f" = {kr / nr * 100:.1f} %" if nr else ""))
print(f"lanes {n_l}; top-2 carry {tot_top} of {tot_h} hits; lanes where the top 2 carry >= 70 %: {n_top70}; lanes whose rate without the top 2 is at or below the baseline 14.54 %: {n_below}")

print("\n== J. CADENCE (stored rows per week) and HABIT (replicable channels with >= 10 stored rows and a 14+ day span)")
rates = []
for c, v in allrows_by_ch.items():
    if len(v) < 10:
        continue
    dates = sorted(r["published"][:10] for r in v)
    from datetime import date
    span = (date.fromisoformat(dates[-1]) - date.fromisoformat(dates[0])).days
    if span < 14:
        continue
    wv = [r for r in v if r["window"] == "1"]
    hrs = Counter(r["published"][11:13] for r in v)
    wk = Counter(date.fromisoformat(r["published"][:10]).weekday() for r in v)
    rates.append(dict(c=c, per_week=len(v) / span * 7, nw=len(wv), hr=rate(wv)[0] / len(wv) if wv else None,
                      modal_hour=hrs.most_common(1)[0][1] / len(v), modal_wd=wk.most_common(1)[0][1] / len(v)))
print(f"channels {len(rates)} (ASSUMPTION: stored rows are all of a channel's uploads)")
elig = [x for x in rates if x["nw"] >= 5]


def rank(vs):
    order = sorted(range(len(vs)), key=lambda i: vs[i])
    rk = [0.0] * len(vs)
    for pos_, i in enumerate(order):
        rk[i] = pos_
    return rk


if len(elig) >= 10:
    a, b = rank([x["per_week"] for x in elig]), rank([x["hr"] for x in elig])
    n = len(elig)
    ma, mb = sum(a) / n, sum(b) / n
    rho = sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    print(f"channels with >= 5 window videos {n}: Spearman rho(uploads per week, window hit rate) = {rho:+.2f} (rank ties broken by order)")
    hi = [x["per_week"] for x in elig if x["hr"] >= 0.3]
    lo = [x["per_week"] for x in elig if x["hr"] < 0.1]
    print(f"median uploads per week: channels with window hit rate >= 30 % {statistics.median(hi):.1f} (n {len(hi)}) vs < 10 % {statistics.median(lo):.1f} (n {len(lo)}); channels at or under 3 a week among the >= 30 % channels: {sum(x <= 3 for x in hi)}")
print(f"median share of a channel's rows at its modal UTC hour {statistics.median(x['modal_hour'] for x in rates):.2f}; at its modal weekday {statistics.median(x['modal_wd'] for x in rates):.2f}")
modal_hr = {}
for c, v in allrows_by_ch.items():
    if len(v) >= 10:
        modal_hr[c] = Counter(r["published"][11:13] for r in v).most_common(1)[0][0]
mh = [r for r in W if r["channel_id"] in modal_hr]
verdict(mh, lambda r: r["published"][11:13] == modal_hr[r["channel_id"]], "S-HOUR video at its channel's modal UTC hour vs another hour")
