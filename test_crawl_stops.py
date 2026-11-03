"""How the crawl ends (D4): it goes on until the day's units are gone. No limit of time, of units or of dry channels;
the day's units gone is a normal end (no ERROR); Ctrl-C and a file named `stop` end it gracefully."""
import importlib.util
import io
import json
import logging
import signal
import tempfile
import unittest
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import finder
import test_finder as tf
from test_finder import NOW, CRAWL_DONE, QUEUE_EMPTY, UNITS_GONE, Records, http_error

OWNER_STOP = "команда владельца: файл stop"
OWNER_CTRL_C = "команда владельца: Ctrl-C"


class UnitsGoneTest(unittest.TestCase):
    def test_only_a_quota_error_that_is_no_429_and_no_per_minute_limit_is_the_end_of_the_days_units(self):
        cases = [(http_error(403, "quotaExceeded"), True),
                 (http_error(403, "quotaExceeded", "DefaultPerMinutePerProject"), False),
                 (http_error(429, "rateLimitExceeded"), False),
                 (http_error(429, "rateLimitExceeded", "defaultSearchListPerDayPerProject"), False),  # the search bucket
                 (http_error(403, "accessNotConfigured"), False),
                 (http_error(500, "backendError"), False),
                 (TimeoutError("timed out"), False)]
        for err, expected in cases:
            with self.subTest(code=getattr(err, "code", None), reason=finder.error_reason(err)):
                self.assertEqual(finder.units_gone(err), expected)


class CloudWatchdogTest(unittest.TestCase):
    """cloud/ensure_finder.py restarts a run that is gone unless the day's units are: the crawl's normal end on them
    (no ERROR) must count as much as a loud refusal, or the watchdog restarts a finished run and it dies on a 403."""

    def test_the_crawls_end_on_the_days_units_is_done_and_nothing_else_of_the_crawl_is(self):
        spec = importlib.util.spec_from_file_location("ensure_finder", Path(finder.__file__).with_name("cloud") / "ensure_finder.py")
        ensure = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ensure)
        at = lambda day, hour: "2026-10-%02d %02d:06:00,000 ИНФО " % (day, hour)
        units_gone = CRAWL_DONE % (400, 2, 0, UNITS_GONE % "quotaExceeded defaultPerDayPerProject")
        refusal = ("Отказ API: channels: HTTP 403, quotaExceeded defaultPerDayPerProject; до отказа запросов: поисковых 0, "
                   "остальных 0; пауза 0 с. Лимит в сутки: квота на сегодня израсходована, продолжайте завтра")
        cases = [(at(25, 16) + units_gone, True),
                 (at(25, 16) + refusal, True),  # as before
                 (at(25, 6) + units_gone, False),  # the day before: the quota day began at 07:00 UTC (midnight PDT)
                 (at(25, 16) + CRAWL_DONE % (400, 2, 0, QUEUE_EMPTY), False),
                 (at(25, 16) + CRAWL_DONE % (400, 2, 5, "5 ошибок подряд (backendError)"), False)]
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(ensure, "now", return_value=datetime(2026, 10, 25, 16, 13, tzinfo=timezone.utc)):
            ensure.RUN = Path(tmp)
            for line, done in cases:
                with self.subTest(line=line):
                    (ensure.RUN / "finder.log").write_text(line + "\n", encoding="utf-8")
                    self.assertEqual(ensure.depleted(), done)


