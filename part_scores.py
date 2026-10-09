"""Scoring and per-run funnel rows for the search cursor."""

from spec_reference import *  # TEMPORARY: names this part does not own; the integrator deletes this line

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
    if k <= 0:
        return 1.0
    return min(1.0, max(0.0, sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))))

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

FUNNEL_COLUMNS = ("run_at", "keyword", "found", "blacklisted", "ta", "live_or_bad", "too_short", "qualified", "channels", "anomalies",
                  "cut", "searches", "window_from", "window_to", "probe", "exhausted", "let_go", "on_topic",
                  "views_n", "views_sum", "ratio_n", "ratio_sum", "new_anomalies", "crawl_anomalies",
                  "core", "core_anomalies", "core_fresh", "arch", "arch_luck", "head_found", "head_new", "deep_new")

STOP_WORDS = {"and", "the", "you", "your", "for", "with", "playlist", "music", "song", "songs", "mix"}   # a video need not hold these

TAIL_N, TAIL_HITS = 20, 1      # a visit's relevant results have run out when at most 1 of its last 20 holds the phrase's words

def phrase_words(keyword):
    """The words a video about the phrase should hold: letters and digits, 3 or more of them, not in STOP_WORDS."""
    words = re.findall(r"[^\W_]+", keyword.casefold())
    return [w for w in words if len(w) > 2 and w not in STOP_WORDS]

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
        hits = [bool(words) and "text" in v and holds_words(v["text"], words) for v in got]  # in the order Google gave them
        topic_size = topic_end(hits) if all("text" in v for v in got) else None
        core = None if taken_back or keyword in stage["cut"] else (len(got) if ended else topic_size)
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
            if v["bucket"] != "qualified" or v.get("views") is None or taken_back:
                continue
            figures[0] += 1
            figures[1] += v["views"]
            if v.get("published_at") is None:
                continue
            age = max(0.0, (now - v["published_at"]).total_seconds() / 86400)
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
