#!/usr/bin/env python3
"""Formula pack (02-contracts.md §8) and build-sheet checker (§9). Stdlib only.

  pack.py --lane L [--channel CID] [--season T] [--function T] [--mood T] [--rules DIR]   JSON on stdout
  pack.py --check SHEET.md PACK.json                                                      exit 0 = sheet ok

Exit codes: 0 ok · 1 broken rule card / failed check · 2 unknown lane, channel or argument.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

# Duplicated on purpose (02-contracts.md §1): no shared module.
DATA_DIR = Path(os.environ.get("RULEBASE_DATA", "/Users/tsunanory/Library/Application Support/Claude/side-session-notes/local_45b0899d-795b-48fd-99f0-72aedb2a3956/data"))
RULES_DIR = Path(__file__).resolve().parent.parent / "rules"

FACETS = ("sound", "visual", "edit", "thumbnail", "title", "description", "length", "cadence",
          "season", "function", "positioning", "channel")  # §7
# §6 axis vocabulary (extend only via the lead).
SEASON = ("new_year", "new_years_eve", "mlk_day", "valentines", "presidents_day", "st_patricks", "easter", "mothers_day",
          "memorial_day", "fathers_day", "juneteenth", "july_4th", "summer", "back_to_school", "labor_day", "autumn",
          "halloween", "thanksgiving", "black_friday", "winter", "christmas_eve", "christmas", "hanukkah", "kwanzaa", "spring")
FUNCTION = ("sleep", "study", "reading", "work_focus", "driving", "relax", "morning_coffee", "late_night", "rain_cozy",
            "cooking", "workout", "meditation_yoga", "date_night", "party", "gaming", "cleaning", "spa_massage", "baby_sleep")
MOOD = ("calm", "sad", "romantic", "sensual", "dark", "dreamy", "happy", "uplifting", "nostalgic", "energetic",
        "playful_slow", "mysterious", "epic")
STATUS_RANK = {"owner_rule": 0, "supported": 1, "hypothesis": 2, "rejected": 3}
CONF_RANK = {"high": 0, "medium": 1, "low": 2}
OPPOSITE = {"increase": "decrease", "decrease": "increase", "include": "exclude", "exclude": "include"}
# §8 adsafety: a card tagged sensual, or whose statement/value holds one of these phrases (case-insensitive).
ADSAFE_PHRASES = ("limited ads", "sexualised", "sexualized", "explicit")

class CardError(Exception):
    pass


class UsageError(Exception):
    pass


def _strip_comment(s):
    # §7: ' #' outside double quotes starts a comment.
    quoted = False
    for i, ch in enumerate(s):
        if ch == '"':
            quoted = not quoted
        elif ch == "#" and not quoted and i > 0 and s[i - 1] == " ":
            return s[:i].rstrip()
    return s.rstrip()


def _scalar(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return v[1:-1]
    if '"' in v:
        raise CardError(f"unbalanced quote: {v!r}")
    return v


def _split_list(s):
    items, cur, quoted = [], "", False
    for ch in s:
        if ch == '"':
            quoted = not quoted
        if ch == "," and not quoted:
            items.append(cur)
            cur = ""
        else:
            cur += ch
    items.append(cur)
    return [_scalar(i) for i in items if i.strip()]


def _value(v):
    v = v.strip()
    if v.startswith("["):
        if not v.endswith("]"):
            raise CardError(f"unclosed list: {v!r}")
        return _split_list(v[1:-1])
    return _scalar(v)


def parse_card(text, name="card"):
    """§7 frontmatter grammar -> dict (+ "body")."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise CardError(f"{name}: no frontmatter")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise CardError(f"{name}: frontmatter not closed")
    card, key = {}, None
    for n, raw in enumerate(lines[1:end], 2):
        line = _strip_comment(raw)
        if not line.strip() or raw.lstrip().startswith("#"):
            continue
        if line[0] in " \t":  # evidence block: '  - source: "…"' then '    n: "…"' …
            m = re.match(r"\s*(-\s+)?(\w+):\s*(.*)$", line)
            if key != "evidence" or not m or not isinstance(card.get("evidence"), list):
                raise CardError(f"{name}:{n}: bad line {raw!r}")
            if m.group(1):
                card["evidence"].append({})
            if not card["evidence"]:
                raise CardError(f"{name}:{n}: evidence field before first '-'")
            card["evidence"][-1][m.group(2)] = _scalar(m.group(3))
            continue
        m = re.match(r"(\w+):\s*(.*)$", line)
        if not m:
            raise CardError(f"{name}:{n}: bad line {raw!r}")
        key = m.group(1)
        card[key] = [] if key == "evidence" and not m.group(2) else _value(m.group(2))
    card["body"] = "\n".join(lines[end + 1:]).strip()
    return card


