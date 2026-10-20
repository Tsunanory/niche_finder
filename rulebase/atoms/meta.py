"""S1: metadata atoms for every stored upload -> DATA_DIR/atoms_meta.csv (contract 02-contracts.md section 4.1).

python3 rulebase/atoms/meta.py build   # reads the 2026-10-15 uploads, prints the section-3 expected values first, exits 1 on any DIFF
python3 rulebase/atoms/meta.py stats   # per-lane counts, top axis tags, chapter share (numbers for the report) from the written CSV

Stored data only, zero network. No raw title is written: only derived columns (title_template is derived text, DATA_DIR only).
Axis tags (season / function / mood) come from rulebase/atoms/axes.json and are matched in the TITLE only.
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

DATA_DIR = Path(os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956/data"))
ROOT = Path("/Users/tsunanory/Desktop/niche_finder")
UPLOADS = ROOT / "analysis_inputs/uploads-2026-10-15.jsonl"
CLASSIFICATION = ROOT / "docs/niche-analysis-2026-10-16/data/classification-272.csv"
LABELS = ROOT / "analysis_inputs/labels-2026-10-15.json"

AS_OF = datetime(2026, 10, 15, 13, 30, tzinfo=timezone.utc)
LONG, HIT = 1200, 10_000
COLUMNS = ("video_id channel_id lane canonical_niche target content_origin vocal_label persona_label published age_days "
           "duration_s views likes comments vpd eligible window hit premiere title_len title_has_year title_template "
           "season function mood vocal_hint has_chapters track_count tracks_source desc_len tags_count thumb_url").split()

# Contract section 3, "Expected values" (lead and two reviewers reproduced them 2026-10-20).
EXPECTED = {"uploads": 12026, "eligible": 10924, "window": 4066, "hits": 633, "channels_with_window": 263, "lanes": 61,
            "premiere_window": 435, "premiere_hits": 82, "target_hits": 525, "target_window": 3636,
            "replicable_hits": 294, "replicable_window": 2022, "allcat_hits": 648, "allcat_window": 4103}

# --- axes (titles only) ------------------------------------------------------------------------------------------


def norm(title):
    """Lowercase, curly quotes -> ', hyphens/dashes/underscores -> space, whitespace collapsed."""
    t = (title or "").lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", re.sub(r"[-–—_]", " ", t)).strip()


def compile_axes(axes):
    """[(axis, tag, regex)]: whole words/phrases, longest alternative first."""
    out = []
    for axis, tags in axes.items():
        for tag, words in tags.items():
            alt = "|".join(r"\s+".join(map(re.escape, w.split())) for w in sorted(words, key=len, reverse=True))
            out.append((axis, tag, re.compile(rf"(?<!\w)(?:{alt})(?!\w)")))
    return out


AXES = json.loads((Path(__file__).resolve().parent / "axes.json").read_text(encoding="utf-8"))
AXIS_RX = compile_axes(AXES)


def axis_tags(title):
    """{axis: [tags in axes.json order]}. A match strictly inside a longer match of a DIFFERENT tag is dropped
    ("fall asleep" is sleep not autumn, "christmas eve" is christmas_eve only, "date night" is not late_night)."""
    t = norm(title)
    hits = [(m.start(), m.end(), g) for _, g, r in AXIS_RX for m in r.finditer(t)]
    keep = {g for s, e, g in hits if not any(g2 != g and s2 <= s and e <= e2 and e2 - s2 > e - s for s2, e2, g2 in hits)}
    return {a: [g for g in tags if g in keep] for a, tags in AXES.items()}


# --- row atoms ----------------------------------------------------------------------------------------------------


def age_days(published):
    return (AS_OF - datetime.fromisoformat(published.replace("Z", "+00:00"))).total_seconds() / 86400


def flags(u):
    """Contract section 3: eligible / window / hit / vpd / premiere (premiere is a live-metadata PROXY)."""
    age = age_days(u["published"])
    dur, views = u.get("duration"), u.get("views")
    long_ = (dur or 0) >= LONG
    eligible = long_ and str(u.get("category")) == "10"
    window = eligible and 7 <= age <= 30
    any_win = long_ and 7 <= age <= 30   # private: "all categories" check of section 3, not a CSV column
    return {"age_days": round(age, 4), "eligible": int(eligible), "window": int(window),
            "hit": int(views >= HIT) if window and views is not None else "",
            "vpd": round(views / age, 3) if age >= 1 and views is not None else "",
            "premiere": int(u.get("live") is not None),
            "_any_win": int(any_win), "_any_hit": int(any_win and views is not None and views >= HIT)}


