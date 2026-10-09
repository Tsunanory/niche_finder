"""Manually compare one multi-day YouTube search with its daily searches."""

import argparse
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError

import finder


# ponytail: phrases given by hand; add --from-db window picking when needed


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Сравнить окно поиска с отдельными сутками.")
    parser.add_argument("--phrase", action="append", required=True)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--end-days-ago", type=int, default=2)
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--max-searches", type=int, default=40)
    args = parser.parse_args(argv)
    if len(args.phrase) > 4:
        parser.error("укажите не больше четырёх --phrase")
    if any(not phrase.strip() for phrase in args.phrase):
        parser.error("--phrase не может быть пустой")
    if args.days < 1:
        parser.error("--days должно быть положительным")
    if args.end_days_ago < 0:
        parser.error("--end-days-ago не может быть отрицательным")
    if not 1 <= args.max_searches <= 100:
        parser.error("--max-searches должно быть от 1 до 100")
    return args


def load_api_key():
    finder.API_KEY = ""
    try:
        for line in finder.read_lines(finder.BASE / ".env"):
            name, _, value = line.partition("=")
            if name.strip() == "YT_API_KEY":
                finder.API_KEY = value.strip(" '\"")
    except OSError:
        return False
    return bool(finder.API_KEY)


def read_query(keyword, start, stop, state):
    ids, token, total, status, attempted = set(), None, None, "unknown", False
    for page_number in range(finder.MAX_SEARCH_PAGES):
        if state["stop"]:
            break
        if state["used"] >= state["limit"]:
            state["stop"] = "limit"
            break
        params = {
            "part": "id", "type": "video", "videoDuration": "long", "order": "relevance",
            "maxResults": 50, "publishedAfter": finder.stamp(start),
            "publishedBefore": finder.stamp(stop), "q": keyword,
            "videoCategoryId": finder.MUSIC_CATEGORY, "regionCode": "US", "relevanceLanguage": "en",
        }
        if token:
            params["pageToken"] = token
        state["used"] += 1
        attempted = True
        try:
            response = finder.api("search", **params)
        except Exception as err:
            try:
                refused = finder.is_refusal(err)
            except Exception:
                refused = False
            if isinstance(err, HTTPError):
                err.close()
            state["stop"] = "quota" if refused else "error"
            return {"ids": ids, "total": total, "status": status, "attempted": attempted,
                    "error": state["stop"]}
        if page_number == 0:
            page_info = response.get("pageInfo")
            value = page_info.get("totalResults") if isinstance(page_info, dict) else None
            total = value if type(value) is int and value >= 0 else None
        items = response.get("items")
        for item in items if isinstance(items, list) else []:
            try:
                video_id = item["id"]["videoId"]
            except finder.BAD_ITEM:
                continue
            if isinstance(video_id, str) and video_id:
                ids.add(video_id)
        token = response.get("nextPageToken")
        if not token:
            status = "ended"
            break
    else:
        if attempted and token:
            status = "more"
    return {"ids": ids, "total": total, "status": status, "attempted": attempted}


def query_note(name, result):
    if not result["attempted"]:
        return "%s — не запускался" % name
    total = "неизвестно" if result["total"] is None else str(result["total"])
    ended = {"ended": "закончился сам", "more": "не закончился сам (после 5 страниц есть продолжение)",
             "unknown": "статус неизвестен (запрос прерван)"}[result["status"]]
    error = {"quota": "; отказ по квоте", "error": "; ошибка API"}.get(result.get("error"), "")
    return "%s: totalResults %s, фактически %d ID, %s%s" % (
        name, total, len(result["ids"]), ended, error)