def load_cards(rules_dir):
    cards, seen = [], {}
    for path in sorted(Path(rules_dir).rglob("*.md")):  # any depth, incl. directly in rules/ (same as index.py)
        if path.name == "INDEX.md":
            continue
        c = parse_card(path.read_text(encoding="utf-8"), path.name)
        for k in ("id", "facet", "scope", "statement", "status"):
            if not c.get(k):
                raise CardError(f"{path.name}: missing {k}")
        if c["facet"] not in FACETS:
            raise CardError(f"{path.name}: unknown facet {c['facet']!r}")
        if c["status"] not in STATUS_RANK:
            raise CardError(f"{path.name}: unknown status {c['status']!r}")
        if c.setdefault("confidence", "low") not in CONF_RANK:
            raise CardError(f"{path.name}: unknown confidence {c['confidence']!r}")
        if c["id"] in seen:
            raise CardError(f"{path.name}: duplicate id {c['id']} (also {seen[c['id']]})")
        seen[c["id"]] = path.name
        cards.append(c)
    return cards


def _strength(c):
    return (STATUS_RANK[c["status"]], CONF_RANK[c["confidence"]])


def scoped(cards, lane, known):
    """In-scope, non-rejected cards, strongest first -> (cards, gaps). niche:<slug> takes `any` + that niche only."""
    allowed = ("any", lane) if lane.startswith("niche:") else ("any", "music", lane)
    out, gaps = [], []
    for c in cards:
        scope = c["scope"]
        if scope not in allowed:
            if scope not in ("any", "music") and not scope.startswith("niche:") and scope not in known:
                gaps.append(f"card {c['id']} has unknown scope {scope!r} (never selected)")
        elif c["status"] != "rejected":
            out.append(c)
    return sorted(out, key=lambda c: (_strength(c), c["id"])), gaps


def passes_tags(c, wanted):
    tags = c.get("tags") or []
    return not tags or bool(set(tags) & wanted)


def is_adsafety(c):
    text = f"{c['statement']} {c.get('value', '')}".lower()
    return "sensual" in (c.get("tags") or []) or any(w in text for w in ADSAFE_PHRASES)


def _conflict(a, b):
    if a["id"] in (b.get("conflicts") or []) or b["id"] in (a.get("conflicts") or []):
        return True
    shared = (set(a.get("lever") or []) & set(b.get("lever") or [])) - {"none"}
    return bool(shared) and OPPOSITE.get(a.get("direction")) == b.get("direction")


def resolve(cards):
    """Strongest first: a card that conflicts with a kept one is dropped, except owner rules (never dropped)."""
    kept, gaps = [], []
    for c in cards:
        rival = next((k for k in kept if _conflict(k, c)), None)
        if rival is None:
            kept.append(c)
        elif c["status"] == "owner_rule":
            kept.append(c)
            gaps.append(f"conflict between owner rules {rival['id']} and {c['id']}: both kept, owner decides")
        else:
            tie = " (equal strength, lower id kept)" if _strength(rival) == _strength(c) else ""
            gaps.append(f"conflict: {c['id']} dropped, {rival['id']} kept{tie}")
    return kept, gaps


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _n_text(n):
    return f"n={n.get('videos', 0)} videos, {n.get('channels', 0)} channels" if isinstance(n, dict) else "no n in pack"


PORTRAIT_FACETS = ("sound", "visual", "thumbnail", "title", "length", "cadence", "axes", "engagement")  # §5


