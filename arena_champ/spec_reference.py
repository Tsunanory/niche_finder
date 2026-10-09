"""READ-ONLY REFERENCE. The spec code of /Users/tsunanory/Desktop/niche_finder/docs/2026-10-09-search-cursor-arena-winner.md, sections 11.1 (constants),
11.4 (core), 11.5 (database side) and 11.6 (funnel rows), extracted verbatim. Parts import names they do not own from here
while they are built in parallel. Never edit this file; the integrator deletes it.
Owner decisions of 2026-10-09 already applied here (they override the spec text): the column total_est is cut;
«Рост видео за 2 недели» is named «Рост числа новых видео»; «Фразы» has a «Дата добавления» column after «Фраза»
(the local date of the phrase's first funnel row), so the tab has 27 columns."""
import math
import random
import re
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from finder import FROM_SEARCH, MUSIC_CATEGORY, RUN_EVERY_HOURS, label, stamp  # noqa: F401  (helpers of finder at 9755c83)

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
WIDE_FOUND = 45            # a one-day window with this many videos, or not read to the end, marks a wide phrase
DEEP_PAGES = 2             # a wide phrase gets a page 2 when the budget allows (it also measures what page 1 misses) ...
DEEP_MAX, DEEP_UNTIL = 15, 80   # ... at most this many such searches a run, and only while the last 24 hours (this run included) hold fewer than DEEP_UNTIL
NEW_PRIORITY = 3.0         # a never-searched phrase ranks like one that has waited 3 days
WEIGHT_MIN, WEIGHT_MAX = 0.5, 2.0   # the order of the queue moves at most so much by key_score
SMALL_PER_DAY, SMALL_VIDEOS = 5, 50   # a small result set (archanomaly): at most this many videos a day, and this many in all
ARCH_CHANCE = 1.0          # archanomaly needs "by luck, at the usual rate, so many anomalies in a set this small" to happen in at most this share of cases: 1.0 = no such test
ARCH_PRIOR_RATE, ARCH_PRIOR_VIDEOS = 0.05, 100   # the usual rate (anomaly channels a video) starts as 0.05 worth 100 videos, then follows the data
ARCH_BASE_MIN = 0.01       # ... and is never taken lower than this
AGE_EDGES = (3, 5, 9, 16)  # days: the age classes of the views norm
MIN_REF = 30               # videos an age class needs before it has a norm
VIEW_CAP = 10              # one video counts at most 10 times the median of its age class
K_VIEWS, K_DAYS = 10, 3    # key_score: pseudo-videos at the norm, pseudo-days at the typical rate
MIN_SCORED = 3             # videos with a norm a phrase needs before its key_score leaves 1.00
SCORE_MAX = 10.0

FUNNEL_V5 = (("searches", "INTEGER"), ("window_from", "TEXT"), ("window_to", "TEXT"), ("probe", "INTEGER"),
             ("exhausted", "INTEGER"), ("let_go", "REAL"), ("on_topic", "INTEGER"),
             ("views_n", "INTEGER"), ("views_sum", "INTEGER"), ("ratio_n", "INTEGER"), ("ratio_sum", "REAL"),
             ("new_anomalies", "REAL"), ("crawl_anomalies", "REAL"), ("core", "INTEGER"), ("core_anomalies", "INTEGER"),
             ("core_fresh", "INTEGER"), ("arch", "INTEGER"), ("arch_luck", "REAL"), ("head_found", "INTEGER"),
             ("head_new", "INTEGER"), ("deep_new", "INTEGER"))
PHRASE_HEAD = ["Дата поиска", "Фраза", "Дата добавления", "Поисков всего", "Видео всего", "Видео с просмотрами", "Просмотров в среднем",
               "Просмотры к норме", "key_score", "Найдено видео", "Чёрный список ключевиков", "Чёрный список ЦА",
               "Стрим или без данных", "Короче 20 минут", "Подошло", "Каналов", "Аномалий", "Прервано",
               "Поисков в запуске", "Окно с", "Окно по", "Выдача целиком", "Видео в сутки", "Новых аномалий",
               "Через обход", "Архианомалия", "Рост числа новых видео"]
