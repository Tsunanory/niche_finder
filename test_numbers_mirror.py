"""The Mac mirror of Sheet v2 (mac/numbers_mirror.py): the status parse, the alarm decision and its throttle, the
replace step, and a whole cycle with the network and osascript mocked.

The mirror itself runs on /usr/bin/python3 (3.9), where finder.py cannot be imported (it uses `X | Y` hints), so only
the tests that build their workbook with finder.write_xlsx are skipped there; the rest run under both pythons:
    python3.11 -m pytest -q -p no:cacheprovider test_numbers_mirror.py
    /usr/bin/python3 -m unittest test_numbers_mirror
"""
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "mac"))
import numbers_mirror as M  # noqa: E402

try:
    import finder
except (ImportError, TypeError):  # TypeError: python 3.9 cannot evaluate finder.py's `str | None`
    finder = None

STATUS_ROWS = [["Что", "Значение"], ["Состояние", "OK"], ["Проверено", "2026-10-14 09:40 +0700"],
               ["Каналов в базе", 270], ["Следующая отметка не позже", "2026-10-14 10:00 +0700"]]  # a time carries its own offset
MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def google_xlsx(tabs, noise=""):
    """Bytes of a workbook shaped like Google's export: shared strings, absolute relationship targets.

    finder.write_xlsx writes inline strings and relative targets; the real export does neither, so the parse is
    tested against this shape too (and it needs no finder, so it also runs on python 3.9). `noise` changes the bytes
    and nothing else, as every real download does: an unused string at the head of the shared strings (so every index
    moves) and another styles part.
    """
    strings = [noise] if noise else []

    def cell(ref, value):
        if isinstance(value, (int, float)):
            return '<c r="%s"><v>%s</v></c>' % (ref, value)
        if value not in strings:
            strings.append(value)
        return '<c r="%s" t="s"><v>%d</v></c>' % (ref, strings.index(value))

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        sheets, rels = "", ""
        for i, (name, rows) in enumerate(tabs, 1):
            data = "".join('<row r="%d">%s</row>' % (r, "".join(cell("%s%d" % ("ABCD"[c], r), v)
                                                                for c, v in enumerate(row)))
                           for r, row in enumerate(rows, 1))
            z.writestr("xl/worksheets/sheet%d.xml" % i,
                       '<worksheet xmlns="%s"><sheetData>%s</sheetData></worksheet>' % (MAIN_NS, data))
            sheets += '<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (name, i, i)
            rels += ('<Relationship Id="rId%d" Type="%s/worksheet" Target="/xl/worksheets/sheet%d.xml"/>'
                     % (i, REL_NS, i))
        z.writestr("xl/workbook.xml", '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>'
                   % (MAIN_NS, REL_NS, sheets))
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s'
                   '</Relationships>' % rels)
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="%s">%s</sst>'
                   % (MAIN_NS, "".join("<si><t>%s</t></si>" % s for s in strings)))
        z.writestr("xl/styles.xml", '<styleSheet xmlns="%s"><!-- %s --></styleSheet>' % (MAIN_NS, noise))
    return out.getvalue()


class TempCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)


