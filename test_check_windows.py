import importlib
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import BytesIO
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

import finder
finder.LEDGER_FILE = ""  # the quota day's count belongs to the real run: a test must not write it into the checkout (unittest does not load conftest.py)

with TemporaryDirectory() as folder, patch.object(finder, "BASE", Path(folder)), \
        patch.object(finder, "read_lines", side_effect=AssertionError("unexpected file read")), \
        patch.object(finder, "api", side_effect=AssertionError("unexpected API call")):
    import check_windows


NOW = datetime(2026, 10, 9, 12, tzinfo=timezone.utc)


def videos_by_day(days, per_day, start=None):
    if start is None:
        start = datetime(2026, 10, 3, 12, tzinfo=timezone.utc)
    return [
        {"id": "v%d" % (day * per_day + n), "published_at": start + timedelta(days=day)}
        for day in range(days)
        for n in range(per_day)
    ]


def fake_search(videos, drop_multiday=0, always_next=False, reported_total=None):
    calls = []

    def api(endpoint, **params):
        calls.append((endpoint, params.copy()))
        if endpoint != "search":
            raise AssertionError("unexpected endpoint")
        after = datetime.fromisoformat(params["publishedAfter"])
        before = datetime.fromisoformat(params["publishedBefore"])
        matches = [v for v in videos if after <= v["published_at"] < before]
        if before - after > timedelta(days=1):
            matches = matches[drop_multiday:]
        offset = int(params.get("pageToken", "0"))
        page = matches[offset:offset + 50]
        next_token = str(offset + 50) if offset + 50 < len(matches) else None
        if always_next:
            next_token = str(offset + 50)
        return {
            "items": [{"id": {"kind": "youtube#video", "videoId": v["id"]}} for v in page],
            "pageInfo": {"totalResults": (reported_total if reported_total is not None else len(matches))
                         if offset == 0 else 999},
            "nextPageToken": next_token,
        }

    return api, calls


def run_check(args, fake_api, env_text="YT_API_KEY='test-key-do-not-print'\n"):
    out, err = StringIO(), StringIO()
    with TemporaryDirectory() as folder:
        base = Path(folder)
        (base / ".env").write_text(env_text, encoding="utf-8-sig")
        with patch.object(finder, "BASE", base), patch.object(finder, "API_KEY", ""), \
                patch.object(finder, "PAUSE", 0), patch.object(finder, "api", fake_api), \
                redirect_stdout(out), redirect_stderr(err):
            status = check_windows.main(args, now=NOW)
    return status, out.getvalue(), err.getvalue()