PHRASE_WIDTHS = [17, 25, 14, 11, 11, 13, 14, 12, 10, 15, 25, 19, 21, 17, 10, 10, 10, 10, 12, 16, 16, 12, 11, 11, 10, 14, 15]
ACTIVE_DAYS = 30           # the typical figures count the phrases visited in the last 30 days
NARROW_PER_DAY = 10        # the scorecard calls a phrase narrow at this many videos a day or fewer
API_TIME = "%Y-%m-%dT%H:%M:%SZ"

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
    wide: its last one-day window was full or not read to the end, so a second page of a one-day window is not worth a search."""
    days = (visit["to"] - visit["from"]).total_seconds() / 86400
    if visit["probe"] and (visit["cut"] or not visit["exhausted"]):
        return {"cursor": visit["from"], "length": MIN_WINDOW_DAYS, "wide": False, "cap": MIN_WINDOW_DAYS}
    if visit["cut"]:
        return {"cursor": visit["from"], "length": max(MIN_WINDOW_DAYS, math.ceil(days - 1e-9)), "wide": False, "cap": days}
    if not visit["exhausted"] and not visit["probe"] and days > SPLIT_DAYS:
        return {"cursor": visit["from"], "length": MIN_WINDOW_DAYS, "wide": False, "cap": MIN_WINDOW_DAYS}
    length = next_window(visit["found"], days, visit["exhausted"])
    return {"cursor": visit["to"], "length": length, "cap": catch_up_days(length, visit["found"], days, visit["exhausted"]),
            "wide": not visit["probe"] and 0 < days <= SPLIT_DAYS and (not visit["exhausted"] or visit["found"] >= WIDE_FOUND)}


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
        cursor = max(seen["cursor"], end - timedelta(days=MAX_LAG_DAYS))            # older than this is let go
        if seen["wide"]:
            cursor = max(cursor, end - timedelta(days=SPLIT_DAYS))                  # a sampled phrase: only its newest day is worth a page
        gap = (end - cursor).total_seconds() / 86400
        if gap < seen["length"] - DUE_SLACK_HOURS / 24 - 1e-9:
            continue                                                # not due yet
        stop = min(end, cursor + timedelta(days=seen["cap"]))
        plan.append((gap * weights.get(keyword, 1.0), keyword, cursor, stop, False))
    rng.shuffle(plan)                                              # equal ranks in random order: the sort is stable
    plan.sort(key=lambda item: item[0], reverse=True)
    return [(k, a, b, probe) for _, k, a, b, probe in plan]


def age_bucket(age):
    return sum(age >= edge for edge in AGE_EDGES)


def norms(rows):
    """{age class: (cap, mean)} from rows (age, views): cap = VIEW_CAP x the median views of the class; mean = the mean
    of the views cut at the cap. A class with fewer than MIN_REF videos has none."""
    by_bucket = defaultdict(list)
    for age, views in rows:
        by_bucket[age_bucket(age)].append(views)
    out = {}
    for bucket, views in by_bucket.items():
        if len(views) >= MIN_REF and (median := statistics.median(views)) > 0:
            cap = VIEW_CAP * median
            out[bucket] = (cap, sum(min(v, cap) for v in views) / len(views))
    return out


def ratio(age, views, table):
    """The video's views over the normal views of videos of its age (1.0 = normal); None when its age class has no norm."""
    entry = table.get(age_bucket(age))
    return None if entry is None else min(views, entry[0]) / entry[1]


def phrase_rate(t, typical):
    """Videos a day of a phrase, for key_score. From its windows read to the end, pulled to the typical rate as if it
    had K_DAYS more days of it; with no such window: the typical rate, or the biggest rate a window showed if that is more."""
    if t["ex_days"]:
        return (t["ex_found"] + K_DAYS * typical) / (t["ex_days"] + K_DAYS)
    return max(typical, t["best"])


def key_score(t, typical):
    """1.00 is a typical phrase. t: the running totals of the phrase (see phrase_rows)."""
    if t["ratio_n"] < MIN_SCORED or not typical:
        return 1.0
    views = (t["ratio_sum"] + K_VIEWS) / (t["ratio_n"] + K_VIEWS)
    score = views * math.sqrt(typical / max(phrase_rate(t, typical), typical / 4))
    return min(SCORE_MAX, max(1 / SCORE_MAX, score))


