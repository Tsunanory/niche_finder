"""One line for the cloud's watchdog reply: what is left of the quota day, from the run's quota_ledger.json (finder.py
count_quota). Only the cloud's own count: the Google console is the last word. `python3 quota_line.py` prints the line."""
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

LEDGER = Path(__file__).resolve().parents[2] / "niche_finder_run" / "quota_ledger.json"
PACIFIC = ZoneInfo("America/Los_Angeles")  # Google refills the quota at midnight Pacific time
NONE = "Квота: счёта облака ещё нет"


def pacific_day(now: datetime) -> str:
    return now.astimezone(PACIFIC).strftime("%Y-%m-%d")


def number(value, default: int) -> int:
    """A whole number of the ledger; anything else (a hand-edited file) is the default."""
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def left(ledger: dict, bucket: str, limit_name: str, default: int) -> str:
    """`12 из 100`; a bucket Google refused is 0, with the count it ended on."""
    limit = number(ledger.get(limit_name), default)
    if bucket + "_over" in ledger:
        return "0 из %d (Google отказал после %d)" % (limit, number(ledger[bucket + "_over"], 0))
    return "%d из %d" % (max(0, limit - number(ledger.get(bucket), 0)), limit)


def line(ledger, now: datetime) -> str:
    if not isinstance(ledger, dict) or not ledger:
        return NONE
    if ledger.get("day") != pacific_day(now):  # nothing was spent since the last midnight
        ledger = {key: value for key, value in ledger.items() if key in ("search_limit", "unit_limit")}
    midnight = now.astimezone(PACIFIC).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    hours = math.ceil((midnight.astimezone(timezone.utc) - now.astimezone(timezone.utc)).total_seconds() / 3600)
    return "Квота (счёт облака), осталось: поисков %s, единиц %s; сброс через %d ч" % (
        left(ledger, "search", "search_limit", 100), left(ledger, "units", "unit_limit", 10000), hours)


def report(now: datetime) -> str:
    try:
        return line(json.loads(LEDGER.read_text(encoding="utf-8")), now)
    except (OSError, ValueError):
        return NONE


if __name__ == "__main__":
    print(report(datetime.now(timezone.utc)))
