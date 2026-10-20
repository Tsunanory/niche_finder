# S5 recount (2026-10-20): lane hit rates per 02-contracts.md section 3, by channel_id through classification-272.csv.
# Reads inputs only (never runs a project script). Channels are printed without handles/titles: letters A.. = REPLICABLE channels of the lane
# (target + ai_original) ordered by hits; N1.. = non-replicable channels of the lane (shown for completeness, never counted in REPLICABLE rows).
# usage: python3 -I rulebase/rules/evidence/recount-2026-10-20.py > rulebase/rules/evidence/recount-2026-10-20.txt
import collections
import csv
import json
import re
from datetime import datetime, timezone

ROOT = "/Users/tsunanory/Desktop/niche_finder/"
AS_OF = datetime(2026, 10, 15, 13, 30, tzinfo=timezone.utc)
cls = {r["channel_id"]: r for r in csv.DictReader(open(ROOT + "docs/niche-analysis-2026-10-16/data/classification-272.csv", encoding="utf-8"))}
SEAS = re.compile(r"\b(new year|christmas|xmas|valentine|easter|summer|autumn|fall|halloween|thanksgiving|winter|spring|holiday|december|january|february|snow)", re.I)
rows, up, elig, win, hits = [], 0, 0, 0, 0
for line in open(ROOT + "analysis_inputs/uploads-2026-10-15.jsonl", encoding="utf-8"):
    d = json.loads(line)
    cid = d["channel_id"]
    if cid not in cls:
        continue
    for v in d["uploads"]:
        up += 1
        age = (AS_OF - datetime.fromisoformat(v["published"].replace("Z", "+00:00"))).total_seconds() / 86400
        e = str(v.get("category")) == "10" and (v.get("duration") or 0) >= 1200
        w = e and 7 <= age <= 30
        h = w and (v.get("views") or 0) >= 10000
        elig += e
        win += w
        hits += h
        rows.append(dict(c=cid, lane=cls[cid]["decision_group"], rep=cls[cid]["target_status"] == "target" and cls[cid]["content_origin_label"] == "ai_original",
                         w=w, h=h, prem=v.get("live") is not None, seas=bool(SEAS.search(v["title"]))))
rep_w = sum(r["w"] for r in rows if r["rep"])
rep_h = sum(r["h"] for r in rows if r["rep"])
print(f"TOTALS uploads {up} eligible {elig} window {win} hits {hits} (expected 12026 10924 4066 633)")
print(f"REPLICABLE window {rep_w} hits {rep_h} (expected 2022 294)")
print(f"BASELINES replicable {rep_h}/{rep_w} = {rep_h / rep_w * 100:.2f} % | all channels {hits}/{win} = {hits / win * 100:.2f} % (reference, not replicable)")


def lane_block(lane, top_n=0):
    rs = [r for r in rows if r["lane"] == lane and r["w"]]
    rr = [r for r in rs if r["rep"]]
    for tag, grp in (("ALL channels", rs), ("REPLICABLE", rr)):
        prem = [r for r in grp if r["prem"]]
        print(f"LANE {lane} {tag}: window {len(grp)} hits {sum(r['h'] for r in grp)}; premiere-proxy videos {len(prem)} of {len(grp)}, "
              f"hits among premiere-proxy {sum(r['h'] for r in prem)}/{len(prem)}, among others {sum(r['h'] for r in grp if not r['prem'])}/{len(grp) - len(prem)}; "
              f"season-word titles {sum(r['seas'] for r in grp)} of {len(grp)}")
    by = collections.defaultdict(lambda: [0, 0, 0, False])
    for r in rs:
        b = by[r["c"]]
        b[0] += 1
        b[1] += r["h"]
        b[2] += r["prem"]
        b[3] = r["rep"]
    order = sorted(by.items(), key=lambda x: (not x[1][3], -x[1][1], -x[1][0]))
    names, a, nr = {}, 0, 0
    for c, v in order:
        if v[3]:
            names[c] = chr(65 + a)
            a += 1
        else:
            nr += 1
            names[c] = f"N{nr}"
    for c, (n, h, p, rp) in order:
        print(f"  CHANNEL {names[c]}: hits {h} of window {n}; premiere-proxy {p}; replicable {'yes' if rp else 'no'}")
    if top_n:
        n_top = sum(v[0] for _, v in order[:top_n])
        h_top = sum(v[1] for _, v in order[:top_n])
        n_rest, h_rest = len(rs) - n_top, sum(r["h"] for r in rs) - h_top
        print(f"  WITHOUT top {top_n} channels by hits: hits {h_rest} of window {n_rest} = {h_rest / n_rest * 100:.2f} %; top {top_n} carry {h_top} of {sum(r['h'] for r in rs)} hits")


lane_block("bedroom_dark_rnb")
lane_block("quiet_instrumental_reading", top_n=2)
lane_block("night_cozy_instrumental_jazz")