def weight_of(score):
    """How much key_score moves a phrase in the queue: from half to double."""
    return min(WEIGHT_MAX, max(WEIGHT_MIN, math.sqrt(score)))


def chance(n, k, p):
    """How often n videos, each an anomaly channel's with probability p, would hold k or more anomaly channels: P(X >= k), X ~ Binomial(n, p)."""
    return 1.0 if k <= 0 else sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def arch_base(anomalies, videos):
    """The usual anomaly channels a video: the figures of the last 30 days, with ARCH_PRIOR_VIDEOS videos at ARCH_PRIOR_RATE added."""
    return max(ARCH_BASE_MIN, (anomalies + ARCH_PRIOR_RATE * ARCH_PRIOR_VIDEOS) / (videos + ARCH_PRIOR_VIDEOS))


def is_archanomaly(core, days, anomalies, fresh, base):
    """(flag, chance). core: videos of the result set (None when it is not known to be complete); anomalies: anomaly channels among
    them; fresh: of those, channels no earlier run had stored. Small, a new anomaly in it, and more anomalies than luck explains."""
    if core is None or days <= 0 or core > SMALL_VIDEOS or core / days > SMALL_PER_DAY:
        return False, 1.0
    luck = chance(core, anomalies, base)
    return fresh >= 1 and luck <= ARCH_CHANCE, luck

def fresh_totals():
    return {"run_at": "", "searches": 0, "found": 0, "views_n": 0, "views_sum": 0, "ratio_n": 0, "ratio_sum": 0.0,
            "ex_found": 0, "ex_days": 0.0, "best": 0.0}


def phrase_rows(con, until=None):
    """(rows, last). rows: one dict per visit of the funnel (rows of before this version have no window and are left out),
    oldest first, each with "days" and "t", the running totals of its phrase up to and including the visit.
    last: {keyword: totals after its last visit}. `until`: only visits at or before this run_at.
    A visit whose result set is known to be complete (row["core"] is not None) feeds ex_found / ex_days, the phrase's rate."""
    con.row_factory = sqlite3.Row
    sql = "SELECT * FROM funnel WHERE window_from IS NOT NULL" + ("" if until is None else " AND run_at <= ?")
    total, rows = defaultdict(fresh_totals), []
    for r in con.execute(sql + " ORDER BY run_at, keyword", () if until is None else (until,)):
        row = dict(r)
        row["days"] = (datetime.fromisoformat(row["window_to"]) - datetime.fromisoformat(row["window_from"])).total_seconds() / 86400
        t = total[row["keyword"]]
        t["run_at"] = row["run_at"]
        t["searches"] += row["searches"]
        t["found"] += row["found"]
        for key in ("views_n", "views_sum", "ratio_n", "ratio_sum"):
            t[key] += row[key] or 0
        if row["days"] > 0:
            t["best"] = max(t["best"], row["found"] / row["days"])
            if row["core"] is not None:
                t["ex_found"] += row["core"]
                t["ex_days"] += row["days"]
        row["t"] = dict(t)
        rows.append(row)
    return rows, dict(total)


def typical_rate(last):
    """The typical videos a day: the median over the phrases visited in the last ACTIVE_DAYS days that have a window with a known size."""
    if not last:
        return 0.0
    newest = max(t["run_at"] for t in last.values())
    since = (datetime.fromisoformat(newest) - timedelta(days=ACTIVE_DAYS)).isoformat(timespec="seconds")
    rates = [t["ex_found"] / t["ex_days"] for t in last.values() if t["run_at"] >= since and t["ex_days"]]
    return statistics.median(rates) if rates else 0.0


def visit_of(r):
    """The last visit of a phrase, as cursor_after takes it, from a row of phrase_rows."""
    return {"from": datetime.fromisoformat(r["window_from"]), "to": datetime.fromisoformat(r["window_to"]), "found": r["found"],
            "exhausted": bool(r["exhausted"]), "probe": bool(r["probe"]), "cut": bool(r["cut"])}


