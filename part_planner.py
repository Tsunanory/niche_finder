"""Planner draft for the search cursor."""

from spec_reference import *  # TEMPORARY: names this part does not own; the integrator deletes this line

SEARCH_BUDGET = 100        # search.list calls per run: the project's daily limit
INDEX_LAG_HOURS = 48       # a window ends this long before the run: YouTube indexes late (not measured; the safe side)
FIRST_WINDOW_DAYS = 30     # the window of a phrase never searched: the probe
PROBE_PAGES = 2            # the probe reads at most this many pages: a sample when the phrase is wider
MIN_WINDOW_DAYS = 1        # a later window holds about PAGE_FILL videos and is this many whole days ...
MAX_WINDOW_DAYS = 7        # ... from 1 to 7
MAX_SEARCH_PAGES = 5       # pages a window longer than a day may take to be read to the end
PAGE_FILL = 30             # videos a window should hold: 60 % of a page, the rest is room for bursts
CATCH_UP_VIDEOS = 150      # a phrase that is behind reads windows of about this many videos (3 pages) ...
MAX_CATCH_UP_DAYS = 8      # ... and of at most this many days
MAX_LAG_DAYS = 30          # no phrase is read from further back than this (the depth of the probe): older days are let go
DUE_SLACK_HOURS = 4        # runs are at least RUN_EVERY_HOURS (20) apart, not 24: a window is due 4 hours early
SPLIT_DAYS = 1.25          # a longer window that was not read to the end is searched again from its start, short
WIDE_FOUND = 45            # videos per day in a complete window, or an incomplete short window, marks a wide phrase
DEEP_PAGES = 2             # a wide phrase gets a page 2 when the budget allows (it also measures what page 1 misses) ...
DEEP_MAX, DEEP_UNTIL = 15, 80   # ... at most this many such searches a run, and only while the last 24 hours (this run included) hold fewer than DEEP_UNTIL
NEW_PRIORITY = 3.0         # a never-searched phrase ranks like one that has waited 3 days


def next_window(found, days, exhausted):
    """Whole days the next window of a phrase should cover, from its last window (`found` videos in `days` days)."""
    if not exhausted or days <= 0:
        return MIN_WINDOW_DAYS
    if found == 0:
        return MAX_WINDOW_DAYS
    return max(MIN_WINDOW_DAYS, min(MAX_WINDOW_DAYS, int(PAGE_FILL * days / found + 1e-9)))


def catch_up_days(length, found, days, exhausted):
    """Most days one window of a phrase may cover when the phrase is behind: about CATCH_UP_VIDEOS videos at its last rate."""
    if not exhausted or days <= 0:
        return length + 1
    if found == 0:
        return MAX_CATCH_UP_DAYS
    return min(MAX_CATCH_UP_DAYS, max(length + 1, int(CATCH_UP_VIDEOS * days / found + 1e-9)))


def cursor_after(visit):
    """{"cursor", "length", "wide", "cap"}: where a phrase goes on, given its last visit {from, to, found, exhausted, probe, cut}.
    length: whole days to wait for the next window; cap: the most days that window may cover (more, when the phrase is behind).
    - A probe that was a sample (not read to the end, or cut): the phrase starts again from the probe's start, one day at a time.
    - A visit that an error cut: the same stretch again.
    - A window of several days that was not read to the end: again from its start, but one day.
    wide: a complete window reached WIDE_FOUND videos per day, or an incomplete short window is sampled; probes are not wide."""
    days = (visit["to"] - visit["from"]).total_seconds() / 86400
    if visit["probe"] and (visit["cut"] or not visit["exhausted"]):
        return {"cursor": visit["from"], "length": MIN_WINDOW_DAYS, "wide": False, "cap": MIN_WINDOW_DAYS}
    if visit["cut"]:
        return {"cursor": visit["from"], "length": max(MIN_WINDOW_DAYS, math.ceil(days - 1e-9)),
                "wide": False, "cap": days if days > 0 else MIN_WINDOW_DAYS}
    if not visit["exhausted"] and not visit["probe"] and days > SPLIT_DAYS:
        return {"cursor": visit["from"], "length": MIN_WINDOW_DAYS, "wide": False, "cap": MIN_WINDOW_DAYS}
    length = next_window(visit["found"], days, visit["exhausted"])
    wide = not visit["probe"] and days > 0 and (
        (not visit["exhausted"] and days <= SPLIT_DAYS) or visit["found"] >= WIDE_FOUND * days)
    return {"cursor": visit["to"], "length": length, "cap": catch_up_days(length, visit["found"], days, visit["exhausted"]),
            "wide": wide}


def pages_wanted(days, probe, wide):
    """Pages a window may take to be read to the end."""
    if probe:
        return PROBE_PAGES
    if days > SPLIT_DAYS:
        return MAX_SEARCH_PAGES
    return 1 if wide else 2


def plan_visits(keywords, memory, weights, now, rng=random):
    """[(keyword, from, to, probe)], the phrase that has waited longest (times its weight) first.
    memory[k] = {"cursor": datetime, "length": days, "wide": bool, "cap": days} of a phrase with a past visit."""
    end = now - timedelta(hours=INDEX_LAG_HOURS)
    plan = []
    for keyword in dict.fromkeys(keywords):                        # a phrase written twice is searched once
        seen = memory.get(keyword)
        if seen is None:
            plan.append((NEW_PRIORITY, keyword, end - timedelta(days=FIRST_WINDOW_DAYS), end, True))
            continue
        waited = (end - seen["cursor"]).total_seconds() / 86400
        cursor = max(seen["cursor"], end - timedelta(days=MAX_LAG_DAYS))            # older than this is let go
        if seen["wide"]:
            cursor = max(cursor, end - timedelta(days=SPLIT_DAYS))                  # a sampled phrase: only its newest day is worth a page
        gap = (end - cursor).total_seconds() / 86400
        if gap < seen["length"] - DUE_SLACK_HOURS / 24 - 1e-9:
            continue                                                # not due yet
        stop = min(end, cursor + timedelta(days=seen["cap"]))
        plan.append((waited * weights.get(keyword, 1.0), keyword, cursor, stop, False))
    rng.shuffle(plan)                                              # equal ranks in random order: the sort is stable
    plan.sort(key=lambda item: item[0], reverse=True)
    return [(k, a, b, probe) for _, k, a, b, probe in plan]