def portrait_block(lane, channel, lane_portraits, data_dir):
    """§8 portrait: --channel -> portraits/<cid>.json, else portraits_lane.json[lane]; (block, gaps)."""
    gaps = []
    if channel:
        p = _read_json(Path(data_dir) / "portraits" / f"{channel}.json")
        if p is None:
            raise UsageError(f"no portrait for channel {channel!r} in {Path(data_dir) / 'portraits'}")
        if p.get("lane") not in (None, lane):
            gaps.append(f"channel portrait lane {p['lane']!r} differs from --lane {lane!r}")
    elif lane_portraits is None:
        return {"source": "none"}, ["portraits_lane.json not found: no portrait numbers"]
    elif lane not in lane_portraits:
        return {"source": "none"}, [f"no portrait for lane {lane}"]
    else:
        p = lane_portraits[lane]
    hits = p.get("hits") if isinstance(p.get("hits"), int) else None
    hit_channels = p.get("n_hit_channels")
    # §8: lane -> facets_hit iff hits >= 30 and n_hit_channels >= 3; --channel -> its own hits >= 30.
    use_hit = (hits is not None and hits >= 30 and isinstance(p.get("facets_hit"), dict)
               and (bool(channel) or (isinstance(hit_channels, int) and hit_channels >= 3)))
    if not use_hit:
        gaps.append(f"no hit-based portrait: n_hit_videos={hits or 0}")
    # Per leaf: the facets_hit value only with >= 10 videos (and, for a lane, >= 2 channels) behind it, else the facets value.
    base, hit = p.get("facets") or {}, (p.get("facets_hit") or {}) if use_hit else {}
    n_all = p.get("n") or {}
    # a channel portrait may carry a plain int per leaf: that is {videos: n, channels: 1}
    fix = lambda m: {k: {"videos": v, "channels": 1 if channel else None} if isinstance(v, int) else v for k, v in m.items()}
    n_base, n_hit = fix(n_all.get("facets") or {}), fix(n_all.get("facets_hit") or {})
    blocks, leaf_source, leaf_n, fell_back = {}, {}, {}, []
    for f in dict.fromkeys([*base, *hit]):
        blocks[f] = {}
        for k in dict.fromkeys([*(base.get(f) or {}), *(hit.get(f) or {})]):
            key, nh = f"{f}.{k}", n_hit.get(f"{f}.{k}")
            if (use_hit and (hit.get(f) or {}).get(k) is not None and isinstance(nh, dict)
                    and (nh.get("videos") or 0) >= 10 and (bool(channel) or (nh.get("channels") or 0) >= 2)):
                blocks[f][k], leaf_source[key], leaf_n[key] = hit[f][k], "facets_hit", nh
                continue
            blocks[f][k], leaf_source[key] = (base.get(f) or {}).get(k), "facets"
            if isinstance(n_base.get(key), dict):
                leaf_n[key] = n_base[key]
            if use_hit and (hit.get(f) or {}).get(k) is not None:
                fell_back.append(f"{key} (hit {_n_text(nh)}; all-video {_n_text(n_base.get(key))})")
    if fell_back:
        shown = "; ".join(fell_back[:12]) + ("; ..." if len(fell_back) > 12 else "")
        word = "leaf uses" if len(fell_back) == 1 else "leaves use"
        gaps.append(f"portrait: {len(fell_back)} {word} facets (hit-based n below the leaf threshold: videos>=10, channels>=2): {shown}")
    gaps += [f"portrait: facet {f} has no data" for f in PORTRAIT_FACETS
             if not any(v is not None for v in (blocks.get(f) or {}).values())]
    return {"source": "facets_hit" if use_hit else "facets", "n_hit_videos": hits, "n_channels": 1 if channel else hit_channels,
            "as_of": p.get("as_of"), "coverage": p.get("coverage"), "n": leaf_n, "leaf_source": leaf_source, **blocks}, gaps