class CrawlStopsTest(tf.RunCase):
    """tf.CrawlTest's world (C_seed is found by the phrase "t"; add() and feature() build the rest), but through the real
    api(): its counting and its loud refusals run, and only urlopen is a fake."""
    add, feature, chain, crawl_logs = tf.CrawlTest.add, tf.CrawlTest.feature, tf.CrawlTest.chain, tf.CrawlTest.crawl_logs

    def setUp(self):
        super().setUp()
        for patcher in (mock.patch.object(finder, "CRAWL_DEPTH", 4), mock.patch.object(finder, "PAUSE", 0),
                        mock.patch.object(finder, "API_KEY", "k"),
                        mock.patch.object(finder.urllib.request, "urlopen", self.urlopen)):
            patcher.start()
            self.addCleanup(patcher.stop)
        for state in (finder.CALLS, finder.REFUSALS, finder.RETRIED, finder.SHORTS_PLAYLISTS):  # module state: api() and shorts_count fill it
            state.clear()
            self.addCleanup(state.clear)
        self.fake = tf.FakeAPI(search={("t", None): tf.search_page(["u_seed"])})
        self.on_call = {}  # (endpoint, channel id or playlist id) -> a function run when that call is made; it may raise
        self.add("seed")

    def urlopen(self, request, timeout=None):
        """Answers from the FakeAPI, so api() sees what the wire would give: an answer, or an HTTPError."""
        parsed = urllib.parse.urlparse(request.full_url)
        endpoint = parsed.path.rsplit("/", 1)[-1]
        params = {key: values[0] for key, values in urllib.parse.parse_qs(parsed.query).items()}
        for key in (params.get("channelId"), params.get("playlistId")):
            if (endpoint, key) in self.on_call:
                self.on_call[(endpoint, key)]()
        return io.BytesIO(json.dumps(self.fake(endpoint, **params)).encode())

    def run_finder(self, now=NOW):
        with Records() as logs:
            stats = finder.run(["t"], [], self.folder, now, None, (), [])
        self.logs = logs.lines
        return stats

    def errors(self):
        return [text for level, text in self.logs if level >= logging.ERROR]

    def opened(self):
        return self.fake.sections_requested()

    def waiting(self):
        """The channels of the table whose links were never read: queued, not opened."""
        return sorted(r["channel_id"] for r in self.query("SELECT channel_id FROM crawled WHERE links_at IS NULL"))

    def test_neither_time_nor_units_nor_a_dry_streak_ends_the_crawl(self):
        names = ["O%d" % n for n in range(320)]
        for name in names:
            self.add(name, age=200)  # old: walked on from, never an anomaly; 320 dry ones, the old limit was 300
        self.feature("seed", *names)
        finder.CALLS["videos"] = 10 ** 5  # far past the old cap of 8,000 units
        self.run_finder()
        self.assertEqual(self.crawl_logs()[-1], CRAWL_DONE % (321, 0, 0, QUEUE_EMPTY))
        self.assertEqual(self.waiting(), [])

    def test_the_log_says_how_to_stop_it(self):
        self.run_finder()
        self.assertEqual([text for _, text in self.logs if text.startswith("Остановить обход")],
                         ["Остановить обход: Ctrl-C или пустой файл stop в папке программы. Сам он кончается, когда "
                          "кончаются единицы за сутки"])

    # --- the day's units gone

    def refuse_k1(self, code, reason):
        for name in ("K1", "K2", "K3"):
            self.add(name)
        self.feature("seed", "K1", "K2")
        self.feature("K2", "K3")
        self.fake.sections["C_K1"] = ("error", code, reason)  # opening K1 is refused

    def test_the_days_units_gone_is_a_normal_end_everything_is_saved_and_nothing_is_an_error(self):
        self.refuse_k1(403, "quotaExceeded")
        stats = self.run_finder()
        self.assertEqual(self.crawl_logs()[0], CRAWL_DONE % (1, 2, 0, UNITS_GONE % "quotaExceeded"))
        self.assertEqual(self.errors(), [])  # not at the moment of the refusal ...
        self.assertEqual(finder.REFUSALS, [])
        with Records() as logs:
            finder.log_spend()
        self.assertEqual([level for level, _ in logs.lines if level >= logging.ERROR], [])  # ... and not at the end
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1", "C_K2"})  # what the seed's links gave is kept
        self.assertEqual((stats["crawled"], stats["table"], stats["quota_hit"], stats["stale"]), (2, True, False, False))
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])
        self.assertTrue((self.folder / "last_ok.txt").exists())
        self.assertEqual(len(self.sheet(NOW)), 4)  # the workbook has them all: header and three channels
        self.assertEqual(self.waiting(), ["C_K1", "C_K2"])  # the refused channel and its sibling wait for the next run
        self.assertFalse(finder.IN_CRAWL)

    def test_the_next_run_carries_on_where_the_units_ran_out(self):
        self.refuse_k1(403, "quotaExceeded")
        self.run_finder()
        del self.fake.sections["C_K1"]  # the new day: the units are back
        self.fake.calls.clear()
        self.run_finder(NOW + timedelta(hours=21))
        self.assertEqual(self.waiting(), [])
        self.assertIn("C_K3", self.snapshots(NOW + timedelta(hours=21)))

    def test_a_429_in_the_crawl_stays_loud(self):
        self.refuse_k1(429, "rateLimitExceeded")
        self.run_finder()
        self.assertEqual(self.crawl_logs()[0], CRAWL_DONE % (1, 2, 0, "rateLimitExceeded"))
        self.assertEqual(len(self.errors()), 1)
        self.assertTrue(self.errors()[0].startswith("Отказ API: channelSections: HTTP 429, rateLimitExceeded"))
        self.assertEqual(len(finder.REFUSALS), 1)
        with Records() as logs:
            finder.log_spend()
        self.assertEqual(len([1 for level, _ in logs.lines if level >= logging.ERROR]), 1)  # repeated at the end

    def test_outside_the_crawl_the_days_units_gone_is_loud_as_before(self):
        with Records() as logs:
            finder.note_refusal("channels", http_error(403, "quotaExceeded"))
        self.assertEqual([level for level, _ in logs.lines], [logging.ERROR])
        self.assertEqual(len(finder.REFUSALS), 1)

    def test_whatever_ends_the_crawl_the_loud_mode_is_back_after_it(self):
        self.add("K1")
        self.feature("seed", "K1")

        def crash():
            raise RuntimeError("not a network error")

        self.on_call[("channelSections", "C_K1")] = crash
        with self.assertRaises(RuntimeError):
            self.run_finder()
        self.assertFalse(finder.IN_CRAWL)

    # --- the quota day changes

    QUOTA_DAY_OVER = "квотные сутки кончились, новые единицы оставлены следующему запуску"

    def new_quota_day_while_opening(self, channel, clock):
        """The clock jumps over the Pacific midnight (07:00 UTC in October) while `channel` is being opened."""
        def jump():
            clock[0] = NOW + timedelta(hours=5)
        self.on_call[("channelSections", channel)] = jump

    def test_a_new_quota_day_ends_the_crawl_as_the_days_units_do_and_the_new_units_are_not_spent(self):
        self.chain(3)
        clock = [NOW]
        self.new_quota_day_while_opening("C_K1", clock)
        with mock.patch.object(finder, "wall_now", lambda: clock[0]):
            stats = self.run_finder()
        self.assertEqual(self.opened(), ["C_seed", "C_K1"])  # K1 is finished, K2 would cost the new day's units
        self.assertEqual(self.crawl_logs()[0], CRAWL_DONE % (2, 2, 0, self.QUOTA_DAY_OVER))
        self.assertEqual(len([1 for _, text in self.logs if text.startswith("Обход закончен")]), 1)  # one line
        self.assertEqual(self.errors(), [])
        self.assertEqual(finder.REFUSALS, [])
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1", "C_K2"})  # what K1 gave is kept
        self.assertEqual((stats["crawled"], stats["table"], stats["quota_hit"]), (2, True, False))
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])
        self.assertTrue((self.folder / "last_ok.txt").exists())
        self.assertEqual(self.waiting(), ["C_K2"])  # the next run carries on from here
        self.assertFalse(finder.IN_CRAWL)

    def test_a_new_quota_day_ends_main_with_exit_code_0(self):
        self.chain(3)
        clock = [NOW]
        self.new_quota_day_while_opening("C_K1", clock)
        with mock.patch.object(finder, "wall_now", lambda: clock[0]):
            self.run_main()  # raises SystemExit for any other exit code
        self.assertEqual(self.errors(), [])
        self.assertTrue(any(self.QUOTA_DAY_OVER in text for _, text in self.logs))

    def test_the_same_quota_day_does_not_end_the_crawl(self):
        self.chain(3)
        clock = [NOW]
        self.on_call[("channelSections", "C_K1")] = lambda: clock.__setitem__(0, NOW + timedelta(hours=3))  # 06:00 UTC: still the day of 03:00
        with mock.patch.object(finder, "wall_now", lambda: clock[0]):
            self.run_finder()
        self.assertEqual(self.crawl_logs()[0], CRAWL_DONE % (4, 3, 0, QUEUE_EMPTY))

    def test_without_the_pacific_quota_day_the_clock_is_not_asked(self):
        self.chain(3)
        clock = [NOW]
        self.new_quota_day_while_opening("C_K1", clock)
        with mock.patch.object(finder, "wall_now", lambda: clock[0]), mock.patch.object(finder, "PACIFIC_QUOTA_DAY", False):
            self.run_finder()
        self.assertEqual(self.crawl_logs()[0], CRAWL_DONE % (4, 3, 0, QUEUE_EMPTY))

    # --- the owner's command

    def test_a_stop_file_ends_the_crawl_before_the_next_channel_and_is_deleted(self):
        self.chain(3)
        stop = self.folder / finder.STOP_FILE
        self.on_call[("channelSections", "C_K1")] = stop.touch  # the owner leaves it while K1 is being opened
        stats = self.run_finder()
        self.assertEqual(self.opened(), ["C_seed", "C_K1"])  # K1 is finished, K2 is not opened
        self.assertEqual(self.crawl_logs()[0], CRAWL_DONE % (2, 2, 0, OWNER_STOP))
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1", "C_K2"})
        self.assertEqual(self.waiting(), ["C_K2"])
        self.assertEqual((stats["crawled"], stats["table"]), (2, True))
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])
        self.assertFalse(stop.exists())  # honoured once
        self.assertEqual(self.errors(), [])

    def test_a_stop_file_left_before_the_run_stops_the_first_channel_and_does_not_stop_the_next_run(self):
        self.chain(2)
        (self.folder / finder.STOP_FILE).touch()
        stats = self.run_finder()
        self.assertEqual((self.opened(), stats["crawled"]), ([], 0))
        self.assertEqual(self.crawl_logs()[0], CRAWL_DONE % (0, 0, 0, OWNER_STOP))
        self.assertEqual(self.waiting(), ["C_seed"])
        self.assertFalse((self.folder / finder.STOP_FILE).exists())
        self.run_finder(NOW + timedelta(hours=21))
        self.assertEqual(set(self.snapshots(NOW + timedelta(hours=21))), {"C_seed", "C_K1", "C_K2"})

    def test_a_stop_file_that_cannot_be_deleted_is_a_warning_and_still_ends_the_crawl(self):
        self.chain(2)
        (self.folder / finder.STOP_FILE).touch()
        with mock.patch.object(finder.Path, "unlink", side_effect=PermissionError):
            self.run_finder()
        self.assertEqual(self.opened(), [])
        self.assertTrue(any(level == logging.WARNING and text.startswith("Удалите файл") for level, text in self.logs))

    def test_ctrl_c_ends_the_crawl_keeps_what_was_found_and_the_run_finishes(self):
        for name in ("K1", "K2", "K3"):
            self.add(name)
        self.feature("seed", "K1", "K2", "K3")

        def ctrl_c():
            raise KeyboardInterrupt

        self.on_call[("playlistItems", "UULF_K2")] = ctrl_c  # the owner presses it while K2 is being checked
        stats = self.run_finder()
        self.assertEqual(set(self.snapshots()), {"C_seed", "C_K1"})  # K1 was saved before; K3 was never looked at
        self.assertEqual(self.crawl_logs()[0], CRAWL_DONE % (1, 1, 0, OWNER_CTRL_C))
        self.assertEqual((stats["crawled"], stats["table"]), (1, True))  # the workbook is written all the same
        self.assertEqual(self.query("SELECT complete FROM runs"), [{"complete": 1}])
        self.assertTrue((self.folder / "last_ok.txt").exists())
        self.assertEqual(self.waiting(), ["C_K1", "C_seed"])  # the seed stays due: the next run asks it again
        self.assertEqual(self.errors(), [])
        self.assertFalse(finder.IN_CRAWL)
        del self.on_call[("playlistItems", "UULF_K2")]
        later = NOW + timedelta(hours=21)
        self.run_finder(later)
        self.assertEqual(set(self.snapshots(later)), {"C_seed", "C_K1", "C_K2", "C_K3"})

    def test_ctrl_c_before_the_crawl_is_not_swallowed(self):
        with mock.patch.object(finder, "search_page", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.run_finder()
        self.assertFalse(finder.IN_CRAWL)

    # --- main(): exit code and log

    def run_main(self):
        """main() on the temp folder, its run fixed at NOW. Returns normally for exit code 0, raises SystemExit otherwise."""
        (self.folder / ".env").write_text("YT_API_KEY=k\n", encoding="utf-8")
        (self.folder / "keywords.txt").write_text("t\n", encoding="utf-8")
        real_run = finder.run
        with (mock.patch.object(finder, "BASE", self.folder), mock.patch.object(finder, "API_KEY", None),
              mock.patch.object(finder, "SHEETS_URL", None), mock.patch.object(finder, "SHEETS_TOKEN", None),
              mock.patch.object(finder.logging, "basicConfig"), mock.patch.object(finder.logging, "FileHandler"),
              mock.patch.object(finder, "run", lambda keywords, blacklist, folder, now, *a, **k:
                                real_run(keywords, blacklist, folder, NOW, *a, **k)),
              Records() as logs):
            finder.main()
        self.logs = logs.lines

    def test_main_ends_with_exit_code_0_and_no_error_line_when_the_days_units_ran_out_in_the_crawl(self):
        self.refuse_k1(403, "quotaExceeded")
        self.run_main()
        self.assertEqual(self.errors(), [])
        self.assertTrue(any(text.startswith("Откройте") and "обход добавил 2" in text for _, text in self.logs))

    def test_main_still_shouts_twice_about_a_429_in_the_crawl(self):
        self.refuse_k1(429, "rateLimitExceeded")
        self.run_main()
        self.assertEqual([text[:10] for text in self.errors()], ["Отказ API:", "Были отказ"])  # at once, and at the end

    def test_main_makes_ctrl_c_work_in_a_run_started_in_the_background(self):
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.SIG_IGN))  # as nohup ... & leaves it
        self.run_main()
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)


