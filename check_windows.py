"""Manually compare one multi-day YouTube search with its daily searches."""

import argparse
from datetime import datetime, timedelta, timezone

import finder


# ponytail: phrases given by hand; add --from-db window picking when needed


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Compare one search window with its daily searches.")
    parser.add_argument("--phrase", action="append", required=True)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--end-days-ago", type=int, default=2)
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--max-searches", type=int, default=40)
    return parser.parse_args(argv)


def main(argv=None, now=None):
    args = parse_args(argv)
    if now is None:
        now = datetime.now(timezone.utc)
    end = now.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    end -= timedelta(days=args.end_days_ago)
    start = end - timedelta(days=args.days)
    expected = len(args.phrase) * (1 + args.days)
    worst = expected * 5

    print("План проверки окон:")
    for phrase in args.phrase:
        print("- %s: %s .. %s; дней %d; ожидается %d поисков, максимум %d вызовов." % (
            phrase, start.date(), end.date(), args.days, 1 + args.days, 5 * (1 + args.days)))
    print("Всего: %d ожидаемых поисков; максимум %d вызовов; лимит запуска %d." % (
        expected, worst, args.max_searches))
    if not args.yes:
        print("Без --yes API не вызываю.")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