def build_pack(lane, channel, tags, rules_dir, data_dir):
    rules_dir, data_dir = Path(rules_dir), Path(data_dir)
    if not rules_dir.is_dir():
        raise CardError(f"rules dir not found: {rules_dir}")
    cards = load_cards(rules_dir)
    lane_portraits = _read_json(data_dir / "portraits_lane.json")
    lanes_txt = rules_dir / "lanes.txt"
    known = set(lanes_txt.read_text(encoding="utf-8").split()) if lanes_txt.exists() else set()
    known |= set(lane_portraits or {})
    if lane not in known and not lane.startswith("niche:"):
        raise UsageError(f"unknown lane {lane!r}. Known lanes: "
                         + (", ".join(sorted(known)) or "none found (no lanes.txt, no portraits_lane.json)"))
    wanted = {t for t in tags.values() if t}
    in_scope, gaps = scoped(cards, lane, known)
    sel, more = resolve([c for c in in_scope if passes_tags(c, wanted)])
    gaps += more
    modules = {m: [] for m in FACETS + ("adsafety",)}
    for c in sel:
        modules[c["facet"]].append(c["id"])
    for c in sel:  # an APPLIED card that raises / includes explicit or sexualised content is a limited-ads lever
        text = f"{c['statement']} {c.get('value', '')}".lower()
        if c.get("direction") in ("increase", "include") and any(w in text for w in ("explicit", "sexualised", "sexualized")):
            gaps.append(f"adsafety: applied card {c['id']} pushes explicit/sexualised content ({c['direction']}): limited-ads risk")
    flagged = [c for c in in_scope if is_adsafety(c)]  # the tags filter does not apply here (§8)
    modules["adsafety"] = [c["id"] for c in flagged]
    gaps += [f"no rule cards for facet {f}" for f in FACETS if not modules[f]]
    gaps += [f"no rule card tagged {t}" for t in sorted(wanted)
             if not any(t in (c.get("tags") or []) for c in sel)]
    portrait, pgaps = portrait_block(lane, channel, lane_portraits, data_dir)
    by_facet = sorted(sel, key=lambda c: FACETS.index(c["facet"]))  # stable: strength order kept inside a facet
    return {
        "target": {"lane": lane, "channel": channel, **{k: tags.get(k) for k in ("season", "function", "mood")}},
        "portrait": portrait,
        "owner_rules": [{"id": c["id"], "facet": c["facet"], "statement": c["statement"]}
                        for c in sel if c["status"] == "owner_rule"],
        "rules": [{"id": c["id"], "facet": c["facet"], "statement": c["statement"], "status": c["status"],
                   "confidence": c["confidence"], "value": c.get("value", ""), "tags": c.get("tags") or []}
                  for c in by_facet],
        "modules": modules,
        "adsafety_cards": [{"id": c["id"], "facet": c["facet"], "statement": c["statement"], "tags": c.get("tags") or []}
                           for c in flagged],  # extra key (contract request): statements for cards the tags filter kept out of `rules`
        "gaps": gaps + pgaps,
    }

# ---- sheet checker (§9) -------------------------------------------------------------------------------------
JOBS = ("suno_track", "cover", "loop", "thumbnail", "titles", "description", "montage_spec")
REQUIRED_JOBS = tuple(j for j in JOBS if j != "loop")  # a still-image video has no loop job
RULE_ID = re.compile(r"R-[a-z]+-\d+")
PORTRAIT_REF = re.compile(r"\bportrait\.[a-z_]+\.\w+")
GAP = "NO RULE — gap"
POLICY = "[policy:advertiser-friendly]"  # valid only inside the last section (the pre-publishing checklist)
WARNING = "limited-ads risk — also test a calmer package"
# ponytail: heuristic for "no artist names"; it catches the usual Suno phrasing, not a bare name.
DEFAULT = "default, not a rule"
# A number with a unit on a sheet line needs an n, a rule id or the default marker on the same line.
# ponytail: regex on units only; a wrong number next to a right id still passes.
NUMBER = re.compile(r"\b\d+(?:[.,]\d+)?(?:\s*-\s*\d+(?:[.,]\d+)?)?\s*(?:%|min\b|minutes?\b|BPM\b|bpm\b|s\b|sec\b|h\b|hours?\b|videos?\b|channels?\b)|\b(?:BPM|bpm)\s*\d+")
COVERAGE = re.compile(r"coverage\s+\d+(?:\s+of\s+\d+)?\s+videos?(?:\s*\(\d+(?:[.,]\d+)?\s*%\))?")  # portrait.coverage counts are their own source
ARTIST = re.compile(r"(in the style of|sounds? like|reminiscent of|inspired by|feat\.|featuring)\s+[A-Z]")


