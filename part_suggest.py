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

    return [(run_at, term, channel_id, int(channel_id in anomaly_ids))
            for term in sorted(seeded)
            for channel_id in sorted(by_channel)
            if term in by_channel[channel_id]]
