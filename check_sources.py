"""Manually try two ways to find young channels without a video phrase: `channels` (search.list type=channel, which
SPENDS the search quota) and `chart` (videos.list chart=mostPopular, which does not). Prints what each one finds."""

import argparse
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError

import finder
from check_windows import load_api_key

BASELINE = 1.3  # new anomalies per first page of a video search (65 over 51 pages, "Итоги" of 2026-10-09)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Проба источников молодых каналов: поиск каналов и музыкальный чарт.")
    parser.add_argument("mode", choices=("channels", "chart"))
    parser.add_argument("--phrase", action="append", default=[])
    parser.add_argument("--order", choices=("relevance", "viewCount", "date"), default="viewCount")
    parser.add_argument("--pages", type=int, default=2)
    parser.add_argument("--region", default="US")
    parser.add_argument("--max-searches", type=int, default=6)
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    if args.mode == "channels" and not 1 <= len(args.phrase) <= 4:
        parser.error("для channels нужно от одной до четырёх --phrase")
    if not 1 <= args.pages <= 5:
        parser.error("--pages должно быть от 1 до 5")
    if not 1 <= args.max_searches <= 100:
        parser.error("--max-searches должно быть от 1 до 100")
    return args


def known_channels():
    """Ids of the channels the database already holds (anomalies and the crawl's table); empty if it cannot be read."""
    path = finder.BASE / "finder.db"
    if not path.exists():
        return set()
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as con:
            return {cid for table in ("snapshots", "crawled") for (cid,) in con.execute("SELECT channel_id FROM " + table)}
    except sqlite3.Error:
        return set()


def stopped(err):
    """("quota" or "error", the API's reason) for an error that ends the script; closes the error's body."""
    kind, reason = ("quota" if finder.is_refusal(err) else "error"), finder.error_reason(err)
    if isinstance(err, HTTPError):
        err.close()
    return kind, reason


def channel_page(phrase, after, order, token=None):
    """([(channel id, the creation date the search gives)], next token): one search.list page of channels created after `after`."""
    params = {"part": "snippet", "type": "channel", "q": phrase, "order": order, "maxResults": 50,
              "publishedAfter": after.astimezone(timezone.utc).strftime(finder.API_TIME),
              "relevanceLanguage": "en"}  # no regionCode: whatever it does to channels, it must not become a country filter
    if token:
        params["pageToken"] = token
    response = finder.api("search", **params)
    found = []
    for item in response.get("items", []):
        try:
            found.append((str(item["id"]["channelId"]), finder.utc(item["snippet"]["publishedAt"])))
        except finder.BAD_ITEM:
            continue
    return found, response.get("nextPageToken")


def chart_page(region, token=None):
    """([(channel id, seconds)], next token): one page of the music chart of a region."""
    params = {"part": "snippet,contentDetails", "chart": "mostPopular", "videoCategoryId": finder.MUSIC_CATEGORY,
              "regionCode": region, "maxResults": 50}
    if token:
        params["pageToken"] = token
    response = finder.api("videos", **params)
    found = []
    for item in response.get("items", []):
        try:
            found.append((str(item["snippet"]["channelId"]), finder.parse_duration(item["contentDetails"]["duration"])))
        except finder.BAD_ITEM:
            continue
    return found, response.get("nextPageToken")


def anomalies_of(ids, cutoff, young_only=False):
    """(big channels, anomalies among them): channels.list for the ids, then the finder's own check of each big channel."""
    big, _ = finder.big_channels(list(ids))
    if young_only:
        big = [ch for ch in big if ch["created"] > cutoff]
    found = []
    for ch in big:
        result = finder.check_channel(ch, cutoff, finder.NO_TA, [])
        if result and "views" in result.get("top", {}):
            found.append(ch)
    return big, found


def show(anomalies, now):
    """The first few anomalies, to open and look at."""
    for ch in list(anomalies.values() if isinstance(anomalies, dict) else anomalies)[:5]:
        print("  %s, подписчиков %d, возраст %d дн." % (ch["url"], ch["subs"], finder.age_days(ch["created"], now)))