def report(phrase, start, end, window, daily):
    daily_ids = set().union(*(query["ids"] for query in daily)) if daily else set()
    days = (end - start).days
    unstarted = days - sum(query["attempted"] for query in daily)
    complete = (window["status"] == "ended" and len(daily) == days
                and all(query["status"] == "ended" for query in daily))
    detail = [query_note("окно", window)]
    detail.extend(query_note("сутки %d" % (index + 1), query) for index, query in enumerate(daily))
    if unstarted:
        detail.append("суточных запросов не запущено %d/%d" % (unstarted, days))
    if complete:
        missed, extra = len(daily_ids - window["ids"]), len(window["ids"] - daily_ids)
        comparison = "окно потеряло %d, нашло лишних %d" % (missed, extra)
    else:
        missed = extra = None
        comparison = "сравнение неполное; потерю и лишние надёжно не оцениваю"
    print("%s: %s .. %s UTC; по суткам %d видео, целым окном %d; %s; %s" % (
        phrase, start.date(), end.date(), len(daily_ids), len(window["ids"]), comparison, "; ".join(detail)))
    return daily_ids, missed, extra, [window, *daily], complete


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
        print("- %s: %s .. %s UTC; дней %d; ожидается %d поисков, максимум %d вызовов." % (
            phrase, start.date(), end.date(), args.days, 1 + args.days, 5 * (1 + args.days)))
    print("Всего: %d ожидаемых поисков; максимум %d вызовов; лимит запуска %d." % (
        expected, worst, args.max_searches))
    if not args.yes:
        print("Без --yes API не вызываю.")
        return 0
    if not load_api_key():
        print("В .env не найден ключ YT_API_KEY; запросы не запущены.")
        return 1

    state = {"used": 0, "limit": args.max_searches, "stop": None}
    comparisons = []
    for phrase in args.phrase:
        window = read_query(phrase, start, end, state)
        daily = []
        for day in range(args.days):
            if state["stop"]:
                break
            daily.append(read_query(phrase, start + timedelta(days=day),
                                    start + timedelta(days=day + 1), state))
        comparisons.append(report(phrase, start, end, window, daily))
        if state["stop"]:
            break

    for phrase in args.phrase[len(comparisons):]:
        print("%s: %s .. %s UTC; запросы не запускались из-за остановки; суточных запросов не запущено %d/%d; "
              "сравнение неполное." % (phrase, start.date(), end.date(), args.days, args.days))

    if state["stop"] == "limit":
        print("Достигнут лимит поиска (%d попыток); отчёт частичный." % state["used"])
    elif state["stop"] == "quota":
        print("Квота поиска на сегодня израсходована; остановка, отчёт частичный.")
    elif state["stop"] == "error":
        print("Ошибка API; остановка, отчёт частичный.")

    complete = [item for item in comparisons if item[4]]
    total = sum(len(item[0]) for item in complete)
    missed = sum(item[1] for item in complete)
    extra = sum(item[2] for item in complete)
    has_incomplete = len(complete) != len(args.phrase)
    if complete:
        label = " по завершённым сравнениям" if has_incomplete else ""
        summary = "Сводка%s: окно потеряло %d из %d видео" % (label, missed, total)
        summary += " (%.1f%%)" % (100 * missed / total) if total else " (доля не считается при нуле видео)"
        print("%s; лишних нашло %d." % (summary, extra))
    else:
        print("Нет завершённых сравнений; потери надёжно не оцениваю.")
    if total < 100:
        print("Мало данных: по завершённым суткам набрано %d видео, нужно хотя бы 100." % total)
    elif has_incomplete:
        print("Вердикт не делаю: часть запрошенных сравнений неполна.")
    else:
        loss_percent = 100 * missed / total
        if loss_percent <= 10:
            print("Вердикт: потери в пределах 10%; нормально.")
        elif loss_percent <= 20:
            print("Вердикт: потери 10–20%; поставьте MAX_WINDOW_DAYS = 3 и повторите.")
        else:
            print("Вердикт: потери больше 20%; поставьте MAX_WINDOW_DAYS = 1.")
    small = [query for item in comparisons for query in item[3]
             if isinstance(query["total"], int) and query["total"] < 50]
    known_small = [query for query in small if query["status"] != "unknown"]
    unknown_small = len(small) - len(known_small)
    if small:
        ended_small = sum(query["status"] == "ended" for query in known_small)
        print("Малые запросы по оценке totalResults < 50: %d/%d закончились сами; неизвестен статус у %d "
              "(исключены)." % (ended_small, len(known_small), unknown_small))
    else:
        print("Малых запросов по оценке totalResults < 50 нет данных.")
    return 1 if state["stop"] in ("quota", "error") else 0


if __name__ == "__main__":
    raise SystemExit(main())
