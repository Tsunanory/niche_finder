"""Database-side search-cursor draft extracted from the arena spec."""
from spec_reference import *  # TEMPORARY: names this part does not own (cursor_after, key_score, weight_of, growth, constants); the integrator deletes this line
import finder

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

VIDEO_VIEWS_SQL = """CREATE TABLE IF NOT EXISTS video_views (run_at TEXT NOT NULL, video_id TEXT NOT NULL, age REAL NOT NULL, views INTEGER NOT NULL,
  full INTEGER NOT NULL, PRIMARY KEY (run_at, video_id));"""

def prepare_v5(con):
    """Add the cursor schema to a base database, keeping existing rows."""
    finder.prepare(con)
    have = {r[1] for r in con.execute("PRAGMA table_info(funnel)")}
    for column, kind in FUNNEL_V5:
        if column not in have:
            con.execute("ALTER TABLE funnel ADD COLUMN %s %s" % (column, kind))
    con.execute(VIDEO_VIEWS_SQL)

def fresh_totals():
    return {"run_at": "", "searches": 0, "found": 0, "views_n": 0, "views_sum": 0, "ratio_n": 0, "ratio_sum": 0.0,
            "ex_found": 0, "ex_days": 0.0, "best": 0.0}

def phrase_rows(con, until=None):
    """(rows, last). rows: one dict per visit of the funnel (rows of before this version have no window and are left out),
    oldest first, each with "days" and "t", the running totals of its phrase up to and including the visit.
    last: {keyword: totals after its last visit}. `until`: only visits at or before this run_at.
    A visit whose result set is known to be complete (row["core"] is not None) feeds ex_found / ex_days, the phrase's rate."""
    # ponytail: full scan of funnel per call, ~18k rows/year; add a run_at index or a cache when a run takes >2 s here
    con.row_factory = sqlite3.Row
    sql = "SELECT * FROM funnel WHERE window_from IS NOT NULL AND window_to IS NOT NULL" + ("" if until is None else " AND run_at <= ?")
    total, rows = defaultdict(fresh_totals), []
    for r in con.execute(sql + " ORDER BY run_at, keyword", () if until is None else (until,)):
        row = dict(r)
        row["searches"] = row["searches"] or 0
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
    phrase_dates = {k: (first, latest) for k, first, latest in con.execute(
        "SELECT keyword, MIN(run_at), MAX(run_at) FROM funnel GROUP BY keyword")}
    added = {k: label(first)[:10] for k, (first, _) in phrase_dates.items()}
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
        for keyword, (_, latest) in phrase_dates.items():
            if keyword not in visited and latest >= active_since:
                t = last.get(keyword, fresh_totals())
                score = key_score(t, typical)
                out.append((newest, False, score, keyword, 1.0,
                            [label(newest), keyword, added.get(keyword), t["searches"], t["found"], t["views_n"],
                             round(t["views_sum"] / t["views_n"]) if t["views_n"] else None,
                             round(t["ratio_sum"] / t["ratio_n"], 2) if t["ratio_n"] else None, round(score, 2),
                             *[None] * 9, 0, None, None, "", None, None, None, "",
                             growth(history[keyword], last_to.get(keyword, datetime.fromisoformat(latest)))]))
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
    latest = [r for r in rows if r["run_at"] == rows[-1]["run_at"] and r["found"] and r["on_topic"] is not None]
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
