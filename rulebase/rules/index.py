#!/usr/bin/env python3
"""Rule-card validator and indexer (02-contracts.md section 7). Stdlib only.

    python3 rulebase/rules/index.py [--rules DIR] [--no-write] [--next-id FACET]

Exit 0 = every card valid (INDEX.md rewritten unless --no-write), 1 = an invalid card, 2 = usage error.
"""
import argparse
import datetime
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

FACETS = ["sound", "visual", "edit", "thumbnail", "title", "description", "length", "cadence", "season",
          "function", "positioning", "channel"]
ENUMS = {
    "direction": {"increase", "decrease", "set", "include", "exclude"},
    "status": {"hypothesis", "supported", "rejected", "owner_rule"},
    "confidence": {"low", "medium", "high"},
    "osborn": {"substitute", "combine", "adapt", "modify", "magnify", "minify", "put_to_other_use", "eliminate",
               "reverse", "rearrange", "none"},
}
KEYS = ["id", "facet", "scope", "tags", "statement", "lever", "direction", "value", "status", "confidence",
        "evidence", "osborn", "test", "conflicts", "created"]
LISTS = {"tags", "lever", "conflicts"}
# section 6 (fixed vocabulary; extending it is the lead's call)
TAGS = set("""new_year new_years_eve mlk_day valentines presidents_day st_patricks easter mothers_day memorial_day
fathers_day juneteenth july_4th summer back_to_school labor_day autumn halloween thanksgiving black_friday winter
christmas_eve christmas hanukkah kwanzaa spring
sleep study reading work_focus driving relax morning_coffee late_night rain_cozy cooking workout meditation_yoga
date_night party gaming cleaning spa_massage baby_sleep
calm sad romantic sensual dark dreamy happy uplifting nostalgic energetic playful_slow mysterious epic""".split())
# section 4 column names, all six atom files
COLUMNS = set("""video_id channel_id lane canonical_niche target content_origin vocal_label persona_label published
age_days duration_s views likes comments vpd eligible window hit premiere title_len title_has_year title_template
season function mood vocal_hint has_chapters track_count tracks_source desc_len tags_count thumb_url
fetched_at thumb_res w h phash palette red_share warm_share sat_mean val_mean contrast has_text text_share face_count
layout reuse_group reuse_prev_dist
http_status heat_n heat_peak1_s heat_peak2_s heat_peak3_s heat_peak1_score heat_intro_drop heat_mean chapters_n
track_at_60s track_at_peak1 track_at_peak2 peak_track_is_first
probes motion_mean static animated visual_kind loop_s cuts_per_min mascot_hint
clip_at_s clip_reason bpm bpm_octave_flag key key_conf vocals genre_tags mood_tags instrument_tags lyrics_lang
lyrics_theme rhyme_scheme words_per_min
d12 d23 d13 static_proxy""".split())
# owner sources of contract section 7 (OM line, R-number, memory file, prompt line, access-rule file, GC11 line)
OWNER_SOURCE = re.compile(r"^(OM:\d+|R\d+\b|memory:[\w.-]+|00-prompt\.md:\d+"
                          r"|docs/2026-10-16-youtube-access-rule\.md:\d+|01-master-plan\.md:\d+)")
N_FORMS = [re.compile(r"^\d+/\d+$"), re.compile(r"^\d+/\d+ vs \d+/\d+$"), re.compile(r"^\d+$")]
STATEMENTS = {"owner statement", "vendor statement", "course statement", "research statement"}


# ---------------------------------------------------------------- parsing

def _strip_comment(s):
    quoted = False
    for i, c in enumerate(s):
        if c == '"':
            quoted = not quoted
        elif not quoted and s[i:i + 2] == " #":
            return s[:i]
    return s


def _scalar(tok):
    tok = tok.strip()
    return tok[1:-1] if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"' else tok


def _split_commas(s):
    out, cur, quoted = [], "", False
    for c in s:
        if c == '"':
            quoted = not quoted
        if c == "," and not quoted:
            out.append(cur)
            cur = ""
        else:
            cur += c
    return out + [cur]


def _value(raw):
    raw = _strip_comment(raw).strip()
    if raw.startswith("[") and raw.endswith("]"):
        inner = raw[1:-1].strip()
        return [_scalar(t) for t in _split_commas(inner)] if inner else []
    return _scalar(raw)


def _pair(line):
    key, sep, rest = line.partition(":")
    if not sep or not key.strip():
        raise ValueError(f"not a key: value line: {line!r}")
    return key.strip(), rest


