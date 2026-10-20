#!/usr/bin/env python3
"""Formula pack (02-contracts.md §8) and build-sheet checker (§9). Stdlib only.

  pack.py --lane L [--channel CID] [--season T] [--function T] [--mood T] [--rules DIR]   JSON on stdout
  pack.py --check SHEET.md PACK.json                                                      exit 0 = sheet ok

Exit codes: 0 ok · 1 broken rule card / failed check · 2 unknown lane, channel or argument.
"""
import re


class CardError(Exception):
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
        if not line.strip():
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