class CheckWindowsTest(TestCase):
    def test_without_yes_prints_plan_without_api_calls(self):
        calls, reads = [], []
        out = StringIO()

        def fake_api(endpoint, **params):
            calls.append((endpoint, params))
            return {}

        def fake_read_lines(path):
            reads.append(path)
            return []

        with TemporaryDirectory() as folder:
            with patch.object(finder, "BASE", folder), patch.object(finder, "PAUSE", 0), \
                    patch.object(finder, "api", fake_api), patch.object(finder, "read_lines", fake_read_lines), \
                    redirect_stdout(out):
                status = check_windows.main(["--phrase", "hurdy gurdy"], now=NOW)

        self.assertEqual(status, 0)
        self.assertIn("План", out.getvalue())
        self.assertIn("UTC", out.getvalue())
        self.assertEqual(calls, [])
        self.assertEqual(reads, [])

    def test_complete_window_matching_daily_union_reports_zero_loss(self):
        api, calls = fake_search(videos_by_day(4, 25))
        status, out, _ = run_check(
            ["--phrase", "hurdy gurdy", "--days", "4", "--end-days-ago", "2", "--yes"], api)

        self.assertEqual(status, 0)
        self.assertIn("потеряло 0 из 100 видео (0.0%)", out)
        self.assertIn("нормально", out.casefold())
        self.assertEqual(len(calls), 6)
        self.assertEqual(calls[0][0], "search")
        self.assertEqual(calls[0][1], {
            "part": "id", "type": "video", "videoDuration": "long", "order": "relevance",
            "maxResults": 50, "publishedAfter": "2026-10-03T00:00:00+00:00",
            "publishedBefore": "2026-10-07T00:00:00+00:00", "q": "hurdy gurdy",
            "videoCategoryId": "10", "regionCode": "US", "relevanceLanguage": "en",
        })
        self.assertIn("totalResults 100", out)
        self.assertNotIn("999", out)

    def test_twenty_five_percent_loss_recommends_one_day_windows(self):
        api, _ = fake_search(videos_by_day(4, 25), drop_multiday=25)
        _, out, _ = run_check(
            ["--phrase", "hurdy gurdy", "--days", "4", "--end-days-ago", "2", "--yes"], api)

        self.assertIn("потеряло 25 из 100 видео (25.0%)", out)
        self.assertIn("MAX_WINDOW_DAYS = 1", out)

    def test_exact_loss_thresholds_use_the_lower_recommendation(self):
        cases = [(10, "нормально"), (20, "MAX_WINDOW_DAYS = 3")]
        for missed, expected in cases:
            with self.subTest(missed=missed):
                api, _ = fake_search(videos_by_day(4, 25), drop_multiday=missed)
                _, out, _ = run_check(
                    ["--phrase", "hurdy gurdy", "--days", "4", "--end-days-ago", "2", "--yes"], api)

                self.assertIn("потеряло %d из 100 видео (%d.0%%)" % (missed, missed), out)
                self.assertIn(expected, out)

    def test_padded_queries_that_do_not_end_cannot_give_a_verdict(self):
        api, calls = fake_search(videos_by_day(4, 25), always_next=True, reported_total=25)
        _, out, _ = run_check(
            ["--phrase", "hurdy gurdy", "--days", "4", "--end-days-ago", "2", "--yes"], api)

        self.assertIn("не закончился сам", out)
        self.assertIn("после 5 страниц есть продолжение", out)
        self.assertIn("сравнение неполное", out.casefold())
        self.assertNotIn("Вердикт:", out)
        self.assertEqual(len(calls), 25)

    def test_interrupted_small_query_has_unknown_status_and_is_excluded_from_denominator(self):
        calls = []

        def api(endpoint, **params):
            calls.append((endpoint, params.copy()))
            if len(calls) == 1:
                return {"items": [], "pageInfo": {"totalResults": 20}, "nextPageToken": "next"}
            raise HTTPError("fake", 429, "quota", {}, BytesIO(b""))

        _, out, _ = run_check(["--phrase", "hurdy gurdy", "--days", "1", "--yes"], api)

        self.assertEqual(len(calls), 2)
        self.assertIn("статус неизвестен", out)
        self.assertIn("Малые запросы по оценке totalResults < 50: 0/0 закончились сами; неизвестен статус у 1",
                      out)
        self.assertNotIn("0/1 закончились сами", out)

    def test_max_searches_stops_on_the_exact_attempt_and_reports_partial_results(self):
        api, calls = fake_search(videos_by_day(4, 25))
        _, out, _ = run_check(
            ["--phrase", "hurdy gurdy", "--days", "4", "--end-days-ago", "2",
             "--yes", "--max-searches", "2"], api)

        self.assertEqual(len(calls), 2)
        self.assertIn("hurdy gurdy", out)
        self.assertIn("сравнение неполное", out.casefold())
        self.assertIn("лимит", out.casefold())

    def test_attempt_cap_interrupts_a_paged_query_with_unknown_status(self):
        api, calls = fake_search(videos_by_day(4, 25))

        _, out, _ = run_check(
            ["--phrase", "hurdy gurdy", "--days", "4", "--end-days-ago", "2",
             "--yes", "--max-searches", "1"], api)

        self.assertEqual(len(calls), 1)
        self.assertIn("статус неизвестен", out)
        self.assertIn("суточных запросов не запущено 4/4", out)

    def test_429_stops_cleanly_and_prints_partial_report(self):
        base_api, calls = fake_search(videos_by_day(4, 25))

        def api(endpoint, **params):
            if len(calls) == 1:
                calls.append((endpoint, params.copy()))
                raise HTTPError("fake", 429, "quota", {}, BytesIO(b""))
            return base_api(endpoint, **params)

        try:
            _, out, err = run_check(
                ["--phrase", "hurdy gurdy", "--days", "4", "--end-days-ago", "2", "--yes"], api)
        except HTTPError:
            self.fail("HTTP 429 escaped instead of producing a partial report")

        self.assertEqual(len(calls), 2)
        self.assertIn("квота", out.casefold())
        self.assertIn("частичный", out.casefold())
        self.assertIn("hurdy gurdy", out)
        self.assertIn("статус неизвестен", out)
        self.assertIn("суточных запросов не запущено 4/4", out)
        self.assertNotIn("не закончился сам", out)
        self.assertNotIn("Traceback", out + err)

    def test_403_quota_refusal_stops_without_calling_other_queries(self):
        calls = []

        def api(endpoint, **params):
            calls.append((endpoint, params.copy()))
            body = b'{"error":{"errors":[{"reason":"quotaExceeded"}]}}'
            raise HTTPError("fake", 403, "forbidden", {}, BytesIO(body))

        status, out, _ = run_check(["--phrase", "hurdy gurdy", "--days", "2", "--yes"], api)

        self.assertEqual(status, 1)
        self.assertEqual(len(calls), 1)
        self.assertIn("квота", out.casefold())
        self.assertIn("статус неизвестен", out)
        self.assertIn("суточных запросов не запущено 2/2", out)

    def test_zero_results_do_not_divide_by_zero_or_give_verdict(self):
        api, _ = fake_search([])

        status, out, _ = run_check(["--phrase", "hurdy gurdy", "--days", "1", "--yes"], api)

        self.assertEqual(status, 0)
        self.assertIn("доля не считается при нуле видео", out)
        self.assertIn("Мало данных", out)
        self.assertNotIn("Вердикт:", out)

    def test_import_has_no_output_or_search_side_effect(self):
        out, err = StringIO(), StringIO()
        with TemporaryDirectory() as folder, patch.object(finder, "BASE", Path(folder)), \
                patch.object(finder, "read_lines", side_effect=AssertionError("unexpected file read")), \
                patch.object(finder, "api", side_effect=AssertionError("unexpected API call")), \
                redirect_stdout(out), redirect_stderr(err):
            self.assertIs(importlib.reload(check_windows), check_windows)

        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "")

    def test_api_key_from_env_never_appears_in_output(self):
        secret = "test-key-do-not-print"
        calls, seen_keys = [], []

        def api(endpoint, **params):
            calls.append((endpoint, params))
            seen_keys.append(finder.API_KEY)
            return {"items": [], "pageInfo": {"totalResults": secret}}

        _, out, err = run_check(["--phrase", "hurdy gurdy", "--days", "1", "--yes"], api)

        self.assertEqual(len(calls), 2)
        self.assertEqual(seen_keys, [secret, secret])
        self.assertNotIn(secret, out + err)

    def test_last_duplicate_api_key_in_env_is_used(self):
        seen_keys = []

        def api(endpoint, **params):
            seen_keys.append(finder.API_KEY)
            return {"items": [], "pageInfo": {"totalResults": 0}}

        run_check(["--phrase", "hurdy gurdy", "--days", "1", "--yes"], api,
                  "YT_API_KEY=old-key\nYT_API_KEY='final-key'\n")

        self.assertEqual(seen_keys, ["final-key", "final-key"])

    def test_empty_last_api_key_prevents_calls(self):
        calls = []

        def api(endpoint, **params):
            calls.append((endpoint, params))
            return {"items": [], "pageInfo": {"totalResults": 0}}

        status, out, _ = run_check(["--phrase", "hurdy gurdy", "--days", "1", "--yes"], api,
                                   "YT_API_KEY=valid-key\nYT_API_KEY=\n")

        self.assertEqual(status, 1)
        self.assertEqual(calls, [])
        self.assertIn("ключ YT_API_KEY", out)

    def test_under_one_hundred_reports_loss_but_withholds_verdict(self):
        api, _ = fake_search(videos_by_day(2, 25, datetime(2026, 10, 5, 12, tzinfo=timezone.utc)),
                             drop_multiday=5)
        _, out, _ = run_check(
            ["--phrase", "hurdy gurdy", "--days", "2", "--end-days-ago", "2", "--yes"], api)

        self.assertIn("окно потеряло 5 из 50 видео (10.0%)", out)
        self.assertIn("Мало данных", out)
        self.assertNotIn("Вердикт:", out)

    def test_cli_rejects_out_of_range_counts_and_windows(self):
        api, calls = fake_search([])
        invalid = [
            ["--phrase", "x", "--days", "0"],
            ["--phrase", "x", "--end-days-ago", "-1"],
            ["--phrase", "x", "--max-searches", "0"],
            ["--phrase", "x", "--max-searches", "101"],
            ["--phrase", "x"] * 5,
            ["--phrase", ""],
        ]

        for args in invalid:
            with self.subTest(args=args):
                with self.assertRaises(SystemExit) as raised:
                    run_check(args, api)
                self.assertEqual(raised.exception.code, 2)
        self.assertEqual(calls, [])

    def test_malformed_items_and_page_info_are_skipped_safely(self):
        calls = []

        def api(endpoint, **params):
            calls.append((endpoint, params))
            return {
                "items": [
                    {"id": {"videoId": "same"}},
                    {"id": {"videoId": "same"}},
                    {"id": {}},
                    None,
                ],
                "pageInfo": None,
            }

        try:
            _, out, _ = run_check(["--phrase", "hurdy gurdy", "--days", "1", "--yes"], api)
        except AttributeError:
            self.fail("a missing pageInfo object should not abort the comparison")

        self.assertEqual(len(calls), 2)
        self.assertIn("фактически 1 ID", out)
        self.assertIn("totalResults неизвестно", out)

    def test_complete_pair_summary_survives_cap_and_unstarted_phrase_is_reported(self):
        api, calls = fake_search(videos_by_day(1, 100, datetime(2026, 10, 6, 12, tzinfo=timezone.utc)))
        _, out, _ = run_check(
            ["--phrase", "alpha", "--phrase", "beta", "--phrase", "gamma",
             "--days", "1", "--yes", "--max-searches", "5"], api)

        self.assertEqual(len(calls), 5)
        self.assertIn("Сводка по завершённым сравнениям: окно потеряло 0 из 100 видео", out)
        self.assertIn("\ngamma: 2026-10-06 .. 2026-10-07", out)
        self.assertIn("суточных запросов не запущено 1/1", out)
        self.assertIn("Вердикт не делаю", out)
        self.assertNotIn("MAX_WINDOW_DAYS =", out)