def parse_card(text):
    lines = text.splitlines()
    fences = [i for i, l in enumerate(lines) if l.rstrip() == "---"]
    if len(fences) < 2 or fences[0] != 0:
        raise ValueError("no frontmatter block between two '---' lines")
    card = {"_body": "\n".join(lines[fences[1] + 1:])}
    block = lines[1:fences[1]]
    i = 0
    while i < len(block):
        line = block[i]
        i += 1
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0] in " \t":
            raise ValueError(f"unexpected indented line: {line!r}")
        key, rest = _pair(line)
        if key in card:
            raise ValueError(f"duplicate key: {key}")
        if key == "evidence" and not _strip_comment(rest).strip():
            items = []
            while i < len(block) and (not block[i].strip() or block[i][0] in " \t"):
                sub = block[i].strip()
                i += 1
                if not sub or sub.startswith("#"):
                    continue
                if sub.startswith("- "):
                    items.append({})
                    sub = sub[2:]
                if not items:
                    raise ValueError("evidence line before the first '- ' item")
                k, r = _pair(sub)
                items[-1][k] = _value(r)
            card[key] = items
        else:
            card[key] = _value(rest)
    return card


# ---------------------------------------------------------------- validation

def _n_denominators(n):
    """List of N for an n string, or None when the n carries no sample (statements) or is malformed."""
    if n in STATEMENTS or not any(f.match(n) for f in N_FORMS):
        return None
    return [int(p.split("/")[-1]) for p in n.split(" vs ")]


def _bad_n(n):
    if n in STATEMENTS:
        return False
    if not any(f.match(n) for f in N_FORMS):
        return True
    return any(("/" in p) and (int(p.split("/")[1]) < 1 or int(p.split("/")[0]) > int(p.split("/")[1]))
               for p in n.split(" vs "))


def validate(card, ctx):
    """Errors for one parsed card. ctx: lanes (set), ids (set), path (Path), root (Path)."""
    errs = []
    for k in KEYS:
        if k not in card:
            errs.append(f"missing key: {k}")
    for k in card:
        if k not in KEYS and k != "_body":
            errs.append(f"unknown key: {k}")
    if errs:
        return errs
    if not card["_body"].strip():
        errs.append("empty body (why it might work, caveats, what would reject it)")
    for k, allowed in ENUMS.items():
        if card[k] not in allowed:
            errs.append(f"bad {k}: {card[k]!r}")
    facet = card["facet"]
    if facet not in FACETS:
        errs.append(f"bad facet: {facet!r}")
    m = re.match(r"^R-([a-z]+)-(\d{4})$", card["id"])
    if not m:
        errs.append(f"bad id: {card['id']!r} (want R-<facet>-NNNN)")
    elif m.group(1) != facet:
        errs.append(f"id facet {m.group(1)!r} differs from facet {facet!r}")
    if ctx["path"].stem != card["id"]:
        errs.append(f"file name {ctx['path'].name} differs from id {card['id']}")
    if ctx["path"].parent != ctx["root"] and ctx["path"].parent.name != facet:
        errs.append(f"directory {ctx['path'].parent.name} differs from facet {facet}")
    scope = card["scope"]
    if not (scope in ("any", "music") or scope in ctx["lanes"] or re.match(r"^niche:[a-z0-9-]+$", scope)):
        errs.append(f"bad scope: {scope!r} (any | music | lane id | niche:<slug>)")
    for t in card["tags"]:
        if t not in TAGS:
            errs.append(f"unknown tag: {t}")
    if facet in ("season", "function") and not card["tags"]:
        errs.append(f"tags required for facet {facet}")
    lever = card["lever"]
    if "none" in lever and lever != ["none"]:
        errs.append("lever none must be alone")
    for lv in lever:
        if lv != "none" and lv not in COLUMNS:
            errs.append(f"bad lever: {lv}")
    if not lever:
        errs.append("lever required (column names or [none])")
    for k in ("statement", "test"):
        if not card[k].strip():
            errs.append(f"empty {k}")
    ev = card["evidence"]
    if not ev:
        errs.append("evidence required for every status")
    for j, e in enumerate(ev, 1):
        miss = [k for k in ("source", "n", "metric") if k not in e or (k != "n" and not str(e[k]).strip())]
        if miss:
            errs.append(f"evidence item {j} missing {'/'.join(miss)}")
        elif _bad_n(e["n"]):
            errs.append(f"bad n: {e['n']!r} (k/N | k1/N1 vs k2/N2 | N | owner statement | vendor statement)")
    if card["status"] == "owner_rule" and not any(OWNER_SOURCE.match(str(e.get("source", ""))) for e in ev):
        errs.append("owner_rule needs an owner source (OM:<line>, R<n>, memory:<name>, 00-prompt.md:<line>, "
                    "youtube-access-rule.md:<line>, 01-master-plan.md:<line>)")
    ns = [str(e.get("n", "")) for e in ev if str(e.get("n", "")) in STATEMENTS]
    if ns and card["confidence"] != "low":
        errs.append("a statement n (owner/vendor/course/research) needs confidence low")
    if card["status"] == "supported" and any(n != "vendor statement" for n in ns):
        errs.append("supported allows only vendor statement among the no-sample n values")
    if card["confidence"] == "high":
        ok = scope in ctx["lanes"] and ev and all(
            (d := _n_denominators(str(e.get("n", "")))) is not None and min(d) >= 30 for e in ev)
        if not ok:
            errs.append("high needs every N >= 30 in every evidence item, within one lane (scope = a lane id)")
    for c in card["conflicts"]:
        if c == card["id"]:
            errs.append("card conflicts with itself")
        elif c not in ctx["ids"]:
            errs.append(f"unknown conflict id: {c}")
    try:
        datetime.date.fromisoformat(card["created"])
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", card["created"]):
            raise ValueError
    except ValueError:
        errs.append(f"bad created: {card['created']!r} (YYYY-MM-DD)")
    return errs