def search_memory(con):
    """(memory, weights) for the planner: where each phrase goes on, and how key_score moves it in the queue."""
    rows, last = phrase_rows(con)
    typical = typical_rate(last)
    newest = {}
    for row in rows:
        newest[row["keyword"]] = row
    memory = {k: cursor_after(visit_of(r)) for k, r in newest.items()}
    return memory, {k: weight_of(key_score(t, typical)) for k, t in last.items()}


def growth(history, to):
    """Videos a day in the last 14 days over the 14 before, for the windows of a known size that ended by `to`
    (history: [(window_to, core, days)] of the phrase, probe left out); "" when a period has under 10 days or the two
    have under 30 videos."""
    recent = [(n, d) for t, n, d in history if to - timedelta(days=14) < t <= to]
    before = [(n, d) for t, n, d in history if to - timedelta(days=28) < t <= to - timedelta(days=14)]
    d1, d2 = sum(d for _, d in before), sum(d for _, d in recent)
    n1, n2 = sum(n for n, _ in before), sum(n for n, _ in recent)
    if d1 < 10 or d2 < 10 or n1 + n2 < 30:
        return ""
    return 99.0 if n1 == 0 else round(min(99.0, (n2 / d2) / (n1 / d1)), 1)


def phrase_sheet_of(con):
    """The tab «Фразы» as write_xlsx and push_sheets take a sheet: (name, widths, [head, *rows]). The block of the newest run
    lists every phrase visited in the last ACTIVE_DAYS days: the ones not searched in that run with "Поисков в запуске" 0."""
    rows, last = phrase_rows(con)
    typical = typical_rate(last)
    history, cells, last_to = defaultdict(list), {}, {}
    for row in rows:
        t, to = row["t"], datetime.fromisoformat(row["window_to"])
        if row["core"] is not None and not row["probe"] and row["days"] > 0:
            history[row["keyword"]].append((to, row["core"], row["days"]))
        last_to[row["keyword"]] = to
        score = key_score(t, typical)
        arch = bool(row["arch"])
        end = "да" if row["exhausted"] else ("по теме" if row["core"] is not None else "нет")
        luck = row["arch_luck"] if arch and row["arch_luck"] is not None else 1.0       # chance by luck, 1.0 when no flag
        cells[(row["run_at"], row["keyword"])] = {"arch": arch, "luck": luck, "score": score, "left": [
            t["searches"], t["found"], t["views_n"], round(t["views_sum"] / t["views_n"]) if t["views_n"] else None,
            round(t["ratio_sum"] / t["ratio_n"], 2) if t["ratio_n"] else None, round(score, 2)], "right": [
            row["searches"], label(row["window_from"]), label(row["window_to"]), end,
            round(row["core"] / row["days"], 1) if row["core"] is not None and row["days"] > 0 else None,
            round(row["new_anomalies"] or 0, 2), round(row["crawl_anomalies"] or 0, 2),
            "да (случайно в %.0f%%)" % (100 * luck) if arch else "",
            growth(history[row["keyword"]], to)]}
    con.row_factory = sqlite3.Row
    newest = (con.execute("SELECT MAX(run_at) FROM funnel").fetchone() or [None])[0]
    added = {k: label(first)[:10] for k, first in con.execute("SELECT keyword, MIN(run_at) FROM funnel GROUP BY keyword")}
    out = []
    if newest:
        for r in con.execute("SELECT * FROM funnel ORDER BY run_at DESC, keyword"):
            c = cells.get((r["run_at"], r["keyword"]))
            out.append((r["run_at"], bool(c and c["arch"]), c["score"] if c else 0.0, r["keyword"], c["luck"] if c else 1.0,
                        [label(r["run_at"]), r["keyword"], added[r["keyword"]], *(c["left"] if c else [None] * 6), r["found"], r["blacklisted"],
                         r["ta"], r["live_or_bad"], r["too_short"], r["qualified"], r["channels"], r["anomalies"],
                         "да" if r["cut"] else "", *(c["right"] if c else [None] * 9)]))
        visited = {x[3] for x in out if x[0] == newest}
        active_since = (datetime.fromisoformat(newest) - timedelta(days=ACTIVE_DAYS)).isoformat(timespec="seconds")
        for keyword, t in last.items():
            if keyword not in visited and t["run_at"] >= active_since:
                score = key_score(t, typical)
                out.append((newest, False, score, keyword, 1.0,
                            [label(newest), keyword, added.get(keyword), t["searches"], t["found"], t["views_n"],
                             round(t["views_sum"] / t["views_n"]) if t["views_n"] else None,
                             round(t["ratio_sum"] / t["ratio_n"], 2) if t["ratio_n"] else None, round(score, 2),
                             *[None] * 9, 0, None, None, "", None, None, None, "", growth(history[keyword], last_to[keyword])]))
    out.sort(key=lambda x: x[3])                                       # phrase, then the keys below (each sort is stable)
    out.sort(key=lambda x: -x[2])                                      # key_score, the big first
    out.sort(key=lambda x: x[4])                                       # the least likely by luck first (1.0 for the rest)
    out.sort(key=lambda x: not x[1])                                   # archanomalies first
    out.sort(key=lambda x: x[0], reverse=True)                         # newest run first
    return ("Фразы", PHRASE_WIDTHS, [PHRASE_HEAD, *(x[5] for x in out)])