class StatusParseTest(TempCase):
    def test_reads_the_status_tab_of_a_google_style_export(self):
        path = self.tmp / "g.xlsx"
        path.write_bytes(google_xlsx([("Аномалии 1", [["Ссылка на канал"]]), (M.STATUS_TAB, STATUS_ROWS)]))
        self.assertEqual(M.read_status(path), {"Состояние": "OK", "Проверено": "2026-10-14 09:40 +0700",
                                               "Каналов в базе": "270",
                                               "Следующая отметка не позже": "2026-10-14 10:00 +0700"})

    @unittest.skipIf(finder is None, "finder.py cannot be imported on this python")
    def test_reads_the_status_tab_of_a_workbook_made_by_write_xlsx(self):
        path = self.tmp / "f.xlsx"
        finder.write_xlsx(path, [("Аномалии 1", [10], [["Ссылка на канал"]]),
                                 (M.STATUS_TAB, [20, 40], [list(r) for r in STATUS_ROWS[:2]] +
                                  [["Состояние", "ТРЕВОГА: в базе нет 3 каналов"]])])
        status = M.read_status(path)
        self.assertEqual(status["Состояние"], "ТРЕВОГА: в базе нет 3 каналов")  # a later row of a label wins

    def test_no_status_tab_is_none(self):
        path = self.tmp / "g.xlsx"
        path.write_bytes(google_xlsx([("Аномалии 1", [["Ссылка на канал"]])]))
        self.assertIsNone(M.read_status(path))

    def test_a_renamed_status_tab_is_found_as_the_last_tab_by_its_header_row(self):
        path = self.tmp / "g.xlsx"
        path.write_bytes(google_xlsx([("Аномалии 1", [["Ссылка на канал"]]), ("Справка", [["Вкладка", "Колонка"]]),
                                      ("Статус облака", STATUS_ROWS)]))
        self.assertEqual(M.read_status(path)["Состояние"], "OK")
        self.assertEqual(M.alarm_for(M.read_status(path), datetime(2026, 10, 14, 2, 59, tzinfo=timezone.utc)), None)

    def test_a_last_tab_that_is_not_the_status_tab_is_not_taken_for_it(self):
        path = self.tmp / "g.xlsx"
        path.write_bytes(google_xlsx([("Аномалии 1", [["Ссылка на канал"]]), ("Справка", [["Вкладка", "Колонка"]])]))
        self.assertIsNone(M.read_status(path))
        path.write_bytes(google_xlsx([(M.STATUS_TAB, STATUS_ROWS), ("Справка", [["Вкладка", "Колонка"]])]))
        self.assertEqual(M.read_status(path)["Состояние"], "OK")  # the name wins over the position


class AlarmTest(unittest.TestCase):
    NOW = datetime(2026, 10, 14, 2, 59, tzinfo=timezone.utc)  # 09:59 in Ho Chi Minh: a minute before the deadline

    def status(self, **changes):
        return {**{r[0]: str(r[1]) for r in STATUS_ROWS[1:]}, **changes}

    def test_ok_in_time_is_quiet(self):
        self.assertIsNone(M.alarm_for(self.status(), self.NOW))

    def test_the_cloud_alarm_is_passed_on_as_it_is(self):
        message, hold = M.alarm_for(self.status(**{"Состояние": "ТРЕВОГА: таблица не читается"}), self.NOW)
        self.assertEqual((message, hold), ("ТРЕВОГА: таблица не читается", M.HOLD))

    def test_past_the_deadline_is_stale_and_the_deadline_carries_its_own_offset(self):
        late = self.NOW + timedelta(minutes=2)  # 03:01 UTC = 10:01 at +0700
        message, hold = M.alarm_for(self.status(), late)
        self.assertIn("2026-10-14 10:00 +0700", message)
        self.assertEqual(hold, M.HOLD)
        self.assertIsNone(M.alarm_for(self.status(), self.NOW + timedelta(minutes=1)))  # exactly on time is not late

    def test_a_deadline_written_in_another_zone_is_judged_by_its_own_offset(self):
        for deadline, zone in (("2026-10-14 03:00 +0000", "UTC"), ("2026-10-13 19:00 -0800", "Los Angeles"),
                               ("2026-10-14 12:00 +0900", "Tokyo")):
            with self.subTest(zone=zone):  # all three are 03:00 UTC
                status = self.status(**{"Следующая отметка не позже": deadline})
                self.assertIsNone(M.alarm_for(status, self.NOW + timedelta(minutes=1)))
                self.assertIsNotNone(M.alarm_for(status, self.NOW + timedelta(minutes=2)))

    @unittest.skipIf(finder is None, "finder.py cannot be imported on this python")
    def test_what_the_sync_writes_is_read_right_whatever_zone_it_runs_in(self):
        import os
        import time
        old = os.environ.get("TZ")
        self.addCleanup(lambda: (os.environ.pop("TZ", None) if old is None else os.environ.update(TZ=old), time.tzset()))
        now = datetime(2026, 10, 14, 3, 0, tzinfo=timezone.utc)
        for zone in ("UTC", "Europe/Moscow", "America/Los_Angeles", "Asia/Ho_Chi_Minh"):
            os.environ["TZ"] = zone
            time.tzset()
            with self.subTest(zone=zone):
                state = {"state": "OK", "message": "", "checked_at": now.isoformat(), "finder_running": True,
                         "next_expected_by": (now + timedelta(minutes=45)).isoformat()}
                rows = finder.sync_status_sheet(state)[2]
                status = {row[0]: row[1] for row in rows[1:]}
                self.assertIsNone(M.alarm_for(status, now + timedelta(minutes=10)))  # a healthy sync is never a false alarm
                self.assertIsNotNone(M.alarm_for(status, now + timedelta(minutes=46)))  # and a silent one is caught on time

    def test_unreadable_deadline_is_not_an_alarm(self):
        self.assertIsNone(M.alarm_for(self.status(**{"Следующая отметка не позже": "скоро"}), self.NOW))

    def test_missing_tab_is_an_alarm_that_repeats_only_every_six_hours(self):
        message, hold = M.alarm_for(None, self.NOW)
        self.assertIn(M.STATUS_TAB, message)
        self.assertEqual(hold, 6 * 3600)