def _lanes(root):
    f = root / "lanes.txt"
    return set((f if f.exists() else HERE / "lanes.txt").read_text(encoding="utf-8").split())


def _base_ids(base):
    """id -> path for the cards of a read-only base rules dir; unparsable files are skipped (its own run reports them)."""
    ids = {}
    bases = [base] if isinstance(base, (str, Path)) else (base or [])
    for b in bases:
        for p in sorted(Path(b).rglob("*.md")):
            if p.name == "INDEX.md":
                continue
            try:
                ids.setdefault(parse_card(p.read_text(encoding="utf-8")).get("id"), p)
            except (ValueError, OSError):
                pass
    return ids


def load_rules(root, base=None):
    """(cards, errors) for every card file under root; errors are 'relative/path: message'.
    base = an existing rules dir, or a list of them (read-only): their ids count for conflicts, duplicates and --next-id."""
    root = Path(root)
    base_ids = _base_ids(base)
    files = sorted(p for p in root.rglob("*.md") if p.name != "INDEX.md")
    parsed, errors = [], []
    for p in files:
        try:
            parsed.append((p, parse_card(p.read_text(encoding="utf-8"))))
        except (ValueError, OSError) as e:
            errors.append(f"{p.relative_to(root)}: {e}")
    ids = {}
    for p, c in parsed:
        i = c.get("id")
        if i in ids:
            errors.append(f"{p.relative_to(root)}: duplicate id {i} (also in {ids[i].relative_to(root)})")
        if i in base_ids:
            errors.append(f"{p.relative_to(root)}: duplicate id {i} (also in base {base_ids[i]})")
        ids.setdefault(i, p)
    ctx = {"lanes": _lanes(root), "ids": set(ids) | set(base_ids), "root": root}
    cards = []
    for p, c in parsed:
        errors += [f"{p.relative_to(root)}: {m}" for m in validate(c, dict(ctx, path=p))]
        c["_path"] = p
        cards.append(c)
    return cards, errors


# ---------------------------------------------------------------- output

def write_index(root, cards):
    order = {f: i for i, f in enumerate(FACETS)}
    rows = sorted(cards, key=lambda c: (order.get(c["facet"], 99), c["id"]))
    out = ["# Rule index", "", f"Generated by `python3 rulebase/rules/index.py` ({len(rows)} cards). Do not edit.", ""]
    out += [f"- {c['id']} [{c['scope']}] {c['status']}/{c['confidence']} — {c['statement']}" for c in rows]
    target = Path(root) / "INDEX.md"
    tmp = target.with_suffix(".md.tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.replace(tmp, target)


def next_id(roots, facet):
    nums = [int(m.group(1)) for r in roots for p in Path(r).rglob("*.md")
            if (m := re.match(rf"^R-{facet}-(\d+)$", p.stem))]
    return f"R-{facet}-{max(nums, default=0) + 1:04d}"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Validate rule cards and rewrite INDEX.md.")
    ap.add_argument("--rules", default=str(HERE), help="rules directory (default: next to this script)")
    ap.add_argument("--no-write", action="store_true", help="validate only, leave INDEX.md alone")
    ap.add_argument("--next-id", metavar="FACET", help="print the next free card id for FACET and exit")
    ap.add_argument("--base", metavar="DIR", action="append", help="existing rules dir (read-only), repeatable: its ids "
                    "count for conflicts, duplicates and --next-id; use it to validate a candidate batch against the real "
                    "rule base and sibling candidate folders")
    a = ap.parse_args(argv)
    root = Path(a.rules)
    if a.next_id:
        if a.next_id not in FACETS:
            print(f"unknown facet {a.next_id!r}; facets: {', '.join(FACETS)}", file=sys.stderr)
            return 2
        print(next_id([root] + [Path(b) for b in a.base or []], a.next_id))
        return 0
    cards, errors = load_rules(root, a.base)
    if errors:
        print("\n".join(errors))
        print(f"INVALID: {len(errors)} error(s) in {len(cards)} cards")
        return 1
    if not a.no_write:
        write_index(root, cards)
    print(f"{len(cards)} cards")
    return 0


if __name__ == "__main__":
    sys.exit(main())