# Timestamp line at line start: m:ss / mm:ss / h:mm:ss, seconds 00-59, not "12:34 PM". Precedent: analysis_inputs/niches.py:27 (STAMP).
# ponytail: bullets/emoji before the stamp are missed, so has_chapters is a floor.
STAMP = re.compile(r"^[ \t]*[(\[]?(\d{1,2}):([0-5]\d)(?::([0-5]\d))?(?![\d:])(?![ \t]*[ap]m\b)", re.I | re.M)


def chapters(description):
    """(has_chapters, track_count): >= 3 timestamp lines and the first is 0:00."""
    secs = [int(a) * 3600 + int(b) * 60 + int(c) if c else int(a) * 60 + int(b) for a, b, c in STAMP.findall(description or "")]
    return (1, len(secs)) if len(secs) >= 3 and secs[0] == 0 else (0, "")


def title_template(title):
    return re.sub(r"\s+", " ", re.sub(r"\d+", "#", (title or "").lower())).strip()


def title_has_year(title):
    return int(bool(re.search(r"\b(?:19|20)\d\d\b", title or "")))


# vocal_hint words. Precedent for the wording: topic-music.md vocals field (none/hum/choir/...), reduced to a title hint.
INSTRUMENTAL = re.compile(r"\binstrumentals?\b|\bno (?:vocals?|lyrics|singing|words)\b|\bwithout (?:vocals?|lyrics|words)\b|"
                          r"\bvocal[- ]free\b|\b(?:piano|guitar|sax(?:ophone)?|violin|cello|strings) only\b", re.I)
VOCAL = re.compile(r"\blyrics?\b|\bfeat\b|\bft\b|\bfeaturing\b|\bvocals?\b|\bsung\b|\bsinging\b", re.I)


def vocal_hint(title):
    """'instrumental' if an instrumental phrase and no vocal word remains, 'vocal' if only vocal words, else ''."""
    t = title or ""
    rest = INSTRUMENTAL.sub(" ", t)
    has_i, has_v = rest != t, bool(VOCAL.search(rest))
    return "instrumental" if has_i and not has_v else "vocal" if has_v and not has_i else ""


def row_for(u, cid, c, lab):
    title, desc = u.get("title") or "", u.get("description") or ""
    has, n = chapters(desc)
    t = axis_tags(title)
    f = flags(u)
    num = lambda k: "" if u.get(k) is None else u[k]   # null stays "" (never 0)
    return {"video_id": u["id"], "channel_id": cid, "lane": c["decision_group"], "canonical_niche": c["canonical_niche"],
            "target": c["target_status"], "content_origin": c["content_origin_label"], "vocal_label": lab.get("vocal", ""),
            "persona_label": int(bool(lab["persona"])) if "persona" in lab else "", "published": u["published"],
            "duration_s": num("duration"), "views": num("views"), "likes": num("likes"), "comments": num("comments"),
            "title_len": len(title), "title_has_year": title_has_year(title), "title_template": title_template(title),
            "season": ";".join(t["season"]), "function": ";".join(t["function"]), "mood": ";".join(t["mood"]),
            "vocal_hint": vocal_hint(title), "has_chapters": has, "track_count": n, "tracks_source": "desc" if has else "",
            "desc_len": len(desc), "tags_count": len(u.get("tags") or []), "thumb_url": u.get("thumb") or "", **f}


def load_rows(uploads, classification, labels):
    """All uploads of the channels in the classification CSV (the 272); other channels in the jsonl are dropped."""
    with open(classification, newline="", encoding="utf-8") as f:
        cls = {r["channel_id"]: r for r in csv.DictReader(f)}
    lab = json.loads(Path(labels).read_text(encoding="utf-8"))["channels"]   # only vocal + persona are read
    rows = []
    with open(uploads, encoding="utf-8") as f:
        for line in f:
            ch = json.loads(line)
            if ch["channel_id"] in cls:
                rows += [row_for(u, ch["channel_id"], cls[ch["channel_id"]], lab.get(ch["channel_id"]) or {}) for u in ch["uploads"]]
    return rows