def scorecard(con):
    """Lines for finder.log after every run: what the owner reads after a week and after a month."""
    rows, last = phrase_rows(con)
    if not rows:
        return []
    now = datetime.fromisoformat(rows[-1]["run_at"])
    age = lambda r: (now - datetime.fromisoformat(r["run_at"])).total_seconds() / 86400
    finds = lambda part: sum((r["new_anomalies"] or 0) + (r["crawl_anomalies"] or 0) for r in part)
    per100 = lambda part: 100 * finds(part) / max(1, sum(r["searches"] for r in part))      # per 100 searches
    per1000 = lambda part: 1000 * finds(part) / max(1, sum(r["found"] for r in part))        # per 1000 videos read
    regular = [r for r in rows if not r["probe"]]                      # the probe is a one-off stock of 30 days
    week, before = [r for r in regular if age(r) < 7], [r for r in regular if 7 <= age(r) < 14]
    lines = ["Итоги 1. Новых аномалий (поиск и обход, без проб): последние 7 суток %.0f, на 100 поисков %.1f (поисков %d); "
             "7 суток до них %.0f, на 100 поисков %.1f (поисков %d)" % (
                 finds(week), per100(week), sum(r["searches"] for r in week),
                 finds(before), per100(before), sum(r["searches"] for r in before))]
    rate = lambda r: last[r["keyword"]]["ex_found"] / last[r["keyword"]]["ex_days"] if last[r["keyword"]]["ex_days"] else None
    month = [r for r in regular if age(r) < 28]
    narrow = [r for r in month if rate(r) is not None and rate(r) <= NARROW_PER_DAY]
    wide = [r for r in month if r not in narrow]
    lines.append("Итоги 2. За 28 суток, узкие фразы (до %d видео в сутки) против остальных: новых аномалий на 1000 прочитанных видео "
                 "%.1f против %.1f; на 100 поисков %.1f против %.1f; находок всего %.0f против %.0f" % (
                     NARROW_PER_DAY, per1000(narrow), per1000(wide), per100(narrow), per100(wide), finds(narrow), finds(wide)))
    recent = [r for r in rows if age(r) < 7]
    by_topic = [r for r in recent if r["core"] is not None and not r["exhausted"]]
    newest_row = {}
    for r in rows:
        newest_row[r["keyword"]] = r
    end_now = now - timedelta(hours=INDEX_LAG_HOURS)
    behind = []                                                         # phrases more than a day overdue (a sampled one is never behind)
    for k, r in newest_row.items():
        m = cursor_after(visit_of(r))
        late = (end_now - m["cursor"]).total_seconds() / 86400 - m["length"]
        if age(r) < ACTIVE_DAYS and not m["wide"] and late > 1.0:
            behind.append((late, k))
    behind.sort()
    lines.append("Итоги 3. Окна за 7 суток (%d): кончились по словам Google %d; по теме, оценка %d; выборка (окно в сутки не дочитано) %d; "
                 "недочитано и взято заново %d; пропущено суток (пауза дольше %d суток) %.1f; отстают больше чем на сутки: %d фраз%s" % (
                     len(recent), sum(1 for r in recent if r["exhausted"]), len(by_topic),
                     sum(1 for r in recent if r["core"] is None and not r["probe"] and 0 < r["days"] <= SPLIT_DAYS),
                     sum(1 for r in recent if not r["exhausted"] and not r["probe"] and r["days"] > SPLIT_DAYS and r["core"] is None),
                     MAX_LAG_DAYS, sum(r["let_go"] or 0 for r in recent), len(behind),
                     "; больше всех %s, на %.0f" % (behind[-1][1], behind[-1][0]) if behind else ""))
    small = [r for r in rows if age(r) < 28 and r["core"] is not None and r["days"] > 0 and r["core"] <= SMALL_VIDEOS
             and r["core"] / r["days"] <= SMALL_PER_DAY]
    flags = sum(1 for r in small if r["arch"])
    lines.append("Итоги 4. Малых выдач за 28 суток %d, из них со свежей аномалией %d, архианомалий %d (%.0f%% малых)" % (
        len(small), sum(1 for r in small if (r["core_fresh"] or 0) >= 1), flags, 100 * flags / max(1, len(small))))
    latest = [r for r in rows if r["run_at"] == rows[-1]["run_at"] and r["found"]]
    share = [r["on_topic"] / r["found"] for r in latest if r["on_topic"] is not None]
    if share:
        low = sorted(latest, key=lambda r: r["on_topic"] / r["found"])[:3]
        lines.append("Итоги 5. В этом запуске все слова фразы есть у %.0f%% найденных видео; меньше всего у: %s" % (
            100 * sum(r["on_topic"] for r in latest) / sum(r["found"] for r in latest),
            ", ".join("%s (%.0f%%)" % (r["keyword"], 100 * r["on_topic"] / r["found"]) for r in low)))
    cut_run = (now - timedelta(days=14)).isoformat(timespec="seconds")
    _, old_last = phrase_rows(con, until=cut_run)
    old_typical = typical_rate(old_last)
    scores = sorted(((key_score(t, old_typical), k) for k, t in old_last.items()), reverse=True)
    third = len(scores) // 3
    if third >= 3:
        top, bottom = {k for _, k in scores[:third]}, {k for _, k in scores[-third:]}
        after = [r for r in regular if r["run_at"] > cut_run]
        a, b = [r for r in after if r["keyword"] in top], [r for r in after if r["keyword"] in bottom]
        lines.append("Итоги 6. key_score на %s: за следующие 14 суток верхняя треть фраз (%d) дала %.1f, нижняя (%d) %.1f новых аномалий "
                     "на 1000 прочитанных видео; находок в обеих третях %.0f (меньше 30 - вывода нет)" % (
                         cut_run[:10], third, per1000(a), third, per1000(b), finds(a) + finds(b)))
    grown, crawl = channel_lines(con, now)
    if grown:
        lines.append("Итоги 7. Каналы-находки, впервые увиденные 14-28 суток назад: %d; у %d подписчиков стало больше на 30%% и более; "
                     "без «*» при первой встрече %d" % grown)
    if crawl:
        lines.append("Итоги 8. Каналы-находки за 28 суток, впервые увиденные: поиском %d, обходом %d (доля обхода %.0f%%)" % crawl)
    deep = [r for r in rows if age(r) < 28 and not r["exhausted"] and not r["cut"] and r["searches"] >= 2 and r["head_found"] is not None]
    if deep:
        head, tail = sum(r["head_found"] for r in deep), sum(r["found"] - r["head_found"] for r in deep)
        head_new, tail_new = sum(r["head_new"] or 0 for r in deep), sum(r["deep_new"] or 0 for r in deep)
        lines.append("Итоги 9. Выдачи, не прочитанные до конца, за 28 суток (%d окон): первая страница: видео %d, новых аномалий %d (%.1f на 1000); "
                     "вторая и дальше: видео %d, новых аномалий %d (%.1f на 1000)" % (
                         len(deep), head, head_new, 1000 * head_new / max(1, head), tail, tail_new, 1000 * tail_new / max(1, tail)))
    return lines


