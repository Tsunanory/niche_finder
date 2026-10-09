import unicodedata


SUGGEST_TOP = 20
SUGGEST_MIN_CHANNELS = 2
SUGGEST_DAYS = 14
SUGGEST_KEEP_DAYS = 30
SUGGEST_SQL = "CREATE TABLE IF NOT EXISTS suggest_hits (run_at TEXT NOT NULL, term TEXT NOT NULL, channel_id TEXT NOT NULL, anomaly INTEGER NOT NULL, PRIMARY KEY (run_at, term, channel_id))"
SUGGEST_HEAD = ["Подсказка", "Дата добавления", "Аномальных каналов", "Всех каналов", "Доля аномальных", "Пример канала"]
SUGGEST_WIDTHS = [32, 14, 18, 13, 15, 45]

_STOP_WORDS = frozenset((
    "music mix playlist songs song best top new full album hour hours hr live official video audio relaxing relax "
    "chill sleep study background vibes feat ft the and of for with to in a you your my"
).split())


def _clean_tag(value: str) -> str:
    value = " ".join(value.split()).casefold()
    while value and (value[0].isspace() or unicodedata.category(value[0]).startswith("P")):
        value = value[1:]
    while value and (value[-1].isspace() or unicodedata.category(value[-1]).startswith("P")):
        value = value[:-1]
    return " ".join(value.split())


# ponytail: tags only; add title n-grams when too few videos carry tags
def candidate_terms(video: dict) -> set[str]:
    """Return usable normalized tags from one video."""
    channel_title = _clean_tag(video.get("channel_title") or "")
    terms = set()
    for raw in video.get("tags") or []:
        if not isinstance(raw, str):
            continue
        term = _clean_tag(raw)
        words = term.split()
        if (not 3 <= len(term) <= 40 or not 1 <= len(words) <= 4
                or set(words) <= _STOP_WORDS or term.isdigit() or term == channel_title):
            continue
        terms.add(term)
    return terms


def suggest_rows(videos: dict, anomaly_ids: set, run_at: str) -> list[tuple]:
    """Return one hit row per qualified channel and anomaly-seeded term."""
    by_channel = {}
    seeded = set()
    for video in videos.values():
        if video.get("bucket") != "qualified":
            continue
        channel_id = video["channel_id"]
        terms = candidate_terms(video)
        by_channel.setdefault(channel_id, set()).update(terms)
        if channel_id in anomaly_ids:
            seeded.update(terms)

    rows = [(run_at, term, channel_id, int(channel_id in anomaly_ids))
            for channel_id, terms in by_channel.items()
            for term in terms & seeded]
    return sorted(rows, key=lambda row: (row[1], row[2]))


def suggestions(con, now, phrases: list[str], blocked) -> list[dict]:
    """Summarize terms by distinct channels in the recent run window."""
    from datetime import timedelta

    from finder import label, stamp

    start = stamp(now - timedelta(days=SUGGEST_DAYS))
    keep_start = stamp(now - timedelta(days=SUGGEST_KEEP_DAYS))
    end = stamp(now)
    phrase_keys = [phrase.casefold() for phrase in phrases]
    rows = con.execute(
        "SELECT term, COUNT(DISTINCT CASE WHEN anomaly = 1 THEN channel_id END), "
        "COUNT(DISTINCT channel_id) FROM suggest_hits WHERE run_at >= ? AND run_at <= ? GROUP BY term",
        (start, end),
    )
    out = []
    for term, anomaly_channels, channels in rows:
        term = term.casefold()
        if any(term in phrase for phrase in phrase_keys) or blocked(term):
            continue
        if anomaly_channels < SUGGEST_MIN_CHANNELS:
            continue
        out.append({"term": term, "added": "", "anomaly_channels": anomaly_channels, "channels": channels,
                    "share": anomaly_channels / channels, "example_url": ""})
    out = sorted(out, key=lambda row: (-row["anomaly_channels"], -row["share"], row["term"]))[:SUGGEST_TOP]
    for row in out:
        first_run = con.execute(
            "SELECT MIN(run_at) FROM suggest_hits WHERE term = ? AND run_at >= ? AND run_at <= ?",
            (row["term"], keep_start, end),
        ).fetchone()[0]
        row["added"] = label(first_run)[:10] if first_run else ""
        snapshot = con.execute(
            "SELECT url FROM snapshots WHERE run_at <= ? AND channel_id IN ("
            "SELECT channel_id FROM suggest_hits WHERE term = ? AND anomaly = 1 AND run_at >= ? AND run_at <= ?) "
            "ORDER BY run_at DESC, channel_id LIMIT 1",
            (end, row["term"], start, end),
        ).fetchone()
        row["example_url"] = snapshot[0] if snapshot else ""
    return out


def suggest_sheet_of(con, now, phrases, blocked) -> tuple:
    """Build the suggestions tab rows and display widths."""
    rows = [[row["term"], row["added"], row["anomaly_channels"], row["channels"], f"{row['share']:.0%}",
             row["example_url"]]
            for row in suggestions(con, now, phrases, blocked)]
    return "Подсказки", SUGGEST_WIDTHS, [SUGGEST_HEAD, *rows]