def measured(rows):
    """The section-3 numbers, from the rows (same keys as EXPECTED)."""
    win = [r for r in rows if r["window"] == 1]
    hits = lambda rs: sum(r["hit"] == 1 for r in rs)
    tgt = [r for r in win if r["target"] == "target"]
    rep = [r for r in tgt if r["content_origin"] == "ai_original"]
    prem = [r for r in win if r["premiere"] == 1]
    return {"uploads": len(rows), "eligible": sum(r["eligible"] for r in rows), "window": len(win), "hits": hits(win),
            "channels_with_window": len({r["channel_id"] for r in win}), "lanes": len({r["lane"] for r in rows}),
            "premiere_window": len(prem), "premiere_hits": hits(prem), "target_hits": hits(tgt), "target_window": len(tgt),
            "replicable_hits": hits(rep), "replicable_window": len(rep),
            "allcat_hits": sum(r["_any_hit"] for r in rows), "allcat_window": sum(r["_any_win"] for r in rows)}


def write_csv(rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, path)


def stats(path):
    """Counts for the report, from the written CSV only."""
    lanes = defaultdict(lambda: {"videos": 0, "eligible": 0, "window": 0, "hits": 0, "chapters": 0})
    tags, any_, wn = Counter(), Counter(), 0
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            L = lanes[r["lane"]]
            L["videos"] += 1
            if r["eligible"] == "1":
                L["eligible"] += 1
                L["chapters"] += r["has_chapters"] == "1"
            if r["window"] == "1":
                L["window"] += 1
                L["hits"] += r["hit"] == "1"
                wn += 1
                for ax in AXES:
                    ts = [x for x in r[ax].split(";") if x]
                    any_[ax] += bool(ts)
                    tags.update(ts)
    return {"lanes": dict(lanes), "window_n": wn, "tags": sorted(tags.items(), key=lambda kv: (-kv[1], kv[0])),
            "axis_any": {ax: any_[ax] for ax in AXES}}


def print_stats(s):
    print("| lane | videos | eligible | window | hits | eligible with chapters |\n|---|---|---|---|---|---|")
    for lane, L in sorted(s["lanes"].items(), key=lambda kv: -kv[1]["window"]):
        ch = f'{L["chapters"]}/{L["eligible"]} ({L["chapters"] / L["eligible"]:.1%})' if L["eligible"] else "0/0"
        print(f'| {lane} | {L["videos"]} | {L["eligible"]} | {L["window"]} | {L["hits"]} | {ch} |')
    n, axis_of = s["window_n"], {t: a for a, ts in AXES.items() for t in ts}
    print(f'\nWindow videos: {n}. Share with at least one tag: ' + ", ".join(f"{a} {k}/{n} ({k / n:.1%})" for a, k in s["axis_any"].items()))
    print("\n| tag | axis | n (window videos) | share |\n|---|---|---|---|")
    for t, k in s["tags"][:15]:
        print(f"| {t} | {axis_of[t]} | {k} | {k / n:.1%} |")


def main(argv=None):
    p = argparse.ArgumentParser(description="S1 metadata atoms (stored data only, no network)")
    sub = p.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="write atoms_meta.csv after the section-3 check")
    b.add_argument("--uploads", default=str(UPLOADS))
    b.add_argument("--classification", default=str(CLASSIFICATION))
    b.add_argument("--labels", default=str(LABELS))
    b.add_argument("--out", default=str(DATA_DIR / "atoms_meta.csv"))
    s = sub.add_parser("stats", help="report tables from atoms_meta.csv")
    s.add_argument("--csv", default=str(DATA_DIR / "atoms_meta.csv"))
    a = p.parse_args(argv)
    if a.cmd == "stats":
        print_stats(stats(a.csv))
        return 0
    rows = load_rows(a.uploads, a.classification, a.labels)
    got = measured(rows)
    print("Expected values (02-contracts.md section 3) vs measured:")
    for k, want in EXPECTED.items():
        print(f"  {k:22} expected {want:>7,}  got {got[k]:>7,}  {'ok' if got[k] == want else 'DIFF'}")
    if got != EXPECTED:
        print("DIFF: nothing written.")
        return 1
    write_csv(rows, a.out)
    print(f"wrote {len(rows):,} rows x {len(COLUMNS)} columns -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