def channel_lines(con, now):
    """(grown, crawl) for Итоги 7 and 8, each None when there is nothing to say.
    grown: (channels first seen 14 to 28 days ago and seen again, how many have 30 % more subscribers in their newest snapshot,
    how many had no «*» in the first: subscribers not above the top video's views). crawl: (found by search, found by the walk,
    the walk's share in %) among the channels first seen in the last 28 days."""
    first = {}
    for run_at, channel_id, subs, top_views, source in con.execute(
            "SELECT run_at, channel_id, subs, top_views, source FROM snapshots ORDER BY run_at"):
        if channel_id in first:
            first[channel_id][3:5] = [run_at, subs]
        else:
            first[channel_id] = [run_at, subs, top_views is None or top_views >= subs, run_at, subs, source or FROM_SEARCH]
    day = lambda n: (now - timedelta(days=n)).isoformat(timespec="seconds")
    mine = [v for v in first.values() if day(28) <= v[0] <= day(14) and v[3] > v[0]]
    grown = (len(mine), sum(1 for v in mine if v[4] >= 1.3 * v[1]), sum(1 for v in mine if v[2])) if mine else None
    recent = [v for v in first.values() if v[0] >= day(28)]
    walked = sum(1 for v in recent if v[5] != FROM_SEARCH)
    crawl = (len(recent) - walked, walked, 100 * walked / len(recent)) if recent else None
    return grown, crawl