def try_channels(args, now):
    cutoff, known = now - timedelta(days=finder.MAX_AGE_DAYS), known_channels()
    searches, seen, big_all, anomalies = 0, {}, {}, {}
    stop = why = None
    for phrase in args.phrase:
        token = None
        for _ in range(args.pages):
            if searches >= args.max_searches:
                stop = "limit"
                break
            try:
                found, token = channel_page(phrase, cutoff, args.order, token)
                searches += 1  # only an answered search counts: a refused one spent nothing
                fresh = [(cid, at) for cid, at in found if cid not in seen]
                seen.update(fresh)
                big, hits = anomalies_of([cid for cid, _ in fresh], cutoff)
            except finder.NETWORK_ERRORS as err:
                stop, why = stopped(err)
                break
            big_all.update((ch["channel_id"], ch) for ch in big)
            anomalies.update((ch["channel_id"], ch) for ch in hits)
            print("%s, поиск %d: каналов %d (новых для проверки %d), 1000+ подписчиков %d, аномалий %d" % (
                phrase, searches, len(found), len(fresh), len(big), len(hits)))
            if not token:
                break
        if stop:
            break
    old = sum(1 for at in seen.values() if at is not None and at <= cutoff)
    same = sum(1 for cid, ch in big_all.items() if seen[cid] is not None and abs((seen[cid] - ch["created"]).total_seconds()) < 5)
    fresh_anomalies = [cid for cid in anomalies if cid not in known]
    print("Фильтр publishedAfter: каналов старше %d суток в ответе %d из %d; дата поиска совпала с датой создания у %d из %d крупных." % (
        finder.MAX_AGE_DAYS, old, len(seen), same, len(big_all)))
    print("Итог: поисков %d, каналов %d, с 1000+ подписчиков %d, аномалий %d, из них новых для базы %d." % (
        searches, len(seen), len(big_all), len(anomalies), len(fresh_anomalies)))
    show(anomalies, now)
    if searches:
        print("Новых аномалий на поиск: %.2f (обычный поиск видео даёт около %.1f на первую страницу)." % (
            len(fresh_anomalies) / searches, BASELINE))
    if stop == "limit":
        print("Достигнут лимит поиска (%d); итог неполный." % args.max_searches)
    elif stop == "quota":
        print("Квота поиска на сегодня израсходована (%s); итог неполный." % why)
    elif stop == "error":
        print("Ошибка API (%s); итог неполный." % why)
    if searches < 4:
        print("Мало данных: нужно хотя бы 4 поиска.")
    elif len(fresh_anomalies) / searches >= 0.75 * BASELINE:
        print("Вердикт: поиск каналов не хуже поиска видео; стоит добавить его отдельным проходом.")
    else:
        print("Вердикт: поиск каналов слабее поиска видео; поиски лучше тратить на фразы.")
    return 1 if stop in ("quota", "error") else 0


def try_chart(args, now):
    cutoff, token, videos, stop, why = now - timedelta(days=finder.MAX_AGE_DAYS), None, [], None, None
    young, hits = [], []
    try:
        for _ in range(args.pages):
            found, token = chart_page(args.region, token)
            videos += found
            if not token:
                break
        ids = list(dict.fromkeys(cid for cid, _ in videos))
        young, hits = anomalies_of(ids, cutoff, young_only=True) if ids else ([], [])
    except finder.NETWORK_ERRORS as err:
        stop, why = stopped(err)
    print("Чарт %s: видео %d, от %d минут %d, каналов %d, моложе %d суток с 1000+ подписчиков %d, аномалий %d." % (
        args.region, len(videos), finder.MIN_DURATION // 60, sum(seconds >= finder.MIN_DURATION for _, seconds in videos),
        len({cid for cid, _ in videos}), finder.MAX_AGE_DAYS, len(young), len(hits)))
    show(hits, now)
    if stop:
        print("Остановка: %s (%s); итог неполный." % (stop, why))
        return 1
    print("Вердикт: %s" % ("молодые каналы в чарте есть; его можно подключать." if young else
                           "чарт молодых каналов не несёт; в finder.py его не добавлять."))
    return 0


def main(argv=None, now=None):
    args = parse_args(argv)
    if now is None:
        now = datetime.now(timezone.utc)
    if args.mode == "channels":
        expected = len(args.phrase) * args.pages
        print("План: поиск каналов (type=channel), созданных за последние %d суток, порядок %s; фраз %d, страниц на фразу до %d, "
              "поисков не больше %d (лимит запуска %d); сверх того единицы других методов: 1 на 50 каналов и 2-3 на проверку крупного." % (
                  finder.MAX_AGE_DAYS, args.order, len(args.phrase), args.pages, min(expected, args.max_searches),
                  args.max_searches))
    else:
        print("План: музыкальный чарт региона %s, страниц до %d; поисков 0; единицы других методов: десятки." % (
            args.region, args.pages))
    if not args.yes:
        print("Без --yes API не вызываю.")
        return 0
    if not load_api_key():
        print("В .env не найден ключ YT_API_KEY; запросы не запущены.")
        return 1
    return (try_channels if args.mode == "channels" else try_chart)(args, now)


if __name__ == "__main__":
    raise SystemExit(main())
