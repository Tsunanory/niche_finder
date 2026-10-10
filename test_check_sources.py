from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import check_sources
import finder
from test_finder import NOW, FakeAPI, ago, channel, http_error, page, video


def young_hit(world, cid, subs, days, long_id):
    """A young channel with one 2 hour music upload: an anomaly."""
    world.channels[cid] = channel(cid, subs, "UU" + cid, video_count=1, created=ago(days))
    world.playlists[("UULF" + cid, None)] = page([ago(1)], ids=[long_id])
    world.videos[long_id] = video(long_id, cid, "PT2H", views=900, published=ago(1))


def channel_hit(cid, created):
    return {"id": {"kind": "youtube#channel", "channelId": cid}, "snippet": {"publishedAt": created, "channelId": cid}}


def run_script(args, fake_api, env_text="YT_API_KEY='test-key-do-not-print'\n"):
    out = StringIO()
    with TemporaryDirectory() as folder:
        base = Path(folder)
        (base / ".env").write_text(env_text, encoding="utf-8-sig")
        with patch.object(finder, "BASE", base), patch.object(finder, "API_KEY", ""), patch.object(finder, "PAUSE", 0), \
                patch.object(finder, "api", fake_api), redirect_stdout(out), redirect_stderr(StringIO()):
            status = check_sources.main(args, now=NOW)
    return status, out.getvalue()


class CheckSourcesTest(TestCase):
    def test_without_yes_prints_the_plan_and_calls_nothing(self):
        calls = []
        with TemporaryDirectory() as folder, patch.object(finder, "BASE", Path(folder)), \
                patch.object(finder, "api", lambda *a, **k: calls.append(a)), redirect_stdout(StringIO()) as out:
            status = check_sources.main(["channels", "--phrase", "music"], now=NOW)
            chart_status = check_sources.main(["chart"], now=NOW)
        self.assertEqual((status, chart_status, calls), (0, 0, []))
        self.assertIn("План", out.getvalue())
        self.assertIn("Без --yes API не вызываю.", out.getvalue())
        self.assertIn("поисков 0", out.getvalue())  # the chart plan: it spends no search

    def test_channels_asks_for_channels_created_in_the_last_ninety_days_and_counts_new_anomalies_per_search(self):
        world = FakeAPI(search={
            ("music", None): {"items": [channel_hit("C_a", ago(40)), channel_hit("C_small", ago(5)),
                                        channel_hit("C_old", ago(200))], "nextPageToken": "t2"},
            ("music", "t2"): {"items": [channel_hit("C_b", ago(20))]}})
        young_hit(world, "C_a", 2500, 40, "v_a")
        young_hit(world, "C_b", 1800, 20, "v_b")
        world.channels["C_small"] = channel("C_small", 500, "UU_small", created=ago(5))
        world.channels["C_old"] = channel("C_old", 9000, "UU_old", created=ago(200))
        world.playlists[("UULF_old", None)] = page([ago(150)])  # its first long video is old
        status, out = run_script(["channels", "--phrase", "music", "--yes"], world)
        searches = [p for ep, p in world.calls if ep == "search"]
        self.assertEqual(status, 0)
        self.assertEqual(len(searches), 2)
        self.assertEqual({k: searches[0][k] for k in ("part", "type", "q", "order", "maxResults", "publishedAfter")},
                         {"part": "snippet", "type": "channel", "q": "music", "order": "viewCount", "maxResults": 50,
                          "publishedAfter": "2026-07-09T03:00:00Z"})
        self.assertEqual(searches[1]["pageToken"], "t2")
        self.assertIn("music, поиск 1: каналов 3 (новых для проверки 3), 1000+ подписчиков 2, аномалий 1", out)
        self.assertIn("Фильтр publishedAfter: каналов старше 90 суток в ответе 1 из 4", out)
        self.assertIn("Итог: поисков 2, каналов 4, с 1000+ подписчиков 3, аномалий 2, из них новых для базы 2.", out)
        self.assertIn("Новых аномалий на поиск: 1.00", out)
        self.assertIn("Мало данных", out)  # two searches

    def test_the_search_limit_stops_the_script_and_a_spent_quota_is_reported(self):
        world = FakeAPI(search={("music", None): {"items": [], "nextPageToken": "t2"}})
        status, out = run_script(["channels", "--phrase", "music", "--pages", "3", "--max-searches", "1", "--yes"], world)
        self.assertEqual((status, [ep for ep, _ in world.calls]), (0, ["search"]))
        self.assertIn("Достигнут лимит поиска (1)", out)
        refused = FakeAPI(search={("music", None): ("error", 429, "rateLimitExceeded")})
        status, out = run_script(["channels", "--phrase", "music", "--yes"], refused)
        self.assertEqual(status, 1)
        self.assertIn("Квота поиска на сегодня израсходована", out)
        self.assertIn("Итог: поисков 0,", out)  # the refused call spent nothing

    def test_an_api_error_is_reported_with_its_reason_and_ends_the_script(self):
        world = FakeAPI(search={("music", None): ("error", 400, "invalidArgument")})
        status, out = run_script(["channels", "--phrase", "music", "--yes"], world)
        self.assertEqual(status, 1)
        self.assertIn("Ошибка API (invalidArgument); итог неполный.", out)
        world = FakeAPI()

        def chart_fails(endpoint, **params):
            return world(endpoint, **params) if endpoint != "videos" else (_ for _ in ()).throw(http_error(400, "videoChartNotFound"))

        status, out = run_script(["chart", "--region", "XX", "--yes"], chart_fails)
        self.assertEqual(status, 1)
        self.assertIn("Остановка: error (videoChartNotFound); итог неполный.", out)

    def test_the_chart_spends_no_search_and_says_whether_it_carries_young_channels(self):
        world = FakeAPI(channels={"C_big": channel("C_big", 9_000_000, "UU_big", created=ago(3000))})

        def chart(endpoint, **params):
            if endpoint == "videos" and params.get("chart") == "mostPopular":
                self.assertEqual((params["videoCategoryId"], params["regionCode"], params["maxResults"]), ("10", "US", 50))
                return {"items": [video("c1", "C_big", "PT3M30S"), video("c2", "C_big", "PT45M")]}
            return world(endpoint, **params)

        status, out = run_script(["chart", "--yes"], chart)
        self.assertEqual(status, 0)
        self.assertNotIn("search", [ep for ep, _ in world.calls])
        self.assertIn("Чарт US: видео 2, от 20 минут 1, каналов 1, моложе 90 суток с 1000+ подписчиков 0, аномалий 0.", out)
        self.assertIn("в finder.py его не добавлять", out)

        young_hit(world, "C_new", 2500, 40, "v_new")
        status, out = run_script(["chart", "--yes"], lambda endpoint, **p: (
            {"items": [video("c3", "C_new", "PT2H")]} if endpoint == "videos" and p.get("chart") else world(endpoint, **p)))
        self.assertIn("моложе 90 суток с 1000+ подписчиков 1, аномалий 1.", out)
        self.assertIn("его можно подключать", out)