FUNNEL_COLUMNS = ("run_at", "keyword", "found", "blacklisted", "ta", "live_or_bad", "too_short", "qualified", "channels", "anomalies",
                  "cut", "searches", "window_from", "window_to", "probe", "exhausted", "let_go", "on_topic",
                  "views_n", "views_sum", "ratio_n", "ratio_sum", "new_anomalies", "crawl_anomalies",
                  "core", "core_anomalies", "core_fresh", "arch", "arch_luck", "head_found", "head_new", "deep_new")
STOP_WORDS = {"and", "the", "you", "your", "for", "with", "playlist", "music", "song", "songs", "mix"}   # a video need not hold these
TAIL_N, TAIL_HITS = 20, 1      # a visit's relevant results have run out when at most 1 of its last 20 holds the phrase's words


def phrase_words(keyword):
    """The words a video about the phrase should hold: letters and digits, 3 or more of them, not in STOP_WORDS."""
    words = re.findall(r"[^\W_]+", keyword.casefold())
    return [w for w in words if len(w) > 2 and w not in STOP_WORDS] or words


def holds_words(text, words):
    """True when the text has every one of the words (as parts of words: "guitar" is in "guitars")."""
    return all(w in text for w in words)


def topic_end(hits):
    """hits: for the results of one visit, in the order Google gave them, True where the video holds the phrase's words.
    When Google did not say the result set ended, this estimates it: the number of such videos if the relevant ones seem to
    have run out (at least 2 x TAIL_N results, at least one hit, at most TAIL_HITS hits among the last TAIL_N); else None."""
    if len(hits) < 2 * TAIL_N or not any(hits) or sum(hits[-TAIL_N:]) > TAIL_HITS:
        return None
    return sum(hits)