class QuotaLineTest(unittest.TestCase):
    """cloud/quota_line.py: the one line of what is left of the quota day that the cloud's watchdog adds to its reply."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("quota_line", Path(finder.__file__).with_name("cloud") / "quota_line.py")
        cls.quota = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.quota)

    NOON = datetime(2026, 11, 3, 12, 0, tzinfo=timezone.utc)  # 04:00 PST: the quota day began at 08:00 UTC, the next one is 20 h away

    def test_what_is_left_of_each_bucket_and_the_hours_to_the_reset(self):
        ledger = {"day": "2026-11-03", "search": 88, "units": 4210, "search_limit": 100, "unit_limit": 10000}
        self.assertEqual(self.quota.line(ledger, self.NOON),
                         "Квота (счёт облака), осталось: поисков 12 из 100, единиц 5790 из 10000; сброс через 20 ч")

    def test_a_bucket_google_refused_is_empty_and_says_where_google_stopped(self):
        ledger = {"day": "2026-11-03", "search": 92, "units": 4210, "search_limit": 100, "unit_limit": 10000, "search_over": 92}
        self.assertIn("поисков 0 из 100 (Google отказал после 92), единиц 5790 из 10000", self.quota.line(ledger, self.NOON))
        ledger.update(units_over=9987, units=9987)
        self.assertIn("единиц 0 из 10000 (Google отказал после 9987)", self.quota.line(ledger, self.NOON))

    def test_a_count_never_goes_below_zero(self):
        ledger = {"day": "2026-11-03", "search": 104, "units": 10050, "search_limit": 100, "unit_limit": 10000}
        self.assertIn("поисков 0 из 100, единиц 0 из 10000", self.quota.line(ledger, self.NOON))

    def test_a_ledger_of_an_earlier_day_means_nothing_spent_today(self):
        ledger = {"day": "2026-11-02", "search": 92, "units": 9987, "search_limit": 100, "unit_limit": 10000, "search_over": 92}
        self.assertIn("поисков 100 из 100, единиц 10000 из 10000", self.quota.line(ledger, self.NOON))

    def test_the_limits_come_from_the_ledger_and_default_to_the_daily_ones(self):
        self.assertIn("поисков 95 из 100, единиц 9990 из 10000", self.quota.line({"day": "2026-11-03", "search": 5, "units": 10}, self.NOON))
        self.assertIn("поисков 45 из 50, единиц 90 из 100", self.quota.line(
            {"day": "2026-11-03", "search_limit": 50, "unit_limit": 100, "search": 5, "units": 10}, self.NOON))

    def test_a_ledger_with_things_that_are_no_numbers_still_gives_a_line(self):
        for ledger in ({"day": "2026-11-03", "search": None}, {"day": "2026-11-03", "search": "5"},
                       {"day": "2026-11-03", "search_limit": "100"}, {"day": "2026-11-03", "search_over": "x"},
                       {"day": "2026-11-03", "units": True}, {"day": ["x"]}):
            with self.subTest(ledger=ledger):
                self.assertTrue(self.quota.line(ledger, self.NOON).startswith("Квота (счёт облака), осталось: поисков "))

    def test_no_ledger_is_said_plainly(self):
        for ledger in (None, {}, [], "x"):
            with self.subTest(ledger=ledger):
                self.assertEqual(self.quota.line(ledger, self.NOON), "Квота: счёта облака ещё нет")

    def test_the_reset_is_never_zero_hours_away(self):
        ledger = {"day": "2026-11-03", "search": 1, "units": 1}
        self.assertTrue(self.quota.line(ledger, datetime(2026, 11, 4, 7, 59, tzinfo=timezone.utc)).endswith("сброс через 1 ч"))
        self.assertTrue(self.quota.line(ledger, datetime(2026, 11, 3, 8, 0, tzinfo=timezone.utc)).endswith("сброс через 24 ч"))

    def test_the_day_is_the_one_finder_names_all_year_through(self):
        pacific_day = lambda at: self.quota.pacific_day(at)
        at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        while at.year == 2026:
            self.assertEqual(pacific_day(at), finder.pacific_day(at), at)
            at += timedelta(minutes=30)

    def test_main_prints_the_line_of_the_file_and_never_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "quota_ledger.json"
            with mock.patch.object(self.quota, "LEDGER", path):
                self.assertEqual(self.quota.report(self.NOON), "Квота: счёта облака ещё нет")  # no file
                path.write_text("{broken", encoding="utf-8")
                self.assertEqual(self.quota.report(self.NOON), "Квота: счёта облака ещё нет")
                path.write_text(json.dumps({"day": "2026-11-03", "search": 1, "units": 2}), encoding="utf-8")
                self.assertIn("поисков 99 из 100, единиц 9998 из 10000", self.quota.report(self.NOON))