class AlertThrottleTest(unittest.TestCase):
    T0 = datetime(2026, 10, 14, 3, 0, tzinfo=timezone.utc)

    def sent(self, state, message, minutes, hold=M.HOLD):
        with mock.patch.object(M, "notify", return_value=True) as notify:
            M.alert(state, message, hold, self.T0 + timedelta(minutes=minutes))
        return notify.called

    def test_same_message_once_per_hour(self):
        state = {}
        self.assertTrue(self.sent(state, "ТРЕВОГА: а", 0))
        self.assertFalse(self.sent(state, "ТРЕВОГА: а", 59))
        self.assertTrue(self.sent(state, "ТРЕВОГА: а", 61))

    def test_another_message_is_not_held_back(self):
        state = {}
        self.assertTrue(self.sent(state, "ТРЕВОГА: а", 0))
        self.assertTrue(self.sent(state, "ТРЕВОГА: б", 1))

    def test_a_longer_hold_is_respected(self):
        state = {}
        six = 6 * 3600
        self.assertTrue(self.sent(state, "нет вкладки", 0, six))
        self.assertFalse(self.sent(state, "нет вкладки", 6 * 60 - 1, six))
        self.assertTrue(self.sent(state, "нет вкладки", 6 * 60 + 1, six))

    def test_a_notification_that_did_not_show_is_tried_again(self):
        state = {}
        with mock.patch.object(M, "notify", return_value=False):
            M.alert(state, "ТРЕВОГА: а", M.HOLD, self.T0)
        self.assertTrue(self.sent(state, "ТРЕВОГА: а", 1))

    def test_notify_passes_the_text_as_an_argument_never_inside_the_script(self):
        with mock.patch.object(M.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run:
            self.assertTrue(M.notify('он сказал "стоп" \\'))
        argv = run.call_args[0][0]
        self.assertEqual(argv[0], "osascript")
        self.assertEqual(argv[-1], 'он сказал "стоп" \\')
        script = " ".join(argv[1:-1])
        self.assertIn('with title "Niche finder"', script)
        self.assertIn('sound name "Basso"', script)
        self.assertNotIn("стоп", script)


class ReplaceTest(TempCase):
    def test_replaces_a_file_and_leaves_nothing_behind(self):
        target, new = self.tmp / "t.numbers", self.tmp / "new.numbers"
        target.write_text("old")
        new.write_text("new")
        M.replace_target(new, target)
        self.assertEqual(target.read_text(), "new")
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["t.numbers"])

    def test_replaces_a_package_directory_by_a_package_directory(self):
        target, new = self.tmp / "t.numbers", self.tmp / "new.numbers"
        (target / "Data").mkdir(parents=True)
        (target / "Data" / "old.png").write_text("old")
        (new / "Index").mkdir(parents=True)
        (new / "Index" / "Document.iwa").write_text("new")
        M.replace_target(new, target)
        self.assertEqual([p.name for p in target.rglob("*") if p.is_file()], ["Document.iwa"])
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["t.numbers"])

    def test_puts_a_new_file_where_nothing_was(self):
        new = self.tmp / "new.numbers"
        new.write_text("new")
        M.replace_target(new, self.tmp / "t.numbers")
        self.assertEqual((self.tmp / "t.numbers").read_text(), "new")

    def test_a_failed_replace_keeps_the_old_file(self):
        target = self.tmp / "t.numbers"
        target.write_text("old")
        with self.assertRaises(OSError):
            M.replace_target(self.tmp / "never-converted.numbers", target)
        self.assertEqual(target.read_text(), "old")
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["t.numbers"])