def funnel_rows(now, found_by, windows, stage, videos, big_ids, anomaly_ids, known, stopped, let_go, tables, prior):
    """(rows, views, flagged) for the INSERTs. rows: one tuple per phrase (the FUNNEL_COLUMNS), views: (run_at, video_id, age, views,
    full) tuples, flagged: {phrase: chance} of the archanomalies. `videos`: classify_videos' dicts after the black-list and TA
    passes ("bucket", "channel_id", "published_at", "views", "text"); `tables`: {1: the norms of videos read in windows that
    ended, 0: of sampled ones}; `prior`: (anomaly channels, videos) of the visits of the last 30 days in earlier runs.
    stage["head"][phrase]: how many of its videos the first page gave (the rest came from later pages)."""
    run_at = now.isoformat(timespec="seconds")
    facts, finders = {}, {}
    for keyword, ids in found_by.items():
        got = [videos.get(i, {"bucket": "live_or_bad"}) for i in ids]
        channels = {v["channel_id"] for v in got if v["bucket"] == "qualified"} & big_ids
        taken_back = bool(channels & stopped)                         # the channel check stopped before one of its channels
        ended = keyword in stage["exhausted"]
        words = phrase_words(keyword)
        hits = ["text" in v and holds_words(v["text"], words) for v in got]               # in the order Google gave them
        core = None if taken_back or keyword in stage["cut"] else (len(got) if ended else topic_end(hits))
        inside = {v["channel_id"] for v, h in zip(got, hits) if v["bucket"] == "qualified" and (ended or h)} & big_ids
        head = stage["head"].get(keyword, len(got))
        new = lambda part: {v["channel_id"] for v in part if v["bucket"] == "qualified"} & big_ids & (anomaly_ids - set(known))
        facts[keyword] = {"got": got, "channels": channels, "taken_back": taken_back, "hits": hits, "core": core,
                          "inside": inside & anomaly_ids if core is not None else set(),
                          "head": head, "head_new": new(got[:head]), "deep_new": new(got[head:]) - new(got[:head])}
        for channel in channels & (anomaly_ids - set(known)):
            finders.setdefault(channel, []).append(keyword)           # a new anomaly: every phrase that led to it
    credit = Counter()
    for channel, keywords in finders.items():
        for keyword in keywords:
            credit[keyword] += 1 / len(keywords)                      # shared equally: the order of the plan gives no one more
    base = arch_base(prior[0] + sum(len(f["inside"]) for f in facts.values()),
                       prior[1] + sum(f["core"] or 0 for f in facts.values()))
    rows, views, flagged = [], {}, {}
    for keyword, ids in found_by.items():
        f = facts[keyword]
        got, channels, taken_back, core = f["got"], f["channels"], f["taken_back"], f["core"]
        buckets = [v["bucket"] for v in got]
        start, stop, probe = windows[keyword]
        if taken_back and probe:
            continue                                                  # a probe that is not done leaves no row: it is made again
        if taken_back:
            stop = start                                              # the window is not done: it is searched again
        full = int(keyword in stage["exhausted"])
        days = (stop - start).total_seconds() / 86400
        fresh = len(f["inside"] - set(known))
        arch, luck = is_archanomaly(core, days, len(f["inside"]), fresh, base)
        if arch:
            flagged[keyword] = luck
        figures = [0, 0, 0, 0.0]                                      # videos with views, their views, videos with a norm, their ratios
        for v in got:
            if v["bucket"] != "qualified" or v.get("views") is None or v.get("published_at") is None or taken_back:
                continue
            age = max(0.0, (now - v["published_at"]).total_seconds() / 86400)
            figures[0] += 1
            figures[1] += v["views"]
            if (r := ratio(age, v["views"], tables[full])) is not None:
                figures[2] += 1
                figures[3] += r
        rows.append((run_at, keyword, len(ids), buckets.count("blacklisted"), buckets.count("ta"), buckets.count("live_or_bad"),
                     buckets.count("too_short"), buckets.count("qualified"), len(channels), len(channels & anomaly_ids),
                     int(keyword in stage["cut"]), stage["pages"][keyword], start.isoformat(timespec="seconds"),
                     stop.isoformat(timespec="seconds"), int(probe), int(full and not taken_back),
                     let_go.get(keyword, 0.0), sum(f["hits"]), *figures,
                     round(credit[keyword], 4), 0.0, core, len(f["inside"]) if core is not None else None,
                     fresh if core is not None else None, int(arch), round(luck, 4) if arch else None,
                     *((f["head"], len(f["head_new"]), len(f["deep_new"])) if not taken_back else (None, None, None))))
        if not taken_back:
            for i, v in zip(ids, got):
                if v["bucket"] == "qualified" and v.get("views") is not None and v.get("published_at") is not None:
                    old = views.get(i)
                    views[i] = (run_at, i, max(0.0, (now - v["published_at"]).total_seconds() / 86400), v["views"],
                                max(full, old[4] if old else 0))
    return rows, list(views.values()), flagged