def unsourced_number(line):
    """A unit number with no n= / 'no n in pack' / rule id / default marker / policy marker on the same line."""
    return bool(NUMBER.search(COVERAGE.sub("", line))) and not (
        RULE_ID.search(line) or "n=" in line or "no n in pack" in line or DEFAULT in line or POLICY in line)


def _job_problems(sheet, pack_json, ids):
    """§9: unique ids, depends_on lists ids, one suno_track per track, loop -> cover, montage_spec -> every track + loop, no cycles."""
    target, bad, by_id = pack_json["target"], [], {}
    if sheet.get("lane") != target["lane"]:
        bad.append(f"lane {sheet.get('lane')!r} differs from pack lane {target['lane']!r}")
    want_tags = sorted(v for v in (target.get("season"), target.get("function"), target.get("mood")) if v)
    if sorted(sheet.get("tags") or []) != want_tags:
        bad.append(f"tags {sheet.get('tags')!r} differ from the pack target tags {want_tags}")
    jobs = sheet.get("jobs")
    if not isinstance(jobs, list) or not jobs:
        return bad + ["jobs must be a non-empty list"]
    for j in jobs:
        jid = j.get("id")
        if not isinstance(jid, str) or not jid:
            bad.append("job without a string id")
            continue
        if jid in by_id:
            bad.append(f"duplicate job id {jid}")
        by_id[jid] = j
        if j.get("job") not in JOBS:
            bad.append(f"job {jid}: unknown job kind {j.get('job')!r}")
        if "n" in j:
            bad.append(f'job {jid}: "n" is not part of the job shape')
        if "variant_of" in j and not isinstance(j["variant_of"], str):
            bad.append(f"job {jid}: variant_of must be a job id")
        if not isinstance(j.get("prompt"), str) or not j["prompt"].strip():
            bad.append(f"job {jid}: empty prompt")
        elif ARTIST.search(j["prompt"]):
            bad.append(f"job {jid}: possible artist reference in prompt")
        for field in ("rule_ids", "depends_on"):
            if not isinstance(j.get(field), list) or not all(isinstance(x, str) for x in j[field]):
                bad.append(f"job {jid}: {field} must be a list of strings")
        bad += [f"job {jid}: unknown rule id {r}" for r in j.get("rule_ids") or [] if r not in ids]
    deps = {k: [d for d in j.get("depends_on") or [] if isinstance(d, str)] for k, j in by_id.items()}
    dangling = [f"job {k}: depends_on {d!r} not found" for k, ds in deps.items() for d in ds if d not in deps]
    bad += dangling
    kinds = {k: j.get("job") for k, j in by_id.items()}
    bad += [f"no {kind} job" for kind in REQUIRED_JOBS if kind not in kinds.values()]
    for k, j in by_id.items():  # optional A/B marker: another job of the same kind
        ref = j.get("variant_of")
        if isinstance(ref, str) and (ref == k or kinds.get(ref) != kinds[k]):
            bad.append(f"job {k}: variant_of {ref!r} must be another job of the same kind")
    tracks = {k for k, v in kinds.items() if v == "suno_track" and "variant_of" not in by_id[k]}  # variants are alternatives
    for k, v in kinds.items():
        if v == "loop" and not any(kinds.get(d) == "cover" for d in deps[k]):
            bad.append(f"loop {k} must depend on a cover job")
        if v == "montage_spec":
            missing = sorted((tracks | {x for x, y in kinds.items() if y == "loop"}) - set(deps[k]))
            if missing:
                bad.append(f"montage_spec {k} must depend on every suno_track and the loop; missing {', '.join(missing)}")
    done = set()
    while not dangling and len(done) < len(deps):  # Kahn: a pass that frees nothing means a cycle
        ready = [k for k, ds in deps.items() if k not in done and set(ds) <= done]
        if not ready:
            bad.append("depends_on cycle")
            break
        done.update(ready)
    return bad