class CycleTest(TempCase):
    """A whole cycle: fetch and osascript are mocked, the files are real, in a temp dir."""
    NOW = datetime(2026, 10, 14, 2, 30, tzinfo=timezone.utc)  # 09:30 in Ho Chi Minh

    def setUp(self):
        super().setUp()
        self.app, self.target = self.tmp / "app", self.tmp / "Niche finder — аномалии.numbers"
        self.notices, self.converts = [], []
        self.convert_fails = False
        patcher = mock.patch.object(M.subprocess, "run", side_effect=self.osascript)
        patcher.start()
        self.addCleanup(patcher.stop)

    def osascript(self, argv, **kwargs):
        if any("display notification" in a for a in argv):
            self.notices.append(argv[-1])
            return subprocess.CompletedProcess(argv, 0, "", "")
        self.converts.append(argv[-2:])  # [source xlsx, destination .numbers]
        if self.convert_fails:
            return subprocess.CompletedProcess(argv, 1, "", "Numbers got an error: Not authorized")
        Path(argv[-1]).write_text("converted")
        return subprocess.CompletedProcess(argv, 0, "", "")

    def cycle(self, data=None, minutes=0, error=None):
        data = data if data is not None else google_xlsx([(M.STATUS_TAB, STATUS_ROWS)])
        with mock.patch.object(M, "fetch", return_value=data, side_effect=error):
            M.run_cycle(self.app, self.target, self.NOW + timedelta(minutes=minutes))

    def state(self):
        return json.loads((self.app / "state.json").read_text(encoding="utf-8"))

    def test_a_new_sheet_is_converted_and_put_on_the_desktop_once(self):
        self.cycle()
        self.assertEqual(self.target.read_text(), "converted")
        self.assertEqual(len(self.converts), 1)
        self.assertEqual(self.notices, [])
        self.cycle(minutes=10)  # the same bytes, the target is there: nothing to convert
        self.assertEqual(len(self.converts), 1)
        self.assertEqual(list(self.app.glob("work*")), [])  # the temp files are gone

    def test_a_changed_sheet_is_converted_again_and_a_missing_target_too(self):
        self.cycle()
        self.cycle(google_xlsx([(M.STATUS_TAB, STATUS_ROWS), ("Аномалии 1", [["Ссылка на канал"]])]), minutes=10)
        self.assertEqual(len(self.converts), 2)
        self.target.unlink()
        self.cycle(minutes=20)  # the owner trashed the file: the same sheet comes back
        self.assertEqual(len(self.converts), 3)
        self.assertTrue(self.target.exists())

    def test_the_same_cells_in_other_bytes_are_not_converted_again(self):
        tabs = [("Аномалии 1", [["Ссылка на канал"], ["https://www.youtube.com/@a"]]), (M.STATUS_TAB, STATUS_ROWS)]
        self.cycle(google_xlsx(tabs))
        # every real download is another zip: the shared strings come in another order, the styles part is rewritten
        self.assertNotEqual(google_xlsx(tabs, noise="x"), google_xlsx(tabs, noise="y"))
        self.cycle(google_xlsx(tabs, noise="x"), minutes=10)
        self.cycle(google_xlsx(tabs, noise="y"), minutes=20)
        self.assertEqual(len(self.converts), 1)

    def test_a_changed_cell_is_converted_again(self):
        tabs = lambda link: [("Аномалии 1", [["Ссылка на канал"], [link]]), (M.STATUS_TAB, STATUS_ROWS)]
        self.cycle(google_xlsx(tabs("https://www.youtube.com/@a")))
        self.cycle(google_xlsx(tabs("https://www.youtube.com/@b"), noise="x"), minutes=10)
        self.assertEqual(len(self.converts), 2)

    def test_a_new_row_on_another_tab_or_a_renamed_tab_is_converted_again(self):
        tabs = lambda name, rows: [(name, rows), (M.STATUS_TAB, STATUS_ROWS)]
        self.cycle(google_xlsx(tabs("Фразы", [["Фраза"], ["lofi"]])))
        self.cycle(google_xlsx(tabs("Фразы", [["Фраза"], ["lofi"], ["jazz"]])), minutes=10)
        self.cycle(google_xlsx(tabs("Phrases", [["Фраза"], ["lofi"], ["jazz"]])), minutes=20)
        self.assertEqual(len(self.converts), 3)

    def test_the_heartbeat_of_the_status_tab_alone_is_not_converted(self):
        data = [("Аномалии 1", [["Ссылка на канал"], ["https://www.youtube.com/@a"]])]
        beat = lambda checked: [*data, (M.STATUS_TAB, [STATUS_ROWS[0], STATUS_ROWS[1], ["Проверено", checked], STATUS_ROWS[4]])]
        self.cycle(google_xlsx(beat("2026-10-14 09:30 +0700")))
        self.cycle(google_xlsx(beat("2026-10-14 09:40 +0700")), minutes=10)
        self.cycle(google_xlsx(beat("2026-10-14 09:50 +0700")), minutes=20)
        self.assertEqual(len(self.converts), 1)
        renamed = [(name if name != M.STATUS_TAB else "Статус", rows) for name, rows in beat("2026-10-14 09:55 +0700")]
        self.cycle(google_xlsx(renamed), minutes=25)  # renamed, it is still the status tab, so still left out
        self.assertEqual(len(self.converts), 1)

    def test_a_download_that_is_a_zip_but_not_a_workbook_counts_as_a_failed_download(self):
        junk = io.BytesIO()
        with zipfile.ZipFile(junk, "w") as z:
            z.writestr("hello.txt", "no workbook here")
        for minutes in (0, 10, 20):
            self.cycle(junk.getvalue(), minutes=minutes)
        self.assertEqual(self.notices, ["Google-таблица не скачивается"])
        self.assertEqual(self.converts, [])

    def test_osascript_is_asked_for_numbers_to_save_and_close_without_saving(self):
        self.cycle()
        with mock.patch.object(M.subprocess, "run", side_effect=self.osascript) as run:
            self.cycle(google_xlsx([(M.STATUS_TAB, STATUS_ROWS), ("Х", [["а"]])]), minutes=10)
        argv = run.call_args_list[0][0][0]
        script = " ".join(argv)
        for part in ("is running", "save doc in dst", "close doc saving no", "quit saving no"):
            self.assertIn(part, script)
        # inside `tell application "Numbers"` the bare word Numbers is read as the plural of the class `number`, so
        # `save ... as Numbers` fails with "Can't get every number" (-2700) on every run: a plain save writes the native format
        self.assertNotIn(" as Numbers", script)

    def test_a_failed_conversion_keeps_the_old_file_says_so_and_is_retried(self):
        self.cycle()
        self.convert_fails = True
        self.cycle(google_xlsx([(M.STATUS_TAB, STATUS_ROWS), ("Х", [["а"]])]), minutes=10)
        self.assertEqual(self.target.read_text(), "converted")
        self.assertEqual(len(self.notices), 1)
        self.assertIn("Numbers", self.notices[0])
        self.convert_fails = False
        self.cycle(google_xlsx([(M.STATUS_TAB, STATUS_ROWS), ("Х", [["а"]])]), minutes=20)
        self.assertEqual(len(self.converts), 3)  # the failed one did not count as converted

    def test_third_failed_download_in_a_row_notifies_once_and_a_good_one_resets_the_count(self):
        down = urllib.error.URLError("no network")
        self.cycle(error=down)
        self.cycle(error=down, minutes=10)
        self.assertEqual(self.notices, [])
        self.cycle(error=down, minutes=20)
        self.assertEqual(self.notices, ["Google-таблица не скачивается"])
        self.cycle(error=down, minutes=30)  # still down, but the same message is held for an hour
        self.assertEqual(len(self.notices), 1)
        self.assertEqual(self.converts, [])
        self.cycle(minutes=40)
        self.assertEqual(self.state()["fails"], 0)

    def test_an_answer_that_is_not_an_xlsx_counts_as_a_failed_download(self):
        for minutes in (0, 10, 20):
            self.cycle(b"<html>Sign in to Google</html>", minutes=minutes)
        self.assertEqual(self.notices, ["Google-таблица не скачивается"])
        self.assertFalse(self.target.exists())

    def test_the_cloud_alarm_notifies_once_an_hour(self):
        rows = [STATUS_ROWS[0], ["Состояние", "ТРЕВОГА: в базе нет 3 каналов"], STATUS_ROWS[4]]
        sheet = google_xlsx([(M.STATUS_TAB, rows)])
        self.cycle(sheet)
        self.cycle(sheet, minutes=10)
        self.assertEqual(self.notices, ["ТРЕВОГА: в базе нет 3 каналов"])
        self.cycle(sheet, minutes=65)
        self.assertEqual(len(self.notices), 2)

    def test_a_late_status_notifies_even_though_it_says_ok(self):
        self.cycle(minutes=40)  # 10:10 there, the deadline was 10:00
        self.assertEqual(len(self.notices), 1)
        self.assertIn("2026-10-14 10:00", self.notices[0])

    def test_a_missing_tab_notifies_at_most_every_six_hours(self):
        sheet = google_xlsx([("Аномалии 1", [["Ссылка на канал"]])])
        self.cycle(sheet)
        self.cycle(sheet, minutes=120)
        self.assertEqual(len(self.notices), 1)
        self.cycle(sheet, minutes=361)
        self.assertEqual(len(self.notices), 2)

    def test_main_never_raises(self):
        with mock.patch.object(M, "run_cycle", side_effect=RuntimeError("boom")), \
                mock.patch.object(M.logging, "basicConfig"), mock.patch.object(M, "LOG_FILE", self.tmp / "x" / "l.log"):
            self.assertEqual(M.main(), 0)


if __name__ == "__main__":
    unittest.main()


class ConvertRetryTest(TempCase):
    def test_numbers_not_running_is_started_and_the_conversion_tried_once_more(self):
        out = self.tmp / "o.numbers"
        calls = []

        def run(argv, **kw):
            calls.append(argv[0])
            if argv[0] == "osascript" and calls.count("osascript") == 1:
                return subprocess.CompletedProcess(argv, 1, "", "execution error: Numbers got an error: Application isn’t running. (-600)")
            if argv[0] == "osascript":
                out.write_bytes(b"ok")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with mock.patch.object(M.subprocess, "run", side_effect=run), mock.patch.object(M.time, "sleep") as sleep:
            M.convert(self.tmp / "s.xlsx", out)
        self.assertEqual(calls, ["osascript", "open", "osascript"])
        sleep.assert_called_once_with(M.RETRY_PAUSE)

    def test_another_error_is_not_retried(self):
        with mock.patch.object(M.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "boom")) as run, \
                self.assertRaises(RuntimeError):
            M.convert(self.tmp / "s.xlsx", self.tmp / "o.numbers")
        self.assertEqual(run.call_count, 1)