def check_problems(md_path, pack_path):
    """Machine check of a finished build sheet against its pack JSON. [] = ok."""
    md, pack_json = Path(md_path), json.loads(Path(pack_path).read_text(encoding="utf-8"))
    ids = {r["id"] for r in pack_json["rules"]}
    flagged_only = set(pack_json["modules"]["adsafety"]) - ids  # kept out of `rules` by the tags filter: Ad-safety section only
    dropped = set(RULE_ID.findall(" ".join(pack_json["gaps"]))) - ids - flagged_only  # conflict losers: nameable in '## Gaps' only
    text = md.read_text(encoding="utf-8")
    bad, sections, first_ids = [], [], set()
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if s.startswith("## "):
            sections.append(s[3:].strip().lower())
            continue
        if not s or s[0] == "#" or (not sections and (s[0] == ">" or s.startswith("Target:"))):
            continue  # headings; title block (quote + Target line) only before the first '##' section
        last_section = sections and sections[-1].startswith("ad-safety")
        if not (RULE_ID.search(s) or PORTRAIT_REF.search(s) or GAP in s or (last_section and POLICY in s)):
            bad.append(f"{md.name}:{n}: no rule id, portrait.<facet>.<key> or '{GAP}': {s[:70]}")
        if unsourced_number(s):
            bad.append(f"{md.name}:{n}: number without n= / rule id / '{DEFAULT}': {s[:70]}")
        if ARTIST.search(s):
            bad.append(f"{md.name}:{n}: possible artist reference")
        for rid in RULE_ID.findall(s):
            home = sections[-1] if sections else ""
            if not (rid in ids or (rid in flagged_only and home.startswith("ad-safety"))
                    or (rid in dropped and home.startswith("gaps"))):
                bad.append(f"{md.name}:{n}: rule id {rid} is unknown or not applied here")
            if len(sections) == 1:
                first_ids.add(rid)
    if not sections or not sections[0].startswith("owner rules"):
        bad.append("first section must be 'Owner rules'")
    else:
        missing = sorted({o["id"] for o in pack_json["owner_rules"]} - first_ids)
        if missing:
            bad.append(f"owner rules missing from the first section: {', '.join(missing)}")
    if not sections or not sections[-1].startswith("ad-safety"):
        bad.append("last section must be 'Ad-safety check'")
    tags = pack_json["target"]
    lever = (tags.get("mood") == "sensual" or any("sensual" in r.get("tags", []) for r in pack_json["rules"])
             or any(g.startswith("adsafety: applied card") for g in pack_json["gaps"]))
    if lever and WARNING not in text:
        bad.append(f"sensual lever in this sheet but the line '{WARNING}' is missing")
    js = md.with_suffix(".json")
    try:
        sheet = json.loads(js.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return bad + [f"{js.name}: {e}"]
    return bad + [f"{js.name}: {b}" for b in _job_problems(sheet, pack_json, ids)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lane", help="decision_group id (02-contracts.md section 3)")
    ap.add_argument("--channel", help="channel id: use portraits/<id>.json instead of the lane portrait")
    ap.add_argument("--season", choices=SEASON, metavar="TAG", help="one season tag of 02-contracts.md section 6")
    ap.add_argument("--function", choices=FUNCTION, metavar="TAG", help="one function tag of 02-contracts.md section 6")
    ap.add_argument("--mood", choices=MOOD, metavar="TAG", help="one mood tag of 02-contracts.md section 6")
    ap.add_argument("--check", nargs=2, metavar=("SHEET.md", "PACK.json"),
                    help="verify a finished build sheet (and the SHEET.json next to it) against the pack JSON")
    ap.add_argument("--rules", default=str(RULES_DIR), help="rule cards folder (default: rulebase/rules)")
    a = ap.parse_args(argv)
    if a.check:
        problems = check_problems(*a.check)
        for line in problems:
            print(f"pack.py: {line}", file=sys.stderr)
        return 1 if problems else 0
    if not a.lane:
        ap.error("--lane is required")
    if a.channel and not re.fullmatch(r"[A-Za-z0-9_-]+", a.channel):
        ap.error("--channel must be a plain channel id")
    try:
        out = build_pack(a.lane, a.channel, {"season": a.season, "function": a.function, "mood": a.mood},
                         a.rules, DATA_DIR)
    except UsageError as e:
        print(f"pack.py: {e}", file=sys.stderr)
        return 2
    except (CardError, ValueError) as e:  # ValueError = unreadable portrait JSON
        print(f"pack.py: {e}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
